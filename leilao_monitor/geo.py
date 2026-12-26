from __future__ import annotations

import math

# Centro aproximado de Guaianases, Zona Leste - São Paulo/SP
GUAIANASES_LAT = -23.5419
GUAIANASES_LON = -46.4158

# Distâncias rodoviárias aproximadas (km) saindo de Guaianases para fallback quando não há GPS
SP_CITY_DIST_KM: dict[str, float] = {
    "itaquaquecetuba": 14.0,
    "ferraz de vasconcelos": 8.0,
    "poa": 11.0,
    "suzano": 17.0,
    "mogi das cruzes": 26.0,
    "aruja": 22.0,
    "guarulhos": 26.0,
    "maua": 24.0,
    "santo andre": 28.0,
    "sao caetano do sul": 28.0,
    "sao bernardo do campo": 34.0,
    "diadema": 36.0,
    "sao paulo": 30.0,
    "osasco": 44.0,
    "barueri": 52.0,
    "carapicuiba": 47.0,
    "taboao da serra": 44.0,
    "embu das artes": 50.0,
    "cotia": 58.0,
    "caieiras": 48.0,
    "franco da rocha": 54.0,
    "mairipora": 44.0,
    "sao jose dos campos": 82.0,
    "jacarei": 70.0,
    "cacapava": 102.0,
    "taubate": 118.0,
    "jundiai": 80.0,
    "campinas": 118.0,
    "sorocaba": 115.0,
    "santa barbara d'oeste": 165.0,
    "americana": 152.0,
    "piracicaba": 182.0,
    "ribeirao preto": 335.0,
    "santos": 78.0,
    "sao vicente": 80.0,
    "praia grande": 86.0,
    "guaruja": 88.0,
    "limeira": 172.0,
    "araraquara": 292.0,
    "bauru": 348.0,
    "barretos": 440.0,
    "tupa": 545.0,
    "pirapozinho": 570.0,
}


def _norm_city(name: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii")
    s = s.lower().replace("- sp", "").replace("/sp", "").replace("sp", "").strip(" -/,.")
    return " ".join(s.split())


def haversine_road_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância em linha reta × 1.32 para aproximar rota rodoviária em SP."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    straight = 2 * r * math.asin(math.sqrt(a))
    return round(straight * 1.32, 1)


def estimate_distance_from_guaianases(
    city: str = "",
    lat: float | None = None,
    lon: float | None = None,
    default_km: float = 45.0,
) -> float:
    city_key = _norm_city(city)
    if city_key in SP_CITY_DIST_KM and (lat is None or lon is None):
        return SP_CITY_DIST_KM[city_key]
    if lat is not None and lon is not None:
        return haversine_road_km(GUAIANASES_LAT, GUAIANASES_LON, lat, lon)
    for k, v in SP_CITY_DIST_KM.items():
        if k in city_key:
            return v
    return default_km


def estimate_towing_cost(distance_km: float) -> float:
    """Estimativa conservadora de guincho particular em SP saindo de Guaianases."""
    if distance_km <= 15:
        return 320.0
    if distance_km <= 30:
        return round(320.0 + (distance_km - 15) * 10.0, 0)
    if distance_km <= 60:
        return round(470.0 + (distance_km - 30) * 9.0, 0)
    return round(740.0 + (distance_km - 60) * 7.5, 0)
