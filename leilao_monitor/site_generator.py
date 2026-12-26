from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .calculator import load_yards
from .collectors.registry import ACTIVE_SOURCES, MANUAL_ONLY_SOURCES
from .db import AuctionDB

DEFAULT_DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"

MANIFEST_JSON = {
    "name": "Monitor de Leilão SP — Guaianases",
    "short_name": "Leilão SP",
    "description": "Radar automático de carros automáticos de leilão em SP (teto R$ 20k–22k).",
    "start_url": "./index.html",
    "display": "standalone",
    "background_color": "#0b1120",
    "theme_color": "#16a34a",
    "lang": "pt-BR",
    "icons": [
        {"src": "./icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
        {"src": "./icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
    ],
}

SW_JS = """self.addEventListener('install', () => { self.skipWaiting(); });
self.addEventListener('activate', (e) => { e.waitUntil(clients.claim()); });
self.addEventListener('fetch', (e) => {
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
"""

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#16a34a" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <link rel="apple-touch-icon" href="./icon-192.png" />
  <link rel="manifest" href="./manifest.json" />
  <title>Leilão SP — Radar Automáticos</title>
  <style>
    :root {
      --bg: #070d19; --surface: #0f172a; --surface2: #172033; --border: #263249;
      --fg: #f1f5f9; --muted: #94a3b8;
      --green: #22c55e; --green-bg: rgba(34,197,94,.14);
      --blue: #38bdf8; --blue-bg: rgba(56,189,248,.14);
      --amber: #f59e0b; --amber-bg: rgba(245,158,11,.14);
      --red: #ef4444; --red-bg: rgba(239,68,68,.14);
      --accent: #16a34a; --accent-fg: #ffffff;
      --shadow: 0 12px 32px rgba(0,0,0,.38);
      --c1: #3b82f6; --c2: #8b5cf6; --c3: #f59e0b; --c4: #06b6d4; --c5: #ec4899; --c6: #22c55e;
    }
    @media (prefers-color-scheme: light) {
      :root {
        --bg: #f1f5f9; --surface: #ffffff; --surface2: #f8fafc; --border: #dce3ec;
        --fg: #0f172a; --muted: #475569;
        --green: #15803d; --green-bg: rgba(21,128,61,.10);
        --blue: #0369a1; --blue-bg: rgba(3,105,161,.10);
        --amber: #b45309; --amber-bg: rgba(180,83,9,.10);
        --red: #b91c1c; --red-bg: rgba(185,28,28,.10);
        --accent: #15803d; --accent-fg: #ffffff;
        --shadow: 0 10px 28px rgba(15,23,42,.10);
      }
    }
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif; background: var(--bg); color: var(--fg); line-height: 1.4; padding-bottom: 84px; }
    .num { font-variant-numeric: tabular-nums; }
    .container { max-width: 1120px; margin: 0 auto; padding: 12px 14px 20px; }

    /* Header */
    .topbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 0 12px; }
    .brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .brand img { width: 34px; height: 34px; border-radius: 9px; flex-shrink: 0; }
    .brand h1 { margin: 0; font-size: 17px; font-weight: 700; letter-spacing: -.01em; }
    .brand p { margin: 0; font-size: 12px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .fresh { font-size: 11px; font-weight: 600; padding: 5px 10px; border-radius: 999px; background: var(--green-bg); color: var(--green); border: 1px solid rgba(34,197,94,.25); white-space: nowrap; }

    /* Desktop Top Tabs */
    .desktop-nav { display: none; gap: 6px; margin-bottom: 14px; background: var(--surface); border: 1px solid var(--border); padding: 4px; border-radius: 12px; }
    .desktop-nav button { flex: 1; border: 0; background: transparent; color: var(--muted); font-size: 13px; font-weight: 600; padding: 9px 12px; border-radius: 9px; cursor: pointer; }
    .desktop-nav button.active { background: var(--accent); color: var(--accent-fg); }

    /* Bottom Mobile Nav */
    .bottom-nav { position: fixed; left: 0; right: 0; bottom: 0; z-index: 40; background: var(--surface); border-top: 1px solid var(--border); display: grid; grid-template-columns: repeat(4, 1fr); padding: 6px 6px calc(6px + env(safe-area-inset-bottom)); }
    .bottom-nav button { border: 0; background: transparent; color: var(--muted); font-size: 11px; font-weight: 600; display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 4px; border-radius: 10px; cursor: pointer; }
    .bottom-nav button .ico { font-size: 17px; line-height: 1; }
    .bottom-nav button.active { color: var(--green); background: var(--green-bg); }
    @media (min-width: 820px) {
      body { padding-bottom: 24px; }
      .bottom-nav { display: none; }
      .desktop-nav { display: flex; }
    }

    /* KPIs */
    .kpis { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-bottom: 12px; }
    @media (min-width: 640px) { .kpis { grid-template-columns: repeat(4, 1fr); } }
    .kpi { background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 11px 13px; }
    .kpi span { display: block; font-size: 11px; color: var(--muted); }
    .kpi strong { font-size: 22px; font-weight: 800; line-height: 1.15; display: block; margin-top: 2px; }
    .kpi small { font-size: 11px; color: var(--muted); }

    /* Search & chips */
    .controls { display: flex; gap: 8px; margin-bottom: 8px; }
    input, select, textarea { background: var(--surface); color: var(--fg); border: 1px solid var(--border); border-radius: 11px; padding: 10px 12px; font-size: 13px; width: 100%; }
    input:focus, select:focus, textarea:focus { outline: none; border-color: var(--accent); }
    .controls input { flex: 1; }
    .controls select { width: auto; min-width: 132px; }
    .chips { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 6px; margin-bottom: 10px; scrollbar-width: none; }
    .chips::-webkit-scrollbar { display: none; }
    .chip { flex-shrink: 0; border: 1px solid var(--border); background: var(--surface); color: var(--muted); border-radius: 999px; padding: 7px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }
    .chip.active { background: var(--accent); color: var(--accent-fg); border-color: var(--accent); }

    /* Cards */
    .grid { display: grid; grid-template-columns: 1fr; gap: 12px; }
    @media (min-width: 700px) { .grid { grid-template-columns: repeat(2, 1fr); } }
    @media (min-width: 1040px) { .grid { grid-template-columns: repeat(3, 1fr); } }
    .card { background: var(--surface); border: 1px solid var(--border); border-radius: 16px; overflow: hidden; display: flex; flex-direction: column; transition: transform .12s ease; }
    .card-strip { height: 4px; width: 100%; }
    .media { position: relative; height: 158px; background: var(--surface2); overflow: hidden; }
    .media img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .media .placeholder { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; color: var(--muted); font-size: 12px; }
    .score-pill { position: absolute; top: 10px; left: 10px; background: rgba(7,13,25,.86); color: #fff; padding: 5px 9px; border-radius: 10px; font-weight: 800; font-size: 14px; backdrop-filter: blur(6px); }
    .fav-btn { position: absolute; top: 10px; right: 10px; width: 34px; height: 34px; border-radius: 999px; border: 0; background: rgba(7,13,25,.78); color: #fff; font-size: 16px; cursor: pointer; backdrop-filter: blur(6px); }
    .ver-pill { position: absolute; bottom: 8px; left: 10px; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 7px; background: rgba(7,13,25,.86); backdrop-filter: blur(6px); }

    .cbody { padding: 12px; display: flex; flex-direction: column; gap: 9px; flex: 1; }
    .ctitle { font-size: 14px; font-weight: 700; line-height: 1.25; margin: 0; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    .cmeta { display: flex; flex-wrap: wrap; gap: 4px; }
    .tag { font-size: 11px; font-weight: 600; padding: 2px 7px; border-radius: 6px; background: var(--surface2); color: var(--muted); border: 1px solid var(--border); }
    .tag.ok { color: var(--green); background: var(--green-bg); border-color: transparent; }
    .tag.info { color: var(--blue); background: var(--blue-bg); border-color: transparent; }
    .tag.warn { color: var(--amber); background: var(--amber-bg); border-color: transparent; }
    .tag.err { color: var(--red); background: var(--red-bg); border-color: transparent; }

    .price-row { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
    .price-main small { display: block; font-size: 10px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }
    .price-main strong { font-size: 20px; font-weight: 800; }
    .price-sub { text-align: right; font-size: 11px; color: var(--muted); }
    .price-sub strong { color: var(--fg); font-size: 12px; display: block; }

    .actions { display: grid; grid-template-columns: 1fr 1.25fr; gap: 8px; margin-top: auto; }
    .btn { border: 1px solid var(--border); background: var(--surface2); color: var(--fg); text-decoration: none; text-align: center; font-size: 13px; font-weight: 600; padding: 10px 8px; border-radius: 10px; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; min-height: 40px; }
    .btn-primary { background: var(--accent); color: var(--accent-fg); border-color: var(--accent); }

    /* Panel / Calc / Guide */
    .panel { background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 14px; margin-bottom: 12px; }
    .panel h2 { margin: 0 0 6px; font-size: 15px; }
    .panel p.lead { margin: 0 0 12px; font-size: 12px; color: var(--muted); }
    .form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    @media (min-width: 640px) { .form-grid { grid-template-columns: repeat(3, 1fr); } }
    .field label { display: block; font-size: 11px; color: var(--muted); margin-bottom: 4px; font-weight: 600; }
    .result-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-top: 12px; }
    @media (min-width: 640px) { .result-grid { grid-template-columns: repeat(4, 1fr); } }
    .rbox { background: var(--surface2); border: 1px solid var(--border); border-radius: 12px; padding: 10px; }
    .rbox span { display: block; font-size: 11px; color: var(--muted); }
    .rbox strong { font-size: 18px; font-weight: 800; }

    .check-row { display: flex; gap: 10px; align-items: flex-start; padding: 10px; border-radius: 10px; background: var(--surface2); border: 1px solid var(--border); margin-bottom: 7px; font-size: 13px; cursor: pointer; }
    .check-row input { width: 18px; height: 18px; margin-top: 1px; accent-color: var(--accent); flex-shrink: 0; }
    .check-row.done span { text-decoration: line-through; color: var(--muted); }

    .src-item { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; padding: 10px 0; border-bottom: 1px solid var(--border); font-size: 12px; }
    .src-item:last-child { border-bottom: 0; }
    .empty { background: var(--surface); border: 1px dashed var(--border); border-radius: 14px; padding: 28px 16px; text-align: center; color: var(--muted); font-size: 13px; }

    /* Bottom-Sheet Modal */
    .overlay { position: fixed; inset: 0; background: rgba(0,0,0,.62); z-index: 60; display: none; align-items: flex-end; justify-content: center; }
    .overlay.open { display: flex; }
    @media (min-width: 720px) { .overlay { align-items: center; padding: 20px; } }
    .sheet { background: var(--surface); border: 1px solid var(--border); border-radius: 20px 20px 0 0; width: 100%; max-width: 600px; max-height: 90vh; overflow-y: auto; padding: 14px 16px 24px; box-shadow: var(--shadow); }
    @media (min-width: 720px) { .sheet { border-radius: 20px; } }
    .grab { width: 42px; height: 4px; border-radius: 99px; background: var(--border); margin: 0 auto 12px; }
    .kv { display: flex; justify-content: space-between; font-size: 13px; padding: 6px 0; border-bottom: 1px solid var(--border); }
    .kv span { color: var(--muted); }
    .bullet-list { margin: 6px 0 0; padding-left: 18px; font-size: 12px; }
    .bullet-list li { margin-bottom: 4px; }
    .legend { display: flex; flex-wrap: wrap; gap: 6px 10px; font-size: 11px; color: var(--muted); margin-top: 4px; }
    .legend i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 4px; }
    .tab-pane { display: none; }
    .tab-pane.active { display: block; }
    .ok-c { color: var(--green); } .info-c { color: var(--blue); } .warn-c { color: var(--amber); } .err-c { color: var(--red); }
  </style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <div class="brand">
        <img src="./icon-192.png" alt="Logo" />
        <div style="min-width:0">
          <h1>Leilão SP</h1>
          <p id="subtitle">Guaianases • Automáticos • R$ 20k–22k</p>
        </div>
      </div>
      <span class="fresh num" id="freshness">Atualizado</span>
    </header>

    <nav class="desktop-nav" id="d-nav">
      <button data-tab="radar" class="active">Radar</button>
      <button data-tab="calc">Calculadora de Bolso</button>
      <button data-tab="track">Favoritos &amp; Histórico</button>
      <button data-tab="guide">Guia &amp; Fontes</button>
    </nav>

    <!-- TAB: RADAR -->
    <section id="pane-radar" class="tab-pane active">
      <div class="kpis" id="kpis"></div>

      <div class="controls">
        <input id="q" type="text" placeholder="Buscar carro, marca ou cidade..." />
        <select id="sort-by">
          <option value="score">Maior Score</option>
          <option value="dist">Mais perto</option>
          <option value="date">Fecha primeiro</option>
          <option value="total">Menor Total</option>
          <option value="margin">Maior Folga Real</option>
        </select>
      </div>

      <div class="chips" id="chips">
        <button class="chip active" data-filter="validos">Válidos</button>
        <button class="chip" data-filter="teto20">≤ R$ 20k</button>
        <button class="chip" data-filter="perto">≤ 45 km</button>
        <button class="chip" data-filter="at_verde">AT verde</button>
        <button class="chip" data-filter="limpo">Sem sinistro</button>
        <button class="chip" data-filter="camera">Câmera de ré</button>
        <button class="chip" data-filter="todos">Todos</button>
      </div>

      <div class="grid" id="grid"></div>
      <div class="empty" id="empty" style="display:none">Nenhum carro nesse filtro. Toque em <strong>Todos</strong> ou mude a busca.</div>
    </section>

    <!-- TAB: CALCULADORA DE BOLSO -->
    <section id="pane-calc" class="tab-pane">
      <div class="panel">
        <h2>Calculadora de Bolso (qualquer leilão)</h2>
        <p class="lead">Viu um carro na Copart, Sodré, Loop ou Milan? Jogue os números aqui para saber seu <strong>Lance Máximo real</strong> antes do pregão.</p>
        <div class="form-grid">
          <div class="field" style="grid-column: span 2 / span 2;">
            <label>Pátio / Leiloeira (base: Guaianases)</label>
            <select id="pc-patio"></select>
          </div>
          <div class="field">
            <label>Origem / Monta</label>
            <select id="pc-origem">
              <option value="financeira_limpa">Financeira (limpa)</option>
              <option value="frota_limpa">Frota (limpa)</option>
              <option value="pequena_monta">Pequena monta</option>
              <option value="media_monta">Média monta</option>
            </select>
          </div>
          <div class="field"><label>Tabela FIPE (R$)</label><input id="pc-fipe" type="number" step="100" value="35000" /></div>
          <div class="field"><label>Lance atual (R$)</label><input id="pc-lance" type="number" step="100" value="13000" /></div>
          <div class="field"><label>Teto padrão (R$)</label><input id="pc-teto" type="number" step="500" value="20000" /></div>
          <div class="field"><label>Taxa adm / DSAL (R$)</label><input id="pc-taxa" type="number" step="50" value="1650" /></div>
          <div class="field"><label>Guincho (R$)</label><input id="pc-frete" type="number" step="20" value="320" /></div>
          <div class="field"><label>Doc + Revisão (R$)</label><input id="pc-extra" type="number" step="100" value="3050" /></div>
        </div>
        <div class="result-grid" id="pc-res"></div>
        <div id="pc-bar" style="margin-top:12px"></div>
      </div>
    </section>

    <!-- TAB: FAVORITOS & HISTÓRICO -->
    <section id="pane-track" class="tab-pane">
      <div class="panel">
        <h2>Seus Favoritos</h2>
        <p class="lead">Toque na estrela ⭐ em qualquer carro do Radar para acompanhar aqui.</p>
        <div id="fav-list"></div>
      </div>
      <div class="panel">
        <h2>Últimas Variações de Lance</h2>
        <p class="lead">Mostra se os carros monitorados estão parados (pouca disputa) ou esquentando.</p>
        <div id="bid-list"></div>
      </div>
      <div class="panel">
        <h2>Histórico de Arremates Reais</h2>
        <p class="lead">Média real de fechamento (% da FIPE) registrada no projeto.</p>
        <div id="hist-list"></div>
      </div>
    </section>

    <!-- TAB: GUIA & FONTES -->
    <section id="pane-guide" class="tab-pane">
      <div class="panel">
        <h2>Checklist antes de dar lance</h2>
        <p class="lead">Seu progresso fica salvo automaticamente no celular.</p>
        <div id="checklist"></div>
      </div>
      <div class="panel">
        <h2>Fontes de Leilão SP</h2>
        <p class="lead">Transparência total sobre o que é automático vs. protegido por anti-bot.</p>
        <div id="sources"></div>
      </div>
      <div class="panel">
        <h2>Como ligar Copart / Sodré / Loop sem burlar bloqueios</h2>
        <p class="lead">1. Ative alertas por e-mail dentro de cada site oficial.<br>2. Crie um marcador <strong>Leiloes-SP</strong> no Gmail para esses e-mails.<br>3. Quando quiser, configure os secrets <code>IMAP_HOST</code>, <code>IMAP_USER</code> e <code>IMAP_PASS</code> (Senha de App) no GitHub — o robô já está pronto para ler seus e-mails e te encaminhar os links no Telegram!</p>
      </div>
    </section>
  </div>

  <!-- Bottom Nav (Mobile) -->
  <nav class="bottom-nav" id="m-nav">
    <button data-tab="radar" class="active"><span class="ico">📡</span>Radar</button>
    <button data-tab="calc"><span class="ico">🧮</span>Calc</button>
    <button data-tab="track"><span class="ico">⭐</span>Acomp.</button>
    <button data-tab="guide"><span class="ico">✅</span>Guia</button>
  </nav>

  <!-- Detail Bottom-Sheet -->
  <div class="overlay" id="overlay">
    <div class="sheet" id="sheet">
      <div class="grab"></div>
      <div id="sheet-content"></div>
    </div>
  </div>

  <script>
    const SNAP = __SNAPSHOT_JSON__;
    const YARDS = __YARDS_JSON__;
    const CHECKLIST = [
      "Conferir leiloeiro na JUCESP e validar domínio oficial",
      "Ler edital: quem paga IPVA atrasado, multas e licenciamento?",
      "Checar prazo de entrega do documento (pode ser 30–50 dias)",
      "Confirmar se consta sinistro / média monta / remarcado / enchente / incêndio",
      "Confirmar taxa administrativa/DSAL, pátio e remoção exatos do lote",
      "Confirmar se o câmbio é realmente automático convencional (não Dualogic/I-Motion/Powershift)",
      "Olhar fotos de painel, airbags, pneus e alinhamento (ou visitar o pátio)",
      "Travar seu Lance Máximo ANTES do pregão e não passar na emoção"
    ];

    const STORE = "leilao_pwa_v2";
    const prefs = loadPrefs();
    function loadPrefs() {
      try { const r = localStorage.getItem(STORE); if (r) return JSON.parse(r); } catch (e) {}
      return { favs: [], notes: {}, checks: CHECKLIST.map(() => false) };
    }
    function savePrefs() { try { localStorage.setItem(STORE, JSON.stringify(prefs)); } catch (e) {} }

    const brl = (v) => "R$ " + Math.round(Number(v || 0)).toLocaleString("pt-BR");
    const verColor = (v) => v === "VISITAR / CANDIDATO" ? "var(--green)" : v === "ESTICAR SE IMPECAVEL" ? "var(--blue)" : v === "CAUTELA" ? "var(--amber)" : "var(--red)";
    const verCls = (v) => v === "VISITAR / CANDIDATO" ? "ok-c" : v === "ESTICAR SE IMPECAVEL" ? "info-c" : v === "CAUTELA" ? "warn-c" : "err-c";
    const cTag = (c) => c === "verde" ? "ok" : c === "amarelo" ? "warn" : c === "vermelho" ? "err" : "";

    function daysUntil(dateStr) {
      if (!dateStr) return null;
      const d = new Date(dateStr + "T12:00:00");
      if (isNaN(d)) return null;
      const diff = Math.ceil((d - new Date()) / 86400000);
      return diff;
    }

    function timeAgo(iso) {
      if (!iso) return "Atualizado";
      const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
      if (min < 2) return "agora";
      if (min < 60) return `há ${min}m`;
      const h = Math.round(min / 60);
      if (h < 24) return `há ${h}h`;
      return `há ${Math.round(h / 24)}d`;
    }

    function costBarSVG(parts, total, teto = 20000, esticado = 22000) {
      const maxX = Math.max(esticado * 1.1, total * 1.05, 25000);
      const w = 360, h = 30;
      let x = 0;
      const rects = parts.map(p => {
        const pw = (Math.max(0, p.val) / maxX) * w;
        const s = `<rect x="${x.toFixed(1)}" y="6" width="${pw.toFixed(1)}" height="12" fill="${p.c}"></rect>`;
        x += pw;
        return s;
      }).join("");
      const x20 = ((teto / maxX) * w).toFixed(1);
      const x22 = ((esticado / maxX) * w).toFixed(1);
      return `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:30px;display:block">
        <rect x="0" y="6" width="${w}" height="12" rx="4" fill="var(--surface2)" stroke="var(--border)" />
        ${rects}
        <line x1="${x20}" y1="2" x2="${x20}" y2="21" stroke="var(--fg)" stroke-width="1.6" stroke-dasharray="2,2" />
        <text x="${x20}" y="29" font-size="9" fill="var(--fg)" text-anchor="middle">${Math.round(teto/1000)}k</text>
        <line x1="${x22}" y1="2" x2="${x22}" y2="21" stroke="var(--amber)" stroke-width="1.4" stroke-dasharray="2,2" />
        <text x="${x22}" y="29" font-size="9" fill="var(--amber)" text-anchor="middle">${Math.round(esticado/1000)}k</text>
      </svg>`;
    }

    function lotCostParts(l) {
      const com = (Number(l.lance_atual || 0)) * Number(l.comissao_pct || 0.05);
      return [
        { lbl: "Lance", val: Number(l.lance_atual || 0), c: "var(--c1)" },
        { lbl: "Comis.", val: com, c: "var(--c2)" },
        { lbl: "Taxa", val: Number(l.taxa_adm || 0), c: "var(--c3)" },
        { lbl: "Frete", val: Number(l.frete || 0), c: "var(--c4)" },
        { lbl: "Doc", val: Number(l.doc_debitos || 0), c: "var(--c5)" },
        { lbl: "Rev.", val: Number(l.reserva_revisao || 0), c: "var(--c6)" }
      ];
    }

    function sparkSVG(hist) {
      if (!hist || hist.length < 2) return "";
      const vals = hist.map(h => h.lance);
      const min = Math.min(...vals), max = Math.max(...vals);
      const span = Math.max(max - min, 1);
      const w = 260, h = 44;
      const pts = vals.map((v, i) => `${((i / (vals.length - 1)) * (w - 16) + 8).toFixed(1)},${(h - 10 - ((v - min) / span) * (h - 20)).toFixed(1)}`).join(" ");
      return `<div style="margin-top:8px"><div style="font-size:11px;color:var(--muted);margin-bottom:3px">Evolução do lance (${vals.length} registros)</div>
        <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:44px;background:var(--surface2);border-radius:8px;border:1px solid var(--border)">
          <polyline fill="none" stroke="var(--blue)" stroke-width="2.2" points="${pts}" />
        </svg></div>`;
    }

    let currentFilter = "validos";
    function renderRadar() {
      const lots = SNAP.lots || [];
      document.getElementById("freshness").textContent = timeAgo(SNAP.updated_at);
      const cnt = { cand: 0, est: 0, perto: 0, total: lots.length };
      lots.forEach(l => {
        if (l.veredicto === "VISITAR / CANDIDATO") cnt.cand++;
        if (l.veredicto === "ESTICAR SE IMPECAVEL") cnt.est++;
        if (l.proximidade_tier === "perto" && l.veredicto !== "DESCARTAR") cnt.perto++;
      });
      document.getElementById("kpis").innerHTML = `
        <div class="kpi"><span>Candidatos ≤20k</span><strong class="ok-c num">${cnt.cand}</strong><small>prontos p/ visita</small></div>
        <div class="kpi"><span>Esticar ≤22k</span><strong class="info-c num">${cnt.est}</strong><small>se impecáveis</small></div>
        <div class="kpi"><span>Perto ≤45 km</span><strong class="num">${cnt.perto}</strong><small>válidos na ZL/RM</small></div>
        <div class="kpi"><span>Total analisado</span><strong class="num">${cnt.total}</strong><small>${(SNAP.active_sources||[]).length} fontes ativas</small></div>
      `;

      const q = document.getElementById("q").value.trim().toLowerCase();
      const sort = document.getElementById("sort-by").value;
      let list = lots.filter(l => {
        if (currentFilter === "validos" && l.veredicto === "DESCARTAR") return false;
        if (currentFilter === "teto20" && (l.veredicto === "DESCARTAR" || Number(l.custo_total_atual) > 20000)) return false;
        if (currentFilter === "perto" && Number(l.distancia_km || 999) > 45) return false;
        if (currentFilter === "at_verde" && l.cambio_tier !== "verde") return false;
        if (currentFilter === "limpo" && l.monta !== "sem_sinistro") return false;
        if (currentFilter === "camera" && !l.tem_camera_re) return false;
        if (q && !`${l.titulo} ${l.marca} ${l.modelo} ${l.city || ""} ${l.leiloeiro}`.toLowerCase().includes(q)) return false;
        return true;
      });

      list.sort((a, b) => {
        if (sort === "dist") return (a.distancia_km || 999) - (b.distancia_km || 999);
        if (sort === "total") return (a.custo_total_atual || 0) - (b.custo_total_atual || 0);
        if (sort === "margin") return (b.margem_revenda || -99999) - (a.margem_revenda || -99999);
        if (sort === "date") return (a.data_leilao || "9999-99-99").localeCompare(b.data_leilao || "9999-99-99");
        return (b.score || 0) - (a.score || 0) || (a.distancia_km || 999) - (b.distancia_km || 999);
      });

      document.getElementById("empty").style.display = list.length ? "none" : "block";
      document.getElementById("grid").innerHTML = list.map(l => {
        const isFav = prefs.favs.includes(l.id);
        const days = daysUntil(l.data_leilao);
        const dayChip = days !== null ? (days <= 0 ? "fecha hoje" : `fecha ${days}d`) : "";
        const proxTag = l.proximidade_tier === "perto" ? `<span class="tag ok">${Math.round(l.distancia_km)} km</span>` : `<span class="tag">${Math.round(l.distancia_km || 0)} km</span>`;
        const fipeTxt = l.fipe > 0 ? `${brl(l.fipe)} • -${Math.round(l.desconto_fipe_pct || 0)}%` : "FIPE n/i";
        return `
          <article class="card">
            <div class="card-strip" style="background:${verColor(l.veredicto)}"></div>
            <div class="media">
              ${l.thumbnail_url ? `<img src="${l.thumbnail_url}" loading="lazy" alt="${l.titulo}" onerror="this.remove()" />` : `<div class="placeholder">Sem foto no card</div>`}
              <div class="score-pill num">${l.score}</div>
              <button class="fav-btn" data-fav="${l.id}" aria-label="Favoritar">${isFav ? "⭐" : "☆"}</button>
              <div class="ver-pill ${verCls(l.veredicto)}">${l.veredicto}</div>
            </div>
            <div class="cbody">
              <h3 class="ctitle">${l.titulo}</h3>
              <div class="cmeta">
                ${proxTag}
                <span class="tag ${cTag(l.cambio_tier)}">${l.cambio_tier}${l.cambio_confirmado === "verificar" ? "?" : ""}</span>
                <span class="tag">${(l.origem || "").replace("_", " ")}</span>
                ${l.monta !== "sem_sinistro" ? `<span class="tag warn">${l.monta.replace("_", " ")}</span>` : `<span class="tag ok">limpa</span>`}
                ${dayChip ? `<span class="tag ${days <= 2 ? "warn" : ""}">${dayChip}</span>` : ""}
                ${l.tem_camera_re ? `<span class="tag info">câm. ré</span>` : ""}
              </div>
              <div class="price-row num">
                <div class="price-main"><small>Total na garagem</small><strong>${brl(l.custo_total_atual)}</strong></div>
                <div class="price-sub"><strong>Máx 20k: ${brl(l.lance_max_teto)}</strong>${fipeTxt}</div>
              </div>
              ${costBarSVG(lotCostParts(l), l.custo_total_atual)}
              <div class="actions">
                <button class="btn" data-open="${l.id}">Detalhes</button>
                ${l.url ? `<a class="btn btn-primary" href="${l.url}" target="_blank" rel="noopener">Abrir ↗</a>` : `<button class="btn btn-primary" disabled>Sem link</button>`}
              </div>
            </div>
          </article>`;
      }).join("");

      document.querySelectorAll("[data-open]").forEach(b => b.addEventListener("click", () => openSheet(Number(b.dataset.open))));
      document.querySelectorAll("[data-fav]").forEach(b => b.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = Number(b.dataset.fav);
        if (prefs.favs.includes(id)) prefs.favs = prefs.favs.filter(x => x !== id);
        else prefs.favs.push(id);
        savePrefs();
        renderRadar();
        renderTrack();
      }));
    }

    function openSheet(id) {
      const l = (SNAP.lots || []).find(x => x.id === id);
      if (!l) return;
      const parts = lotCostParts(l);
      const hist = (SNAP.bid_history || {})[id] || [];
      const note = prefs.notes[id] || "";
      document.getElementById("sheet-content").innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:10px">
          <div>
            <span class="tag ${l.veredicto === "VISITAR / CANDIDATO" ? "ok" : l.veredicto === "ESTICAR SE IMPECAVEL" ? "info" : l.veredicto === "CAUTELA" ? "warn" : "err"}">${l.veredicto} • Score ${l.score}</span>
            <h2 style="margin:6px 0 2px;font-size:16px">${l.titulo}</h2>
            <div style="font-size:12px;color:var(--muted)">${l.leiloeiro} • ${l.city || "SP"} (~${Math.round(l.distancia_km || 0)} km) • ${l.data_leilao || "ver data"}</div>
          </div>
          <button class="btn" id="sh-close" style="padding:6px 10px;min-height:34px">✕</button>
        </div>
        ${costBarSVG(parts, l.custo_total_atual)}
        <div class="legend">${parts.map(p => `<span><i style="background:${p.c}"></i>${p.lbl} ${brl(p.val)}</span>`).join("")}</div>
        <div style="margin-top:10px" class="num">
          <div class="kv"><span>Lance atual</span><strong>${brl(l.lance_atual)}</strong></div>
          <div class="kv"><span>Comissão + Taxa adm</span><strong>${brl((l.lance_atual * (l.comissao_pct || 0.05)) + (l.taxa_adm || 0))}</strong></div>
          <div class="kv"><span>Guincho + Doc + Revisão</span><strong>${brl((l.frete || 0) + (l.doc_debitos || 0) + (l.reserva_revisao || 0))}</strong></div>
          <div class="kv"><span>Total na garagem</span><strong>${brl(l.custo_total_atual)}</strong></div>
          <div class="kv"><span>Lance Máximo (20k / 22k)</span><strong>${brl(l.lance_max_teto)} / ${brl(l.lance_max_esticado)}</strong></div>
          <div class="kv"><span>FIPE cheia / FIPE ajustada</span><strong>${l.fipe > 0 ? `${brl(l.fipe)} / ${brl(l.fipe_ajustada || 0)}` : "conferir"}</strong></div>
          ${l.fipe > 0 ? `<div class="kv"><span>Folga real pós-deságio</span><strong class="${(l.margem_revenda||0) >= 0 ? "ok-c" : "err-c"}">${brl(l.margem_revenda || 0)}</strong></div>` : ""}
        </div>
        ${sparkSVG(hist)}
        ${(l.bonus_notes||[]).length ? `<div style="margin-top:10px"><strong style="font-size:12px" class="ok-c">Pontos positivos</strong><ul class="bullet-list">${l.bonus_notes.map(b => `<li>${b}</li>`).join("")}</ul></div>` : ""}
        ${(l.red_flags||[]).length ? `<div style="margin-top:10px"><strong style="font-size:12px" class="warn-c">Alertas / Riscos</strong><ul class="bullet-list">${l.red_flags.map(f => `<li>${f}</li>`).join("")}</ul></div>` : ""}
        ${l.observacoes ? `<p style="font-size:12px;color:var(--muted);margin-top:10px"><strong>Edital (resumo):</strong> ${l.observacoes}</p>` : ""}
        <div class="field" style="margin-top:10px">
          <label>Sua anotação pessoal (salva neste celular)</label>
          <textarea id="sh-note" rows="2" placeholder="Ex.: liguei no pátio, visitar sexta...">${note}</textarea>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1.4fr;gap:8px;margin-top:12px">
          <button class="btn" id="sh-fav">${prefs.favs.includes(id) ? "⭐ Favorito" : "☆ Favoritar"}</button>
          ${l.url ? `<a class="btn btn-primary" href="${l.url}" target="_blank" rel="noopener">Abrir lote oficial ↗</a>` : ""}
        </div>
      `;
      document.getElementById("overlay").classList.add("open");
      document.getElementById("sh-close").addEventListener("click", closeSheet);
      document.getElementById("sh-note").addEventListener("input", (e) => { prefs.notes[id] = e.target.value; savePrefs(); });
      document.getElementById("sh-fav").addEventListener("click", () => {
        if (prefs.favs.includes(id)) prefs.favs = prefs.favs.filter(x => x !== id);
        else prefs.favs.push(id);
        savePrefs();
        openSheet(id);
        renderRadar();
        renderTrack();
      });
    }
    function closeSheet() { document.getElementById("overlay").classList.remove("open"); }
    document.getElementById("overlay").addEventListener("click", (e) => { if (e.target.id === "overlay") closeSheet(); });

    function initCalc() {
      const sel = document.getElementById("pc-patio");
      sel.innerHTML = YARDS.map(y => `<option value="${y.id}">${y.leiloeiro} — ${y.patio} (~${y.distancia_km_est} km)</option>`).join("");
      sel.addEventListener("change", () => {
        const y = YARDS.find(x => x.id === sel.value);
        if (y) { document.getElementById("pc-taxa").value = y.taxa_adm_padrao; document.getElementById("pc-frete").value = y.frete_estimado; }
        runCalc();
      });
      ["pc-origem","pc-fipe","pc-lance","pc-teto","pc-taxa","pc-frete","pc-extra"].forEach(id => document.getElementById(id).addEventListener("input", runCalc));
      runCalc();
    }
    function runCalc() {
      const fipe = Number(document.getElementById("pc-fipe").value || 0);
      const lance = Number(document.getElementById("pc-lance").value || 0);
      const teto = Number(document.getElementById("pc-teto").value || 20000);
      const taxa = Number(document.getElementById("pc-taxa").value || 0);
      const frete = Number(document.getElementById("pc-frete").value || 0);
      const extra = Number(document.getElementById("pc-extra").value || 0);
      const orig = document.getElementById("pc-origem").value;
      const ret = ({ financeira_limpa: 0.88, frota_limpa: 0.82, pequena_monta: 0.78, media_monta: 0.65 })[orig] || 0.84;
      const com = lance * 0.05;
      const fixo = taxa + frete + extra;
      const total = lance + com + fixo;
      const lMax = Math.max(0, (teto - fixo) / 1.05);
      const lEst = Math.max(0, ((teto + 2000) - fixo) / 1.05);
      const desc = fipe > 0 ? ((fipe - total) / fipe) * 100 : 0;
      const folgaReal = fipe * ret - total;
      document.getElementById("pc-res").innerHTML = `
        <div class="rbox"><span>Lance Máx (${Math.round(teto/1000)}k)</span><strong class="ok-c num">${brl(lMax)}</strong></div>
        <div class="rbox"><span>Esticado (+2k)</span><strong class="info-c num">${brl(lEst)}</strong></div>
        <div class="rbox"><span>Total garagem</span><strong class="num ${total <= teto ? "ok-c" : total <= teto+2000 ? "warn-c" : "err-c"}">${brl(total)}</strong></div>
        <div class="rbox"><span>Desc. / Folga real</span><strong class="num">${desc.toFixed(0)}% • ${brl(folgaReal)}</strong></div>
      `;
      const parts = [
        { lbl: "Lance", val: lance, c: "var(--c1)" }, { lbl: "Comis.", val: com, c: "var(--c2)" },
        { lbl: "Taxa", val: taxa, c: "var(--c3)" }, { lbl: "Frete", val: frete, c: "var(--c4)" },
        { lbl: "Doc+Rev", val: extra, c: "var(--c6)" }
      ];
      document.getElementById("pc-bar").innerHTML = costBarSVG(parts, total, teto, teto + 2000) + `<div class="legend">${parts.map(p => `<span><i style="background:${p.c}"></i>${p.lbl} ${brl(p.val)}</span>`).join("")}</div>`;
    }

    function renderTrack() {
      const favLots = (SNAP.lots || []).filter(l => prefs.favs.includes(l.id));
      document.getElementById("fav-list").innerHTML = favLots.length ? favLots.map(l => `
        <div class="src-item"><div><strong>${l.titulo}</strong><div style="color:var(--muted)">${l.leiloeiro} • ${brl(l.custo_total_atual)} • Score ${l.score}</div></div>
        <button class="btn" style="padding:5px 10px;min-height:32px" onclick="openSheet(${l.id})">Ver</button></div>`).join("")
        : `<p style="font-size:12px;color:var(--muted);margin:0">Nenhum favorito salvo ainda.</p>`;

      const bh = SNAP.bid_history || {};
      const moved = (SNAP.lots || []).filter(l => (bh[l.id] || []).length >= 2);
      document.getElementById("bid-list").innerHTML = moved.length ? moved.map(l => {
        const arr = bh[l.id];
        return `<div class="src-item"><div><strong>${l.titulo}</strong><div style="color:var(--muted)">${brl(arr[0].lance)} → ${brl(arr[arr.length-1].lance)} (${arr.length} registros)</div></div><span class="tag ${l.bid_trend === "caiu" ? "ok" : "warn"}">${l.bid_trend}</span></div>`;
      }).join("") : `<p style="font-size:12px;color:var(--muted);margin:0">As variações aparecem automaticamente após algumas varreduras de 2h.</p>`;

      const hist = SNAP.history || [];
      document.getElementById("hist-list").innerHTML = hist.length ? hist.map(h => `
        <div class="src-item"><div><strong>${h.marca} ${h.modelo} ${h.ano_mod}</strong><div style="color:var(--muted)">${h.data_venda} • Martelo ${brl(h.lance_final)}</div></div><span class="tag info num">${h.pct_fipe_total}% FIPE</span></div>`).join("")
        : `<p style="font-size:12px;color:var(--muted);margin:0">Sem fechamentos registrados ainda. Use <code>python3 cli.py record-sale</code> para calibrar os preços reais de SP.</p>`;
    }

    function renderGuide() {
      document.getElementById("checklist").innerHTML = CHECKLIST.map((t, i) => `
        <label class="check-row ${prefs.checks[i] ? "done" : ""}">
          <input type="checkbox" data-chk="${i}" ${prefs.checks[i] ? "checked" : ""} /><span>${t}</span>
        </label>`).join("");
      document.querySelectorAll("[data-chk]").forEach(c => c.addEventListener("change", () => {
        prefs.checks[Number(c.dataset.chk)] = c.checked;
        savePrefs();
        renderGuide();
      }));

      const src = [
        ...(SNAP.active_sources || []).map(s => `<div class="src-item"><div><strong>${s.name}</strong><div style="color:var(--muted)">${s.mode}</div></div><span class="tag ok">ativo</span></div>`),
        ...(SNAP.manual_sources || []).map(s => `<div class="src-item"><div><strong>${s.name}</strong><div style="color:var(--muted)">${s.reason}</div></div><span class="tag warn">e-mail/manual</span></div>`)
      ];
      document.getElementById("sources").innerHTML = src.join("");
    }

    function switchTab(name) {
      document.querySelectorAll(".tab-pane").forEach(p => p.classList.toggle("active", p.id === `pane-${name}`));
      document.querySelectorAll("#d-nav button, #m-nav button").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
      window.scrollTo({ top: 0, behavior: "instant" });
    }

    document.querySelectorAll("#d-nav button, #m-nav button").forEach(b => b.addEventListener("click", () => switchTab(b.dataset.tab)));
    document.querySelectorAll(".chip").forEach(c => c.addEventListener("click", () => {
      currentFilter = c.dataset.filter;
      document.querySelectorAll(".chip").forEach(x => x.classList.toggle("active", x === c));
      renderRadar();
    }));
    document.getElementById("q").addEventListener("input", renderRadar);
    document.getElementById("sort-by").addEventListener("change", renderRadar);

    renderRadar();
    initCalc();
    renderTrack();
    renderGuide();
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("./sw.js").catch(() => {});
  </script>
</body>
</html>
"""


def generate_pwa_site(db: AuctionDB | None = None, out_dir: Path = DEFAULT_DOCS_DIR) -> Path:
    db = db or AuctionDB()
    out_dir.mkdir(parents=True, exist_ok=True)
    yards_list = [y.__dict__ for y in load_yards().values()]

    snapshot = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "last_scan": db.get_last_scan(),
        "stats": db.get_stats(),
        "active_sources": ACTIVE_SOURCES,
        "manual_sources": MANUAL_ONLY_SOURCES,
        "lots": db.list_lots(),
        "bid_history": db.get_bid_history_map(),
        "history": db.list_history(limit=30),
    }

    (out_dir / "data.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "manifest.json").write_text(json.dumps(MANIFEST_JSON, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "sw.js").write_text(SW_JS, encoding="utf-8")

    safe_json = json.dumps(snapshot, ensure_ascii=False).replace("</", "<\\/")
    safe_yards = json.dumps(yards_list, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__SNAPSHOT_JSON__", safe_json).replace("__YARDS_JSON__", safe_yards)
    out_html = out_dir / "index.html"
    out_html.write_text(html, encoding="utf-8")
    return out_html
