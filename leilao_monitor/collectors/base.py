from __future__ import annotations

import re
import time
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from typing import Any


def polite_get(url: str, accept: str = "text/html,application/json", timeout: int = 18, delay_s: float = 0.25) -> str:
    if delay_s > 0:
        time.sleep(delay_s)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; LeilaoMonitorSP/2.0; personal-research)",
            "Accept": accept,
            "Accept-Language": "pt-BR,pt;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")


def parse_brl(text: str) -> float:
    m = re.search(r"(\d{1,3}(?:\.\d{3})*(?:,\d{2})|\d+(?:[.,]\d{2}))", text or "")
    if not m:
        return 0.0
    val = m.group(1)
    if "," in val:
        val = val.replace(".", "").replace(",", ".")
    return float(val)


def strip_accents(text: str) -> str:
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")


def detect_automatic(text: str) -> tuple[bool, str]:
    """Detecta menção a câmbio automático/CVT/automatizado vs manual explícito."""
    s = " " + strip_accents(text).lower() + " "
    if any(k in s for k in ["dualogic", "i-motion", "imotion", "easytronic", "powershift", "power shift", "freechoice"]):
        return True, "automatizado_risco"
    if any(k in s for k in [" cvt ", "cvt,", " automatico", " automatica", " a/t ", " at ", " at,", " at.", "at4", "at5", "at6", " at ", "tiptronic", "al4", "at8", "dp0", " 16a ", " 18a ", " 20a ", " 1.4a", " 1.5a", " 1.6a", " 1.8a", " 2.0a", "xtronic", "step", "multi-drive", "multidrive", "dsg", "s-tronic"]):
        return True, "automatico"
    if any(k in s for k in [" 1.0m", " 1.6m", " manual", " mec ", " mec.", " m/t "]):
        return False, "manual"
    # Modelos frequentemente automáticos (vale verificar detalhe!)
    if any(k in s for k in ["corolla", "civic", "fit ", "city ", "sentra", "tiida", "cerato", "soul", "picanto", "elantra", "azera", "tucson", "ix35", "i30", "cr-v", "crv", "hr-v", "hrv", "rav4", "renegade", "compass", "kicks", "versa", "etios", "yaris", "c4 ", "308 ", "408 ", "2008 ", "3008 ", "fluence", "cruze", "spin", "tracker", "ecosport", "fusion", "jetta", "tiguan"]):
        return True, "possivel_automatico"
    return False, "indefinido"


@dataclass
class RawScrapedLot:
    external_id: str
    source: str
    leiloeiro: str
    patio_id: str
    city: str
    distancia_km: float
    url: str
    thumbnail_url: str
    titulo: str
    marca: str
    modelo: str
    versao: str
    ano_mod: int
    km: int | None
    cambio_desc: str
    is_automatic: bool
    origem: str  # financeira | frota | detran_conservado | seguradora
    monta: str   # sem_sinistro | pequena_monta | media_monta | grande_monta
    lance_atual: float
    taxa_adm: float | None
    comissao_pct: float
    frete: float | None
    doc_debitos: float
    prazo_doc_dias: int
    data_leilao: str
    tem_chave: bool
    liga_anda: bool
    tem_camera_re: bool
    enchente: bool
    chassi_remarcado: bool
    airbag_estourado: bool
    edital_resumo: str
    extra: dict[str, Any] = field(default_factory=dict)
