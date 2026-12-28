"""Metodologia da nota (overall 0–100) do Scout: UMA configuração, fixa e versionada.

Decisão do dono (25/12/2026): 60% mercado · 10% desempenho · 20% notas dos jogos · 10% nível da liga. O aplicativo NÃO escolhe pesos a cada
atualização. Trocar um peso exige: mudar `WEIGHTS`, criar uma `VERSION` nova, escrever o motivo em `HISTORY` e passar em
`tests/test_r34_metodologia.py` (que prende os valores). Limites e auditoria em docs/METODOLOGIA_DA_NOTA.md."""
from __future__ import annotations

from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional

import pandas as pd

VERSION = "2026.12-1"
KEYS = ("wR", "wP", "wT", "wL")


def check(w: Mapping[str, float]) -> Mapping[str, float]:
    """Recusa configuração incompleta, negativa ou que não some 100%."""
    if set(w) != set(KEYS) or any(not 0 <= float(v) <= 1 for v in w.values()) or abs(sum(w.values()) - 1) > 1e-9:
        raise ValueError(f"pesos da nota inválidos: {dict(w)} (precisam ser {KEYS}, entre 0 e 1, somando 100%)")
    return MappingProxyType(dict(w))


WEIGHTS = check({"wR": .6, "wP": .1, "wT": .2, "wL": .1})
HISTORY = [
    {"versao": "até 2026.12-0", "pesos": "escolhidos a cada montagem numa grade de 20 combinações",
     "motivo": "duas montagens com correções pequenas nos dados trocaram o peso do mercado de 60% para 40% (TIL-34-P1-07)"},
    {"versao": VERSION, "pesos": dict(WEIGHTS), "motivo": "decisão do dono: valores fixos, os mesmos que a versão publicada usava; "
     "a boa fase não ultrapassa mais a referência indicada pelo dono"}]

SHARES = {"wR": ("ovr_peso_mercado", "Mercado (valor ajustado pela idade)", "ovr_reputacao"),
          "wP": ("ovr_peso_desempenho", "Desempenho na função", "ovr_desempenho"),
          "wT": ("ovr_peso_nota_jogos", "Notas dos jogos", "ovr_nota_fotmob"),
          "wL": ("ovr_peso_nivel", "Nível da liga", "ovr_nivel")}


def _num(v: Any) -> Optional[float]:
    x = pd.to_numeric(v, errors="coerce")
    return None if pd.isna(x) else float(x)


def missing_reason(row: Mapping[str, Any]) -> Optional[str]:
    """Por que o atleta está sem nota; None para quem tem nota."""
    from src.scout.overall import FAMILY

    if _num(row.get("qualidade")) is not None:
        return None
    mins = _num(row.get("minutos_12m"))
    if str(row.get("papel") or "") not in FAMILY:
        return "nenhuma fonte informou a função dele em campo"
    if mins is None:
        return "nenhuma fonte trouxe os minutos dele no último ano"
    if mins <= 0:
        return "não jogou no último ano, pelos dados que temos"
    if mins < 90:
        return "jogou menos de 90 minutos no último ano: amostra curta demais"
    return "a fonte publicou menos de dois números da função dele: não dá para comparar com os pares"


def explain(row: Mapping[str, Any]) -> Dict[str, Any]:
    """A nota aberta: qualidade esportiva medida e índice de mercado SEPARADOS, o peso que cada parte teve para este atleta e os avisos."""
    parts: List[Dict[str, Any]] = [{"parte": lab, "valor": _num(row.get(val)), "peso": _num(row.get(col))} for col, lab, val in SHARES.values()]
    market = _num(row.get("ovr_peso_mercado"))
    has_value = (_num(row.get("valor_mercado_eur")) or 0) > 0
    sport = _num(row.get("qualidade_desempenho"))
    out = {"nota": _num(row.get("qualidade")), "sem_nota": missing_reason(row), "partes": parts, "versao": row.get("ovr_metodologia") or None,
           "qualidade_esportiva": None if sport is None else round(sport),
           "indice_mercado": _num(row.get("ovr_reputacao")) if has_value else None, "avisos": []}
    warn = out["avisos"]
    if out["nota"] is None:
        return out
    if not has_value:
        warn.append("Sem valor de mercado em nenhuma fonte: nota provisória"
                    + (", apoiada na colocação dele entre os titulares da própria liga." if str(row.get("ovr_faixa_liga") or "").startswith("titular") else "."))
    elif market is not None and market > 62:
        warn.append(f"O mercado pesou {market:.0f}% nesta nota (o normal é 60%), porque faltou outra parte.")
    if _num(row.get("ovr_nota_fotmob")) is None:
        warn.append("Sem notas dos jogos suficientes no último ano: essa parte saiu da conta, não virou zero.")
    if sport is None:
        warn.append("Sem números de campo suficientes para medir a qualidade esportiva à parte.")
    if str(row.get("papel") or "") == "GK":
        warn.append("Nota de goleiro descreve a temporada que passou; no teste com o passado ela não antecipou a seguinte.")
    return out
