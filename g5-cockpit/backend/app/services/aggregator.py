"""Agregação multi-tenant e normalização defensiva das entidades NGSI-LD."""

from __future__ import annotations

import asyncio
from collections import Counter
from typing import Any

from app.clients.orion import OrionClient
from app.config import BrokerRegistry
from app.models.schemas import (
    AlertItem,
    CitizenReportItem,
    DiscussionSummaryItem,
    IndicatorsResponse,
    MapEntitiesResponse,
    MunicipalityMeta,
    RecommendationItem,
    TrafficFlowItem,
    VehicleItem,
    WeatherItem,
)

# ---------------------------------------------------------------------------
# Helpers para desempacotar atributos NGSI-LD em formatos variados
# ---------------------------------------------------------------------------


def _get_prop(entity: dict[str, Any], name: str, default: Any = None) -> Any:
    raw = entity.get(name)
    if raw is None:
        return default
    if isinstance(raw, dict):
        val = raw.get("value", default)
        if isinstance(val, dict) and "@value" in val:
            return val["@value"]
        return val
    return raw


def _get_rel(entity: dict[str, Any], name: str) -> str | None:
    raw = entity.get(name)
    if raw is None:
        return None
    if isinstance(raw, dict):
        obj = raw.get("object")
        if isinstance(obj, list):
            return str(obj[0]) if obj else None
        if obj is not None:
            return str(obj)
    if isinstance(raw, str):
        return raw
    return None


def _get_rel_list(entity: dict[str, Any], name: str) -> list[str]:
    raw = entity.get(name)
    if raw is None:
        return []
    if isinstance(raw, dict):
        obj = raw.get("object")
        if isinstance(obj, list):
            return [str(item) for item in obj if item]
        if obj is not None:
            return [str(obj)]
    if isinstance(raw, list):
        return [str(item) for item in raw if item]
    if isinstance(raw, str):
        return [raw]
    return []


def _get_geo(entity: dict[str, Any], name: str = "location") -> tuple[str, Any] | None:
    raw = entity.get(name)
    if not isinstance(raw, dict):
        return None
    val = raw.get("value")
    if not isinstance(val, dict):
        return None
    geo_type = val.get("type")
    coords = val.get("coordinates")
    if not geo_type or coords is None:
        return None
    return str(geo_type), coords


def _get_str_list(entity: dict[str, Any], name: str) -> list[str]:
    val = _get_prop(entity, name, [])
    if isinstance(val, list):
        return [str(item) for item in val]
    if isinstance(val, str) and val.strip():
        return [val]
    return []


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _to_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


def _extract_municipality_key(urn: str | None, fallback: str, registry: BrokerRegistry) -> str:
    if urn:
        try:
            return registry.target_for(urn).key
        except KeyError:
            pass
    return fallback


# ---------------------------------------------------------------------------
# Normalizadores por tipo NGSI-LD
# ---------------------------------------------------------------------------


def normalize_recommendation(raw: dict[str, Any], registry: BrokerRegistry) -> RecommendationItem:
    tenant = str(raw.get("_tenant", ""))
    fallback_mun = str(raw.get("_municipality", tenant))
    mun_urn = _get_rel(raw, "municipality") or _get_rel(raw, "refMunicipality")
    mun_key = _extract_municipality_key(mun_urn, fallback_mun, registry)
    try:
        mun_name = registry.target_for(mun_key).name
    except KeyError:
        mun_name = str(raw.get("_municipality_name", mun_key))

    affected = _get_rel_list(raw, "affectedMunicipalities")
    if not affected and mun_urn:
        affected = [mun_urn]

    raw_scope = _get_prop(raw, "scope")
    scope_val = str(raw_scope).strip() if raw_scope is not None and str(raw_scope).strip() else ("inter" if len(affected) > 1 else "intra")

    raw_corridor = _get_prop(raw, "corridor")
    raw_resp = _get_prop(raw, "citizenResponse")
    raw_reviewer = _get_prop(raw, "reviewedBy")
    raw_reviewed_at = _get_prop(raw, "reviewedAt")
    raw_reason = _get_prop(raw, "rejectionReason")
    raw_date = _get_prop(raw, "dateCreated") or raw.get("createdAt")

    return RecommendationItem(
        id=str(raw.get("id", "")),
        tenant=tenant,
        municipality=mun_key,
        municipalityName=mun_name,
        municipalityUrn=mun_urn,
        affectedMunicipalities=affected,
        scope=scope_val,
        summary=str(_get_prop(raw, "summary", "")),
        status=str(_get_prop(raw, "status", "emAnalise")),
        evidence=_get_str_list(raw, "evidence"),
        sourceReports=_get_rel_list(raw, "sourceReports"),
        corridor=str(raw_corridor) if raw_corridor is not None else None,
        citizenResponse=str(raw_resp) if raw_resp is not None else None,
        reviewedBy=str(raw_reviewer) if raw_reviewer is not None else None,
        reviewedAt=str(raw_reviewed_at) if raw_reviewed_at is not None else None,
        rejectionReason=str(raw_reason) if raw_reason is not None else None,
        dateCreated=str(raw_date) if raw_date is not None else None,
    )


