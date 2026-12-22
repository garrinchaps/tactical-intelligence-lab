"""TIL-GUARD-093 — famílias de MÉTRICA para números que não são contagem simples.

A conferência por família de contagem ("18 passes" ≠ "18 finalizações") fica em
`NumericHallucinationGuard.METRIC_FAMILIES` e não muda. Este módulo cobre o que ficava só pelo VALOR:

- percentuais ligados por preposição: "70% de posse" × "70% de acerto nos passes" × "80% de chance";
- métricas esperadas pela unidade escrita: xG, xGOT, xA e xT ("1,4 xG", "xG de 1,4", "1,4 de xG");
- nota / índice ("nota 7,2", "índice 80") — nunca valida probabilidade, e vice-versa;
- por 90 ("2,5 por 90", "2,5 p90").

Cada família diz (a) como reconhecer a métrica no TEXTO em volta do número e (b) quais fatos das evidências
são dessa métrica (pelo caminho do dado e pelos rótulos do mesmo objeto). Um número com família reconhecida só
vale contra fatos da MESMA família. Minutos do jogo seguem a conferência por valor + constantes (sem família).
"""

from __future__ import annotations

import re
from typing import Callable, Dict, Optional

# ----------------------------------------------------------------------------------------------- fatos (evidência)
# O contexto do fato vem cru (caminho + rótulos); aqui ele é comparado em minúsculas, SEM separar camelCase
# ("xGOT" separado viraria "x got" e "xG" viraria "x g").
_X = r"(?<![a-z])"
FACT_RX: Dict[str, re.Pattern] = {
    "xgot": re.compile(_X + r"(?:xgot|psxg|post_?shot_?xg|expected_?goals_?on_?target|xg_?on_?target)", re.I),
    "xg": re.compile(_X + r"(?:xg(?!ot)(?![a-z])|xg_|npxg|expected_?goals(?!_?on))", re.I),
    "xa": re.compile(_X + r"(?:xa(?![a-z])|xa_|expected_?assist)", re.I),
    "xt": re.compile(_X + r"(?:xt(?![a-z])|xt_|expected_?threat|threat)", re.I),
    "posse": re.compile(r"possess|posse(?!s?_?perd)", re.I),
    # razões: a % pode vir do total já calculado OU de duas contagens da mesma família (certos ÷ tentados)
    "acerto_passe": re.compile(r"pass|acert|accura|precis", re.I),
    "conversao": re.compile(r"conver|shots?(?![a-z])|shots?_|chute|finaliz|(?<!expected_)goals?(?![a-z])|gols?(?![a-z])|"
                            r"placar|score|on_?target", re.I),
    "duelos_pct": re.compile(r"(?:duel|aerial|aereo)\w*(?:won_?pct|pct|_pct|accura|venc|ganh)", re.I),
    # o xG de um chute É a chance de gol dele ("chance de 78% (xG 0,78)"); limiar de chance = chance
    "probabilidade": re.compile(r"prob|chance|likel|odds|limiar|threshold|(?<![a-z])xg(?!ot)(?![a-z])|(?<![a-z])xg_",
                                re.I),
    "nota": re.compile(_X + r"(?:rating|nota|notas|indice|index|overall|qualidade|quality)", re.I),
    "por90": re.compile(r"p90|per_?90|por_?90|_90(?![0-9])", re.I),
}

# ------------------------------------------------------------------------------------------------ texto em volta
_PREP = r"(?:\s+(?:de|do|da|dos|das|em|no|na|nos|nas))?"
_PCT_AFTER: Dict[str, re.Pattern] = {
    # "70% de posse", "70% da posse", "70% de bola" (posse de bola)
    "posse": re.compile(r"^\s*(?:\*\*)?" + _PREP + r"\s+(?:posse|bola\b|controle)", re.I),
    # "88% de acerto (nos passes)", "88% dos passes certos", "88% de precisão no passe"
    # "% dos passes" sozinho é FATIA dos passes (169 de 300), não acerto: fica sem família
    "acerto_passe": re.compile(r"^\s*(?:\*\*)?" + _PREP + r"\s+(?:(?:acerto|precis\w+|aproveitamento)" + _PREP +
                               r"\s+passes?|passes?\s+(?:certos|certeiros|completos))", re.I),
    "probabilidade": re.compile(r"^\s*(?:\*\*)?" + _PREP + r"\s+(?:chances?\b|probabilidade)", re.I),
    "conversao": re.compile(r"^\s*(?:\*\*)?" + _PREP + r"\s+(?:convers|aproveitamento\s+(?:nas|das|em)\s+finaliza)",
                            re.I),
    "duelos_pct": re.compile(r"^\s*(?:\*\*)?" + _PREP + r"\s+(?:duelos?|disputas?\s+a[eé]reas?|bolas?\s+a[eé]reas?)",
                             re.I),
}
_PCT_BEFORE: Dict[str, re.Pattern] = {
    "posse": re.compile(r"(?:posse(?:\s+de\s+bola)?|controle\s+da\s+bola)\s*(?:de|:|=|com)?\s*(?:\*\*)?\s*$", re.I),
    "acerto_passe": re.compile(r"(?:(?:acerto|precis\w+)\s+(?:de|do|no|nos|dos)\s+passes?|passes\s+certos)\s*"
                               r"(?:de|:|=)?\s*(?:\*\*)?\s*$", re.I),
    "probabilidade": re.compile(r"(?:chance|probabilidade)\s+(?:de\s+\w+\s*)?(?:de|:|=)?\s*(?:\*\*)?\s*$", re.I),
}
_X_UNIT_AFTER = re.compile(r"^\s*(?:\*\*)?\s*(?:de\s+)?(xgot|xg|xa|xt)\b", re.I)
_X_UNIT_BEFORE = re.compile(r"\b(xgot|xg|xa|xt)\b\s*(?:\([^)]{0,20}\))?\s*(?:de|:|=|total|somado)?\s*(?:\*\*)?\s*$",
                            re.I)
