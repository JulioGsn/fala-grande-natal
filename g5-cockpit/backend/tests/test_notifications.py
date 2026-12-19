"""Testes de Subscriptions NGSI-LD (DiscussionSummary), webhook receptor e broadcast SSE."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import BrokerRegistry, G5Settings, MunicipalityTarget
from app.main import create_app
from app.services.notifications import NotificationHub, subscription_id_for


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


def _settings(tmp_path: Path, *, webhook_url: str | None = None) -> G5Settings:
    return G5Settings(
        ngsild_context_url="http://g1-context/context.jsonld",
        auth_enabled=False,
        audit_db_path=str(tmp_path / "audit.db"),
        g5_public_webhook_url=webhook_url,
        g5_auto_register_subscriptions=False,
        g5_subscription_types="DiscussionSummary",
    )


def test_register_subscriptions_requires_public_url(tmp_path: Path) -> None:
    app = create_app(settings=_settings(tmp_path, webhook_url=None), registry=_build_registry())
    with TestClient(app) as client:
        resp = client.post("/api/v1/subscriptions/register", json={})
    assert resp.status_code == 400
    assert "G5_PUBLIC_WEBHOOK_URL" in resp.json()["detail"]


def test_register_subscriptions_creates_g5_prefixed_subs_in_all_tenants(tmp_path: Path) -> None:
    app = create_app(
        settings=_settings(tmp_path, webhook_url="https://g5-demo.app.github.dev"),
        registry=_build_registry(),
    )

    with respx.mock(assert_all_called=True) as mock:
        del_natal = mock.delete(
            f"http://orion-natal:1026/ngsi-ld/v1/subscriptions/{subscription_id_for('natal')}"
        ).mock(return_value=httpx.Response(404))
        post_natal = mock.post("http://orion-natal:1026/ngsi-ld/v1/subscriptions/").mock(
            return_value=httpx.Response(201)
        )
        del_parn = mock.delete(
            f"http://orion-metro:1026/ngsi-ld/v1/subscriptions/{subscription_id_for('parnamirim')}"
        ).mock(return_value=httpx.Response(204))
        post_parn = mock.post("http://orion-metro:1026/ngsi-ld/v1/subscriptions/").mock(
            return_value=httpx.Response(201)
        )

        with TestClient(app) as client:
            resp = client.post("/api/v1/subscriptions/register", json={})

    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["endpointUri"] == "https://g5-demo.app.github.dev/api/v1/notifications"
    assert len(body["results"]) == 2
    assert del_natal.called and del_parn.called

    for route, tenant in ((post_natal, "natal"), (post_parn, "parnamirim")):
        req = route.calls[0].request
        assert req.headers["NGSILD-Tenant"] == tenant
        sent = json.loads(req.content)
        assert sent["id"] == f"urn:ngsi-ld:Subscription:g5-discussion-summary-{tenant}"
        assert sent["entities"] == [{"type": "DiscussionSummary"}]
        assert sent["notification"]["endpoint"]["uri"] == "https://g5-demo.app.github.dev/api/v1/notifications"
        assert sent["@context"] == "http://g1-context/context.jsonld"


def test_webhook_receives_discussion_summary_and_infers_tenant(tmp_path: Path) -> None:
    app = create_app(settings=_settings(tmp_path), registry=_build_registry())
    with TestClient(app) as client:
        hub: NotificationHub = app.state.notifications
        stream_q = hub.subscribe_stream()

        # 1) Sem header NGSILD-Tenant — infere pelo sufixo do subscriptionId
        r1 = client.post(
            "/api/v1/notifications",
            json={
                "subscriptionId": "urn:ngsi-ld:Subscription:g5-discussion-summary-parnamirim",
                "notifiedAt": "2026-12-19T00:10:00Z",
                "data": [
                    {
                        "id": "urn:ngsi-ld:DiscussionSummary:g4-br101-1",
                        "type": "DiscussionSummary",
                        "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Parnamirim"},
                        "scope": {"type": "Property", "value": "inter"},
                        "corridor": {"type": "Property", "value": "BR-101"},
                        "summary": {"type": "Property", "value": "Fila intensa na BR-101 sentido Natal."},
                    }
                ],
            },
        )
        # 2) Com header NGSILD-Tenant explícito
        r2 = client.post(
            "/api/v1/notifications",
            headers={"NGSILD-Tenant": "natal"},
            json={
                "subscriptionId": "urn:ngsi-ld:Subscription:g5-discussion-summary-natal",
                "data": [
                    {
                        "id": "urn:ngsi-ld:DiscussionSummary:g4-natal-1",
                        "type": "DiscussionSummary",
                        "municipality": {"type": "Relationship", "object": "urn:ngsi-ld:Municipality:Natal"},
                        "scope": {"type": "Property", "value": "intra"},
                        "summary": {"type": "Property", "value": "Semáforo lento na Prudente de Morais."},
                    }
                ],
            },
        )

        recent = client.get("/api/v1/notifications/recent")

        assert r1.status_code == 200
        assert r1.json()["processed"] == 1
        assert r1.json()["events"][0]["tenant"] == "parnamirim"
        assert r1.json()["events"][0]["corridor"] == "BR-101"

        assert r2.status_code == 200
        assert r2.json()["events"][0]["tenant"] == "natal"

        assert recent.status_code == 200
        assert recent.json()["count"] == 2
        assert recent.json()["items"][0]["entityId"] == "urn:ngsi-ld:DiscussionSummary:g4-natal-1"

        # Verifica broadcast nas queues SSE
        ev1 = stream_q.get_nowait()
        ev2 = stream_q.get_nowait()
        assert ev1["tenant"] == "parnamirim"
        assert ev2["tenant"] == "natal"
        hub.unsubscribe_stream(stream_q)


def test_unregister_subscriptions_deletes_g5_subs(tmp_path: Path) -> None:
    app = create_app(settings=_settings(tmp_path), registry=_build_registry())
    with respx.mock(assert_all_called=True) as mock:
        mock.delete(
            f"http://orion-natal:1026/ngsi-ld/v1/subscriptions/{subscription_id_for('natal')}"
        ).mock(return_value=httpx.Response(204))
        mock.delete(
            f"http://orion-metro:1026/ngsi-ld/v1/subscriptions/{subscription_id_for('parnamirim')}"
        ).mock(return_value=httpx.Response(404))

        with TestClient(app) as client:
            resp = client.delete("/api/v1/subscriptions")

    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    assert len(resp.json()["results"]) == 2
