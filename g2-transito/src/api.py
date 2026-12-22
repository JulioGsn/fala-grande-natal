"""
API e Painel Web de Controle do módulo G2 (Trânsito e Transporte),
integrado aos brokers federados do G1 (orion-natal e orion-metro).
"""

from contextlib import asynccontextmanager
from dataclasses import asdict
import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from src.config import load_settings
from src.orion_client import OrionLDClient
from src.simulator import VALID_SCENARIOS, TrafficSimulator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

settings = load_settings()
orion_client = OrionLDClient(settings)
simulator = TrafficSimulator(settings, orion_client)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    simulator.start()
    yield
    await simulator.stop()
    await orion_client.close()


app = FastAPI(
    title="G2 · Trânsito e Transporte — Fala, Grande Natal!",
    description="Simulador contínuo, conector replay e controle de cenários NGSI-LD integrado ao G1.",
    version="1.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict[str, Any]:
    brokers = await orion_client.check_health()
    return {
        "module": "G2 - Trânsito e Transporte",
        "running": simulator.running,
        "mode": simulator.mode,
        "scenario": simulator.active_scenario,
        "context_source": settings.context_source,
        "brokers": brokers,
    }


@app.get("/status")
async def status() -> dict[str, Any]:
    return {
        "running": simulator.running,
        "mode": simulator.mode,
        "scenario": simulator.active_scenario,
        "scenarios": VALID_SCENARIOS,
        "tick_count": simulator.tick_count,
        "static_loaded": simulator.static_loaded,
        "total_entities_published": orion_client.total_entities_published,
        "total_errors": orion_client.total_errors,
        "context_source": settings.context_source,
        "municipalities": {
            k: {"name": v.name, "slug": v.slug, "broker_url": v.broker_url, "tenant": v.tenant}
            for k, v in settings.municipalities.items()
        },
        "recent_logs": [asdict(entry) for entry in list(orion_client.recent_logs)[:12]],
    }


@app.post("/scenario/{scenario}")
async def set_scenario(scenario: str) -> dict[str, Any]:
    try:
        return await simulator.set_scenario(scenario)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/mode/{mode}")
async def set_mode(mode: str) -> dict[str, Any]:
    try:
        return await simulator.set_mode(mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/step")
async def trigger_single_step() -> dict[str, Any]:
    if simulator.mode == "replay":
        counts = await simulator.step_replay()
    else:
        counts = await simulator.step_realtime()
    return {"mode": simulator.mode, "tick": simulator.tick_count, "published_by_municipality": counts}


@app.post("/bootstrap")
async def bootstrap_static() -> dict[str, Any]:
    counts = await simulator.publish_static_gtfs()
    return {"static_loaded": simulator.static_loaded, "published_by_municipality": counts}


@app.get("/inspect/{municipality}")
async def inspect_tenant(
    municipality: str,
    entity_type: str | None = Query(default=None, alias="type"),
    local: bool = Query(default=True),
) -> dict[str, Any]:
    if municipality not in settings.municipalities:
        raise HTTPException(status_code=404, detail=f"Município desconhecido: {municipality}")
    entities = await orion_client.list_entities(municipality, entity_type=entity_type, local_only=local)
    target = settings.target_for(municipality)
    return {
        "municipality": municipality,
        "broker_url": target.broker_url,
        "tenant": target.tenant,
        "local_only": local,
        "count": len(entities),
        "entities": entities,
    }


PANEL_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>G2 · Trânsito e Transporte (Integrado ao G1)</title>
  <style>
    :root { --bg: #0f172a; --card: #1e293b; --border: #334155; --fg: #f8fafc; --muted: #94a3b8; --blue: #3b82f6; --green: #22c55e; --red: #ef4444; --amber: #f59e0b; }
    * { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }
    body { margin: 0; padding: 24px; background: var(--bg); color: var(--fg); }
    .wrap { max-width: 1080px; margin: 0 auto; display: grid; gap: 18px; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 18px; }
    h1 { margin: 0 0 6px; font-size: 22px; }
    h2 { margin: 0 0 12px; font-size: 16px; }
    p.muted { margin: 0; color: var(--muted); font-size: 13px; }
    .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    button { border: 1px solid var(--border); background: #0f172a; color: var(--fg); padding: 9px 13px; border-radius: 8px; cursor: pointer; font-weight: 600; font-size: 13px; }
    button:hover { border-color: var(--blue); }
    button.active-normal { background: #14532d; border-color: var(--green); }
    button.active-crisis { background: #7f1d1d; border-color: var(--red); }
    button.active-warn { background: #78350f; border-color: var(--amber); }
    button.active-mode { background: #1e3a8a; border-color: var(--blue); }
    .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 10px; margin-top: 12px; }
    .stat { background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 12px; }
    .stat .label { font-size: 12px; color: var(--muted); }
    .stat .val { font-size: 19px; font-weight: 700; margin-top: 4px; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { text-align: left; padding: 8px; border-bottom: 1px solid var(--border); }
    th { color: var(--muted); font-weight: 600; }
    .ok { color: var(--green); font-weight: 700; }
    .err { color: var(--red); font-weight: 700; }
    pre { background: #0b1120; border: 1px solid var(--border); border-radius: 8px; padding: 12px; overflow-x: auto; font-size: 12px; max-height: 360px; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>G2 · Trânsito e Transporte — Integrado ao Core G1</h1>
      <p class="muted">Publica GtfsRoute, GtfsStop, Vehicle, TrafficFlowObserved e Alert nos brokers federados <code>orion-natal</code> e <code>orion-metro</code> usando <code>contrato/context.jsonld</code>.</p>
      <div class="stats" id="stats"></div>
    </div>

    <div class="card">
      <h2>1. Cenários de Trânsito</h2>
      <div class="row">
        <button id="sc-normal" onclick="setScenario('normal')">🟢 Fluxo Normal</button>
        <button id="sc-br101_crisis" onclick="setScenario('br101_crisis')">🚨 Crise na BR-101 (Parnamirim ↔ Natal)</button>
        <button id="sc-prudente_semaphore" onclick="setScenario('prudente_semaphore')">🚦 Semáforo Av. Prudente (Natal)</button>
      </div>
      <h2 style="margin-top:16px">2. Modo de Ingestão</h2>
      <div class="row">
        <button id="md-realtime" onclick="setMode('realtime')">⚡ Tempo Real (Simulador)</button>
        <button id="md-replay" onclick="setMode('replay')">📼 Replay (Arquivo JSONL)</button>
        <button onclick="apiPost('/step')">⏭️ Forçar 1 Ciclo Agora</button>
      </div>
    </div>

    <div class="card">
      <h2>3. Últimos lotes enviados aos brokers do G1</h2>
      <table>
        <thead><tr><th>Hora (UTC)</th><th>Broker</th><th>NGSILD-Tenant</th><th>Qtd</th><th>Tipos</th><th>Status</th></tr></thead>
        <tbody id="logs"></tbody>
      </table>
    </div>

    <div class="card">
      <h2>4. Inspecionar entidades nos brokers do G1</h2>
      <div class="row" style="margin-bottom:10px">
        <button onclick="inspectMun('natal', 'Alert')">Alertas (orion-natal / natal)</button>
        <button onclick="inspectMun('parnamirim', 'Alert')">Alertas (orion-metro / parnamirim)</button>
        <button onclick="inspectMun('natal', 'TrafficFlowObserved')">Fluxo (natal)</button>
        <button onclick="inspectMun('parnamirim', 'Vehicle')">Ônibus Linha 54 (parnamirim)</button>
        <button onclick="inspectMun('saogoncalo', 'Vehicle')">Ônibus Linha 120 (saogoncalo)</button>
        <button onclick="inspectMun('macaiba', 'Vehicle')">Ônibus Linha M (macaiba)</button>
        <button onclick="inspectMun('extremoz', 'Vehicle')">Ônibus Linha 122 (extremoz)</button>
        <button onclick="inspectMun('natal', 'RoadSegment')">RoadSegment do G1 (natal)</button>
      </div>
      <pre id="inspect-box">Clique em um botão acima para consultar a API NGSI-LD dos brokers oficiais do G1.</pre>
    </div>
  </div>

  <script>
    async function apiPost(path) {
      await fetch(path, { method: 'POST' });
      await refresh();
    }
    async function setScenario(sc) { await apiPost('/scenario/' + sc); }
    async function setMode(md) { await apiPost('/mode/' + md); }

    async function inspectMun(mun, type) {
      const q = type ? '?type=' + encodeURIComponent(type) : '';
      const res = await fetch('/inspect/' + mun + q);
      const data = await res.json();
      document.getElementById('inspect-box').textContent = JSON.stringify(data, null, 2);
    }

    async function refresh() {
      const res = await fetch('/status');
      const s = await res.json();
      document.getElementById('stats').innerHTML = `
        <div class="stat"><div class="label">Cenário ativo</div><div class="val">${s.scenario}</div></div>
        <div class="stat"><div class="label">Modo</div><div class="val">${s.mode}</div></div>
        <div class="stat"><div class="label">Ciclos</div><div class="val">${s.tick_count}</div></div>
        <div class="stat"><div class="label">Entidades publicadas</div><div class="val">${s.total_entities_published}</div></div>
        <div class="stat"><div class="label">Erros</div><div class="val">${s.total_errors}</div></div>
      `;
      ['normal', 'br101_crisis', 'prudente_semaphore'].forEach(k => {
        const el = document.getElementById('sc-' + k);
        el.className = s.scenario === k ? (k === 'normal' ? 'active-normal' : k === 'br101_crisis' ? 'active-crisis' : 'active-warn') : '';
      });
      ['realtime', 'replay'].forEach(m => {
        document.getElementById('md-' + m).className = s.mode === m ? 'active-mode' : '';
      });
      document.getElementById('logs').innerHTML = s.recent_logs.map(l => `
        <tr>
          <td>${l.timestamp.slice(11, 19)}</td>
          <td><code>${l.broker_url.replace(/^https?:\/\//, '')}</code></td>
          <td><code>${l.tenant}</code></td>
          <td>${l.count}</td>
          <td>${l.entity_types.join(', ')}</td>
          <td class="${l.ok ? 'ok' : 'err'}">${l.ok ? 'OK (' + l.status_code + ')' : 'ERRO: ' + (l.error || l.status_code)}</td>
        </tr>
      `).join('');
    }
    refresh();
    setInterval(refresh, 3000);
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
async def control_panel() -> str:
    return PANEL_HTML
