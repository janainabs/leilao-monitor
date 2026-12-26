from __future__ import annotations

import json
import os
import re
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

FIPE_BASE_URL = "https://fipe.parallelum.com.br/api/v2"
DEFAULT_CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "fipe_cache.json"

BRAND_ALIASES: dict[str, str] = {
    "vw": "VW - VolksWagen",
    "volkswagen": "VW - VolksWagen",
    "gm": "GM - Chevrolet",
    "chevrolet": "GM - Chevrolet",
    "citroen": "Citroën",
    "mb": "Mercedes-Benz",
    "mercedes": "Mercedes-Benz",
    "hyundai": "Hyundai",
    "kia": "Kia Motors",
    "kia motors": "Kia Motors",
    "nissan": "Nissan",
    "honda": "Honda",
    "toyota": "Toyota",
    "fiat": "Fiat",
    "ford": "Ford",
    "renault": "Renault",
    "peugeot": "Peugeot",
    "mitsubishi": "Mitsubishi",
    "jeep": "Jeep",
    "suzuki": "Suzuki",
    "subaru": "Subaru",
    "chery": "Caoa Chery",
    "caoa chery": "Caoa Chery",
    "jac": "JAC",
    "audi": "Audi",
    "bmw": "BMW",
    "volvo": "Volvo",
}


def _norm(text: str) -> str:
    s = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"([a-zA-Z])(\d)", r"\1 \2", s)
    s = re.sub(r"(\d)([a-zA-Z])", r"\1 \2", s)
    s = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", s)
    s = re.sub(r"[^a-z0-9.\s]+", " ", s.lower())
    return " ".join(s.split())


def _tokens(text: str) -> set[str]:
    stop = {"flex", "gasol", "alc", "gasolina", "alcool", "4p", "5p", "2p", "preta", "prata", "branca", "cinza", "vermelha", "azul", "aut", "at", "automatico", "automatica", "cvt", "mec", "manual"}
    return {t for t in _norm(text).split() if len(t) >= 2 and t not in stop}


class FipeClient:
    """Cliente com cache e matching fuzzy para a API FIPE v2 (Parallelum)."""

    def __init__(self, cache_path: Path = DEFAULT_CACHE_PATH, timeout: int = 12) -> None:
        self.cache_path = cache_path
        self.timeout = timeout
        self.token = os.getenv("FIPE_API_TOKEN", "").strip()
        self._cache: dict[str, Any] = self._load_cache()
        self._dirty = False

    def _load_cache(self) -> dict[str, Any]:
        if self.cache_path.exists():
            try:
                return json.loads(self.cache_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
        return {}

    def save_cache(self) -> None:
        if not self._dirty:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(self._cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._dirty = False

    def _get(self, path: str) -> Any:
        if path in self._cache:
            return self._cache[path]

        url = f"{FIPE_BASE_URL}{path}"
        headers = {"Accept": "application/json", "User-Agent": "leilao-monitor-sp/2.0"}
        if self.token:
            headers["X-Subscription-Token"] = self.token

        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Falha ao consultar API FIPE ({url}): {exc}") from exc

        self._cache[path] = data
        self._dirty = True
        return data

    def list_brands(self, vehicle_type: str = "cars") -> list[dict[str, Any]]:
        return self._get(f"/{vehicle_type}/brands")

    def list_models(self, brand_id: str, vehicle_type: str = "cars") -> list[dict[str, Any]]:
        return self._get(f"/{vehicle_type}/brands/{brand_id}/models")

    def list_years(self, brand_id: str, model_id: str, vehicle_type: str = "cars") -> list[dict[str, Any]]:
        return self._get(f"/{vehicle_type}/brands/{brand_id}/models/{model_id}/years")

    def get_price(self, brand_id: str, model_id: str, year_id: str, vehicle_type: str = "cars") -> dict[str, Any]:
        return self._get(f"/{vehicle_type}/brands/{brand_id}/models/{model_id}/years/{year_id}")

    @staticmethod
    def parse_brl_price(raw_price: str) -> float:
        cleaned = raw_price.replace("R$", "").replace(".", "").replace(",", ".").strip()
        return float(cleaned)

    def _find_brand_id(self, marca: str) -> str | None:
        key = _norm(marca)
        target = _norm(BRAND_ALIASES.get(key, marca))
        brands = self.list_brands()
        for b in brands:
            bn = _norm(b.get("name", ""))
            if bn == target or bn == key:
                return str(b["code"])
        for b in brands:
            bn = _norm(b.get("name", ""))
            if target and (target in bn or key in bn):
                return str(b["code"])
        return None

    def lookup_price(
        self,
        marca: str,
        modelo: str,
        versao: str,
        ano_mod: int,
        prefer_auto: bool = True,
    ) -> dict[str, Any] | None:
        """
        Tenta casar marca/modelo/versão/ano na FIPE v2.
        Retorna {"price": float, "name": str, "code": str, "ref_month": str} ou None.
        """
        if not marca or not modelo or not ano_mod:
            return None

        cache_key = f"lookup:{_norm(marca)}|{_norm(modelo)}|{_norm(versao)}|{ano_mod}|{int(prefer_auto)}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        try:
            brand_id = self._find_brand_id(marca)
            if not brand_id:
                self._cache[cache_key] = None
                self._dirty = True
                return None

            models = self.list_models(brand_id)
            modelo_norm = _norm(modelo)
            q_tokens = _tokens(f"{modelo} {versao}")
            want_auto = prefer_auto or any(k in _norm(versao) for k in ["aut", "cvt", "at", "tiptronic"])

            scored: list[tuple[float, dict[str, Any]]] = []
            for m in models:
                m_name = m.get("name", "")
                m_norm = _norm(m_name)
                m_tokens = _tokens(m_name)
                first_mod = modelo_norm.split()[0] if modelo_norm else ""
                if first_mod and first_mod not in m_norm:
                    continue

                score = 0.0
                if m_norm.startswith(modelo_norm):
                    score += 4.0
                overlap = len(q_tokens & m_tokens)
                score += overlap * 2.5
                # Preferir motorização exata (1.0, 1.4, 1.5, 1.6, 1.8, 2.0)
                for disp in re.findall(r"\b[12]\.\d\b", f"{modelo} {versao}"):
                    if disp in m_norm:
                        score += 3.0
                if want_auto and any(k in m_norm for k in [" aut", "cvt", "aut.", "at"]):
                    score += 2.2
                elif not want_auto and any(k in m_norm for k in [" aut", "cvt"]):
                    score -= 1.0
                # Desempate por menos ruído
                score -= len(m_tokens) * 0.1
                scored.append((score, m))

            if not scored:
                self._cache[cache_key] = None
                self._dirty = True
                return None

            scored.sort(key=lambda x: x[0], reverse=True)
            best_result: dict[str, Any] | None = None
            for _, cand in scored[:5]:
                years = self.list_years(brand_id, str(cand["code"]))
                matched_year = next(
                    (y for y in years if str(ano_mod) in str(y.get("name", ""))),
                    None,
                )
                if matched_year:
                    info = self.get_price(brand_id, str(cand["code"]), str(matched_year["code"]))
                    price = self.parse_brl_price(info.get("price", "0"))
                    best_result = {
                        "price": price,
                        "name": f"{info.get('brand', '')} {info.get('model', '')} ({info.get('modelYear', '')})".strip(),
                        "code": info.get("codeFipe", ""),
                        "ref_month": info.get("referenceMonth", ""),
                    }
                    break

            self._cache[cache_key] = best_result
            self._dirty = True
            return best_result
        except Exception:
            return None
