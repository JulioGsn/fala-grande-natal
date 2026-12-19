"""Testes do fluxo de aprovação/rejeição atômica, validação JWT Keycloak e auditoria SQLite."""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from app.config import BrokerRegistry, G5Settings, MunicipalityTarget
from app.main import create_app


def _generate_rsa_pair() -> tuple[rsa.RSAPrivateKey, dict]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk_str = RSAAlgorithm.to_jwk(private_key.public_key())
    jwk = json.loads(jwk_str)
    jwk["kid"] = "test-kid-1"
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"
    return private_key, jwk


def _make_token(
    private_key: rsa.RSAPrivateKey,
    *,
    issuer: str = "http://localhost:8080/realms/fala-grande-natal",
    username: str = "gestor.teste",
    roles: list[str] | None = None,
) -> str:
    now = int(time.time())
    payload = {
        "sub": "user-123",
        "iss": issuer,
        "iat": now,
        "exp": now + 300,
        "preferred_username": username,
        "email": f"{username}@fala-grande-natal.local",
        "realm_access": {"roles": roles if roles is not None else ["user"]},
    }
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "test-kid-1"})


def _build_registry() -> BrokerRegistry:
    return BrokerRegistry(
        {
            "parnamirim": MunicipalityTarget(
                key="parnamirim",
                name="Parnamirim",
                slug="Parnamirim",
                broker_url="http://orion-metro:1026",
                tenant="parnamirim",
                center=(-35.263, -5.916),
            ),
            "natal": MunicipalityTarget(
                key="natal",
                name="Natal",
                slug="Natal",
                broker_url="http://orion-natal:1026",
                tenant="natal",
                center=(-35.209, -5.795),
            ),
        }
    )


def _settings(tmp_path: Path, *, auth_enabled: bool = True, required_role: str = "user") -> G5Settings:
    return G5Settings(
        ngsild_context_url="http://g1-context/context.jsonld",
        auth_enabled=auth_enabled,
        keycloak_internal_url="http://keycloak:8080",
        keycloak_public_url="http://localhost:8080",
        keycloak_realm="fala-grande-natal",
        keycloak_client_id="plataforma",
        keycloak_required_role=required_role,
        citizen_response_max_len=400,
        audit_db_path=str(tmp_path / "audit.db"),
    )


def test_approve_requires_jwt_when_auth_enabled(tmp_path: Path) -> None:
    app = create_app(settings=_settings(tmp_path, auth_enabled=True), registry=_build_registry())
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/recommendations/approve",
            json={
                "id": "urn:ngsi-ld:PolicyRecommendation:demo-1",
                "tenant": "parnamirim",
                "citizenResponse": "Resposta válida ao cidadão.",
            },
        )
    assert resp.status_code == 401


def test_approve_blocks_user_without_required_role(tmp_path: Path) -> None:
    priv, jwk = _generate_rsa_pair()
    token = _make_token(priv, roles=["viewer"])
    app = create_app(
        settings=_settings(tmp_path, auth_enabled=True, required_role="gestor"),
        registry=_build_registry(),
    )

    with respx.mock:
        respx.get(
            "http://keycloak:8080/realms/fala-grande-natal/protocol/openid-connect/certs"
        ).mock(return_value=httpx.Response(200, json={"keys": [jwk]}))

        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/recommendations/approve",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "id": "urn:ngsi-ld:PolicyRecommendation:demo-1",
                    "tenant": "parnamirim",
                    "citizenResponse": "Resposta válida ao cidadão.",
                },
            )
    assert resp.status_code == 403


def test_approve_rejects_empty_or_too_long_citizen_response(tmp_path: Path) -> None:
    app = create_app(settings=_settings(tmp_path, auth_enabled=False), registry=_build_registry())
    with TestClient(app) as client:
        r_empty = client.post(
            "/api/v1/recommendations/approve",
            json={
                "id": "urn:ngsi-ld:PolicyRecommendation:demo-1",
                "tenant": "parnamirim",
                "citizenResponse": "   ",
            },
        )
        r_long = client.post(
            "/api/v1/recommendations/approve",
            json={
                "id": "urn:ngsi-ld:PolicyRecommendation:demo-1",
                "tenant": "parnamirim",
                "citizenResponse": "x" * 401,
            },
        )
    assert r_empty.status_code == 422
    assert r_long.status_code == 422


