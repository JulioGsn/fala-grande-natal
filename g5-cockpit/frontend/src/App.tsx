import { useCallback, useEffect, useState } from 'react';
import { api } from './api/client';
import { initAuth, isAuthEnabled, login, logout } from './auth/keycloak';
import { ApprovalQueue } from './components/ApprovalQueue';
import { HistoryCharts } from './components/HistoryCharts';
import { IndicatorsPanel } from './components/IndicatorsPanel';
import { Layout } from './components/Layout';
import { MetropolitanMap } from './components/MetropolitanMap';
import type {
  ActiveTab,
  AuthState,
  DecisionAuditEntry,
  DiscussionSummaryItem,
  HealthResponse,
  IndicatorsResponse,
  MapEntitiesResponse,
  MunicipalityMeta,
  NotificationEventItem,
  RecommendationItem,
  SubscriptionsStatusResponse,
} from './types/domain';

const DEFAULT_MUNICIPALITIES: MunicipalityMeta[] = [
  { key: 'natal', name: 'Natal', slug: 'Natal', tenant: 'natal', center: [-35.209, -5.795] },
  { key: 'parnamirim', name: 'Parnamirim', slug: 'Parnamirim', tenant: 'parnamirim', center: [-35.263, -5.916] },
  { key: 'saogoncalo', name: 'São Gonçalo do Amarante', slug: 'SaoGoncalo', tenant: 'saogoncalo', center: [-35.329, -5.783] },
  { key: 'macaiba', name: 'Macaíba', slug: 'Macaiba', tenant: 'macaiba', center: [-35.354, -5.858] },
  { key: 'extremoz', name: 'Extremoz', slug: 'Extremoz', tenant: 'extremoz', center: [-35.307, -5.707] },
];

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('queue');
  const [selectedMunicipality, setSelectedMunicipality] = useState('');
  const [selectedCorridor, setSelectedCorridor] = useState('');
  const [selectedTheme, setSelectedTheme] = useState('');
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);

  const [municipalities, setMunicipalities] = useState<MunicipalityMeta[]>(DEFAULT_MUNICIPALITIES);
  const [maxLen, setMaxLen] = useState(400);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [recommendations, setRecommendations] = useState<RecommendationItem[]>([]);
  const [summaries, setSummaries] = useState<DiscussionSummaryItem[]>([]);
  const [auditEntries, setAuditEntries] = useState<DecisionAuditEntry[]>([]);
  const [mapData, setMapData] = useState<MapEntitiesResponse | null>(null);
  const [indicators, setIndicators] = useState<IndicatorsResponse | null>(null);
  const [subscriptionsStatus, setSubscriptionsStatus] = useState<SubscriptionsStatusResponse | null>(null);
  const [recentNotifications, setRecentNotifications] = useState<NotificationEventItem[]>([]);
  const [liveToast, setLiveToast] = useState<string | null>(null);

  const [auth, setAuth] = useState<AuthState>({
    enabled: isAuthEnabled(),
    initialized: false,
    authenticated: false,
    unreachable: false,
    username: null,
    roles: [],
  });

  useEffect(() => {
    void initAuth().then(setAuth);
    void api
      .meta()
      .then((meta) => {
        if (meta.municipalities?.length) setMunicipalities(meta.municipalities);
        if (meta.citizenResponseMaxLen) setMaxLen(meta.citizenResponseMaxLen);
      })
      .catch(() => {
        // mantém defaults se backend estiver subindo
      });
  }, []);

  const refreshAll = useCallback(async () => {
    setIsRefreshing(true);
    try {
      const common = {
        municipality: selectedMunicipality || undefined,
        corridor: selectedCorridor || undefined,
      };
      const [h, recs, sums, aud, mapRes, indRes, subRes, notifRes] = await Promise.allSettled([
        api.health(),
        api.recommendations(common),
        api.summaries(common),
        api.audit(40),
        api.mapEntities({ ...common, theme: selectedTheme || undefined }),
        api.indicators(common),
        api.subscriptionsStatus(),
        api.recentNotifications(20),
      ]);

      if (h.status === 'fulfilled') setHealth(h.value);
      if (recs.status === 'fulfilled') setRecommendations(recs.value.items);
      if (sums.status === 'fulfilled') setSummaries(sums.value.items);
      if (aud.status === 'fulfilled') setAuditEntries(aud.value);
      if (mapRes.status === 'fulfilled') setMapData(mapRes.value);
      if (indRes.status === 'fulfilled') setIndicators(indRes.value);
      if (subRes.status === 'fulfilled') setSubscriptionsStatus(subRes.value);
      if (notifRes.status === 'fulfilled') setRecentNotifications(notifRes.value.items);
      setLastUpdated(new Date());
    } finally {
      setIsRefreshing(false);
    }
  }, [selectedMunicipality, selectedCorridor, selectedTheme]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = window.setInterval(() => {
      void refreshAll();
    }, 10000);
    return () => window.clearInterval(id);
  }, [autoRefresh, refreshAll]);

  useEffect(() => {
    if (typeof EventSource === 'undefined') return;
    const es = new EventSource('/api/v1/notifications/stream');
    const onSummary = (ev: MessageEvent<string>) => {
      try {
        const parsed = JSON.parse(ev.data) as NotificationEventItem;
        setLiveToast(
          `Nova notificação ${parsed.entityType} (${parsed.municipalityName || parsed.tenant})${
            parsed.summary ? `: ${parsed.summary.slice(0, 90)}` : ''
          }`
        );
      } catch {
        setLiveToast('Nova notificação NGSI-LD recebida.');
      }
      void refreshAll();
    };
    es.addEventListener('discussion_summary', onSummary as EventListener);
    return () => {
      es.removeEventListener('discussion_summary', onSummary as EventListener);
      es.close();
    };
  }, [refreshAll]);

  const pendingCount = recommendations.filter((r) => r.status === 'emAnalise').length;

  return (
    <Layout
      activeTab={activeTab}
      onTabChange={setActiveTab}
      municipalities={municipalities}
      selectedMunicipality={selectedMunicipality}
      onMunicipalityChange={setSelectedMunicipality}
      selectedCorridor={selectedCorridor}
      onCorridorChange={setSelectedCorridor}
      autoRefresh={autoRefresh}
      onAutoRefreshToggle={() => setAutoRefresh((v) => !v)}
      onRefreshNow={() => void refreshAll()}
      isRefreshing={isRefreshing}
      lastUpdated={lastUpdated}
      pendingCount={pendingCount}
      health={health}
      auth={auth}
      onLogin={login}
      onLogout={logout}
    >
      {activeTab === 'queue' && (
        <ApprovalQueue
          recommendations={recommendations}
          summaries={summaries}
          auditEntries={auditEntries}
          subscriptionsStatus={subscriptionsStatus}
          recentNotifications={recentNotifications}
          liveToast={liveToast}
          onDismissToast={() => setLiveToast(null)}
          maxLen={maxLen}
          auth={auth}
          onLogin={login}
          onDecisionDone={() => void refreshAll()}
        />
      )}

      {activeTab === 'map' && (
        <MetropolitanMap
          data={mapData}
          selectedTheme={selectedTheme}
          onThemeChange={setSelectedTheme}
        />
      )}

      {activeTab === 'indicators' && <IndicatorsPanel data={indicators} />}

      {activeTab === 'history' && (
        <HistoryCharts
          municipalities={municipalities}
          trafficSegments={indicators?.trafficBySegment ?? []}
        />
      )}
    </Layout>
  );
}
