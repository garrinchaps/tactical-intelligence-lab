"""A mesma partida publicada por duas fontes, reconhecida pelos ATLETAS em comum — não pela grafia dos clubes (rodada 34).

A FotMob escreve "Ajax" e a ESPN "Ajax Amsterdam": pelo nome, um jogo virava dois e cada atleta jogava duas vezes (64.511 atuações na
base real, sondagem 51719040798). Dois jogos diferentes no mesmo dia não têm os mesmos atletas nos dois times: essa é a prova."""

from __future__ import annotations

from typing import Optional, Tuple

import numpy as np
import pandas as pd

BOTH, ONE = 5, 6                 # atletas em comum que provam o jogo: somados os dois times; ou de um time só (a outra lista ilegível)
OVERLAP, OVERLAP_ONE = .5, .6    # parte do menor elenco: metade dispensa o placar igual; com um time só, 60% E o placar igual
COMMON = 12                      # nome em mais atuações que isso no mesmo dia ("Gabriel") não prova nada
RULES = ("os dois times, metade do elenco", "os dois times, mesmo placar", "um time só, 60% dele e mesmo placar",
         "um dia de diferença, metade do elenco e mesmo placar")


def _shared(k: np.ndarray, node: np.ndarray, match: np.ndarray, shift: int) -> pd.DataFrame:
    """Atletas em comum de cada par (time num jogo × time noutro jogo), com os jogos a `shift` dias."""
    size = pd.Series(k).map(pd.Series(k).value_counts()).to_numpy()
    ok = size <= COMMON
    a = pd.DataFrame({"k": k[ok] + shift, "i": node[ok], "mi": match[ok]})
    b = pd.DataFrame({"k": k[ok], "j": node[ok], "mj": match[ok]})
    p = a.merge(b, on="k")
    p = p[p["mi"] < p["mj"]] if shift == 0 else p
    return p.groupby(["mi", "mj", "i", "j"], as_index=False).size().rename(columns={"size": "n"}).assign(dias=shift)


