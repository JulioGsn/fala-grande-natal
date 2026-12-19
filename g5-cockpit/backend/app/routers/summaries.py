"""Endpoints de sínteses de debate cidadão (DiscussionSummary)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from app.services.aggregator import DataAggregator

router = APIRouter(prefix="/summaries", tags=["summaries"])


@router.get("")
async def list_summaries(
    request: Request,
    municipality: str | None = Query(default=None),
    corridor: str | None = Query(default=None),
) -> dict[str, Any]:
    aggregator: DataAggregator = request.app.state.aggregator
    items, errors = await aggregator.get_summaries(municipality=municipality, corridor=corridor)
    return {
        "items": [item.model_dump() for item in items],
        "count": len(items),
        "errors": errors,
    }
