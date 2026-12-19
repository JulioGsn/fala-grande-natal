import { useMemo, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer } from 'react-leaflet';
import { AlertTriangle, Bus, CloudSun, MessageSquare, Route, Sparkles } from 'lucide-react';
import type { MapEntitiesResponse } from '../types/domain';

interface MetropolitanMapProps {
  data: MapEntitiesResponse | null;
  selectedTheme: string;
  onThemeChange: (theme: string) => void;
}

const THEMES = [
  { value: '', label: 'Todos os temas' },
  { value: 'transito', label: 'Trânsito' },
  { value: 'transporte', label: 'Transporte' },
  { value: 'saude', label: 'Saúde' },
  { value: 'seguranca', label: 'Segurança' },
  { value: 'outro', label: 'Outro' },
];

type BasemapKey = 'streets' | 'topo' | 'satellite';

const BASEMAPS: Record<
  BasemapKey,
  { label: string; url: string; attribution: string; maxZoom: number }
> = {
  streets: {
    label: 'Mapa: Ruas (Esri)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri',
    maxZoom: 19,
  },
  topo: {
    label: 'Mapa: Topográfico (Esri)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri',
    maxZoom: 19,
  },
  satellite: {
    label: 'Mapa: Satélite (Esri)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri',
    maxZoom: 19,
  },
};

