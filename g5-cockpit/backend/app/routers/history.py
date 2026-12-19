"""Endpoints de séries históricas via QuantumLeap."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, status

from app.clients.quantumleap import QuantumLeapClient
from app.models.schemas import HistorySeriesResponse

router = APIRouter(prefix="/history", tags=["history"])


@router.get("/series", response_model=HistorySeriesResponse)
async def get_history_series(
    request: Request,
    tenant: str = Query(..., min_length=1),
    entity_id: str = Query(..., min_length=1),
    attr: str = Query(..., min_length=1),
    last_n: int = Query(default=50, ge=1, le=500),
) -> HistorySeriesResponse:
    ql: QuantumLeapClient = request.app.state.quantumleap
    try:
        points = await ql.get_entity_attr_series(tenant, entity_id, attr, last_n=last_n)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Falha ao consultar histórico no QuantumLeap: {exc}",
        ) from exc

    return HistorySeriesResponse(
        tenant=tenant.strip().lower(),
        entityId=entity_id,
        attr=attr,
        points=points,
    )
