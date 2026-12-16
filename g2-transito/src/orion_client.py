"""
Cliente HTTP NGSI-LD para publicação nos brokers federados/multitenant do G1
(orion-natal e orion-metro).

Headers padrão exigidos pelo G1 (README.md):
- Content-Type: application/ld+json
- Accept: application/ld+json
- NGSILD-Tenant: <tenant>
"""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import time
from typing import Any

import httpx

from src.config import BrokerTarget, G2Settings

logger = logging.getLogger("g2.orion_client")


@dataclass
class PublishLogEntry:
    timestamp: str
    municipality: str
    tenant: str
    broker_url: str
    count: int
    entity_types: list[str]
    status_code: int | None
    ok: bool
    error: str | None = None
    sample_entity: dict[str, Any] = field(default_factory=dict)


class OrionLDClient:
    def __init__(self, settings: G2Settings) -> None:
        self.settings = settings
        self._http = httpx.AsyncClient(timeout=15.0)
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0
        self.recent_logs: deque[PublishLogEntry] = deque(maxlen=30)
        self.total_entities_published: int = 0
        self.total_errors: int = 0

    async def close(self) -> None:
        await self._http.aclose()

    async def _get_auth_header(self) -> dict[str, str]:
        if not self.settings.auth_enabled or not self.settings.keycloak_token_url:
            return {}

        now = time.time()
        if self._access_token and now < self._token_expires_at - 30:
            return {"Authorization": f"Bearer {self._access_token}"}

        resp = await self._http.post(
            self.settings.keycloak_token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self.settings.keycloak_client_id,
                "client_secret": self.settings.keycloak_client_secret,
            },
        )
        resp.raise_for_status()
        payload = resp.json()
        self._access_token = payload["access_token"]
        self._token_expires_at = now + int(payload.get("expires_in", 300))
        return {"Authorization": f"Bearer {self._access_token}"}

    def _link_context_url(self) -> str:
        """URL que o Orion deve baixar (sempre hostname Docker, nunca localhost:8008)."""
        ctx = self.settings.ngsi_context
        if isinstance(ctx, str) and ctx.startswith("http"):
            return ctx
        return "http://g1-context/context.jsonld"

    async def _headers_for(
        self,
        target: BrokerTarget,
        include_content_type: bool = True,
        include_link: bool = False,
    ) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/ld+json"}
        if include_content_type:
            headers["Content-Type"] = "application/ld+json"
        if target.tenant:
            headers["NGSILD-Tenant"] = target.tenant
        if include_link:
            url = self._link_context_url()
            headers["Link"] = (
                f'<{url}>; rel="http://www.w3.org/ns/json-ld#context"; '
                f'type="application/ld+json"'
            )
        headers.update(await self._get_auth_header())
        return headers

    async def check_health(self) -> dict[str, Any]:
        """Verifica se os brokers configurados (orion-natal e orion-metro) respondem."""
        checked_urls: dict[str, Any] = {}
        for target in self.settings.municipalities.values():
            if target.broker_url in checked_urls:
                continue
            try:
                resp = await self._http.get(f"{target.broker_url}/version")
                checked_urls[target.broker_url] = {
                    "ok": resp.status_code == 200,
                    "status_code": resp.status_code,
                    "version": resp.json().get("orionld version") if resp.status_code == 200 else None,
                }
            except Exception as exc:
                checked_urls[target.broker_url] = {"ok": False, "error": str(exc)}
        return checked_urls

    async def _upsert_single(self, target: BrokerTarget, entity: dict[str, Any]) -> tuple[bool, int, str | None]:
        """Fallback POST /entities + PATCH /attrs (mesmo padrão usado pelo seed do G1)."""
        headers = await self._headers_for(target)
        resp = await self._http.post(
            f"{target.broker_url}/ngsi-ld/v1/entities/",
            json=entity,
            headers=headers,
        )
        if resp.status_code in (201, 204):
            return True, resp.status_code, None
        if resp.status_code == 409:
            attrs = {k: v for k, v in entity.items() if k not in ("id", "type", "@context")}
            attrs["@context"] = entity["@context"]
            resp2 = await self._http.patch(
                f"{target.broker_url}/ngsi-ld/v1/entities/{entity['id']}/attrs",
                json=attrs,
                headers=headers,
            )
            ok2 = resp2.status_code in (204, 207)
            return ok2, resp2.status_code, None if ok2 else resp2.text[:250]
        return False, resp.status_code, resp.text[:250]

    async def upsert_batch(self, municipality_key: str, entities: list[dict[str, Any]]) -> bool:
        """Publica (cria ou atualiza) um lote de entidades no broker/tenant oficial do G1."""
        if not entities:
            return True

        target = self.settings.target_for(municipality_key)
        url = f"{target.broker_url}/ngsi-ld/v1/entityOperations/upsert"
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        types = sorted({e.get("type", "Unknown") for e in entities})

        try:
            headers = await self._headers_for(target)
            resp = await self._http.post(url, json=entities, headers=headers)
            ok = resp.status_code in (200, 201, 204)
            status_code = resp.status_code
            err_msg = None if ok else resp.text[:250]

            # Se o batch upsert retornar erro por configuração distribuída, tenta fallback por entidade
            if not ok and resp.status_code in (400, 405, 501):
                all_single_ok = True
                for ent in entities:
                    s_ok, s_code, s_err = await self._upsert_single(target, ent)
                    status_code = s_code
                    if not s_ok:
                        all_single_ok = False
                        err_msg = s_err
                ok = all_single_ok
                if ok:
                    err_msg = None

            if ok:
                self.total_entities_published += len(entities)
            else:
                self.total_errors += 1
                logger.warning(
                    "Falha ao publicar no Orion-LD (%s / tenant=%s): HTTP %s - %s",
                    target.broker_url,
                    target.tenant,
                    status_code,
                    err_msg,
                )

            self.recent_logs.appendleft(
                PublishLogEntry(
                    timestamp=ts,
                    municipality=municipality_key,
                    tenant=target.tenant or "(default)",
                    broker_url=target.broker_url,
                    count=len(entities),
                    entity_types=types,
                    status_code=status_code,
                    ok=ok,
                    error=err_msg,
                    sample_entity=entities[0],
                )
            )
            return ok
        except Exception as exc:
            self.total_errors += 1
            logger.error("Erro de conexão com Orion-LD (%s): %s", target.broker_url, exc)
            self.recent_logs.appendleft(
                PublishLogEntry(
                    timestamp=ts,
                    municipality=municipality_key,
                    tenant=target.tenant or "(default)",
                    broker_url=target.broker_url,
                    count=len(entities),
                    entity_types=types,
                    status_code=None,
                    ok=False,
                    error=str(exc),
                    sample_entity=entities[0],
                )
            )
            return False

    async def delete_entity(self, municipality_key: str, entity_id: str) -> bool:
        """Remove uma entidade específica (ex.: limpar Alert quando a crise é resolvida)."""
        target = self.settings.target_for(municipality_key)
        url = f"{target.broker_url}/ngsi-ld/v1/entities/{entity_id}"
        try:
            headers = await self._headers_for(target, include_content_type=False)
            resp = await self._http.delete(url, headers=headers)
            return resp.status_code in (204, 404)
        except Exception as exc:
            logger.warning("Erro ao remover entidade %s (%s): %s", entity_id, municipality_key, exc)
            return False

    async def list_entities(
        self,
        municipality_key: str,
        entity_type: str | None = None,
        local_only: bool = True,
    ) -> list[dict[str, Any]]:
        """Consulta entidades no tenant do município (local=true por padrão, como recomenda o G1)."""
        target = self.settings.target_for(municipality_key)
        params: dict[str, Any] = {"limit": 50}
        if entity_type:
            params["type"] = entity_type
        if local_only:
            params["local"] = "true"

        headers = await self._headers_for(
            target, include_content_type=False, include_link=True
        )
        resp = await self._http.get(
            f"{target.broker_url}/ngsi-ld/v1/entities",
            params=params,
            headers=headers,
        )
        if resp.status_code == 200:
            return resp.json()
        return []
