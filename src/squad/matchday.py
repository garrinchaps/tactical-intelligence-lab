"""
Inteligência de jogo (v36, rodada 3) — escalação provável, melhor escalação e leitura do adversário com dados REAIS
recentes: elenco atual e lesões (ESPN `espn_rosters`), escalações dos últimos jogos com posição e lado
(`match_lineups`), números por jogador (`match_player_stats`) e cartões (`match_timeline`).

Regras honestas:
* "Provável" = quem começou jogando nos últimos jogos, na posição em que jogou, tirando lesionados (ESPN) e suspensos
  (vermelho no último jogo). Não é notícia de treino: quando a escalação oficial sai (≈1 h antes), a ESPN publica.
* "Melhor" = nota do laboratório por jogador (titularidade recente + gols/assistências + valor de mercado quando há)
  com encaixe na posição; cada escolha vem com o PORQUÊ.
* Sem dado do jogador, ele não ganha nota inventada: entra com nota baixa e o motivo "sem jogos recentes".
"""

from __future__ import annotations

from src.data_hub.gender import comp_sql
import json
from collections import Counter
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from src.data_lake.ids import letters

ESPN_ROLE = {"G": "GK", "GK": "GK", "CD": "CB", "CD-L": "CB", "CD-R": "CB", "CB": "CB", "LB": "LB", "RB": "RB",
             "LWB": "LWB", "RWB": "RWB", "DM": "DM", "CDM": "DM", "CM": "CM", "CM-L": "CM", "CM-R": "CM", "AM": "AM",
             "AM-L": "LW", "AM-R": "RW", "LM": "LM", "RM": "RM", "LW": "LW", "RW": "RW", "F": "ST", "CF": "ST",
             "CF-L": "ST", "CF-R": "ST", "LF": "LW", "RF": "RW", "D": "CB", "M": "CM"}
SIDE = {"LB": "esquerda", "LWB": "esquerda", "LM": "esquerda", "LW": "esquerda", "RB": "direita", "RWB": "direita",
        "RM": "direita", "RW": "direita"}
SECTOR = {"GK": "gol", "CB": "defesa", "LB": "defesa", "RB": "defesa", "LWB": "defesa", "RWB": "defesa", "DM": "meio",
          "CM": "meio", "AM": "meio", "LM": "meio", "RM": "meio", "LW": "ataque", "RW": "ataque", "ST": "ataque"}



def _rpt(role) -> str:
    """Rodada 27o-b: nome da posição em minúsculas; posição vazia (NaN) não quebra a tela ("float has no lower")."""
    if not isinstance(role, str) or not role.strip():
        return "posição não informada"
    from src.squad.formations import ROLE_PT

    return str(ROLE_PT.get(role, role)).lower()

def _names_sql(names: Sequence[str]) -> Tuple[str, list]:
    return ",".join("?" * len(names)), list(names)


def fotmob_roster(db, team_names: Sequence[str], fetch: bool = True) -> pd.DataFrame:
    """
    Rodada 8: elenco ATUAL pela FotMob (inscritos hoje no clube, com lesão) — mais em dia que o cadastro do
    Transfermarkt (dataset aberto atrasado) e que "quem jogou nos últimos 180 dias" (inclui quem já saiu e esquece quem
    acabou de chegar). Mesmas colunas do elenco da ESPN. Vazio se a FotMob não conhece o clube ou está desligada.
    """
    try:
        from src.data_hub.sources.fotmob import FotmobProvider

        prov = FotmobProvider(db)
        from src.ui import bg_fetch

        if fetch and bg_fetch.in_ui():
            # rodada 27f: na tela usa o elenco já guardado (até de dias atrás) e renova em segundo plano
            rows = prov.roster(list(team_names), fetch=False)
            if getattr(prov, "enabled", False):   # rodada 28r: FotMob fechada (401) → nada de "baixando…" eterno
                bg_fetch.schedule("roster:" + "|".join(sorted(team_names)),
                                  lambda: prov.roster(list(team_names), fetch=True), cooldown_s=6 * 3600)
        else:
            rows = prov.roster(list(team_names), fetch=fetch)
    except Exception:
        rows = []
    if not rows:
        return pd.DataFrame()
    r = pd.DataFrame(rows)
    r["position"] = r["position"].fillna("").astype(str).str.split(",").str[0].str.strip()
    r["lesao"] = r["injury"].fillna("").astype(str)
    r["fonte"] = "FotMob"
    from src.squad.injury_status import annotate      # rodada 28t (TIL-008): previsão vencida não é desfalque ativo

    r = annotate(r, "fetched_at")
    from src.data_hub.gender import drop_women_players     # rodada 20: elenco feminino de mesmo nome não entra

    return drop_women_players(r, db, team_names, col="name")


def roster(db, team_names: Sequence[str]) -> pd.DataFrame:
    """Elenco atual com lesões: FotMob (rodada 8) e, se ela não tiver o clube, ESPN (`--only espn_elencos`)."""
    fm = fotmob_roster(db, team_names)
    if not fm.empty:
        return fm
    ph, ps = _names_sql(team_names)
    try:
        with db.connect() as conn:
            r = pd.read_sql_query(f"SELECT * FROM espn_rosters WHERE team IN ({ph})", conn, params=ps)
    except Exception:
        return pd.DataFrame()
    if r.empty:
        return r
    r["fonte"] = "ESPN"

    def inj(js):
        try:
            v = json.loads(js or "[]")
        except Exception:
            return ""
        if not v:
            return ""
        x = v[0]
        return (x.get("status") or x.get("type", {}).get("description") or "lesionado") + \
            (f" — {x['details']['type']}" if isinstance(x.get("details"), dict) and x["details"].get("type") else "")
    r = r.assign(lesao=r["injuries"].map(inj))
    from src.squad.injury_status import annotate

    return annotate(r, "fetched_at")


def recent_lineups(db, team_names: Sequence[str], n: int = 10) -> pd.DataFrame:
    """Escalações dos últimos `n` jogos do time que têm escalação (titulares e reservas, com posição e formação)."""
    ph, ps = _names_sql(team_names)
    q = (f"SELECT l.match_id, m.match_date AS data, m.home_team_name, m.away_team_name, m.home_score, m.away_score, "
         f"m.competition_name, l.team_name, l.player_name AS jogador, l.position AS pos, l.is_starter AS titular, l.formation "
         f"FROM match_lineups l JOIN matches m ON m.match_id = l.match_id WHERE l.team_name IN ({ph}) AND m.match_id IN ("
         f"SELECT DISTINCT l2.match_id FROM match_lineups l2 JOIN matches m2 ON m2.match_id = l2.match_id "
         f"WHERE l2.team_name IN ({ph}){comp_sql(team_names, 'm2')} ORDER BY m2.match_date DESC LIMIT {int(n) * 2})")
    try:
        with db.connect() as conn:
            lu = pd.read_sql_query(q, conn, params=ps * 2)
    except Exception:
        return pd.DataFrame()
    if lu.empty:
        return lu
    # rodada 5: posição PRECISA × genérica por fonte, LM/RM da ESPN pelo desenho, mesmo jogo de 2 fontes conta 1 vez
    from src.squad.positions import resolve_lineups

    lu = resolve_lineups(lu)
    keep = lu.drop_duplicates("match_id").sort_values("data", ascending=False, kind="stable")["match_id"].head(int(n))
    lu = lu[lu["match_id"].isin(set(keep))].copy()
    lu["adversario"] = [a if h in team_names else h for h, a in zip(lu["home_team_name"], lu["away_team_name"])]
    return lu.sort_values("data", ascending=False)


def _fold(name: str) -> str:
    import unicodedata

    t = unicodedata.normalize("NFKD", letters(name)).encode("ascii", "ignore").decode().lower()
    return " ".join(t.replace("-", " ").replace(".", " ").split())


