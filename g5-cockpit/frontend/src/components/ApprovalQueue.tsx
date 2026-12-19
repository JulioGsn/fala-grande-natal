import { useState } from 'react';
import {
  Bell,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Globe2,
  History,
  Lock,
  MapPin,
  MessageSquareText,
  Trash2,
  XCircle,
} from 'lucide-react';
import { ApiError, api } from '../api/client';
import type {
  AuthState,
  DecisionAuditEntry,
  DiscussionSummaryItem,
  NotificationEventItem,
  RecommendationItem,
  SubscriptionsStatusResponse,
} from '../types/domain';
import { ApprovalModal } from './ApprovalModal';

interface ApprovalQueueProps {
  recommendations: RecommendationItem[];
  summaries: DiscussionSummaryItem[];
  auditEntries: DecisionAuditEntry[];
  subscriptionsStatus: SubscriptionsStatusResponse | null;
  recentNotifications: NotificationEventItem[];
  liveToast: string | null;
  onDismissToast: () => void;
  maxLen: number;
  auth: AuthState;
  onLogin: () => void;
  onDecisionDone: () => void;
}

const STATUS_BADGE: Record<string, { label: string; className: string }> = {
  emAnalise: { label: 'Em análise', className: 'bg-amber-100 text-amber-800 border-amber-200' },
  aprovada: { label: 'Aprovada', className: 'bg-emerald-100 text-emerald-800 border-emerald-200' },
  rejeitada: { label: 'Rejeitada', className: 'bg-rose-100 text-rose-800 border-rose-200' },
};

function formatMunUrn(urn: string): string {
  const parts = urn.split(':');
  return parts[parts.length - 1] || urn;
}

