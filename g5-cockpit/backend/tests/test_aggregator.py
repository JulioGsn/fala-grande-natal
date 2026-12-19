"""Testes de normalização NGSI-LD, KPIs metropolitanos e cliente QuantumLeap."""

from __future__ import annotations

import httpx
import pytest
import respx

from app.clients.orion import OrionClient
from app.clients.quantumleap import QuantumLeapClient
from app.config import BrokerRegistry, G5Settings, MunicipalityTarget
from app.services.aggregator import (
    DataAggregator,
    normalize_citizen_report,
    normalize_recommendation,
    normalize_summary,
)


def _registry() -> BrokerRegistry:
    return BrokerRegistry(
        {
            "natal": MunicipalityTarget(
                key="natal",
                name="Natal",
                slug="Natal",
                broker_url="http://orion-natal:1026",
                tenant="natal",
                center=(-35.209, -5.795),
            ),
            "parnamirim": MunicipalityTarget(
                key="parnamirim",
                name="Parnamirim",
                slug="Parnamirim",
                broker_url="http://orion-metro:1026",
                tenant="parnamirim",
                center=(-35.263, -5.916),
            ),
        }
    )


def test_citizen_report_approximate_location_flag() -> None:
    reg = _registry()
    approx = normalize_citizen_report(
        {
            "id": "urn:ngsi-ld:CitizenReport:a1",
            "type": "CitizenReport",
            "_tenant": "natal",
            "_municipality": "natal",
            "theme": {"type": "Property", "value": "transito"},
            "description": {"type": "Property", "value": "Trânsito parado"},
            "channel": {"type": "Property", "value": "fediverse"},
            "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Natal"},
            "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.209, -5.795]}},
        },
        reg,
    )
    assert approx.approximateLocation is True

    exact = normalize_citizen_report(
        {
            "id": "urn:ngsi-ld:CitizenReport:a2",
            "type": "CitizenReport",
            "_tenant": "parnamirim",
            "_municipality": "parnamirim",
            "theme": {"type": "Property", "value": "transito"},
            "description": {"type": "Property", "value": "Acidente na BR-101"},
            "channel": {"type": "Property", "value": "fediverse"},
            "address_string": {"type": "Property", "value": "BR-101 sentido Natal"},
            "refRoadSegment": {"type": "Relationship", "object": "urn:ngsi-ld:RoadSegment:Parnamirim:BR101"},
            "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
            "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.250, -5.900]}},
        },
        reg,
    )
    assert exact.approximateLocation is False


def test_recommendation_normalizes_fallback_affected_municipalities() -> None:
    reg = _registry()
    rec = normalize_recommendation(
        {
            "id": "urn:ngsi-ld:PolicyRecommendation:r1",
            "type": "PolicyRecommendation",
            "_tenant": "natal",
            "_municipality": "natal",
            "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Natal"},
            "scope": {"type": "Property", "value": "intra"},
            "summary": {"type": "Property", "value": "Ajustar semáforo"},
            "status": {"type": "Property", "value": "emAnalise"},
            "evidence": {"type": "Property", "value": ["ev1"]},
        },
        reg,
    )
    assert rec.affectedMunicipalities == ["urn:ngsi-ld:Municipality:Natal"]
    assert rec.municipality == "natal"
    assert rec.evidence == ["ev1"]


def test_recommendation_handles_single_string_evidence_and_missing_scope() -> None:
    reg = _registry()
    rec = normalize_recommendation(
        {
            "id": "urn:ngsi-ld:PolicyRecommendation:r2",
            "type": "PolicyRecommendation",
            "_tenant": "parnamirim",
            "_municipality": "parnamirim",
            "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
            "summary": {"type": "Property", "value": "Sem scope"},
            "status": {"type": "Property", "value": "emAnalise"},
            "evidence": {"type": "Property", "value": "Única evidência em string"},
        },
        reg,
    )
    assert rec.scope == "intra"
    assert rec.evidence == ["Única evidência em string"]


