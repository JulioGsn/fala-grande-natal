"""Hub de notificações NGSI-LD (Subscriptions de DiscussionSummary + broadcast SSE)."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
import logging
from typing import Any

from app.clients.orion import OrionClient
from app.config import BrokerRegistry, G5Settings
from app.services.aggregator import _get_rel, normalize_summary

logger = logging.getLogger("g5.notifications")

SUB_PREFIX = "urn:ngsi-ld:Subscription:g5-discussion-summary-"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def subscription_id_for(tenant: str) -> str:
    return f"{SUB_PREFIX}{tenant.strip().lower()}"


def normalize_endpoint_uri(raw: str) -> str:
    cleaned = raw.strip().rstrip("/")
    if not cleaned:
        raise ValueError("URL de webhook vazia.")
    if cleaned.endswith("/notifications"):
        return cleaned
    return f"{cleaned}/api/v1/notifications"


def _infer_tenant(
    *,
    tenant_header: str | None,
    subscription_id: str | None,
    entity: dict[str, Any],
    registry: BrokerRegistry,
) -> str:
    if tenant_header and tenant_header.strip():
        return tenant_header.strip().lower()

    if subscription_id and subscription_id.startswith(SUB_PREFIX):
        suffix = subscription_id[len(SUB_PREFIX) :].strip().lower()
        if suffix:
            return suffix

    mun_urn = _get_rel(entity, "municipality") or _get_rel(entity, "refMunicipality")
    if mun_urn:
        try:
            return registry.target_for(mun_urn).tenant
        except KeyError:
            pass

    return "unknown"


class NotificationHub:
    def __init__(self, maxlen: int = 100) -> None:
        self.recent_events: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self.last_registration: dict[str, Any] | None = None

    def subscribe_stream(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=50)
        self._subscribers.add(queue)
        return queue

    def unsubscribe_stream(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    def _broadcast(self, event: dict[str, Any]) -> None:
        stale: list[asyncio.Queue[dict[str, Any]]] = []
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                stale.append(queue)
        for queue in stale:
            self._subscribers.discard(queue)

    def list_recent(self, limit: int = 30) -> list[dict[str, Any]]:
        return list(self.recent_events)[:limit]

    def handle_notification(
        self,
        payload: dict[str, Any],
        tenant_header: str | None,
        registry: BrokerRegistry,
    ) -> dict[str, Any]:
        sub_id = str(payload.get("subscriptionId") or "")
        notified_at = str(payload.get("notifiedAt") or _utc_now_iso())
        raw_data = payload.get("data")
        entities = raw_data if isinstance(raw_data, list) else []

        processed_events: list[dict[str, Any]] = []
        for raw_entity in entities:
            if not isinstance(raw_entity, dict):
                continue
            tenant = _infer_tenant(
                tenant_header=tenant_header,
                subscription_id=sub_id,
                entity=raw_entity,
                registry=registry,
            )
            entity_type = str(raw_entity.get("type") or "Unknown")
            entity_id = str(raw_entity.get("id") or "")

            event: dict[str, Any] = {
                "receivedAt": _utc_now_iso(),
                "subscriptionId": sub_id,
                "notifiedAt": notified_at,
                "tenant": tenant,
                "entityId": entity_id,
                "entityType": entity_type,
                "summary": None,
                "scope": None,
                "corridor": None,
                "municipalityName": None,
            }

            if entity_type == "DiscussionSummary":
                enriched = dict(raw_entity)
                enriched["_tenant"] = tenant
                enriched["_municipality"] = tenant
                try:
                    enriched["_municipality_name"] = registry.target_for(tenant).name
                except KeyError:
                    enriched["_municipality_name"] = tenant
                normalized = normalize_summary(enriched, registry)
                event.update(
                    {
                        "summary": normalized.summary,
                        "scope": normalized.scope,
                        "corridor": normalized.corridor,
                        "municipalityName": normalized.municipalityName,
                    }
                )

            self.recent_events.appendleft(event)
            self._broadcast(event)
            processed_events.append(event)

        return {
            "ok": True,
            "processed": len(processed_events),
            "events": processed_events,
        }

    async def register_all(
        self,
        orion: OrionClient,
        registry: BrokerRegistry,
        settings: G5Settings,
        *,
        endpoint_uri: str | None = None,
    ) -> dict[str, Any]:
        target_uri = (
            normalize_endpoint_uri(endpoint_uri)
            if endpoint_uri and endpoint_uri.strip()
            else settings.resolved_notification_uri
        )
        if not target_uri:
            raise ValueError(
                "Nenhuma URL de webhook configurada. Defina G5_PUBLIC_WEBHOOK_URL ou envie endpointUri."
            )

        entity_types = settings.subscription_type_list
        targets = registry.all_targets()

        async def _register_one(target_tenant: str, target_name: str) -> dict[str, Any]:
            sub_id = subscription_id_for(target_tenant)
            description = f"G5 Cockpit - notificações {', '.join(entity_types)} ({target_name})"
            try:
                ok, status_code, error_text = await orion.ensure_subscription(
                    target_tenant,
                    sub_id,
                    entity_types,
                    target_uri,
                    description,
                )
                return {
                    "tenant": target_tenant,
                    "subscriptionId": sub_id,
                    "ok": ok,
                    "statusCode": status_code,
                    "error": error_text,
                }
            except Exception as exc:  # noqa: BLE001
                logger.warning("Falha ao registrar subscription em %s: %s", target_tenant, exc)
                return {
                    "tenant": target_tenant,
                    "subscriptionId": sub_id,
                    "ok": False,
                    "statusCode": None,
                    "error": str(exc),
                }

        results = await asyncio.gather(*(_register_one(t.tenant, t.name) for t in targets))
        summary = {
            "ok": all(r["ok"] for r in results),
            "endpointUri": target_uri,
            "entityTypes": entity_types,
            "timestamp": _utc_now_iso(),
            "results": list(results),
        }
        self.last_registration = summary
        return summary

    async def unregister_all(
        self,
        orion: OrionClient,
        registry: BrokerRegistry,
    ) -> dict[str, Any]:
        targets = registry.all_targets()

        async def _delete_one(tenant: str) -> dict[str, Any]:
            sub_id = subscription_id_for(tenant)
            try:
                ok = await orion.delete_subscription(tenant, sub_id)
                return {"tenant": tenant, "subscriptionId": sub_id, "ok": ok, "error": None}
            except Exception as exc:  # noqa: BLE001
                return {"tenant": tenant, "subscriptionId": sub_id, "ok": False, "error": str(exc)}

        results = await asyncio.gather(*(_delete_one(t.tenant) for t in targets))
        return {
            "ok": all(r["ok"] for r in results),
            "timestamp": _utc_now_iso(),
            "results": list(results),
        }
