"""Endpoints de entidades georreferenciadas para o mapa metropolitano."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.models.schemas import MapEntitiesResponse
from app.services.aggregator import DataAggregator

router = APIRouter(prefix="/map", tags=["map"])


@router.get("/entities", response_model=MapEntitiesResponse)
async def get_map_entities(
    request: Request,
    municipality: str | None = Query(default=None),
    theme: str | None = Query(default=None),
    corridor: str | None = Query(default=None),
) -> MapEntitiesResponse:
    aggregator: DataAggregator = request.app.state.aggregator
    return await aggregator.get_map_entities(
        municipality=municipality,
        theme=theme,
        corridor=corridor,
    )