function makeDivIcon(bg: string, label: string, border = '#ffffff', size = 26): L.DivIcon {
  return L.divIcon({
    className: 'g5-div-icon',
    html: `<div style="
      width:${size}px;height:${size}px;border-radius:9999px;
      background:${bg};border:2px solid ${border};
      color:#fff;font-size:11px;font-weight:700;
      display:flex;align-items:center;justify-content:center;
      box-shadow:0 2px 6px rgba(15,23,42,0.35);
    ">${label}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -size / 2],
  });
}

function deterministicJitter(seed: string, index: number): [number, number] {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  }
  const angle = ((Math.abs(hash) + index * 47) % 360) * (Math.PI / 180);
  const radius = 0.004 + (index % 3) * 0.0025;
  return [Math.sin(angle) * radius, Math.cos(angle) * radius];
}

function speedColor(speed: number | null | undefined, congested: boolean): string {
  if (congested || (speed !== null && speed !== undefined && speed < 20)) return '#dc2626';
  if (speed !== null && speed !== undefined && speed < 35) return '#f59e0b';
  return '#16a34a';
}

function severityColor(sev: string): string {
  if (sev === 'critical' || sev === 'high') return '#dc2626';
  if (sev === 'medium') return '#f59e0b';
  return '#2563eb';
}

const ALERT_ICON_HIGH = makeDivIcon('#dc2626', '!', '#fee2e2', 28);
const ALERT_ICON_MED = makeDivIcon('#f59e0b', '!', '#fef3c7', 26);
const BUS_ICON_OK = makeDivIcon('#0284c7', 'B', '#e0f2fe', 24);
const BUS_ICON_DELAYED = makeDivIcon('#ea580c', 'B', '#ffedd5', 26);
const SUMMARY_ICON = makeDivIcon('#0d9488', 'IA', '#ccfbf1', 28);

export function MetropolitanMap({ data, selectedTheme, onThemeChange }: MetropolitanMapProps) {
  const [basemap, setBasemap] = useState<BasemapKey>('streets');
  const [showFlow, setShowFlow] = useState(true);
  const [showAlerts, setShowAlerts] = useState(true);
  const [showVehicles, setShowVehicles] = useState(true);
  const [showReports, setShowReports] = useState(true);
  const [showSummaries, setShowSummaries] = useState(true);
  const [showWeather, setShowWeather] = useState(false);

  const reportMarkers = useMemo(() => {
    if (!data) return [];
    const approxCounters: Record<string, number> = {};
    return data.citizenReports
      .filter((r) => Array.isArray(r.coordinates) && r.coordinates.length === 2)
      .map((report) => {
        const [lon, lat] = report.coordinates!;
        let drawLat = lat;
        let drawLon = lon;
        if (report.approximateLocation) {
          const idx = approxCounters[report.municipality] ?? 0;
          approxCounters[report.municipality] = idx + 1;
          const [dLat, dLon] = deterministicJitter(report.id, idx);
          drawLat += dLat;
          drawLon += dLon;
        }
        return { report, position: [drawLat, drawLon] as [number, number] };
      });
  }, [data]);

  const summaryMarkers = useMemo(() => {
    if (!data) return [];
    const counters: Record<string, number> = {};
    return (data.discussionSummaries ?? [])
      .filter((s) => Array.isArray(s.coordinates) && s.coordinates.length === 2)
      .map((summary) => {
        const [lon, lat] = summary.coordinates!;
        const idx = counters[summary.municipality] ?? 0;
        counters[summary.municipality] = idx + 1;
        const [dLat, dLon] = deterministicJitter(summary.id, idx + 3);
        return { summary, position: [lat + dLat, lon + dLon] as [number, number] };
      });
  }, [data]);

  const counts = {
    flows: data?.trafficFlows.length ?? 0,
    alerts: data?.alerts.length ?? 0,
    vehicles: data?.vehicles.length ?? 0,
    reports: data?.citizenReports.length ?? 0,
    summaries: data?.discussionSummaries?.length ?? 0,
    weather: data?.weather.length ?? 0,
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Mapa Metropolitano da Grande Natal</h2>
          <p className="text-xs text-slate-600">
            Camadas NGSI-LD de trânsito (G2), relatos cidadãos (G3) e clima (G1). Relatos sem via/endereço aparecem como{' '}
            <strong>Local aproximado</strong>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={basemap}
            onChange={(e) => setBasemap(e.target.value as BasemapKey)}
            aria-label="Selecionar mapa base"
            className="bg-white border border-slate-300 text-slate-800 text-xs rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {(Object.entries(BASEMAPS) as Array<[BasemapKey, (typeof BASEMAPS)[BasemapKey]]>).map(
              ([key, cfg]) => (
                <option key={key} value={key}>
                  {cfg.label}
                </option>
              )
            )}
          </select>

          <select
            value={selectedTheme}
            onChange={(e) => onThemeChange(e.target.value)}
            aria-label="Filtrar relatos por tema"
            className="bg-white border border-slate-300 text-slate-800 text-xs rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {THEMES.map((t) => (
              <option key={t.value || 'all'} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setShowFlow((v) => !v)}
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition ${
            showFlow ? 'bg-emerald-50 border-emerald-300 text-emerald-800' : 'bg-white border-slate-200 text-slate-500'
          }`}
        >
          <Route className="h-3.5 w-3.5" />
          Fluxo viário ({counts.flows})
        </button>

        <button
          type="button"
          onClick={() => setShowAlerts((v) => !v)}
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition ${
            showAlerts ? 'bg-rose-50 border-rose-300 text-rose-800' : 'bg-white border-slate-200 text-slate-500'
          }`}
        >
          <AlertTriangle className="h-3.5 w-3.5" />
          Alertas ({counts.alerts})
        </button>

        <button
          type="button"
          onClick={() => setShowVehicles((v) => !v)}
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition ${
            showVehicles ? 'bg-sky-50 border-sky-300 text-sky-800' : 'bg-white border-slate-200 text-slate-500'
          }`}
        >
          <Bus className="h-3.5 w-3.5" />
          Ônibus ({counts.vehicles})
        </button>

        <button
          type="button"
          onClick={() => setShowReports((v) => !v)}
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition ${
            showReports ? 'bg-violet-50 border-violet-300 text-violet-800' : 'bg-white border-slate-200 text-slate-500'
          }`}
        >
          <MessageSquare className="h-3.5 w-3.5" />
          Relatos cidadãos ({counts.reports})
        </button>

        <button
          type="button"
          onClick={() => setShowSummaries((v) => !v)}
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition ${
            showSummaries ? 'bg-teal-50 border-teal-300 text-teal-800' : 'bg-white border-slate-200 text-slate-500'
          }`}
        >
          <Sparkles className="h-3.5 w-3.5" />
          Sínteses IA ({counts.summaries})
        </button>

        <button
          type="button"
          onClick={() => setShowWeather((v) => !v)}
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition ${
            showWeather ? 'bg-amber-50 border-amber-300 text-amber-800' : 'bg-white border-slate-200 text-slate-500'
          }`}
        >
          <CloudSun className="h-3.5 w-3.5" />
          Clima ({counts.weather})
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="h-[540px] w-full">
          <MapContainer center={[-5.83, -35.25]} zoom={11} className="h-full w-full">
            <TileLayer
              key={basemap}
              attribution={BASEMAPS[basemap].attribution}
              url={BASEMAPS[basemap].url}
              maxZoom={BASEMAPS[basemap].maxZoom}
            />

            {showFlow &&
              data?.trafficFlows.map((flow) => {
                if (flow.geometryType === 'LineString' && Array.isArray(flow.coordinates)) {
                  const positions = (flow.coordinates as Array<[number, number]>)
                    .filter((pt) => Array.isArray(pt) && pt.length >= 2)
                    .map(([lon, lat]) => [lat, lon] as [number, number]);
                  if (positions.length < 2) return null;
                  const color = speedColor(flow.averageVehicleSpeed, flow.congested);
                  return (
                    <Polyline
                      key={`${flow.tenant}-${flow.id}`}
                      positions={positions}
                      pathOptions={{ color, weight: flow.congested ? 7 : 5, opacity: 0.85 }}
                    >
                      <Popup>
                        <div className="text-xs space-y-1 min-w-[180px]">
                          <p className="font-semibold text-slate-900">{flow.name}</p>
                          <p className="text-slate-600">{flow.municipalityName} · {flow.corridor ?? 'Via'}</p>
                          <p>
                            Velocidade: <strong>{flow.averageVehicleSpeed ?? '—'} km/h</strong>
                          </p>
                          <p>Intensidade: <strong>{flow.intensity ?? '—'}</strong></p>
                          <p>
                            Situação:{' '}
                            <strong className={flow.congested ? 'text-rose-700' : 'text-emerald-700'}>
                              {flow.congested ? 'Congestionado' : 'Normal'}
                            </strong>
                          </p>
                        </div>
                      </Popup>
                    </Polyline>
                  );
                }
                return null;
              })}

            {showAlerts &&
              data?.alerts
                .filter((a) => Array.isArray(a.coordinates) && a.coordinates.length === 2)
                .map((alert) => {
                  const [lon, lat] = alert.coordinates!;
                  const isHigh = alert.severity === 'high' || alert.severity === 'critical';
                  return (
                    <Marker
                      key={`${alert.tenant}-${alert.id}`}
                      position={[lat, lon]}
                      icon={isHigh ? ALERT_ICON_HIGH : ALERT_ICON_MED}
                    >
                      <Popup>
                        <div className="text-xs space-y-1 min-w-[190px]">
                          <p className="font-semibold flex items-center gap-1" style={{ color: severityColor(alert.severity) }}>
                            Alerta ({alert.severity})
                          </p>
                          <p className="text-slate-800">{alert.description}</p>
                          <p className="text-slate-500">
                            {alert.municipalityName} {alert.corridor ? `· ${alert.corridor}` : ''}
                          </p>
                        </div>
                      </Popup>
                    </Marker>
                  );
                })}

            {showVehicles &&
              data?.vehicles
                .filter((v) => Array.isArray(v.coordinates) && v.coordinates.length === 2)
                .map((bus) => {
                  const [lon, lat] = bus.coordinates!;
                  const delayed = bus.delaySeconds >= 300 || bus.serviceStatus === 'delayed';
                  return (
                    <Marker
                      key={`${bus.tenant}-${bus.id}`}
                      position={[lat, lon]}
                      icon={delayed ? BUS_ICON_DELAYED : BUS_ICON_OK}
                    >
                      <Popup>
                        <div className="text-xs space-y-1 min-w-[180px]">
                          <p className="font-semibold text-slate-900">{bus.name}</p>
                          <p className="text-slate-600">{bus.municipalityName} · {bus.corridor ?? 'Linha'}</p>
                          <p>Velocidade: <strong>{bus.speed ?? '—'} km/h</strong></p>
                          <p>
                            Atraso:{' '}
                            <strong className={delayed ? 'text-orange-700' : 'text-emerald-700'}>
                              {Math.round(bus.delaySeconds / 60)} min
                            </strong>
                          </p>
                          {bus.occupancyStatus && <p>Ocupação: {bus.occupancyStatus}</p>}
                        </div>
                      </Popup>
                    </Marker>
                  );
                })}

            {showReports &&
              reportMarkers.map(({ report, position }) => (
                <CircleMarker
                  key={`${report.tenant}-${report.id}`}
                  center={position}
                  radius={report.approximateLocation ? 9 : 7}
                  pathOptions={{
                    color: report.approximateLocation ? '#7c3aed' : '#4c1d95',
                    fillColor: report.approximateLocation ? '#a78bfa' : '#7c3aed',
                    fillOpacity: report.approximateLocation ? 0.65 : 0.9,
                    dashArray: report.approximateLocation ? '4 2' : undefined,
                    weight: 2,
                  }}
                >
                  <Popup>
                    <div className="text-xs space-y-1.5 min-w-[200px]">
                      <div className="flex flex-wrap items-center gap-1">
                        <span className="px-1.5 py-0.5 rounded bg-violet-100 text-violet-800 font-semibold">
                          #{report.theme}
                        </span>
                        {report.approximateLocation && (
                          <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-semibold">
                            Local aproximado
                          </span>
                        )}
                      </div>
                      <p className="text-slate-800">{report.description}</p>
                      <p className="text-slate-500">
                        {report.municipalityName}
                        {report.addressString ? ` · ${report.addressString}` : ''}
                      </p>
                      {report.status && <p className="text-slate-500">Status: {report.status}</p>}
                    </div>
                  </Popup>
                </CircleMarker>
              ))}

            {showSummaries &&
              summaryMarkers.map(({ summary, position }) => (
                <Marker
                  key={`${summary.tenant}-${summary.id}`}
                  position={position}
                  icon={SUMMARY_ICON}
                >
                  <Popup maxWidth={320}>
                    <div className="text-xs space-y-1.5 min-w-[220px]">
                      <div className="flex flex-wrap items-center gap-1">
                        <span className="px-1.5 py-0.5 rounded bg-teal-100 text-teal-800 font-semibold">
                          Síntese IA (G4)
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                          {summary.scope === 'inter' ? 'Intermunicipal' : 'Intramunicipal'}
                        </span>
                        {summary.corridor && (
                          <span className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 font-medium">
                            {summary.corridor}
                          </span>
                        )}
                        {summary.theme && (
                          <span className="px-1.5 py-0.5 rounded bg-violet-50 text-violet-700 font-medium">
                            #{summary.theme}
                          </span>
                        )}
                      </div>
                      <p className="text-slate-500 font-medium">{summary.municipalityName}</p>
                      <div className="max-h-48 overflow-y-auto text-slate-800 leading-relaxed pr-1">
                        {summary.summary}
                      </div>
                    </div>
                  </Popup>
                </Marker>
              ))}

            {showWeather &&
              data?.weather
                .filter((w) => Array.isArray(w.coordinates) && w.coordinates.length === 2)
                .map((w) => {
                  const [lon, lat] = w.coordinates!;
                  return (
                    <CircleMarker
                      key={`${w.tenant}-${w.id}`}
                      center={[lat, lon]}
                      radius={14}
                      pathOptions={{ color: '#d97706', fillColor: '#fde68a', fillOpacity: 0.45, weight: 2 }}
                    >
                      <Popup>
                        <div className="text-xs space-y-1">
                          <p className="font-semibold">{w.municipalityName}</p>
                          <p>Temperatura: <strong>{w.temperature ?? '—'} °C</strong></p>
                        </div>
                      </Popup>
                    </CircleMarker>
                  );
                })}
          </MapContainer>
        </div>

        <div className="px-4 py-2.5 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center gap-4 text-[11px] text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-6 rounded bg-emerald-600 inline-block" /> Fluxo normal (&ge;35 km/h)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-6 rounded bg-amber-500 inline-block" /> Fluxo lento
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-6 rounded bg-rose-600 inline-block" /> Congestionado (&lt;20 km/h)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3 w-3 rounded-full bg-violet-600 inline-block" /> Relato exato (~100m LGPD)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3 w-3 rounded-full bg-violet-400 border border-dashed border-violet-700 inline-block" /> Local aproximado (centroide)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-4 w-4 rounded-full bg-teal-600 text-white text-[8px] font-bold inline-flex items-center justify-center">IA</span> Síntese IA (G4)
          </span>
        </div>
      </div>
    </div>
  );
}
