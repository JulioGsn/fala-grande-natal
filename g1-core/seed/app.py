#!/usr/bin/env python3
"""Seed G1: entidades base, federação e subscriptions QuantumLeap."""

from __future__ import annotations

import os
import sys
import time
from typing import Any

import requests

CONTEXT = os.environ.get(
    "NGSILD_CONTEXT_URL",
    "http://g1-context/context.jsonld",
)
ORION_NATAL = os.environ.get("ORION_NATAL", "http://orion-natal:1026").rstrip("/")
ORION_METRO = os.environ.get("ORION_METRO", "http://orion-metro:1026").rstrip("/")
QUANTUMLEAP = os.environ.get("QUANTUMLEAP", "http://quantumleap:8668").rstrip("/")
CRATE = os.environ.get("CRATE_URL", "http://crate-db:4200").rstrip("/")

TENANTS: dict[str, dict[str, Any]] = {
    "natal": {
        "broker": "natal",
        "name": "Natal",
        "slug": "Natal",
        "coords": [-35.209, -5.795],
    },
    "parnamirim": {
        "broker": "metro",
        "name": "Parnamirim",
        "slug": "Parnamirim",
        "coords": [-35.263, -5.916],
    },
    "saogoncalo": {
        "broker": "metro",
        "name": "São Gonçalo do Amarante",
        "slug": "SaoGoncalo",
        "coords": [-35.329, -5.783],
    },
    "macaiba": {
        "broker": "metro",
        "name": "Macaíba",
        "slug": "Macaiba",
        "coords": [-35.354, -5.858],
    },
    "extremoz": {
        "broker": "metro",
        "name": "Extremoz",
        "slug": "Extremoz",
        "coords": [-35.307, -5.707],
    },
}

# Sem CitizenReport: relato de cidadão não atravessa de um broker para o outro.
# Isso só tira o relato da consulta por tipo; a consulta por id ainda atravessa (Orion-LD 1.14), e quem decide acesso é o PEP.
FED_TYPES = [
    "Municipality",
    "RoadSegment",
    "WeatherObserved",
    "DiscussionSummary",
    "PolicyRecommendation",
    "Alert",
    "TrafficFlowObserved",
    "Vehicle",
    "GtfsRoute",
    "GtfsStop",
]

SEED_TYPES = ["Municipality", "RoadSegment", "WeatherObserved"]

QL_TYPES = [
    "Municipality",
    "RoadSegment",
    "WeatherObserved",
    "TrafficFlowObserved",
    "Vehicle",
    "Alert",
    "GtfsRoute",
    "GtfsStop",
    "CitizenReport",
    "DiscussionSummary",
    "PolicyRecommendation",
]


