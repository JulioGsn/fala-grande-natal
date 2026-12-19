import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Sparkles, X, XCircle } from 'lucide-react';
import type { RecommendationItem } from '../types/domain';

interface ApprovalModalProps {
  mode: 'approve' | 'reject';
  recommendation: RecommendationItem;
  maxLen: number;
  submitting: boolean;
  error: string | null;
  onClose: () => void;
  onConfirmApprove: (citizenResponse: string) => void;
  onConfirmReject: (rejectionReason: string) => void;
}

export function ApprovalModal({
  mode,
  recommendation,
  maxLen,
  submitting,
  error,
  onClose,
  onConfirmApprove,
  onConfirmReject,
}: ApprovalModalProps) {
  const [text, setText] = useState(
    mode === 'approve' ? recommendation.citizenResponse ?? '' : ''
  );

  const trimmed = text.trim();
  const isTooLong = mode === 'approve' && trimmed.length > maxLen;
  const isEmpty = mode === 'approve' && trimmed.length === 0;

  const fillSuggestion = () => {
    const clean = recommendation.summary.replace(/\s+/g, ' ').trim();
    if (clean.length <= maxLen) {
      setText(clean);
    } else {
      setText(clean.slice(0, maxLen - 1).trimEnd() + '…');
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-xl w-full overflow-hidden">
        <div
          className={`px-5 py-4 flex items-center justify-between border-b ${
            mode === 'approve' ? 'bg-emerald-50 border-emerald-200' : 'bg-rose-50 border-rose-200'
          }`}
        >
          <div className="flex items-center gap-2">
            {mode === 'approve' ? (
              <CheckCircle2 className="h-5 w-5 text-emerald-700" />
            ) : (
              <XCircle className="h-5 w-5 text-rose-700" />
            )}
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                {mode === 'approve' ? 'Aprovar recomendação e responder ao cidadão' : 'Rejeitar recomendação'}
              </h2>
              <p className="text-xs text-slate-600">
                Tenant: <code className="bg-white/70 px-1 rounded">{recommendation.tenant}</code> · Escopo:{' '}
                {recommendation.scope === 'inter'
                  ? 'Intermunicipal'
                  : recommendation.scope === 'intra'
                    ? 'Intramunicipal'
                    : 'Local / não informado'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-500 hover:text-slate-800 p-1 rounded"
            aria-label="Fechar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="bg-slate-50 border border-slate-200 rounded-lg p-3">
            <p className="text-[11px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
              Resumo interno (não é publicado diretamente)
            </p>
            <p className="text-xs text-slate-700 leading-relaxed">{recommendation.summary}</p>
          </div>

          {mode === 'approve' ? (
            <div className="space-y-2">
              <div className="bg-amber-50 border border-amber-200 text-amber-900 rounded-lg px-3 py-2 text-xs flex items-start gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                <span>
                  <strong>Atenção: este texto será público.</strong> Ele será publicado para os cidadãos (Mastodon/Fediverso) pelo bot do G3 assim que você confirmar.
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="citizenResponse" className="text-xs font-semibold text-slate-800">
                  Resposta pública ao cidadão (<code>citizenResponse</code>)
                </label>
                <button
                  type="button"
                  onClick={fillSuggestion}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-700 hover:text-blue-900"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Sugerir a partir do resumo
                </button>
              </div>
              <textarea
                id="citizenResponse"
                rows={4}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Escreva a resposta clara e objetiva que será publicada pelo bot do G3 no Fediverso..."
                className={`w-full rounded-lg border px-3 py-2 text-sm focus:outline-none focus:ring-2 ${
                  isTooLong
                    ? 'border-rose-400 focus:ring-rose-500'
                    : 'border-slate-300 focus:ring-emerald-500'
                }`}
              />
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-500 flex items-center gap-1">
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
                  Enviado no mesmo PATCH que <code>status = aprovada</code> (dispara o G3).
                </span>
                <span
                  className={`font-mono font-semibold ${
                    isTooLong ? 'text-rose-600' : trimmed.length > maxLen * 0.9 ? 'text-amber-600' : 'text-slate-600'
                  }`}
                >
                  {trimmed.length} / {maxLen}
                </span>
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              <label htmlFor="rejectionReason" className="text-xs font-semibold text-slate-800">
                Motivo da rejeição (opcional, registro interno de auditoria)
              </label>
              <textarea
                id="rejectionReason"
                rows={3}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Descreva brevemente por que a recomendação não foi aprovada..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-rose-500"
              />
              <p className="text-xs text-slate-500">
                Nenhuma mensagem será publicada no Fediverso pelo G3.
              </p>
            </div>
          )}

          {error && (
            <div className="bg-rose-50 border border-rose-200 text-rose-800 text-xs rounded-lg px-3 py-2">
              {error}
            </div>
          )}
        </div>

        <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            className="px-3.5 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-100"
          >
            Cancelar
          </button>
          {mode === 'approve' ? (
            <button
              type="button"
              onClick={() => onConfirmApprove(trimmed)}
              disabled={submitting || isEmpty || isTooLong}
              className="px-4 py-2 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 rounded-lg transition"
            >
              {submitting ? 'Enviando PATCH...' : 'Confirmar aprovação'}
            </button>
          ) : (
            <button
              type="button"
              onClick={() => onConfirmReject(trimmed)}
              disabled={submitting}
              className="px-4 py-2 text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 disabled:opacity-50 rounded-lg transition"
            >
              {submitting ? 'Enviando PATCH...' : 'Confirmar rejeição'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
