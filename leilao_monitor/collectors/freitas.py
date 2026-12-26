from __future__ import annotations

import html as htmllib
import re
from typing import Callable

from ..geo import estimate_distance_from_guaianases, estimate_towing_cost
from .base import RawScrapedLot, detect_automatic, parse_brl, polite_get, strip_accents

BASE_URL = "https://www.freitasleiloeiro.com.br"


def _parse_year(desc: str) -> int:
    # Ex: "10/11", "15/16", "2010/2011"
    m = re.search(r"\b(\d{2}|\d{4})/(\d{2}|\d{4})\b", desc)
    if not m:
        return 0
    y2 = int(m.group(2))
    if y2 < 100:
        return 2000 + y2 if y2 <= 35 else 1900 + y2
    return y2


def _parse_brand_model(desc: str) -> tuple[str, str, str]:
    head = desc.split(",")[0].strip()
    head = re.sub(r"^(?:I|IMP)\s*/\s*", "", head, flags=re.I)
    if "/" in head:
        marca, rest = head.split("/", 1)
    else:
        parts = head.split(" ", 1)
        marca = parts[0]
        rest = parts[1] if len(parts) > 1 else ""
    rest_clean = rest.strip()
    rparts = rest_clean.split()
    modelo = rparts[0] if rparts else rest_clean
    versao = " ".join(rparts[1:]) if len(rparts) > 1 else rest_clean
    return marca.strip().title(), modelo.strip().title(), versao.strip()


def _parse_date_iso(date_str: str) -> str:
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", date_str or "")
    if not m:
        return ""
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"


def _map_origin(raw_orig: str) -> tuple[str, str]:
    s = strip_accents(raw_orig).lower()
    origem = "financeira"
    if "segur" in s:
        origem = "seguradora"
    elif "frota" in s or "empresa" in s or "locad" in s:
        origem = "frota"
    elif "detran" in s or "prefeit" in s or "orgao" in s:
        origem = "detran_conservado"

    monta = "sem_sinistro"
    if "grande monta" in s or "sucata" in s:
        monta = "grande_monta"
    elif "media monta" in s:
        monta = "media_monta"
    elif "pequena monta" in s:
        monta = "pequena_monta"
    elif "sinistro" in s:
        monta = "pequena_monta"
    return origem, monta


def _infer_patio(local_text: str) -> tuple[str, str, float]:
    s = strip_accents(local_text).lower()
    if "utinga" in s or "santo andre" in s:
        return "freitas_utinga", "Santo André - Utinga", estimate_distance_from_guaianases("santo andre")
    if "santa barbara" in s:
        return "freitas_sbo", "Santa Bárbara d'Oeste - SP", estimate_distance_from_guaianases("santa barbara d'oeste")
    if "guarulhos" in s:
        return "outro_sp", "Guarulhos - SP", estimate_distance_from_guaianases("guarulhos")
    if "sao paulo" in s:
        return "outro_sp", "São Paulo - SP", estimate_distance_from_guaianases("sao paulo")
    return "outro_sp", local_text[:60].strip() or "SP", 45.0


