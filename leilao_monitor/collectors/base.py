from __future__ import annotations

import html as htmllib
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
            "User-Agent": "Mozilla/5.0 (compatible; LeilaoMonitorSP/2.2; personal-research)",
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


def strip_html(text: str) -> str:
    t = re.sub(r"<script[^>]*>.*?</script>", " ", text or "", flags=re.S | re.I)
    t = re.sub(r"<style[^>]*>.*?</style>", " ", t, flags=re.S | re.I)
    t = htmllib.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t).strip()


def has_airbag_damage(text: str) -> bool:
    """Exige proximidade real entre 'airbag' e dano e ignora disclaimers genéricos ('podendo apresentar...')."""
    s = strip_accents(text).lower()
    # Remove cláusulas genéricas de edital ("podendo apresentar ..., airbags acionados ou ausentes, ...")
    s = re.sub(r"podendo\s+apresentar.{0,320}?(?:historico|utilizacao|bem|leilao|\.)", " ", s)
    s = re.sub(r"sem\s+garantia.{0,220}?\.", " ", s)
    return bool(
        re.search(
            r"air\s*bags?\s+(?:\w+\s+){0,4}(?:estourad|acionad|deflagrad|danificad|avariad|faltand|ausent|abert)",
            s,
        )
        or re.search(
            r"(?:estourad|acionad|deflagrad|faltand|ausent)\s+(?:\w+\s+){0,2}air\s*bags?",
            s,
        )
        or re.search(r"sistema\s+de\s+air\s*bags?\s+(?:avariad|danificad|com\s+defeito)", s)
    )


def has_severe_damage(text: str) -> bool:
    s = strip_accents(text).lower()
    s = re.sub(r"podendo\s+apresentar.{0,320}?(?:historico|utilizacao|bem|leilao|\.)", " ", s)
    return any(
        k in s
        for k in [
            "enchente", "alagamento", "alagado", "inundacao",
            "principio de incendio", "incendio", "queimado",
            "motor desmontado", "faltando pecas",
        ]
    )


def is_junk_or_part(text: str) -> bool:
    s = strip_accents(text).lower()
    junk = [
        "teste ", "alteracao em massa", "sucata", "carburador", "pecas/restauracao",
        "kit ", "caixa de cambio", "cambio automatico ", "motor parcial",
        "empilhadeira", "caminhao", "onibus", "micro-onibus", "carreta",
        "reboque", "direitos sobre", "fracao ideal", "kombi", "furgao",
    ]
    return any(k in s for k in junk)


def detect_automatic(title_text: str) -> tuple[bool, str]:
    """Detecta câmbio automático usando word-boundaries ESTRITAMENTE no título do veículo."""
    s = strip_accents(title_text).lower()
    if re.search(r"\b(dualogic|i-?motion|easytronic|powershift|power\s+shift|freechoice|easy-?r)\b", s):
        return True, "automatizado_risco"
    if re.search(r"\b(cvt|automatico|automatica|a/t|at|at4|at5|at6|tiptronic|al4|at8|dp0|16a|18a|20a|xtronic|multidrive|dsg|s-tronic)\b", s):
        return True, "automatico"
    if re.search(r"\b(1\.0m|1\.6m|10m|manual|mec|mt|m/t|10mt|14mt|16mt)\b", s):
        return False, "manual"
    # Modelos com forte oferta automática (sem usar números de ano como 2008!)
    if re.search(
        r"\b(corolla|civic|fit|city|sentra|tiida|livina|cerato|soul|picanto|elantra|azera|tucson|ix35|i30|cr-v|crv|hr-v|hrv|rav4|renegade|compass|kicks|etios|yaris|c4|fluence|cruze|spin|tracker|ecosport|fusion|jetta|tiguan|hb20s?|pajero)\b"
        r"|peugeot\s+(?:307|308|408|2008|3008)",
        s,
    ):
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
    origem: str
    monta: str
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
    bids_count: int = 0
    views_count: int = 0
    extra: dict[str, Any] = field(default_factory=dict)
