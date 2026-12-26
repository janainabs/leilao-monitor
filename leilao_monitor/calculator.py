from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import EvaluationResult, LotInput, YardConfig

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_TETO_PADRAO = 20000.0
DEFAULT_TETO_ESTICADO = 22000.0


def load_yards(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, YardConfig]:
    raw = json.loads((data_dir / "patios_sp.json").read_text(encoding="utf-8"))
    return {item["id"]: YardConfig(**item) for item in raw}


def load_cambio_rules(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    return json.loads((data_dir / "cambio_rules.json").read_text(encoding="utf-8"))


def classify_transmission(
    marca: str,
    modelo: str,
    versao: str,
    cambio_desc: str,
    rules: dict[str, Any],
) -> tuple[str, str]:
    haystack = f"{marca} {modelo} {versao} {cambio_desc}".lower()

    for kw in rules.get("blacklist_keywords", []):
        if kw in haystack:
            return "vermelho", f"Câmbio automatizado problemático detectado ({kw})"

    for item in rules.get("reliable_models", []):
        for kw in item.get("keywords", []):
            if kw in haystack:
                return item["tier"], f"{item['modelo']} ({item['cambio']}): {item['nota']}"

    for kw in rules.get("caution_keywords", []):
        if kw in haystack:
            return "amarelo", f"Atenção mecânica/câmbio ({kw}) — exigir vistoria e desconto maior"

    return "desconhecido", "Modelo fora da tabela prévia — checar tipo de câmbio antes do lance"


def get_recommended_discount_pct(origem: str, monta: str, rules: dict[str, Any]) -> float:
    thresholds = rules.get("fipe_discount_thresholds", {})
    if monta == "media_monta":
        return float(thresholds.get("media_monta", 0.45)) * 100.0
    if monta == "pequena_monta":
        return float(thresholds.get("pequena_monta", 0.35)) * 100.0
    return float(thresholds.get(origem, 0.30)) * 100.0


def evaluate_lot(
    lot: LotInput,
    yards: dict[str, YardConfig] | None = None,
    rules: dict[str, Any] | None = None,
    teto_padrao: float = DEFAULT_TETO_PADRAO,
    teto_esticado: float = DEFAULT_TETO_ESTICADO,
    distancia_km_override: float | None = None,
) -> EvaluationResult:
    yards = yards if yards is not None else load_yards()
    rules = rules if rules is not None else load_cambio_rules()

    yard = yards.get(lot.patio_id) or yards.get("outro_sp")
    distancia_km = distancia_km_override if distancia_km_override is not None else (yard.distancia_km_est if yard else 35.0)
    taxa_adm = lot.taxa_adm if lot.taxa_adm is not None else (yard.taxa_adm_padrao if yard else 1600.0)
    frete = lot.frete if lot.frete is not None else (yard.frete_estimado if yard else 550.0)
    comissao_pct = lot.comissao_pct if lot.comissao_pct is not None else (yard.comissao_pct if yard else 0.05)

    custo_comissao = round(lot.lance_atual * comissao_pct, 2)
    custo_fixo_extra = round(taxa_adm + frete + lot.doc_debitos + lot.reserva_revisao, 2)
    custo_total_atual = round(lot.lance_atual + custo_comissao + custo_fixo_extra, 2)

    lance_max_teto = round(max(0.0, (teto_padrao - custo_fixo_extra) / (1.0 + comissao_pct)), 2)
    lance_max_esticado = round(max(0.0, (teto_esticado - custo_fixo_extra) / (1.0 + comissao_pct)), 2)
    margem_lance_ate_teto = round(lance_max_teto - lot.lance_atual, 2)

    if lot.fipe > 0:
        desconto_fipe_pct = round(((lot.fipe - custo_total_atual) / lot.fipe) * 100.0, 1)
    else:
        desconto_fipe_pct = 0.0

    desconto_min_pct = round(get_recommended_discount_pct(lot.origem, lot.monta, rules), 1)
    cambio_tier, cambio_motivo = classify_transmission(
        lot.marca, lot.modelo, lot.versao, lot.cambio_desc, rules
    )

    red_flags: list[str] = []
    bonus_notes: list[str] = []

    # Hard risk checks
    hard_reject = False
    if lot.enchente:
        red_flags.append("Enchente/incêndio ou dano grave (ex.: motor desmontado/peças faltando)")
        hard_reject = True
    if lot.chassi_remarcado:
        red_flags.append("Chassi remarcado (deságio pesado e dificuldade de seguro/revenda)")
        hard_reject = True
    if lot.airbag_estourado:
        red_flags.append("Airbag estourado (custo alto de reparo e dano estrutural provável)")
        hard_reject = True
    if lot.monta == "grande_monta":
        red_flags.append("Grande monta / sucata (incompatível com carro pronto para uso)")
        hard_reject = True
    if lot.monta == "media_monta":
        red_flags.append("Média monta (consta sinistro no documento e maior risco estrutural)")
    if cambio_tier == "vermelho":
        red_flags.append(cambio_motivo)
        hard_reject = True
    elif cambio_tier == "amarelo":
        red_flags.append("Câmbio/modelo de atenção — orçamento de manutenção pode subir")

    if not lot.tem_chave:
        red_flags.append("Sem chave (custo extra de chaveiro + risco de não conseguir testar)")
    if not lot.liga_anda:
        red_flags.append("Não liga/não anda (risco elevado em motor/câmbio automático)")
    if lot.prazo_doc_dias > 45:
        red_flags.append(f"Prazo de documento longo ({lot.prazo_doc_dias} dias)")
    if custo_total_atual > teto_esticado:
        red_flags.append(f"Acima do teto esticado (R$ {custo_total_atual:,.0f} > R$ {teto_esticado:,.0f})")
    elif custo_total_atual > teto_padrao:
        red_flags.append(f"Acima do teto de R$ {teto_padrao:,.0f} (entra na margem esticada)")

    # Score (0-100)
    score = 0.0

    # 1. Desconto líquido vs FIPE (35 pts)
    if lot.fipe > 0:
        ratio = desconto_fipe_pct / max(desconto_min_pct, 1.0)
        if ratio >= 1.35:
            score += 35
        elif ratio >= 1.0:
            score += 27 + (ratio - 1.0) / 0.35 * 8
        elif ratio >= 0.7:
            score += 12 + (ratio - 0.7) / 0.3 * 15
        elif ratio > 0:
            score += ratio / 0.7 * 12
    else:
        red_flags.append("FIPE não casada automaticamente — conferir valor de mercado manualmente")
        score += 10

    # 2. Origem & Monta (25 pts)
    if lot.monta == "sem_sinistro":
        if lot.origem == "financeira":
            score += 25
        elif lot.origem == "frota":
            score += 21
        elif lot.origem == "detran_conservado":
            score += 17
        else:
            score += 19
    elif lot.monta == "pequena_monta":
        score += 14
    elif lot.monta == "media_monta":
        score += 5

    # 3. Confiabilidade de câmbio (20 pts)
    if cambio_tier == "verde":
        score += 20
    elif cambio_tier == "desconhecido":
        score += 10
    elif cambio_tier == "amarelo":
        score += 6

    # 4. Estado operacional informado (10 pts)
    if lot.tem_chave:
        score += 4
    if lot.liga_anda:
        score += 6

    # 5. Proximidade de Guaianases (10 pts)
    if distancia_km <= 20:
        score += 10
    elif distancia_km <= 32:
        score += 8
    elif distancia_km <= 50:
        score += 5
    elif distancia_km <= 90:
        score += 2

    # Bônus câmera de ré / multimídia (+5, capped at 100)
    if lot.tem_camera_re:
        score += 5
        bonus_notes.append("Já possui câmera de ré / multimídia (+5 pts; economia ~R$ 350–600)")

    # Penalidade leve se estourar teto padrão
    if teto_padrao < custo_total_atual <= teto_esticado:
        score -= 4
    elif custo_total_atual > teto_esticado:
        score -= 22

    # Hard reject cap
    if hard_reject:
        score = min(score, 28)

    final_score = int(round(max(0.0, min(100.0, score))))

    # Veredicto
    if hard_reject or custo_total_atual > teto_esticado or lot.monta == "media_monta":
        veredicto = "DESCARTAR"
    elif lot.fipe <= 0:
        veredicto = "CAUTELA"
    elif teto_padrao < custo_total_atual <= teto_esticado:
        if final_score >= 70 and desconto_fipe_pct >= desconto_min_pct:
            veredicto = "ESTICAR SE IMPECAVEL"
        else:
            veredicto = "CAUTELA"
    elif final_score >= 72 and desconto_fipe_pct >= desconto_min_pct:
        veredicto = "VISITAR / CANDIDATO"
    else:
        veredicto = "CAUTELA"

    return EvaluationResult(
        custo_comissao=custo_comissao,
        custo_taxa_adm=round(taxa_adm, 2),
        custo_frete=round(frete, 2),
        custo_doc=round(lot.doc_debitos, 2),
        custo_revisao=round(lot.reserva_revisao, 2),
        custo_fixo_extra=custo_fixo_extra,
        custo_total_atual=custo_total_atual,
        lance_max_teto=lance_max_teto,
        lance_max_esticado=lance_max_esticado,
        margem_lance_ate_teto=margem_lance_ate_teto,
        desconto_fipe_pct=desconto_fipe_pct,
        desconto_minimo_recomendado_pct=desconto_min_pct,
        cambio_tier=cambio_tier,
        cambio_motivo=cambio_motivo,
        distancia_km=distancia_km,
        score=final_score,
        veredicto=veredicto,
        red_flags=red_flags,
        bonus_notes=bonus_notes,
    )