def normalize_summary(raw: dict[str, Any], registry: BrokerRegistry) -> DiscussionSummaryItem:
    tenant = str(raw.get("_tenant", ""))
    fallback_mun = str(raw.get("_municipality", tenant))
    mun_urn = _get_rel(raw, "municipality") or _get_rel(raw, "refMunicipality")
    mun_key = _extract_municipality_key(mun_urn, fallback_mun, registry)
    try:
        target = registry.target_for(mun_key)
        mun_name = target.name
        fallback_coords = [target.center[0], target.center[1]]
    except KeyError:
        mun_name = str(raw.get("_municipality_name", mun_key))
        fallback_coords = None

    geo = _get_geo(raw)
    coords = geo[1] if geo and geo[0] == "Point" and isinstance(geo[1], list) else fallback_coords

    raw_scope = _get_prop(raw, "scope")
    scope_val = str(raw_scope).strip() if raw_scope is not None and str(raw_scope).strip() else "intra"
    corridor = _get_prop(raw, "corridor")
    theme = _get_prop(raw, "theme")
    date_created = _get_prop(raw, "dateCreated") or raw.get("createdAt")
    return DiscussionSummaryItem(
        id=str(raw.get("id", "")),
        tenant=tenant,
        municipality=mun_key,
        municipalityName=mun_name,
        scope=scope_val,
        summary=str(_get_prop(raw, "summary", "")),
        corridor=str(corridor) if corridor is not None else None,
        theme=str(theme) if theme is not None else None,
        dateCreated=str(date_created) if date_created is not None else None,
        coordinates=coords,
    )


def normalize_citizen_report(raw: dict[str, Any], registry: BrokerRegistry) -> CitizenReportItem:
    tenant = str(raw.get("_tenant", ""))
    fallback_mun = str(raw.get("_municipality", tenant))
    mun_urn = _get_rel(raw, "municipality") or _get_rel(raw, "refMunicipality")
    mun_key = _extract_municipality_key(mun_urn, fallback_mun, registry)
    try:
        target = registry.target_for(mun_key)
        mun_name = target.name
        fallback_coords = [target.center[0], target.center[1]]
    except KeyError:
        mun_name = str(raw.get("_municipality_name", mun_key))
        fallback_coords = None

    addr = _get_prop(raw, "address_string")
    addr_str = str(addr).strip() if addr is not None and str(addr).strip() else None
    ref_road = _get_rel(raw, "refRoadSegment")
    approx = not addr_str and not ref_road

    geo = _get_geo(raw)
    coords = geo[1] if geo and geo[0] == "Point" and isinstance(geo[1], list) else fallback_coords

    status_val = _get_prop(raw, "status")
    req_dt = _get_prop(raw, "requested_datetime")

    return CitizenReportItem(
        id=str(raw.get("id", "")),
        tenant=tenant,
        municipality=mun_key,
        municipalityName=mun_name,
        theme=str(_get_prop(raw, "theme", "outro")),
        description=str(_get_prop(raw, "description", "")),
        channel=str(_get_prop(raw, "channel", "fediverse")),
        status=str(status_val) if status_val is not None else None,
        addressString=addr_str,
        refRoadSegment=ref_road,
        requestedDatetime=str(req_dt) if req_dt is not None else None,
        approximateLocation=approx,
        coordinates=coords,
    )


