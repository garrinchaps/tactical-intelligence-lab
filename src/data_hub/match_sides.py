"""De que lado do jogo está cada time: a mesma fonte escreve o clube de jeitos diferentes em cada tabela da mesma partida.

Na base real, a FotMob usa um nome na escalação e outro nos números do atleta em 22 mil partidas (sondagem 51717089700). Ligar as
tabelas pelo NOME perde o dado; o lado (mandante "h" ou visitante "a") é o mesmo em todas."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from src.data_lake.ids import norm, team_core


@lru_cache(maxsize=200_000)
def closeness(a: str, b: str) -> float:
    """Quanto dois nomes de time se parecem: 4 iguais, 3 o mesmo clube depois dos apelidos, até 2 pelas palavras em comum, 0 nada."""
    x, y = norm(a), norm(b)
    if not x or not y:
        return 0.0
    if x == y:
        return 4.0
    x, y = team_core(a), team_core(b)
    if x == y:
        return 3.0
    p, q = set(x.replace("-", " ").split()), set(y.replace("-", " ").split())
    return 2.0 * len(p & q) / len(p | q)


def match_sides(match_id: pd.Series, team: pd.Series, home: pd.Series, away: pd.Series) -> pd.Series:
    """"h", "a" ou "" (não dá para saber) de cada linha. Com os dois times do jogo escritos, um reconhecido basta: o outro é quem
    sobra. Empate nas parecenças não vira palpite."""
    d = pd.DataFrame({"m": match_id.to_numpy(), "t": team.fillna("").astype(str).to_numpy(), "h": home.fillna("").astype(str).to_numpy(),
                      "a": away.fillna("").astype(str).to_numpy()}, index=team.index)
    u = d.drop_duplicates(["m", "t"])
    lean = np.array([closeness(t, h) - closeness(t, a) for t, h, a in zip(u["t"], u["h"], u["a"])], dtype=float)
    g = pd.Series(lean, index=u.index).groupby(u["m"])
    lean = np.where(g.transform("size") == 2, 2 * lean - g.transform("sum"), lean)              # a minha inclinação menos a do outro
    side = pd.Series(np.select([lean > 1e-9, lean < -1e-9], ["h", "a"], ""), index=pd.MultiIndex.from_frame(u[["m", "t"]]))
    return pd.Series(side.reindex(pd.MultiIndex.from_frame(d[["m", "t"]])).to_numpy(), index=d.index)