def wait_http(url: str, timeout: float = 180.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(url, timeout=5)
            if r.status_code < 500:
                print(f"ready {url} -> {r.status_code}", flush=True)
                return
        except requests.RequestException as exc:
            print(f"waiting {url}: {exc}", flush=True)
        time.sleep(2)
    raise RuntimeError(f"timeout waiting for {url}")


def headers(tenant: str | None = None) -> dict[str, str]:
    h = {
        "Content-Type": "application/ld+json",
        "Accept": "application/ld+json",
    }
    if tenant:
        h["NGSILD-Tenant"] = tenant
    return h


def broker_for(tenant: str) -> str:
    meta = TENANTS[tenant]
    return ORION_NATAL if meta["broker"] == "natal" else ORION_METRO


def prop(value: Any) -> dict[str, Any]:
    return {"type": "Property", "value": value}


def geo(coords: list[float]) -> dict[str, Any]:
    return {
        "type": "GeoProperty",
        "value": {"type": "Point", "coordinates": coords},
    }


def upsert_entity(base: str, tenant: str, entity: dict[str, Any]) -> None:
    entity_id = entity["id"]
    status, body = request(base, "POST", "/ngsi-ld/v1/entities/", entity, tenant)
    if status in (201, 204):
        print(f"created {entity_id} @{tenant}", flush=True)
        return
    if status == 409:
        attrs = {k: v for k, v in entity.items() if k not in ("id", "type", "@context")}
        status2, body2 = request(
            base,
            "PATCH",
            f"/ngsi-ld/v1/entities/{entity_id}/attrs",
            {**attrs, "@context": CONTEXT},
            tenant,
        )
        if status2 in (204, 207):
            print(f"updated {entity_id} @{tenant}", flush=True)
            return
        print(f"patch failed {entity_id}: {status2} {body2}", flush=True)
        return
    print(f"create failed {entity_id}: {status} {body}", flush=True)


def request(
    base: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    tenant: str | None = None,
) -> tuple[int, str]:
    url = f"{base}{path}"
    r = requests.request(
        method,
        url,
        headers=headers(tenant),
        json=payload,
        timeout=30,
    )
    return r.status_code, r.text[:500]


def delete_if_exists(base: str, path: str, tenant: str | None = None) -> None:
    requests.delete(f"{base}{path}", headers=headers(tenant), timeout=15)


def register_csource(
    on_base: str,
    reg_id: str,
    endpoint: str,
    types: list[str],
    description: str,
    tenant: str,
) -> None:
    # CSR precisa viver no mesmo NGSILD-Tenant da consulta; senão a federação não dispara.
    delete_if_exists(on_base, f"/ngsi-ld/v1/csourceRegistrations/{reg_id}", tenant)
    # limpa registro antigo no tenant padrão (seed anterior)
    delete_if_exists(on_base, f"/ngsi-ld/v1/csourceRegistrations/{reg_id}")
    payload = {
        "id": reg_id,
        "type": "ContextSourceRegistration",
        "description": description,
        "mode": "inclusive",
        "operations": ["federationOps"],
        "information": [{"entities": [{"type": t} for t in types]}],
        "endpoint": endpoint,
        "@context": CONTEXT,
    }
    status, body = request(on_base, "POST", "/ngsi-ld/v1/csourceRegistrations/", payload, tenant)
    if status in (201, 204):
        print(f"registered {reg_id} @{tenant} -> {endpoint}", flush=True)
        return
    print(f"registration failed {reg_id} @{tenant}: {status} {body}", flush=True)


def ensure_ql_subscription(base: str, tenant: str, sub_id: str) -> None:
    delete_if_exists(base, f"/ngsi-ld/v1/subscriptions/{sub_id}", tenant)
    payload = {
        "id": sub_id,
        "type": "Subscription",
        "description": f"QuantumLeap history for {tenant}",
        "entities": [{"type": t} for t in QL_TYPES],
        "notification": {
            "format": "normalized",
            "endpoint": {
                "uri": f"{QUANTUMLEAP}/v2/notify",
                "accept": "application/json",
            },
        },
        "@context": CONTEXT,
    }
    status, body = request(base, "POST", "/ngsi-ld/v1/subscriptions/", payload, tenant)
    if status in (201, 204):
        print(f"subscription {sub_id} @{tenant}", flush=True)
        return
    print(f"subscription failed {sub_id}: {status} {body}", flush=True)


def seed_tenant(tenant: str, meta: dict[str, Any]) -> None:
    base = broker_for(tenant)
    slug = meta["slug"]
    coords = meta["coords"]
    municipality_id = f"urn:ngsi-ld:Municipality:{slug}"

    upsert_entity(
        base,
        tenant,
        {
            "id": municipality_id,
            "type": "Municipality",
            "name": prop(meta["name"]),
            "location": geo(coords),
            "@context": CONTEXT,
        },
    )
    upsert_entity(
        base,
        tenant,
        {
            "id": f"urn:ngsi-ld:RoadSegment:{slug}:BR101",
            "type": "RoadSegment",
            "name": prop(f"BR-101 · {meta['name']}"),
            "location": geo(coords),
            "municipality": {
                "type": "Relationship",
                "object": municipality_id,
            },
            "@context": CONTEXT,
        },
    )
    upsert_entity(
        base,
        tenant,
        {
            "id": f"urn:ngsi-ld:WeatherObserved:{slug}:downtown",
            "type": "WeatherObserved",
            "dateObserved": prop("2026-12-15T12:00:00Z"),
            "temperature": prop(28.5),
            "location": geo(coords),
            "@context": CONTEXT,
        },
    )


def main() -> int:
    wait_http(f"{ORION_NATAL}/version")
    wait_http(f"{ORION_METRO}/version")
    wait_http(f"{QUANTUMLEAP}/version")
    # QuantumLeap responde /version mesmo sem CrateDB; sem ele as notificações falham e o Orion pausa a subscription.
    wait_http(f"{CRATE}/")
    wait_http(CONTEXT)

    for tenant, meta in TENANTS.items():
        seed_tenant(tenant, meta)
        ensure_ql_subscription(
            broker_for(tenant),
            tenant,
            f"urn:ngsi-ld:Subscription:QL:{meta['slug']}",
        )

    metro_tenants = [t for t, m in TENANTS.items() if m["broker"] == "metro"]
    # No broker Natal: CSR por tenant da Metro, para consulta NGSILD-Tenant:<metro> federar.
    for tenant in metro_tenants:
        register_csource(
            ORION_NATAL,
            f"urn:ngsi-ld:ContextSourceRegistration:MetroOnNatal:{tenant}",
            ORION_METRO,
            FED_TYPES,
            f"Broker Metro ({tenant}) visto a partir de Natal",
            tenant,
        )
    # No broker Metro: CSR no tenant natal, para consulta NGSILD-Tenant:natal federar.
    register_csource(
        ORION_METRO,
        "urn:ngsi-ld:ContextSourceRegistration:NatalOnMetro",
        ORION_NATAL,
        FED_TYPES,
        "Broker Natal visto a partir da Metro",
        "natal",
    )
    # remove CSRs antigas sem tenant (seed v1)
    delete_if_exists(ORION_NATAL, "/ngsi-ld/v1/csourceRegistrations/urn:ngsi-ld:ContextSourceRegistration:MetroOnNatal")
    delete_if_exists(ORION_METRO, "/ngsi-ld/v1/csourceRegistrations/urn:ngsi-ld:ContextSourceRegistration:NatalOnMetro")

    # dispara histórico no QL
    requests.patch(
        f"{ORION_NATAL}/ngsi-ld/v1/entities/urn:ngsi-ld:WeatherObserved:Natal:downtown/attrs",
        headers=headers("natal"),
        json={"temperature": prop(29.1), "@context": CONTEXT},
        timeout=15,
    )
    time.sleep(2)

    print("SEED_OK", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"SEED_FAIL: {exc}", flush=True)
        sys.exit(1)
