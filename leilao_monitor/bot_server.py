from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Any

from .calculator import DEFAULT_TETO_ESTICADO, DEFAULT_TETO_PADRAO, evaluate_lot, load_yards
from .collectors.registry import ACTIVE_SOURCES, MANUAL_ONLY_SOURCES
from .db import AuctionDB
from .models import LotInput
from .notifier import TelegramNotifier, format_lot_alert
from .runner import run_scan


def _get_updates(token: str, offset: int | None, timeout: int = 25) -> list[dict[str, Any]]:
    params = f"?timeout={timeout}"
    if offset is not None:
        params += f"&offset={offset}"
    url = f"https://api.telegram.org/bot{token}/getUpdates{params}"
    with urllib.request.urlopen(url, timeout=timeout + 10) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data.get("result") or []


def run_telegram_bot(
    teto_padrao: float = DEFAULT_TETO_PADRAO,
    teto_esticado: float = DEFAULT_TETO_ESTICADO,
) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    allowed_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token:
        raise RuntimeError("Defina TELEGRAM_BOT_TOKEN no ambiente antes de iniciar o bot.")

    notifier = TelegramNotifier(token=token, chat_id=allowed_chat)
    db = AuctionDB()
    offset: int | None = None
    print("Bot Telegram ativo! Pressione Ctrl+C para parar.")

    while True:
        try:
            updates = _get_updates(token, offset)
            for upd in updates:
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                chat_id = str((msg.get("chat") or {}).get("id") or "")
                text = (msg.get("text") or "").strip()
                if not chat_id or not text:
                    continue
                if allowed_chat and chat_id != allowed_chat:
                    continue

                cmd = text.split()[0].lower()
                args = text.split()[1:]

                if cmd in {"/start", "/ajuda", "/help"}:
                    notifier.send_text(
                        "<b>🤖 Monitor de Leilão SP (Guaianases)</b>\n\n"
                        "Comandos:\n"
                        "• /top — Melhores oportunidades atuais\n"
                        "• /scan — Rodar busca ao vivo agora\n"
                        "• /calc &lt;fipe&gt; &lt;lance&gt; [patio] — Calcular custo total\n"
                        "• /stats — Resumo do banco e última busca\n"
                        "• /fontes — Quais portais estão ativos\n\n"
                        f"Seu Chat ID: <code>{chat_id}</code>",
                        chat_id=chat_id,
                    )
                elif cmd == "/top":
                    lots = db.list_lots(only_valid=True)[:5]
                    if not lots:
                        notifier.send_text("Nenhum lote válido salvo ainda. Envie /scan para buscar agora.", chat_id=chat_id)
                    else:
                        for lot in lots:
                            notifier.send_text(
                                format_lot_alert(lot),
                                url_button=("🔎 Abrir lote oficial", lot.get("url") or "") if lot.get("url") else None,
                                chat_id=chat_id,
                            )
                elif cmd == "/scan":
                    notifier.send_text("🔍 Iniciando busca ao vivo em SP (Freitas + Superbid + FIPE)...", chat_id=chat_id)
                    res = run_scan(
                        teto_padrao=teto_padrao,
                        teto_esticado=teto_esticado,
                        send_telegram=True,
                        dry_run=False,
                    )
                    notifier.send_text(
                        f"✅ Varredura concluída!\n"
                        f"Coletados: {res['collected']} | Novos: {res['new']} | Atualizados: {res['updated']} | Alertas enviados: {res['alerts_sent']}",
                        chat_id=chat_id,
                    )
                elif cmd == "/calc":
                    if len(args) < 2:
                        notifier.send_text("Uso: <code>/calc 33500 12200 [copart_itaqua]</code>", chat_id=chat_id)
                        continue
                    try:
                        fipe = float(args[0].replace(".", "").replace(",", "."))
                        lance = float(args[1].replace(".", "").replace(",", "."))
                        patio_id = args[2] if len(args) >= 3 else "copart_itaqua"
                        yard = load_yards().get(patio_id) or load_yards()["outro_sp"]
                        ev = evaluate_lot(
                            LotInput(
                                titulo="Simulação rápida",
                                leiloeiro=yard.leiloeiro,
                                patio_id=yard.id,
                                marca="",
                                modelo="Simulação",
                                ano_mod=2010,
                                fipe=fipe,
                                lance_atual=lance,
                            ),
                            teto_padrao=teto_padrao,
                            teto_esticado=teto_esticado,
                        )
                        notifier.send_text(
                            f"🧮 <b>Simulação ({yard.leiloeiro} — {yard.patio})</b>\n"
                            f"Lance: R$ {lance:,.0f} | FIPE: R$ {fipe:,.0f}\n"
                            f"Total garagem: <b>R$ {ev.custo_total_atual:,.0f}</b>\n"
                            f"Lance máx (20k): <b>R$ {ev.lance_max_teto:,.0f}</b>\n"
                            f"Lance máx (22k): <b>R$ {ev.lance_max_esticado:,.0f}</b>\n"
                            f"Desconto líq. FIPE: <b>{ev.desconto_fipe_pct:.1f}%</b>\n"
                            f"Veredicto: <b>{ev.veredicto}</b>",
                            chat_id=chat_id,
                        )
                    except ValueError:
                        notifier.send_text("Valores inválidos. Ex.: <code>/calc 33500 12200</code>", chat_id=chat_id)
                elif cmd == "/stats":
                    st = db.get_stats()
                    ls = st["lotes"]
                    last = st.get("ultima_varredura")
                    last_txt = f"{last['ran_at']} (novos: {last['new_count']}, alertas: {last['alerts_sent']})" if last else "nunca"
                    notifier.send_text(
                        f"📊 <b>Status do Monitor</b>\n"
                        f"Total no banco: {ls.get('total_lotes', 0)}\n"
                        f"🟢 Candidatos: {ls.get('candidatos', 0)}\n"
                        f"🔵 Esticar 22k: {ls.get('esticar', 0)}\n"
                        f"🟡 Cautela: {ls.get('cautela', 0)}\n"
                        f"🔴 Descartados: {ls.get('descartar', 0)}\n"
                        f"Última varredura: {last_txt}",
                        chat_id=chat_id,
                    )
                elif cmd == "/fontes":
                    lines = ["<b>Fontes automáticas ativas:</b>"]
                    for s in ACTIVE_SOURCES:
                        lines.append(f"✅ {s['name']} — {s['mode']}")
                    lines.append("\n<b>Somente alerta oficial / manual:</b>")
                    for s in MANUAL_ONLY_SOURCES:
                        lines.append(f"• {s['name']} ({s['reason']})")
                    notifier.send_text("\n".join(lines), chat_id=chat_id)
        except KeyboardInterrupt:
            print("Bot encerrado.")
            break
        except Exception as exc:
            print(f"[Bot] Erro: {exc}")
            time.sleep(5)
