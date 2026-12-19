import { getAccessToken } from '../auth/keycloak';
import type {
  DecisionAuditEntry,
  DiscussionSummaryItem,
  HealthResponse,
  HistorySeriesResponse,
  IndicatorsResponse,
  MapEntitiesResponse,
  MetaResponse,
  NotificationEventItem,
  RecommendationItem,
  SubscriptionsStatusResponse,
} from '../types/domain';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '');

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  const headers = new Headers(options.headers);
  if (!headers.has('Accept')) headers.set('Accept', 'application/json');
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!resp.ok) {
    let detail = `Erro HTTP ${resp.status}`;
    try {
      const data = await resp.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignora erro de parse
    }
    throw new ApiError(resp.status, detail);
  }
  return (await resp.json()) as T;
}

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && String(v).trim() !== '') {
      qs.set(k, String(v));
    }
  }
  const str = qs.toString();
  return str ? `?${str}` : '';
}

export const api = {
  health: () => request<HealthResponse>('/health'),
  meta: () => request<MetaResponse>('/meta'),

  recommendations: (filters: {
    municipality?: string;
    scope?: string;
    status?: string;
    corridor?: string;
  }) =>
    request<{ items: RecommendationItem[]; count: number; errors: Array<{ error: string }> }>(
      `/recommendations${buildQuery(filters)}`
    ),

  summaries: (filters: { municipality?: string; corridor?: string }) =>
    request<{ items: DiscussionSummaryItem[]; count: number }>(
      `/summaries${buildQuery(filters)}`
    ),

  audit: (limit = 30) => request<DecisionAuditEntry[]>(`/recommendations/audit?limit=${limit}`),

  approveRecommendation: (payload: { id: string; tenant: string; citizenResponse: string }) =>
    request<{ ok: boolean; status: string; reviewedBy: string; reviewedAt: string }>(
      '/recommendations/approve',
      { method: 'POST', body: JSON.stringify(payload) }
    ),

  rejectRecommendation: (payload: { id: string; tenant: string; rejectionReason?: string }) =>
    request<{ ok: boolean; status: string; reviewedBy: string; reviewedAt: string }>(
      '/recommendations/reject',
      { method: 'POST', body: JSON.stringify(payload) }
    ),

  mapEntities: (filters: { municipality?: string; theme?: string; corridor?: string }) =>
    request<MapEntitiesResponse>(`/map/entities${buildQuery(filters)}`),

  indicators: (filters: { municipality?: string; corridor?: string }) =>
    request<IndicatorsResponse>(`/indicators${buildQuery(filters)}`),

  historySeries: (params: { tenant: string; entityId: string; attr: string; lastN?: number }) =>
    request<HistorySeriesResponse>(
      `/history/series${buildQuery({
        tenant: params.tenant,
        entity_id: params.entityId,
        attr: params.attr,
        last_n: params.lastN ?? 50,
      })}`
    ),

  subscriptionsStatus: () => request<SubscriptionsStatusResponse>('/subscriptions'),

  registerSubscriptions: (endpointUri?: string) =>
    request<{ ok: boolean; endpointUri: string; results: Array<{ tenant: string; ok: boolean; error?: string | null }> }>(
      '/subscriptions/register',
      {
        method: 'POST',
        body: JSON.stringify(endpointUri ? { endpointUri } : {}),
      }
    ),

  unregisterSubscriptions: () =>
    request<{ ok: boolean; results: Array<{ tenant: string; ok: boolean; error?: string | null }> }>(
      '/subscriptions',
      { method: 'DELETE' }
    ),

  recentNotifications: (limit = 20) =>
    request<{ items: NotificationEventItem[]; count: number }>(
      `/notifications/recent?limit=${limit}`
    ),
};
