"""
Rodada 29 — ALTERNATIVAS: "se o alvo não puder ser contratado, quem?".

* As 5 melhores alternativas = as linhas do mesmo ranking (mesmo perfil) mais próximas do benefício do alvo, com o
  porquê dimensão a dimensão.
* Oportunidade de mercado = benefício esperado / custo estimado:
      oportunidade = índice / (preço-base em € mi + 1)
  (+1 mi evita dividir por zero no fim de contrato e não deixa "de graça" valer infinito). Só com preço estimado; sem
  preço, a oportunidade fica indeterminada. Vem sempre com o risco (falta de evidência + viabilidade baixa).
* "Mais barato com quase o mesmo benefício" = índice até `NEAR` pontos abaixo do alvo e preço ≤ `CHEAPER` do alvo.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

from src.recruitment.decide import DIM_LABEL, DIMS

NEAR = 5.0
CHEAPER = .70


def _price_mi(r: Dict[str, Any]) -> Optional[float]:
    p = (r.get("preco") or {}).get("preco_base_eur")
    return None if p is None or pd.isna(p) else float(p) / 1e6


def opportunity(r: Dict[str, Any]) -> Optional[float]:
    p, i = _price_mi(r), r.get("indice")
    if p is None or i is None or pd.isna(i):
        return None
    return round(float(i) / (p + 1.0), 2)


def _compare(alt: Dict[str, Any], tgt: Dict[str, Any]) -> str:
    bits = []
    for k in DIMS:
        a, t = alt.get(f"dim_{k}"), tgt.get(f"dim_{k}")
        if a is None or t is None or pd.isna(a) or pd.isna(t):
            continue
        d = float(a) - float(t)
        if abs(d) >= 3:
            bits.append(f"{DIM_LABEL[k].lower()} {'+' if d > 0 else ''}{d:.0f}")
    pa, pt = _price_mi(alt), _price_mi(tgt)
    if pa is not None and pt is not None:
        bits.append(f"preço-base € {pa:.1f} mi × € {pt:.1f} mi")
    return "; ".join(bits) if bits else "perfil parecido nas quatro dimensões"


def alternatives(ranked: pd.DataFrame, target: str, n: int = 5) -> Dict[str, Any]:
    """`target` = valor da coluna `pessoa` (ou o nome). Devolve {'alvo', 'alternativas', 'mais_barato'}."""
    if ranked is None or ranked.empty:
        return {"alvo": None, "alternativas": [], "mais_barato": None}
    recs = ranked.to_dict("records")
    tgt = next((r for r in recs if r.get("pessoa") == target), None) or \
        next((r for r in recs if r.get("nome") == target), None)
    if tgt is None:
        return {"alvo": None, "alternativas": [], "mais_barato": None}
    others = [r for r in recs if r.get("pessoa") != tgt.get("pessoa")]
    ti = float(tgt.get("indice") or 0)
    others.sort(key=lambda r: (0 if r.get("faixa") == "recomendavel" else 1, abs(float(r.get("indice") or 0) - ti),
                               -float(r.get("indice") or 0)))
    alts = []
    for r in others[:n]:
        alts.append({"nome": r.get("nome"), "pessoa": r.get("pessoa"), "clube": r.get("clube"),
                     "indice": r.get("indice"), "confianca": r.get("confianca"), "risco": r.get("risco"),
                     "oportunidade": opportunity(r), "faixa": r.get("faixa"),
                     "porque": f"índice {float(r.get('indice') or 0):.1f} × {ti:.1f} do alvo — " + _compare(r, tgt)})
    cheap = None
    pt = _price_mi(tgt)
    if pt is not None:
        # auditoria r29: só quem está na faixa "recomendável" (antes um nome de baixa confiança podia ser a
        # "alternativa mais barata com quase o mesmo benefício")
        pool = [r for r in others if _price_mi(r) is not None and _price_mi(r) <= pt * CHEAPER
                and float(r.get("indice") or 0) >= ti - NEAR and r.get("faixa") == "recomendavel"]
        pool.sort(key=lambda r: -(opportunity(r) or 0))
        if pool:
            r = pool[0]
            cheap = {"nome": r.get("nome"), "pessoa": r.get("pessoa"), "indice": r.get("indice"),
                     "oportunidade": opportunity(r), "risco": r.get("risco"),
                     "porque": (("benefício igual ou MAIOR" if float(r["indice"]) >= ti else "quase o mesmo benefício")
                                + f" (índice {float(r['indice']):.1f} × {ti:.1f}) por "
                                f"€ {_price_mi(r):.1f} mi contra € {pt:.1f} mi (preços ESTIMADOS); risco "
                                f"{r.get('risco')}")}
    return {"alvo": tgt.get("nome"), "alternativas": alts, "mais_barato": cheap}


def opportunities(ranked: pd.DataFrame, n: int = 5) -> List[Dict[str, Any]]:
    """Melhores oportunidades de mercado do ranking (só quem tem preço estimado e está recomendável)."""
    if ranked is None or ranked.empty:
        return []
    recs = [r for r in ranked.to_dict("records") if r.get("faixa") == "recomendavel" and opportunity(r) is not None]
    recs.sort(key=lambda r: -opportunity(r))
    return [{"nome": r["nome"], "pessoa": r["pessoa"], "indice": r["indice"], "oportunidade": opportunity(r),
             "preco_base_mi": _price_mi(r), "risco": r.get("risco")} for r in recs[:n]]
