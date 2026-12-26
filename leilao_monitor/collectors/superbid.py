from __future__ import annotations

import json
import re
import urllib.parse
from typing import Callable

from ..geo import estimate_distance_from_guaianases, estimate_towing_cost
from .base import (
    RawScrapedLot,
    detect_automatic,
    has_airbag_damage,
    has_severe_damage,
    is_junk_or_part,
    polite_get,
    strip_accents,
    strip_html,
)

SUPERBID_API = "https://offer-query.superbid.net/offers/"


def _parse_year(text: str) -> int:
    m = re.search(r"modelo\s*(\d{4})", text, flags=re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{4})\s*/\s*(\d{4})\b", text)
    if m:
        return int(m.group(2))
    m = re.search(r"\b(\d{2})\s*/\s*(\d{2})\b", text)
    if m:
        y2 = int(m.group(2))
        return 2000 + y2 if y2 <= 35 else 1900 + y2
    m = re.search(r"\b(199\d|20[0-2]\d)\b", text)
    return int(m.group(1)) if m else 0


def _parse_km(text: str) -> int | None:
    m = re.search(r"([\d\.]+)\s*km\b", text, flags=re.I)
    if not m:
        return None
    try:
        v = int(m.group(1).replace(".", ""))
        return v if 1000 <= v <= 900000 else None
    except ValueError:
        return None


def _clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", strip_html((s or "").replace("¿", " "))).strip()


def _parse_brand_model(brand_raw: str, model_raw: str, short_desc: str) -> tuple[str, str]:
    brand = re.sub(r"^(?:I|IMP)\s*/\s*", "", brand_raw or "", flags=re.I).strip()
    model = (model_raw or "").strip()
    if not brand:
        desc = re.sub(r"^(?:leil[aã]o\s+de\s+)?(?:I|IMP)\s*/\s*", "", short_desc or "", flags=re.I).strip()
        desc = re.sub(r"^leil[aã]o\s+de\s+", "", desc, flags=re.I).strip()
        if "/" in desc:
            b, rest = desc.split("/", 1)
            brand = b.strip()
            model = rest.strip().split()[0] if rest.strip() else ""
        else:
            parts = desc.split()
            brand = parts[0] if parts else ""
            model = parts[1] if len(parts) > 1 else ""
    if not model and short_desc:
        desc = re.sub(r"^(?:I|IMP)\s*/\s*", "", short_desc, flags=re.I).strip()
        parts = desc.replace("/", " ").split()
        if len(parts) > 1:
            model = parts[1]
    return brand.title(), model.title()


def _parse_flags(full_text: str, is_judicial: bool) -> dict:
    low = strip_accents(full_text).lower()
    origem = "frota"
    if any(k in low for k in ["recuperado", "financiamento", "banco", "santander", "bradesco", "itau", "pan", "bmg", "aymore"]):
        origem = "financeira"
    elif any(k in low for k in ["seguradora", "porto seguro", "azul", "tokio", "liberty", "mapfre", "bradesco seguros"]):
        origem = "seguradora"
    elif any(k in low for k in ["prefeitura", "detran", "camara", "policia", "estado de sao paulo", "inservivel"]) or is_judicial:
        origem = "detran_conservado"

    monta = "sem_sinistro"
    if "grande monta" in low or "sucata" in low:
        monta = "grande_monta"
    elif "media monta" in low:
        monta = "media_monta"
    elif "pequena monta" in low or "sinistrad" in low:
        monta = "pequena_monta"

    return {
        "origem": origem,
        "monta": monta,
        "enchente": has_severe_damage(low),
        "chassi_remarcado": "chassi remarcado" in low or "remarcacao de chassi" in low,
        "airbag_estourado": has_airbag_damage(low),
        "tem_chave": "sem chave" not in low,
        "liga_anda": not any(k in low for k in ["nao liga", "nao funciona", "sem motor", "motor travado", "motor desmontado"]),
        "tem_camera_re": any(k in low for k in ["camera de re", "multimidia"]),
    }


