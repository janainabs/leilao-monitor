from __future__ import annotations

from typing import Callable

from .base import RawScrapedLot
from .freitas import collect_freitas_sp
from .superbid import collect_superbid_sp

ACTIVE_SOURCES = [
    {"id": "freitas", "name": "Freitas Leiloeiro (SP)", "mode": "HTML público + taxas exatas do edital", "status": "ativo"},
    {"id": "superbid", "name": "Superbid Marketplace (SP)", "mode": "API JSON pública + GPS", "status": "ativo"},
]

MANUAL_ONLY_SOURCES = [
    {"id": "copart", "name": "Copart (Itaquaquecetuba)", "reason": "Proteção anti-bot (Incapsula) — usar alerta oficial no site / colar link"},
    {"id": "sodre", "name": "Sodré Santoro (Guarulhos)", "reason": "HTTP 403 para clientes automatizados — usar alerta oficial / colar link"},
    {"id": "loop", "name": "Loop Leilões (Mogi/Imigrantes)", "reason": "HTTP 429 (rate-limit) — usar alerta oficial / colar link"},
    {"id": "milan", "name": "Milan Leilões (Raposo)", "reason": "HTTP 403 — usar alerta oficial / colar link"},
    {"id": "guariglia", "name": "Guariglia Leilões (Caçapava)", "reason": "HTTP 403 — usar alerta oficial / colar link"},
]


def collect_all_sp(
    max_bid_prefilter: float = 21000.0,
    max_dist_km: float = 95.0,
    logger: Callable[[str], None] = print,
) -> list[RawScrapedLot]:
    lots: list[RawScrapedLot] = []
    lots.extend(
        collect_freitas_sp(
            max_pages=6,
            max_bid_prefilter=max_bid_prefilter,
            fetch_details=True,
            max_detail_fetches=30,
            logger=logger,
        )
    )
    lots.extend(
        collect_superbid_sp(
            max_pages=4,
            page_size=50,
            max_bid_prefilter=max_bid_prefilter,
            max_dist_km=max_dist_km,
            logger=logger,
        )
    )
    return lots