def canonical_names(names: Sequence[str], roster_names: Sequence[str]) -> Dict[str, str]:
    """
    Nome de cada fonte → um nome só. Regras (nunca junta dois atletas diferentes por palpite):
      1. igual sem acento/maiúscula ("Konate" = "Konaté", "Van Dijk" = "van Dijk");
      2. todas as palavras de um estão no outro e só existe UM candidato ("Alisson" ⊂ "Alisson Becker");
      3. inicial + sobrenome ("V. van Dijk") com um único candidato.
    Preferência pelo nome do elenco atual (ESPN); sem elenco, pelo nome mais longo entre as fontes.
    """
    pool = list(dict.fromkeys([n for n in roster_names if n] + [n for n in names if n]))
    folded = {n: _fold(n) for n in pool}
    out: Dict[str, str] = {}
    targets = list(dict.fromkeys(roster_names)) or sorted(set(names), key=lambda n: -len(n))
    tok = {t: set(folded.get(t, _fold(t)).split()) for t in targets}
    for n in names:
        f = folded[n]
        same = [t for t in targets if folded.get(t, _fold(t)) == f]
        if same:
            out[n] = same[0]
            continue
        a = set(f.split())
        sub = [t for t in targets if t != n and tok[t] and (a <= tok[t] or tok[t] <= a) and len(a & tok[t]) >= 1
               and (len(a) > 1 or len(tok[t]) > 1)]
        if len(sub) == 1:
            out[n] = sub[0]
            continue
        parts = f.split()
        if len(parts) >= 2 and len(parts[0]) == 1:
            ini = [t for t in targets if folded.get(t, _fold(t)).split()[-1:] == parts[-1:] and
                   folded.get(t, _fold(t)).startswith(parts[0])]
            if len(ini) == 1:
                out[n] = ini[0]
    return out


# rodada 28v (TIL-DATA-095): AUSENTE ≠ ZERO. Cada número por jogador tem um ESTADO:
OBSERVED_ZERO = "zero observado"            # a fonte mandou a chave com 0
OBSERVED_NONZERO = "observado"              # a fonte mandou a chave com valor > 0
NOT_PROVIDED = "não fornecido"              # a chave não veio (a fonte não publica ou não mandou neste jogo)
SOURCE_ERROR = "erro na fonte"              # JSON ilegível ou valor que não é número
# campo da tela → chaves aceitas, na ordem (ESPN em camelCase; a FotMob grava cartões em snake_case)
PLAYER_STAT_KEYS: Dict[str, Tuple[str, ...]] = {
    "gols": ("totalGoals",), "assistencias": ("goalAssists",), "finalizacoes": ("totalShots",),
    "no_alvo": ("shotsOnTarget",), "faltas": ("foulsCommitted",), "amarelos": ("yellowCards", "yellow_cards"),
    "vermelhos": ("redCards", "red_cards"), "defesas": ("saves",),
}


def stat_state(stats: Any, field: str) -> Tuple[Optional[float], str]:
    """(valor, estado) de um campo de `PLAYER_STAT_KEYS` num `stats_json` já lido. `stats` que não é dict = erro na
    fonte. Nunca devolve 0 para chave ausente: zero só quando a fonte mandou zero."""
    if not isinstance(stats, dict):
        return None, SOURCE_ERROR
    for k in PLAYER_STAT_KEYS[field]:
        if k in stats:
            v = stats[k]
            if v is None:
                return None, NOT_PROVIDED
            if isinstance(v, bool):
                return None, SOURCE_ERROR
            try:
                x = float(v)
            except (TypeError, ValueError):
                return None, SOURCE_ERROR
            if x != x:
                return None, NOT_PROVIDED
            return x, (OBSERVED_ZERO if x == 0 else OBSERVED_NONZERO)
    return None, NOT_PROVIDED


def _known_int(row: Any, col: str) -> Optional[int]:
    """Número inteiro registrado ou None (sem linha, sem coluna ou NaN) — nunca 0 por falta de dado."""
    if row is None:
        return None
    try:
        v = row[col]
    except (KeyError, IndexError, TypeError):
        return None
    try:
        return None if v is None or v != v else int(v)
    except (TypeError, ValueError):
        return None


def _production_component(df: pd.DataFrame, games: int, gcol: str, acol: str
                          ) -> Tuple[List[Optional[float]], List[str]]:
    """Produção (0–1) por jogador = min((gols + 0,7·assist.)/jogos ÷ 0,5; 1), só com os DOIS campos registrados.
    Ausentes: mediana do elenco quando ≥ 5 jogadores e ≥ 50% dos titulares da janela têm o dado; senão None para
    todos (o componente sai da conta). Devolve (valores, observação para o porquê)."""
    g = pd.to_numeric(df[gcol], errors="coerce") if gcol in df else pd.Series(np.nan, index=df.index)
    a = pd.to_numeric(df[acol], errors="coerce") if acol in df else pd.Series(np.nan, index=df.index)
    obs = g.notna() & a.notna()
    val = ((g + 0.7 * a) / max(games, 1) / 0.5).clip(upper=1.0)
    starters = pd.to_numeric(df.get("titular_temporada", pd.Series(0, index=df.index)), errors="coerce").fillna(0) > 0
    n_obs = int(obs.sum())
    st_cov = float(obs[starters].mean()) if starters.any() else 0.0
    if n_obs >= 5 and st_cov >= 0.5:
        med = float(val[obs].median())
        out = [float(x) if o else med for x, o in zip(val, obs)]
        note = ["" if o else " · gols/assistências sem registro na fonte: produção = mediana do elenco (peso neutro)"
                for o in obs]
        return out, note
    note = " · gols/assistências com pouca cobertura na fonte: produção fora da conta para todos"
    return [None] * len(df), [note if n_obs else " · sem gols/assistências registrados na fonte" for _ in obs]


def recent_player_stats(db, match_ids: Sequence[int], team_names: Sequence[str],
                        canon: Optional[Dict[str, str]] = None) -> pd.DataFrame:
    """
    Soma por jogador dos números dos jogos `match_ids` (gols, assistências, chutes, no alvo, faltas, amarelos,
    vermelhos, defesas). Rodada 28v (TIL-DATA-095): campo que a fonte não mandou fica VAZIO (NaN), nunca 0 — a soma só
    existe quando ao menos um jogo trouxe o campo. Colunas de cobertura: `jogos_com_numeros` (linhas com JSON legível),
    `json_invalido` (linhas ilegíveis) e `cob_<campo>` (em quantos jogos o campo veio).
    """
    if not match_ids:
        return pd.DataFrame()
    ph, ps = _names_sql([int(x) for x in match_ids])
    th, ts = _names_sql(team_names)
    try:
        with db.connect() as conn:
            d = pd.read_sql_query(f"SELECT match_id, player_name, stats_json FROM match_player_stats "
                                  f"WHERE match_id IN ({ph}) AND team_name IN ({th})", conn, params=ps + ts)
    except Exception:
        return pd.DataFrame()
    rows = []
    for r in d.itertuples():
        try:
            s = json.loads(r.stats_json) if r.stats_json else {}
        except Exception:
            s = None                                      # ilegível: erro, não "zero em tudo"
        if not isinstance(s, dict):
            s = None
        row: Dict[str, Any] = {"jogador": r.player_name, "jogos_com_numeros": 0.0 if s is None else 1.0,
                               "json_invalido": 1.0 if s is None else 0.0}
        for field in PLAYER_STAT_KEYS:
            v, state = stat_state(s, field)
            row[field] = v if v is not None else np.nan
            row["cob_" + field] = 1.0 if state in (OBSERVED_ZERO, OBSERVED_NONZERO) else 0.0
        rows.append(row)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if canon is not None:
        extra = canonical_names([n for n in df["jogador"].unique() if n not in canon], list(dict.fromkeys(canon.values())))
        m = {**canon, **extra}
        df["jogador"] = df["jogador"].map(lambda x: m.get(x, x))
    num = [c for c in df.columns if c != "jogador"]
    df[num] = df[num].astype(float)
    g = df.groupby("jogador")
    out = g[list(PLAYER_STAT_KEYS)].sum(min_count=1)              # tudo ausente continua ausente
    cov = g[[c for c in num if c not in PLAYER_STAT_KEYS]].sum()
    return out.join(cov).reset_index()


def suspensions(db, last_match_id: Optional[int], team_names: Sequence[str],
                target_competition: Optional[str] = None) -> Dict[str, str]:
    """Expulsão só é aplicada à mesma competição do próximo jogo; competição desconhecida usa a do último jogo."""
    if not last_match_id:
        return {}
    th, ts = _names_sql(team_names)
    try:
        with db.connect() as conn:
            meta = conn.execute("SELECT competition_name FROM matches WHERE match_id = ?", (int(last_match_id),)).fetchone()
            last_comp = str(meta[0] or "") if meta else ""
            active_comp = str(target_competition or last_comp).strip()
            if target_competition and last_comp and active_comp.casefold() != last_comp.casefold():
                return {}
            r = conn.execute(f"SELECT player_name FROM match_timeline WHERE match_id = ? AND team_name IN ({th}) "
                             f"AND event_type LIKE '%Red%'", [int(last_match_id)] + ts).fetchall()
    except Exception:
        return {}
    return {p[0]: f"suspenso (expulso no último jogo de {active_comp or 'competição não identificada'})" for p in r if p[0]}


