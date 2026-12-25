"""Rodada 34 (3ª conferência do PR #52) — DESEMPATE DECLARADO das listas do Scout.

A qualidade é um número inteiro: em cada posição há dezenas de empatados. `sort_values` com uma chave só não preserva a
ordem dos empatados, e o NumPy escolhe o algoritmo pelo processador — com a mesma base e o mesmo código, máquinas
diferentes mostravam nomes diferentes. Aqui o empate tem regra, e a resposta não depende da máquina nem da ordem das
linhas.

Regra (editorial, a mesma para todos os motores): no empate fica na frente quem tem
1. mais minutos nos últimos 12 meses (mais evidência; no backtest, os minutos de antes antecipam quem vira jogador do
   clube novo);
2. maior potencial;
3. menos idade.
Persistindo o empate, a ordem do nome, do clube e do id — sem mérito nenhum, só para a resposta ser sempre a mesma.
Sem o dado, o jogador fica depois de quem tem (lacuna não vira zero nem vantagem).
"""

from __future__ import annotations

from typing import Optional, Sequence, Union

import pandas as pd

TIE_BREAK = (("minutos_12m", False), ("potencial", False), ("idade", True))      # (coluna, crescente?)
IDENTITY = ("nome", "clube", "pid")


def rank_by(df: Optional[pd.DataFrame], by: Union[str, Sequence[str]], ascending: bool = False) -> Optional[pd.DataFrame]:
    """`df` na ordem de `by` (a nota do motor; ausente por último) com o desempate declarado acima. Não mexe nos dados,
    nas colunas nem no índice."""
    if df is None or df.empty:
        return df
    keys = [by] if isinstance(by, str) else list(by)
    cols, order = {}, []
    for k, asc in [(k, ascending) for k in keys] + [(k, a) for k, a in TIE_BREAK if k not in keys]:
        if k in df:
            cols[f"n{len(cols)}"] = pd.to_numeric(df[k], errors="coerce").to_numpy(dtype="float64", na_value=float("nan"))
            order.append(asc)
    for k in IDENTITY:
        if k in df:
            cols[f"t{len(cols)}"] = df[k].astype(str).to_numpy(dtype=object)
            order.append(True)
    pos = pd.DataFrame(cols).sort_values(list(cols), ascending=order, na_position="last", kind="stable").index
    return df.iloc[pos]
