"""Endpoints de saúde, metadados e usuário autenticado."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Request

from app.auth import CurrentUser, get_optional_user, get_verifier
from app.clients.orion import OrionClient
from app.clients.quantumleap import QuantumLeapClient
from app.config import BrokerRegistry, G5Settings
from app.services.notifications import NotificationHub

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    orion: OrionClient = request.app.state.orion
    ql: QuantumLeapClient = request.app.state.quantumleap
    settings: G5Settings = request.app.state.settings
    hub: NotificationHub = request.app.state.notifications
    verifier = get_verifier(request)

    brokers, ql_health, kc_health = await asyncio.gather(
        orion.check_health(),
        ql.check_health(),
        verifier.check_health(),
    )
    all_brokers_ok = all(info.get("ok") for info in brokers.values()) if brokers else False
    return {
        "status": "ok",
        "service": "g5-cockpit-api",
        "dependencies": {
            "brokers": brokers,
            "quantumleap": ql_health,
            "keycloak": kc_health,
            "orionReady": all_brokers_ok,
        },
        "subscriptions": {
            "configured": bool(settings.resolved_notification_uri),
            "endpointUri": settings.resolved_notification_uri,
            "entityTypes": settings.subscription_type_list,
            "receivedCount": len(hub.recent_events),
        },
    }


@router.get("/meta")
async def meta(request: Request) -> dict[str, Any]:
    settings: G5Settings = request.app.state.settings
    registry: BrokerRegistry = request.app.state.registry
    return {
        "municipalities": [
            {
                "key": t.key,
                "name": t.name,
                "slug": t.slug,
                "tenant": t.tenant,
                "center": [t.center[0], t.center[1]],
            }
            for t in registry.all_targets()
        ],
        "themes": ["transito", "transporte", "saude", "seguranca", "outro"],
        "corridors": ["BR-101"],
        "citizenResponseMaxLen": settings.citizen_response_max_len,
        "auth": {
            "enabled": settings.auth_enabled,
            "realm": settings.keycloak_realm,
            "clientId": settings.keycloak_client_id,
            "requiredRole": settings.keycloak_required_role,
            "publicUrl": settings.keycloak_public_url,
        },
    }


@router.get("/auth/me")
async def auth_me(user: CurrentUser | None = Depends(get_optional_user)) -> dict[str, Any]:
    if user is None:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": user.model_dump()}
