"""Configurações do backend G5 (Cockpit dos Gestores)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class MunicipalityTarget:
    key: str
    name: str
    slug: str
    broker_url: str
    tenant: str
    center: tuple[float, float]  # (lon, lat)

    @property
    def municipality_urn(self) -> str:
        return f"urn:ngsi-ld:Municipality:{self.slug}"


class G5Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    brokers_config_path: str = "/app/config/brokers.yaml"
    orion_natal_url: str | None = None
    orion_metro_url: str | None = None
    ngsild_context_url: str = "http://g1-context/context.jsonld"
    quantumleap_url: str = "https://redesigned-potato-76vqg5r4x5cg5p-8668.app.github.dev"
    orion_timeout_seconds: float = 15.0

    auth_enabled: bool = False
    keycloak_internal_url: str = "http://keycloak:8080"
    keycloak_public_url: str = "http://localhost:8080"
    keycloak_realm: str = "fala-grande-natal"
    keycloak_client_id: str = "plataforma"
    keycloak_required_role: str = "user"

    citizen_response_max_len: int = 400
    audit_db_path: str = "/data/audit.db"
    cors_origins: str = "http://localhost:3005,http://localhost:5173"

    # Subscriptions NGSI-LD (ex.: DiscussionSummary)
    g5_public_webhook_url: str | None = None
    g5_auto_register_subscriptions: bool = True
    g5_subscription_types: str = "DiscussionSummary"

    @property
    def subscription_type_list(self) -> list[str]:
        items = [item.strip() for item in self.g5_subscription_types.split(",") if item.strip()]
        return items or ["DiscussionSummary"]

    @property
    def resolved_notification_uri(self) -> str | None:
        raw = (self.g5_public_webhook_url or "").strip().rstrip("/")
        if not raw:
            return None
        if raw.endswith("/notifications"):
            return raw
        return f"{raw}/api/v1/notifications"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def keycloak_jwks_url(self) -> str:
        base = self.keycloak_internal_url.rstrip("/")
        return f"{base}/realms/{self.keycloak_realm}/protocol/openid-connect/certs"

    @property
    def keycloak_issuers(self) -> list[str]:
        issuers: list[str] = []
        for raw in (self.keycloak_public_url, self.keycloak_internal_url):
            cleaned = f"{raw.rstrip('/')}/realms/{self.keycloak_realm}"
            if cleaned not in issuers:
                issuers.append(cleaned)
        return issuers


class BrokerRegistry:
    def __init__(self, municipalities: dict[str, MunicipalityTarget]) -> None:
        self._by_key = municipalities
        self._by_tenant = {t.tenant.lower(): t for t in municipalities.values()}
        self._by_slug = {t.slug.lower(): t for t in municipalities.values()}

    @classmethod
    def from_yaml(
        cls,
        path: str | Path,
        *,
        orion_natal_url: str | None = None,
        orion_metro_url: str | None = None,
    ) -> BrokerRegistry:
        data: dict[str, Any] = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        raw_muns = data.get("municipalities") or {}
        natal_override = orion_natal_url.strip().rstrip("/") if orion_natal_url and orion_natal_url.strip() else None
        metro_override = orion_metro_url.strip().rstrip("/") if orion_metro_url and orion_metro_url.strip() else None
        parsed: dict[str, MunicipalityTarget] = {}
        for key, item in raw_muns.items():
            center = item.get("center", [-35.209, -5.795])
            role = str(item.get("broker_role") or ("natal" if key.lower() == "natal" else "metro")).lower()
            broker_url = str(item["broker_url"]).rstrip("/")
            if role == "natal" and natal_override:
                broker_url = natal_override
            elif role == "metro" and metro_override:
                broker_url = metro_override
            parsed[key.lower()] = MunicipalityTarget(
                key=key.lower(),
                name=str(item["name"]),
                slug=str(item["slug"]),
                broker_url=broker_url,
                tenant=str(item["tenant"]).lower(),
                center=(float(center[0]), float(center[1])),
            )
        return cls(parsed)

    def all_targets(self) -> list[MunicipalityTarget]:
        return list(self._by_key.values())

    def target_for(self, identifier: str) -> MunicipalityTarget:
        norm = identifier.strip().lower()
        if ":" in norm:
            norm = norm.split(":")[-1]
        for mapping in (self._by_key, self._by_tenant, self._by_slug):
            if norm in mapping:
                return mapping[norm]
        raise KeyError(f"Município/tenant desconhecido: {identifier}")

    def unique_brokers(self) -> list[str]:
        seen: list[str] = []
        for target in self._by_key.values():
            if target.broker_url not in seen:
                seen.append(target.broker_url)
        return seen


@lru_cache
def get_settings() -> G5Settings:
    return G5Settings()


@lru_cache
def get_registry() -> BrokerRegistry:
    settings = get_settings()
    return BrokerRegistry.from_yaml(
        settings.brokers_config_path,
        orion_natal_url=settings.orion_natal_url,
        orion_metro_url=settings.orion_metro_url,
    )