export function ApprovalQueue({
  recommendations,
  summaries,
  auditEntries,
  subscriptionsStatus,
  recentNotifications,
  liveToast,
  onDismissToast,
  maxLen,
  auth,
  onLogin,
  onDecisionDone,
}: ApprovalQueueProps) {
  const [statusFilter, setStatusFilter] = useState<'emAnalise' | 'aprovada' | 'rejeitada' | 'todas'>('emAnalise');
  const [showAudit, setShowAudit] = useState(false);
  const [showSubs, setShowSubs] = useState(false);
  const [webhookInput, setWebhookInput] = useState('');
  const [subBusy, setSubBusy] = useState(false);
  const [subFeedback, setSubFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [modalState, setModalState] = useState<{
    mode: 'approve' | 'reject';
    rec: RecommendationItem;
  } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const activeTenantsCount =
    subscriptionsStatus?.activeByTenant.filter((t) => t.active).length ?? 0;
  const totalTenantsCount = subscriptionsStatus?.activeByTenant.length || 5;

  const handleRegisterSubs = async () => {
    setSubBusy(true);
    setSubFeedback(null);
    try {
      const target = webhookInput.trim() || undefined;
      const res = await api.registerSubscriptions(target);
      const okCount = res.results.filter((r) => r.ok).length;
      setSubFeedback({
        type: res.ok ? 'ok' : 'err',
        text: `Inscrições registradas: ${okCount}/${res.results.length} tenants apontando para ${res.endpointUri}.`,
      });
      onDecisionDone();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Erro ao registrar subscriptions.';
      setSubFeedback({ type: 'err', text: msg });
    } finally {
      setSubBusy(false);
    }
  };

  const handleRemoveSubs = async () => {
    setSubBusy(true);
    setSubFeedback(null);
    try {
      const res = await api.unregisterSubscriptions();
      const okCount = res.results.filter((r) => r.ok).length;
      setSubFeedback({
        type: res.ok ? 'ok' : 'err',
        text: `Inscrições removidas em ${okCount}/${res.results.length} tenants.`,
      });
      onDecisionDone();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Erro ao remover subscriptions.';
      setSubFeedback({ type: 'err', text: msg });
    } finally {
      setSubBusy(false);
    }
  };

  const filtered = recommendations.filter((item) =>
    statusFilter === 'todas' ? true : item.status === statusFilter
  );
  const interItems = filtered.filter((r) => r.scope === 'inter');
  const intraItems = filtered.filter((r) => r.scope !== 'inter');

  const openAction = (mode: 'approve' | 'reject', rec: RecommendationItem) => {
    if (auth.enabled && !auth.authenticated) {
      onLogin();
      return;
    }
    setModalError(null);
    setModalState({ mode, rec });
  };

  const handleApprove = async (citizenResponse: string) => {
    if (!modalState) return;
    setSubmitting(true);
    setModalError(null);
    try {
      const res = await api.approveRecommendation({
        id: modalState.rec.id,
        tenant: modalState.rec.tenant,
        citizenResponse,
      });
      setModalState(null);
      setBanner({
        type: 'ok',
        text: `Recomendação aprovada por ${res.reviewedBy} em ${new Date(res.reviewedAt).toLocaleString('pt-BR')} (tenant: ${modalState.rec.tenant}).`,
      });
      onDecisionDone();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Erro ao aprovar recomendação.';
      setModalError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleReject = async (rejectionReason: string) => {
    if (!modalState) return;
    setSubmitting(true);
    setModalError(null);
    try {
      const res = await api.rejectRecommendation({
        id: modalState.rec.id,
        tenant: modalState.rec.tenant,
        rejectionReason: rejectionReason || undefined,
      });
      setModalState(null);
      setBanner({
        type: 'ok',
        text: `Recomendação rejeitada por ${res.reviewedBy} (tenant: ${modalState.rec.tenant}). Nenhuma resposta enviada ao G3.`,
      });
      onDecisionDone();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Erro ao rejeitar recomendação.';
      setModalError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const renderCard = (rec: RecommendationItem) => {
    const badge = STATUS_BADGE[rec.status] ?? {
      label: rec.status,
      className: 'bg-slate-100 text-slate-700 border-slate-200',
    };
    const isInter = rec.scope === 'inter';
    const isPending = rec.status === 'emAnalise';
    const relatedSummaries = summaries.filter(
      (s) =>
        s.municipality === rec.municipality &&
        (rec.corridor ? s.corridor === rec.corridor || !s.corridor : true)
    );

    return (
      <article
        key={`${rec.tenant}-${rec.id}`}
        className={`bg-white rounded-xl border shadow-sm overflow-hidden transition hover:shadow-md ${
          isInter ? 'border-indigo-200' : 'border-slate-200'
        }`}
      >
        <div className="p-4 sm:p-5 space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
                  isInter
                    ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                    : 'bg-sky-50 text-sky-700 border-sky-200'
                }`}
              >
                {isInter ? <Globe2 className="h-3 w-3" /> : <MapPin className="h-3 w-3" />}
                {isInter ? 'Intermunicipal' : 'Intramunicipal'}
              </span>
              <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${badge.className}`}>
                {badge.label}
              </span>
              {rec.corridor && (
                <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-700">
                  {rec.corridor}
                </span>
              )}
            </div>
            <span className="text-[11px] font-mono text-slate-500">
              tenant: <strong>{rec.tenant}</strong>
            </span>
          </div>

          <div>
            <p className="text-sm text-slate-800 leading-relaxed">{rec.summary}</p>
            <p className="mt-1.5 text-xs text-slate-500">
              Municípios afetados:{' '}
              <strong className="text-slate-700">
                {rec.affectedMunicipalities.length > 0
                  ? rec.affectedMunicipalities.map(formatMunUrn).join(' · ')
                  : rec.municipalityName}
              </strong>
            </p>
          </div>

          {rec.evidence.length > 0 && (
            <div className="bg-slate-50 rounded-lg border border-slate-100 p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                Evidências ({rec.evidence.length})
              </p>
              <ul className="space-y-1 text-xs text-slate-700 list-disc list-inside">
                {rec.evidence.map((ev, idx) => (
                  <li key={idx}>{ev}</li>
                ))}
              </ul>
            </div>
          )}

          {relatedSummaries.length > 0 && (
            <div className="bg-blue-50/70 rounded-lg border border-blue-100 p-3 space-y-1">
              <p className="text-[11px] font-semibold text-blue-800 flex items-center gap-1">
                <MessageSquareText className="h-3.5 w-3.5" />
                Síntese cidadã relacionada (G4)
              </p>
              <p className="text-xs text-blue-900/90 leading-relaxed">{relatedSummaries[0].summary}</p>
            </div>
          )}

          {rec.citizenResponse && (
            <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-emerald-700 mb-1">
                Resposta aprovada para o cidadão (G3)
              </p>
              <p className="text-xs text-emerald-950 leading-relaxed">{rec.citizenResponse}</p>
            </div>
          )}

          {rec.rejectionReason && (
            <div className="bg-rose-50 border border-rose-200 rounded-lg p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-rose-700 mb-1">
                Motivo da rejeição
              </p>
              <p className="text-xs text-rose-900">{rec.rejectionReason}</p>
            </div>
          )}

          <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
            <div className="text-[11px] text-slate-500 flex items-center gap-2">
              <span className="truncate max-w-[260px]" title={rec.id}>
                ID: {rec.id}
              </span>
              {rec.reviewedBy && rec.reviewedAt && (
                <span className="inline-flex items-center gap-1 text-slate-600">
                  <Clock className="h-3 w-3" />
                  {rec.reviewedBy} · {new Date(rec.reviewedAt).toLocaleString('pt-BR')}
                </span>
              )}
            </div>

            {isPending && (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => openAction('reject', rec)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium border border-rose-200 text-rose-700 bg-rose-50 hover:bg-rose-100 transition"
                >
                  {auth.enabled && !auth.authenticated ? <Lock className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
                  Rejeitar
                </button>
                <button
                  type="button"
                  onClick={() => openAction('approve', rec)}
                  className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-lg text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 transition"
                >
                  {auth.enabled && !auth.authenticated ? <Lock className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                  Aprovar e responder
                </button>
              </div>
            )}
          </div>
        </div>
      </article>
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Fila de Recomendações (Humano no Circuito)</h2>
          <p className="text-xs text-slate-600">
            Nada é publicado ao cidadão sem aprovação do gestor. O PATCH grava <code>status</code> e{' '}
            <code>citizenResponse</code> juntos na mesma entidade do Orion-LD.
          </p>
        </div>

        <div className="inline-flex bg-white border border-slate-200 rounded-lg p-1 shadow-sm">
          {(
            [
              ['emAnalise', 'Em análise'],
              ['aprovada', 'Aprovadas'],
              ['rejeitada', 'Rejeitadas'],
              ['todas', 'Todas'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setStatusFilter(key)}
              className={`px-3 py-1 text-xs font-medium rounded-md transition ${
                statusFilter === key
                  ? 'bg-slate-900 text-white'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {liveToast && (
        <div className="px-4 py-3 rounded-lg text-xs border bg-blue-50 border-blue-200 text-blue-900 flex items-center justify-between gap-3">
          <span className="inline-flex items-center gap-2">
            <Bell className="h-4 w-4 text-blue-600 shrink-0" />
            {liveToast}
          </span>
          <button type="button" onClick={onDismissToast} className="font-semibold">
            Fechar
          </button>
        </div>
      )}

      {banner && (
        <div
          className={`px-4 py-3 rounded-lg text-xs border flex items-center justify-between ${
            banner.type === 'ok'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
              : 'bg-rose-50 border-rose-200 text-rose-900'
          }`}
        >
          <span>{banner.text}</span>
          <button type="button" onClick={() => setBanner(null)} className="font-semibold ml-3">
            Fechar
          </button>
        </div>
      )}

      {filtered.length === 0 ? (
        <div className="bg-white border border-dashed border-slate-300 rounded-xl p-10 text-center space-y-2">
          <p className="text-sm font-medium text-slate-700">
            Nenhuma recomendação encontrada para este filtro.
          </p>
          <p className="text-xs text-slate-500">
            Para testar sem o G4, execute{' '}
            <code className="bg-slate-100 px-1.5 py-0.5 rounded">docker compose --profile demo up -d --build</code>.
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          <section className="space-y-3">
            <h3 className="text-sm font-semibold text-indigo-900 flex items-center gap-2">
              <Globe2 className="h-4 w-4 text-indigo-600" />
              Escopo Regional / Intermunicipal ({interItems.length})
            </h3>
            {interItems.length === 0 ? (
              <p className="text-xs text-slate-500 bg-white border border-slate-200 rounded-lg p-4">
                Nenhuma recomendação intermunicipal neste filtro.
              </p>
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">{interItems.map(renderCard)}</div>
            )}
          </section>

          <section className="space-y-3">
            <h3 className="text-sm font-semibold text-sky-900 flex items-center gap-2">
              <MapPin className="h-4 w-4 text-sky-600" />
              Escopo Local / Intramunicipal ({intraItems.length})
            </h3>
            {intraItems.length === 0 ? (
              <p className="text-xs text-slate-500 bg-white border border-slate-200 rounded-lg p-4">
                Nenhuma recomendação intramunicipal neste filtro.
              </p>
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">{intraItems.map(renderCard)}</div>
            )}
          </section>
        </div>
      )}

      {summaries.length > 0 && (
        <section className="space-y-3">
          <h3 className="text-sm font-semibold text-teal-900 flex items-center gap-2">
            <MessageSquareText className="h-4 w-4 text-teal-600" />
            Sínteses de Debate Cidadão — G4 ({summaries.length})
          </h3>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {summaries.map((sum) => (
              <article
                key={`${sum.tenant}-${sum.id}`}
                className="bg-white rounded-xl border border-teal-200 shadow-sm p-4 space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-teal-50 text-teal-800 border border-teal-200">
                      {sum.scope === 'inter' ? 'Intermunicipal' : 'Intramunicipal'}
                    </span>
                    <span className="text-xs font-medium text-slate-700">{sum.municipalityName}</span>
                    {sum.corridor && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] bg-slate-100 text-slate-700">
                        {sum.corridor}
                      </span>
                    )}
                    {sum.theme && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] bg-violet-50 text-violet-700">
                        #{sum.theme}
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] font-mono text-slate-500">tenant: {sum.tenant}</span>
                </div>
                <p className="text-sm text-slate-800 leading-relaxed">{sum.summary}</p>
                <p className="text-[11px] font-mono text-slate-400 truncate" title={sum.id}>
                  ID: {sum.id}
                </p>
              </article>
            ))}
          </div>
        </section>
      )}

      <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <button
          type="button"
          onClick={() => setShowSubs((prev) => !prev)}
          className="w-full px-5 py-3 flex items-center justify-between text-left hover:bg-slate-50 transition"
        >
          <span className="text-sm font-semibold text-slate-800 flex items-center gap-2">
            <Bell className="h-4 w-4 text-blue-600" />
            Inscrição NGSI-LD (<code>DiscussionSummary</code>)
            <span
              className={`ml-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                activeTenantsCount > 0
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : 'bg-amber-50 text-amber-800 border-amber-200'
              }`}
            >
              {activeTenantsCount}/{totalTenantsCount} tenants inscritos
            </span>
            {recentNotifications.length > 0 && (
              <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-100 text-blue-800">
                {recentNotifications.length} recebida(s)
              </span>
            )}
          </span>
          {showSubs ? <ChevronUp className="h-4 w-4 text-slate-500" /> : <ChevronDown className="h-4 w-4 text-slate-500" />}
        </button>

        {showSubs && (
          <div className="border-t border-slate-200 p-4 space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-2 text-slate-600">
              <span>
                Endpoint configurado:{' '}
                <code className="bg-slate-100 px-1.5 py-0.5 rounded">
                  {subscriptionsStatus?.endpointUri || 'não configurado (defina G5_PUBLIC_WEBHOOK_URL)'}
                </code>
              </span>
              {!subscriptionsStatus?.configured && (
                <span className="text-amber-700">
                  Para o Orion do Codespace entregar push, informe uma URL pública HTTPS do backend G5.
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <input
                type="url"
                value={webhookInput}
                onChange={(e) => setWebhookInput(e.target.value)}
                placeholder={subscriptionsStatus?.endpointUri || 'https://<url-publica-do-g5>/api/v1/notifications'}
                className="flex-1 min-w-[260px] border border-slate-300 rounded-lg px-3 py-1.5 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <button
                type="button"
                onClick={() => void handleRegisterSubs()}
                disabled={subBusy}
                className="px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-semibold transition"
              >
                {subBusy ? 'Processando...' : 'Inscrever nos 5 tenants'}
              </button>
              {activeTenantsCount > 0 && (
                <button
                  type="button"
                  onClick={() => void handleRemoveSubs()}
                  disabled={subBusy}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 font-medium transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Remover inscrições
                </button>
              )}
            </div>

            {subFeedback && (
              <div
                className={`px-3 py-2 rounded-lg border ${
                  subFeedback.type === 'ok'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-rose-50 border-rose-200 text-rose-800'
                }`}
              >
                {subFeedback.text}
              </div>
            )}

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
              {(subscriptionsStatus?.activeByTenant ?? []).map((item) => (
                <div
                  key={item.tenant}
                  className={`rounded-lg border px-2.5 py-2 ${
                    item.active ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-slate-50 border-slate-200 text-slate-600'
                  }`}
                >
                  <p className="font-mono font-semibold">{item.tenant}</p>
                  <p className="text-[11px]">{item.active ? 'Inscrito' : item.error ? 'Erro ao consultar' : 'Não inscrito'}</p>
                </div>
              ))}
            </div>

            <div className="space-y-1.5">
              <p className="font-semibold text-slate-700">
                Últimas notificações recebidas via webhook ({recentNotifications.length})
              </p>
              {recentNotifications.length === 0 ? (
                <p className="text-slate-500">Nenhuma notificação push recebida ainda.</p>
              ) : (
                <ul className="divide-y divide-slate-100 border border-slate-200 rounded-lg overflow-hidden">
                  {recentNotifications.slice(0, 8).map((ev, idx) => (
                    <li key={`${ev.receivedAt}-${ev.entityId}-${idx}`} className="px-3 py-2 flex flex-wrap items-start justify-between gap-2 bg-white">
                      <div className="space-y-0.5 min-w-0">
                        <p className="font-medium text-slate-800">
                          <span className="font-mono text-blue-700">{ev.entityType}</span> ·{' '}
                          <span>{ev.municipalityName || ev.tenant}</span>
                          {ev.corridor ? ` · ${ev.corridor}` : ''}
                        </p>
                        {ev.summary && <p className="text-slate-600 truncate max-w-xl">{ev.summary}</p>}
                      </div>
                      <span className="text-[11px] text-slate-500 whitespace-nowrap">
                        {new Date(ev.receivedAt).toLocaleTimeString('pt-BR')}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </section>

      <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <button
          type="button"
          onClick={() => setShowAudit((prev) => !prev)}
          className="w-full px-5 py-3 flex items-center justify-between text-left hover:bg-slate-50 transition"
        >
          <span className="text-sm font-semibold text-slate-800 flex items-center gap-2">
            <History className="h-4 w-4 text-slate-500" />
            Trilha de Auditoria — Humano no Circuito ({auditEntries.length})
          </span>
          {showAudit ? <ChevronUp className="h-4 w-4 text-slate-500" /> : <ChevronDown className="h-4 w-4 text-slate-500" />}
        </button>

        {showAudit && (
          <div className="border-t border-slate-200 overflow-x-auto">
            {auditEntries.length === 0 ? (
              <p className="p-4 text-xs text-slate-500">Nenhuma decisão registrada ainda nesta instância.</p>
            ) : (
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-4 py-2 font-semibold">Quando</th>
                    <th className="px-4 py-2 font-semibold">Gestor</th>
                    <th className="px-4 py-2 font-semibold">Decisão</th>
                    <th className="px-4 py-2 font-semibold">Tenant</th>
                    <th className="px-4 py-2 font-semibold">Recomendação</th>
                    <th className="px-4 py-2 font-semibold">Resumo / Resposta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditEntries.map((entry) => (
                    <tr key={entry.id}>
                      <td className="px-4 py-2 whitespace-nowrap text-slate-600">
                        {new Date(entry.reviewedAt).toLocaleString('pt-BR')}
                      </td>
                      <td className="px-4 py-2 font-medium">{entry.reviewedBy}</td>
                      <td className="px-4 py-2">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                            entry.decision === 'aprovada'
                              ? 'bg-emerald-100 text-emerald-800'
                              : 'bg-rose-100 text-rose-800'
                          }`}
                        >
                          {entry.decision}
                        </span>
                      </td>
                      <td className="px-4 py-2 font-mono">{entry.tenant}</td>
                      <td className="px-4 py-2 font-mono max-w-[200px] truncate" title={entry.recommendationId}>
                        {entry.recommendationId}
                      </td>
                      <td className="px-4 py-2 text-slate-600 max-w-xs truncate">
                        {entry.citizenResponse || entry.rejectionReason || '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </section>

      {modalState && (
        <ApprovalModal
          mode={modalState.mode}
          recommendation={modalState.rec}
          maxLen={maxLen}
          submitting={submitting}
          error={modalError}
          onClose={() => setModalState(null)}
          onConfirmApprove={handleApprove}
          onConfirmReject={handleReject}
        />
      )}
    </div>
  );
}
