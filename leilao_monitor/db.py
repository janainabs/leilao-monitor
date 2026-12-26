from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .calculator import evaluate_lot, load_cambio_rules, load_yards
from .models import EvaluationResult, LotInput

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "leilao.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AuctionDB:
    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS lots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    external_id TEXT UNIQUE,
                    source TEXT DEFAULT 'manual',
                    titulo TEXT NOT NULL,
                    leiloeiro TEXT NOT NULL,
                    patio_id TEXT NOT NULL,
                    city TEXT,
                    distancia_km REAL,
                    proximidade_tier TEXT,
                    url TEXT,
                    thumbnail_url TEXT,
                    data_leilao TEXT,
                    marca TEXT NOT NULL,
                    modelo TEXT NOT NULL,
                    versao TEXT,
                    ano_mod INTEGER NOT NULL,
                    km INTEGER,
                    cambio_desc TEXT,
                    cambio_confirmado TEXT,
                    origem TEXT NOT NULL,
                    monta TEXT NOT NULL,
                    fipe REAL NOT NULL,
                    fipe_ajustada REAL DEFAULT 0,
                    margem_revenda REAL DEFAULT 0,
                    fipe_matched_name TEXT,
                    lance_atual REAL NOT NULL,
                    bid_trend TEXT DEFAULT 'novo',
                    bids_count INTEGER DEFAULT 0,
                    views_count INTEGER DEFAULT 0,
                    taxa_adm REAL,
                    comissao_pct REAL DEFAULT 0.05,
                    frete REAL,
                    doc_debitos REAL DEFAULT 850,
                    reserva_revisao REAL DEFAULT 2200,
                    prazo_doc_dias INTEGER DEFAULT 30,
                    tem_chave INTEGER DEFAULT 1,
                    liga_anda INTEGER DEFAULT 1,
                    tem_camera_re INTEGER DEFAULT 0,
                    enchente INTEGER DEFAULT 0,
                    chassi_remarcado INTEGER DEFAULT 0,
                    airbag_estourado INTEGER DEFAULT 0,
                    observacoes TEXT,
                    status TEXT DEFAULT 'monitorando',
                    custo_total_atual REAL,
                    lance_max_teto REAL,
                    lance_max_esticado REAL,
                    desconto_fipe_pct REAL,
                    cambio_tier TEXT,
                    score INTEGER,
                    veredicto TEXT,
                    red_flags_json TEXT,
                    bonus_notes_json TEXT,
                    notified_at TEXT,
                    notified_lance REAL,
                    close_alerted_at TEXT,
                    last_seen_at TEXT,
                    is_demo INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS bid_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lot_id INTEGER NOT NULL,
                    lance REAL NOT NULL,
                    recorded_at TEXT NOT NULL,
                    FOREIGN KEY (lot_id) REFERENCES lots (id)
                );

                CREATE TABLE IF NOT EXISTS hammer_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lot_id INTEGER,
                    leiloeiro TEXT NOT NULL,
                    patio_id TEXT NOT NULL,
                    marca TEXT NOT NULL,
                    modelo TEXT NOT NULL,
                    ano_mod INTEGER NOT NULL,
                    origem TEXT NOT NULL,
                    monta TEXT NOT NULL,
                    fipe REAL NOT NULL,
                    lance_final REAL NOT NULL,
                    custo_total_estimado REAL NOT NULL,
                    pct_fipe_martelo REAL NOT NULL,
                    pct_fipe_total REAL NOT NULL,
                    data_venda TEXT NOT NULL,
                    observacoes TEXT,
                    FOREIGN KEY (lot_id) REFERENCES lots (id)
                );

                CREATE TABLE IF NOT EXISTS scan_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ran_at TEXT NOT NULL,
                    collected_count INTEGER DEFAULT 0,
                    new_count INTEGER DEFAULT 0,
                    updated_count INTEGER DEFAULT 0,
                    alerts_sent INTEGER DEFAULT 0,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                """
            )
            existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(lots)").fetchall()}
            migrations = [
                ("external_id", "TEXT"),
                ("source", "TEXT DEFAULT 'manual'"),
                ("city", "TEXT"),
                ("distancia_km", "REAL"),
                ("proximidade_tier", "TEXT"),
                ("thumbnail_url", "TEXT"),
                ("fipe_ajustada", "REAL DEFAULT 0"),
                ("margem_revenda", "REAL DEFAULT 0"),
                ("fipe_matched_name", "TEXT"),
                ("cambio_confirmado", "TEXT"),
                ("bid_trend", "TEXT DEFAULT 'novo'"),
                ("bids_count", "INTEGER DEFAULT 0"),
                ("views_count", "INTEGER DEFAULT 0"),
                ("notified_at", "TEXT"),
                ("notified_lance", "REAL"),
                ("close_alerted_at", "TEXT"),
                ("last_seen_at", "TEXT"),
                ("is_demo", "INTEGER DEFAULT 0"),
            ]
            for col, col_type in migrations:
                if col not in existing_cols:
                    conn.execute(f"ALTER TABLE lots ADD COLUMN {col} {col_type}")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_lots_external_id ON lots(external_id) WHERE external_id IS NOT NULL")

    def get_meta(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES (?, ?)", (key, value))

    def add_lot(
        self,
        lot: LotInput,
        teto_padrao: float = 20000.0,
        teto_esticado: float = 22000.0,
        *,
        external_id: str | None = None,
        source: str = "manual",
        city: str = "",
        distancia_km_override: float | None = None,
        thumbnail_url: str = "",
        fipe_matched_name: str = "",
        bids_count: int = 0,
        views_count: int = 0,
        is_demo: bool = False,
    ) -> tuple[int, EvaluationResult]:
        yards = load_yards()
        rules = load_cambio_rules()
        ev = evaluate_lot(
            lot,
            yards=yards,
            rules=rules,
            teto_padrao=teto_padrao,
            teto_esticado=teto_esticado,
            distancia_km_override=distancia_km_override,
        )
        now = _now_iso()

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO lots (
                    external_id, source, titulo, leiloeiro, patio_id, city, distancia_km, proximidade_tier,
                    url, thumbnail_url, data_leilao,
                    marca, modelo, versao, ano_mod, km, cambio_desc, cambio_confirmado,
                    origem, monta, fipe, fipe_ajustada, margem_revenda, fipe_matched_name,
                    lance_atual, bid_trend, bids_count, views_count,
                    taxa_adm, comissao_pct, frete, doc_debitos, reserva_revisao, prazo_doc_dias,
                    tem_chave, liga_anda, tem_camera_re, enchente, chassi_remarcado, airbag_estourado,
                    observacoes, status,
                    custo_total_atual, lance_max_teto, lance_max_esticado,
                    desconto_fipe_pct, cambio_tier, score, veredicto,
                    red_flags_json, bonus_notes_json, last_seen_at, is_demo, created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    external_id, source, lot.titulo, lot.leiloeiro, lot.patio_id, city, ev.distancia_km, ev.proximidade_tier,
                    lot.url, thumbnail_url, lot.data_leilao,
                    lot.marca, lot.modelo, lot.versao, lot.ano_mod, lot.km, lot.cambio_desc, ev.cambio_confirmado,
                    lot.origem, lot.monta, lot.fipe, ev.fipe_ajustada, ev.margem_revenda, fipe_matched_name,
                    lot.lance_atual, "novo", bids_count, views_count,
                    ev.custo_taxa_adm, lot.comissao_pct, ev.custo_frete, lot.doc_debitos, lot.reserva_revisao, lot.prazo_doc_dias,
                    int(lot.tem_chave), int(lot.liga_anda), int(lot.tem_camera_re), int(lot.enchente),
                    int(lot.chassi_remarcado), int(lot.airbag_estourado),
                    lot.observacoes, lot.status,
                    ev.custo_total_atual, ev.lance_max_teto, ev.lance_max_esticado,
                    ev.desconto_fipe_pct, ev.cambio_tier, ev.score, ev.veredicto,
                    json.dumps(ev.red_flags, ensure_ascii=False),
                    json.dumps(ev.bonus_notes, ensure_ascii=False),
                    now, int(is_demo), now, now,
                ),
            )
            lot_id = int(cur.lastrowid)
            conn.execute("INSERT INTO bid_history (lot_id, lance, recorded_at) VALUES (?, ?, ?)", (lot_id, lot.lance_atual, now))
            return lot_id, ev

    def upsert_scraped_lot(
        self,
        lot: LotInput,
        external_id: str,
        source: str,
        city: str,
        distancia_km: float,
        thumbnail_url: str,
        fipe_matched_name: str,
        teto_padrao: float = 20000.0,
        teto_esticado: float = 22000.0,
        bids_count: int = 0,
        views_count: int = 0,
    ) -> tuple[int, EvaluationResult, str]:
        with self._connect() as conn:
            row = conn.execute("SELECT id, lance_atual, fipe, bid_trend FROM lots WHERE external_id = ?", (external_id,)).fetchone()

        if row is None:
            lot_id, ev = self.add_lot(
                lot,
                teto_padrao=teto_padrao,
                teto_esticado=teto_esticado,
                external_id=external_id,
                source=source,
                city=city,
                distancia_km_override=distancia_km,
                thumbnail_url=thumbnail_url,
                fipe_matched_name=fipe_matched_name,
                bids_count=bids_count,
                views_count=views_count,
                is_demo=False,
            )
            return lot_id, ev, "new"

        lot_id = int(row["id"])
        old_lance = float(row["lance_atual"])
        old_fipe = float(row["fipe"] or 0)
        effective_fipe = lot.fipe if lot.fipe > 0 else old_fipe
        lot_eff = LotInput(**{**lot.__dict__, "fipe": effective_fipe})

        yards = load_yards()
        rules = load_cambio_rules()
        ev = evaluate_lot(
            lot_eff,
            yards=yards,
            rules=rules,
            teto_padrao=teto_padrao,
            teto_esticado=teto_esticado,
            distancia_km_override=distancia_km,
        )
        now = _now_iso()

        if lot.lance_atual < old_lance - 50:
            change, trend = "price_drop", "caiu"
        elif lot.lance_atual > old_lance + 50:
            change, trend = "price_rise", "subindo"
        else:
            change, trend = "unchanged", "estavel"

        with self._connect() as conn:
            if change in {"price_drop", "price_rise"}:
                conn.execute("INSERT INTO bid_history (lot_id, lance, recorded_at) VALUES (?, ?, ?)", (lot_id, lot.lance_atual, now))
            conn.execute(
                """
                UPDATE lots SET
                    titulo=?, leiloeiro=?, patio_id=?, city=?, distancia_km=?, proximidade_tier=?,
                    url=?, thumbnail_url=?, data_leilao=COALESCE(NULLIF(?, ''), data_leilao),
                    cambio_desc=?, cambio_confirmado=?,
                    fipe=?, fipe_ajustada=?, margem_revenda=?,
                    fipe_matched_name=COALESCE(NULLIF(?, ''), fipe_matched_name),
                    lance_atual=?, bid_trend=?, bids_count=?, views_count=?,
                    taxa_adm=?, comissao_pct=?, frete=?, doc_debitos=?, prazo_doc_dias=?,
                    tem_chave=?, liga_anda=?, tem_camera_re=?, enchente=?, chassi_remarcado=?, airbag_estourado=?,
                    observacoes=?, custo_total_atual=?, lance_max_teto=?, lance_max_esticado=?,
                    desconto_fipe_pct=?, cambio_tier=?, score=?, veredicto=?,
                    red_flags_json=?, bonus_notes_json=?, last_seen_at=?, updated_at=?
                WHERE id=?
                """,
                (
                    lot_eff.titulo, lot_eff.leiloeiro, lot_eff.patio_id, city, ev.distancia_km, ev.proximidade_tier,
                    lot_eff.url, thumbnail_url, lot_eff.data_leilao,
                    lot_eff.cambio_desc, ev.cambio_confirmado,
                    lot_eff.fipe, ev.fipe_ajustada, ev.margem_revenda,
                    fipe_matched_name,
                    lot_eff.lance_atual, trend, bids_count, views_count,
                    ev.custo_taxa_adm, lot_eff.comissao_pct, ev.custo_frete, lot_eff.doc_debitos, lot_eff.prazo_doc_dias,
                    int(lot_eff.tem_chave), int(lot_eff.liga_anda), int(lot_eff.tem_camera_re),
                    int(lot_eff.enchente), int(lot_eff.chassi_remarcado), int(lot_eff.airbag_estourado),
                    lot_eff.observacoes, ev.custo_total_atual, ev.lance_max_teto, ev.lance_max_esticado,
                    ev.desconto_fipe_pct, ev.cambio_tier, ev.score, ev.veredicto,
                    json.dumps(ev.red_flags, ensure_ascii=False),
                    json.dumps(ev.bonus_notes, ensure_ascii=False),
                    now, now, lot_id,
                ),
            )
        return lot_id, ev, change

    def get_bid_history_map(self) -> dict[int, list[dict[str, Any]]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT lot_id, lance, recorded_at FROM bid_history ORDER BY id ASC").fetchall()
        out: dict[int, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(int(r["lot_id"]), []).append({"lance": float(r["lance"]), "at": r["recorded_at"]})
        return out

    def prune_demo_lots(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM lots WHERE is_demo = 1 OR titulo LIKE '[EXEMPLO]%'")
            return cur.rowcount

    def get_unnotified_candidates(self, min_score: int = 58, include_cautela: bool = True) -> list[dict[str, Any]]:
        allowed = ("VISITAR / CANDIDATO", "ESTICAR SE IMPECAVEL") + (("CAUTELA",) if include_cautela else ())
        placeholders = ",".join("?" for _ in allowed)
        query = f"""
            SELECT * FROM lots
            WHERE veredicto IN ({placeholders})
              AND score >= ?
              AND is_demo = 0
              AND (notified_at IS NULL OR lance_atual < COALESCE(notified_lance, 9999999) - 200)
            ORDER BY score DESC, distancia_km ASC, custo_total_atual ASC
        """
        with self._connect() as conn:
            rows = conn.execute(query, (*allowed, min_score)).fetchall()
        return self._decode_rows(rows)

    def get_closing_soon(self, hours_ahead: int = 48) -> list[dict[str, Any]]:
        today = datetime.now(timezone.utc).date()
        candidates = self.list_lots(only_valid=True)
        out: list[dict[str, Any]] = []
        for lot in candidates:
            if lot.get("close_alerted_at"):
                continue
            ds = str(lot.get("data_leilao") or "")[:10]
            if not ds:
                continue
            try:
                d = datetime.strptime(ds, "%Y-%m-%d").date()
                delta_days = (d - today).days
                if 0 <= delta_days <= max(1, hours_ahead // 24):
                    out.append(lot)
            except ValueError:
                continue
        return out

    def mark_close_alerted(self, lot_id: int) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE lots SET close_alerted_at = ? WHERE id = ?", (_now_iso(), lot_id))

    def mark_notified(self, lot_id: int, lance: float) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE lots SET notified_at = ?, notified_lance = ? WHERE id = ?", (_now_iso(), lance, lot_id))

    def log_scan_run(self, collected: int, new_count: int, updated_count: int, alerts_sent: int, notes: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO scan_runs (ran_at, collected_count, new_count, updated_count, alerts_sent, notes) VALUES (?, ?, ?, ?, ?, ?)",
                (_now_iso(), collected, new_count, updated_count, alerts_sent, notes),
            )

    def _decode_rows(self, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["red_flags"] = json.loads(item.pop("red_flags_json") or "[]")
            item["bonus_notes"] = json.loads(item.pop("bonus_notes_json") or "[]")
            result.append(item)
        return result

    def list_lots(self, only_valid: bool = False, max_total: float | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM lots WHERE 1=1"
        params: list[Any] = []
        if only_valid:
            query += " AND veredicto != 'DESCARTAR'"
        if max_total is not None:
            query += " AND custo_total_atual <= ?"
            params.append(max_total)
        query += " ORDER BY score DESC, distancia_km ASC, custo_total_atual ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return self._decode_rows(rows)

    def list_history(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM hammer_history ORDER BY data_venda DESC, id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_last_scan(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM scan_runs ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def count_lots(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM lots").fetchone()
            return int(row["cnt"]) if row else 0

    def record_sale(
        self,
        lot_id: int | None,
        lance_final: float,
        data_venda: str,
        observacoes: str = "",
        leiloeiro: str = "",
        patio_id: str = "outro_sp",
        marca: str = "",
        modelo: str = "",
        ano_mod: int = 0,
        origem: str = "financeira",
        monta: str = "sem_sinistro",
        fipe: float = 0.0,
        extra_costs: float = 5000.0,
    ) -> int:
        with self._connect() as conn:
            if lot_id is not None:
                row = conn.execute("SELECT * FROM lots WHERE id = ?", (lot_id,)).fetchone()
                if not row:
                    raise ValueError(f"Lote id={lot_id} não encontrado")
                leiloeiro = row["leiloeiro"]
                patio_id = row["patio_id"]
                marca = row["marca"]
                modelo = row["modelo"]
                ano_mod = int(row["ano_mod"])
                origem = row["origem"]
                monta = row["monta"]
                fipe = float(row["fipe"])
                extra_costs = (
                    float(row["taxa_adm"] or 0)
                    + float(row["frete"] or 0)
                    + float(row["doc_debitos"] or 0)
                    + float(row["reserva_revisao"] or 0)
                )
                comissao = lance_final * float(row["comissao_pct"] or 0.05)
                conn.execute("UPDATE lots SET status = 'arrematado', updated_at = ? WHERE id = ?", (_now_iso(), lot_id))
            else:
                comissao = lance_final * 0.05

            custo_total_est = round(lance_final + comissao + extra_costs, 2)
            pct_martelo = round((lance_final / fipe) * 100.0, 1) if fipe > 0 else 0.0
            pct_total = round((custo_total_est / fipe) * 100.0, 1) if fipe > 0 else 0.0

            cur = conn.execute(
                """
                INSERT INTO hammer_history (
                    lot_id, leiloeiro, patio_id, marca, modelo, ano_mod,
                    origem, monta, fipe, lance_final, custo_total_estimado,
                    pct_fipe_martelo, pct_fipe_total, data_venda, observacoes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lot_id, leiloeiro, patio_id, marca, modelo, ano_mod,
                    origem, monta, fipe, lance_final, custo_total_est,
                    pct_martelo, pct_total, data_venda, observacoes,
                ),
            )
            return int(cur.lastrowid)

    def get_stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            summary = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_lotes,
                    SUM(CASE WHEN veredicto = 'VISITAR / CANDIDATO' THEN 1 ELSE 0 END) AS candidatos,
                    SUM(CASE WHEN veredicto = 'ESTICAR SE IMPECAVEL' THEN 1 ELSE 0 END) AS esticar,
                    SUM(CASE WHEN veredicto = 'CAUTELA' THEN 1 ELSE 0 END) AS cautela,
                    SUM(CASE WHEN veredicto = 'DESCARTAR' THEN 1 ELSE 0 END) AS descartar,
                    SUM(CASE WHEN proximidade_tier = 'perto' AND veredicto != 'DESCARTAR' THEN 1 ELSE 0 END) AS perto_validos,
                    ROUND(AVG(score), 1) AS score_medio
                FROM lots
                """
            ).fetchone()
            history = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_vendas,
                    ROUND(AVG(pct_fipe_martelo), 1) AS avg_martelo_fipe_pct,
                    ROUND(AVG(pct_fipe_total), 1) AS avg_total_fipe_pct
                FROM hammer_history
                """
            ).fetchone()
        return {
            "lotes": dict(summary) if summary else {},
            "historico_arremates": dict(history) if history else {},
            "ultima_varredura": self.get_last_scan(),
        }
