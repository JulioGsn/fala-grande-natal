import { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Clock, Search } from 'lucide-react';
import { ApiError, api } from '../api/client';
import type { HistorySeriesResponse, MunicipalityMeta } from '../types/domain';

interface HistoryChartsProps {
  municipalities: MunicipalityMeta[];
  trafficSegments: Array<{ id: string; tenant: string; name: string }>;
}

const ATTR_OPTIONS = [
  { value: 'averageVehicleSpeed', label: 'Velocidade média (averageVehicleSpeed)' },
  { value: 'intensity', label: 'Intensidade (intensity)' },
  { value: 'occupancy', label: 'Ocupação (occupancy)' },
  { value: 'temperature', label: 'Temperatura (temperature)' },
];

export function HistoryCharts({ municipalities, trafficSegments }: HistoryChartsProps) {
  const [tenant, setTenant] = useState('natal');
  const [entityId, setEntityId] = useState('urn:ngsi-ld:WeatherObserved:Natal:downtown');
  const [attr, setAttr] = useState('temperature');
  const [lastN, setLastN] = useState(50);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [series, setSeries] = useState<HistorySeriesResponse | null>(null);

  const loadSeries = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.historySeries({ tenant, entityId, attr, lastN });
      setSeries(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Erro ao consultar QuantumLeap.');
      setSeries(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadSeries();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chartData = (series?.points ?? []).map((pt) => ({
    time: new Date(pt.timestamp).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
    fullTime: pt.timestamp,
    value: typeof pt.value === 'number' ? pt.value : Number(pt.value),
  })).filter((d) => Number.isFinite(d.value));

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">Histórico de Séries Temporais (QuantumLeap)</h2>
        <p className="text-xs text-slate-600">
          Consultas enviadas pelo backend ao QuantumLeap usando o header <code>Fiware-Service</code> correspondente ao tenant.
        </p>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-2">
            <label className="block text-[11px] font-semibold text-slate-600 mb-1">Tenant</label>
            <select
              value={tenant}
              onChange={(e) => setTenant(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs"
            >
              {municipalities.map((m) => (
                <option key={m.tenant} value={m.tenant}>
                  {m.name} ({m.tenant})
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-4">
            <label className="block text-[11px] font-semibold text-slate-600 mb-1">ID da entidade NGSI-LD</label>
            <input
              type="text"
              value={entityId}
              onChange={(e) => setEntityId(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs font-mono"
            />
          </div>

          <div className="md:col-span-3">
            <label className="block text-[11px] font-semibold text-slate-600 mb-1">Atributo</label>
            <select
              value={attr}
              onChange={(e) => setAttr(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs"
            >
              {ATTR_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-1">
            <label className="block text-[11px] font-semibold text-slate-600 mb-1">Pontos</label>
            <input
              type="number"
              min={1}
              max={500}
              value={lastN}
              onChange={(e) => setLastN(Number(e.target.value) || 50)}
              className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs"
            />
          </div>

          <div className="md:col-span-2">
            <button
              type="button"
              onClick={() => void loadSeries()}
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-1.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-semibold px-3 py-2 rounded-lg"
            >
              <Search className="h-3.5 w-3.5" />
              {loading ? 'Consultando...' : 'Consultar'}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="text-slate-500">Atalhos rápidos:</span>
          <button
            type="button"
            onClick={() => {
              setTenant('natal');
              setEntityId('urn:ngsi-ld:WeatherObserved:Natal:downtown');
              setAttr('temperature');
            }}
            className="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-700"
          >
            Clima Natal (seed G1)
          </button>
          {trafficSegments.slice(0, 3).map((seg) => (
            <button
              key={seg.id}
              type="button"
              onClick={() => {
                setTenant(seg.tenant);
                setEntityId(seg.id);
                setAttr('averageVehicleSpeed');
              }}
              className="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-700"
            >
              {seg.name}
            </button>
          ))}
        </div>

        {error && (
          <div className="bg-rose-50 border border-rose-200 text-rose-800 text-xs rounded-lg px-3 py-2">
            {error}
          </div>
        )}

        {chartData.length === 0 ? (
          <div className="border border-dashed border-slate-300 rounded-lg p-12 text-center space-y-1">
            <Clock className="h-6 w-6 text-slate-400 mx-auto" />
            <p className="text-sm font-medium text-slate-700">Sem amostras históricas para esta consulta.</p>
            <p className="text-xs text-slate-500">
              Confirme se o QuantumLeap do G1 está ativo e se o tenant/entidade já recebeu atualizações.
            </p>
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="time" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip labelFormatter={(_, payload) => payload?.[0]?.payload?.fullTime ?? ''} />
              <Line
                type="monotone"
                dataKey="value"
                name={attr}
                stroke="#2563eb"
                strokeWidth={2}
                dot={{ r: 3 }}
                activeDot={{ r: 5 }}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
