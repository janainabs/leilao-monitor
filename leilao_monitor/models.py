from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class YardConfig:
    id: str
    leiloeiro: str
    patio: str
    endereco: str
    zona: str
    distancia_km_est: float
    tempo_min_est: int
    frete_estimado: float
    taxa_adm_padrao: float
    comissao_pct: float = 0.05
    nota_taxas: str = ""
    url_oficial: str = ""


@dataclass
class LotInput:
    titulo: str
    leiloeiro: str
    patio_id: str
    marca: str
    modelo: str
    ano_mod: int
    fipe: float
    lance_atual: float
    versao: str = ""
    url: str = ""
    data_leilao: str = ""
    km: int | None = None
    cambio_desc: str = ""
    origem: str = "financeira"
    monta: str = "sem_sinistro"
    taxa_adm: float | None = None
    comissao_pct: float = 0.05
    frete: float | None = None
    doc_debitos: float = 850.0
    reserva_revisao: float = 2200.0
    prazo_doc_dias: int = 30
    tem_chave: bool = True
    liga_anda: bool = True
    tem_camera_re: bool = False
    enchente: bool = False
    chassi_remarcado: bool = False
    airbag_estourado: bool = False
    observacoes: str = ""
    status: str = "monitorando"


@dataclass
class EvaluationResult:
    custo_comissao: float
    custo_taxa_adm: float
    custo_frete: float
    custo_doc: float
    custo_revisao: float
    custo_fixo_extra: float
    custo_total_atual: float
    lance_max_teto: float
    lance_max_esticado: float
    margem_lance_ate_teto: float
    desconto_fipe_pct: float
    desconto_minimo_recomendado_pct: float
    fipe_ajustada: float
    margem_revenda: float
    proximidade_tier: str  # perto | medio | interior
    cambio_tier: str       # verde | amarelo | vermelho | desconhecido
    cambio_confirmado: str # confirmado | verificar | automatizado_risco
    cambio_motivo: str
    distancia_km: float
    score: int
    veredicto: str         # VISITAR / CANDIDATO | ESTICAR SE IMPECAVEL | CAUTELA | DESCARTAR
    red_flags: list[str] = field(default_factory=list)
    bonus_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