def normalize_alert(raw: dict[str, Any], registry: BrokerRegistry) -> AlertItem:
    tenant = str(raw.get("_tenant", ""))
    fallback_mun = str(raw.get("_municipality", tenant))
    mun_urn = _get_rel(raw, "municipality") or _get_rel(raw, "refMunicipality")
    mun_key = _extract_municipality_key(mun_urn, fallback_mun, registry)
    try:
        target = registry.target_for(mun_key)
        mun_name = target.name
        fallback_coords = [target.center[0], target.center[1]]
    except KeyError:
        mun_name = str(raw.get("_municipality_name", mun_key))
        fallback_coords = None

    geo = _get_geo(raw)
    coords = geo[1] if geo and geo[0] == "Point" and isinstance(geo[1], list) else fallback_coords

    sub = _get_prop(raw, "subCategory")
    corridor = _get_prop(raw, "corridor")
    issued = _get_prop(raw, "dateIssued")
    return AlertItem(
        id=str(raw.get("id", "")),
        tenant=tenant,
        municipality=mun_key,
        municipalityName=mun_name,
        subCategory=str(sub) if sub is not None else None,
        severity=str(_get_prop(raw, "severity", "medium")).lower(),
        description=str(_get_prop(raw, "description", "")),
        corridor=str(corridor) if corridor is not None else None,
        dateIssued=str(issued) if issued is not None else None,
        coordinates=coords,
    )


def normalize_traffic_flow(raw: dict[str, Any], registry: BrokerRegistry) -> TrafficFlowItem:
    tenant = str(raw.get("_tenant", ""))
    fallback_mun = str(raw.get("_municipality", tenant))
    mun_urn = _get_rel(raw, "municipality") or _get_rel(raw, "refMunicipality")
    mun_key = _extract_municipality_key(mun_urn, fallback_mun, registry)
    try:
        target = registry.target_for(mun_key)
        mun_name = target.name
        fallback_geo = ("Point", [target.center[0], target.center[1]])
    except KeyError:
        mun_name = str(raw.get("_municipality_name", mun_key))
        fallback_geo = ("Point", None)

    geo = _get_geo(raw) or fallback_geo
    corridor = _get_prop(raw, "corridor")
    date_obs = _get_prop(raw, "dateObserved")
    congested = bool(_get_prop(raw, "congested", False))

    return TrafficFlowItem(
        id=str(raw.get("id", "")),
        tenant=tenant,
        municipality=mun_key,
        municipalityName=mun_name,
        name=str(_get_prop(raw, "name", raw.get("id", "Trecho"))),
        corridor=str(corridor) if corridor is not None else None,
        averageVehicleSpeed=_to_float(_get_prop(raw, "averageVehicleSpeed")),
        intensity=_to_int(_get_prop(raw, "intensity")),
        occupancy=_to_float(_get_prop(raw, "occupancy")),
        congested=congested,
        dateObserved=str(date_obs) if date_obs is not None else None,
        geometryType=geo[0],
        coordinates=geo[1],
    )


def normalize_vehicle(raw: dict[str, Any], registry: BrokerRegistry) -> VehicleItem:
    tenant = str(raw.get("_tenant", ""))
    fallback_mun = str(raw.get("_municipality", tenant))
    mun_urn = _get_rel(raw, "municipality") or _get_rel(raw, "refMunicipality")
    mun_key = _extract_municipality_key(mun_urn, fallback_mun, registry)
    try:
        mun_name = registry.target_for(mun_key).name
    except KeyError:
        mun_name = str(raw.get("_municipality_name", mun_key))

    geo = _get_geo(raw)
    coords = geo[1] if geo and geo[0] == "Point" and isinstance(geo[1], list) else None
    corridor = _get_prop(raw, "corridor")
    occ = _get_prop(raw, "occupancyStatus")
    delay = _to_int(_get_prop(raw, "delaySeconds")) or 0

    return VehicleItem(
        id=str(raw.get("id", "")),
        tenant=tenant,
        municipality=mun_key,
        municipalityName=mun_name,
        name=str(_get_prop(raw, "name", raw.get("id", "Ônibus"))),
        speed=_to_float(_get_prop(raw, "speed")),
        serviceStatus=str(_get_prop(raw, "serviceStatus", "delayed" if delay >= 300 else "onRoute")),
        delaySeconds=delay,
        occupancyStatus=str(occ) if occ is not None else None,
        corridor=str(corridor) if corridor is not None else None,
        refRoute=_get_rel(raw, "refRoute"),
        coordinates=coords,
    )


