from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from leilao_monitor.bot_server import run_telegram_bot
from leilao_monitor.calculator import (
    DEFAULT_DATA_DIR,
    DEFAULT_TETO_ESTICADO,
    DEFAULT_TETO_PADRAO,
    evaluate_lot,
    load_cambio_rules,
    load_yards,
)
from leilao_monitor.collectors.registry import ACTIVE_SOURCES, MANUAL_ONLY_SOURCES
from leilao_monitor.db import AuctionDB
from leilao_monitor.fipe_client import FipeClient
from leilao_monitor.importer import import_lots_csv
from leilao_monitor.models import LotInput
from leilao_monitor.runner import run_scan
from leilao_monitor.site_generator import generate_pwa_site


def fmt_brl(val: float) -> str:
    s = f"{val:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def cmd_init(args: argparse.Namespace) -> None:
    db = AuctionDB()
    if not args.no_sample and db.count_lots() == 0:
        sample = DEFAULT_DATA_DIR / "sample_lots.csv"
        imported = import_lots_csv(sample, db, teto_padrao=args.teto, teto_esticado=args.esticado)
        print(f"Banco inicializado em {db.db_path} com {imported} lotes demonstrativos.")
    else:
        print(f"Banco pronto em {db.db_path} ({db.count_lots()} lotes atuais).")


def cmd_scan(args: argparse.Namespace) -> None:
    res = run_scan(
        teto_padrao=args.teto,
        teto_esticado=args.esticado,
        max_dist_km=args.max_dist,
        send_telegram=not args.no_telegram,
        dry_run=args.dry_run,
        max_alerts=args.max_alerts,
        min_alert_score=args.min_score,
        prune_demo=not args.keep_demo,
        build_site=not args.no_site,
        force_digest=args.digest,
    )
    print("\nResumo da varredura:", json.dumps(res, ensure_ascii=False))


def cmd_bot(args: argparse.Namespace) -> None:
    run_telegram_bot(teto_padrao=args.teto, teto_esticado=args.esticado)


def cmd_build_site(_: argparse.Namespace) -> None:
    path = generate_pwa_site()
    print(f"Site PWA gerado em: {path}")


def cmd_sources(_: argparse.Namespace) -> None:
    print("=== Fontes automáticas ATIVAS ===")
    for s in ACTIVE_SOURCES:
        print(f"  [OK] {s['name']} — {s['mode']}")
    print("\n=== Fontes protegidas (alerta oficial / manual) ===")
    for s in MANUAL_ONLY_SOURCES:
        print(f"  [--] {s['name']} — {s['reason']}")


def cmd_calc(args: argparse.Namespace) -> None:
    yards = load_yards()
    rules = load_cambio_rules()
    if args.patio not in yards:
        print(f"Pátio inválido. Opções: {', '.join(yards.keys())}", file=sys.stderr)
        sys.exit(1)

    yard = yards[args.patio]
    lot = LotInput(
        titulo=f"{args.marca} {args.modelo} {args.ano}",
        leiloeiro=yard.leiloeiro,
        patio_id=yard.id,
        marca=args.marca,
        modelo=args.modelo,
        versao=args.versao,
        ano_mod=args.ano,
        cambio_desc=args.cambio,
        origem=args.origem,
        monta=args.monta,
        fipe=args.fipe,
        lance_atual=args.lance,
        taxa_adm=args.taxa_adm,
        frete=args.frete,
        doc_debitos=args.doc,
        reserva_revisao=args.revisao,
        tem_camera_re=args.camera_re,
        enchente=args.enchente,
    )
    ev = evaluate_lot(lot, yards=yards, rules=rules, teto_padrao=args.teto, teto_esticado=args.esticado)

    print(f"\n=== Avaliação: {lot.titulo} | {yard.leiloeiro} ({yard.patio}) ===")
    print(f"Distância est. de Guaianases : {ev.distancia_km:.0f} km")
    print(f"Lance atual / simulado       : {fmt_brl(lot.lance_atual)}")
    print(f"Comissão (5%)                : {fmt_brl(ev.custo_comissao)}")
    print(f"Taxa adm / pátio / remoção   : {fmt_brl(ev.custo_taxa_adm)}")
    print(f"Frete / guincho estimado     : {fmt_brl(ev.custo_frete)}")
    print(f"Doc / vistoria / débitos     : {fmt_brl(ev.custo_doc)}")
    print(f"Reserva revisão              : {fmt_brl(ev.custo_revisao)}")
    print("-" * 55)
    print(f"CUSTO TOTAL NA GARAGEM       : {fmt_brl(ev.custo_total_atual)}")
    print(f"Lance MÁX (teto {fmt_brl(args.teto)})   : {fmt_brl(ev.lance_max_teto)}")
    print(f"Lance MÁX (esticado {fmt_brl(args.esticado)}): {fmt_brl(ev.lance_max_esticado)}")
    print(f"Desconto líquido sobre FIPE  : {ev.desconto_fipe_pct:.1f}% (mín. recomendado: {ev.desconto_minimo_recomendado_pct:.1f}%)")
    print(f"Câmbio ({ev.cambio_tier.upper():^8})            : {ev.cambio_motivo}")
    print(f"SCORE                        : {ev.score}/100  |  VEREDICTO: {ev.veredicto}")
    if ev.bonus_notes:
        print("Bônus:")
        for b in ev.bonus_notes:
            print(f"  + {b}")
    if ev.red_flags:
        print("Alertas:")
        for rf in ev.red_flags:
            print(f"  ! {rf}")


