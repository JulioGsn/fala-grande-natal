"""Cliente HTTP NGSI-LD multi-tenant para leitura e PATCH nos brokers Orion-LD do G1."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.config import BrokerRegistry, G5Settings, MunicipalityTarget

logger = logging.getLogger("g5.orion")


class OrionClient:
    def __init__(self, settings: G5Settings, registry: BrokerRegistry) -> None:
        self.settings = settings
        self.registry = registry
        self._http = httpx.AsyncClient(timeout=settings.orion_timeout_seconds)

    async def close(self) -> None:
        await self._http.aclose()

    def _link_header(self) -> str:
        return (
            f'<{self.settings.ngsild_context_url}>; '
            f'rel="http://www.w3.org/ns/json-ld#context"; '
            f'type="application/ld+json"'
        )

    def _headers(
        self,
        tenant: str,
        *,
        include_content_type: bool = False,
        include_link: bool = True,
    ) -> dict[str, str]:
        headers: dict[str, str] = {
            "Accept": "application/ld+json",
            "NGSILD-Tenant": tenant,
        }
        if include_content_type:
            headers["Content-Type"] = "application/ld+json"
        if include_link:
            headers["Link"] = self._link_header()
        return headers

    async def fetch_entities(
        self,
        target: MunicipalityTarget,
        entity_type: str,
        *,
        limit: int = 100,
        local_only: bool = True,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "type": entity_type,
            "limit": limit,
        }
        if local_only:
            params["local"] = "true"

        resp = await self._http.get(
            f"{target.broker_url}/ngsi-ld/v1/entities",
            params=params,
            headers=self._headers(target.tenant, include_content_type=False, include_link=True),
        )
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            return []
        enriched: list[dict[str, Any]] = []
        for item in data:
            if isinstance(item, dict):
                copy = dict(item)
                copy["_tenant"] = target.tenant
                copy["_municipality"] = target.key
                copy["_municipality_name"] = target.name
                enriched.append(copy)
        return enriched

    async def fetch_entities_all_tenants(
        self,
        entity_type: str,
        tenants: list[str] | None = None,
        *,
        limit: int = 100,
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        """Consulta um tipo NGSI-LD em todos os tenants (ou subconjunto) de forma resiliente."""
        if tenants:
            targets = [self.registry.target_for(t) for t in tenants]
        else:
            targets = self.registry.all_targets()

        results = await asyncio.gather(
            *(self.fetch_entities(t, entity_type, limit=limit, local_only=True) for t in targets),
            return_exceptions=True,
        )

        entities: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        for target, result in zip(targets, results):
            if isinstance(result, Exception):
                logger.warning(
                    "Falha ao consultar %s em %s (tenant=%s): %s",
                    entity_type,
                    target.broker_url,
                    target.tenant,
                    result,
                )
                errors.append(
                    {
                        "tenant": target.tenant,
                        "broker": target.broker_url,
                        "entityType": entity_type,
                        "error": str(result),
                    }
                )
            else:
                entities.extend(result)
        return entities, errors

    async def get_entity(self, tenant: str, entity_id: str) -> dict[str, Any] | None:
        target = self.registry.target_for(tenant)
        resp = await self._http.get(
            f"{target.broker_url}/ngsi-ld/v1/entities/{entity_id}",
            headers=self._headers(target.tenant, include_content_type=False, include_link=True),
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict):
            data["_tenant"] = target.tenant
            data["_municipality"] = target.key
            data["_municipality_name"] = target.name
            return data
        return None

    async def patch_entity_attrs(
        self,
        tenant: str,
        entity_id: str,
        attrs: dict[str, Any],
    ) -> tuple[bool, int, str | None]:
        """Executa PATCH /ngsi-ld/v1/entities/{id} (merge, sem /attrs) e exige HTTP 204."""
        target = self.registry.target_for(tenant)
        payload = {**attrs, "@context": self.settings.ngsild_context_url}
        resp = await self._http.patch(
            f"{target.broker_url}/ngsi-ld/v1/entities/{entity_id}",
            json=payload,
            headers=self._headers(target.tenant, include_content_type=True, include_link=False),
        )
        ok = resp.status_code == 204
        error_text = None if ok else resp.text[:400]
        return ok, resp.status_code, error_text

    async def delete_entity(self, tenant: str, entity_id: str) -> bool:
        """Remove uma entidade NGSI-LD no tenant especificado."""
        target = self.registry.target_for(tenant)
        resp = await self._http.delete(
            f"{target.broker_url}/ngsi-ld/v1/entities/{entity_id}",
            headers=self._headers(target.tenant, include_content_type=False, include_link=False),
        )
        return resp.status_code in (204, 404)

    async def upsert_entity(self, tenant: str, entity: dict[str, Any]) -> tuple[bool, int, str | None]:
        """Cria entidade (POST) ou atualiza atributos em caso de 409 (PATCH)."""
        target = self.registry.target_for(tenant)
        payload = {**entity, "@context": entity.get("@context", self.settings.ngsild_context_url)}
        resp = await self._http.post(
            f"{target.broker_url}/ngsi-ld/v1/entities/",
            json=payload,
            headers=self._headers(target.tenant, include_content_type=True, include_link=False),
        )
        if resp.status_code in (201, 204):
            return True, resp.status_code, None
        if resp.status_code == 409:
            attrs = {k: v for k, v in payload.items() if k not in ("id", "type", "@context")}
            return await self.patch_entity_attrs(tenant, payload["id"], attrs)
        return False, resp.status_code, resp.text[:400]

    async def delete_subscription(self, tenant: str, sub_id: str) -> bool:
        """Remove uma Subscription NGSI-LD no tenant especificado."""
        target = self.registry.target_for(tenant)
        resp = await self._http.delete(
            f"{target.broker_url}/ngsi-ld/v1/subscriptions/{sub_id}",
            headers=self._headers(target.tenant, include_content_type=False, include_link=False),
        )
        return resp.status_code in (204, 404)

    async def ensure_subscription(
        self,
        tenant: str,
        sub_id: str,
        entity_types: list[str],
        endpoint_uri: str,
        description: str,
    ) -> tuple[bool, int, str | None]:
        """Recria de forma idempotente uma Subscription NGSI-LD no tenant alvo."""
        target = self.registry.target_for(tenant)
        await self.delete_subscription(tenant, sub_id)
        payload = {
            "id": sub_id,
            "type": "Subscription",
            "description": description,
            "entities": [{"type": t} for t in entity_types],
            "notification": {
                "format": "normalized",
                "endpoint": {
                    "uri": endpoint_uri,
                    "accept": "application/ld+json",
                },
            },
            "@context": self.settings.ngsild_context_url,
        }
        resp = await self._http.post(
            f"{target.broker_url}/ngsi-ld/v1/subscriptions/",
            json=payload,
            headers=self._headers(target.tenant, include_content_type=True, include_link=False),
        )
        ok = resp.status_code in (201, 204)
        error_text = None if ok else resp.text[:400]
        return ok, resp.status_code, error_text

    async def list_subscriptions(self, tenant: str) -> list[dict[str, Any]]:
        """Lista subscriptions registradas no tenant especificado."""
        target = self.registry.target_for(tenant)
        resp = await self._http.get(
            f"{target.broker_url}/ngsi-ld/v1/subscriptions",
            headers=self._headers(target.tenant, include_content_type=False, include_link=True),
        )
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []

    async def check_health(self) -> dict[str, Any]:
        brokers: dict[str, Any] = {}
        for broker_url in self.registry.unique_brokers():
            try:
                resp = await self._http.get(f"{broker_url}/version")
                version = None
                if resp.status_code == 200:
                    body = resp.json()
                    version = body.get("orionld version") or body.get("orion", {}).get("version")
                brokers[broker_url] = {
                    "ok": resp.status_code == 200,
                    "status_code": resp.status_code,
                    "version": version,
                }
            except Exception as exc:  # noqa: BLE001
                brokers[broker_url] = {"ok": False, "error": str(exc)}
        return brokers
