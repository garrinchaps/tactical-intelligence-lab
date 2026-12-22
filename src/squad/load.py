"""
Rodada 28t — CARGA E RECUPERAÇÃO (fadiga) para o próximo jogo. Camada SEPARADA: não mexe na qualidade, no potencial
nem na fase do Scout; só contextualiza a prontidão.

O que mede (só o que as fontes têm: minutos por jogo e datas — nada de GPS, distância ou sprints):
  * minutos nos 7 e nos 14 dias antes do próximo jogo (jogos do time com minutos por jogador);
  * jogos nos últimos 7 dias e dias de descanso desde o último jogo;
  * sequência: quantos jogos seguidos com 75+ minutos.

Regras (premissas declaradas, ajustáveis; não são diagnóstico médico):
  * ALTA: 240+ min em 7 dias, OU 2+ jogos em 7 dias com menos de 3 dias de descanso, OU 4+ jogos seguidos com 75+ min
    e menos de 4 dias de descanso;
  * MÉDIA: 160+ min em 7 dias, OU descanso de 2 dias depois de 75+ min;
  * NORMAL: o resto. Sem minutos por jogador na fonte → "sem dado de minutos" (nunca zero).
O limiar é IDÊNTICO para todas as posições (r28v, 19.5.5): a posição só contextualiza a leitura no texto — não há
ponderação por posição validada. Goleiro quase nunca tem carga alta pelos minutos — dito explicitamente.

Rodada 28v (TIL-FUT-066…069, TIL-FIX-101):
  * a referência é o DIA DO JOGO (kickoff em Brasília) quando ele é conhecido; sem data = "carga até hoje";
  * minuto desconhecido NUNCA é descanso: com jogo sem minutos na janela o estado é "inconclusivo" (só se mostra o
    piso medido), salvo quando o próprio piso já prova carga alta; "não relacionado pela súmula" (0) ≠ "jogou, mas a
    fonte não trouxe os minutos" (desconhecido);
  * escopo declarado: só os jogos DESTE clube presentes na base (seleção, empréstimo e clube anterior não entram);
  * a mesma partida em várias fontes conta UMA vez (`fixture_clusters`); duas partidas no mesmo dia contam duas.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

HIGH_7D, MED_7D = 240, 160
RUNNERS = {"LB", "RB", "LWB", "RWB", "LM", "RM", "LW", "RW", "CM", "DM", "AM"}
SCOPE = "jogos deste clube presentes na base (seleção, empréstimo e clube anterior não entram)"
SAME_FIXTURE_HOURS = 36       # mesma dupla, mesmo mando e mesma categoria em até 36 h = a mesma partida em outra fonte


# ------------------------------------------------------------------------------------- referência temporal (066)
def reference_day(kickoff: Any) -> Optional[pd.Timestamp]:
    """Dia de referência da carga: o dia do kickoff em Brasília (UTC−3, como o resto da tela). Kickoff só com a data
    → aquele dia. Ilegível/ausente → None (nunca inventa uma data)."""
    if kickoff is None or (isinstance(kickoff, float) and kickoff != kickoff):
        return None
    if isinstance(kickoff, (pd.Timestamp,)) or hasattr(kickoff, "year"):
        ts = pd.Timestamp(kickoff)
        if ts.tzinfo is not None:
            ts = ts.tz_convert("UTC").tz_localize(None) - pd.Timedelta(hours=3)
        return ts.normalize()
    from src.ui.brt import BRT, has_time, parse_utc

    d = parse_utc(kickoff)
    if d is None:
        return None
    if has_time(kickoff):
        d = d.astimezone(BRT)
    return pd.Timestamp(d.date())


def reference_label(ref: Any, from_kickoff: bool) -> str:
    """Texto da referência para a tela: 'até 25/12/2026, véspera do jogo' × 'até hoje'."""
    r = pd.to_datetime(ref, errors="coerce")
    if pd.isna(r):
        return "data de referência desconhecida"
    last = (pd.Timestamp(r).normalize() - pd.Timedelta(days=1)).strftime("%d/%m/%Y")
    if from_kickoff:
        return f"jogos até {last} — carga na véspera do jogo de {pd.Timestamp(r):%d/%m/%Y} (dia do kickoff em Brasília)"
    return f"carga até hoje ({pd.Timestamp(r):%d/%m/%Y}) — sem data de jogo, não é a carga no dia da partida"


# --------------------------------------------------------------------------------- partida canônica (069 / 101)
def _category(names: Sequence[Any], competition: Any) -> str:
    """Categoria da partida: masculino/feminino × principal/base/time B. Categorias diferentes nunca se juntam."""
    from src.data_hub.gender import is_women_competition, is_women_team, is_youth_competition, is_youth_team
    from src.data_hub.team_alias import _kind

    women = is_women_competition(competition) or is_women_team([str(n) for n in names])
    youth = is_youth_competition(competition) or is_youth_team([str(n) for n in names])
    tags = sorted({_kind(n) for n in names if _kind(n)})
    return f"{'F' if women else 'M'}|{'base' if youth else 'prof'}|{','.join(tags)}"


def utc_times(values: Any) -> pd.Series:
    """Horários em UTC aceitando formatos MISTOS entre fontes ('2099-11-19T00:30Z', '2099-11-18T21:30:00Z',
    '2026-12-15'); sem `format='mixed'` o pandas adota o formato da 1ª linha e as outras viram NaT."""
    s = pd.Series(values).astype(str)
    try:
        return pd.to_datetime(s, errors="coerce", utc=True, format="mixed")
    except (TypeError, ValueError):
        return s.map(lambda x: pd.to_datetime(x, errors="coerce", utc=True))


def _side(name: Any, ours: set) -> str:
    from src.data_lake.ids import team_core

    return "__nos__" if str(name) in ours else team_core(str(name or ""))


def fixture_clusters(rows: pd.DataFrame, ours: Sequence[str] = (), when: str = "data", home: str = "home",
                     away: str = "away", comp: str = "competition", hours: float = SAME_FIXTURE_HOURS) -> pd.Series:
    """Rodada 28v (TIL-FUT-069 / TIL-FIX-101): id de PARTIDA CANÔNICA para cada linha. Duas linhas são a mesma partida
    só com: mesmo mandante e mesmo visitante (nomes canônicos; os nomes de `ours` são o mesmo clube), mesma categoria
    (masculino × feminino, principal × base/time B — pela competição e pelos nomes) e horário a até `hours` horas
    (fusos diferentes entre fontes). Mando invertido = outra partida (ida × volta). Duas partidas legítimas do mesmo
    clube no mesmo dia (contra adversários diferentes, ou principal e sub-20) ficam separadas.
    Placar e nome da competição NÃO separam: fontes divergem no nome ("Brasileirão" × "Brazil Serie A") e às vezes no
    placar, e a mesma dupla não joga duas vezes em 36 h na mesma categoria."""
    if rows is None or rows.empty:
        return pd.Series([], dtype=int)
    ours_set = {str(x) for x in ours}
    t = utc_times(rows[when])
    key = [(_side(h, ours_set), _side(a, ours_set),
            _category([h, a], rows[comp].iloc[i] if comp in rows else ""))
           for i, (h, a) in enumerate(zip(rows[home], rows[away]))]
    order = sorted(range(len(rows)), key=lambda i: (key[i], t.iloc[i] if pd.notna(t.iloc[i]) else pd.Timestamp.max.tz_localize("UTC")))
    cid = [0] * len(rows)
    cur, prev = -1, None
    for i in order:
        ti = t.iloc[i]
        if prev is not None and key[i] == key[prev] and pd.notna(ti) and pd.notna(t.iloc[prev]) \
                and (ti - t.iloc[prev]) <= pd.Timedelta(hours=hours):
            cid[i] = cur
        else:
            cur += 1
            cid[i] = cur
        prev = i
    return pd.Series(cid, index=rows.index)


# ------------------------------------------------------------------------------------------- carga do jogador
def _level(m7: float, j7: int, rest: Optional[int], streak: int, last_min: Optional[float]) -> str:
    if m7 >= HIGH_7D or (rest is not None and j7 >= 2 and rest < 3) or (rest is not None and streak >= 4 and rest < 4):
        return "alta"
    if m7 >= MED_7D or (rest is not None and rest <= 2 and (last_min or 0) >= 75):
        return "média"
    return "normal"


def player_load(games: pd.DataFrame, ref_day: Any, role: str = "") -> Dict[str, Any]:
    """`games`: jogos do jogador com colunas `data` e `minutos` (NaN = fonte sem minutos) e, opcional, `estado`:
    'jogou' (minutos conhecidos), 'sem_minutos' (na súmula, minutos não vieram), 'fora' (o jogo do clube foi medido
    e ele não aparece: 0 min) ou 'sem_dado' (jogo do clube sem números por jogador). `ref_day` = dia do próximo jogo
    (ou hoje). Devolve nível, números, cobertura e o porquê."""
    ref = pd.Timestamp(pd.to_datetime(ref_day, errors="coerce"))
    ref = ref.tz_localize(None) if pd.notna(ref) and ref.tzinfo is not None else ref
    ref = ref.normalize() if pd.notna(ref) else ref
    if games is None or games.empty or pd.isna(ref):
        return {"nivel": "sem dado", "porque": "sem jogos recentes na base", "escopo": SCOPE}
    g = games.assign(_d=pd.to_datetime(games["data"], errors="coerce").dt.tz_localize(None).dt.normalize())
    g = g[g["_d"] < ref].sort_values("_d", ascending=False)
    if g.empty:
        return {"nivel": "sem dado", "porque": "sem jogos antes da data de referência", "escopo": SCOPE}
    mins = pd.to_numeric(g["minutos"], errors="coerce")
    est = g["estado"] if "estado" in g else pd.Series(["jogou"] * len(g), index=g.index)
    est = est.where(~(mins.isna() & est.isin(["jogou", "fora"])), "sem_minutos")
    unknown = mins.isna()                      # 'sem_minutos' e 'sem_dado': desconhecido, NUNCA descanso
    in14 = g["_d"] >= ref - pd.Timedelta(days=14)
    in7 = g["_d"] >= ref - pd.Timedelta(days=7)
    cov = {"jogos_14d": int(in14.sum()), "com_minutos": int((in14 & ~unknown).sum()),
           "sem_minutos": int((in14 & unknown).sum()),
           "fora_da_sumula": int((in14 & (est == "fora")).sum())}
    played_rows = g[in14 & (est != "fora")]
    if len(played_rows) and mins.loc[played_rows.index].isna().all() and not (in14 & ~unknown & (mins > 0)).any():
        return {"nivel": "sem dado de minutos", "jogos_14d": int(in14.sum()), "jogos_sem_minutos": cov["sem_minutos"],
                "cobertura": cov, "escopo": SCOPE,
                "porque": f"{int(in14.sum())} jogo(s) em 14 dias, mas a fonte não traz os minutos dele"}
    m7, m14 = float(mins[in7].fillna(0).sum()), float(mins[in14].fillna(0).sum())
    j7 = int((in7 & (mins > 0)).sum())
    played = g[mins > 0]
    rest = int((ref - played["_d"].iloc[0]).days) if len(played) else None
    # descanso só é conhecido se não há jogo com minutos desconhecidos DEPOIS do último jogo medido
    newer_unknown = g[unknown & ((g["_d"] > played["_d"].iloc[0]) if len(played) else True)]
    rest_known = rest is not None and newer_unknown.empty
    last_min = float(played["minutos"].iloc[0]) if len(played) and g.index[0] == played.index[0] else None
    streak = 0
    for v in mins:
        if pd.notna(v) and v >= 75:
            streak += 1
        else:
            break
    gaps = cov["sem_minutos"]
    why = [f"{m7:.0f} min em 7 dias ({j7} jogo(s))", f"{m14:.0f} min em 14 dias"]
    if rest is None:
        why.append("sem jogo com minutos medidos antes da referência")
    elif rest_known:
        why.append(f"{rest} dia(s) de descanso")
    else:
        why.append(f"até {rest} dia(s) de descanso (há jogo depois sem minutos na fonte)")
    lvl_floor = _level(m7, j7, rest if rest_known else None, streak, last_min)
    if gaps:                                 # r28u/r28v: fonte parcial não vira descanso — piso, não total
        why.append(f"{gaps} jogo(s) em 14 dias sem minutos na fonte (os números acima são o PISO: a carga pode ser maior)")
    if cov["fora_da_sumula"]:
        why.append(f"{cov['fora_da_sumula']} jogo(s) do clube em que ele não aparece na súmula (contam 0)")
    if streak >= 2:
        why.append(f"{streak} jogos seguidos com 75+ min")
    partial = bool(gaps) or (rest is not None and not rest_known)
    lvl = lvl_floor if (not partial or lvl_floor == "alta") else "inconclusivo"
    note = ""
    if str(role).upper() == "GK":
        note = "goleiro: minutos pesam pouco na recuperação"
    elif str(role).upper() in RUNNERS and lvl not in ("normal", "inconclusivo"):
        note = "posição de muita corrida — o limiar é o mesmo para todas as posições, a posição só contextualiza"
    out = {"nivel": lvl, "min_7d": round(m7), "min_14d": round(m14), "jogos_7d": j7,
           "descanso_dias": rest if rest_known else None, "descanso_max_dias": rest if not rest_known else None,
           "sequencia_75": streak, "jogos_sem_minutos": gaps, "cobertura": cov, "parcial": partial,
           "piso": lvl_floor if partial else None, "referencia": ref.strftime("%Y-%m-%d"), "escopo": SCOPE,
           "porque": " · ".join(why) + (f" ({note})" if note else ""),
           "premissa": "regra de minutos e descanso (não mede distância, sprints nem lesão)"}
    if lvl == "inconclusivo":
        out["porque"] = f"dados parciais — pelo menos carga {lvl_floor} · " + out["porque"]
    return out


def coverage_text(r: Dict[str, Any]) -> str:
    c = r.get("cobertura") or {}
    if not c:
        return "—"
    s = f"{c.get('com_minutos', 0)}/{c.get('jogos_14d', 0)} jogos de 14 dias com minutos"
    if c.get("sem_minutos"):
        s += f" · {c['sem_minutos']} sem minutos"
    if c.get("fora_da_sumula"):
        s += f" · {c['fora_da_sumula']} fora da súmula"
    return s


def team_loads(db, team_names: Sequence[str], ref_day: Any, roles: Optional[Dict[str, str]] = None,
               canon: Optional[Dict[str, str]] = None, days: int = 21) -> Dict[str, Dict[str, Any]]:
    """Carga de cada jogador do time pelos jogos dos últimos `days` dias antes de `ref_day` — só os jogos DESTE clube
    na base (escopo declarado em cada resultado). Cada partida conta uma vez, mesmo vinda de várias fontes."""
    ref = reference_day(ref_day) if isinstance(ref_day, str) else pd.to_datetime(ref_day, errors="coerce")
    if ref is None or pd.isna(ref) or not team_names:
        return {}
    ref = pd.Timestamp(ref).normalize()
    names = list(team_names)
    ph = ",".join("?" * len(names))
    start = (ref - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    stop = ref.strftime("%Y-%m-%d")
    try:
        from src.data_hub.gender import comp_sql

        gsql = comp_sql(names, "m")                # masculino × feminino, principal × base nunca se misturam
    except Exception:                              # noqa: BLE001
        gsql = ""
    try:
        with db.connect() as conn:
            games = pd.read_sql_query(
                f"SELECT m.match_id, m.match_date AS data, m.home_team_name AS home, m.away_team_name AS away, "
                f"m.competition_name AS competition FROM matches m WHERE (m.home_team_name IN ({ph}) OR "
                f"m.away_team_name IN ({ph})) AND m.match_date >= ? AND m.match_date < ?{gsql}", conn,
                params=names + names + [start, stop])
            d = pd.read_sql_query(
                f"SELECT p.match_id, p.player_name AS jogador, p.minutes AS minutos FROM match_player_stats p "
                f"JOIN matches m ON m.match_id = p.match_id WHERE p.team_name IN ({ph}) AND m.match_date >= ? "
                f"AND m.match_date < ?{gsql}", conn, params=names + [start, stop])
    except Exception:
        return {}
    if games.empty or d.empty:
        return {}
    games = games.drop_duplicates("match_id").reset_index(drop=True)
    games["fx"] = fixture_clusters(games, names).values
    fx_of = dict(zip(games["match_id"], games["fx"]))
    fx_day = games.groupby("fx")["data"].min()
    if canon:
        d["jogador"] = d["jogador"].map(lambda x: canon.get(x, x))
    d["fx"] = d["match_id"].map(fx_of)
    d = d.dropna(subset=["fx"])
    d["minutos"] = pd.to_numeric(d["minutos"], errors="coerce")
    # mesma partida de várias fontes: uma linha por jogador e PARTIDA CANÔNICA, a com mais minutos conhecidos
    d = d.sort_values("minutos", ascending=False, na_position="last").drop_duplicates(["jogador", "fx"])
    measured = set(d.loc[d["minutos"].notna(), "fx"])       # partidas em que a fonte trouxe minutos de alguém do time
    out: Dict[str, Dict[str, Any]] = {}
    for p, grp in d.groupby("jogador"):
        rows: List[Dict[str, Any]] = []
        have = dict(zip(grp["fx"], grp["minutos"]))
        for fx, day in fx_day.items():
            if fx in have:
                v = have[fx]
                rows.append({"data": day, "minutos": v, "estado": "jogou" if pd.notna(v) else "sem_minutos"})
            elif fx in measured:
                rows.append({"data": day, "minutos": 0.0, "estado": "fora"})
            else:
                rows.append({"data": day, "minutos": float("nan"), "estado": "sem_dado"})
        out[p] = player_load(pd.DataFrame(rows), ref, (roles or {}).get(p, ""))
    return out


LEVEL_ORDER = {"alta": 0, "média": 1, "inconclusivo": 2, "normal": 3, "sem dado de minutos": 4, "sem dado": 5}
LEVEL_ICON = {"alta": "🔴", "média": "🟠", "inconclusivo": "❔", "normal": "🟢", "sem dado de minutos": "⚪", "sem dado": "⚪"}
LIMITS = ("Prontidão pelos MINUTOS e dias de descanso nos jogos da base. Não mede distância, sprints, GPS, sono, "
          "esforço percebido nem lesão — não é diagnóstico médico nem previsão de lesão, e não mexe na nota, na chance "
          "de começar nem nas probabilidades do jogo. Escopo: só os " + SCOPE + ". Limiar igual para todas as "
          "posições. Jogo sem minutos na fonte deixa a leitura INCONCLUSIVA (nunca vira descanso).")


def load_rows(players: pd.DataFrame, only: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Rodada 28u (TIL-FUT-049/SQUAD-062): tabela de prontidão para a tela — carga, ícone e porquê de cada atleta,
    da mais alta para a sem dado. `only`: limita aos nomes (ex.: o XI provável). r28v: coluna de cobertura."""
    if players is None or players.empty or "carga" not in players:
        return pd.DataFrame(columns=["Jogador", "Carga", "Cobertura", "Por quê"])
    d = players if only is None else players[players["nome"].isin(list(only))]
    d = d.assign(_o=d["carga"].map(lambda x: LEVEL_ORDER.get(str(x), 9))).sort_values(["_o", "nome"])
    cov = d["carga_cobertura"] if "carga_cobertura" in d else pd.Series(["—"] * len(d), index=d.index)
    return pd.DataFrame({"Jogador": d["nome"].values,
                         "Carga": [f"{LEVEL_ICON.get(str(c), '⚪')} {c}" for c in d["carga"]],
                         "Cobertura": cov.fillna("—").values,
                         "Por quê": d.get("carga_porque", pd.Series([""] * len(d))).fillna("").values})
