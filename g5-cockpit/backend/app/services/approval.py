"""Serviço de aprovação e rejeição atômica de PolicyRecommendation (contrato G5 <-> G3)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from app.auth import CurrentUser
from app.clients.orion import OrionClient
from app.config import G5Settings
from app.models.schemas import DecisionResponse
from app.services.audit_store import AuditStore


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _prop(value: Any) -> dict[str, Any]:
    return {"type": "Property", "value": value}


class ApprovalService:
    def __init__(
        self,
        orion: OrionClient,
        audit_store: AuditStore,
        settings: G5Settings,
    ) -> None:
        self.orion = orion
        self.audit_store = audit_store
        self.settings = settings

    async def approve_recommendation(
        self,
        *,
        tenant: str,
        entity_id: str,
        citizen_response: str,
        user: CurrentUser,
    ) -> DecisionResponse:
        cleaned = citizen_response.strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="citizenResponse é obrigatório para aprovar uma recomendação (o G3 não publica sem texto aprovado).",
            )
        max_len = self.settings.citizen_response_max_len
        if len(cleaned) > max_len:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"citizenResponse excede o limite de {max_len} caracteres (atual: {len(cleaned)}).",
            )

        try:
            existing = await self.orion.get_entity(tenant, entity_id)
        except KeyError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Recomendação '{entity_id}' não encontrada no tenant '{tenant}'.",
            )

        reviewed_at = _utc_now_iso()
        # Merge Entity (PATCH /entities/{id}, sem /attrs): grava status e citizenResponse
        # juntos na mesma requisição para o Orion-LD 1.14 criar/atualizar ambos os atributos.
        attrs = {
            "status": _prop("aprovada"),
            "citizenResponse": _prop(cleaned),
        }
        ok, status_code, error_text = await self.orion.patch_entity_attrs(tenant, entity_id, attrs)
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Falha ao gravar aprovação no Orion-LD (HTTP {status_code}): {error_text}",
            )

        audit_id = self.audit_store.record_decision(
            recommendation_id=entity_id,
            tenant=tenant.strip().lower(),
            decision="aprovada",
            citizen_response=cleaned,
            rejection_reason=None,
            reviewed_by=user.username,
            reviewed_at=reviewed_at,
            orion_status_code=status_code,
        )

        return DecisionResponse(
            ok=True,
            id=entity_id,
            tenant=tenant.strip().lower(),
            status="aprovada",
            citizenResponse=cleaned,
            rejectionReason=None,
            reviewedBy=user.username,
            reviewedAt=reviewed_at,
            orionStatusCode=status_code,
            auditId=audit_id,
        )

    async def reject_recommendation(
        self,
        *,
        tenant: str,
        entity_id: str,
        rejection_reason: str | None,
        user: CurrentUser,
    ) -> DecisionResponse:
        try:
            existing = await self.orion.get_entity(tenant, entity_id)
        except KeyError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Recomendação '{entity_id}' não encontrada no tenant '{tenant}'.",
            )

        reviewed_at = _utc_now_iso()
        reason_cleaned = rejection_reason.strip() if rejection_reason else None
        # Na rejeição, altera apenas o status no Orion-LD (motivo/auditoria ficam no SQLite local).
        attrs: dict[str, Any] = {
            "status": _prop("rejeitada"),
        }

        ok, status_code, error_text = await self.orion.patch_entity_attrs(tenant, entity_id, attrs)
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Falha ao rejeitar recomendação no Orion-LD (HTTP {status_code}): {error_text}",
            )

        audit_id = self.audit_store.record_decision(
            recommendation_id=entity_id,
            tenant=tenant.strip().lower(),
            decision="rejeitada",
            citizen_response=None,
            rejection_reason=reason_cleaned,
            reviewed_by=user.username,
            reviewed_at=reviewed_at,
            orion_status_code=status_code,
        )

        return DecisionResponse(
            ok=True,
            id=entity_id,
            tenant=tenant.strip().lower(),
            status="rejeitada",
            citizenResponse=None,
            rejectionReason=reason_cleaned,
            reviewedBy=user.username,
            reviewedAt=reviewed_at,
            orionStatusCode=status_code,
            auditId=audit_id,
        )
