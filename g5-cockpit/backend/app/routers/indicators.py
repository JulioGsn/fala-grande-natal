"""Endpoints de indicadores (KPIs) metropolitanos e municipais."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.models.schemas import IndicatorsResponse
from app.services.aggregator import DataAggregator

router = APIRouter(prefix="/indicators", tags=["indicators"])


@router.get("", response_model=IndicatorsResponse)
async def get_indicators(
    request: Request,
    municipality: str | None = Query(default=None),
    corridor: str | None = Query(default=None),
) -> IndicatorsResponse:
    aggregator: DataAggregator = request.app.state.aggregator
    return await aggregator.get_indicators(municipality=municipality, corridor=corridor)
