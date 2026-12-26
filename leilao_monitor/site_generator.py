from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .collectors.registry import ACTIVE_SOURCES, MANUAL_ONLY_SOURCES
from .db import AuctionDB

DEFAULT_DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"

MANIFEST_JSON = {
    "name": "Monitor de Leilão SP — Guaianases",
    "short_name": "Leilão SP",
    "description": "Monitor automático de carros automáticos de leilão em SP (teto R$ 20k–22k).",
    "start_url": "./index.html",
    "display": "standalone",
    "background_color": "#0b1120",
    "theme_color": "#16a34a",
    "lang": "pt-BR",
}

SW_JS = """const CACHE = 'leilao-sp-v1';
self.addEventListener('install', (e) => { self.skipWaiting(); });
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
  <link rel="manifest" href="./manifest.json" />
  <title>Monitor de Leilão SP — Automáticos</title>
  <style>
    :root {
      --bg: #0b1120; --card: #111827; --card2: #1f2937; --border: #334155;
      --fg: #f1f5f9; --muted: #94a3b8; --green: #22c55e; --blue: #38bdf8;
      --amber: #f59e0b; --red: #ef4444; --accent: #16a34a;
    }
    @media (prefers-color-scheme: light) {
      :root {
        --bg: #f8fafc; --card: #ffffff; --card2: #f1f5f9; --border: #cbd5e1;
        --fg: #0f172a; --muted: #475569; --green: #15803d; --blue: #0369a1;
        --amber: #b45309; --red: #b91c1c; --accent: #15803d;
      }
    }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--fg); line-height: 1.45; }
    .wrap { max-width: 1080px; margin: 0 auto; padding: 14px; }
    header { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; margin-bottom: 12px; }
    h1 { margin: 0 0 4px; font-size: 18px; }
    .sub { color: var(--muted); font-size: 12px; margin: 0; }
    .kpis { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-bottom: 12px; }
    @media (min-width: 640px) { .kpis { grid-template-columns: repeat(4, 1fr); } }
    .kpi { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 10px 12px; }
    .kpi small { color: var(--muted); font-size: 11px; display: block; }
    .kpi strong { font-size: 22px; font-variant-numeric: tabular-nums; }
    .filters { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
    input, select { background: var(--card); color: var(--fg); border: 1px solid var(--border); border-radius: 10px; padding: 9px 10px; font-size: 13px; }
    input { flex: 1; min-width: 180px; }
    .grid { display: grid; grid-template-columns: 1fr; gap: 10px; }
    @media (min-width: 720px) { .grid { grid-template-columns: repeat(2, 1fr); } }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; overflow: hidden; display: flex; flex-direction: column; }
    .card img { width: 100%; height: 170px; object-fit: cover; background: var(--card2); }
    .cbody { padding: 12px; display: flex; flex-direction: column; gap: 8px; flex: 1; }
    .row { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
    .title { font-weight: 600; font-size: 14px; }
    .score { font-size: 20px; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1; }
    .badges { display: flex; flex-wrap: wrap; gap: 5px; }
    .badge { font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border); background: var(--card2); }
    .ok { color: var(--green); border-color: var(--green); }
    .info { color: var(--blue); border-color: var(--blue); }
    .warn { color: var(--amber); border-color: var(--amber); }
    .err { color: var(--red); border-color: var(--red); }
    .nums { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; font-size: 12px; font-variant-numeric: tabular-nums; background: var(--card2); padding: 8px; border-radius: 10px; }
    .nums span { display: block; color: var(--muted); font-size: 10px; }
    .flags { font-size: 11px; color: var(--amber); margin: 0; padding-left: 16px; }
    .obs { font-size: 11px; color: var(--muted); margin: 0; }
    .btn { display: inline-block; text-align: center; text-decoration: none; background: var(--accent); color: #fff; font-weight: 600; font-size: 13px; padding: 9px 12px; border-radius: 10px; margin-top: auto; }
    .sources { margin-top: 16px; background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 12px; font-size: 12px; }
    .sources ul { margin: 6px 0 0; padding-left: 18px; color: var(--muted); }
    .empty { background: var(--card); border: 1px dashed var(--border); border-radius: 12px; padding: 24px; text-align: center; color: var(--muted); font-size: 13px; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>Monitor de Leilão SP — Automáticos</h1>
      <p class="sub" id="updated-line">Carregando...</p>
    </header>

    <div class="kpis" id="kpis"></div>

    <div class="filters">
      <input id="q" type="text" placeholder="Buscar marca, modelo, cidade..." />
      <select id="fv">
        <option value="validos">Ocultar descartados</option>
        <option value="todos">Todos os lotes</option>
        <option value="VISITAR / CANDIDATO">Visitar / Candidato</option>
        <option value="ESTICAR SE IMPECAVEL">Esticar até 22k</option>
        <option value="CAUTELA">Cautela</option>
        <option value="DESCARTAR">Descartar</option>
      </select>
      <select id="fs">
        <option value="todos">Todas fontes</option>
        <option value="freitas">Freitas</option>
        <option value="superbid">Superbid</option>
      </select>
    </div>

    <div class="grid" id="grid"></div>
    <div class="empty" id="empty" style="display:none">Nenhum lote encontrado com os filtros atuais.</div>

    <div class="sources" id="sources"></div>
  </div>

  <script>
    const SNAPSHOT = __SNAPSHOT_JSON__;
    const brl = (v) => "R$ " + Math.round(Number(v || 0)).toLocaleString("pt-BR");
    const vClass = (v) => v === "VISITAR / CANDIDATO" ? "ok" : v === "ESTICAR SE IMPECAVEL" ? "info" : v === "CAUTELA" ? "warn" : "err";
    const cClass = (c) => c === "verde" ? "ok" : c === "amarelo" ? "warn" : c === "vermelho" ? "err" : "";

    function render() {
      const lots = SNAPSHOT.lots || [];
      const u = SNAPSHOT.updated_at ? new Date(SNAPSHOT.updated_at).toLocaleString("pt-BR") : "—";
      const last = SNAPSHOT.last_scan;
      document.getElementById("updated-line").textContent =
        `Base: Guaianases/SP • Teto R$ 20k (esticável 22k) • Atualizado em ${u}` +
        (last ? ` • Última varredura: ${last.collected_count} coletados, ${last.new_count} novos` : "");

      const cnt = { cand: 0, est: 0, cau: 0, desc: 0 };
      lots.forEach(l => {
        if (l.veredicto === "VISITAR / CANDIDATO") cnt.cand++;
        else if (l.veredicto === "ESTICAR SE IMPECAVEL") cnt.est++;
        else if (l.veredicto === "CAUTELA") cnt.cau++;
        else cnt.desc++;
      });
      document.getElementById("kpis").innerHTML = `
        <div class="kpi"><small>Candidatos (≤20k)</small><strong style="color:var(--green)">${cnt.cand}</strong></div>
        <div class="kpi"><small>Esticar (≤22k)</small><strong style="color:var(--blue)">${cnt.est}</strong></div>
        <div class="kpi"><small>Cautela</small><strong style="color:var(--amber)">${cnt.cau}</strong></div>
        <div class="kpi"><small>Descartados</small><strong style="color:var(--red)">${cnt.desc}</strong></div>
      `;

      const q = document.getElementById("q").value.trim().toLowerCase();
      const fv = document.getElementById("fv").value;
      const fs = document.getElementById("fs").value;

      const filtered = lots.filter(l => {
        if (fv === "validos" && l.veredicto === "DESCARTAR") return false;
        if (fv !== "todos" && fv !== "validos" && l.veredicto !== fv) return false;
        if (fs !== "todos" && l.source !== fs) return false;
        if (q && !`${l.titulo} ${l.marca} ${l.modelo} ${l.city || ""} ${l.leiloeiro}`.toLowerCase().includes(q)) return false;
        return true;
      });

      document.getElementById("empty").style.display = filtered.length ? "none" : "block";
      document.getElementById("grid").innerHTML = filtered.map(l => {
        const flags = (l.red_flags || []).slice(0, 3);
        const fipeTxt = l.fipe > 0 ? `${brl(l.fipe)} (${Number(l.desconto_fipe_pct || 0).toFixed(0)}%)` : "conferir";
        return `
          <article class="card">
            ${l.thumbnail_url ? `<img src="${l.thumbnail_url}" alt="${l.titulo}" loading="lazy" onerror="this.style.display='none'" />` : ""}
            <div class="cbody">
              <div class="row">
                <div>
                  <div class="title">${l.titulo}</div>
                  <div class="sub">${l.leiloeiro} • ${l.city || "SP"} (~${Math.round(l.distancia_km || 0)} km) • ${l.data_leilao || "ver data"}</div>
                </div>
                <div class="score">${l.score}</div>
              </div>
              <div class="badges">
                <span class="badge ${vClass(l.veredicto)}">${l.veredicto}</span>
                <span class="badge ${cClass(l.cambio_tier)}">câmbio: ${l.cambio_tier}</span>
                <span class="badge">${(l.origem || "").replace("_", " ")} / ${(l.monta || "").replace("_", " ")}</span>
                ${l.tem_camera_re ? `<span class="badge info">câmera de ré</span>` : ""}
              </div>
              <div class="nums">
                <div><span>Lance atual</span><strong>${brl(l.lance_atual)}</strong></div>
                <div><span>Total garagem</span><strong>${brl(l.custo_total_atual)}</strong></div>
                <div><span>Lance máx 20k</span><strong>${brl(l.lance_max_teto)}</strong></div>
                <div><span>Taxa + Frete</span><strong>${brl((l.taxa_adm || 0) + (l.frete || 0))}</strong></div>
                <div><span>Doc + Revisão</span><strong>${brl((l.doc_debitos || 0) + (l.reserva_revisao || 0))}</strong></div>
                <div><span>FIPE / Desc.</span><strong>${fipeTxt}</strong></div>
              </div>
              ${flags.length ? `<ul class="flags">${flags.map(f => `<li>${f}</li>`).join("")}</ul>` : ""}
              ${l.observacoes ? `<p class="obs">${l.observacoes.slice(0, 170)}</p>` : ""}
              ${l.url ? `<a class="btn" href="${l.url}" target="_blank" rel="noopener">Abrir lote oficial e averiguar ↗</a>` : ""}
            </div>
          </article>
        `;
      }).join("");

      const active = (SNAPSHOT.active_sources || []).map(s => `<li><strong>${s.name}</strong> — ${s.mode}</li>`).join("");
      const manual = (SNAPSHOT.manual_sources || []).map(s => `<li>${s.name} — ${s.reason}</li>`).join("");
      document.getElementById("sources").innerHTML = `
        <strong>Fontes automáticas ativas:</strong><ul>${active}</ul>
        <strong style="display:block;margin-top:8px">Somente alerta oficial / manual:</strong><ul>${manual}</ul>
      `;
    }

    ["q", "fv", "fs"].forEach(id => document.getElementById(id).addEventListener("input", render));
    render();
    if ("serviceWorker" in navigator) { navigator.serviceWorker.register("./sw.js").catch(() => {}); }
  </script>
</body>
</html>
"""


def generate_pwa_site(db: AuctionDB | None = None, out_dir: Path = DEFAULT_DOCS_DIR) -> Path:
    db = db or AuctionDB()
    out_dir.mkdir(parents=True, exist_ok=True)

    snapshot = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "last_scan": db.get_last_scan(),
        "stats": db.get_stats(),
        "active_sources": ACTIVE_SOURCES,
        "manual_sources": MANUAL_ONLY_SOURCES,
        "lots": db.list_lots(),
        "history": db.list_history(limit=30),
    }

    data_json = json.dumps(snapshot, ensure_ascii=False, indent=2)
    (out_dir / "data.json").write_text(data_json, encoding="utf-8")
    (out_dir / "manifest.json").write_text(json.dumps(MANIFEST_JSON, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "sw.js").write_text(SW_JS, encoding="utf-8")

    safe_inline_json = json.dumps(snapshot, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__SNAPSHOT_JSON__", safe_inline_json)
    out_html = out_dir / "index.html"
    out_html.write_text(html, encoding="utf-8")
    return out_html
