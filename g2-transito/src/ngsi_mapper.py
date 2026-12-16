"""
Adaptador de contrato NGSI-LD (FIWARE Smart Data Models) para o módulo G2,
alinhado ao contrato/context.jsonld e às entidades base do G1.

Principais convenções alinhadas ao G1:
- @context carregado diretamente de contrato/context.jsonld.
- municipality modelado como Relationship -> urn:ngsi-ld:Municipality:<Slug>
  (mesmo padrão adotado pelo G1 nos schemas da turma).
- refRoadSegment apontando para os URNs de RoadSegment semeados pelo G1
  (ex.: urn:ngsi-ld:RoadSegment:Natal:BR101 e urn:ngsi-ld:RoadSegment:Parnamirim:BR101).
"""

from datetime import datetime, timezone
from typing import Any

from src.config import G2Settings
from src.corridors import BusState, RoadSegmentSpec, RouteSpec, StopSpec


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _prop(value: Any, observed_at: str | None = None, unit_code: str | None = None) -> dict[str, Any]:
    prop: dict[str, Any] = {"type": "Property", "value": value}
    if observed_at:
        prop["observedAt"] = observed_at
    if unit_code:
        prop["unitCode"] = unit_code
    return prop


def _rel(target_urn: str) -> dict[str, Any]:
    return {"type": "Relationship", "object": target_urn}


def _point(lon: float, lat: float) -> dict[str, Any]:
    return {
        "type": "GeoProperty",
        "value": {
            "type": "Point",
            "coordinates": [round(lon, 6), round(lat, 6)],
        },
    }


def _linestring(coords: list[list[float]]) -> dict[str, Any]:
    return {
        "type": "GeoProperty",
        "value": {
            "type": "LineString",
            "coordinates": coords,
        },
    }


def map_gtfs_stop(stop: StopSpec, settings: G2Settings) -> dict[str, Any]:
    return {
        "id": f"urn:ngsi-ld:GtfsStop:{stop.stop_id}",
        "type": "GtfsStop",
        "code": _prop(stop.code),
        "name": _prop(stop.name),
        "municipality": _rel(settings.municipality_urn(stop.municipality)),
        "location": _point(stop.lon, stop.lat),
        "@context": settings.ngsi_context,
    }


def map_gtfs_route(route: RouteSpec, settings: G2Settings) -> dict[str, Any]:
    return {
        "id": f"urn:ngsi-ld:GtfsRoute:{route.route_id}",
        "type": "GtfsRoute",
        "shortName": _prop(route.short_name),
        "name": _prop(route.name),
        "description": _prop(route.description),
        "routeType": _prop("3"),  # GTFS: 3 = Bus
        "routeColor": _prop(route.route_color),
        "operatedBy": _prop(route.operated_by),
        "corridor": _prop(route.corridor),
        "municipality": _rel(settings.municipality_urn(route.owner_municipality)),
        "@context": settings.ngsi_context,
    }


def map_vehicle(bus: BusState, settings: G2Settings, observed_at: str | None = None) -> dict[str, Any]:
    ts = observed_at or utc_now_iso()
    lon, lat, current_mun = bus.route.waypoints[bus.waypoint_index]
    service_status = "delayed" if bus.delay_seconds >= 300 else "onRoute"

    return {
        "id": f"urn:ngsi-ld:Vehicle:{bus.vehicle_id}",
        "type": "Vehicle",
        "name": _prop(f"Ônibus {bus.route.short_name} ({bus.plate})"),
        "vehicleType": _prop("bus"),
        "category": _prop(["public"]),
        "speed": _prop(round(bus.speed_kmh, 1), observed_at=ts, unit_code="KMH"),
        "serviceStatus": _prop(service_status, observed_at=ts),
        "delaySeconds": _prop(int(bus.delay_seconds), observed_at=ts, unit_code="SEC"),
        "occupancyStatus": _prop(bus.occupancy_status, observed_at=ts),
        "municipality": _rel(settings.municipality_urn(current_mun)),
        "corridor": _prop(bus.route.corridor),
        "refRoute": _rel(f"urn:ngsi-ld:GtfsRoute:{bus.route.route_id}"),
        "location": _point(lon, lat),
        "@context": settings.ngsi_context,
    }


def map_traffic_flow(
    segment: RoadSegmentSpec,
    avg_speed_kmh: float,
    intensity: int,
    occupancy: float,
    congested: bool,
    settings: G2Settings,
    observed_at: str | None = None,
) -> dict[str, Any]:
    ts = observed_at or utc_now_iso()
    return {
        "id": f"urn:ngsi-ld:TrafficFlowObserved:{segment.segment_id}",
        "type": "TrafficFlowObserved",
        "name": _prop(segment.name),
        "corridor": _prop(segment.corridor),
        "municipality": _rel(settings.municipality_urn(segment.municipality)),
        "refRoadSegment": _rel(segment.road_segment_urn),
        "averageVehicleSpeed": _prop(round(avg_speed_kmh, 1), observed_at=ts, unit_code="KMH"),
        "intensity": _prop(int(intensity), observed_at=ts),
        "occupancy": _prop(round(occupancy, 2), observed_at=ts),
        "congested": _prop(bool(congested), observed_at=ts),
        "dateObserved": _prop(ts),
        "location": _linestring(segment.coordinates),
        "@context": settings.ngsi_context,
    }


def map_alert(
    alert_id: str,
    sub_category: str,
    severity: str,
    description: str,
    municipality: str,
    corridor: str,
    lon: float,
    lat: float,
    settings: G2Settings,
    road_segment_urn: str | None = None,
    issued_at: str | None = None,
) -> dict[str, Any]:
    ts = issued_at or utc_now_iso()
    entity: dict[str, Any] = {
        "id": f"urn:ngsi-ld:Alert:{alert_id}",
        "type": "Alert",
        "category": _prop("traffic"),
        "subCategory": _prop(sub_category),
        "severity": _prop(severity),
        "description": _prop(description),
        "alertSource": _prop("G2-TrafficSimulator"),
        "corridor": _prop(corridor),
        "municipality": _rel(settings.municipality_urn(municipality)),
        "dateIssued": _prop(ts),
        "location": _point(lon, lat),
        "@context": settings.ngsi_context,
    }
    if road_segment_urn:
        entity["refRoadSegment"] = _rel(road_segment_urn)
    return entity