def normalize_weather(raw: dict[str, Any], registry: BrokerRegistry) -> WeatherItem:
    tenant = str(raw.get("_tenant", ""))
    fallback_mun = str(raw.get("_municipality", tenant))
    try:
        target = registry.target_for(fallback_mun)
        mun_name = target.name
        fallback_coords = [target.center[0], target.center[1]]
    except KeyError:
        mun_name = str(raw.get("_municipality_name", fallback_mun))
        fallback_coords = None

    geo = _get_geo(raw)
    coords = geo[1] if geo and geo[0] == "Point" and isinstance(geo[1], list) else fallback_coords
    date_obs = _get_prop(raw, "dateObserved")

    return WeatherItem(
        id=str(raw.get("id", "")),
        tenant=tenant,
        municipality=fallback_mun,
        municipalityName=mun_name,
        temperature=_to_float(_get_prop(raw, "temperature")),
        dateObserved=str(date_obs) if date_obs is not None else None,
        coordinates=coords,
    )


# ---------------------------------------------------------------------------
# Serviço de agregação de alto nível
# ---------------------------------------------------------------------------


def _matches_corridor(value: str | None, corridor_filter: str | None) -> bool:
    if not corridor_filter:
        return True
    if not value:
        return False
    return corridor_filter.strip().lower() in value.lower()


def _resolve_tenants(registry: BrokerRegistry, municipality: str | None) -> list[str] | None:
    if not municipality:
        return None
    try:
        return [registry.target_for(municipality).tenant]
    except KeyError:
        return []