def player_table(db, team_names: Sequence[str], n: int = 10, tm_values: Optional[pd.DataFrame] = None,
                 season_games: int = 40, target_competition: Optional[str] = None,
                 ref_day: Optional[str] = None) -> Dict[str, Any]:
    """
    Tabela por jogador com conceitos SEPARADOS (v36, avaliação 2.0):
      qualidade (0–10)  = temporada: fatia de jogos como titular + gols/assistências por jogo (+ valor de mercado, só
                          como desempate, quando existe) — sem lances do Brasileirão nas fontes abertas, é o melhor sinal;
      fase (0–10)       = últimos 5 jogos (titularidade + produção);
      prob_titular (%)  = 50% temporada + 35% últimos 5 + 15% último jogo — quem é titular da temporada e só não jogou o
                          último (ex.: poupado) continua provável;
      disponivel        = sem lesão (ESPN) e sem suspensão (vermelho no último jogo ou acúmulo de amarelos);
      posicoes          = todas as posições em que começou jogando, com a frequência (base do encaixe).
    """
    ros = roster(db, team_names)
    lu = recent_lineups(db, team_names, season_games)
    canon: Dict[str, str] = {}
    if not lu.empty:
        # o mesmo atleta escrito de jeitos diferentes nas fontes ("Ibrahima Konate" × "Ibrahima Konaté", "Alisson" ×
        # "Alisson Becker", "Virgil Van Dijk" × "Virgil van Dijk") vira UM nome — o do elenco atual quando existe
        canon = canonical_names(lu["jogador"].dropna().unique().tolist(), ros["name"].tolist() if not ros.empty else [])
        lu = lu.assign(jogador=lu["jogador"].map(lambda x: canon.get(x, x)))
    games = lu["match_id"].drop_duplicates().tolist() if not lu.empty else []
    if not lu.empty:                                   # temporada = últimos 365 dias a partir do jogo mais recente
        d = pd.to_datetime(lu["data"], errors="coerce")
        lu = lu[d >= d.max() - pd.Timedelta(days=365)]
        games = lu["match_id"].drop_duplicates().tolist()
    recent = games[:max(n, 5)]
    last5 = set(games[:5])
    stats_season = recent_player_stats(db, games, team_names, canon)
    stats_5 = recent_player_stats(db, list(last5), team_names, canon)
    last_id = games[0] if games else None
    susp = suspensions(db, last_id, team_names, target_competition=target_competition)
    susp.update(yellow_suspensions(db, games, team_names, target_competition=target_competition))
    names = set(ros["name"]) if not ros.empty else set()
    if not lu.empty:
        names |= set(lu["jogador"])
    starters = lu[lu["titular"] == 1] if not lu.empty else lu
    from src.data_lake.ids import player_core
    from src.squad.formations import natural_role
    from src.squad.positions import player_roles

    tm_roles: Dict[str, str] = {}
    if tm_values is not None and not tm_values.empty and ("funcao" in tm_values or "posicao" in tm_values):
        for r in tm_values.itertuples():
            nr = natural_role(getattr(r, "funcao", ""), getattr(r, "posicao", ""))
            if nr:
                tm_roles.setdefault(player_core(r.nome), nr)
    G, G5 = max(len(games), 1), max(len(last5), 1)
    # rodada 28t (TIL-006): o "G" é a JANELA de escalações (até `season_games` jogos em 365 dias), não a temporada oficial
    if not lu.empty:
        _d = pd.to_datetime(lu["data"], errors="coerce")
        janela = (f"últimos {len(games)} jogos com escalação na base "
                  f"({_d.min():%d/%m/%Y} a {_d.max():%d/%m/%Y})" if _d.notna().any() else f"últimos {len(games)} jogos com escalação")
    else:
        janela = "sem jogos com escalação na base"
    # rodada 28m: o time escala DIFERENTE conforme a competição (Cruzeiro com o sub-20 no Mineiro, reservas na copa).
    # Com 2+ jogos da MESMA competição do próximo jogo nos últimos 150 dias, 60% da chance de ser titular vem desses jogos.
    comp_games: List[Any] = []
    if target_competition and not lu.empty and "competition_name" in lu:
        from src.data_hub.comp_names import comp_key

        ck = comp_key(target_competition)
        d0 = pd.to_datetime(lu["data"], errors="coerce")
        same = lu[(lu["competition_name"].map(comp_key) == ck) & (d0 >= d0.max() - pd.Timedelta(days=150))]
        comp_games = same["match_id"].drop_duplicates().tolist()
    comp_set = set(comp_games) if len(comp_games) >= 2 else set()
    out = []
    for p in sorted(names):
        st = starters[starters["jogador"] == p] if not lu.empty else starters
        apps = lu[lu["jogador"] == p] if not lu.empty else lu
        r_ros = ros[ros["name"] == p].iloc[0] if not ros.empty and (ros["name"] == p).any() else None
        roles, role, pos_src = player_roles(st, tm_roles.get(player_core(p)), r_ros["position"] if r_ros is not None else None)
        ss = stats_season[stats_season["jogador"] == p].iloc[0] if not stats_season.empty and (stats_season["jogador"] == p).any() else None
        s5 = stats_5[stats_5["jogador"] == p].iloc[0] if not stats_5.empty and (stats_5["jogador"] == p).any() else None
        n_start = int(len(st))
        start5 = int(st["match_id"].isin(last5).sum()) if len(st) else 0
        started_last = bool(len(st) and last_id in set(st["match_id"]))
        unavailable = (r_ros["lesao"] if r_ros is not None and r_ros["lesao"] else "") or susp.get(p, "")
        # rodada 28v (TIL-DATA-095): sem linha de números ou sem o campo = None ("sem registro na fonte"), nunca 0
        g, a = _known_int(ss, "gols"), _known_int(ss, "assistencias")
        g5, a5 = _known_int(s5, "gols"), _known_int(s5, "assistencias")
        share = n_start / G
        prob = 0.5 * share + 0.35 * start5 / G5 + 0.15 * float(started_last)
        if comp_set:
            prob = 0.6 * (int(st["match_id"].isin(comp_set).sum()) / len(comp_set)) + 0.4 * prob
        # rodada 28t (TIL-007): estado de disponibilidade explícito e a conta da chance de ser titular
        prob_txt = (f"{n_start}/{G} na janela × 50% + {start5}/{G5} nos últimos 5 × 35% + "
                    f"{'começou' if started_last else 'não começou'} o último × 15%")
        if comp_set:
            prob_txt += f"; 60% pelos {len(comp_set)} jogos da mesma competição do próximo jogo"
        out.append({"nome": p, "papel": role, "janela": janela, "prob_explica": prob_txt, "lado": SIDE.get(role or "", ""), "setor": SECTOR.get(role or "", "") or {"D?": "defesa", "M?": "meio", "F?": "ataque"}.get(role or "", ""),
                    "titular_temporada": n_start, "jogos_temporada": G, "titular_ult5": start5, "titular_ultimos": n_start,
                    "comecou_ultimo": started_last, "jogos_relacionado": int(apps["match_id"].nunique()) if len(apps) else 0,
                    "gols": g, "assistencias": a, "gols_ult5": g5, "assist_ult5": a5,
                    "finalizacoes": _known_int(ss, "finalizacoes"),
                    "amarelos": _known_int(ss, "amarelos"),
                    "jogos_com_numeros": _known_int(ss, "jogos_com_numeros") or 0,
                    "indisponivel": unavailable, "no_elenco_atual": r_ros is not None if not ros.empty else None,
                    "idade": _age(r_ros["birth"]) if r_ros is not None else None,
                    "posicoes": dict(roles), "origem_posicao": pos_src, "prob_titular": round(100 * (0 if unavailable else prob))})
    df = pd.DataFrame(out)
    if df.empty:
        return {"jogadores": df, "jogos": games, "formacao": None, "fonte_elenco": "—", "escalacoes": lu}
    df["duvida"] = ""
    if not ros.empty:
        # fora da lista de elenco da ESPN: só sai se NÃO jogou pelo clube nos últimos 60 dias (a lista da ESPN às vezes
        # omite lesionados de longo prazo ou atualiza atrasada). Quem jogou recentemente fica como DÚVIDA, com o motivo.
        last_play = lu.groupby("jogador")["data"].max() if not lu.empty else pd.Series(dtype=str)
        newest = pd.to_datetime(lu["data"], errors="coerce").max() if not lu.empty else None
        # referência = o mais novo entre o último jogo com escalação e a data do elenco: com escalações antigas na base
        # (outra fonte, temporada passada), quem não está no elenco ATUAL não volta a ser escalado
        ros_day = pd.to_datetime(ros.get("fetched_at"), errors="coerce").max() if "fetched_at" in ros else None
        ros_day = ros_day.tz_localize(None) if ros_day is not None and pd.notna(ros_day) and ros_day.tzinfo else ros_day
        # r28v (TIL-FUT-066): nome próprio — antes reaproveitava `ref_day` e a CARGA saía calculada na data do elenco
        ros_ref = max([x for x in (newest, ros_day) if x is not None and pd.notna(x)], default=None)
        recent_cut = (ros_ref - pd.Timedelta(days=60)) if ros_ref is not None else None
        keep = []
        for r in df.itertuples():
            if r.no_elenco_atual is not False:
                keep.append(True)
                continue
            lp = pd.to_datetime(last_play.get(r.nome), errors="coerce")
            keep.append(bool(recent_cut is not None and pd.notna(lp) and lp >= recent_cut))
        df = df[keep].copy()
        miss = df["no_elenco_atual"] == False  # noqa: E712
        df.loc[miss, "duvida"] = "fora da lista do elenco atual (lesão, empréstimo, saída ou lista desatualizada)"
    if not lu.empty:                                    # sumiu dos últimos jogos sem lesão informada → dúvida
        recent_ids = games[:3]
        for i, r in df.iterrows():
            if r["titular_temporada"] / G >= 0.5 and not r["indisponivel"]:
                played = lu[(lu["jogador"] == r["nome"]) & lu["match_id"].isin(recent_ids)]
                if played.empty and len(recent_ids) == 3:
                    df.at[i, "duvida"] = (df.at[i, "duvida"] + "; " if df.at[i, "duvida"] else "") + \
                        ("fora dos 3 últimos jogos sem motivo informado pela fonte — ausência não prova lesão "
                         "(pode ser rotação, poupado, lesão não publicada ou convocação)")
    # dúvida não zera a chance de jogar: reduz pela metade (a decisão final é sua)
    df.loc[df["duvida"] != "", "prob_titular"] = (df.loc[df["duvida"] != "", "prob_titular"] * 0.5).round()
    df["disponibilidade"] = [availability(r) for r in df.to_dict("records")]
    df["valor"] = None
    if tm_values is not None and not tm_values.empty:
        from src.data_lake.ids import player_core

        tv = tm_values.assign(core=tm_values["nome"].map(player_core))
        val = dict(zip(tv["core"], pd.to_numeric(tv["valor_mercado_eur"], errors="coerce")))
        df["valor"] = df["nome"].map(lambda nm: val.get(player_core(nm)))
    vmax = pd.to_numeric(df["valor"], errors="coerce").max() if df["valor"].notna().any() else None
    try:
        dest = player_highlights(db, games, team_names, {r.nome: r.papel for r in df.itertuples()
                                                         if isinstance(r.papel, str) and not r.papel.endswith("?")}, canon)
    except Exception:
        dest = {}
    # rodada 28v (TIL-DATA-095): componente de produção (gols + 0,7 × assistências por jogo) só existe para quem tem
    # OS DOIS campos registrados. Quem não tem não leva zero: recebe a MEDIANA do elenco (peso neutro declarado) quando
    # ≥ 5 jogadores e ≥ 50% dos titulares da janela têm o dado; com cobertura menor o componente sai da conta de TODOS
    # (pesos renormalizados) — ausência nunca baixa nem sobe a nota em relação aos colegas.
    prod, prod_rule = _production_component(df, G, "gols", "assistencias")
    prod5, prod5_rule = _production_component(df, G5, "gols_ult5", "assist_ult5")
    q, f, base = [], [], []
    for i, r in enumerate(df.itertuples()):
        share = r.titular_temporada / G
        v = (float(r.valor) / vmax) ** 0.5 if vmax and r.valor and r.valor == r.valor else None
        pc = prod[i]
        parts = [(0.6, share)] + ([(0.3, pc)] if pc is not None else []) + ([(0.1, v)] if v is not None else [])
        base_quality = 10 * sum(w * x for w, x in parts) / sum(w for w, _ in parts)
        stat = dest.get(r.nome) or {}
        stat_score, stat_conf, stat_peers = stat.get("desempenho"), stat.get("confianca_pct"), stat.get("pares", 0)
        # A régua compartilhada só influencia a escolha quando a amostra de pares e a confiança são adequadas.
        if stat_score is not None and pd.notna(stat_score) and (stat_conf or 0) >= 50 and (stat_peers or 0) >= 20:
            q.append(round(0.65 * base_quality + 0.35 * float(stat_score), 1))
            base.append("titularidade/produção + nota 2.0 por estatísticas da mesma função"
                        + (" + valor de mercado (desempate)" if v is not None else "") + prod_rule[i])
        else:
            q.append(round(base_quality, 1))
            base.append("titularidade e gols/assistências da janela de escalações"
                        + (" + valor de mercado (desempate)" if v is not None else "") + prod_rule[i])
        pc5 = prod5[i]
        f.append(round(10 * (0.6 * r.titular_ult5 / G5 + 0.4 * pc5) if pc5 is not None
                       else 10 * r.titular_ult5 / G5, 1))              # sem o componente: pesos renormalizados
    df["qualidade"], df["fase"], df["nota_base"] = q, f, base
    df["nota"] = (df["qualidade"] * 10).round()                  # compatibilidade com as telas antigas (0–100)
    # rodada 28t — carga e recuperação: camada SEPARADA (não muda qualidade, fase nem chance de começar)
    # r28v (TIL-FUT-066): referência = dia do kickoff (Brasília) quando a tela passa o jogo; sem jogo = "até hoje"
    from src.squad.load import coverage_text, reference_day, reference_label

    load_ref = reference_day(ref_day) if ref_day else None
    load_from_kickoff = load_ref is not None
    if load_ref is None:
        load_ref = pd.Timestamp(date.today())
    try:
        from src.squad.load import team_loads

        loads = team_loads(db, team_names, ref_day if load_from_kickoff else load_ref.strftime("%Y-%m-%d"),
                           dict(zip(df["nome"], df["papel"])), canon)
    except Exception:
        loads = {}
    df["carga"] = [(loads.get(n) or {}).get("nivel", "sem dado") for n in df["nome"]]
    df["carga_porque"] = [(loads.get(n) or {}).get("porque", "sem jogos recentes na base") for n in df["nome"]]
    df["carga_cobertura"] = [coverage_text(loads.get(n) or {}) for n in df["nome"]]
    # rodada 29: as 5 camadas (exposição, fadiga potencial por setor, recuperação estimada, disponibilidade, incerteza)
    from src.squad.load import readiness

    _av = df["indisponivel"] if "indisponivel" in df else pd.Series([None] * len(df), index=df.index)
    _dv = df["duvida"] if "duvida" in df else pd.Series([None] * len(df), index=df.index)
    df["prontidao"] = [readiness(loads.get(n) or {}, papel, av if av else (f"dúvida: {dv}" if dv else None))
                       for n, papel, av, dv in zip(df["nome"], df["papel"], _av, _dv)]
    df["carga_alerta"] = [r.get("alerta") or "" for r in df["prontidao"]]
    df["carga_fadiga"] = [r["fadiga"]["nivel"] for r in df["prontidao"]]
    carga_ref = {"dia": load_ref.strftime("%Y-%m-%d"), "do_jogo": load_from_kickoff,
                 "texto": reference_label(load_ref, load_from_kickoff)}
    forms = Counter(lu.drop_duplicates("match_id").head(3)["formation"].dropna()) if not lu.empty else Counter()
    newest = pd.to_datetime(lu["data"], errors="coerce").max() if not lu.empty else None
    stale = None if newest is None or pd.isna(newest) else int((pd.Timestamp(date.today()) - newest).days)
    return {"jogadores": df.sort_values(["prob_titular", "qualidade"], ascending=False).reset_index(drop=True),
            "jogos": games, "formacao": forms.most_common(1)[0][0] if forms else None, "escalacoes": lu,
            "fonte_elenco": (f"{ros['fonte'].iloc[0]} (elenco atual)" if "fonte" in ros else "ESPN (elenco atual)")
            if not ros.empty else "escalações recentes", "destaques": dest,
            "dias_desde_ultima_escalacao": stale, "carga_referencia": carga_ref}


