from __future__ import annotations

import email
import imaplib
import os
import re
from typing import Callable


def read_auction_email_alerts(
    host: str | None = None,
    user: str | None = None,
    password: str | None = None,
    folder: str | None = None,
    limit: int = 15,
    logger: Callable[[str], None] = print,
) -> list[dict]:
    """
    Lê alertas OFICIAIS de e-mail que VOCÊ já recebe (Copart, Sodré, Loop, Milan)
    na sua própria caixa IMAP (ex.: marcador Gmail 'Leiloes-SP').
    Zero scraping ou contorno de anti-bot!
    """
    host = (host if host is not None else os.getenv("IMAP_HOST", "")).strip()
    user = (user if user is not None else os.getenv("IMAP_USER", "")).strip()
    password = (password if password is not None else os.getenv("IMAP_PASS", "")).strip()
    folder = (folder if folder is not None else os.getenv("IMAP_FOLDER", "INBOX")).strip()

    if not (host and user and password):
        return []

    found: list[dict] = []
    domains = ("copart.com.br", "sodresantoro.com.br", "loopleiloes.com.br", "milanleiloes.com.br", "guariglialeiloes.com.br")
    try:
        with imaplib.IMAP4_SSL(host) as mail:
            mail.login(user, password)
            status, _ = mail.select(folder, readonly=True)
            if status != "OK":
                logger(f"[IMAP] Pasta '{folder}' não encontrada.")
                return []
            _, data = mail.search(None, "UNSEEN")
            msg_ids = (data[0] or b"").split()[-limit:]
            for mid in msg_ids:
                _, raw_data = mail.fetch(mid, "(RFC822)")
                if not raw_data or not isinstance(raw_data[0], tuple):
                    continue
                msg = email.message_from_bytes(raw_data[0][1])
                sender = str(msg.get("From", ""))
                subject = str(msg.get("Subject", ""))
                body_parts: list[str] = []
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() in {"text/plain", "text/html"}:
                            payload = part.get_payload(decode=True)
                            if payload:
                                body_parts.append(payload.decode("utf-8", errors="replace"))
                else:
                    payload = msg.get_payload(decode=True)
                    if payload:
                        body_parts.append(payload.decode("utf-8", errors="replace"))
                body = "\n".join(body_parts)
                urls = sorted(
                    {
                        u.rstrip(".,);\">")
                        for u in re.findall(r"https?://[^\s\"'<>]+", body)
                        if any(d in u.lower() for d in domains)
                    }
                )
                if urls:
                    found.append({"from": sender, "subject": subject, "urls": urls[:5]})
    except Exception as exc:
        logger(f"[IMAP] Erro ao ler e-mails: {exc}")
    return found
