from __future__ import annotations

import html
import json
import os
import urllib.error
import urllib.request
from typing import Any


def _fmt_brl(val: float) -> str:
    s = f"{float(val or 0):,.0f}"
    return "R$ " + s.replace(",", ".")


def format_lot_alert(lot: dict[str, Any]) -> str:
    ver = lot.get("veredicto", "")
    emoji = {
        "VISITAR / CANDIDATO": "🟢",
        "ESTICAR SE IMPECAVEL": "🔵",
        "CAUTELA": "🟡",
    }.get(ver, "⚪")

    cambio_emoji = {"verde": "✅", "amarelo": "⚠️", "vermelho": "❌"}.get(lot.get("cambio_tier", ""), "❔")
    title = html.escape(str(lot.get("titulo", "")))
    leiloeiro = html.escape(str(lot.get("leiloeiro", "")))
    city = html.escape(str(lot.get("city") or lot.get("patio_id") or "SP"))
    dist = lot.get("distancia_km") or 0
    fipe = float(lot.get("fipe") or 0)
    fipe_line = (
        f"FIPE: <b>{_fmt_brl(fipe)}</b> (desc. líq.: <b>{float(lot.get('desconto_fipe_pct') or 0):.1f}%</b>)"
        if fipe > 0
        else "FIPE: <i>não casada — conferir no anúncio</i>"
    )
    if lot.get("fipe_matched_name"):
        fipe_line += f"\nRef.: <i>{html.escape(str(lot['fipe_matched_name']))}</i>"

    lines = [
        f"{emoji} <b>{html.escape(ver)}</b> • Score <b>{lot.get('score', 0)}/100</b>",
        f"🚗 <b>{title}</b>",
        f"📍 {leiloeiro} — {city} (~{dist:.0f} km de Guaianases)",
        f"📅 Leilão: {html.escape(str(lot.get('data_leilao') or 'verificar no link'))}",
        f"{cambio_emoji} Câmbio: <b>{html.escape(str(lot.get('cambio_tier', '')).upper())}</b> | Origem: {html.escape(str(lot.get('origem', '')))} / {html.escape(str(lot.get('monta', '')))}",
        "",
        f"🔨 Lance atual: <b>{_fmt_brl(lot.get('lance_atual'))}</b>",
        f"💰 <b>Total na garagem: {_fmt_brl(lot.get('custo_total_atual'))}</b>",
        f"🎯 Lance máx (20k): <b>{_fmt_brl(lot.get('lance_max_teto'))}</b> | (22k): {_fmt_brl(lot.get('lance_max_esticado'))}",
        f"📦 Taxa adm: {_fmt_brl(lot.get('taxa_adm'))} • Guincho: {_fmt_brl(lot.get('frete'))} • Doc: {_fmt_brl(lot.get('doc_debitos'))} • Rev: {_fmt_brl(lot.get('reserva_revisao'))}",
        fipe_line,
    ]

    if lot.get("tem_camera_re"):
        lines.append("📸 <b>Bônus:</b> menciona câmera de ré / multimídia!")

    flags = lot.get("red_flags") or []
    if flags:
        lines.append("")
        lines.append("⚠️ <b>Alertas para conferir no edital:</b>")
        for f in flags[:4]:
            lines.append(f"• {html.escape(str(f))}")

    obs = str(lot.get("observacoes") or "").strip()
    if obs:
        lines.append(f"\n📝 <i>{html.escape(obs[:260])}</i>")

    return "\n".join(lines)


class TelegramNotifier:
    def __init__(self, token: str | None = None, chat_id: str | None = None) -> None:
        self.token = (token if token is not None else os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
        self.chat_id = (chat_id if chat_id is not None else os.getenv("TELEGRAM_CHAT_ID", "")).strip()

    @property
    def configured(self) -> bool:
        return bool(self.token and self.chat_id)

    def _call(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def send_text(self, text: str, url_button: tuple[str, str] | None = None, chat_id: str | None = None) -> bool:
        target = chat_id or self.chat_id
        if not self.token or not target:
            return False
        payload: dict[str, Any] = {
            "chat_id": target,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
        if url_button and url_button[1]:
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": url_button[0], "url": url_button[1]}]]
            }
        self._call("sendMessage", payload)
        return True

    def send_lot_alert(self, lot: dict[str, Any], dry_run: bool = False, site_url: str = "") -> bool:
        text = format_lot_alert(lot)
        lot_url = str(lot.get("url") or "")
        if dry_run or not self.configured:
            print("\n" + "=" * 60)
            print("[PREVIEW TELEGRAM ALERT]")
            print(text)
            print(f"LINK: {lot_url}")
            print("=" * 60)
            return False

        buttons = []
        if lot_url:
            buttons.append([{"text": "🔎 Abrir lote oficial", "url": lot_url}])
        if site_url:
            buttons.append([{"text": "📱 Ver painel completo", "url": site_url}])

        thumb = str(lot.get("thumbnail_url") or "")
        if thumb.startswith("https://"):
            try:
                payload: dict[str, Any] = {
                    "chat_id": self.chat_id,
                    "photo": thumb,
                    "caption": text[:1020],
                    "parse_mode": "HTML",
                }
                if buttons:
                    payload["reply_markup"] = {"inline_keyboard": buttons}
                self._call("sendPhoto", payload)
                return True
            except (urllib.error.URLError, Exception):
                pass  # fallback to sendMessage

        payload_msg: dict[str, Any] = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
        if buttons:
            payload_msg["reply_markup"] = {"inline_keyboard": buttons}
        self._call("sendMessage", payload_msg)
        return True