@pytest.mark.asyncio
async def test_indicators_aggregate_kpis_across_tenants() -> None:
    reg = _registry()
    settings = G5Settings()
    orion = OrionClient(settings, reg)
    aggregator = DataAggregator(orion, reg)

    def handler(request: httpx.Request) -> httpx.Response:
        etype = request.url.params.get("type")
        tenant = request.headers.get("NGSILD-Tenant")
        if etype == "CitizenReport" and tenant == "natal":
            return httpx.Response(200, json=[{
                "id": "urn:ngsi-ld:CitizenReport:1",
                "type": "CitizenReport",
                "theme": {"type": "Property", "value": "transito"},
                "description": {"type": "Property", "value": "Congestionamento"},
                "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Natal"},
                "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.209, -5.795]}},
            }])
        if etype == "TrafficFlowObserved" and tenant == "parnamirim":
            return httpx.Response(200, json=[{
                "id": "urn:ngsi-ld:TrafficFlowObserved:br101-p",
                "type": "TrafficFlowObserved",
                "name": {"type": "Property", "value": "BR-101 Parnamirim"},
                "corridor": {"type": "Property", "value": "BR-101"},
                "averageVehicleSpeed": {"type": "Property", "value": 15.0},
                "intensity": {"type": "Property", "value": 900},
                "congested": {"type": "Property", "value": True},
                "location": {"type": "GeoProperty", "value": {"type": "LineString", "coordinates": [[-35.26, -5.91], [-35.23, -5.86]]}},
            }])
        if etype == "Vehicle" and tenant == "parnamirim":
            return httpx.Response(200, json=[{
                "id": "urn:ngsi-ld:Vehicle:bus1",
                "type": "Vehicle",
                "name": {"type": "Property", "value": "Linha 54"},
                "delaySeconds": {"type": "Property", "value": 600},
                "serviceStatus": {"type": "Property", "value": "delayed"},
                "corridor": {"type": "Property", "value": "BR-101"},
                "location": {"type": "GeoProperty", "value": {"type": "Point", "coordinates": [-35.25, -5.89]}},
            }])
        if etype == "PolicyRecommendation" and tenant == "parnamirim":
            return httpx.Response(200, json=[{
                "id": "urn:ngsi-ld:PolicyRecommendation:p1",
                "type": "PolicyRecommendation",
                "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
                "scope": {"type": "Property", "value": "inter"},
                "summary": {"type": "Property", "value": "Ação BR-101"},
                "status": {"type": "Property", "value": "emAnalise"},
                "evidence": {"type": "Property", "value": ["alerta"]},
            }])
        return httpx.Response(200, json=[])

    with respx.mock:
        respx.get("http://orion-natal:1026/ngsi-ld/v1/entities").mock(side_effect=handler)
        respx.get("http://orion-metro:1026/ngsi-ld/v1/entities").mock(side_effect=handler)
        indicators = await aggregator.get_indicators()

    await orion.close()

    assert indicators.totals["reports"] == 1
    assert indicators.totals["approximateReports"] == 1
    assert indicators.totals["br101AvgSpeedKmh"] == 15.0
    assert indicators.totals["congestedSegments"] == 1
    assert indicators.totals["delayedVehicles"] == 1
    assert indicators.totals["recommendationsPending"] == 1


@pytest.mark.asyncio
async def test_quantumleap_client_sends_fiware_service_and_handles_404() -> None:
    client = QuantumLeapClient(G5Settings(quantumleap_url="http://quantumleap:8668"))

    with respx.mock(assert_all_called=True) as mock:
        ok_route = mock.get(
            "http://quantumleap:8668/v2/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs/temperature"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "index": ["2026-12-18T10:00:00Z", "2026-12-18T10:05:00Z"],
                    "values": [28.5, 29.1],
                },
            )
        )
        miss_route = mock.get(
            "http://quantumleap:8668/v2/entities/urn:ngsi-ld:Missing:1/attrs/speed"
        ).mock(return_value=httpx.Response(404))

        pts = await client.get_entity_attr_series("natal", "urn:ngsi-ld:WeatherObserved:Natal:downtown", "temperature")
        empty = await client.get_entity_attr_series("parnamirim", "urn:ngsi-ld:Missing:1", "speed")

    await client.close()

    assert ok_route.calls[0].request.headers["Fiware-Service"] == "natal"
    assert miss_route.calls[0].request.headers["Fiware-Service"] == "parnamirim"
    assert len(pts) == 2
    assert pts[1]["value"] == 29.1
    assert empty == []


@pytest.mark.asyncio
async def test_summary_uses_municipality_centroid_and_is_returned_in_map_entities() -> None:
    reg = _registry()
    summary = normalize_summary(
        {
            "id": "urn:ngsi-ld:DiscussionSummary:G4:abc123",
            "type": "DiscussionSummary",
            "_tenant": "natal",
            "_municipality": "natal",
            "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Natal"},
            "summary": {"type": "Property", "value": "Padrão recorrente na BR-101 em Natal."},
        },
        reg,
    )
    assert summary.coordinates == [-35.209, -5.795]

    orion = OrionClient(G5Settings(), reg)
    aggregator = DataAggregator(orion, reg)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("type") == "DiscussionSummary" and request.headers.get("NGSILD-Tenant") == "natal":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "urn:ngsi-ld:DiscussionSummary:G4:abc123",
                        "type": "DiscussionSummary",
                        "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Natal"},
                        "summary": {"type": "Property", "value": "Padrão recorrente na BR-101 em Natal."},
                    }
                ],
            )
        return httpx.Response(200, json=[])

    with respx.mock:
        respx.get("http://orion-natal:1026/ngsi-ld/v1/entities").mock(side_effect=handler)
        respx.get("http://orion-metro:1026/ngsi-ld/v1/entities").mock(side_effect=handler)
        map_resp = await aggregator.get_map_entities()

    await orion.close()

    assert len(map_resp.discussionSummaries) == 1
    assert map_resp.discussionSummaries[0].coordinates == [-35.209, -5.795]
    assert "BR-101" in map_resp.discussionSummaries[0].summary