def fetch_detail_info(url: str) -> dict:
    raw = polite_get(url, accept="text/html", delay_s=0.35)
    text = re.sub(r"<script[^>]*>.*?</script>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.S | re.I)
    text = htmllib.unescape(re.sub(r"<[^>]+>", "\n", text))
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    joined = " | ".join(lines)
    low = strip_accents(joined).lower()

    taxa_op = None
    m_op = re.search(r"despesas?\s+operaciona(?:l|is)\s+no\s+valor\s+de\s*\|?\s*r\$\s*([\d\.,]+)", low)
    if m_op:
        taxa_op = parse_brl(m_op.group(1))

    taxa_log = 0.0
    m_log = re.search(r"despesas?\s+de\s+logistica\s+no\s+valor\s+de\s*\|?\s*r\$\s*([\d\.,]+)", low)
    if m_log:
        taxa_log = parse_brl(m_log.group(1))

    comissao_pct = 0.05
    m_com = re.search(r"(\d+(?:[.,]\d+)?)\s*%\s*\|?\s*referente\s+a\s+comissao", low)
    if m_com:
        comissao_pct = float(m_com.group(1).replace(",", ".")) / 100.0

    local = ""
    for i, l in enumerate(lines):
        if "visitacao/retirada" in strip_accents(l).lower() and i + 1 < len(lines):
            local = lines[i + 1]
            break

    # Resumo de observações reais
    obs_lines = [l for l in lines if any(k in strip_accents(l).lower() for k in ["ipva", "debitos", "sinistro", "monta", "enchente", "alagamento", "incendio", "remarcado", "airbag", "air bag", "sem chave", "nao liga", "motor", "camera", "multimidia", "estepe", "avaria"])]
    obs_clean = " / ".join(obs_lines)[:420]
    obs_low = strip_accents(obs_clean).lower()

    doc_debitos = 850.0
    m_deb = re.search(r"debitos?\s+ate\s+r\$\s*([\d\.,]+)", obs_low)
    if m_deb:
        doc_debitos = max(doc_debitos, parse_brl(m_deb.group(1)) + 550.0)

    monta_override = None
    if "grande monta" in low or "sucata" in low:
        monta_override = "grande_monta"
    elif "media monta" in low:
        monta_override = "media_monta"
    elif "pequena monta" in low:
        monta_override = "pequena_monta"

    has_airbag_issue = ("airbag" in obs_low or "air bag" in obs_low) and any(
        k in obs_low for k in ["estourado", "acionado", "deflagrado", "danificado", "avariado"]
    )
    has_fire_or_severe = any(
        k in obs_low for k in ["incendio", "queimado", "fogo", "motor desmontado", "faltando pecas"]
    )
    prazo_doc_dias = 30
    m_prazo = re.search(r"prazo\s+p/\s*entrega\s+da\s+documentacao\s+sera\s+de\s+(\d+)\s+dias", obs_low)
    if m_prazo:
        prazo_doc_dias = int(m_prazo.group(1))

    return {
        "taxa_adm": (taxa_op + taxa_log) if taxa_op is not None else None,
        "comissao_pct": comissao_pct,
        "local": local,
        "obs_resumo": obs_clean,
        "doc_debitos": doc_debitos,
        "prazo_doc_dias": prazo_doc_dias,
        "enchente": any(k in obs_low for k in ["enchente", "alagamento", "alagado", "inundacao"]) or has_fire_or_severe,
        "chassi_remarcado": "chassi remarcado" in obs_low or "remarcacao de chassi" in obs_low,
        "airbag_estourado": has_airbag_issue,
        "tem_chave": "sem chave" not in obs_low,
        "liga_anda": not any(k in obs_low for k in ["nao liga", "nao funciona", "sem motor", "motor travado", "motor desmontado"]),
        "tem_camera_re": any(k in obs_low for k in ["camera de re", "multimidia"]),
        "monta_override": monta_override,
    }


def collect_freitas_sp(
    max_pages: int = 5,
    max_bid_prefilter: float = 21000.0,
    fetch_details: bool = True,
    max_detail_fetches: int = 25,
    logger: Callable[[str], None] = print,
) -> list[RawScrapedLot]:
    """Coleta lotes públicos de carros de passeio em SP no Freitas Leiloeiro."""
    results: list[RawScrapedLot] = []
    seen_ids: set[str] = set()
    detail_count = 0

    for page in range(1, max_pages + 1):
        url = f"{BASE_URL}/Leiloes/PesquisarLotes?categoria=1&subTipoId=1&uf=SP&pageNumber={page}"
        try:
            raw = polite_get(url, accept="text/html", delay_s=0.35)
        except Exception as exc:
            logger(f"[Freitas] Erro na página {page}: {exc}")
            break

        cards = raw.split('<div class="cardlote">')[1:]
        if not cards:
            break

        new_on_page = 0
        for c in cards:
            m_href = re.search(r'href="(/Leiloes/LoteDetalhes\?leilaoId=(\d+)&loteNumero=(\d+))"', c)
            if not m_href:
                continue
            path, leilao_id, lote_num = m_href.group(1), m_href.group(2), m_href.group(3)
            ext_id = f"freitas:{leilao_id}:{lote_num}"
            if ext_id in seen_ids:
                continue
            seen_ids.add(ext_id)
            new_on_page += 1

            m_desc = re.search(r"cardLote-descVeic[^>]*>\s*<span>(.*?)</span>", c, flags=re.S)
            desc = htmllib.unescape(m_desc.group(1).strip()) if m_desc else ""
            if not desc:
                continue

            m_val = re.search(r"cardLote-vlr[^>]*>(.*?)</div>", c, flags=re.S)
            lance = parse_brl(m_val.group(1)) if m_val else 0.0
            if lance <= 0 or lance > max_bid_prefilter:
                continue

            m_orig = re.search(r"cardLote-details[^>]*>\s*<span[^>]*>(.*?)</span>", c, flags=re.S)
            orig_raw = htmllib.unescape(m_orig.group(1).strip()) if m_orig else ""
            origem, monta = _map_origin(orig_raw)
            if monta == "grande_monta":
                continue

            is_auto, cambio_tag = detect_automatic(desc)
            if not is_auto:
                continue

            m_img = re.search(r'<img[^>]+src="([^"]+)"[^>]*class="cardLote-img"', c)
            thumb = m_img.group(1).strip() if m_img else ""

            m_dt = re.search(r"cardLote-data[^>]*>(.*?)</div>", c, flags=re.S)
            data_iso = _parse_date_iso(m_dt.group(1) if m_dt else "")

            marca, modelo, versao = _parse_brand_model(desc)
            ano_mod = _parse_year(desc)
            full_url = f"{BASE_URL}{path}"

            taxa_adm = None
            comissao_pct = 0.05
            patio_id, city, dist_km = "freitas_utinga", "Santo André - Utinga", 28.0
            doc_debitos = 850.0
            enchente = chassi = airbag = False
            tem_chave = liga_anda = True
            tem_camera_re = False
            prazo_doc_dias = 30
            edital_resumo = orig_raw.replace("<br />", " / ")

            if fetch_details and detail_count < max_detail_fetches:
                try:
                    detail = fetch_detail_info(full_url)
                    detail_count += 1
                    taxa_adm = detail["taxa_adm"]
                    comissao_pct = detail["comissao_pct"]
                    patio_id, city, dist_km = _infer_patio(detail["local"])
                    doc_debitos = detail["doc_debitos"]
                    prazo_doc_dias = detail["prazo_doc_dias"]
                    enchente = detail["enchente"]
                    chassi = detail["chassi_remarcado"]
                    airbag = detail["airbag_estourado"]
                    tem_chave = detail["tem_chave"]
                    liga_anda = detail["liga_anda"]
                    tem_camera_re = detail["tem_camera_re"]
                    if detail["monta_override"]:
                        monta = detail["monta_override"]
                    if detail["obs_resumo"]:
                        edital_resumo = detail["obs_resumo"]
                except Exception as exc:
                    logger(f"[Freitas] Detalhe falhou ({ext_id}): {exc}")

            results.append(
                RawScrapedLot(
                    external_id=ext_id,
                    source="freitas",
                    leiloeiro="Freitas Leiloeiro",
                    patio_id=patio_id,
                    city=city,
                    distancia_km=dist_km,
                    url=full_url,
                    thumbnail_url=thumb,
                    titulo=f"{marca} {modelo} {versao} {ano_mod}".strip(),
                    marca=marca,
                    modelo=modelo,
                    versao=versao,
                    ano_mod=ano_mod,
                    km=None,
                    cambio_desc=cambio_tag,
                    is_automatic=is_auto,
                    origem=origem,
                    monta=monta,
                    lance_atual=lance,
                    taxa_adm=taxa_adm,
                    comissao_pct=comissao_pct,
                    frete=estimate_towing_cost(dist_km),
                    doc_debitos=doc_debitos,
                    prazo_doc_dias=prazo_doc_dias,
                    data_leilao=data_iso,
                    tem_chave=tem_chave,
                    liga_anda=liga_anda,
                    tem_camera_re=tem_camera_re,
                    enchente=enchente,
                    chassi_remarcado=chassi,
                    airbag_estourado=airbag,
                    edital_resumo=edital_resumo,
                )
            )

        if new_on_page == 0:
            break

    logger(f"[Freitas] {len(results)} lote(s) automático(s)/candidato(s) em SP coletado(s).")
    return results
