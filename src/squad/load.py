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

Rodada 29 (carga × disponibilidade em 5 camadas — `readiness`): o `nivel` acima continua sendo a EXPOSIÇÃO pela régua
única; por cima dele, cinco leituras SEPARADAS e rotuladas:
  1. Exposição — minutos e jogos em 7/14/28 dias, descanso antes do jogo, jogos com prorrogação, competições diferentes;
  2. Fadiga potencial — só REGRA DECLARADA por setor (goleiro tolera mais: 360 min em 7 dias ou < 48 h; linha:
     270 min em 7 dias ou < 72 h depois de 60+ min). Premissa editorial, não validada como preditor;
  3. Recuperação estimada — pelo calendário (dias desde o último jogo), sempre rotulada ESTIMATIVA;
  4. Disponibilidade observada — ausência/lesão/suspensão que as FONTES publicaram (nunca deduzida dos minutos);
  5. Incerteza — jogos sem minutos na fonte ou descanso desconhecido = INCONCLUSIVO.
O alerta é sempre de prontidão ("acumulou carga elevada em período curto; projeção com maior incerteza; avaliar
rotação") — NUNCA previsão de lesão. Não usamos ACWR: a literatura mostra que a razão aguda:crônica tem problemas
conceituais e estatísticos como preditor de lesão (Impellizzeri et al., IJSPP 2020; Lolli et al., BJSM 2019) —
detalhes em docs/r29/tatico_carga.md.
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
    in28 = g["_d"] >= ref - pd.Timedelta(days=28)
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
    m28 = float(mins[in28].fillna(0).sum())
    j7 = int((in7 & (mins > 0)).sum())
    j14, j28 = int((in14 & (mins > 0)).sum()), int((in28 & (mins > 0)).sum())
    extra = int((in28 & (mins > 95)).sum())               # 96+ min jogados = prorrogação (acréscimos não contam)
    comps = sorted({str(c) for c in g.loc[in28 & (mins > 0), "competicao"].dropna() if str(c).strip()}) \
        if "competicao" in g else []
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
    out = {"nivel": lvl, "min_7d": round(m7), "min_14d": round(m14), "min_28d": round(m28), "jogos_7d": j7,
           "jogos_14d_jogados": j14, "jogos_28d": j28, "prorrogacoes_28d": extra, "competicoes_28d": comps,
           "jogos_sem_minutos_28d": int((in28 & unknown).sum()), "ultimo_min": last_min,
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
               canon: Optional[Dict[str, str]] = None, days: int = 28) -> Dict[str, Dict[str, Any]]:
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
    fx_comp = games.groupby("fx")["competition"].first()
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
                rows.append({"data": day, "minutos": v, "estado": "jogou" if pd.notna(v) else "sem_minutos",
                             "competicao": fx_comp.get(fx)})
            elif fx in measured:
                rows.append({"data": day, "minutos": 0.0, "estado": "fora", "competicao": fx_comp.get(fx)})
            else:
                rows.append({"data": day, "minutos": float("nan"), "estado": "sem_dado", "competicao": fx_comp.get(fx)})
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


# ============================================================== rodada 29: as 5 camadas de prontidão (readiness)
SECTOR_OF = {"GK": "goleiro", "CB": "zaga", "SW": "zaga", "LCB": "zaga", "RCB": "zaga",
             "LB": "laterais", "RB": "laterais", "LWB": "laterais", "RWB": "laterais",
             "DM": "meio", "CDM": "meio", "CM": "meio", "AM": "meio", "CAM": "meio", "LM": "meio", "RM": "meio",
             "LW": "ataque", "RW": "ataque", "ST": "ataque", "CF": "ataque", "SS": "ataque", "LF": "ataque", "RF": "ataque"}
SECTOR_PT = {"goleiro": "goleiro", "zaga": "zagueiro", "laterais": "lateral/ala", "meio": "meio-campo",
             "ataque": "ataque", "": "função não informada"}
# Premissas EDITORIAIS por setor (declaradas, ajustáveis, não validadas como preditor de lesão). A linha usa o limiar
# de congestionamento da literatura de calendário (≤ 4 dias entre jogos ↑ lesões musculares — Bengtsson et al.,
# BJSM 2013; 72–96 h bastam para o rendimento mas não para o risco — Dupont et al., AJSM 2010). Goleiro corre muito
# menos em alta intensidade: tolera mais minutos e menos descanso antes de a regra disparar.
FATIGUE_RULES = {
    "goleiro":  {"min_7d": 360, "descanso_min_dias": 2, "jogos_7d": 4},
    "zaga":     {"min_7d": 270, "descanso_min_dias": 3, "jogos_7d": 3},
    "laterais": {"min_7d": 270, "descanso_min_dias": 3, "jogos_7d": 3},
    "meio":     {"min_7d": 270, "descanso_min_dias": 3, "jogos_7d": 3},
    "ataque":   {"min_7d": 270, "descanso_min_dias": 3, "jogos_7d": 3},
    "":         {"min_7d": 270, "descanso_min_dias": 3, "jogos_7d": 3},
}
LAST_GAME_HEAVY = 60          # descanso curto só pesa se o último jogo foi de 60+ min
FORBIDDEN = ("vai se lesionar", "lesão certa", "vai se machucar", "vai machucar", "certamente se lesiona",
             "risco de lesão de", "probabilidade de lesão", "lesão iminente")
ALERT_TEXT = "acumulou carga elevada em período curto; projeção com maior incerteza; avaliar rotação"


def sector(role: Any) -> str:
    """Setor da função (goleiro, zaga, laterais, meio, ataque); vazio = função não informada."""
    r = str(role or "").strip().upper()
    if not r or r in ("NAN", "NONE"):
        return ""
    if r in SECTOR_OF:
        return SECTOR_OF[r]
    try:
        from src.squad.positions import classify

        c = classify(r)
        code = c[0] if isinstance(c, (tuple, list)) and c else c
        return SECTOR_OF.get(str(code or "").upper(), "")
    except Exception:                                  # noqa: BLE001
        return ""


def safe_text(t: str) -> str:
    """Barreira final: nenhum texto de carga pode prometer lesão."""
    low = str(t).lower()
    for f in FORBIDDEN:
        if f in low:
            raise ValueError(f"texto de carga com previsão de lesão: {f!r}")
    return t


def readiness(load: Dict[str, Any], role: Any = "", availability: Any = None) -> Dict[str, Any]:
    """Rodada 29: as 5 camadas SEPARADAS de um atleta a partir do resultado de `player_load`.
    `availability` = o que as fontes publicaram (lesão/suspensão/dúvida); vazio = nada publicado (≠ disponível
    confirmado). Nunca diz que alguém vai se lesionar."""
    load = load or {}
    sec = sector(role)
    rule = FATIGUE_RULES.get(sec, FATIGUE_RULES[""])
    lvl = str(load.get("nivel") or "sem dado")
    # 1. Exposição
    if lvl in ("sem dado", "sem dado de minutos"):
        expo = {"texto": "sem minutos medidos na janela", "medido": False}
    else:
        bits = [f"{load.get('min_7d', 0)} min/{load.get('jogos_7d', 0)} jogo(s) em 7 dias",
                f"{load.get('min_14d', 0)} min/{load.get('jogos_14d_jogados', 0)} em 14",
                f"{load.get('min_28d', 0)} min/{load.get('jogos_28d', 0)} em 28"]
        if load.get("descanso_dias") is not None:
            bits.append(f"{load['descanso_dias']} dia(s) de descanso antes do jogo")
        elif load.get("descanso_max_dias") is not None:
            bits.append(f"até {load['descanso_max_dias']} dia(s) de descanso (há jogo sem minutos depois)")
        if load.get("prorrogacoes_28d"):
            bits.append(f"{load['prorrogacoes_28d']} jogo(s) com prorrogação")
        comps = load.get("competicoes_28d") or []
        if len(comps) >= 2:
            bits.append(f"{len(comps)} competições diferentes ({', '.join(comps[:3])})")
        expo = {"texto": " · ".join(bits), "medido": True}
    # 5. Incerteza (antes da fadiga: decide se a regra pode concluir algo)
    unk = int(load.get("jogos_sem_minutos_28d") or load.get("jogos_sem_minutos") or 0)
    if lvl in ("sem dado", "sem dado de minutos"):
        unc = {"nivel": "inconclusivo", "texto": "a fonte não traz os minutos dele — leitura INCONCLUSIVA (não é descanso)"}
    elif load.get("parcial") or unk:
        unc = {"nivel": "alta", "texto": f"{unk} jogo(s) sem minutos na fonte e/ou descanso desconhecido — os números "
                                           "são o PISO; a carga real pode ser maior"}
    else:
        unc = {"nivel": "baixa", "texto": "minutos de todos os jogos da janela medidos (só jogos deste clube na base)"}
    # 2. Fadiga potencial (regra declarada por setor)
    m7, j7 = float(load.get("min_7d") or 0), int(load.get("jogos_7d") or 0)
    rest = load.get("descanso_dias")
    last = load.get("ultimo_min")
    hits = []
    if m7 >= rule["min_7d"]:
        hits.append(f"{m7:.0f} min em 7 dias (regra do setor: {rule['min_7d']}+)")
    if j7 >= rule["jogos_7d"]:
        hits.append(f"{j7} jogos em 7 dias (regra: {rule['jogos_7d']}+)")
    if rest is not None and rest < rule["descanso_min_dias"] and (last or 0) >= LAST_GAME_HEAVY:
        hits.append(f"{rest} dia(s) de descanso depois de {last:.0f} min (regra: menos de "
                    f"{rule['descanso_min_dias'] * 24} h)")
    if unc["nivel"] == "inconclusivo":
        fat = {"nivel": "inconclusivo", "texto": "sem minutos — a regra não pode ser aplicada"}
    elif hits:
        fat = {"nivel": "sinal", "texto": "; ".join(hits)}
    elif unc["nivel"] == "alta":
        fat = {"nivel": "inconclusivo", "texto": "nenhuma regra disparou no PISO medido, mas faltam minutos na fonte"}
    else:
        fat = {"nivel": "sem sinal", "texto": "nenhuma regra do setor disparou"}
    if sec == "goleiro" and m7 >= 240 and not hits:
        fat["texto"] += " (goleiro: régua própria — corre muito menos em alta intensidade que a linha)"
    # 3. Recuperação estimada (calendário)
    if rest is None:
        rec = {"nivel": "desconhecida", "texto": "dias de descanso desconhecidos"}
    elif rest >= 4:
        rec = {"nivel": "completa (estim.)", "texto": f"{rest} dias desde o último jogo — ESTIMATIVA pelo calendário"}
    elif rest == 3:
        rec = {"nivel": "parcial (estim.)", "texto": "3 dias (~72 h) — ESTIMATIVA pelo calendário"}
    else:
        rec = {"nivel": "curta (estim.)", "texto": f"{rest} dia(s) — ESTIMATIVA pelo calendário"}
    # 4. Disponibilidade observada
    av = str(availability or "").strip()
    if av and av.lower() not in ("nan", "none", "false", "0"):
        disp = {"nivel": "ausência publicada", "texto": f"fonte publicou: {av}"}
    else:
        disp = {"nivel": "nada publicado", "texto": "nenhuma ausência publicada pelas fontes (não é confirmação de que está 100%)"}
    # alerta (prontidão, nunca lesão)
    alert = ""
    if fat["nivel"] == "sinal":
        alert = ALERT_TEXT
    elif fat["nivel"] == "inconclusivo" and unc["nivel"] != "inconclusivo" and lvl in ("alta", "média", "inconclusivo"):
        alert = "minutos incompletos na fonte em período com jogos; projeção com maior incerteza"
    out = {"setor": sec, "setor_pt": SECTOR_PT.get(sec, sec), "exposicao": expo, "fadiga": fat, "recuperacao": rec,
           "disponibilidade": disp, "incerteza": unc, "alerta": alert,
           "regra": rule, "premissa": "regras declaradas por setor (premissa editorial); não é diagnóstico nem previsão de lesão"}
    for k in ("exposicao", "fadiga", "recuperacao", "disponibilidade", "incerteza"):
        safe_text(out[k]["texto"])
    safe_text(alert)
    return out


def readiness_rows(players: pd.DataFrame, only: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Tabela das 5 camadas para a tela (uma linha por atleta, sinal de fadiga primeiro)."""
    cols = ["Jogador", "Setor", "Exposição", "Fadiga potencial", "Recuperação (estimativa)", "Disponibilidade",
            "Incerteza", "Alerta"]
    if players is None or players.empty or "prontidao" not in players:
        return pd.DataFrame(columns=cols)
    d = players if only is None else players[players["nome"].isin(list(only))]
    order = {"sinal": 0, "inconclusivo": 1, "sem sinal": 2}
    recs = []
    for nm, r in zip(d["nome"], d["prontidao"]):
        r = r if isinstance(r, dict) else {}
        if not r:
            continue
        recs.append((order.get(r["fadiga"]["nivel"], 3), str(nm), {
            "Jogador": nm, "Setor": r.get("setor_pt", ""), "Exposição": r["exposicao"]["texto"],
            "Fadiga potencial": f"{r['fadiga']['nivel']} — {r['fadiga']['texto']}",
            "Recuperação (estimativa)": r["recuperacao"]["nivel"], "Disponibilidade": r["disponibilidade"]["texto"],
            "Incerteza": r["incerteza"]["nivel"], "Alerta": r.get("alerta") or "—"}))
    recs.sort(key=lambda x: (x[0], x[1]))
    return pd.DataFrame([x[2] for x in recs], columns=cols)


READINESS_LIMITS = ("Cinco leituras separadas: EXPOSIÇÃO (minutos e jogos medidos), FADIGA POTENCIAL (regra declarada "
                    "por setor — goleiro 360 min em 7 dias ou < 48 h; linha 270 min ou < 72 h depois de 60+ min), "
                    "RECUPERAÇÃO (estimativa pelo calendário), DISPONIBILIDADE (só o que as fontes publicaram) e "
                    "INCERTEZA (jogo sem minutos = inconclusivo). Não usamos a razão aguda:crônica (ACWR) — a "
                    "literatura desaconselha como preditor de lesão (Impellizzeri et al., 2020). Alerta = avaliar "
                    "rotação, nunca previsão de lesão.")
