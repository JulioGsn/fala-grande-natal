"""Testes do cliente NGSI-LD multi-tenant (headers, local=true, resiliência e PATCH)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from app.clients.orion import OrionClient
from app.config import BrokerRegistry, G5Settings, MunicipalityTarget
from app.scripts.seed_demo_recommendations import _demo_entities


def _build_registry() -> BrokerRegistry:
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


def _build_settings() -> G5Settings:
    return G5Settings(ngsild_context_url="http://g1-context/context.jsonld")


@pytest.mark.asyncio
async def test_fetch_entities_sends_required_ngsi_ld_headers() -> None:
    registry = _build_registry()
    settings = _build_settings()
    client = OrionClient(settings, registry)

    with respx.mock(assert_all_called=True) as mock:
        natal_route = mock.get("http://orion-natal:1026/ngsi-ld/v1/entities").mock(
            return_value=httpx.Response(
                200,
                json=[{"id": "urn:ngsi-ld:Alert:1", "type": "Alert"}],
            )
        )
        metro_route = mock.get("http://orion-metro:1026/ngsi-ld/v1/entities").mock(
            return_value=httpx.Response(
                200,
                json=[{"id": "urn:ngsi-ld:Alert:2", "type": "Alert"}],
            )
        )

        entities, errors = await client.fetch_entities_all_tenants("Alert")

    await client.close()

    assert errors == []
    assert len(entities) == 2
    assert {e["_tenant"] for e in entities} == {"natal", "parnamirim"}

    for route, expected_tenant in ((natal_route, "natal"), (metro_route, "parnamirim")):
        req = route.calls[0].request
        assert req.headers["NGSILD-Tenant"] == expected_tenant
        assert req.headers["Accept"] == "application/ld+json"
        assert "http://g1-context/context.jsonld" in req.headers["Link"]
        assert "localhost:8008" not in req.headers["Link"]
        assert req.url.params["local"] == "true"
        assert req.url.params["type"] == "Alert"


@pytest.mark.asyncio
async def test_fetch_entities_is_resilient_to_partial_broker_failure() -> None:
    registry = _build_registry()
    client = OrionClient(_build_settings(), registry)

    with respx.mock:
        mock_natal = respx.get("http://orion-natal:1026/ngsi-ld/v1/entities")
        mock_natal.mock(
            return_value=httpx.Response(
                200,
                json=[{"id": "urn:ngsi-ld:CitizenReport:1", "type": "CitizenReport"}],
            )
        )
        respx.get("http://orion-metro:1026/ngsi-ld/v1/entities").mock(
            side_effect=httpx.ConnectError("orion-metro offline")
        )

        entities, errors = await client.fetch_entities_all_tenants("CitizenReport")

    await client.close()

    assert len(entities) == 1
    assert entities[0]["_tenant"] == "natal"
    assert len(errors) == 1
    assert errors[0]["tenant"] == "parnamirim"


@pytest.mark.asyncio
async def test_patch_entity_attrs_includes_context_and_tenant() -> None:
    registry = _build_registry()
    client = OrionClient(_build_settings(), registry)

    with respx.mock(assert_all_called=True) as mock:
        route = mock.patch(
            "http://orion-metro:1026/ngsi-ld/v1/entities/urn:ngsi-ld:PolicyRecommendation:1"
        ).mock(return_value=httpx.Response(204))

        ok, status_code, err = await client.patch_entity_attrs(
            "parnamirim",
            "urn:ngsi-ld:PolicyRecommendation:1",
            {
                "status": {"type": "Property", "value": "aprovada"},
                "citizenResponse": {"type": "Property", "value": "Resposta aprovada."},
            },
        )

    await client.close()

    assert ok is True
    assert status_code == 204
    assert err is None

    req = route.calls[0].request
    assert not req.url.path.endswith("/attrs")
    assert req.headers["NGSILD-Tenant"] == "parnamirim"
    assert req.headers["Content-Type"] == "application/ld+json"
    body = json.loads(req.content)
    assert body["@context"] == "http://g1-context/context.jsonld"
    assert body["status"]["value"] == "aprovada"
    assert body["citizenResponse"]["value"] == "Resposta aprovada."


@pytest.mark.asyncio
async def test_patch_treats_207_as_failure() -> None:
    registry = _build_registry()
    client = OrionClient(_build_settings(), registry)

    with respx.mock(assert_all_called=True) as mock:
        mock.patch(
            "http://orion-metro:1026/ngsi-ld/v1/entities/urn:ngsi-ld:PolicyRecommendation:1"
        ).mock(
            return_value=httpx.Response(
                207,
                json={
                    "updated": ["status"],
                    "notUpdated": [{"attributeName": "citizenResponse", "reason": "Attribute not found"}],
                },
            )
        )

        ok, status_code, err = await client.patch_entity_attrs(
            "parnamirim",
            "urn:ngsi-ld:PolicyRecommendation:1",
            {
                "status": {"type": "Property", "value": "aprovada"},
                "citizenResponse": {"type": "Property", "value": "Texto."},
            },
        )

    await client.close()

    assert ok is False
    assert status_code == 207
    assert err is not None
    assert "notUpdated" in err


def test_default_brokers_yaml_points_to_codespace() -> None:
    brokers_path = Path("/app/config/brokers.yaml")
    registry = BrokerRegistry.from_yaml(brokers_path)

    natal_url = "https://redesigned-potato-76vqg5r4x5cg5p-1026.app.github.dev"
    metro_url = "https://redesigned-potato-76vqg5r4x5cg5p-1027.app.github.dev"

    assert registry.target_for("natal").broker_url == natal_url
    for tenant in ("parnamirim", "saogoncalo", "macaiba", "extremoz"):
        assert registry.target_for(tenant).broker_url == metro_url


def test_broker_registry_supports_env_overrides() -> None:
    brokers_path = Path("/app/config/brokers.yaml")
    registry = BrokerRegistry.from_yaml(
        brokers_path,
        orion_natal_url="http://orion-natal:1026/",
        orion_metro_url="http://orion-metro:1026/",
    )

    assert registry.target_for("natal").broker_url == "http://orion-natal:1026"
    for tenant in ("parnamirim", "saogoncalo", "macaiba", "extremoz"):
        assert registry.target_for(tenant).broker_url == "http://orion-metro:1026"


def test_demo_seed_entities_use_g5_prefix_and_contract_context() -> None:
    context_url = "http://g1-context/context.jsonld"
    entities = _demo_entities(context_url)

    assert len(entities) >= 1
    for _tenant, entity in entities:
        entity_id = entity["id"]
        parts = entity_id.split(":")
        assert len(parts) >= 4
        assert parts[3].startswith("g5-"), f"ID sem prefixo g5-: {entity_id}"
        assert entity["@context"] == context_url