_NOTA_BEFORE = re.compile(r"\b(?:nota|[íi]ndice|rating|overall)\b\s*(?:de|:|=|m[eé]dia)?\s*(?:\*\*)?\s*$", re.I)
_NOTA_AFTER = re.compile(r"^\s*(?:\*\*)?\s*/\s*(?:10|100)\b|^\s*(?:\*\*)?\s+de\s+nota\b", re.I)
_P90_AFTER = re.compile(r"^\s*(?:\*\*)?\s*(?:[\wÀ-ÿ]+\s+){0,3}?(?:por|a\s+cada|/)\s*90\b|^\s*(?:\*\*)?\s*p90\b", re.I)


_ZONE_BEFORE = re.compile(r"\bzona\s*$", re.I)


def detect(text: str, start: int, end: int, unit: str = "") -> Optional[str]:
    """Família da métrica do número em text[start:end] pelo texto em volta, ou None (só conferência por valor)."""
    after = text[end:end + 60]
    before = text[max(0, start - 45):start]
    if _ZONE_BEFORE.search(before):
        return None  # "Zona 14" é nome de lugar do campo, não valor de métrica
    m = _X_UNIT_AFTER.match(after)
    if m:
        return m.group(1).lower()
    if unit == "%" or after[:1] == "%":
        a = after[1:] if after[:1] == "%" else after
        for fam, rx in _PCT_AFTER.items():
            if rx.match(a):
                return fam
        for fam, rx in _PCT_BEFORE.items():
            if rx.search(before):
                return fam
        return None
    m = _X_UNIT_BEFORE.search(before)
    if m:
        return m.group(1).lower()
    if _NOTA_BEFORE.search(before) or _NOTA_AFTER.match(after):
        return "nota"
    if _P90_AFTER.match(after):
        return "por90"
    return None


def fact_matcher(family: str) -> Callable[[str], bool]:
    rx = FACT_RX[family]
    return lambda context: bool(rx.search(context or ""))


LABELS = {"xg": "xG", "xgot": "xGOT", "xa": "xA", "xt": "xT", "posse": "posse de bola",
          "acerto_passe": "acerto de passe", "conversao": "conversão de finalizações", "duelos_pct": "duelos ganhos",
          "probabilidade": "probabilidade", "nota": "nota/índice", "por90": "número por 90"}

_MIN_LEAF = re.compile(r"^(?:minutes?|minutos?|mins?|minutes_played|minutos_jogados)$", re.I)


_LIST_ITEM = re.compile(r"\.[\w]+\[\d+\]$")
_P90_LABEL = re.compile(r"por\s*90|/\s*90\b|\bp90\b", re.I)


def per90_derivation(gt, mention) -> Optional[str]:
    """'5,6 por 90' = contagem × 90 ÷ minutos do MESMO objeto (jogador). Só essa conta; nada de razões soltas."""
    import numpy as np

    tol = 0.5 * 10 ** (-mention.decimals) + 1e-9
    # ranking já pronto por 90: {"metrica": "Ações defensivas por 90 min", "lideres": [{"valor": 12.96}, ...]}
    for f in gt.facts:
        cont = _LIST_ITEM.sub("", f.parent or "")
        if cont != (f.parent or "") and _P90_LABEL.search(gt.labels.get(cont, "")):
            if any(abs(f.value - c) <= tol for c in mention.candidates):
                return f"{f.value:g} da lista '{gt.labels.get(cont, '')[:60]}' ({f.path})"
    by_parent: Dict[str, list] = {}
    for f in gt.facts:
        by_parent.setdefault(f.parent, []).append(f)
    for parent, facts in by_parent.items():
        mins = [f.value for f in facts if _MIN_LEAF.match(f.leaf) and f.value > 0]
        if not mins:
            continue
        vals = np.array([f.value for f in facts if not _MIN_LEAF.match(f.leaf) and f.value >= 0], dtype=float)
        for mn in mins:
            for c in mention.candidates:
                hit = np.where(np.abs(vals * 90.0 / mn - c) <= tol)[0]
                if hit.size:
                    return f"{vals[int(hit[0])]:g} × 90 ÷ {mn:g} min ({parent or 'raiz'})"
    return None


# ----------------------------------------------------------------------------- métrica no rótulo da linha (antes)
_LINE_LABEL = re.compile(r"^\s*(?:[-*•]\s*)?(?:\*\*)?([A-Za-zÀ-ÿ][^:\n|]{1,50}?)(?:\*\*)?\s*:\s", re.M)


def line_label(text: str, pos: int) -> Optional[str]:
    """Primeira palavra do rótulo "Rótulo: ..." da linha do número, se o número vier depois dos dois-pontos."""
    ls = text.rfind("\n", 0, pos) + 1
    m = _LINE_LABEL.match(text, ls)
    if not m or m.end() > pos:
        return None
    w = re.match(r"[\wÀ-ÿ]+", m.group(1))
    return w.group(0) if w else None


def label_family(word: str, unit: str = "") -> Optional[str]:
    w = (word or "").lower()
    if w in ("xg", "xgot", "xa", "xt"):
        return w
    if w.startswith("posse"):
        return "posse"
    return None
