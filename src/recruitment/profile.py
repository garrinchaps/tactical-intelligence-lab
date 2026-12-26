"""Perfil de busca do Recrutamento (rodada 29).

O perfil é o "pedido do diretor de futebol": nasce pré-preenchido pela maior carência do diagnóstico (`needs.py`) e
o usuário edita. Nada aqui inventa dado: campos vazios significam "sem restrição", não zero.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

OBJECTIVES = {"agora": "Resolver agora (render já)", "desenvolvimento": "Desenvolvimento (crescer no clube)",
              "revenda": "Revenda (valorizar e vender)"}
DEALS = {"compra": "Compra", "emprestimo": "Empréstimo", "fim_contrato": "Fim de contrato (sem taxa)"}
RISKS = {"baixo": "Baixo", "medio": "Médio", "alto": "Alto"}
FORM_AGE = (16, 34)                    # idades com que o formulário abre
ROLES_IN_SQUAD = {"titular": "Titular", "reserva": "Reserva / rotação"}

# Teto de risco aceitável (0–1) por opção — risco = falta de evidência + viabilidade baixa (ver dimensions.risk).
RISK_CEILING = {"baixo": .45, "medio": .65, "alto": 1.0}

# Características que o usuário pode exigir ou proibir. Cada uma é feita de UMA dimensão medida de `roles.DIMS`
# (percentil contra a mesma família de posição). Sem número = "não verificável" (nunca vira exclusão nem zero).
TRAITS: Dict[str, Dict[str, Any]] = {
    "bom no drible": {"dim": "drible", "op": ">=", "lim": 60},
    "bom passe progressivo": {"dim": "progressao", "op": ">=", "lim": 60},
    "cria chances": {"dim": "criacao", "op": ">=", "lim": 60},
    "finaliza bem": {"dim": "finalizacao", "op": ">=", "lim": 60},
    "bom cruzamento": {"dim": "cruzamento", "op": ">=", "lim": 60},
    "forte no desarme": {"dim": "desarme", "op": ">=", "lim": 60},
    "boa leitura (interceptações)": {"dim": "leitura", "op": ">=", "lim": 60},
    "forte no jogo aéreo": {"dim": "protecao", "op": ">=", "lim": 60},
    "seguro com a bola": {"dim": "seguranca", "op": ">=", "lim": 60},
    "alto volume de jogo": {"dim": "volume", "op": ">=", "lim": 60},
    "perde muitas bolas": {"dim": "seguranca", "op": "<=", "lim": 35},
    "fraco no jogo aéreo": {"dim": "protecao", "op": "<=", "lim": 35},
    "é muito driblado": {"dim": "contencao", "op": "<=", "lim": 35},
    "pouco volume defensivo": {"dim": "desarme", "op": "<=", "lim": 35},
}


@dataclass
class SearchProfile:
    clube: str = ""
    posicao: str = ""                       # código do Scout (GK, CB, LB, RB, LWB, RWB, DM, CM, AM, LM, RM, LW, RW, ST)
    funcao: Optional[str] = None            # id de `src/scout/roles.ROLES` (ex.: "iwb" = lateral invertido)
    papel_no_elenco: str = "titular"        # titular | reserva
    idade_min: Optional[float] = None
    idade_max: Optional[float] = None
    orcamento_eur: Optional[float] = None   # verba de transferência; None = desconhecida (não corta por preço)
    salario_min_eur: Optional[float] = None  # faixa salarial (opcional) — hoje nenhuma fonte aberta traz salário
    salario_max_eur: Optional[float] = None
    negociacao: str = "compra"              # compra | emprestimo | fim_contrato
    obrigatorias: List[str] = field(default_factory=list)   # chaves de TRAITS
    proibidas: List[str] = field(default_factory=list)
    risco: str = "medio"                    # baixo | medio | alto
    objetivo: str = "agora"                 # agora | desenvolvimento | revenda
    motivo: str = ""                        # de onde veio o perfil (carência detectada ou "editado por você")

    def validate(self) -> List[str]:
        """Problemas do perfil (lista vazia = ok). Não corrige nada sozinho."""
        errs = []
        if not self.posicao:
            errs.append("escolha a posição")
        if self.objetivo not in OBJECTIVES:
            errs.append(f"objetivo desconhecido: {self.objetivo}")
        if self.negociacao not in DEALS:
            errs.append(f"tipo de negociação desconhecido: {self.negociacao}")
        if self.risco not in RISKS:
            errs.append(f"risco desconhecido: {self.risco}")
        if self.idade_min is not None and self.idade_max is not None and self.idade_min > self.idade_max:
            errs.append("idade mínima maior que a máxima")
        if self.orcamento_eur is not None and self.orcamento_eur < 0:
            errs.append("verba negativa")
        bad = [t for t in list(self.obrigatorias) + list(self.proibidas) if t not in TRAITS]
        if bad:
            errs.append("características desconhecidas: " + ", ".join(bad))
        if self.funcao:
            from src.scout.roles import ROLES

            if self.funcao not in ROLES:
                errs.append(f"função desconhecida: {self.funcao}")
        return errs

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def from_need(need: Dict[str, Any], club: str = "", budget_eur: Optional[float] = None) -> SearchProfile:
    """Perfil pré-preenchido pela carência: posição/função da necessidade; jovem quando a posição só tem veteranos."""
    tipo = str(need.get("tipo") or "")
    prof = SearchProfile(clube=club, posicao=str(need.get("papel") or ""), funcao=need.get("funcao") or None,
                         orcamento_eur=budget_eur if budget_eur and budget_eur > 0 else None,
                         motivo=str(need.get("motivo") or ""))
    if tipo == "renovacao" or need.get("prefere_jovem"):
        prof.idade_max, prof.objetivo = 23.0, "desenvolvimento"
    if tipo == "profundidade":
        prof.papel_no_elenco = "reserva"
    return prof
