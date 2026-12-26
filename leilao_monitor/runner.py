from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .calculator import DEFAULT_TETO_ESTICADO, DEFAULT_TETO_PADRAO
from .collectors.registry import collect_all_sp
from .db import AuctionDB
from .fipe_client import FipeClient
from .imap_alerts import read_auction_email_alerts
from .models import LotInput
from .notifier import TelegramNotifier, format_daily_digest
from .site_generator import generate_pwa_site


def _now_brt() -> datetime:
    return datetime.now(timezone(timedelta(hours=-3)))


def run_scan(
    teto_padrao: float | None = None,
    teto_esticado: float | None = None,
    max_dist_km: float | None = None,
    send_telegram: bool = True,
    dry_run: bool = False,
    max_alerts: int = 8,
    min_alert_score: int = 58,
    prune_demo: bool = True,
    build_site: bool = True,
    force_digest: bool = False,
    logger: Callable[[str], None] = print,
) -> dict[str, Any]:
    teto_padrao = float(teto_padrao if teto_padrao is not None else os.getenv("TETO_PADRAO", DEFAULT_TETO_PADRAO))
    teto_esticado = float(teto_esticado if teto_esticado is not None else os.getenv("TETO_ESTICADO", DEFAULT_TETO_ESTICADO))
    max_dist_km = float(max_dist_km if max_dist_km is not None else os.getenv("MAX_DIST_KM", 180.0))
    site_url = os.getenv("SITE_URL", "").strip()
    max_bid_prefilter = max(teto_esticado, 22000.0)

    db = AuctionDB()
    if prune_demo:
        removed = db.prune_demo_lots()
        if removed:
            logger(f"[DB] {removed} lote(s) demonstrativo(s) removido(s).")

    raw_lots = collect_all_sp(
        max_bid_prefilter=max_bid_prefilter,
        max_dist_km=max_dist_km,
        logger=logger,
    )

    fipe_client = FipeClient()
    new_count = 0
    updated_count = 0
    fipe_hits = 0

    for raw in raw_lots:
        fipe_price = 0.0
        fipe_name = ""
        if raw.marca and raw.modelo and raw.ano_mod >= 1998:
            match = fipe_client.lookup_price(
                raw.marca,
                raw.modelo,
                raw.versao,
                raw.ano_mod,
                prefer_auto=True,
            )
            if match:
                fipe_price = float(match["price"])
                fipe_name = str(match["name"])
                fipe_hits += 1

        lot = LotInput(
            titulo=raw.titulo,
            leiloeiro=raw.leiloeiro,
            patio_id=raw.patio_id,
            url=raw.url,
            data_leilao=raw.data_leilao,
            marca=raw.marca,
            modelo=raw.modelo,
            versao=raw.versao,
            ano_mod=raw.ano_mod,
            km=raw.km,
            cambio_desc=raw.cambio_desc,
            origem=raw.origem,
            monta=raw.monta,
            fipe=fipe_price,
            lance_atual=raw.lance_atual,
            taxa_adm=raw.taxa_adm,
            comissao_pct=raw.comissao_pct,
            frete=raw.frete,
            doc_debitos=raw.doc_debitos,
            prazo_doc_dias=raw.prazo_doc_dias,
            tem_chave=raw.tem_chave,
            liga_anda=raw.liga_anda,
            tem_camera_re=raw.tem_camera_re,
            enchente=raw.enchente,
            chassi_remarcado=raw.chassi_remarcado,
            airbag_estourado=raw.airbag_estourado,
            observacoes=raw.edital_resumo,
        )

        _, _, change = db.upsert_scraped_lot(
            lot,
            external_id=raw.external_id,
            source=raw.source,
            city=raw.city,
            distancia_km=raw.distancia_km,
            thumbnail_url=raw.thumbnail_url,
            fipe_matched_name=fipe_name,
            teto_padrao=teto_padrao,
            teto_esticado=teto_esticado,
            bids_count=raw.bids_count,
            views_count=raw.views_count,
        )
        if change == "new":
            new_count += 1
        else:
            updated_count += 1

    fipe_client.save_cache()
    logger(f"[FIPE] {fipe_hits}/{len(raw_lots)} lote(s) casado(s) com a Tabela FIPE v2.")

    # Opcional: ler alertas oficiais de e-mail (Copart/Sodré/Loop/Milan) se IMAP estiver configurado
    email_alerts = read_auction_email_alerts(logger=logger)
    if email_alerts:
        logger(f"[IMAP] {len(email_alerts)} alerta(s) de e-mail oficial encontrado(s).")

    alerts_sent = 0
    if send_telegram:
        notifier = TelegramNotifier()

        # 1) Alertas de novos lotes ou queda de lance
        candidates = db.get_unnotified_candidates(min_score=min_alert_score, include_cautela=True)
        for lot_row in candidates[:max_alerts]:
            sent = notifier.send_lot_alert(lot_row, dry_run=dry_run, site_url=site_url)
            if sent and not dry_run:
                db.mark_notified(int(lot_row["id"]), float(lot_row["lance_atual"]))
                alerts_sent += 1

        # 2) Alertas de fechamento próximo (24h–48h)
        closing = db.get_closing_soon(hours_ahead=48)
        for lot_row in closing[:4]:
            sent = notifier.send_lot_alert(
                lot_row,
                dry_run=dry_run,
                site_url=site_url,
                prefix="⏰ FECHA EM BREVE (PRÓXIMAS 48H)",
            )
            if sent and not dry_run:
                db.mark_close_alerted(int(lot_row["id"]))
                alerts_sent += 1

        # 3) Encaminhar links de alertas oficiais por e-mail (se IMAP ativo)
        for em in email_alerts[:5]:
            txt = f"📧 <b>Alerta oficial recebido</b>\n{em['subject']}\n" + "\n".join(em["urls"][:3])
            if not dry_run and notifier.configured:
                notifier.send_text(txt)
                alerts_sent += 1
            else:
                print("[PREVIEW IMAP]", txt)

        # 4) Resumo diário (1x/dia na janela das 18h–21h BRT, ou --digest)
        now_brt = _now_brt()
        today_str = now_brt.strftime("%Y-%m-%d")
        should_digest = force_digest or (18 <= now_brt.hour <= 20 and db.get_meta("last_digest_date") != today_str)
        if should_digest:
            digest_text = format_daily_digest(db.list_lots(), db.get_stats(), site_url=site_url)
            if dry_run or not notifier.configured:
                print("\n[PREVIEW DAILY DIGEST]\n" + digest_text)
            else:
                notifier.send_text(digest_text)
                db.set_meta("last_digest_date", today_str)
                alerts_sent += 1

    site_path = None
    if build_site:
        site_path = str(generate_pwa_site(db))
        logger(f"[Site PWA] Gerado em {site_path}")

    db.log_scan_run(len(raw_lots), new_count, updated_count, alerts_sent, notes=f"fipe_hits={fipe_hits};emails={len(email_alerts)}")
    return {
        "collected": len(raw_lots),
        "fipe_hits": fipe_hits,
        "new": new_count,
        "updated": updated_count,
        "alerts_sent": alerts_sent,
        "email_alerts": len(email_alerts),
        "site_path": site_path,
    }
