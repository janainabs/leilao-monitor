from __future__ import annotations

from typing import Callable

from .base import RawScrapedLot
from .freitas import collect_freitas_sp
from .mega import collect_mega_sp
from .superbid import collect_superbid_sp

ACTIVE_SOURCES = [
    {"id": "freitas", "name": "Freitas Leiloeiro (SP)", "mode": "HTML público + taxas exatas do edital", "status": "ativo"},
    {"id": "superbid", "name": "Superbid Marketplace (SP)", "mode": "API JSON pública (portais 2/15) + GPS", "status": "ativo"},
    {"id": "mega", "name": "Mega Leilões (SP)", "mode": "HTML público + visitas e nº de lances", "status": "ativo"},
]

MANUAL_ONLY_SOURCES = [
    {"id": "copart", "name": "Copart (Itaquaquecetuba)", "reason": "Anti-bot (Incapsula) — use alerta oficial por e-mail / IMAP ou calculadora"},
    {"id": "sodre", "name": "Sodré Santoro (Guarulhos)", "reason": "HTTP 403 — use alerta oficial por e-mail / IMAP ou calculadora"},
    {"id": "loop", "name": "Loop Leilões (Mogi/Imigrantes)", "reason": "HTTP 429 — use alerta oficial por e-mail / IMAP ou calculadora"},
    {"id": "milan", "name": "Milan Leilões (Raposo)", "reason": "HTTP 403 — use alerta oficial por e-mail / IMAP ou calculadora"},
    {"id": "guariglia", "name": "Guariglia Leilões (Caçapava)", "reason": "HTTP 403 — use alerta oficial por e-mail / IMAP ou calculadora"},
]


def collect_all_sp(
    max_bid_prefilter: float = 22000.0,
    max_dist_km: float = 180.0,
    logger: Callable[[str], None] = print,
) -> list[RawScrapedLot]:
    lots: list[RawScrapedLot] = []
    lots.extend(
        collect_freitas_sp(
            max_pages=6,
            max_bid_prefilter=max_bid_prefilter,
            fetch_details=True,
            max_detail_fetches=35,
            logger=logger,
        )
    )
    lots.extend(
        collect_superbid_sp(
            max_pages=10,
            page_size=50,
            max_bid_prefilter=max_bid_prefilter,
            max_dist_km=max_dist_km,
            logger=logger,
        )
    )
    lots.extend(
        collect_mega_sp(
            max_pages=3,
            max_bid_prefilter=max_bid_prefilter,
            max_dist_km=max_dist_km,
            logger=logger,
        )
    )
    return lots
