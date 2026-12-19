"""Cliente HTTP para séries temporais do QuantumLeap (header Fiware-Service)."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import G5Settings


class QuantumLeapClient:
    def __init__(self, settings: G5Settings) -> None:
        self.settings = settings
        self.base_url = settings.quantumleap_url.rstrip("/")
        self._http = httpx.AsyncClient(timeout=settings.orion_timeout_seconds)

    async def close(self) -> None:
        await self._http.aclose()

    async def get_entity_attr_series(
        self,
        tenant: str,
        entity_id: str,
        attr_name: str,
        *,
        last_n: int = 50,
    ) -> list[dict[str, Any]]:
        """Consulta série histórica de um atributo no QuantumLeap para o tenant (Fiware-Service)."""
        url = f"{self.base_url}/v2/entities/{entity_id}/attrs/{attr_name}"
        headers = {
            "Accept": "application/json",
            "Fiware-Service": tenant.strip().lower(),
        }
        resp = await self._http.get(url, params={"lastN": last_n}, headers=headers)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        payload = resp.json()
        index = payload.get("index") or []
        values = payload.get("values") or []
        series: list[dict[str, Any]] = []
        for ts, val in zip(index, values):
            series.append({"timestamp": ts, "value": val})
        return series

    async def check_health(self) -> dict[str, Any]:
        try:
            resp = await self._http.get(f"{self.base_url}/version")
            return {
                "ok": resp.status_code == 200,
                "status_code": resp.status_code,
                "version": resp.json().get("version") if resp.status_code == 200 else None,
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}
