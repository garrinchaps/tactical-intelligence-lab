"""Em quais atuações a fonte MEDE cada número (rodada 34): nelas, ausente é zero (a FotMob não escreve o zero); nas outras, é lacuna.

A unidade é a PARTIDA, com goleiro e linha separados: se a fonte escreveu o número para alguém daquele grupo no jogo, ele foi medido ali.
Vale nas notas dos Rankings (`evaluation.coverage`) e nos números por 90 do Scout (`engine`): duas regras voltariam a divergir."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Set, Tuple

import numpy as np
import pandas as pd

MIN_COVERED = .5           # taxa (por 90, %) só quando medida em metade dos minutos do jogador…
REPRESENTATIVE = 900       # …ou em 900 deles: dez jogos inteiros dizem como ele joga, mesmo que os outros não tenham sido medidos


def measured(has: pd.DataFrame, match, keeper, place, rare: Dict[str, str]) -> pd.DataFrame:
    """`has`: onde a fonte escreveu cada número (uma linha por atuação). `rare`: o número que a fonte só escreve quando acontece → o que
    prova que a partida tem ficha detalhada; numa partida inteira sem nenhum, vale zero onde há ficha e a fonte registra aquele evento na
    competição (`place`: fonte + competição). Atuação em que a fonte não escreveu nada não foi medida."""
    v = has.to_numpy(dtype=bool)
    at = {c: j for j, c in enumerate(has)}
    game, where = pd.factorize(np.asarray(match))[0], pd.factorize(np.asarray(place))[0]
    side = game * 2 + np.asarray(keeper, dtype=bool)
    seen = lambda j, groups: (np.bincount(groups, weights=v[:, j]) > 0)[groups]
    out = np.column_stack([seen(j, side) for j in range(v.shape[1])])
    for name, proof in rare.items():
        out[:, at[name]] = seen(at[proof], game) & seen(at[name], where)
    return pd.DataFrame(out & v.any(axis=1)[:, None], index=has.index, columns=has.columns)


def per90(total, minutes, played):
    """Total por 90 minutos MEDIDOS; vazio quando a medição cobre pouco do que ele jogou (`MIN_COVERED`, `REPRESENTATIVE`)."""
    enough = (minutes > 0) & ((minutes >= MIN_COVERED * played) | (minutes >= REPRESENTATIVE))
    return total * 90 / minutes.where(enough)


def together(ok: pd.Series, tried: pd.Series):
    """Certos e tentados só das atuações em que a fonte mediu os DOIS: tentativa de um jogo sem o certo medido não é erro."""
    return ok.where(tried.notna()), tried.where(ok.notna())


# identidade, nota, porcentagem e físico: ausente nunca é zero
NOT_A_COUNT = re.compile(r"pct|percent|rating|speed|distance|sprint|_id$|^minutes|^age$", re.I)


def seen_in(db, match_ids: Iterable[int]) -> Dict[Tuple[int, bool], Set[str]]:
    """Para as telas que leem só as linhas de UM atleta: os números que cada partida mediu, por (partida, é goleiro). Goleiro = tem "saves"."""
    ids, out = sorted({int(x) for x in match_ids}), {}
    with db.connect() as conn:
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            for mid, keeper, key in conn.execute(
                    f"""SELECT DISTINCT p.match_id, json_type(CASE WHEN json_valid(p.stats_json) THEN p.stats_json END, '$.saves') IS NOT NULL, j.key
                        FROM match_player_stats p, json_each(CASE WHEN json_valid(p.stats_json) THEN p.stats_json ELSE '{{}}' END) j
                        WHERE p.match_id IN ({",".join("?" * len(part))}) AND j.type IN ('integer', 'real')""", part):
                if not NOT_A_COUNT.search(key):
                    out.setdefault((int(mid), bool(keeper)), set()).add(key)
    return out


def with_zeros(stats: Dict[str, Any], match_id: int, seen: Dict[Tuple[int, bool], Set[str]]) -> Dict[str, Any]:
    """Os números do atleta naquela partida, com 0 no que ela mediu e ele não teve (a FotMob não escreve o zero). Sem número nenhum, nada foi medido."""
    if not any(isinstance(v, (int, float)) and not isinstance(v, bool) and not NOT_A_COUNT.search(k) for k, v in stats.items()):
        return stats
    keys = seen.get((int(match_id), stats.get("saves") is not None), ())
    return {**{k: 0.0 for k in sorted(keys) if stats.get(k) is None}, **{k: v for k, v in stats.items() if v is not None}}