# regra de suspensão por acúmulo de amarelos (estimativa pela regra da competição; zera em fases que o regulamento manda)
YELLOW_LIMIT = {"Brasileirão Série A": 3, "Brasileirão Série B": 3, "Copa do Brasil": 3, "Premier League": 5, "La Liga": 5,
                "Serie A": 5, "Bundesliga": 5, "Ligue 1": 3, "Primeira Liga": 5, "CONMEBOL Libertadores": 3,
                "CONMEBOL Sul-Americana": 3, "UEFA Champions League": 3}


def yellow_suspensions(db, games: Sequence[int], team_names: Sequence[str],
                       target_competition: Optional[str] = None) -> Dict[str, str]:
    """
    Pendurado que levou o amarelo que completa o ciclo no último jogo da competição = suspenso no próximo dela.
    É ESTIMATIVA pela regra geral da competição (o regulamento pode zerar cartões em certas fases).
    """
    if not games:
        return {}
    ph, ps = _names_sql([int(x) for x in games])
    th, ts = _names_sql(team_names)
    try:
        with db.connect() as conn:
            t = pd.read_sql_query(f"SELECT t.match_id, m.match_date, m.competition_name, t.player_name, t.event_type "
                                  f"FROM match_timeline t JOIN matches m ON m.match_id = t.match_id WHERE t.match_id IN ({ph}) "
                                  f"AND t.team_name IN ({th}) AND t.event_type LIKE '%Yellow%'", conn, params=ps + ts)
    except Exception:
        return {}
    if t.empty:
        return {}
    # Cartões acumulados nunca são transportados automaticamente entre competições.
    active_comp = str(target_competition or t.sort_values("match_date", kind="stable").iloc[-1]["competition_name"] or "").strip()
    t = t[t["competition_name"].astype(str).str.casefold() == active_comp.casefold()]
    if t.empty:
        return {}
    out = {}
    for comp, g in t.groupby("competition_name"):
        lim = YELLOW_LIMIT.get(comp)
        if not lim:
            continue
        last_game = g["match_date"].max()
        for p, gp in g.groupby("player_name"):
            n = len(gp)
            if n % lim == 0 and (gp["match_date"] == last_game).any():
                out[p] = f"suspenso por acúmulo de amarelos ({n}º amarelo em {comp}) — estimativa pela regra da competição"
    return out


