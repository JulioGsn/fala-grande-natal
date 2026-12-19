"""Schemas Pydantic (DTOs) expostos pela API do G5."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class MunicipalityMeta(BaseModel):
    key: str
    name: str
    slug: str
    tenant: str
    center: list[float]


class RecommendationItem(BaseModel):
    id: str
    tenant: str
    municipality: str
    municipalityName: str
    municipalityUrn: str | None = None
    affectedMunicipalities: list[str] = []
    scope: str = "intra"
    summary: str = ""
    status: str = "emAnalise"
    evidence: list[str] = []
    sourceReports: list[str] = []
    corridor: str | None = None
    citizenResponse: str | None = None
    reviewedBy: str | None = None
    reviewedAt: str | None = None
    rejectionReason: str | None = None
    dateCreated: str | None = None


class ApproveRequest(BaseModel):
    id: str = Field(..., min_length=1)
    tenant: str = Field(..., min_length=1)
    citizenResponse: str = Field(..., description="Texto de resposta ao cidadão (máx. 400 chars).")


class RejectRequest(BaseModel):
    id: str = Field(..., min_length=1)
    tenant: str = Field(..., min_length=1)
    rejectionReason: str | None = Field(default=None, max_length=500)


class DecisionAuditEntry(BaseModel):
    id: int
    recommendationId: str
    tenant: str
    decision: Literal["aprovada", "rejeitada"]
    citizenResponse: str | None = None
    rejectionReason: str | None = None
    reviewedBy: str
    reviewedAt: str
    orionStatusCode: int


class DecisionResponse(BaseModel):
    ok: bool
    id: str
    tenant: str
    status: str
    citizenResponse: str | None = None
    rejectionReason: str | None = None
    reviewedBy: str
    reviewedAt: str
    orionStatusCode: int
    auditId: int


class DiscussionSummaryItem(BaseModel):
    id: str
    tenant: str
    municipality: str
    municipalityName: str
    scope: str = "intra"
    summary: str = ""
    corridor: str | None = None
    theme: str | None = None
    dateCreated: str | None = None
    coordinates: list[float] | None = None  # [lon, lat]


class CitizenReportItem(BaseModel):
    id: str
    tenant: str
    municipality: str
    municipalityName: str
    theme: str = "outro"
    description: str = ""
    channel: str = "fediverse"
    status: str | None = None
    addressString: str | None = None
    refRoadSegment: str | None = None
    requestedDatetime: str | None = None
    approximateLocation: bool = True
    coordinates: list[float] | None = None  # [lon, lat]


class AlertItem(BaseModel):
    id: str
    tenant: str
    municipality: str
    municipalityName: str
    subCategory: str | None = None
    severity: str = "medium"
    description: str = ""
    corridor: str | None = None
    dateIssued: str | None = None
    coordinates: list[float] | None = None


class TrafficFlowItem(BaseModel):
    id: str
    tenant: str
    municipality: str
    municipalityName: str
    name: str
    corridor: str | None = None
    averageVehicleSpeed: float | None = None
    intensity: int | None = None
    occupancy: float | None = None
    congested: bool = False
    dateObserved: str | None = None
    geometryType: str = "Point"
    coordinates: Any = None


class VehicleItem(BaseModel):
    id: str
    tenant: str
    municipality: str
    municipalityName: str
    name: str
    speed: float | None = None
    serviceStatus: str = "onRoute"
    delaySeconds: int = 0
    occupancyStatus: str | None = None
    corridor: str | None = None
    refRoute: str | None = None
    coordinates: list[float] | None = None


class WeatherItem(BaseModel):
    id: str
    tenant: str
    municipality: str
    municipalityName: str
    temperature: float | None = None
    dateObserved: str | None = None
    coordinates: list[float] | None = None


class MapEntitiesResponse(BaseModel):
    citizenReports: list[CitizenReportItem] = []
    alerts: list[AlertItem] = []
    trafficFlows: list[TrafficFlowItem] = []
    vehicles: list[VehicleItem] = []
    weather: list[WeatherItem] = []
    discussionSummaries: list[DiscussionSummaryItem] = []
    municipalities: list[MunicipalityMeta] = []
    errors: list[dict[str, str]] = []


class IndicatorsResponse(BaseModel):
    totals: dict[str, Any]
    reportsByTheme: list[dict[str, Any]]
    byMunicipality: list[dict[str, Any]]
    trafficBySegment: list[dict[str, Any]]
    alertsBySeverity: list[dict[str, Any]]
    recommendationsByStatus: list[dict[str, Any]]
    recommendationsByScope: list[dict[str, Any]]
    errors: list[dict[str, str]] = []


class HistorySeriesResponse(BaseModel):
    tenant: str
    entityId: str
    attr: str
    points: list[dict[str, Any]]
