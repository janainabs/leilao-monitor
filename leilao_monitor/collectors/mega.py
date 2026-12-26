from __future__ import annotations

import html as htmllib
import re
from typing import Callable

from ..geo import estimate_distance_from_guaianases, estimate_towing_cost
from .base import RawScrapedLot, detect_automatic, is_junk_or_part, parse_brl, polite_get, strip_accents

BASE_URL = "https://www.megaleiloes.com.br/veiculos/carros/sp"


def _parse_year(title: str) -> int:
    m = re.search(r"\b(\d{4})\s*/\s*(\d{4})\b", title)
    if m:
        return int(m.group(2))
    m = re.search(r"\b(199\d|20[0-2]\d)\b", title)
    return int(m.group(1)) if m else 0


def _parse_brand_model(title: str) -> tuple[str, str, str]:
    clean = re.sub(r"^(?:carro|ve[ií]culo|autom[oó]vel)\s+", "", title.strip(), flags=re.I)
    clean = re.sub(r"^(?:I|IMP)\s*/\s*", "", clean, flags=re.I)
    clean = clean.split(" - ")[0].strip()
    clean = clean.replace(",", " ")
    parts = [p for p in clean.split() if p]
    marca = parts[0].title() if parts else ""
    modelo = parts[1].title() if len(parts) > 1 else ""
    versao = " ".join(parts[2:]) if len(parts) > 2 else ""
    return marca, modelo, versao


def collect_mega_sp(
    max_pages: int = 3,
    max_bid_prefilter: float = 22000.0,
    max_dist_km: float = 180.0,
    logger: Callable[[str], None] = print,
) -> list[RawScrapedLot]:
    """Coleta carros abertos em SP no Mega Leilões (fonte pública)."""
    results: list[RawScrapedLot] = []
    seen: set[str] = set()

    for page in range(1, max_pages + 1):
        url = f"{BASE_URL}?pagina={page}"
        try:
            raw = polite_get(url, accept="text/html", delay_s=0.35)
        except Exception as exc:
            logger(f"[Mega] Erro na página {page}: {exc}")
            break

        blocks = raw.split('data-key="')[1:]
        if not blocks:
            break

        for blk in blocks:
            m_id = re.match(r"(\d+)\"", blk)
            if not m_id:
                continue
            oid = m_id.group(1)
            if oid in seen:
                continue
            seen.add(oid)

            if "card open" not in blk[:180]:
                continue

            m_title = re.search(r'class="card-title"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', blk, flags=re.S)
            if not m_title:
                continue
            href = htmllib.unescape(m_title.group(1)).split("?")[0]
            title = htmllib.unescape(re.sub(r"<[^>]+>", "", m_title.group(2))).strip()
            if not title or is_junk_or_part(title):
                continue

            m_price = re.search(r'class="card-price"[^>]*>(.*?)</div>', blk, flags=re.S)
            lance = parse_brl(m_price.group(1)) if m_price else 0.0
            if lance < 2500 or lance > max_bid_prefilter:
                continue

            is_auto, cambio_tag = detect_automatic(title)
            if not is_auto:
                continue

            m_loc = re.search(r'class="card-locality"[^>]*>(.*?)</a>', blk, flags=re.S)
            city = htmllib.unescape(m_loc.group(1)).strip() if m_loc else "SP"
            dist_km = estimate_distance_from_guaianases(city)
            if dist_km > max_dist_km:
                continue

            m_bg = re.search(r'data-bg="([^"]+)"', blk)
            thumb = m_bg.group(1).strip() if m_bg else ""

            m_views = re.search(r"fa-eye[^>]*></i>\s*(\d+)", blk)
            m_bids = re.search(r"fa-legal[^>]*></i>\s*(\d+)", blk, flags=re.S)
            views = int(m_views.group(1)) if m_views else 0
            bids = int(m_bids.group(1)) if m_bids else 0

            marca, modelo, versao = _parse_brand_model(title)
            ano_mod = _parse_year(title)
            if ano_mod == 0 or ano_mod < 1998:
                continue

            results.append(
                RawScrapedLot(
                    external_id=f"mega:{oid}",
                    source="mega",
                    leiloeiro="Mega Leilões",
                    patio_id="outro_sp",
                    city=city,
                    distancia_km=dist_km,
                    url=href,
                    thumbnail_url=thumb,
                    titulo=title[:110],
                    marca=marca,
                    modelo=modelo,
                    versao=versao,
                    ano_mod=ano_mod,
                    km=None,
                    cambio_desc=cambio_tag,
                    is_automatic=is_auto,
                    origem="detran_conservado",
                    monta="sem_sinistro",
                    lance_atual=lance,
                    taxa_adm=None,
                    comissao_pct=0.05,
                    frete=estimate_towing_cost(dist_km),
                    doc_debitos=850.0,
                    prazo_doc_dias=30,
                    data_leilao="",
                    tem_chave=True,
                    liga_anda=True,
                    tem_camera_re=False,
                    enchente=False,
                    chassi_remarcado=False,
                    airbag_estourado=False,
                    edital_resumo=f"Mega Leilões (judicial/extrajudicial) • {views} visitas • {bids} lances. Confirmar edital, taxa adm e se possui chave.",
                    bids_count=bids,
                    views_count=views,
                )
            )

    logger(f"[Mega] {len(results)} lote(s) automático(s)/candidato(s) até {max_dist_km:.0f} km coletado(s).")
    return results