def multi_fit(slot_role: str, posicoes: Dict[str, int], main: Optional[str]) -> float:
    """Encaixe na vaga por TODAS as posições em que o jogador começou jogando (peso pela frequência)."""
    from src.squad.formations import fit

    if not posicoes:
        return fit(slot_role, main or "")
    precise = {k: v for k, v in posicoes.items() if not str(k).endswith("?")}
    if precise:                                        # posição genérica só vale quando não há nenhuma precisa
        posicoes = precise
    tot = sum(posicoes.values())
    best = 0.0
    for r, k in posicoes.items():
        share = k / tot
        best = max(best, fit(slot_role, r) * (0.75 + 0.25 * min(share * 2, 1.0)))
    return best


PHYSICAL_KEYS = {"sprints", "distance_covered", "distance", "top_speed", "high_intensity_runs", "accelerations",
                 "walking_distance", "running_distance", "sprinting_distance"}


def player_highlights(db, games: Sequence[int], team_names: Sequence[str], roles: Dict[str, str],
                      canon: Optional[Dict[str, str]] = None) -> Dict[str, Dict[str, Any]]:
    """
    Pontos fortes e fracos de cada jogador na temporada: soma os números por jogador dos jogos (FotMob), converte
    por 90 min e compara com jogadores da MESMA função na régua da nota 2.0 por estatísticas. Só entra o que foge da
    média (≥ P75 forte, ≤ P25 fraco). Sem números por jogador, o jogador fica sem destaque (nunca inventado).
    """
    if not games:
        return {}
    from src.analytics import rating_box as RB
    from src.analytics.rating_v2 import INDICATORS, GK_INDICATORS, IND_PT, _peer_group, _pct, evaluate

    ref = RB.reference()
    if ref.empty:
        return {}
    ph, ps = _names_sql([int(x) for x in games])
    th, ts = _names_sql(team_names)
    try:
        with db.connect() as conn:
            d = pd.read_sql_query(f"SELECT match_id, team_name, player_name, position, minutes, stats_json FROM match_player_stats "
                                  f"WHERE match_id IN ({ph}) AND team_name IN ({th})", conn, params=ps + ts)
    except Exception:
        return {}
    if d.empty:
        return {}
    if canon:
        d["player_name"] = d["player_name"].map(lambda x: canon.get(x, x))
    out: Dict[str, Dict[str, Any]] = {}
    for name, g in d.groupby("player_name"):
        agg: Dict[str, float] = {}
        mins_k: Dict[str, float] = {}
        n_games = 0
        for js in g["stats_json"]:
            try:
                s = json.loads(js or "{}")
            except Exception:
                continue
            if not s.get("minutes"):
                continue
            n_games += 1
            m = float(s["minutes"])
            for k, v in s.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in ("fotmob_id",):
                    agg[k] = agg.get(k, 0.0) + float(v)
                    mins_k[k] = mins_k.get(k, 0.0) + m
        if n_games < 2 or agg.get("minutes", 0) < 120:
            continue
        # rodada 7: número medido só em parte dos jogos é escalado para os minutos totais — o "por 90" final usa
        # apenas os jogos em que ele existe (antes, um dado ausente em alguns jogos puxava a média para baixo)
        tot_m = agg["minutes"]
        # rodada 13: SÓ números físicos (que a liga mede ou não) são escalados. A FotMob OMITE a estatística que deu
        # zero no jogo; escalar isso inflava tudo ("Erros que deram chance 20,0" de um único erro em 20 jogos).
        for k in list(agg):
            if k in PHYSICAL_KEYS and mins_k.get(k) and mins_k[k] < tot_m:
                agg[k] = agg[k] * tot_m / mins_k[k]
        role = roles.get(name)
        row = pd.DataFrame([{"team_name": g["team_name"].iloc[0], "player_name": name, "position": g["position"].iloc[0],
                             "minutes": agg["minutes"], "stats_json": json.dumps(agg)}])
        ind = RB.indicators(row, {name: role} if role else {})
        if ind.empty:
            continue
        r = ind.iloc[0].to_dict()
        for k in ("gols_evitados", "gk_erros"):          # totais da temporada → por 90 (a régua é por jogo)
            if r.get(k) is not None and agg.get("minutes"):
                r[k] = float(r[k]) * 90 / float(agg["minutes"])
        model_score = evaluate(r, ref)
        peers = _peer_group(ref, r["funcao"])
        inds = GK_INDICATORS if r["funcao"] == "goleiro" else INDICATORS
        scored = []
        for k, (_dim, _w, hi) in inds.items():
            v = r.get(k)
            if v is None or (isinstance(v, float) and v != v) or k not in peers:
                continue
            pk = pd.to_numeric(pd.Series(peers[k]), errors="coerce").dropna()
            # rodada 13: indicador que dá ZERO na maioria dos jogos (bloqueios de centroavante, perdas, erros) não
            # vira destaque: a média da temporada contra jogos isolados cheios de zero dava "melhor que 92%" falso
            if len(pk) and float((pk == 0).mean()) > 0.45:
                continue
            pc = _pct(v, peers[k])
            if pc is None:
                continue
            scored.append((pc if hi else 100 - pc, k, v))
        if not scored:
            continue
        scored.sort(key=lambda x: -x[0])
        fortes = [{"rotulo": IND_PT.get(k, k), "valor": round(float(v), 2), "percentil": round(p)} for p, k, v in scored if p >= 75][:3]
        fracos = [{"rotulo": IND_PT.get(k, k), "valor": round(float(v), 2), "percentil": round(p)} for p, k, v in reversed(scored) if p <= 25][:2]
        out[name] = {"fortes": fortes, "fracos": fracos, "jogos": n_games, "minutos": int(agg["minutes"]),
                     "funcao": r["funcao"], "desempenho": model_score.get("desempenho"),
                     "impacto": model_score.get("impacto"), "confianca_pct": model_score.get("confianca_pct"),
                     "pares": model_score.get("pares", 0)}
    return out


