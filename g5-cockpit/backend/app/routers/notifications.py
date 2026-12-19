"""Endpoints de webhook NGSI-LD, streaming SSE e gestão de Subscriptions do G5."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.clients.orion import OrionClient
from app.config import BrokerRegistry, G5Settings
from app.services.notifications import NotificationHub, SUB_PREFIX

router = APIRouter(tags=["notifications"])


class RegisterSubscriptionsRequest(BaseModel):
    endpointUri: str | None = None


@router.post("/notifications")
async def receive_notification(request: Request) -> dict[str, Any]:
    """Webhook receptor das notificações NGSI-LD enviadas pelo Orion-LD."""
    try:
        payload = await request.json()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Payload JSON inválido: {exc}",
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O corpo da notificação NGSI-LD deve ser um objeto JSON.",
        )

    hub: NotificationHub = request.app.state.notifications
    registry: BrokerRegistry = request.app.state.registry
    tenant_header = request.headers.get("NGSILD-Tenant") or request.headers.get("Fiware-Service")
    return hub.handle_notification(payload, tenant_header, registry)


@router.get("/notifications/recent")
async def recent_notifications(
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    hub: NotificationHub = request.app.state.notifications
    items = hub.list_recent(limit=limit)
    return {"items": items, "count": len(items)}


@router.get("/notifications/stream")
async def stream_notifications(request: Request) -> StreamingResponse:
    """Stream Server-Sent Events (SSE) para atualizar o Cockpit em tempo real."""
    hub: NotificationHub = request.app.state.notifications
    queue = hub.subscribe_stream()

    async def event_generator():
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=25.0)
                    yield f"event: discussion_summary\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            hub.unsubscribe_stream(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/subscriptions")
async def subscriptions_status(request: Request) -> dict[str, Any]:
    orion: OrionClient = request.app.state.orion
    registry: BrokerRegistry = request.app.state.registry
    settings: G5Settings = request.app.state.settings
    hub: NotificationHub = request.app.state.notifications

    targets = registry.all_targets()

    async def _check_tenant(tenant: str) -> dict[str, Any]:
        try:
            subs = await orion.list_subscriptions(tenant)
            g5_subs = [
                {
                    "id": s.get("id"),
                    "description": s.get("description"),
                    "entities": s.get("entities"),
                    "endpointUri": ((s.get("notification") or {}).get("endpoint") or {}).get("uri"),
                    "status": s.get("status"),
                }
                for s in subs
                if isinstance(s, dict) and str(s.get("id", "")).startswith(SUB_PREFIX)
            ]
            return {"tenant": tenant, "active": len(g5_subs) > 0, "subscriptions": g5_subs, "error": None}
        except Exception as exc:  # noqa: BLE001
            return {"tenant": tenant, "active": False, "subscriptions": [], "error": str(exc)}

    active_by_tenant = list(await asyncio.gather(*(_check_tenant(t.tenant) for t in targets)))
    return {
        "configured": bool(settings.resolved_notification_uri),
        "endpointUri": settings.resolved_notification_uri,
        "entityTypes": settings.subscription_type_list,
        "autoRegister": settings.g5_auto_register_subscriptions,
        "receivedCount": len(hub.recent_events),
        "lastRegistration": hub.last_registration,
        "activeByTenant": active_by_tenant,
    }


@router.post("/subscriptions/register")
async def register_subscriptions(
    request: Request,
    payload: RegisterSubscriptionsRequest | None = None,
) -> dict[str, Any]:
    orion: OrionClient = request.app.state.orion
    registry: BrokerRegistry = request.app.state.registry
    settings: G5Settings = request.app.state.settings
    hub: NotificationHub = request.app.state.notifications

    endpoint_uri = payload.endpointUri if payload else None
    try:
        return await hub.register_all(orion, registry, settings, endpoint_uri=endpoint_uri)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.delete("/subscriptions")
async def unregister_subscriptions(request: Request) -> dict[str, Any]:
    orion: OrionClient = request.app.state.orion
    registry: BrokerRegistry = request.app.state.registry
    hub: NotificationHub = request.app.state.notifications
    return await hub.unregister_all(orion, registry)