def test_approve_sends_single_atomic_patch_and_records_audit(tmp_path: Path) -> None:
    priv, jwk = _generate_rsa_pair()
    token = _make_token(priv, username="ana.gestora", roles=["user"])
    app = create_app(settings=_settings(tmp_path, auth_enabled=True), registry=_build_registry())
    rec_id = "urn:ngsi-ld:PolicyRecommendation:br101-1"

    with respx.mock(assert_all_called=True) as mock:
        mock.get(
            "http://keycloak:8080/realms/fala-grande-natal/protocol/openid-connect/certs"
        ).mock(return_value=httpx.Response(200, json={"keys": [jwk]}))
        mock.get(f"http://orion-metro:1026/ngsi-ld/v1/entities/{rec_id}").mock(
            return_value=httpx.Response(200, json={"id": rec_id, "type": "PolicyRecommendation"})
        )
        patch_route = mock.patch(f"http://orion-metro:1026/ngsi-ld/v1/entities/{rec_id}").mock(
            return_value=httpx.Response(204)
        )

        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/recommendations/approve",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "id": rec_id,
                    "tenant": "parnamirim",
                    "citizenResponse": "Acidente na BR-101 em atendimento. Use o desvio por Nova Parnamirim.",
                },
            )
            audit_resp = client.get("/api/v1/recommendations/audit")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "aprovada"
    assert body["reviewedBy"] == "ana.gestora"
    assert body["orionStatusCode"] == 204
    assert body["auditId"] >= 1

    # Exatamente UM PATCH /entities/{id} (sem /attrs) contendo status + citizenResponse + @context
    assert len(patch_route.calls) == 1
    patch_req = patch_route.calls[0].request
    assert not patch_req.url.path.endswith("/attrs")
    assert patch_req.headers["NGSILD-Tenant"] == "parnamirim"
    patch_json = json.loads(patch_req.content)
    assert set(patch_json.keys()) == {"status", "citizenResponse", "@context"}
    assert patch_json["status"]["value"] == "aprovada"
    assert "Nova Parnamirim" in patch_json["citizenResponse"]["value"]
    assert patch_json["@context"] == "http://g1-context/context.jsonld"

    # Auditoria SQLite persistida
    assert audit_resp.status_code == 200
    entries = audit_resp.json()
    assert len(entries) == 1
    assert entries[0]["recommendationId"] == rec_id
    assert entries[0]["decision"] == "aprovada"
    assert entries[0]["reviewedBy"] == "ana.gestora"


def test_approve_fails_when_orion_returns_207(tmp_path: Path) -> None:
    app = create_app(settings=_settings(tmp_path, auth_enabled=False), registry=_build_registry())
    rec_id = "urn:ngsi-ld:PolicyRecommendation:br101-207"

    with respx.mock(assert_all_called=True) as mock:
        mock.get(f"http://orion-metro:1026/ngsi-ld/v1/entities/{rec_id}").mock(
            return_value=httpx.Response(200, json={"id": rec_id, "type": "PolicyRecommendation"})
        )
        mock.patch(f"http://orion-metro:1026/ngsi-ld/v1/entities/{rec_id}").mock(
            return_value=httpx.Response(
                207,
                json={
                    "updated": ["status"],
                    "notUpdated": [{"attributeName": "citizenResponse", "reason": "Attribute not found"}],
                },
            )
        )

        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/recommendations/approve",
                json={
                    "id": rec_id,
                    "tenant": "parnamirim",
                    "citizenResponse": "Resposta ao cidadão.",
                },
            )
            audit_resp = client.get("/api/v1/recommendations/audit")

    assert resp.status_code == 502
    assert "207" in resp.json()["detail"]
    assert "notUpdated" in resp.json()["detail"]
    assert audit_resp.json() == []


def test_reject_sends_rejeitada_without_citizen_response(tmp_path: Path) -> None:
    app = create_app(settings=_settings(tmp_path, auth_enabled=False), registry=_build_registry())
    rec_id = "urn:ngsi-ld:PolicyRecommendation:natal-2"

    with respx.mock(assert_all_called=True) as mock:
        mock.get(f"http://orion-natal:1026/ngsi-ld/v1/entities/{rec_id}").mock(
            return_value=httpx.Response(200, json={"id": rec_id, "type": "PolicyRecommendation"})
        )
        patch_route = mock.patch(f"http://orion-natal:1026/ngsi-ld/v1/entities/{rec_id}").mock(
            return_value=httpx.Response(204)
        )

        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/recommendations/reject",
                json={
                    "id": rec_id,
                    "tenant": "natal",
                    "rejectionReason": "Ação já em andamento pela equipe de campo.",
                },
            )

    assert resp.status_code == 200
    assert resp.json()["status"] == "rejeitada"
    assert not patch_route.calls[0].request.url.path.endswith("/attrs")
    patch_json = json.loads(patch_route.calls[0].request.content)
    assert set(patch_json.keys()) == {"status", "@context"}
    assert patch_json["status"]["value"] == "rejeitada"
    assert patch_json["@context"] == "http://g1-context/context.jsonld"