def _age(b) -> Optional[int]:
    try:
        d = date.fromisoformat(str(b)[:10])
        return int((date.today() - d).days // 365.25)
    except Exception:
        return None


def availability(row: Dict[str, Any]) -> str:
    """Rodada 28t (TIL-007): confirmado fora · dúvida · provável · disponível · sem informação atual."""
    if str(row.get("indisponivel") or "").strip():
        return "confirmado fora"
    if str(row.get("duvida") or "").strip():
        return "dúvida"
    if row.get("no_elenco_atual") is None:
        return "sem informação atual (elenco atual não disponível na base)"
    p = row.get("prob_titular")
    return "provável titular" if p is not None and p >= 50 else "disponível"


def reasons(row: Dict[str, Any], slot_role: str, bench: pd.DataFrame, n_games: int) -> List[str]:
    """Por que este jogador foi escolhido para a vaga (frases curtas, cada uma com o número que a sustenta)."""
    from src.squad.formations import ROLE_PT

    out = []
    G = row.get("jogos_temporada") or n_games
    if row.get("titular_temporada"):
        out.append(f"titular em {row['titular_temporada']} dos {G} jogos da janela "
                   f"({row.get('janela') or 'jogos com escalação na base'}; não é a temporada oficial)")
    if row.get("titular_ult5") is not None:
        out.append(f"{row['titular_ult5']} dos últimos 5 como titular"
                   + ("" if row.get("comecou_ultimo") else " (não começou o último jogo, mas segue entre os titulares da janela)"
                      if (row.get("titular_temporada") or 0) / max(G, 1) >= 0.5 else ""))
        share, share5 = (row.get("titular_temporada") or 0) / max(G, 1), (row.get("titular_ult5") or 0) / 5
        if abs(share - share5) >= 0.3:
            out.append("a fase recente " + ("pesa a favor" if share5 > share else "pesa contra")
                       + f": {round(100 * share)}% de titularidade na janela × {round(100 * share5)}% nos últimos 5")
    pt = row.get("prob_titular")
    if pt is not None and pt == pt and float(pt) < 35:
        out.append(f"⚠️ escolhido pela qualidade/encaixe na vaga — pelas escalações recentes NÃO é o titular provável "
                   f"({pt:.0f}%)")
    if row.get("prob_explica"):
        out.append(f"chance de começar {row.get('prob_titular', '—')}% = {row['prob_explica']}")
    pos = row.get("posicoes") or {}
    if pos.get(slot_role):
        tot = sum(v for k, v in pos.items() if not str(k).endswith("?")) or sum(pos.values())
        share = round(100 * pos[slot_role] / tot) if tot else None
        src = row.get("origem_posicao") or ""
        if "Transfermarkt" in src and not row.get("titular_temporada"):
            out.append(f"posição de cadastro: {_rpt(slot_role)} (sem jogos recentes com escalação)")
        elif share is not None:
            out.append(f"{_rpt(slot_role)} em {share}% das vezes que começou jogando")
    elif row.get("papel") and row["papel"] != slot_role:
        out.append(f"adaptado: costuma jogar de {_rpt(row['papel'])}")
    if row.get("carga_alerta"):                     # rodada 29: alerta pela regra do setor (prontidão, nunca lesão)
        out.append(f"🔋 {row['carga_alerta']} — {row.get('carga_porque', '')} (regra por setor; não mede lesão)")
    elif row.get("carga") in ("alta", "média") and row.get("carga_fadiga") == "sem sinal":
        out.append(f"🔋 carga {row['carga']} pela régua geral ({row.get('carga_porque', '')}), mas a regra do setor dele "
                   "não acusa fadiga potencial (não mede lesão)")
    elif row.get("carga") in ("alta", "média"):
        out.append(f"🔋 carga {row['carga']}: {row.get('carga_porque', '')} — prontidão para o próximo jogo pede atenção "
                   "(estimativa por minutos e descanso; não mede lesão)")
    g_, a_ = _known_int(row, "gols"), _known_int(row, "assistencias")      # 28v: NaN/None = sem registro, não 0
    if g_ or a_:
        out.append(f"{g_ if g_ is not None else 'sem registro de'} gol(s) e "
                   f"{a_ if a_ is not None else 'sem registro de'} assistência(s) nos jogos da janela com "
                   "números por jogador")
    if row.get("duvida"):
        out.append(f"⚠️ dúvida: {row['duvida']}")
    rivals = bench[(bench["papel"] == slot_role) & (bench["nome"] != row["nome"])] if not bench.empty else bench
    if len(rivals):
        alt = rivals.iloc[0]
        out.append(f"à frente de {alt['nome']}")      # rodada 27r: as notas mostradas são as do Scout (chips)
    return out


def sector_weaknesses(info: Dict[str, Any], team: str) -> List[Dict[str, Any]]:
    """
    Fragilidades por setor do adversário, tiradas dos dados reais recentes: setor com desfalques, posição sem dono
    (muitos titulares diferentes), setor que mais leva cartão e jogadores pendurados de cartão alto.
    """
    from src.squad.formations import ROLE_PT

    pl, lu = info["jogadores"], info["escalacoes"]
    out = []
    if pl is None or pl.empty:
        return out
    out_players = pl[pl["indisponivel"].astype(bool)]
    for setor, g in out_players.groupby("setor"):
        if setor:
            out.append({"setor": setor, "tipo": "desfalque", "texto": f"{team} tem desfalque no setor de {setor}: "
                        + ", ".join(f"{r.nome} ({r.indisponivel})" for r in g.itertuples()),
                        "peso": 3 * len(g)})
    if lu is not None and not lu.empty:
        st = lu[(lu["titular"] == 1) & lu["papel"].notna()]
        last5 = st[st["match_id"].isin(lu["match_id"].drop_duplicates().head(5))]
        for role, g in last5.groupby("papel"):
            k = g["jogador"].nunique()
            per_game = len(g) / max(g["match_id"].nunique(), 1)
            if per_game <= 1.2 and k >= 3:
                out.append({"setor": SECTOR.get(role, ""), "tipo": "instável",
                            "texto": f"a posição de {_rpt(role)} não tem dono: {k} titulares diferentes "
                                     f"nos últimos {g['match_id'].nunique()} jogos ({', '.join(g['jogador'].unique()[:4])})",
                            "peso": k})
    # 28v: amarelo sem registro na fonte (NaN) não entra — nem como "0 cartões", nem como pendurado
    cards = pl[pd.to_numeric(pl["amarelos"], errors="coerce") >= 2]
    for r in cards.itertuples():
        out.append({"setor": r.setor, "tipo": "cartões", "peso": int(r.amarelos),
                    "texto": f"{r.nome} ({_rpt(r.papel)}) levou {int(r.amarelos)} amarelos nos "
                             f"últimos jogos: atacar o 1x1 em cima dele"})
    return sorted(out, key=lambda d: -d["peso"])


def threats(info: Dict[str, Any], top: int = 3) -> List[Dict[str, Any]]:
    pl = info["jogadores"]
    if pl is None or pl.empty:
        return []
    # 28v: ordena pelo que FOI registrado; campo sem registro fica None (a tela mostra "sem registro"), nunca 0
    num = lambda c: pd.to_numeric(pl[c], errors="coerce") if c in pl else pd.Series(np.nan, index=pl.index)  # noqa: E731
    t = pl[~pl["indisponivel"].astype(bool)].assign(
        ga=num("gols").fillna(0) + num("assistencias").fillna(0), _fin=num("finalizacoes").fillna(-1))
    t = t[t["ga"] > 0].sort_values(["ga", "_fin"], ascending=False).head(top)
    return [{"nome": r.nome, "gols": _known_int(r._asdict(), "gols"), "assistencias": _known_int(r._asdict(), "assistencias"),
             "papel": r.papel, "lado": r.lado} for r in t.itertuples()]


def drop_played(db, fx: pd.DataFrame) -> pd.DataFrame:
    """Rodada 28o: "próximo jogo" do PSG mostrava o Paris FC de 12/12, já disputado. Sai do calendário: (1) o que
    começou há mais de 3 h; (2) o que já tem PLACAR na base (mesmos times, ±1 dia) — a tabela de calendário não é
    limpa quando o jogo acontece."""
    from datetime import datetime, timezone

    from src.data_lake.ids import team_core

    from src.squad.load import utc_times

    # r28v: formatos mistos entre fontes ("…T20:00Z" × "…T20:00:00Z") viravam NaT e o jogo passado ficava na lista
    k = utc_times(fx["kickoff"])
    now = pd.Timestamp(datetime.now(timezone.utc))
    fx = fx[k.isna() | (k >= now - pd.Timedelta(hours=3))]
    if fx.empty:
        return fx
    try:
        days = sorted({str(x)[:10] for x in fx["kickoff"]})
        lo = (pd.to_datetime(days[0]) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        hi = (pd.to_datetime(days[-1]) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        with db.connect() as conn:
            done = pd.read_sql_query("SELECT match_date, home_team_name, away_team_name FROM matches WHERE match_date "
                                     "BETWEEN ? AND ? AND home_score IS NOT NULL", conn, params=[lo, hi + " 99"])
    except Exception:
        return fx
    if done.empty:
        return fx
    played = set()
    for r in done.itertuples(index=False):
        d = pd.to_datetime(str(r.match_date)[:10], errors="coerce")
        if pd.isna(d):
            continue
        pair = frozenset((team_core(r.home_team_name), team_core(r.away_team_name)))
        for sh in (-1, 0, 1):
            played.add(((d + pd.Timedelta(days=sh)).strftime("%Y-%m-%d"), pair))
    keep = [(str(r.kickoff)[:10], frozenset((team_core(r.home), team_core(r.away)))) not in played
            for r in fx.itertuples(index=False)]
    return fx[keep]


def _alias_canon(db, names, ours: Sequence[str] = ()) -> Dict[str, str]:
    """Nome -> representante do grupo de apelidos aprendidos (team_alias). Nomes do próprio clube ficam como estão."""
    out: Dict[str, str] = {}
    try:
        from src.data_hub.team_alias import aliases_of
    except Exception:
        return out
    own = {str(n) for n in ours}
    for n in names:
        if n in own:
            continue
        try:
            group = aliases_of(db, n)
        except Exception:
            continue
        if len(group) > 1:
            out[n] = sorted(group)[0]
    return out


def next_fixtures(db, team_names: Sequence[str], limit: int = 5) -> pd.DataFrame:
    ph, ps = _names_sql(team_names)
    try:
        with db.connect() as conn:
            gender = comp_sql(team_names, "").replace("competition_name", "competition")   # masculino × feminino
            fx = pd.read_sql_query(f"SELECT * FROM fixtures WHERE (home IN ({ph}) OR away IN ({ph})){gender} "
                                   f"AND kickoff >= ? ORDER BY kickoff LIMIT {int(limit) * 3}", conn,
                                   params=ps * 2 + [(date.today() - timedelta(days=1)).isoformat()])
    except Exception:
        return pd.DataFrame()
    if fx.empty:
        return fx
    fx = drop_played(db, fx)
    if fx.empty:
        return fx
    # o mesmo jogo pode vir da ESPN e da FotMob: fica UMA cópia por PARTIDA CANÔNICA (mesmo mandante e visitante,
    # mesma categoria, kickoff a até 36 h — fusos diferentes), preferindo a ESPN, que tem a escalação oficial.
    # r28v (TIL-FIX-101): antes ficava "um jogo por dia" — dois jogos legítimos no mesmo dia viravam um.
    from src.squad.load import fixture_clusters, utc_times

    fx = fx.reset_index(drop=True)
    # r28v (revisão): o rival escrito de dois jeitos entre fontes ("FC Cologne" × "1. FC Köln") é o mesmo clube pelos
    # apelidos aprendidos (team_alias); sem isso o mesmo jogo aparecia duas vezes.
    ali = _alias_canon(db, pd.concat([fx["home"], fx["away"]]).astype(str).unique(), team_names)
    keyed = fx.assign(home=fx["home"].astype(str).map(lambda n: ali.get(n, n)),
                      away=fx["away"].astype(str).map(lambda n: ali.get(n, n)))
    fx = fx.assign(_fx=fixture_clusters(keyed, team_names, when="kickoff").values, _t=utc_times(fx["kickoff"]),
                   _espn=~fx["league"].astype(str).str.startswith("fotmob:"))
    fx = fx.sort_values(["_fx", "_espn"], ascending=[True, False]).drop_duplicates("_fx").sort_values("_t")
    return fx.drop(columns=["_fx", "_t", "_espn"]).head(int(limit)).reset_index(drop=True)


def xi_for(info: Dict[str, Any], formation: Optional[str], mode: str = "provavel") -> Tuple[List[Dict[str, Any]], str]:
    """
    XI para a formação (padrão: a mais usada nos últimos 3 jogos), por atribuição ótima (algoritmo húngaro):
      provável → chance de ser titular; melhor → 60% qualidade + 40% fase.
    O encaixe pesa ao CUBO: jogador fora de posição só entra se não houver ninguém minimamente adequado.
    Lesionados e suspensos ficam de fora. Cada vaga traz o PORQUÊ.
    """
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    from src.squad.formations import FORMATIONS, ROLE_PT

    pl = info["jogadores"]
    form = formation if formation in FORMATIONS else (info.get("formacao") if info.get("formacao") in FORMATIONS else "4-3-3")
    slots = FORMATIONS[form]
    if pl is None or pl.empty:
        return [{"vaga": i, "papel": r, "papel_pt": ROLE_PT[r], "x": x, "y": y, "jogador": None, "nota": None,
                 "encaixe": None, "papel_natural": None} for i, (r, x, y) in enumerate(slots)], form
    ok = pl[~pl["indisponivel"].astype(bool) & pl["papel"].notna()].reset_index(drop=True)
    val = (ok["prob_titular"] / 10.0 + 0.15 * ok["qualidade"]) if mode == "provavel" else (0.6 * ok["qualidade"] + 0.4 * ok["fase"])
    val = val.to_numpy(float) + 0.5
    score = np.zeros((len(slots), len(ok)))
    fits = np.zeros_like(score)
    for i, (role, _, _) in enumerate(slots):
        for j, r in enumerate(ok.itertuples()):
            fits[i, j] = multi_fit(role, r.posicoes, r.papel)
            score[i, j] = val[j] * fits[i, j] ** 3
    ri, ci = linear_sum_assignment(-score)
    pick = dict(zip(ri, ci))
    chem_note: Dict[int, str] = {}
    if mode != "provavel":                       # rodada 27: entrosamento entra na MELHOR escalação
        try:
            pick, chem_note = chemistry_refine(pick, score, val, slots, ok["nome"].tolist(), info.get("escalacoes"))
        except Exception:
            chem_note = {}
    chosen = {ok.iloc[j]["nome"] for j in pick.values()}
    bench = ok[~ok["nome"].isin(chosen)].sort_values("qualidade", ascending=False)
    G = len(info.get("jogos") or []) or 1
    xi = []
    for i, (role, x, y) in enumerate(slots):
        j = pick.get(i)
        r = ok.iloc[j].to_dict() if j is not None else None
        p = {"vaga": i, "papel": role, "papel_pt": ROLE_PT[role], "x": x, "y": y,
             "jogador": r["nome"] if r else None, "nota": r["qualidade"] if r else None,
             "qualidade": r["qualidade"] if r else None, "fase": r["fase"] if r else None,
             "prob_titular": r["prob_titular"] if r else None,
             "encaixe": round(float(fits[i, j]), 2) if r else None,
             "papel_natural": ROLE_PT.get(r["papel"], "—") if r else None}
        if r:
            p["porque"] = reasons(r, role, bench, G)
            if chem_note.get(i):
                if isinstance(p["porque"], list):          # rodada 27o-b: era list + str ("can only concatenate")
                    p["porque"] = p["porque"] + [chem_note[i]]
                else:
                    p["porque"] = (p["porque"] + " · " if p["porque"] else "") + chem_note[i]
            p["destaques"] = (info.get("destaques") or {}).get(r["nome"])
        xi.append(p)
    return xi, form


CHEM_GAMES = 15          # últimos jogos olhados para o entrosamento
CHEM_WEIGHT = 1.2        # quanto 1 ponto por jogo a mais juntos vale, na mesma régua de 'val' (0,6·qualidade + 0,4·fase)
CHEM_MAX_LOSS = .8       # entrosamento só troca um jogador por outro até 0,8 ponto de 'val' pior (qualidade parecida)


def pair_chemistry(lu: Optional[pd.DataFrame], n_games: int = CHEM_GAMES) -> Dict[Tuple[str, str], Dict[str, float]]:
    """Rodada 27 — ENTROSAMENTO: para cada dupla, quantos dos últimos `n_games` jogos começaram JUNTOS e quantos pontos
    o time fez nesses jogos, comparado com a média do time no período. Valor = (pontos por jogo juntos − média) ×
    jogos/(jogos+4) (pouca amostra puxa para zero)."""
    if lu is None or getattr(lu, "empty", True) or "titular" not in lu:
        return {}
    st_ = lu[lu["titular"].fillna(0).astype(int) == 1]
    games = st_.drop_duplicates("match_id").sort_values("data", ascending=False, kind="stable").head(n_games)
    if games.empty:
        return {}
    pts = {}
    for r in games.itertuples():
        hs, as_ = r.home_score, r.away_score
        if pd.isna(hs) or pd.isna(as_):
            continue
        home = getattr(r, "team_name", None) == r.home_team_name
        gf, ga = (hs, as_) if home else (as_, hs)
        pts[r.match_id] = 3 if gf > ga else 1 if gf == ga else 0
    if not pts:
        return {}
    avg = float(np.mean(list(pts.values())))
    by = st_[st_["match_id"].isin(pts)].groupby("match_id")["jogador"].apply(lambda x: sorted(set(x)))
    acc: Dict[Tuple[str, str], List[int]] = {}
    for mid, players in by.items():
        for i, a in enumerate(players):
            for b in players[i + 1:]:
                acc.setdefault((a, b), []).append(pts[mid])
    out = {}
    for k, v in acc.items():
        g = len(v)
        out[k] = {"jogos": g, "ppj": float(np.mean(v)), "valor": (float(np.mean(v)) - avg) * g / (g + 4), "media": avg}
    return out


def _neighbors(slots) -> List[Tuple[int, int]]:
    """Vagas vizinhas no desenho (zaga, lateral × ponta do mesmo lado, dupla de volantes, meia × atacante…)."""
    out = []
    for i, (ri, xi, yi) in enumerate(slots):
        for j, (rj, xj, yj) in enumerate(slots):
            if j <= i or "GK" in (ri, rj):
                continue
            if ((xi - xj) ** 2 + (yi - yj) ** 2) ** .5 <= 34:
                out.append((i, j))
    return out


def chemistry_refine(pick: Dict[int, int], score, val, slots, names: List[str], lu) -> Tuple[Dict[int, int], Dict[int, str]]:
    """Depois da escalação ótima por qualidade × encaixe, troca um titular por um reserva do MESMO encaixe quando o
    entrosamento com os vizinhos compensa e a qualidade não é muito pior (até CHEM_MAX_LOSS). Ex.: dupla de zaga que
    ganhou 14 dos últimos 15 juntos é preferida a uma dupla um pouco melhor que ganhou 4 — mas um zagueiro muito
    melhor continua entrando."""
    chem = pair_chemistry(lu)
    if not chem:
        return pick, {}
    nb = _neighbors(slots)

    def c(a, b):
        k = (a, b) if a <= b else (b, a)
        return chem.get(k, {}).get("valor", 0.0)

    def total(pk):
        base = sum(score[i, j] for i, j in pk.items())
        bonus = sum(c(names[pk[a]], names[pk[b]]) for a, b in nb if a in pk and b in pk)
        return base + CHEM_WEIGHT * bonus
    best = dict(pick)
    cur = total(best)
    for _ in range(3):
        improved = False
        used = set(best.values())
        for i in list(best):
            j0 = best[i]
            for j in range(score.shape[1]):
                if j in used or score[i, j] <= 0:
                    continue
                if val[j] < val[j0] - CHEM_MAX_LOSS or score[i, j] < .7 * score[i, j0]:
                    continue
                trial = dict(best)
                trial[i] = j
                t = total(trial)
                if t > cur + 1e-6:
                    best, cur, used, improved = trial, t, (used - {j0}) | {j}, True
                    j0 = j
        if not improved:
            break
    notes: Dict[int, str] = {}
    for a, b in nb:
        if a in best and b in best:
            na, nbn = names[best[a]], names[best[b]]
            k = (na, nbn) if na <= nbn else (nbn, na)
            v = chem.get(k)
            if v and v["jogos"] >= 4 and abs(v["ppj"] - v["media"]) >= .4:
                tail = (f": {v['jogos']} jogos juntos como titulares, {v['ppj']:.1f} pontos por jogo "
                        f"(média do time {v['media']:.1f})")
                notes.setdefault(a, f"entrosamento com {nbn}{tail}")
                notes.setdefault(b, f"entrosamento com {na}{tail}")
    return best, notes


def weakness_tips(weak: List[Dict[str, Any]], info: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Fragilidades do RIVAL marcadas no NOSSO campo de ataque (atacamos para a direita): o lado esquerdo do rival é o
    nosso corredor direito, e vice-versa.
    """
    pl = info["jogadores"]
    roles = dict(zip(pl["nome"], pl["papel"])) if pl is not None and not pl.empty else {}
    out = []
    for i, w in enumerate(weak[:6], 1):
        role = next((roles[n] for n in roles if n in w["texto"]), None)
        side = SIDE.get(role or "", "")
        y = 76 if side == "esquerda" else 4 if side == "direita" else (26 if i % 2 else 54)
        x = {"defesa": 110, "gol": 116, "meio": 84, "ataque": 66}.get(w.get("setor") or "", 106)
        out.append({"x": x - (i // 2) * 3, "y": y, "marca": f"F{i}", "cor": "#F59E0B", "texto": "Fragilidade do rival: " + w["texto"]})
    return out


def official_xi(info: Dict[str, Any], lineup: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    """Escalação OFICIAL publicada (ESPN) no lugar da provável: cada titular na vaga da sua posição oficial."""
    from src.squad.formations import FORMATIONS, ROLE_PT

    form = lineup.get("formacao") if lineup.get("formacao") in FORMATIONS else (info.get("formacao") or "4-3-3")
    form = form if form in FORMATIONS else "4-3-3"
    starters = [p for p in lineup.get("jogadores", []) if p.get("titular")]
    pl = info.get("jogadores")
    byname = {r["nome"]: r for r in pl.to_dict("records")} if pl is not None and not pl.empty else {}
    # lê LM/RM pela formação, como nas escalações passadas
    from src.squad.positions import classify, espn_lm_rm

    how = espn_lm_rm(form, [p["pos"] for p in starters])

    def role(pos):
        up = str(pos).upper()
        if up in ("LM", "RM") and how:
            return {"ala": "LWB" if up == "LM" else "RWB", "volante": "DM", "meia": "CM"}[how]
        r, _ok = classify(pos, "espn")
        return r
    pool = [(p["jogador"], role(p["pos"])) for p in starters]
    xi, used = [], set()
    for i, (slot, x, y) in enumerate(FORMATIONS[form]):
        cand = next((n for n, r in pool if r == slot and n not in used), None) or \
            next((n for n, r in pool if n not in used and SECTOR.get(r or "") == SECTOR.get(slot)), None) or \
            next((n for n, r in pool if n not in used), None)
        if cand:
            used.add(cand)
        r = byname.get(cand, {})
        xi.append({"vaga": i, "papel": slot, "papel_pt": ROLE_PT[slot], "x": x, "y": y, "jogador": cand,
                   "nota": r.get("qualidade"), "qualidade": r.get("qualidade"), "fase": r.get("fase"), "prob_titular": 100,
                   "encaixe": 1.0, "papel_natural": ROLE_PT.get(r.get("papel"), "—"),
                   "porque": ["✅ escalação oficial publicada pela ESPN"],
                   "destaques": (info.get("destaques") or {}).get(cand)})
    return xi, form