def _codes(d: pd.DataFrame):
    """(partida de cada linha, ids das partidas, nó = time numa partida de cada linha, partida de cada nó, o outro nó da partida)."""
    match, ids = pd.factorize(d["match_id"], sort=True)
    team, names = pd.factorize(d["team"].fillna("").astype(str), sort=True)
    node, raw = pd.factorize(match.astype("int64") * len(names) + team, sort=True)
    owner, at = (raw // len(names)).astype("int64"), np.arange(len(raw))
    ends = pd.Series(at).groupby(owner).agg(["min", "max", "size"]).reindex(owner)
    return match, np.asarray(ids), node, owner, np.where(ends["size"] == 2, ends["min"] + ends["max"] - at, -1)


def links(d: pd.DataFrame, codes=None, refused: Optional[int] = None) -> pd.DataFrame:
    """Os pares de registros da mesma partida real: mi, mj (posição da partida em ordem de id), i, j (o time em comum), n (atletas dos
    dois times em comum) e `regra` (`RULES`). `d` como em `groups`. `refused` (auditoria): traz também, com regra −1, os pares recusados
    com essa quantidade de atletas em comum."""
    match, ids, node, owner, _ = codes or _codes(d)
    code, days = pd.factorize(d["day"].fillna("").astype(str).str[:10])                  # sem data: não liga a nada
    t = pd.to_datetime(pd.Series(days), errors="coerce").sub(pd.Timestamp("1850-01-01")).dt.days.to_numpy(dtype=float)[code]
    core = d["core"].fillna("").astype(str)
    u = pd.DataFrame({"n": node, "p": pd.factorize(core)[0].astype("int64"), "t": t, "m": match})[core.ne("").to_numpy()]
    u = u.dropna().drop_duplicates(["n", "p"])
    if u.empty:
        return pd.DataFrame({c: pd.Series(dtype="int64") for c in ("mi", "mj", "i", "j", "n", "regra")})
    k = u["p"].to_numpy() * 100_000 + u["t"].to_numpy().astype("int64")                  # 100 mil dias: de 1850 a 2123
    e = pd.concat([_shared(k, u["n"].to_numpy(), u["m"].to_numpy(), s) for s in (0, 1)], ignore_index=True)
    size = np.bincount(u["n"].to_numpy(), minlength=len(owner))
    whole = np.bincount(owner, weights=size, minlength=len(ids))
    e = e.sort_values(["mi", "mj", "n", "i", "j"], ascending=[True, True, False, True, True], kind="stable")
    top = e.drop_duplicates(["mi", "mj"])                                                # o time com mais atletas em comum…
    back = e.merge(top[["mi", "mj", "i", "j"]], on=["mi", "mj"], suffixes=("", "_1"))    # …e o OUTRO time de cada registro
    back = back[(back["i"] != back["i_1"]) & (back["j"] != back["j_1"])].drop_duplicates(["mi", "mj"])[["mi", "mj", "n"]]
    top = top.merge(back.rename(columns={"n": "n2"}), on=["mi", "mj"], how="left").fillna({"n2": 0})
    s = d[["home_score", "away_score"]].assign(_m=match).drop_duplicates("_m").set_index("_m").sort_index()
    s = np.sort(s.apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float), axis=1)   # campo neutro: a fonte pode trocar o mando
    mi, mj, i, j, n1, n2 = (top[c].to_numpy() for c in ("mi", "mj", "i", "j", "n", "n2"))
    score, near = (s[mi] == s[mj]).all(axis=1), top["dias"].to_numpy() == 0              # placar desconhecido não é placar igual
    both, half = (n2 >= 2) & (n1 + n2 >= BOTH), n1 + n2 >= OVERLAP * np.minimum(whole[mi], whole[mj])
    one = (n1 >= ONE) & (n1 >= OVERLAP_ONE * np.minimum(size[i], size[j])) & score
    rule = np.select([near & both & half, near & both & score, near & one, ~near & both & half & score], [0, 1, 2, 3], -1)
    keep = (rule >= 0) | (False if refused is None else n1 + n2 >= refused)
    return pd.DataFrame({"mi": mi, "mj": mj, "i": i, "j": j, "n": (n1 + n2).astype("int64"), "regra": rule})[keep].reset_index(drop=True)


def groups(d: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
    """`d`: uma linha por atuação, com match_id, team (o time dentro da partida), core (nome normalizado do atleta), day, home_score e
    away_score. Devolve (jogo, time) de cada linha: jogo = o menor match_id da partida real; time = o mesmo número para o mesmo time
    dessa partida em todas as fontes. A prova de que é a mesma partida está em `links`."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    if d.empty:
        return pd.Series(dtype="int64", index=d.index), pd.Series(dtype="int64", index=d.index)
    codes = match, ids, node, owner, other = _codes(d)
    e = links(d, codes)
    i, j = e["i"].to_numpy(), e["j"].to_numpy()
    pair = (other[i] >= 0) & (other[j] >= 0)                                             # o outro time é quem sobra em cada registro
    i, j = np.concatenate([i, other[i][pair]]), np.concatenate([j, other[j][pair]])
    join = lambda a, b, n: connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n)), directed=False)[1]
    squad, whole = join(i, j, len(owner)), join(e["mi"].to_numpy(), e["mj"].to_numpy(), len(ids))
    twisted = pd.DataFrame({"m": owner, "s": squad}).duplicated(keep=False).to_numpy()   # os dois times do jogo num só: ligação desfeita
    bad = np.isin(whole, whole[owner[twisted]])
    squad = np.where(bad[owner], squad.max() + 1 + np.arange(len(owner)), squad)
    lead = pd.Series(np.arange(len(ids))).groupby(whole).transform("min").to_numpy()
    game = np.where(bad, np.arange(len(ids)), lead)
    return pd.Series(ids[game[match]], index=d.index), pd.Series(squad[node], index=d.index)