def cmd_import(args: argparse.Namespace) -> None:
    db = AuctionDB()
    n = import_lots_csv(Path(args.csv_path), db, teto_padrao=args.teto, teto_esticado=args.esticado)
    print(f"Importados e avaliados {n} lotes de {args.csv_path}.")


def cmd_list(args: argparse.Namespace) -> None:
    db = AuctionDB()
    lots = db.list_lots(only_valid=args.only_valid, max_total=args.max_total)
    if not lots:
        print("Nenhum lote encontrado com esses filtros.")
        return

    header = f"{'ID':>3} | {'Score':>5} | {'Veredicto':<21} | {'Total Garagem':>13} | {'Lance Máx':>11} | {'Desc%':>5} | {'Câmbio':<12} | Título"
    print(header)
    print("-" * len(header) + "-" * 24)
    for row in lots:
        print(
            f"{row['id']:>3} | {row['score']:>5} | {row['veredicto']:<21} | "
            f"{fmt_brl(row['custo_total_atual']):>13} | {fmt_brl(row['lance_max_teto']):>11} | "
            f"{row['desconto_fipe_pct']:>4.1f}% | {row['cambio_tier']:<12} | {row['titulo'][:52]}"
        )


def cmd_record_sale(args: argparse.Namespace) -> None:
    db = AuctionDB()
    hid = db.record_sale(
        lot_id=args.lot_id,
        lance_final=args.lance_final,
        data_venda=args.data,
        observacoes=args.obs,
    )
    print(f"Arremate real registrado no histórico (id={hid}).")


def cmd_stats(_: argparse.Namespace) -> None:
    db = AuctionDB()
    print(json.dumps(db.get_stats(), ensure_ascii=False, indent=2))


