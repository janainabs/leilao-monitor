from __future__ import annotations

import csv
from pathlib import Path

from .db import AuctionDB
from .models import LotInput


def _parse_bool(val: str | None) -> bool:
    if val is None:
        return False
    return val.strip().lower() in {"1", "true", "sim", "s", "yes", "y"}


def _parse_float(val: str | None, default: float | None = None) -> float | None:
    if val is None or not val.strip():
        return default
    return float(val.strip().replace(",", "."))


def import_lots_csv(
    csv_path: Path,
    db: AuctionDB,
    teto_padrao: float = 20000.0,
    teto_esticado: float = 22000.0,
) -> int:
    count = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not row.get("titulo"):
                continue
            lot = LotInput(
                titulo=row["titulo"].strip(),
                leiloeiro=row.get("leiloeiro", "Outra").strip(),
                patio_id=row.get("patio_id", "outro_sp").strip(),
                url=row.get("url", "").strip(),
                data_leilao=row.get("data_leilao", "").strip(),
                marca=row.get("marca", "").strip(),
                modelo=row.get("modelo", "").strip(),
                versao=row.get("versao", "").strip(),
                ano_mod=int(row.get("ano_mod", 0) or 0),
                km=int(row["km"]) if row.get("km", "").strip() else None,
                cambio_desc=row.get("cambio_desc", "").strip(),
                origem=row.get("origem", "financeira").strip(),
                monta=row.get("monta", "sem_sinistro").strip(),
                fipe=float(_parse_float(row.get("fipe"), 0.0) or 0.0),
                lance_atual=float(_parse_float(row.get("lance_atual"), 0.0) or 0.0),
                taxa_adm=_parse_float(row.get("taxa_adm"), None),
                frete=_parse_float(row.get("frete"), None),
                doc_debitos=float(_parse_float(row.get("doc_debitos"), 850.0) or 850.0),
                reserva_revisao=float(_parse_float(row.get("reserva_revisao"), 2200.0) or 2200.0),
                prazo_doc_dias=int(row.get("prazo_doc_dias", 30) or 30),
                tem_chave=_parse_bool(row.get("tem_chave", "true")),
                liga_anda=_parse_bool(row.get("liga_anda", "true")),
                tem_camera_re=_parse_bool(row.get("tem_camera_re", "false")),
                enchente=_parse_bool(row.get("enchente", "false")),
                chassi_remarcado=_parse_bool(row.get("chassi_remarcado", "false")),
                airbag_estourado=_parse_bool(row.get("airbag_estourado", "false")),
                observacoes=row.get("observacoes", "").strip(),
            )
            db.add_lot(lot, teto_padrao=teto_padrao, teto_esticado=teto_esticado)
            count += 1
    return count
