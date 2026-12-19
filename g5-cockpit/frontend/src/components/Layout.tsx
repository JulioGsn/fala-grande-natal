import React from 'react';
import {
  Activity,
  BarChart3,
  CheckSquare,
  Clock,
  LogIn,
  LogOut,
  Map as MapIcon,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import type { ActiveTab, AuthState, HealthResponse, MunicipalityMeta } from '../types/domain';

interface LayoutProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  municipalities: MunicipalityMeta[];
  selectedMunicipality: string;
  onMunicipalityChange: (val: string) => void;
  selectedCorridor: string;
  onCorridorChange: (val: string) => void;
  autoRefresh: boolean;
  onAutoRefreshToggle: () => void;
  onRefreshNow: () => void;
  isRefreshing: boolean;
  lastUpdated: Date | null;
  pendingCount: number;
  health: HealthResponse | null;
  auth: AuthState;
  onLogin: () => void;
  onLogout: () => void;
  children: React.ReactNode;
}

const TABS: Array<{ id: ActiveTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'queue', label: 'Fila de Aprovação', icon: CheckSquare },
  { id: 'map', label: 'Mapa Metropolitano', icon: MapIcon },
  { id: 'indicators', label: 'Indicadores', icon: BarChart3 },
  { id: 'history', label: 'Histórico (QL)', icon: Clock },
];

export function Layout({
  activeTab,
  onTabChange,
  municipalities,
  selectedMunicipality,
  onMunicipalityChange,
  selectedCorridor,
  onCorridorChange,
  autoRefresh,
  onAutoRefreshToggle,
  onRefreshNow,
  isRefreshing,
  lastUpdated,
  pendingCount,
  health,
  auth,
  onLogin,
  onLogout,
  children,
}: LayoutProps) {
  const orionReady = health?.dependencies.orionReady ?? false;

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-30 bg-slate-900 text-white shadow-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-lg bg-blue-600 flex items-center justify-center font-bold text-sm tracking-tight shadow-inner">
              G5
            </div>
            <div>
              <h1 className="text-base sm:text-lg font-semibold leading-tight">
                Fala, Grande Natal! <span className="text-blue-300 font-normal">· Cockpit dos Gestores</span>
              </h1>
              <p className="text-xs text-slate-300 flex items-center gap-2">
                <span
                  className={`inline-flex items-center gap-1 ${
                    orionReady ? 'text-emerald-300' : 'text-amber-300'
                  }`}
                >
                  <Activity className="h-3 w-3" />
                  {orionReady ? 'Orion-LD conectado' : 'Orion-LD indisponível / parcial'}
                </span>
                {lastUpdated && (
                  <span className="text-slate-400">
                    · Atualizado às {lastUpdated.toLocaleTimeString('pt-BR')}
                  </span>
                )}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            {auth.enabled ? (
              auth.authenticated ? (
                <div className="flex items-center gap-2 bg-slate-800 border border-slate-700 rounded-lg px-3 py-1.5 text-xs">
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                  <span className="font-medium">{auth.username}</span>
                  <button
                    type="button"
                    onClick={onLogout}
                    className="ml-1 inline-flex items-center gap-1 text-slate-300 hover:text-white"
                    title="Sair"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sair
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={onLogin}
                  className="inline-flex items-center gap-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium px-3 py-1.5 rounded-lg transition"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  Entrar (Keycloak)
                </button>
              )
            ) : (
              <span className="inline-flex items-center gap-1 bg-amber-500/20 text-amber-200 border border-amber-400/30 rounded-lg px-2.5 py-1 text-xs">
                <ShieldAlert className="h-3.5 w-3.5" />
                Modo Demo (Auth off)
              </span>
            )}
          </div>
        </div>

        <div className="bg-slate-800/90 border-t border-slate-700/80">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 flex flex-wrap items-center justify-between gap-3 py-2">
            <nav className="flex items-center gap-1 overflow-x-auto" aria-label="Navegação do cockpit">
              {TABS.map(({ id, label, icon: Icon }) => {
                const active = activeTab === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => onTabChange(id)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs sm:text-sm font-medium whitespace-nowrap transition ${
                      active
                        ? 'bg-blue-600 text-white shadow-sm'
                        : 'text-slate-300 hover:bg-slate-700 hover:text-white'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {label}
                    {id === 'queue' && pendingCount > 0 && (
                      <span
                        className={`ml-1 px-1.5 py-0.5 text-[11px] rounded-full font-semibold ${
                          active ? 'bg-white/20 text-white' : 'bg-amber-500 text-slate-900'
                        }`}
                      >
                        {pendingCount}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

            <div className="flex items-center gap-2 flex-wrap">
              <select
                value={selectedMunicipality}
                onChange={(e) => onMunicipalityChange(e.target.value)}
                aria-label="Filtrar por município"
                className="bg-slate-900 border border-slate-600 text-slate-100 text-xs rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">Toda a Grande Natal</option>
                {municipalities.map((m) => (
                  <option key={m.key} value={m.key}>
                    {m.name}
                  </option>
                ))}
              </select>

              <select
                value={selectedCorridor}
                onChange={(e) => onCorridorChange(e.target.value)}
                aria-label="Filtrar por corredor"
                className="bg-slate-900 border border-slate-600 text-slate-100 text-xs rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">Todos os corredores</option>
                <option value="BR-101">Corredor BR-101</option>
              </select>

              <button
                type="button"
                onClick={onAutoRefreshToggle}
                className={`text-xs px-2.5 py-1.5 rounded-md border transition ${
                  autoRefresh
                    ? 'bg-emerald-600/20 border-emerald-500/50 text-emerald-200'
                    : 'bg-slate-900 border-slate-600 text-slate-300'
                }`}
              >
                Auto 10s: {autoRefresh ? 'ON' : 'OFF'}
              </button>

              <button
                type="button"
                onClick={onRefreshNow}
                disabled={isRefreshing}
                className="inline-flex items-center gap-1 bg-slate-700 hover:bg-slate-600 disabled:opacity-60 text-white text-xs font-medium px-2.5 py-1.5 rounded-md transition"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
                Atualizar
              </button>
            </div>
          </div>
        </div>
      </header>

      {auth.enabled && auth.unreachable && (
        <div className="bg-amber-50 border-b border-amber-200 text-amber-900 text-xs px-4 sm:px-6 py-2">
          <div className="max-w-7xl mx-auto flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 shrink-0 text-amber-600" />
            <span>
              Keycloak inacessível no momento — o cockpit segue em <strong>modo leitura</strong>.
              Suba o <code className="bg-amber-100 px-1 rounded">g1-core</code> para habilitar login e aprovação de recomendações.
            </span>
          </div>
        </div>
      )}

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-5">{children}</main>

      <footer className="border-t border-slate-200 bg-white py-3 px-4 sm:px-6 text-xs text-slate-500">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2">
          <span>Fala, Grande Natal! · Módulo G5 (Cockpit dos Gestores) · Integração exclusiva via Orion-LD & QuantumLeap</span>
          <span>PPGTI / UFRN · Humano no Circuito</span>
        </div>
      </footer>
    </div>
  );
}