class DataAggregator:
    def __init__(self, orion: OrionClient, registry: BrokerRegistry) -> None:
        self.orion = orion
        self.registry = registry

    def municipality_metas(self) -> list[MunicipalityMeta]:
        return [
            MunicipalityMeta(
                key=t.key,
                name=t.name,
                slug=t.slug,
                tenant=t.tenant,
                center=[t.center[0], t.center[1]],
            )
            for t in self.registry.all_targets()
        ]

    async def get_recommendations(
        self,
        *,
        municipality: str | None = None,
        scope: str | None = None,
        status: str | None = None,
        corridor: str | None = None,
    ) -> tuple[list[RecommendationItem], list[dict[str, str]]]:
        tenants = _resolve_tenants(self.registry, municipality)
        if tenants == []:
            return [], []
        raw_items, errors = await self.orion.fetch_entities_all_tenants("PolicyRecommendation", tenants=tenants)
        items = [normalize_recommendation(raw, self.registry) for raw in raw_items]

        if scope:
            items = [i for i in items if i.scope.lower() == scope.strip().lower()]
        if status and status.lower() != "todas":
            items = [i for i in items if i.status.lower() == status.strip().lower()]
        if corridor:
            items = [
                i
                for i in items
                if _matches_corridor(i.corridor, corridor)
                or _matches_corridor(i.summary, corridor)
                or any(_matches_corridor(ev, corridor) for ev in i.evidence)
            ]

        # Prioriza emAnalise e escopo intermunicipal
        status_rank = {"emanalise": 0, "aprovada": 1, "rejeitada": 2}
        scope_rank = {"inter": 0, "intra": 1}
        items.sort(
            key=lambda x: (
                status_rank.get(x.status.lower(), 3),
                scope_rank.get(x.scope.lower(), 2),
                x.id,
            )
        )
        return items, errors

    async def get_summaries(
        self,
        *,
        municipality: str | None = None,
        corridor: str | None = None,
    ) -> tuple[list[DiscussionSummaryItem], list[dict[str, str]]]:
        tenants = _resolve_tenants(self.registry, municipality)
        if tenants == []:
            return [], []
        raw_items, errors = await self.orion.fetch_entities_all_tenants("DiscussionSummary", tenants=tenants)
        items = [normalize_summary(raw, self.registry) for raw in raw_items]
        if corridor:
            items = [
                i
                for i in items
                if _matches_corridor(i.corridor, corridor) or _matches_corridor(i.summary, corridor)
            ]
        return items, errors

    async def get_map_entities(
        self,
        *,
        municipality: str | None = None,
        theme: str | None = None,
        corridor: str | None = None,
    ) -> MapEntitiesResponse:
        tenants = _resolve_tenants(self.registry, municipality)
        if tenants == []:
            return MapEntitiesResponse(municipalities=self.municipality_metas())

        (
            (raw_reports, err_r),
            (raw_alerts, err_a),
            (raw_flows, err_f),
            (raw_vehicles, err_v),
            (raw_weather, err_w),
            (raw_summaries, err_s),
        ) = await asyncio.gather(
            self.orion.fetch_entities_all_tenants("CitizenReport", tenants=tenants),
            self.orion.fetch_entities_all_tenants("Alert", tenants=tenants),
            self.orion.fetch_entities_all_tenants("TrafficFlowObserved", tenants=tenants),
            self.orion.fetch_entities_all_tenants("Vehicle", tenants=tenants),
            self.orion.fetch_entities_all_tenants("WeatherObserved", tenants=tenants),
            self.orion.fetch_entities_all_tenants("DiscussionSummary", tenants=tenants),
        )

        reports = [normalize_citizen_report(r, self.registry) for r in raw_reports]
        alerts = [normalize_alert(a, self.registry) for a in raw_alerts]
        flows = [normalize_traffic_flow(f, self.registry) for f in raw_flows]
        vehicles = [normalize_vehicle(v, self.registry) for v in raw_vehicles]
        weather = [normalize_weather(w, self.registry) for w in raw_weather]
        summaries = [normalize_summary(s, self.registry) for s in raw_summaries]

        if theme:
            t_norm = theme.strip().lower()
            reports = [r for r in reports if r.theme.lower() == t_norm]
            summaries = [s for s in summaries if not s.theme or s.theme.lower() == t_norm]

        if corridor:
            alerts = [a for a in alerts if _matches_corridor(a.corridor, corridor) or _matches_corridor(a.description, corridor)]
            flows = [f for f in flows if _matches_corridor(f.corridor, corridor) or _matches_corridor(f.name, corridor)]
            vehicles = [v for v in vehicles if _matches_corridor(v.corridor, corridor)]
            reports = [
                r
                for r in reports
                if _matches_corridor(r.refRoadSegment, corridor)
                or _matches_corridor(r.addressString, corridor)
                or _matches_corridor(r.description, corridor)
            ]
            summaries = [
                s
                for s in summaries
                if _matches_corridor(s.corridor, corridor) or _matches_corridor(s.summary, corridor)
            ]

        return MapEntitiesResponse(
            citizenReports=reports,
            alerts=alerts,
            trafficFlows=flows,
            vehicles=vehicles,
            weather=weather,
            discussionSummaries=summaries,
            municipalities=self.municipality_metas(),
            errors=[*err_r, *err_a, *err_f, *err_v, *err_w, *err_s],
        )

    async def get_indicators(
        self,
        *,
        municipality: str | None = None,
        corridor: str | None = None,
    ) -> IndicatorsResponse:
        map_data, (recs, err_rec) = await asyncio.gather(
            self.get_map_entities(municipality=municipality, corridor=corridor),
            self.get_recommendations(municipality=municipality, corridor=corridor),
        )

        # Velocidade média geral e específica da BR-101
        speeds = [f.averageVehicleSpeed for f in map_data.trafficFlows if f.averageVehicleSpeed is not None]
        br101_speeds = [
            f.averageVehicleSpeed
            for f in map_data.trafficFlows
            if f.averageVehicleSpeed is not None
            and ("br-101" in (f.corridor or "").lower() or "br-101" in f.name.lower() or "br101" in f.id.lower())
        ]
        delayed_buses = sum(1 for v in map_data.vehicles if v.delaySeconds >= 300 or v.serviceStatus == "delayed")
        congested_segments = sum(1 for f in map_data.trafficFlows if f.congested)
        approx_reports = sum(1 for r in map_data.citizenReports if r.approximateLocation)

        # Agrupamentos
        theme_counts = Counter(r.theme for r in map_data.citizenReports)
        reports_by_theme = [
            {"theme": theme, "count": count}
            for theme, count in sorted(theme_counts.items(), key=lambda x: (-x[1], x[0]))
        ]

        mun_reports = Counter(r.municipality for r in map_data.citizenReports)
        mun_alerts = Counter(a.municipality for a in map_data.alerts)
        mun_vehicles = Counter(v.municipality for v in map_data.vehicles)
        by_municipality = [
            {
                "key": t.key,
                "name": t.name,
                "reports": mun_reports.get(t.key, 0),
                "alerts": mun_alerts.get(t.key, 0),
                "vehicles": mun_vehicles.get(t.key, 0),
            }
            for t in self.registry.all_targets()
            if not municipality or t.key == municipality.strip().lower()
        ]

        traffic_by_segment = [
            {
                "id": f.id,
                "tenant": f.tenant,
                "name": f.name,
                "municipality": f.municipalityName,
                "corridor": f.corridor or "Outro",
                "averageVehicleSpeed": round(f.averageVehicleSpeed, 1) if f.averageVehicleSpeed is not None else 0.0,
                "intensity": f.intensity or 0,
                "congested": f.congested,
            }
            for f in sorted(
                map_data.trafficFlows,
                key=lambda x: (x.averageVehicleSpeed if x.averageVehicleSpeed is not None else 999.0),
            )
        ]

        severity_counts = Counter(a.severity for a in map_data.alerts)
        alerts_by_severity = [
            {"severity": sev, "count": severity_counts.get(sev, 0)}
            for sev in ("high", "critical", "medium", "low")
            if severity_counts.get(sev, 0) > 0
        ]
        # Inclui severidades fora da lista padrão se existirem
        for sev, count in severity_counts.items():
            if sev not in ("high", "critical", "medium", "low"):
                alerts_by_severity.append({"severity": sev, "count": count})

        rec_status_counts = Counter(r.status for r in recs)
        recs_by_status = [
            {"status": st, "count": rec_status_counts.get(st, 0)}
            for st in ("emAnalise", "aprovada", "rejeitada")
        ]

        rec_scope_counts = Counter(r.scope for r in recs)
        recs_by_scope = [
            {"scope": sc, "label": "Intermunicipal" if sc == "inter" else "Intramunicipal", "count": rec_scope_counts.get(sc, 0)}
            for sc in ("inter", "intra")
        ]

        return IndicatorsResponse(
            totals={
                "reports": len(map_data.citizenReports),
                "approximateReports": approx_reports,
                "alerts": len(map_data.alerts),
                "vehicles": len(map_data.vehicles),
                "delayedVehicles": delayed_buses,
                "trafficSegments": len(map_data.trafficFlows),
                "congestedSegments": congested_segments,
                "avgSpeedKmh": round(sum(speeds) / len(speeds), 1) if speeds else None,
                "br101AvgSpeedKmh": round(sum(br101_speeds) / len(br101_speeds), 1) if br101_speeds else None,
                "recommendationsTotal": len(recs),
                "recommendationsPending": rec_status_counts.get("emAnalise", 0),
                "recommendationsApproved": rec_status_counts.get("aprovada", 0),
                "recommendationsRejected": rec_status_counts.get("rejeitada", 0),
            },
            reportsByTheme=reports_by_theme,
            byMunicipality=by_municipality,
            trafficBySegment=traffic_by_segment,
            alertsBySeverity=alerts_by_severity,
            recommendationsByStatus=recs_by_status,
            recommendationsByScope=recs_by_scope,
            errors=[*map_data.errors, *err_rec],
        )
