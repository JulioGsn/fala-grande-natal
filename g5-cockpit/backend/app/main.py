"""Aplicação FastAPI (BFF) do módulo G5 — Cockpit dos Gestores."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import KeycloakVerifier
from app.clients.orion import OrionClient
from app.clients.quantumleap import QuantumLeapClient
from app.config import BrokerRegistry, G5Settings, get_registry, get_settings
from app.routers import health, history, indicators, map as map_router, notifications, recommendations, summaries
from app.services.aggregator import DataAggregator
from app.services.approval import ApprovalService
from app.services.audit_store import AuditStore
from app.services.notifications import NotificationHub


def create_app(
    *,
    settings: G5Settings | None = None,
    registry: BrokerRegistry | None = None,
) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        reg = registry or get_registry()
        orion = OrionClient(cfg, reg)
        ql = QuantumLeapClient(cfg)
        audit_store = AuditStore(cfg.audit_db_path)
        verifier = KeycloakVerifier(cfg)
        aggregator = DataAggregator(orion, reg)
        approval = ApprovalService(orion, audit_store, cfg)
        notification_hub = NotificationHub()

        application.state.settings = cfg
        application.state.registry = reg
        application.state.orion = orion
        application.state.quantumleap = ql
        application.state.audit_store = audit_store
        application.state.keycloak_verifier = verifier
        application.state.aggregator = aggregator
        application.state.approval = approval
        application.state.notifications = notification_hub

        if cfg.g5_auto_register_subscriptions and cfg.resolved_notification_uri:
            try:
                await notification_hub.register_all(orion, reg, cfg)
            except Exception:  # noqa: BLE001
                # Não impede startup se o broker estiver temporariamente indisponível.
                pass
        try:
            yield
        finally:
            await orion.close()
            await ql.close()

    application = FastAPI(
        title="Fala, Grande Natal! — G5 Cockpit API",
        description=(
            "Backend-for-Frontend (BFF) do Cockpit dos Gestores. "
            "Agrega os 5 tenants NGSI-LD do G1, consulta histórico no QuantumLeap, "
            "valida tokens Keycloak e executa PATCH atômico de aprovação/rejeição."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api_prefix = "/api/v1"
    application.include_router(health.router, prefix=api_prefix)
    application.include_router(recommendations.router, prefix=api_prefix)
    application.include_router(summaries.router, prefix=api_prefix)
    application.include_router(notifications.router, prefix=api_prefix)
    application.include_router(map_router.router, prefix=api_prefix)
    application.include_router(indicators.router, prefix=api_prefix)
    application.include_router(history.router, prefix=api_prefix)

    return application


app = create_app()
