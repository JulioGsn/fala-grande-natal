import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertTriangle, Bus, CheckCircle2, Gauge, MessageSquare } from 'lucide-react';
import type { IndicatorsResponse } from '../types/domain';

interface IndicatorsPanelProps {
  data: IndicatorsResponse | null;
}

const THEME_COLORS: Record<string, string> = {
  transito: '#ef4444',
  transporte: '#2563eb',
  saude: '#10b981',
  seguranca: '#f59e0b',
  outro: '#64748b',
};

const REC_COLORS: Record<string, string> = {
  emAnalise: '#f59e0b',
  aprovada: '#10b981',
  rejeitada: '#ef4444',
};

export function IndicatorsPanel({ data }: IndicatorsPanelProps) {
  if (!data) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-10 text-center text-sm text-slate-500">
        Carregando indicadores metropolitanos...
      </div>
    );
  }

  const { totals } = data;
  const kpis = [
    {
      label: 'Relatos cidadãos',
      value: totals.reports,
      hint: `${totals.approximateReports} em local aproximado`,
      icon: MessageSquare,
      accent: 'text-violet-700 bg-violet-50 border-violet-100',
    },
    {
      label: 'Alertas ativos',
      value: totals.alerts,
      hint: `${totals.congestedSegments} trecho(s) congestionado(s)`,
      icon: AlertTriangle,
      accent: 'text-rose-700 bg-rose-50 border-rose-100',
    },
    {
      label: 'Velocidade média BR-101',
      value: totals.br101AvgSpeedKmh !== null ? `${totals.br101AvgSpeedKmh} km/h` : '—',
      hint: totals.avgSpeedKmh !== null ? `Média geral: ${totals.avgSpeedKmh} km/h` : 'Sem fluxo publicado',
      icon: Gauge,
      accent:
        totals.br101AvgSpeedKmh !== null && totals.br101AvgSpeedKmh < 25
          ? 'text-rose-700 bg-rose-50 border-rose-100'
          : 'text-emerald-700 bg-emerald-50 border-emerald-100',
    },
    {
      label: 'Ônibus atrasados',
      value: `${totals.delayedVehicles} / ${totals.vehicles}`,
      hint: 'Atraso ≥ 5 minutos',
      icon: Bus,
      accent: 'text-sky-700 bg-sky-50 border-sky-100',
    },
    {
      label: 'Recomendações pendentes',
      value: totals.recommendationsPending,
      hint: `${totals.recommendationsApproved} aprovada(s) · ${totals.recommendationsRejected} rejeitada(s)`,
      icon: CheckCircle2,
      accent: 'text-amber-700 bg-amber-50 border-amber-100',
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">Indicadores de Engajamento e Criticidade</h2>
        <p className="text-xs text-slate-600">
          Consolidação em tempo quase real dos 5 tenants da Região Metropolitana de Natal.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {kpis.map(({ label, value, hint, icon: Icon, accent }) => (
          <div key={label} className={`rounded-xl border p-4 bg-white shadow-sm`}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-medium text-slate-500">{label}</span>
              <span className={`p-1.5 rounded-lg border ${accent}`}>
                <Icon className="h-4 w-4" />
              </span>
            </div>
            <p className="text-2xl font-bold text-slate-900">{value}</p>
            <p className="text-[11px] text-slate-500 mt-1">{hint}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-800 mb-3">Relatos cidadãos por tema</h3>
          {data.reportsByTheme.length === 0 ? (
            <p className="text-xs text-slate-500 py-12 text-center">Sem relatos publicados ainda.</p>
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.reportsByTheme}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="theme" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" name="Relatos" radius={[6, 6, 0, 0]}>
                  {data.reportsByTheme.map((entry) => (
                    <Cell key={entry.theme} fill={THEME_COLORS[entry.theme] ?? '#64748b'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </section>

        <section className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-800 mb-3">Relatos e alertas por município</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={data.byMunicipality}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fontSize: 11 }} interval={0} angle={-10} height={45} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar dataKey="reports" name="Relatos" fill="#7c3aed" radius={[4, 4, 0, 0]} />
              <Bar dataKey="alerts" name="Alertas" fill="#dc2626" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </section>

        <section className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-800 mb-3">Velocidade média por trecho viário (km/h)</h3>
          {data.trafficBySegment.length === 0 ? (
            <p className="text-xs text-slate-500 py-12 text-center">Sem dados de TrafficFlowObserved no momento.</p>
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.trafficBySegment} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 12 }} />
                <YAxis type="category" dataKey="name" width={140} tick={{ fontSize: 11 }} />
                <Tooltip />
                <ReferenceLine x={25} stroke="#dc2626" strokeDasharray="4 4" label={{ value: 'Crítico', fontSize: 10, fill: '#dc2626' }} />
                <Bar dataKey="averageVehicleSpeed" name="Vel. média (km/h)" radius={[0, 4, 4, 0]}>
                  {data.trafficBySegment.map((seg) => (
                    <Cell
                      key={seg.id}
                      fill={seg.congested || seg.averageVehicleSpeed < 20 ? '#dc2626' : seg.averageVehicleSpeed < 35 ? '#f59e0b' : '#16a34a'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </section>

        <section className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-800 mb-3">Recomendações por status</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={data.recommendationsByStatus}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="status" tick={{ fontSize: 12 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="count" name="Recomendações" radius={[6, 6, 0, 0]}>
                {data.recommendationsByStatus.map((entry) => (
                  <Cell key={entry.status} fill={REC_COLORS[entry.status] ?? '#2563eb'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </section>
      </div>
    </div>
  );
}
