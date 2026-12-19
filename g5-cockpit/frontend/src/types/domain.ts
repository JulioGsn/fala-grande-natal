export interface MunicipalityMeta {
  key: string;
  name: string;
  slug: string;
  tenant: string;
  center: [number, number]; // [lon, lat]
}

export interface HealthResponse {
  status: string;
  service: string;
  dependencies: {
    brokers: Record<string, { ok: boolean; status_code?: number; version?: string; error?: string }>;
    quantumleap: { ok: boolean; status_code?: number; version?: string; error?: string };
    keycloak: { ok: boolean; enabled?: boolean; realm?: string; error?: string };
    orionReady: boolean;
  };
}

export interface MetaResponse {
  municipalities: MunicipalityMeta[];
  themes: string[];
  corridors: string[];
  citizenResponseMaxLen: number;
  auth: {
    enabled: boolean;
    realm: string;
    clientId: string;
    requiredRole: string;
    publicUrl: string;
  };
}

export interface RecommendationItem {
  id: string;
  tenant: string;
  municipality: string;
  municipalityName: string;
  municipalityUrn?: string | null;
  affectedMunicipalities: string[];
  scope: string;
  summary: string;
  status: string;
  evidence: string[];
  sourceReports: string[];
  corridor?: string | null;
  citizenResponse?: string | null;
  reviewedBy?: string | null;
  reviewedAt?: string | null;
  rejectionReason?: string | null;
  dateCreated?: string | null;
}

export interface DecisionAuditEntry {
  id: number;
  recommendationId: string;
  tenant: string;
  decision: 'aprovada' | 'rejeitada';
  citizenResponse?: string | null;
  rejectionReason?: string | null;
  reviewedBy: string;
  reviewedAt: string;
  orionStatusCode: number;
}

export interface DiscussionSummaryItem {
  id: string;
  tenant: string;
  municipality: string;
  municipalityName: string;
  scope: string;
  summary: string;
  corridor?: string | null;
  theme?: string | null;
  dateCreated?: string | null;
  coordinates?: [number, number] | null;
}

export interface CitizenReportItem {
  id: string;
  tenant: string;
  municipality: string;
  municipalityName: string;
  theme: string;
  description: string;
  channel: string;
  status?: string | null;
  addressString?: string | null;
  refRoadSegment?: string | null;
  requestedDatetime?: string | null;
  approximateLocation: boolean;
  coordinates?: [number, number] | null; // [lon, lat]
}

export interface AlertItem {
  id: string;
  tenant: string;
  municipality: string;
  municipalityName: string;
  subCategory?: string | null;
  severity: string;
  description: string;
  corridor?: string | null;
  dateIssued?: string | null;
  coordinates?: [number, number] | null;
}

export interface TrafficFlowItem {
  id: string;
  tenant: string;
  municipality: string;
  municipalityName: string;
  name: string;
  corridor?: string | null;
  averageVehicleSpeed?: number | null;
  intensity?: number | null;
  occupancy?: number | null;
  congested: boolean;
  dateObserved?: string | null;
  geometryType: string;
  coordinates: unknown;
}

export interface VehicleItem {
  id: string;
  tenant: string;
  municipality: string;
  municipalityName: string;
  name: string;
  speed?: number | null;
  serviceStatus: string;
  delaySeconds: number;
  occupancyStatus?: string | null;
  corridor?: string | null;
  refRoute?: string | null;
  coordinates?: [number, number] | null;
}

export interface WeatherItem {
  id: string;
  tenant: string;
  municipality: string;
  municipalityName: string;
  temperature?: number | null;
  dateObserved?: string | null;
  coordinates?: [number, number] | null;
}

export interface MapEntitiesResponse {
  citizenReports: CitizenReportItem[];
  alerts: AlertItem[];
  trafficFlows: TrafficFlowItem[];
  vehicles: VehicleItem[];
  weather: WeatherItem[];
  discussionSummaries: DiscussionSummaryItem[];
  municipalities: MunicipalityMeta[];
  errors: Array<{ tenant: string; broker: string; entityType: string; error: string }>;
}

export interface IndicatorsResponse {
  totals: {
    reports: number;
    approximateReports: number;
    alerts: number;
    vehicles: number;
    delayedVehicles: number;
    trafficSegments: number;
    congestedSegments: number;
    avgSpeedKmh: number | null;
    br101AvgSpeedKmh: number | null;
    recommendationsTotal: number;
    recommendationsPending: number;
    recommendationsApproved: number;
    recommendationsRejected: number;
  };
  reportsByTheme: Array<{ theme: string; count: number }>;
  byMunicipality: Array<{ key: string; name: string; reports: number; alerts: number; vehicles: number }>;
  trafficBySegment: Array<{
    id: string;
    tenant: string;
    name: string;
    municipality: string;
    corridor: string;
    averageVehicleSpeed: number;
    intensity: number;
    congested: boolean;
  }>;
  alertsBySeverity: Array<{ severity: string; count: number }>;
  recommendationsByStatus: Array<{ status: string; count: number }>;
  recommendationsByScope: Array<{ scope: string; label: string; count: number }>;
  errors: Array<{ tenant: string; broker: string; entityType: string; error: string }>;
}

export interface HistorySeriesResponse {
  tenant: string;
  entityId: string;
  attr: string;
  points: Array<{ timestamp: string; value: number | string | null }>;
}

export interface NotificationEventItem {
  receivedAt: string;
  subscriptionId: string;
  notifiedAt: string;
  tenant: string;
  entityId: string;
  entityType: string;
  summary?: string | null;
  scope?: string | null;
  corridor?: string | null;
  municipalityName?: string | null;
}

export interface SubscriptionsStatusResponse {
  configured: boolean;
  endpointUri?: string | null;
  entityTypes: string[];
  autoRegister: boolean;
  receivedCount: number;
  lastRegistration?: {
    ok: boolean;
    endpointUri: string;
    timestamp: string;
    results: Array<{ tenant: string; subscriptionId: string; ok: boolean; statusCode?: number | null; error?: string | null }>;
  } | null;
  activeByTenant: Array<{
    tenant: string;
    active: boolean;
    subscriptions: Array<{ id: string; endpointUri?: string; status?: string }>;
    error?: string | null;
  }>;
}

export interface AuthState {
  enabled: boolean;
  initialized: boolean;
  authenticated: boolean;
  unreachable: boolean;
  username: string | null;
  roles: string[];
}

export type ActiveTab = 'queue' | 'map' | 'indicators' | 'history';
