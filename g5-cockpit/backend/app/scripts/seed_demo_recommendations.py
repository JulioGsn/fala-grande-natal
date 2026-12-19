"""Seed de recomendações e sínteses demo para testar o Cockpit G5 sem depender do G4.

Execução via Compose:
    docker compose --profile demo up --build g5-demo-seed
"""

from __future__ import annotations

import asyncio
import sys
import time
from typing import Any

import httpx

from app.clients.orion import OrionClient
from app.config import get_registry, get_settings


def _prop(value: Any) -> dict[str, Any]:
    return {"type": "Property", "value": value}


def _rel(target: str | list[str]) -> dict[str, Any]:
    return {"type": "Relationship", "object": target}


def _demo_entities(context_url: str) -> list[tuple[str, dict[str, Any]]]:
    return [
        # 1. Síntese intermunicipal — Crise na BR-101 (Parnamirim / Natal)
        (
            "parnamirim",
            {
                "id": "urn:ngsi-ld:DiscussionSummary:g5-demo-br101-crise",
                "type": "DiscussionSummary",
                "municipality": _rel("urn:ngsi-ld:Municipality:Parnamirim"),
                "scope": _prop("inter"),
                "corridor": _prop("BR-101"),
                "theme": _prop("transito"),
                "summary": _prop(
                    "Foram registrados relatos cidadãos em @parnamirim e @natal relatando fila "
                    "de mais de 3 km na BR-101 sentido Natal e atraso nos ônibus intermunicipais "
                    "após acidente próximo ao acesso de Nova Parnamirim."
                ),
                "@context": context_url,
            },
        ),
        # 2. Recomendação intermunicipal em análise (Parnamirim -> afeta Parnamirim e Natal)
        (
            "parnamirim",
            {
                "id": "urn:ngsi-ld:PolicyRecommendation:g5-demo-br101-inter-01",
                "type": "PolicyRecommendation",
                "municipality": _rel("urn:ngsi-ld:Municipality:Parnamirim"),
                "affectedMunicipalities": _rel([
                    "urn:ngsi-ld:Municipality:Parnamirim",
                    "urn:ngsi-ld:Municipality:Natal",
                ]),
                "scope": _prop("inter"),
                "corridor": _prop("BR-101"),
                "status": _prop("emAnalise"),
                "summary": _prop(
                    "Acidente na BR-101 (trecho Parnamirim–Natal) reduziu a velocidade média para "
                    "abaixo de 18 km/h e atrasou linhas metropolitanas. Recomenda-se operação conjunta "
                    "de sinalização emergencial, orientação de desvio por Nova Parnamirim e reforço "
                    "temporário nas linhas expressas até a normalização da via."
                ),
                "evidence": _prop([
                    "Alerta de acidente ativo na BR-101 (severidade alta)",
                    "Fluxo viário congestionado com velocidade média reduzida no corredor Parnamirim–Natal",
                    "Atraso acumulado acima de 10 minutos em ônibus intermunicipais",
                    "Múltiplos relatos com #transito em @parnamirim e @natal",
                ]),
                "@context": context_url,
            },
        ),
        # 3. Síntese intramunicipal — Natal
        (
            "natal",
            {
                "id": "urn:ngsi-ld:DiscussionSummary:g5-demo-natal-prudente",
                "type": "DiscussionSummary",
                "municipality": _rel("urn:ngsi-ld:Municipality:Natal"),
                "scope": _prop("intra"),
                "theme": _prop("transito"),
                "summary": _prop(
                    "Cidadãos de Natal apontaram retenção recorrente no horário de pico na "
                    "Av. Prudente de Morais em função de possível dessincronia semafórica."
                ),
                "@context": context_url,
            },
        ),
        # 4. Recomendação intramunicipal em análise (Natal)
        (
            "natal",
            {
                "id": "urn:ngsi-ld:PolicyRecommendation:g5-demo-natal-intra-01",
                "type": "PolicyRecommendation",
                "municipality": _rel("urn:ngsi-ld:Municipality:Natal"),
                "affectedMunicipalities": _rel(["urn:ngsi-ld:Municipality:Natal"]),
                "scope": _prop("intra"),
                "status": _prop("emAnalise"),
                "summary": _prop(
                    "Ajustar a onda verde e o tempo de verde nos semáforos da Av. Prudente de Morais "
                    "entre 17h e 19h para reduzir a fila transversal e melhorar o fluxo dos corredores de ônibus."
                ),
                "evidence": _prop([
                    "Queda de velocidade média registrada no pico da tarde em Natal",
                    "Relatos cidadãos sobre retenção semafórica na Av. Prudente de Morais",
                ]),
                "@context": context_url,
            },
        ),
        # 5. Recomendação intermunicipal em análise (São Gonçalo do Amarante -> Natal)
        (
            "saogoncalo",
            {
                "id": "urn:ngsi-ld:PolicyRecommendation:g5-demo-saogoncalo-inter-01",
                "type": "PolicyRecommendation",
                "municipality": _rel("urn:ngsi-ld:Municipality:SaoGoncalo"),
                "affectedMunicipalities": _rel([
                    "urn:ngsi-ld:Municipality:SaoGoncalo",
                    "urn:ngsi-ld:Municipality:Natal",
                ]),
                "scope": _prop("inter"),
                "corridor": _prop("BR-101"),
                "status": _prop("emAnalise"),
                "summary": _prop(
                    "Monitoramento indica aumento de demanda nas linhas de ônibus entre São Gonçalo do Amarante "
                    "e a Zona Norte de Natal. Recomenda-se ampliar em 2 partidas no intervalo das 6h30 às 8h."
                ),
                "evidence": _prop([
                    "Relatos com #transporte indicando superlotação matinal",
                    "Ocupação elevada nos veículos monitorados no sentido Natal",
                ]),
                "@context": context_url,
            },
        ),
    ]


async def wait_for_brokers(urls: list[str], timeout_seconds: float = 90.0) -> None:
    deadline = time.time() + timeout_seconds
    async with httpx.AsyncClient(timeout=5.0) as client:
        for url in urls:
            while time.time() < deadline:
                try:
                    resp = await client.get(f"{url}/version")
                    if resp.status_code == 200:
                        print(f"ready {url}", flush=True)
                        break
                except httpx.HTTPError as exc:
                    print(f"waiting {url}: {exc}", flush=True)
                await asyncio.sleep(2)
            else:
                raise RuntimeError(f"Timeout aguardando broker {url}")


async def run() -> int:
    settings = get_settings()
    registry = get_registry()
    await wait_for_brokers(registry.unique_brokers())

    client = OrionClient(settings, registry)
    try:
        for tenant, entity in _demo_entities(settings.ngsild_context_url):
            ok, status_code, error = await client.upsert_entity(tenant, entity)
            if not ok:
                print(f"FAIL {entity['id']} @{tenant}: HTTP {status_code} {error}", flush=True)
                return 1
            print(f"upserted {entity['id']} @{tenant} (HTTP {status_code})", flush=True)
    finally:
        await client.close()

    print("G5_DEMO_SEED_OK", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(run()))
    except Exception as exc:  # noqa: BLE001
        print(f"G5_DEMO_SEED_FAIL: {exc}", flush=True)
        sys.exit(1)