def collect_superbid_sp(
    max_pages: int = 10,
    page_size: int = 50,
    max_bid_prefilter: float = 22000.0,
    max_dist_km: float = 180.0,
    logger: Callable[[str], None] = print,
) -> list[RawScrapedLot]:
    """Coleta TODAS as ofertas abertas de carros em SP via API JSON pública do Superbid (portais 2 e 15)."""
    results: list[RawScrapedLot] = []
    seen: set[str] = set()

    for page in range(1, max_pages + 1):
        params = {
            "portalId": "[2,15]",
            "requestOrigin": "marketplace",
            "locale": "pt_BR",
            "timeZoneId": "America/Sao_Paulo",
            "pageSize": str(page_size),
            "pageNumber": str(page),
            "searchType": "opened",
            "orderBy": "price:asc",
            "filter": "product.subCategory.category.description:carros;product.location.state:São Paulo",
        }
        url = f"{SUPERBID_API}?{urllib.parse.urlencode(params)}"
        try:
            raw = polite_get(url, accept="application/json", delay_s=0.3)
            data = json.loads(raw)
        except Exception as exc:
            logger(f"[Superbid] Erro na página {page}: {exc}")
            break

        offers = data.get("offers") or []
        if not offers:
            break

        min_price_page = min(float(o.get("price") or 0) for o in offers)
        for o in offers:
            oid = str(o.get("id") or "")
            if not oid or oid in seen:
                continue
            seen.add(oid)

            price = float(o.get("price") or 0)
            if price < 2500 or price > max_bid_prefilter:
                continue

            prod = o.get("product") or {}
            short_desc = _clean_text(prod.get("shortDesc") or o.get("offerDescription") or "")
            if not short_desc or is_junk_or_part(short_desc):
                continue

            detail_desc = _clean_text(prod.get("detailedDescription") or "")
            full_text = f"{short_desc} {detail_desc}"

            is_auto, cambio_tag = detect_automatic(short_desc)
            if not is_auto:
                continue

            loc = prod.get("location") or {}
            city = _clean_text(loc.get("city") or "SP")
            geo = loc.get("locationGeo") or {}
            lat = geo.get("lat")
            lon = geo.get("lon")
            dist_km = estimate_distance_from_guaianases(city, lat=lat, lon=lon)
            if dist_km > max_dist_km:
                continue

            brand, model = _parse_brand_model(
                (prod.get("brand") or {}).get("name") or "",
                (prod.get("model") or {}).get("name") or "",
                short_desc,
            )
            ano_mod = _parse_year(full_text)
            if ano_mod == 0 or ano_mod < 1998:
                continue

            flags = _parse_flags(full_text, bool(prod.get("judicial")))
            if flags["monta"] == "grande_monta":
                continue

            store_name = _clean_text((o.get("store") or {}).get("name") or "Superbid")
            end_date = str(o.get("endDate") or "")[:19]

            low_det = strip_accents(detail_desc).lower()
            taxa_adm = None
            m_passeio = re.search(r"veiculos\s+de\s+passeio:\s*r\$\s*([\d\.,]+)", low_det)
            m_log = re.search(r"logistica:\s*r\$\s*([\d\.,]+)", low_det)
            if m_passeio:
                t_p = float(m_passeio.group(1).replace(".", "").replace(",", "."))
                t_l = float(m_log.group(1).replace(".", "").replace(",", ".")) if m_log else 0.0
                taxa_adm = t_p + t_l

            prazo_doc_dias = 30
            m_pr = re.search(r"entregue\s+em\s+ate\s+(\d+)\s+dias", low_det)
            if m_pr:
                prazo_doc_dias = int(m_pr.group(1))

            if "IPVA 2026 PAGO" in detail_desc.upper():
                edital = f"IPVA 2026 PAGO • {detail_desc[:260]}"
            else:
                edital = detail_desc[:320] or short_desc[:220]

            results.append(
                RawScrapedLot(
                    external_id=f"superbid:{oid}",
                    source="superbid",
                    leiloeiro=f"Superbid / {store_name}" if store_name != "Superbid" else "Superbid",
                    patio_id="outro_sp",
                    city=city,
                    distancia_km=dist_km,
                    url=f"https://www.superbid.net/oferta/{oid}",
                    thumbnail_url=str(prod.get("thumbnailUrl") or ""),
                    titulo=short_desc[:110],
                    marca=brand,
                    modelo=model,
                    versao=short_desc[:90],
                    ano_mod=ano_mod,
                    km=_parse_km(full_text),
                    cambio_desc=cambio_tag,
                    is_automatic=is_auto,
                    origem=flags["origem"],
                    monta=flags["monta"],
                    lance_atual=price,
                    taxa_adm=taxa_adm,
                    comissao_pct=0.05,
                    frete=estimate_towing_cost(dist_km),
                    doc_debitos=850.0,
                    prazo_doc_dias=prazo_doc_dias,
                    data_leilao=end_date[:10],
                    tem_chave=flags["tem_chave"],
                    liga_anda=flags["liga_anda"],
                    tem_camera_re=flags["tem_camera_re"],
                    enchente=flags["enchente"],
                    chassi_remarcado=flags["chassi_remarcado"],
                    airbag_estourado=flags["airbag_estourado"],
                    edital_resumo=edital,
                    bids_count=int(o.get("totalBids") or 0),
                    views_count=int(o.get("visits") or 0),
                )
            )

        # Só para quando até o MENOR preço da página já passou do teto
        if min_price_page > max_bid_prefilter:
            break

    logger(f"[Superbid] {len(results)} lote(s) automático(s)/candidato(s) até {max_dist_km:.0f} km coletado(s).")
    return results