def cmd_fipe_brands(args: argparse.Namespace) -> None:
    client = FipeClient()
    brands = client.list_brands()
    term = (args.search or "").lower()
    for b in brands:
        if not term or term in b.get("name", "").lower():
            print(f"{b['code']:>4}  {b['name']}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Monitor Automático de Leilão de Carros (SP / Guaianases)")
    sub = p.add_subparsers(dest="command", required=True)

    pi = sub.add_parser("init", help="Inicializa o banco SQLite")
    pi.add_argument("--no-sample", action="store_true", help="Não carregar lotes de exemplo")
    pi.add_argument("--teto", type=float, default=DEFAULT_TETO_PADRAO)
    pi.add_argument("--esticado", type=float, default=DEFAULT_TETO_ESTICADO)
    pi.set_defaults(func=cmd_init)

    pscan = sub.add_parser("scan", help="Executa busca automática ao vivo + FIPE + alertas Telegram + PWA")
    pscan.add_argument("--teto", type=float, default=DEFAULT_TETO_PADRAO)
    pscan.add_argument("--esticado", type=float, default=DEFAULT_TETO_ESTICADO)
    pscan.add_argument("--max-dist", type=float, default=180.0, help="Raio máximo em km de Guaianases")
    pscan.add_argument("--max-alerts", type=int, default=8)
    pscan.add_argument("--min-score", type=int, default=58)
    pscan.add_argument("--dry-run", action="store_true", help="Mostra prévia dos alertas sem enviar ao Telegram")
    pscan.add_argument("--digest", action="store_true", help="Força envio do resumo diário")
    pscan.add_argument("--no-telegram", action="store_true")
    pscan.add_argument("--no-site", action="store_true")
    pscan.add_argument("--keep-demo", action="store_true")
    pscan.set_defaults(func=cmd_scan)

    pbot = sub.add_parser("bot", help="Inicia o bot interativo do Telegram (polling)")
    pbot.add_argument("--teto", type=float, default=DEFAULT_TETO_PADRAO)
    pbot.add_argument("--esticado", type=float, default=DEFAULT_TETO_ESTICADO)
    pbot.set_defaults(func=cmd_bot)

    psite = sub.add_parser("build-site", help="Gera o site mobile PWA em docs/")
    psite.set_defaults(func=cmd_build_site)

    psrc = sub.add_parser("sources", help="Lista fontes automáticas ativas e protegidas")
    psrc.set_defaults(func=cmd_sources)

    pc = sub.add_parser("calc", help="Calcula lance máximo e score de um lote")
    pc.add_argument("--patio", default="copart_itaqua")
    pc.add_argument("--marca", required=True)
    pc.add_argument("--modelo", required=True)
    pc.add_argument("--versao", default="")
    pc.add_argument("--ano", type=int, required=True)
    pc.add_argument("--cambio", default="AT")
    pc.add_argument("--origem", default="financeira", choices=["financeira", "frota", "detran_conservado", "seguradora"])
    pc.add_argument("--monta", default="sem_sinistro", choices=["sem_sinistro", "pequena_monta", "media_monta", "grande_monta"])
    pc.add_argument("--fipe", type=float, required=True)
    pc.add_argument("--lance", type=float, required=True)
    pc.add_argument("--taxa-adm", type=float, default=None)
    pc.add_argument("--frete", type=float, default=None)
    pc.add_argument("--doc", type=float, default=850.0)
    pc.add_argument("--revisao", type=float, default=2200.0)
    pc.add_argument("--camera-re", action="store_true")
    pc.add_argument("--enchente", action="store_true")
    pc.add_argument("--teto", type=float, default=DEFAULT_TETO_PADRAO)
    pc.add_argument("--esticado", type=float, default=DEFAULT_TETO_ESTICADO)
    pc.set_defaults(func=cmd_calc)

    pim = sub.add_parser("import-csv", help="Importa lotes de um CSV para o SQLite")
    pim.add_argument("csv_path")
    pim.add_argument("--teto", type=float, default=DEFAULT_TETO_PADRAO)
    pim.add_argument("--esticado", type=float, default=DEFAULT_TETO_ESTICADO)
    pim.set_defaults(func=cmd_import)

    pl = sub.add_parser("list", help="Lista lotes ranqueados")
    pl.add_argument("--only-valid", action="store_true", help="Oculta lotes DESCARTAR")
    pl.add_argument("--max-total", type=float, default=None, help="Filtra por custo total máximo")
    pl.set_defaults(func=cmd_list)

    pr = sub.add_parser("record-sale", help="Registra valor real de arremate de um lote do banco")
    pr.add_argument("--lot-id", type=int, required=True)
    pr.add_argument("--lance-final", type=float, required=True)
    pr.add_argument("--data", required=True, help="YYYY-MM-DD")
    pr.add_argument("--obs", default="")
    pr.set_defaults(func=cmd_record_sale)

    ps = sub.add_parser("stats", help="Resumo estatístico do banco")
    ps.set_defaults(func=cmd_stats)

    pf = sub.add_parser("fipe-brands", help="Lista marcas na API FIPE v2")
    pf.add_argument("--search", default="")
    pf.set_defaults(func=cmd_fipe_brands)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
