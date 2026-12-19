"""Endpoints da fila de recomendações (leitura, aprovação, rejeição e auditoria)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.auth import CurrentUser, require_manager
from app.models.schemas import ApproveRequest, DecisionAuditEntry, DecisionResponse, RejectRequest
from app.services.aggregator import DataAggregator
from app.services.approval import ApprovalService
from app.services.audit_store import AuditStore

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("")
async def list_recommendations(
    request: Request,
    municipality: str | None = Query(default=None),
    scope: str | None = Query(default=None),
    status: str | None = Query(default=None),
    corridor: str | None = Query(default=None),
) -> dict[str, Any]:
    aggregator: DataAggregator = request.app.state.aggregator
    items, errors = await aggregator.get_recommendations(
        municipality=municipality,
        scope=scope,
        status=status,
        corridor=corridor,
    )
    return {
        "items": [item.model_dump() for item in items],
        "count": len(items),
        "errors": errors,
    }


@router.post("/approve", response_model=DecisionResponse)
async def approve_recommendation(
    payload: ApproveRequest,
    request: Request,
    user: CurrentUser = Depends(require_manager),
) -> DecisionResponse:
    approval: ApprovalService = request.app.state.approval
    return await approval.approve_recommendation(
        tenant=payload.tenant,
        entity_id=payload.id,
        citizen_response=payload.citizenResponse,
        user=user,
    )


@router.post("/reject", response_model=DecisionResponse)
async def reject_recommendation(
    payload: RejectRequest,
    request: Request,
    user: CurrentUser = Depends(require_manager),
) -> DecisionResponse:
    approval: ApprovalService = request.app.state.approval
    return await approval.reject_recommendation(
        tenant=payload.tenant,
        entity_id=payload.id,
        rejection_reason=payload.rejectionReason,
        user=user,
    )


@router.get("/audit", response_model=list[DecisionAuditEntry])
async def list_audit(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[DecisionAuditEntry]:
    audit_store: AuditStore = request.app.state.audit_store
    return audit_store.list_recent(limit=limit)
