"""
Motor de simulação de trânsito e transporte coletivo da Grande Natal (G2),
integrado aos brokers federados/multitenant do G1 (orion-natal e orion-metro).
"""

import asyncio
from collections import defaultdict
import json
import logging
import random
from typing import Any

from src.config import G2Settings
from src.corridors import (
    ROAD_SEGMENTS,
    ROUTES,
    STOPS,
    BusState,
    create_initial_fleet,
)
from src.ngsi_mapper import (
    map_alert,
    map_gtfs_route,
    map_gtfs_stop,
    map_traffic_flow,
    map_vehicle,
    utc_now_iso,
)
from src.orion_client import OrionLDClient

logger = logging.getLogger("g2.simulator")

VALID_SCENARIOS = {
    "normal": "Fluxo normal em todos os corredores",
    "br101_crisis": "Crise na BR-101 (acidente Parnamirim ↔ Natal · demo final)",
    "prudente_semaphore": "Semáforo mal temporizado na Av. Prudente de Morais (intramunicipal Natal)",
}


class TrafficSimulator:
    def __init__(self, settings: G2Settings, client: OrionLDClient) -> None:
        self.settings = settings
        self.client = client
        self.fleet: list[BusState] = create_initial_fleet()
        self.active_scenario: str = "normal"
        self.mode: str = settings.ingestion_mode
        self.running: bool = False
        self.tick_count: int = 0
        self.static_loaded: bool = False
        self._replay_lines: list[dict[str, Any]] = []
        self._replay_index: int = 0
        self._active_alert_keys: list[tuple[str, str]] = []
        self._task: asyncio.Task[None] | None = None

    def _load_replay_file(self) -> None:
        self._replay_lines = []
        self._replay_index = 0
        path = self.settings.replay_file_path
        if not path.exists():
            logger.warning("Arquivo de replay não encontrado: %s", path)
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                self._replay_lines.append(json.loads(line))
        logger.info("Replay carregado com %d quadros de %s", len(self._replay_lines), path)

    async def publish_static_gtfs(self) -> dict[str, int]:
        """Publica GtfsRoute e GtfsStop nos brokers/tenants oficiais do G1."""
        by_mun: dict[str, list[dict[str, Any]]] = defaultdict(list)

        for stop in STOPS:
            by_mun[stop.municipality].append(map_gtfs_stop(stop, self.settings))

        for route in ROUTES:
            owner = (
                self.settings.intermunicipal_tenant_key
                if route.is_intermunicipal and route.owner_municipality == "parnamirim"
                else route.owner_municipality
            )
            by_mun[owner].append(map_gtfs_route(route, self.settings))

        counts: dict[str, int] = {}
        all_ok = True
        for mun, entities in by_mun.items():
            ok = await self.client.upsert_batch(mun, entities)
            counts[mun] = len(entities)
            all_ok = all_ok and ok

        if all_ok:
            self.static_loaded = True
        return counts

    async def set_scenario(self, scenario: str) -> dict[str, Any]:
        if scenario not in VALID_SCENARIOS:
            raise ValueError(f"Cenário inválido: {scenario}. Use: {list(VALID_SCENARIOS)}")

        if scenario != self.active_scenario:
            await self._clear_active_alerts()

        self.active_scenario = scenario
        logger.info("Cenário alterado para: %s", scenario)
        await self.step_realtime()
        return {"scenario": self.active_scenario, "description": VALID_SCENARIOS[scenario]}

    async def set_mode(self, mode: str) -> dict[str, Any]:
        if mode not in ("realtime", "replay"):
            raise ValueError("Modo inválido. Use 'realtime' ou 'replay'.")
        self.mode = mode
        if mode == "replay":
            self._load_replay_file()
        logger.info("Modo de ingestão alterado para: %s", mode)
        return {"mode": self.mode, "replay_frames": len(self._replay_lines)}

    async def _clear_active_alerts(self) -> None:
        for mun, entity_id in self._active_alert_keys:
            await self.client.delete_entity(mun, entity_id)
        self._active_alert_keys = []

    def _advance_bus(self, bus: BusState) -> None:
        max_idx = len(bus.route.waypoints) - 1
        next_idx = bus.waypoint_index + bus.direction
        if next_idx > max_idx:
            bus.direction = -1
            next_idx = max_idx - 1
        elif next_idx < 0:
            bus.direction = 1
            next_idx = 1

        affected_by_br101 = self.active_scenario == "br101_crisis" and bus.route.corridor == "BR-101"
        affected_by_prudente = (
            self.active_scenario == "prudente_semaphore"
            and bus.route.corridor == "Av. Prudente de Morais"
        )

        if affected_by_br101:
            if self.tick_count % 3 == 0:
                bus.waypoint_index = next_idx
            bus.speed_kmh = random.uniform(7.0, 13.0)
            bus.delay_seconds = min(bus.delay_seconds + 180, 1800) if bus.delay_seconds else 960
            bus.occupancy_status = "crowded"
        elif affected_by_prudente:
            if self.tick_count % 2 == 0:
                bus.waypoint_index = next_idx
            bus.speed_kmh = random.uniform(11.0, 17.0)
            bus.delay_seconds = min(bus.delay_seconds + 90, 900) if bus.delay_seconds else 420
            bus.occupancy_status = "high"
        else:
            bus.waypoint_index = next_idx
            bus.speed_kmh = random.uniform(32.0, 48.0)
            bus.delay_seconds = max(0, bus.delay_seconds - 120)
            bus.occupancy_status = "normal"

    async def step_realtime(self) -> dict[str, int]:
        """Executa 1 ciclo contínuo e publica nos brokers/tenants oficiais do G1."""
        if not self.static_loaded:
            await self.publish_static_gtfs()

        self.tick_count += 1
        ts = utc_now_iso()
        by_mun: dict[str, list[dict[str, Any]]] = defaultdict(list)

        # 1. Ônibus (Vehicle)
        for bus in self.fleet:
            self._advance_bus(bus)
            owner = (
                self.settings.intermunicipal_tenant_key
                if bus.route.is_intermunicipal and bus.route.owner_municipality == "parnamirim"
                else bus.route.owner_municipality
            )
            by_mun[owner].append(map_vehicle(bus, self.settings, observed_at=ts))

        # 2. Fluxo viário (TrafficFlowObserved) referenciando os RoadSegment do G1
        for seg in ROAD_SEGMENTS:
            if self.active_scenario == "br101_crisis" and seg.corridor == "BR-101":
                avg_speed = random.uniform(9.0, 14.0)
                intensity = int(seg.normal_intensity * 1.45)
                occupancy = random.uniform(0.85, 0.96)
                congested = True
            elif (
                self.active_scenario == "prudente_semaphore"
                and seg.segment_id == "Natal:PrudenteDeMorais"
            ):
                avg_speed = random.uniform(12.0, 17.0)
                intensity = int(seg.normal_intensity * 1.35)
                occupancy = random.uniform(0.78, 0.89)
                congested = True
            else:
                avg_speed = seg.normal_speed_kmh + random.uniform(-5.0, 5.0)
                intensity = int(seg.normal_intensity * random.uniform(0.85, 1.10))
                occupancy = random.uniform(0.25, 0.48)
                congested = False

            by_mun[seg.municipality].append(
                map_traffic_flow(
                    segment=seg,
                    avg_speed_kmh=avg_speed,
                    intensity=intensity,
                    occupancy=occupancy,
                    congested=congested,
                    settings=self.settings,
                    observed_at=ts,
                )
            )

        # 3. Alertas ativos (Alert)
        if self.active_scenario == "br101_crisis":
            alert_pnm = map_alert(
                alert_id="Parnamirim:BR101-acidente",
                sub_category="trafficJam",
                severity="high",
                description="Acidente na BR-101 próximo à divisa Parnamirim/Natal bloqueando faixa direita; atraso severo na Linha 54.",
                municipality="parnamirim",
                corridor="BR-101",
                lon=-35.2360,
                lat=-5.8865,
                settings=self.settings,
                road_segment_urn="urn:ngsi-ld:RoadSegment:Parnamirim:BR101",
                issued_at=ts,
            )
            alert_nat = map_alert(
                alert_id="Natal:BR101-reflexo",
                sub_category="trafficJam",
                severity="high",
                description="Congestionamento intenso na entrada de Natal (BR-101 Neópolis) por reflexo de acidente em Parnamirim.",
                municipality="natal",
                corridor="BR-101",
                lon=-35.2220,
                lat=-5.8650,
                settings=self.settings,
                road_segment_urn="urn:ngsi-ld:RoadSegment:Natal:BR101",
                issued_at=ts,
            )
            by_mun["parnamirim"].append(alert_pnm)
            by_mun["natal"].append(alert_nat)
            self._active_alert_keys = [
                ("parnamirim", alert_pnm["id"]),
                ("natal", alert_nat["id"]),
            ]

        elif self.active_scenario == "prudente_semaphore":
            alert_prudente = map_alert(
                alert_id="Natal:Prudente-semaforo",
                sub_category="trafficJam",
                severity="medium",
                description="Semáforo mal temporizado na Av. Prudente de Morais causando retenção no sentido Tirol.",
                municipality="natal",
                corridor="Av. Prudente de Morais",
                lon=-35.2046,
                lat=-5.8035,
                settings=self.settings,
                road_segment_urn="urn:ngsi-ld:RoadSegment:Natal:PrudenteDeMorais",
                issued_at=ts,
            )
            by_mun["natal"].append(alert_prudente)
            self._active_alert_keys = [("natal", alert_prudente["id"])]

        counts: dict[str, int] = {}
        for mun, entities in by_mun.items():
            await self.client.upsert_batch(mun, entities)
            counts[mun] = len(entities)
        return counts

    async def step_replay(self) -> dict[str, int]:
        """Reproduz o próximo quadro do arquivo JSONL de replay usando o @context oficial do G1."""
        if not self.static_loaded:
            await self.publish_static_gtfs()
        if not self._replay_lines:
            self._load_replay_file()
        if not self._replay_lines:
            return {}

        frame = self._replay_lines[self._replay_index % len(self._replay_lines)]
        self._replay_index = (self._replay_index + 1) % len(self._replay_lines)
        self.tick_count += 1
        ts = utc_now_iso()

        by_mun: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in frame.get("entities", []):
            entity = dict(item["entity"])
            entity["@context"] = self.settings.ngsi_context
            if "dateObserved" in entity:
                entity["dateObserved"] = {"type": "Property", "value": ts}
            if "dateIssued" in entity:
                entity["dateIssued"] = {"type": "Property", "value": ts}
            by_mun[item["municipality"]].append(entity)

        counts: dict[str, int] = {}
        for mun, entities in by_mun.items():
            await self.client.upsert_batch(mun, entities)
            counts[mun] = len(entities)
        return counts

    async def _loop(self) -> None:
        logger.info("Iniciando simulador G2 integrado ao G1 (modo=%s, intervalo=%ss)", self.mode, self.settings.simulation_interval)
        while self.running:
            try:
                if self.mode == "replay":
                    await self.step_replay()
                else:
                    await self.step_realtime()
            except Exception as exc:
                logger.exception("Erro no ciclo do simulador: %s", exc)
            await asyncio.sleep(self.settings.simulation_interval)

    def start(self) -> None:
        if not self.running:
            self.running = True
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
