"""
Rodada 16 — AVALIAÇÃO DE JOGADORES em várias perguntas separadas (diagnóstico em docs/DIAGNOSTICO_AVALIACAO.md).

Uma nota única misturava produção, fama de mercado, nível do clube e potencial. Aqui cada pergunta tem a SUA avaliação,
com amostra mínima própria, e nada é obrigatório: cada função usa só as métricas que a competição dele realmente tem.

Pipeline (só dados da base; nada inventado):
  1. jogo a jogo (`player_games`): números por jogador (FotMob/ESPN), titular × reserva, adversário, casa/fora, posse do
     próprio time no jogo, força do adversário (PageRank da competição);
  2. uso (`usage`): jogos, minutos, titularidades, entradas, % dos minutos do time;
  3. produção por 90 com AJUSTE DE POSSE nas ações defensivas e FATIA do jogador na produção do time;
  4. percentil DENTRO da mesma função e da mesma competição (métrica ausente = não avaliada, pesos redistribuídos);
  5. avaliações: desempenho por 90 · temporada · regularidade · impacto · contra fortes · potencial · revelação ·
     custo-benefício · geral entre ligas (ajuste de nível ESTIMADO);
  6. função tática pelo perfil de ações; pontos fortes, limitações e o que "não é observado" com os dados abertos.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

OUT_PATH = Path("data/processed/evaluations.parquet")
META_PATH = Path("data/processed/evaluations.json")

# chave curta → (chave na FotMob, rótulo em português, maior é melhor?)
METRICS: Dict[str, tuple] = {
    "goals": ("totalGoals", "gols", True), "assists": ("goalAssists", "assistências", True),
    "xg": ("xg", "xG", True), "xa": ("xa", "xA (assistência esperada)", True),
    "shots": ("totalShots", "finalizações", True), "sot": ("shotsOnTarget", "finalizações no alvo", True),
    "chances": ("chances_created", "chances criadas", True), "drb": ("dribbles_succeeded", "dribles certos", True),
    "drb_t": ("dribbles_succeeded_total", "dribles tentados", True), "tob": ("touches_opp_box", "toques na área rival", True),
    "ft3": ("passes_into_final_third", "passes para o terço final", True),
    "lbp": ("line_breaking_passes", "passes que quebram linhas", True),
    "pass": ("accurate_passes", "passes certos", True), "pass_t": ("accurate_passes_total", "passes tentados", True),
    "lb": ("long_balls_accurate", "bolas longas certas", True), "crs": ("accurate_crosses", "cruzamentos certos", True),
    "rec": ("recoveries", "recuperações", True), "int": ("interceptions", "interceptações", True),
    "tkl": ("matchstats.headers.tackles", "desarmes", True), "clr": ("clearances", "cortes", True),
    "blk": ("shot_blocks", "bloqueios de chute", True), "aer": ("aerials_won", "duelos aéreos ganhos", True),
    "aer_t": ("aerials_won_total", "duelos aéreos disputados", True), "duel_w": ("duel_won", "duelos ganhos", True),
    "duel_l": ("duel_lost", "duelos perdidos", False), "drb_past": ("dribbled_past", "vezes driblado", False),
    "disp": ("dispossessed", "perdas de posse no drible", False), "fouled": ("was_fouled", "faltas sofridas", True),
    "saves": ("saves", "defesas", True), "prevented": ("goals_prevented", "gols evitados", True),
    "err": ("errors_led_to_goal", "erros que viraram gol", False),
}
LABEL = {k: v[1] for k, v in METRICS.items()}
LABEL.update({"pass_pct": "% de passes certos", "drb_pct": "% de dribles certos", "aer_pct": "% de duelos aéreos ganhos",
              "duel_pct": "% de duelos ganhos", "def_adj": "ações defensivas (ajustadas pela posse)",
              "share_att": "fatia da produção ofensiva do time", "rating": "nota média da FotMob"})

FAMILY_OF = {"GK": "GK", "CB": "CB", "LB": "FB", "RB": "FB", "LWB": "FB", "RWB": "FB", "DM": "DM", "CM": "CM",
             "AM": "AM", "LM": "WIDE", "RM": "WIDE", "LW": "WIDE", "RW": "WIDE", "ST": "ST", "CF": "ST"}
FAMILY_PT = {"GK": "goleiro", "CB": "zagueiro", "FB": "lateral", "DM": "volante", "CM": "meia central",
             "AM": "meia ofensivo", "WIDE": "ponta", "ST": "centroavante"}
# pesos por família (métricas "_p90" por 90 minutos; "_pct" eficiência). Só entram as disponíveis.
WEIGHTS = {
    "GK": {"prevented_p90": .45, "saves_p90": .25, "pass_pct": .15, "err_p90": .15},
    "CB": {"aer_pct": .14, "aer_p90": .08, "def_adj": .16, "clr_p90": .08, "blk_p90": .05, "duel_pct": .14,
           "lbp_p90": .14, "pass_pct": .1, "drb_past_p90": .07, "err_p90": .04},
    "FB": {"chances_p90": .14, "xa_p90": .1, "crs_p90": .08, "ft3_p90": .1, "def_adj": .16, "duel_pct": .12,
           "drb_past_p90": .1, "pass_pct": .1, "drb_p90": .05, "aer_pct": .05},
    "DM": {"def_adj": .2, "duel_pct": .12, "lbp_p90": .15, "pass_pct": .15, "ft3_p90": .12, "drb_past_p90": .08,
           "aer_pct": .06, "chances_p90": .07, "err_p90": .05},
    "CM": {"lbp_p90": .14, "ft3_p90": .14, "chances_p90": .14, "xa_p90": .1, "pass_pct": .1, "def_adj": .12,
           "duel_pct": .08, "xg_p90": .08, "drb_p90": .05, "goals_p90": .05},
    "AM": {"chances_p90": .18, "xa_p90": .18, "xg_p90": .14, "goals_p90": .1, "drb_p90": .1, "tob_p90": .1,
           "ft3_p90": .1, "assists_p90": .05, "disp_p90": .05},
    "WIDE": {"xg_p90": .14, "goals_p90": .14, "xa_p90": .14, "chances_p90": .14, "drb_p90": .14, "drb_pct": .05,
             "tob_p90": .1, "assists_p90": .08, "crs_p90": .04, "disp_p90": .03},
    "ST": {"goals_p90": .22, "xg_p90": .2, "sot_p90": .1, "tob_p90": .1, "xa_p90": .08, "chances_p90": .07,
           "assists_p90": .05, "aer_pct": .06, "duel_pct": .05, "rec_p90": .04, "fouled_p90": .03},
}
NOT_OBSERVED = ["pressão sem a bola", "movimentação sem a bola", "posicionamento defensivo", "velocidade e distância"
                " percorrida (só onde a liga mede)"]

# nível das competições — ESTIMATIVA declarada (0–1), refinada pelos jogadores que atuaram em duas competições
TIERS = [
    (r"champions league", 1.0), (r"premier league", 1.0), (r"la ?liga", .96), (r"^bundesliga|germany.*bundesliga", .95),
    (r"brasileir[aã]o s[ée]rie a|campeonato brasileiro s[ée]rie a", .8),
    (r"brasileir[aã]o s[ée]rie b|campeonato brasileiro s[ée]rie b", .64),   # rodada 27: Série B estava baixa
    (r"brasileir[aã]o s[ée]rie c|campeonato brasileiro s[ée]rie c", .52),
    (r"^serie a$|italy|it[aá]lia", .93), (r"ligue 1", .9), (r"europa league", .9), (r"primeira liga|liga portugal", .82),
    (r"eredivisie", .8), (r"libertadores", .82),
    # rodada 27: Arábia/Emirados/Catar ANTES da liga belga — "Saudi Pro League" e "Emirados — Pro League" caíam em
    # "pro league" (Bélgica, 0,76) e os veteranos de lá subiam na lista dos melhores do mundo
    # rodada 28n: Emirados 0,52 → 0,58 e Catar 0,55 (Palacios, 7,97 de nota com gol/assistência quase todo jogo,
    # ficava preso no piso de 63) — ainda abaixo da Série B (0,64), para veterano de lá não subir no topo mundial
    (r"saudi|ar[aá]bia", .64), (r"emirados|emirates|\buae\b", .58), (r"catar|qatar|stars league", .55),
    (r"championship", .78), (r"conference league", .78), (r"jupiler|b[ée]lgica|belgian|^pro league$", .76),
    (r"copa do brasil", .75), (r"s[üu]per lig|turquia", .75), (r"liga profesional|argentina", .74),
    (r"sul-americana|sudamericana", .72), (r"liga mx|m[ée]xico", .72), (r"\bmls\b|major league", .7),
    (r"s[ée]rie b", .64), (r"primera nacional", .55), (r"s[ée]rie c", .52),
    # rodada 27: estaduais (os grandes jogam, mas quem só aparece neles costuma ser de clube pequeno)
    (r"paulist|carioca|mineiro|ga[uú]cho|paranaense|catarinense|baiano|pernambucano|cearense|goiano", .5),
    (r"s[ée]rie d", .38), (r"paragu|urugu|chile|col[ôo]mbia|equador|ecuador|peru", .6), (r"bol[ií]via|venezuela", .5),
]


def _fold(s: Any) -> str:
    # rodada 27: "premier-league"/"super-lig" (endereço do Transfermarkt) viram "premier league"/"super lig" — antes
    # não batiam com nenhuma regra e a Premier League ficava com o nível padrão (0,60, igual à Série B)
    t = unicodedata.normalize("NFKD", str(s or "").lower()).encode("ascii", "ignore").decode()
    return " ".join(t.replace("-", " ").replace("_", " ").split())


# rodada 27: o mesmo campeonato aparecia com dois nomes ("campeonato-brasileiro-serie-a" do Transfermarkt e
# "Brasileirão Série A" da FotMob) — no Scout eram duas ligas. Nome único para exibir e filtrar.
LEAGUE_NAMES = {
    "campeonato brasileiro serie a": "Brasileirão Série A", "brasileirao serie a": "Brasileirão Série A",
    "campeonato brasileiro serie b": "Brasileirão Série B", "brasileirao serie b": "Brasileirão Série B",
    "campeonato brasileiro serie c": "Brasileirão Série C", "brasileirao serie c": "Brasileirão Série C",
    "premier league": "Premier League", "laliga": "La Liga", "la liga": "La Liga", "laliga2": "La Liga 2",
    "bundesliga": "Bundesliga", "2 bundesliga": "2. Bundesliga", "serie a": "Serie A", "ligue 1": "Ligue 1",
    "ligue 2": "Ligue 2", "liga portugal": "Liga Portugal", "liga portugal bwin": "Liga Portugal",
    "eredivisie": "Eredivisie", "super lig": "Süper Lig", "saudi pro league": "Arábia Saudita — Saudi Pro League",
    "major league soccer": "MLS", "mls": "MLS", "liga mx": "Liga MX",
    "jupiler pro league": "Bélgica — Pro League", "championship": "Championship",
    "torneo apertura": "Argentina — Liga Profesional", "liga profesional de futbol": "Argentina — Liga Profesional",
}


def canonical_league(name: Any) -> Any:
    if not isinstance(name, str) or not name.strip():
        return name
    k = _fold(name)
    return LEAGUE_NAMES.get(k, name)


@lru_cache(maxsize=None)
def _tier_patterns() -> tuple:
    return tuple((re.compile(_fold(pat)), v) for pat, v in TIERS)


@lru_cache(maxsize=20_000)
def prior_level(comp: str) -> float:
    c = _fold(comp)
    for pat, v in _tier_patterns():
        if pat.search(c):
            return v
    return .6


# ------------------------------------------------------------------ 1. jogo a jogo
def player_games(db, days: int = 400, *, since: Optional[str] = None, until: Optional[str] = None,
                 audit: Optional[Dict[str, Any]] = None) -> pd.DataFrame:
    """Rodada 29 (validação): `since`/`until` fixam a janela [since, until) — `until` exclusivo garante que o backtest
    (src/validation/backtest.py) só enxergue jogos ANTES da data de corte. Sem eles, vale a janela de `days` até hoje.
    `audit` (rodada 34): recebe em `audit["antes"]` as linhas de todas as fontes, antes de cada partida ficar com uma só."""
    from src.data_hub.gender import comp_sql

    if since is None:
        since = (date.today() - timedelta(days=int(days))).isoformat()
    window = f"SELECT match_id FROM matches WHERE match_date >= ?{' AND match_date < ?' if until else ''}"
    end_m = " AND m.match_date < ?" if until else ""
    cols = ", ".join(f"json_extract(p.stats_json, '$.\"{k}\"') AS {short}" for short, (k, _, _) in METRICS.items())
    q = f"""SELECT p.match_id, p.team_name, p.player_name, p.position, p.minutes, p.rating, {cols},
                   m.match_date, m.competition_name AS comp, m.season_name AS season, m.home_team_name, m.away_team_name,
                   m.home_score, m.away_score, l.starter, l.lpos, l.lteam, l.n AS _names, COALESCE(m.data_source, '') AS src
            FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id
            LEFT JOIN (SELECT match_id, player_name, COUNT(*) AS n, MAX(is_starter) AS starter, MAX(position) AS lpos,
                              MAX(team_name) AS lteam
                       FROM match_lineups WHERE match_id IN ({window}) GROUP BY match_id, player_name) l
                   ON l.match_id = p.match_id AND l.player_name = p.player_name
            WHERE m.match_date >= ?{end_m} AND COALESCE(p.minutes, 0) > 0{comp_sql([], "m")}
              AND COALESCE(m.data_source, '') NOT IN ('simulated', 'upload')"""
    span = [since, until] if until else [since]
    with db.connect() as conn:
        g = pd.read_sql_query(q, conn, params=span * 2)
        if g.empty:
            return g
        g = _attach_sides(conn, g, window, span)
    from src.data_hub.same_match import groups
    from src.data_lake.ids import player_core, team_core
    from src.squad.planner import national_team_key
    from src.squad.positions import exact_roles

    g = g[~g["team_name"].map(lambda t: bool(national_team_key(str(t or ""))))].copy()   # seleção não entra
    g["core"] = g["player_name"].map(player_core)
    g["day"] = g["match_date"].astype(str).str[:10]
    num = list(METRICS) + ["minutes", "rating", "team_poss"]
    for c in num:
        g[c] = pd.to_numeric(g[c], errors="coerce")
    # posição: a da ESCALAÇÃO (desenho do jogo) primeiro; a do número por jogador só se não houver; "D?/M?/F?" = só setor
    # rodada 34: o mesmo leitor da Escalação. O antigo não conhecia os códigos da ESPN — a vaga 9 ("F"), "CM-L", "CD" e "CF-R" ficavam
    # sem função (1 em cada 4 titulares da ESPN na base real) e os volantes do 4-2-3-1 ("LM"/"RM") eram lidos como pontas.
    pos = g["lpos"].where(g["lpos"].notna() & (g["lpos"].astype(str).str.strip() != ""), g["position"])
    g["role"] = exact_roles(pos, g["src"], g["formation"], g["wide"])
    # rodada 34: o mesmo jogo em duas fontes é reconhecido pelos ATLETAS, não pela grafia do clube, e fica com uma delas; o nome do
    # clube e o rótulo da temporada são decididos antes, com as duas à vista
    g = g.reset_index(drop=True)
    team = g["side"].where(g["side"].ne(""), "=" + g["team_name"].astype(str))
    g["game"], g["squad"] = groups(g[["match_id", "core", "day", "home_score", "away_score"]].assign(team=team))
    g["team_name"], g["season"] = _club_names(g), _season_names(g)
    if audit is not None:
        audit["antes"] = g
    g = _one_source(g)
    # o que sobrar (jogo com poucos atletas em comum): mesmo atleta, dia e clube → a linha com mais números
    g["_n"] = g[list(METRICS)].notna().sum(axis=1)
    # rodada 27p: a chave inclui o TIME — homônimos de clubes diferentes no mesmo dia não somem mais
    g["_tc"] = g["team_name"].map(team_core)
    g = g.sort_values(["_n", "minutes", "match_id", "player_name"], ascending=[False, False, True, True], kind="stable")
    g = g.drop_duplicates(["core", "day", "_tc"]).drop(columns=["_n", "_tc", "squad"])
    # rodada 34: o lado vem de `match_sides`; time que não dá para situar fica sem adversário (antes virava visitante)
    home, known = g["side"].eq("h"), g["side"].ne("")
    g["home"] = home.astype("boolean").where(known)
    g["opponent"] = g["away_team_name"].where(home, g["home_team_name"]).where(known, None)
    gf = np.where(home, g["home_score"], g["away_score"]).astype(float)
    ga = np.where(home, g["away_score"], g["home_score"]).astype(float)
    g["result"] = pd.Series(np.where(gf > ga, "V", np.where(gf == ga, "E", "D")), index=g.index, dtype=object).where(known, None)
    g["starter"] = pd.to_numeric(g["starter"], errors="coerce")
    g["starter"] = g["starter"].fillna((g["minutes"] >= 60).astype(float))   # sem escalação: 60+ min ≈ titular
    return g.reset_index(drop=True)


def _one_source(g: pd.DataFrame) -> pd.DataFrame:
    """Rodada 34 — cada partida real com UMA fonte: a que MEDE mais números naquele jogo (contar números escritos premiava quem escreve
    os zeros). Das outras fontes vêm só a nota, a escalação e a posse que faltarem e o atleta que ela não lista.

    Antes a escolha era atleta por atleta, pelo nome do clube: nomes diferentes contavam o jogo 2× e, com nomes iguais, um jogo ficava
    em duas partidas (a % dos minutos do time caía pela metade). `game` é a partida real; `match_id` continua sendo a da fonte da linha."""
    twin = g.groupby("game")["match_id"].transform("nunique").gt(1)
    if not twin.any():
        return g
    x = g[twin]
    has = x[[*METRICS, "rating"]].notna().groupby(x["match_id"]).any().sum(axis=1).rename("mede")
    rank = x.groupby("match_id").agg(game=("game", "first"), n=("core", "size")).join(has).reset_index()
    rank = rank.sort_values(["game", "mede", "n", "match_id"], ascending=[True, False, False, True], kind="stable")
    main = rank.drop_duplicates("game")["match_id"]
    order = x["match_id"].map(pd.Series(range(len(rank)), index=rank["match_id"]))
    x = x.assign(_o=order).sort_values(["_o", "minutes", "player_name"], ascending=[True, False, True], kind="stable")
    x = x.drop_duplicates(["match_id", "squad", "core"])
    is_main = x["match_id"].isin(set(main))
    a, b = x[is_main].copy(), x[~is_main]
    donor = b.drop_duplicates(["squad", "core"]).set_index(["squad", "core"])
    key = pd.MultiIndex.from_frame(a[["squad", "core"]])
    for c in ("rating", "team_poss", "starter"):
        a[c] = a[c].fillna(pd.Series(donor[c].reindex(key).to_numpy(), index=a.index))
    a["role"] = a["role"].where(a["role"].ne(""), pd.Series(donor["role"].reindex(key).to_numpy(), index=a.index).fillna(""))
    alone = b[~pd.MultiIndex.from_frame(b[["squad", "core"]]).isin(key)].drop_duplicates(["squad", "core"])
    extra = _not_listed(alone, a[~key.isin(donor.index)])
    return pd.concat([g[~twin], a.drop(columns="_o"), extra.drop(columns="_o")]).sort_index().reset_index(drop=True)


def _not_listed(alone: pd.DataFrame, mine: pd.DataFrame) -> pd.DataFrame:
    """Dos atletas que só a outra fonte lista (`alone`), os que faltam mesmo na principal. Se a principal também tem nomes sem par
    (`mine`), são as mesmas pessoas com outra grafia: saem tantos quantos, primeiro os de nome parecido, depois os de minutos iguais."""
    spare = mine.groupby("squad").size().reindex(alone["squad"]).fillna(0).to_numpy()
    n = alone.groupby("squad")["core"].transform("size").to_numpy()
    keep = alone[spare == 0]
    some = alone[(spare > 0) & (n > spare)]
    if some.empty:
        return keep.copy()
    from src.scout.engine import name_match

    out = [keep]
    theirs = dict(tuple(mine.groupby("squad")))
    for squad, x in some.groupby("squad"):
        for m in theirs[squad].sort_values("core", kind="stable").itertuples():
            like = [not name_match(m.player_name, p) for p in x["player_name"]]
            x = x.assign(_l=like, _d=(x["minutes"] - m.minutes).abs()).sort_values(["_l", "_d", "core"], kind="stable").iloc[1:]
        out.append(x.drop(columns=["_l", "_d"]))
    return pd.concat(out).copy()


def _club_names(g: pd.DataFrame) -> pd.Series:
    """Um nome só por clube: o mais usado. Une o que duas fontes escreveram no MESMO jogo (em 2 jogos ou mais e em 80% dos jogos em
    comum daquele nome) e, dentro da competição, as grafias do mesmo núcleo ("Santos" × "Santos FC")."""
    from src.data_lake.ids import team_core

    u = g[["match_id", "game", "squad", "comp", "team_name"]].drop_duplicates(["match_id", "squad", "team_name"])
    freq = u["team_name"].value_counts()
    better = lambda a, b: (-freq.get(a, 0), a) < (-freq.get(b, 0), b)
    to: Dict[str, str] = {}
    pairs: Dict[tuple, int] = {}
    total: Dict[str, int] = {}
    linked = u[u.groupby("squad")["match_id"].transform("nunique").gt(1)]
    for names in linked.groupby("squad")["team_name"].unique():
        for x in names:
            total[x] = total.get(x, 0) + 1
            for y in names:
                if x != y:
                    pairs[(x, y)] = pairs.get((x, y), 0) + 1
    for (x, y), n in sorted(pairs.items(), key=lambda i: (-i[1], i[0])):
        if n >= 2 and n >= .8 * total[x] and better(y, x):
            to.setdefault(x, y)

    def last(name: str) -> str:
        seen = {name}
        while to.get(name) and to[name] not in seen:
            name = to[name]
            seen.add(name)
        return name

    name = g["team_name"].map({n: last(n) for n in freq.index}).fillna(g["team_name"])
    k = pd.DataFrame({"comp": u["comp"], "name": name[u.index]}).groupby(["comp", "name"], as_index=False).size()
    k["core"] = k["name"].map(team_core)
    k = k[k["core"].ne("")].sort_values(["comp", "core", "size", "name"], ascending=[True, True, False, True], kind="stable")
    k["best"] = k.groupby(["comp", "core"])["name"].transform("first")
    k = k[k["best"] != k["name"]].set_index(["comp", "name"])["best"]
    if k.empty:
        return name
    return pd.Series(k.reindex(pd.MultiIndex.from_arrays([g["comp"], name])).to_numpy(), index=g.index).fillna(name)


def _season_names(g: pd.DataFrame) -> pd.Series:
    """Um rótulo só por temporada: a ESPN chama 2026/27 de "2026" e a FotMob de "2026-2027" (`comp_names.harmonize_seasons`)."""
    from src.data_hub.comp_names import comp_key, harmonize_seasons

    u = g[["comp", "season", "day"]].drop_duplicates().reset_index(drop=True)
    u["key"] = harmonize_seasons(u, "comp", "season", "day")
    u["ck"] = u["comp"].map(comp_key)
    n = u.merge(g.groupby(["comp", "season", "day"], as_index=False).size(), on=["comp", "season", "day"])
    n = n[n["key"].str.contains("/").eq(n["season"].astype(str).str.contains("[/-]"))]       # "2026" não serve de rótulo para 2026/27
    n = n.groupby(["ck", "key", "season"], as_index=False)["size"].sum()
    n = n.sort_values(["size", "season"], ascending=[False, True], kind="stable").drop_duplicates(["ck", "key"])
    label = n.set_index(["ck", "key"])["season"]
    u["label"] = label.reindex(pd.MultiIndex.from_frame(u[["ck", "key"]])).to_numpy()
    u["label"] = u["label"].where(u["label"].notna(), u["key"])
    return pd.Series(u.set_index(["comp", "season", "day"])["label"].reindex(pd.MultiIndex.from_frame(g[["comp", "season", "day"]])).to_numpy(),
                     index=g.index)


def _attach_sides(conn, g: pd.DataFrame, window: str, span: List[str]) -> pd.DataFrame:
    """Rodada 34: escalação, desenho e posse entram pelo LADO do jogo (`match_sides`), não pelo nome do time. A FotMob escreve o clube
    de um jeito na escalação e de outro nos números do atleta ("Inter" × "Internazionale") em 1 de cada 3 atuações da base real."""
    from src.data_hub.match_sides import match_sides
    from src.squad.positions import WIDE_FORWARDS

    ends = g.drop_duplicates("match_id").set_index("match_id")[["home_team_name", "away_team_name"]]
    side = lambda d: match_sides(d["match_id"], d["team_name"], *(d["match_id"].map(ends[c]) for c in ends))

    def by_team(sql: str) -> pd.DataFrame:                            # uma linha por time em cada partida, com o lado
        d = pd.read_sql_query(sql, conn, params=span)
        d = d[d["match_id"].isin(ends.index)].reset_index(drop=True)
        return d.assign(side=side(d))

    wide = ", ".join(f"'{c}'" for c in sorted(WIDE_FORWARDS))
    xi = by_team(f"SELECT match_id, team_name, MAX(formation) AS formation, MAX(UPPER(TRIM(COALESCE(position, ''))) IN ({wide})) AS wide "
                 f"FROM match_lineups WHERE match_id IN ({window}) GROUP BY match_id, team_name")
    poss = by_team(f"SELECT match_id, team_name, value AS team_poss FROM match_team_stats WHERE stat_key = 'possession_pct' "
                   f"AND match_id IN ({window})")
    g["side"] = side(g)
    # a escalação foi achada pelo nome do atleta na partida: de que time ela é?
    side_of = dict(zip(zip(xi["match_id"], xi["team_name"]), xi["side"]))
    lside = pd.Series([side_of.get(k, "") for k in zip(g["match_id"], g["lteam"])], index=g.index, dtype=object)
    twice = g["_names"].fillna(0).ge(2)                               # homônimos nos dois times
    # nome do time que não dá para situar: vale o lado em que TODOS os atletas dele estão escalados
    told = g.assign(l=lside)[lside.ne("") & ~twice].groupby(["match_id", "team_name"])["l"].agg(["min", "max"])
    told = told["min"].where(told["min"] == told["max"])
    team = pd.MultiIndex.from_arrays([g["match_id"], g["team_name"]])
    g["side"] = g["side"].where(g["side"].ne(""), pd.Series(told.reindex(team).to_numpy(), index=g.index)).fillna("")
    g["starter"] = pd.to_numeric(g["starter"], errors="coerce").astype(float)
    g.loc[twice | (lside.ne("") & g["side"].ne("") & lside.ne(g["side"])), ["starter", "lpos"]] = np.nan
    for i, m, t, n, s in g.loc[twice, ["match_id", "team_name", "player_name", "side"]].itertuples(name=None):
        rows = conn.execute("SELECT team_name, is_starter, position FROM match_lineups WHERE match_id = ? AND player_name = ?",
                            (int(m), n)).fetchall()
        own = [r for r in rows if r[0] == t] or [r for r in rows if s and side_of.get((m, r[0])) == s]
        if own:
            g.at[i, "starter"], g.at[i, "lpos"] = own[0][1], own[0][2]
    # posse e desenho do time; sem lado, só com o nome idêntico
    key = lambda d: pd.MultiIndex.from_arrays([d["match_id"], d["side"].where(d["side"].ne(""), "=" + d["team_name"].astype(str))])
    mine = key(g)
    for d, cols in ((poss, ["team_poss"]), (xi, ["formation", "wide"])):
        d = d.set_axis(key(d))
        d = d[~d.index.duplicated()]
        for c in cols:
            g[c] = d[c].reindex(mine).to_numpy()
    return g.drop(columns=["lteam", "_names"])


def opponent_strength(db, comps: Sequence[str], days: int = 400, *, since: Optional[str] = None,
                      until: Optional[str] = None) -> Dict[tuple, float]:
    """Força 0–100 de cada time POR competição (PageRank dos resultados), para classificar o adversário de cada jogo.
    `until` (exclusivo) limita aos jogos antes do corte (backtest sem vazamento de futuro)."""
    from src.analytics.pagerank import team_strength

    if since is None:
        since = (date.today() - timedelta(days=int(days))).isoformat()
    out: Dict[tuple, float] = {}
    comps = [c for c in dict.fromkeys(comps) if c]
    if not comps:
        return out
    ph = ",".join("?" * len(comps))
    with db.connect() as conn:
        m = pd.read_sql_query(f"SELECT competition_name AS comp, home_team_name, away_team_name, home_score, away_score "
                              f"FROM matches WHERE match_date >= ?{' AND match_date < ?' if until else ''} "
                              f"AND competition_name IN ({ph}) AND home_score IS NOT NULL",
                              conn, params=[since, *([until] if until else []), *comps])
    for comp, grp in m.groupby("comp"):
        st = team_strength(grp)
        for r in st.itertuples():
            out[(comp, r.time)] = float(r.forca_pagerank)
    return out


# ------------------------------------------------------------------ 2–3. uso + produção
def _group_mode(df: pd.DataFrame, keys: List[str], col: str) -> pd.Series:
    """Moda de `col` por grupo, vetorizada: mais frequente; empate → menor valor (igual a Series.mode().iat[0])."""
    cnt = df.groupby(keys + [col], sort=False, observed=True).size().reset_index(name="_n")
    cnt = cnt.sort_values(["_n", col], ascending=[False, True], kind="mergesort").drop_duplicates(keys)
    idx = cnt.set_index(keys).index if len(keys) > 1 else pd.Index(cnt[keys[0]])
    return pd.Series(cnt[col].to_numpy(), index=idx)


RARE = ("err",)                  # a fonte só escreve quando acontece: numa partida inteira sem nenhum, ausente é zero
DEFENSIVE = ["tkl", "int", "rec"]
MIN_COVERED = .5                 # taxa (por 90, %) só quando medida em metade dos minutos do jogador; o total fica com a cobertura
ESSENTIAL = {"GK": "prevented_p90"}     # goleiro sem gols evitados: defesas e passe dizem mais do time do que dele


def coverage(g: pd.DataFrame) -> pd.DataFrame:
    """Rodada 34 — em quais atuações a fonte MEDE cada métrica (nelas, ausente = zero: a FotMob omite o zero).

    A unidade é a PARTIDA, com goleiro e linha separados: se a fonte escreveu a métrica para alguém daquele grupo no jogo, ela
    foi medida ali. Antes valia para a fonte inteira ("aparece em 20% das linhas"): os jogos da ESPN só com a súmula contavam
    como 0 passes e 0 desarmes, e o que só goleiro ou só algumas ligas têm (defesas, gols evitados, passes que quebram linhas)
    nunca entrava. Métrica rara (`RARE`): zero onde há ficha detalhada e a fonte registra aquele evento na competição."""
    has = g[list(METRICS)].notna().to_numpy()
    at = {m: j for j, m in enumerate(METRICS)}
    match = pd.factorize(g["match_id"])[0]
    keeper = has[:, at["saves"]] | g["role"].eq("GK").to_numpy()
    seen = lambda col, groups: (np.bincount(groups, weights=has[:, col]) > 0)[groups]
    side = match * 2 + keeper
    out = np.column_stack([seen(j, side) for j in range(has.shape[1])])
    src = g["src"].astype(str) if "src" in g else pd.Series("", index=g.index)
    place = pd.factorize(src + "|" + g["comp"].astype(str))[0]
    for m in RARE:
        out[:, at[m]] = seen(at["pass"], match) & seen(at[m], place)
    return pd.DataFrame(out & has.any(axis=1)[:, None], index=g.index, columns=list(METRICS))


def aggregate(g: pd.DataFrame, strength: Dict[tuple, float]) -> pd.DataFrame:
    if g.empty:
        return pd.DataFrame()
    g = g.copy()
    g["opp_str"] = [strength.get((c, o)) for c, o in zip(g["comp"], g["opponent"])]
    # adversário forte = terço de cima da força na competição
    g["opp_rank"] = g.groupby("comp")["opp_str"].rank(pct=True)
    g["vs_strong"] = g["opp_rank"] >= 2 / 3
    g["vs_weak"] = g["opp_rank"] <= 1 / 3
    # fatia da produção ofensiva do time em cada jogo (xG + xA)
    g["att"] = g["xg"].fillna(0) + g["xa"].fillna(0)
    real = g["game"] if "game" in g else g["match_id"]              # a partida real: o atleta que só a outra fonte lista é do mesmo jogo
    team_att = g.groupby([real, "team_name"])["att"].transform("sum")
    g["share_att_g"] = np.where(team_att > 0, g["att"] / team_att, np.nan)
    g["team_rating"] = g.groupby([real, "team_name"])["rating"].transform("mean")
    # ações defensivas ajustadas pela posse: quem defende pouco porque o time tem a bola não é punido
    cov = coverage(g)
    poss_opp = (100 - g["team_poss"]).clip(lower=20)
    defs = g[DEFENSIVE].fillna(0).sum(axis=1).where(cov[DEFENSIVE].all(axis=1))        # as três medidas, ou o jogo não conta
    g["def_raw"] = defs
    g["def_adj_g"] = np.where(g["team_poss"].notna(), defs * 50 / poss_opp, defs)
    key = ["core", "comp", "season", "team_name"]
    G = g.groupby(key, sort=False)
    # rodada 28t (TIL-013): moda e titularidades sem função Python por grupo (era ~75% do tempo: 571 mil atuações
    # levavam ~5 min). Mesmo resultado: moda = valor mais frequente, empate → o menor (como Series.mode().iat[0]).
    g["_starter1"] = (g["starter"] >= 1).astype(int)
    # último jogo: o máximo é tirado do código da data em ordem (o máximo de TEXTO rodava grupo a grupo em Python)
    code, days = pd.factorize(g["day"], sort=True)
    g["_day_code"] = code
    out = G.agg(games=("match_id", "size"), minutes=("minutes", "sum"), starts=("_starter1", "sum"),
                last_game=("_day_code", "max")).reset_index()
    out["last_game"] = pd.Series(days, dtype=g["day"].dtype).reindex(out["last_game"].where(out["last_game"] >= 0)
                                                                     ).to_numpy()
    out.insert(len(key), "player_name", pd.Series(out.set_index(key).index.map(_group_mode(g, key, "player_name")),
                                                  index=out.index))
    out["starts"] = out["starts"].astype(int)
    out["subs"] = out["games"] - out["starts"]
    with_role = g[g["role"].astype(str) != ""]
    role_mode = _group_mode(with_role, key, "role")
    out["role"] = pd.Series(out.set_index(key).index.map(role_mode), index=out.index).fillna("")
    # rodada 19: só entrou do banco nesta competição → usa a posição dele nos OUTROS jogos (qualquer competição)
    core_mode = _group_mode(with_role, ["core"], "role")
    blank = out["role"] == ""
    out.loc[blank, "role"] = out.loc[blank, "core"].map(core_mode).fillna("")
    out["family"] = out["role"].map(FAMILY_OF).fillna("")
    tg = real.groupby([g["comp"], g["season"], g["team_name"]]).nunique()
    out["team_games"] = pd.Series(out.set_index(["comp", "season", "team_name"]).index.map(tg), index=out.index
                                  ).fillna(out["games"]).astype(int)
    out["min_share"] = (out["minutes"] / (out["team_games"] * 90).clip(lower=1)).clip(upper=1).round(3)
    # rodada 27p: o denominador é POR MÉTRICA — só os minutos dos jogos em que ela foi medida. Rodada 34: medida NA PARTIDA
    # (`coverage`), não "pela fonte": ausente num jogo medido é zero; jogo sem a métrica não entra na conta.
    # Agrega as colunas derivadas em bloco: evita fragmentar g e out com dezenas de insercoes.
    cov_frame = cov.mul(g["minutes"], axis=0)
    cov_sums = cov_frame.groupby([g[c] for c in key], sort=False).sum()
    cov_by = {m: cov_sums[m].to_numpy() for m in METRICS}
    # rodada 34: um jogo medido em vinte não vira taxa da temporada — `_tot` e `_min_cob` dizem o que foi visto, a taxa é lacuna
    enough = {m: (c > 0) & (c >= MIN_COVERED * out["minutes"].to_numpy()) for m, c in cov_by.items()}

    metric_columns = {}
    for m in METRICS:
        tot = G[m].sum(min_count=1).fillna(0).values
        cov_m = cov_by[m]
        metric_columns[f"{m}_tot"] = np.where(cov_m > 0, tot, np.nan)
        metric_columns[f"{m}_p90"] = np.where(enough[m], tot * 90 / np.clip(cov_m, 1, None), np.nan)
        metric_columns[f"{m}_min_cob"] = cov_m
    out = pd.concat([out, pd.DataFrame(metric_columns, index=out.index)], axis=1)
    def ratio(a, b, minimum=5):
        ta, tb = out[f"{a}_tot"], out[f"{b}_tot"]
        return (100 * ta / tb).where((tb >= minimum) & enough[b])
    out["pass_pct"], out["drb_pct"], out["aer_pct"] = ratio("pass", "pass_t"), ratio("drb", "drb_t"), ratio("aer", "aer_t")
    dsum = out["duel_w_tot"] + out["duel_l_tot"]
    out["duel_pct"] = (100 * out["duel_w_tot"] / dsum).where((dsum >= 10) & enough["duel_w"] & enough["duel_l"])
    dmin = g["minutes"].where(g["def_adj_g"].notna(), 0)
    g["_dw"] = g["def_adj_g"].fillna(0)
    out["def_min_cob"] = g.assign(_dm=dmin).groupby(key, sort=False)["_dm"].sum().values
    out["def_adj"] = (G["_dw"].sum().values * 90 / out["def_min_cob"].clip(lower=1)).where(
        (out["def_min_cob"] > 0) & (out["def_min_cob"] >= MIN_COVERED * out["minutes"]))
    out["share_att"] = G["share_att_g"].mean().values
    rated = g[(g["minutes"] >= 20) & g["rating"].notna()]
    R = rated.groupby(key)
    _idx = out.set_index(key).index

    class _I:                                         # idx.map(...) devolvendo Series alinhada a `out`
        @staticmethod
        def map(obj):
            return pd.Series(_idx.map(obj), index=out.index)

    idx = _I()
    out["rating"] = idx.map(R["rating"].mean())
    out["rating_sd"] = idx.map(R["rating"].std()).where(idx.map(R.size()).fillna(0) >= 3)
    out["rating_games"] = idx.map(R.size()).fillna(0).astype(int)
    out["good_games"] = idx.map(rated.assign(_g=rated["rating"] >= 7.0).groupby(key)["_g"].sum()).fillna(0).astype(int)
    out["rating_vs_team"] = idx.map((rated["rating"] - rated["team_rating"]).groupby([rated[k] for k in key]).mean())
    g["_ga"] = g["goals"].fillna(0) + g["assists"].fillna(0)
    at_home = g["home"].astype("boolean")                          # sem lado conhecido (vazio) = nem em casa nem fora
    for tag, mask in (("strong", g["vs_strong"]), ("weak", g["vs_weak"]), ("home", at_home.fillna(False)), ("away", (~at_home).fillna(False))):
        part = g[mask & (g["minutes"] >= 20)]
        P = part.groupby(key)
        out[f"games_{tag}"] = idx.map(P.size()).fillna(0).astype(int)
        out[f"rating_{tag}"] = idx.map(P["rating"].mean())
        pm = idx.map(P["minutes"].sum())
        out[f"ga90_{tag}"] = idx.map(P["_ga"].sum()) * 90 / pm.where(pm > 0)
    last5 = rated.sort_values("day", kind="stable").groupby(key).tail(5).groupby(key)
    l5 = idx.map(last5["rating"].mean())
    n5 = idx.map(last5.size()).fillna(0)
    out["trend"] = (l5 - out["rating"]).where(n5 >= 3)
    out["n_metrics"] = out[[f"{m}_p90" for m in METRICS]].notna().sum(axis=1)
    return out


# ------------------------------------------------------------------ 4. percentis e avaliações
def _pct_within(df: pd.DataFrame, col: str, by: List[str], higher: bool = True) -> pd.Series:
    v = pd.to_numeric(df[col], errors="coerce") if col in df else pd.Series(np.nan, index=df.index)
    p = v.groupby([df[b] for b in by]).rank(pct=True) * 100
    return p if higher else 100 - p


def league_factors(players: pd.DataFrame) -> pd.DataFrame:
    """Nível de cada competição: estimativa prévia (TIERS) corrigida pelos MESMOS jogadores que atuaram em duas
    competições na janela (diferença de nota média FotMob, ≥ 270 min em cada). Encolhida para a estimativa prévia pelo
    número de pares: com poucos pares, vale a estimativa; com muitos, os dados."""
    comps = sorted(players["comp"].dropna().unique())
    prior = {c: prior_level(c) for c in comps}
    p = players[(players["minutes"] >= 270) & players["rating"].notna()]
    pairs: Dict[str, List[float]] = {c: [] for c in comps}
    p = p[p.groupby("core")["comp"].transform("nunique") >= 2]        # quem jogou uma só não forma par (laço só no resto)
    for core, x in p.groupby("core"):
        xs = x.groupby("comp")["rating"].mean()
        mean = xs.mean()
        for c, v in xs.items():
            # nota acima da média do próprio jogador = competição mais fácil para ele
            pairs[c].append(float(v - mean))
    rows = []
    for c in comps:
        d = pairs[c]
        n = len(d)
        est = prior[c] - 0.25 * float(np.mean(d)) if n else prior[c]   # +0,4 de nota ≈ −0,1 de nível
        w = n / (n + 20)
        lvl = float(np.clip((1 - w) * prior[c] + w * est, .25, 1.0))
        rows.append({"comp": c, "nivel": round(lvl, 3), "nivel_previo": prior[c], "pares": n,
                     "base": "estimativa prévia" if n == 0 else f"prévia + {n} jogador(es) em duas competições"})
    return pd.DataFrame(rows)


def evaluate(players: pd.DataFrame, ages: Optional[Dict[str, float]] = None,
             values: Optional[Dict[str, float]] = None, levels: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    d = players.copy()
    if d.empty:
        return d
    by = ["comp", "family"]
    perf = pd.Series(0.0, index=d.index)
    wsum = pd.Series(0.0, index=d.index)
    nused = pd.Series(0, index=d.index)
    essential = pd.Series(True, index=d.index)
    for fam, weights in WEIGHTS.items():
        idx = d.index[d["family"] == fam]
        if not len(idx):
            continue
        for col, w in weights.items():
            if col not in d:
                continue
            base = col.replace("_p90", "")
            higher = METRICS.get(base, (None, None, True))[2] if base in METRICS else True
            p = _pct_within(d.loc[idx], col, by, higher)
            ok = p.notna()
            if ESSENTIAL.get(fam) == col:
                essential.loc[p.index[~ok]] = False
            perf.loc[p.index[ok]] += p[ok] * w
            wsum.loc[p.index[ok]] += w
            nused.loc[p.index[ok]] += 1
    raw = (perf / wsum).where((nused >= 3) & essential)
    m = d["minutes"].fillna(0)
    d["metricas_usadas"] = nused
    d["desempenho_bruto"] = raw.round(1)
    # encolhimento bayesiano: poucos minutos puxam para a média da função NA competição
    d["desempenho_90"] = (50 + (raw - 50) * m / (m + 900)).round(1)
    usage = (d["min_share"].fillna(0).clip(0, 1) * 100)
    d["temporada"] = (0.72 * d["desempenho_90"] + 0.28 * usage).where((m >= 900) & (d["min_share"] >= 0.35)).round(1)
    rg = d["rating_games"].fillna(0)
    good = d["good_games"] / rg.replace(0, np.nan)
    stab = (1 - (d["rating_sd"] / 1.2).clip(0, 1))
    d["regularidade"] = (100 * (0.6 * good + 0.4 * stab)).where(rg >= 8).round(1)
    sh = _pct_within(d, "share_att", by)
    rv = _pct_within(d, "rating_vs_team", by)
    att_family = d["family"].isin(["AM", "WIDE", "ST", "CM"])
    d["impacto"] = (np.where(att_family, 0.4 * sh.fillna(50) + 0.25 * rv.fillna(50), 0.15 * sh.fillna(50) + 0.5 * rv.fillna(50))
                    + 0.35 * usage).round(1)
    d.loc[m < 600, "impacto"] = np.nan
    vs = _pct_within(d.assign(_r=d["rating_strong"]), "_r", by)
    d["contra_fortes"] = vs.where(d["games_strong"] >= 3).round(1)
    d["dif_fortes_fracos"] = (d["rating_strong"] - d["rating_weak"]).round(2)
    ages = ages or {}
    values = values or {}
    d["idade"] = d["core"].map(ages)
    d["valor_eur"] = d["core"].map(values)
    young = d["idade"] <= 23
    age_bonus = ((23 - d["idade"]).clip(0, 6) / 6 * 100)
    d["potencial"] = (0.5 * d["desempenho_90"] + 0.25 * usage + 0.25 * age_bonus).where(young & (m >= 450)).round(1)
    peers = d[d["idade"] <= 21]
    d["revelacao"] = np.nan
    if not peers.empty:
        rp = _pct_within(peers, "desempenho_90", ["family"])
        d.loc[rp.index, "revelacao"] = rp.where(peers["minutes"] >= 600).round(1)
    vp = np.log1p(pd.to_numeric(d["valor_eur"], errors="coerce")).groupby(d["family"]).rank(pct=True) * 100
    d["custo_beneficio"] = (50 + (d["desempenho_90"] - vp) / 2).where(vp.notna() & (m >= 900)).round(1)
    lf = league_factors(d)
    lv_map = dict(zip(lf["comp"], lf["nivel"]))
    if levels is not None and not levels.empty:           # modelo aprendido (3 anos) manda quando existe
        lv_map.update(dict(zip(levels["comp"], levels["nivel"])))
    lvl = d["comp"].map(lv_map).fillna(d["comp"].map(prior_level))
    d["nivel_competicao"] = lvl
    base = d["temporada"].fillna(d["desempenho_90"].where(m >= 900))
    # geral entre ligas: o desempenho DENTRO da competição levado à régua de nível (estimativa declarada)
    d["geral_entre_ligas"] = (base * (0.45 + 0.55 * lvl)).round(1)
    # Rodada 18: percentis da função calculados de uma vez (antes: cada jogador × todos os colegas → travava na base grande)
    pre = pd.DataFrame({c: _strict_pct(d, c) for c in FUNC_COLS}, index=d.index)
    recs = pre.to_dict("records")
    d["funcao"] = [_classify(f, (lambda c, r=r: None if pd.isna(r.get(c)) else float(r[c])))
                   for f, r in zip(d["family"], recs)]
    d["confianca_amostra"] = np.select([m >= 1800, m >= 900, m >= 450], ["alta", "média", "baixa"], "muito baixa")
    return d


def _p(df: pd.DataFrame, row, col: str, higher: bool = True) -> Optional[float]:
    if col not in df or pd.isna(row.get(col)):
        return None
    peers = pd.to_numeric(df.loc[(df["family"] == row["family"]) & (df["comp"] == row["comp"]), col], errors="coerce").dropna()
    if len(peers) < 8:
        return None
    p = float((peers < row[col]).mean() * 100)
    return p if higher else 100 - p


def _avg(*xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


FUNC_COLS = ["chances_p90", "ft3_p90", "crs_p90", "def_adj", "duel_pct", "lbp_p90", "pass_pct", "xa_p90",
             "goals_p90", "xg_p90", "tob_p90", "rec_p90", "drb_p90", "aer_pct", "clr_p90"]


def _strict_pct(df: pd.DataFrame, col: str) -> pd.Series:
    """Igual a `_p` para TODOS de uma vez: % dos colegas (mesma função e competição) com valor MENOR; vazio se < 8."""
    if col not in df:
        return pd.Series(np.nan, index=df.index)
    v = pd.to_numeric(df[col], errors="coerce")
    g = v.groupby([df["family"], df["comp"]])
    n = g.transform("count")
    r = g.rank(method="min")
    return ((r - 1) / n * 100).where(n >= 8)


def _function(row, df: pd.DataFrame) -> str:
    """Função tática pelo PERFIL de ações (não pela posição cadastrada) — versão de uma linha só."""
    return _classify(row.get("family"), lambda c: _p(df, row, c))


def _classify(f, P) -> str:
    """P(col) → percentil dentro da função (ou None)."""
    if f == "FB":
        att, de = _avg(P("chances_p90"), P("ft3_p90"), P("crs_p90")), _avg(P("def_adj"), P("duel_pct"))
        if att is not None and de is not None:
            return "lateral construtor" if att - de > 15 else ("lateral defensivo" if de - att > 15 else "lateral equilibrado")
    if f in ("DM", "CM"):
        de, org, cria = _avg(P("def_adj"), P("duel_pct")), _avg(P("lbp_p90"), P("pass_pct")), _avg(P("chances_p90"), P("xa_p90"), P("ft3_p90"))
        if de is not None and org is not None and de >= 60 and _avg(org, cria) >= 60:
            return "box-to-box"
        if de is not None and org is not None:
            if de - max(org, cria or 0) > 12:
                return "volante protetor"
            if (cria or 0) > org and (cria or 0) >= 60:
                return "meia criador"
            return "organizador"
    if f == "ST":
        fin, apo = _avg(P("goals_p90"), P("xg_p90"), P("tob_p90")), _avg(P("chances_p90"), P("xa_p90"), P("rec_p90"))
        if fin is not None and apo is not None:
            return "atacante de área" if fin - apo > 12 else ("atacante de apoio" if apo - fin > 12 else "atacante completo")
    if f == "WIDE":
        drb, fin, cri = P("drb_p90"), _avg(P("xg_p90"), P("goals_p90")), _avg(P("chances_p90"), P("xa_p90"))
        best = max([(drb or 0, "ponta driblador"), (fin or 0, "ponta finalizador"), (cri or 0, "ponta criador")])
        if best[0] >= 55:
            return best[1]
    if f == "CB":
        con, are = _avg(P("lbp_p90"), P("pass_pct")), _avg(P("aer_pct"), P("clr_p90"))
        if con is not None and are is not None:
            return "zagueiro construtor" if con - are > 12 else ("zagueiro de área" if are - con > 12 else "zagueiro completo")
    if f == "AM":
        cri, che = _avg(P("chances_p90"), P("xa_p90")), _avg(P("xg_p90"), P("tob_p90"))
        if cri is not None and che is not None:
            return "meia criador" if cri >= che else "meia que chega na área"
    if f == "GK":
        pas = P("pass_pct")
        return "goleiro que joga com os pés" if pas is not None and pas >= 70 else "goleiro de defesas"
    return FAMILY_PT.get(f, "função não identificada")


# ------------------------------------------------------------------ 5. ficha individual (explicável)
def profile(row: Dict[str, Any], df: pd.DataFrame) -> Dict[str, Any]:
    fam = row.get("family")
    strengths, weaknesses, unobserved = [], [], []
    for col in WEIGHTS.get(fam, {}):
        base = col.replace("_p90", "")
        higher = METRICS[base][2] if base in METRICS else True
        p = _p(df, row, col, higher)
        label = LABEL.get(base, LABEL.get(col, col))
        if p is None:
            unobserved.append(label)
            continue
        v = row.get(col)
        txt = f"{label}: {v:.2f}{'' if col.endswith('_p90') is False else ' por 90'} — melhor que {p:.0f}% dos " \
              f"{FAMILY_PT.get(fam, '')}s da competição"
        if p >= 80:
            strengths.append((p, txt))
        elif p <= 20:
            weaknesses.append((p, txt.replace("melhor que", "melhor que só")))
    strengths.sort(key=lambda x: -x[0])
    weaknesses.sort(key=lambda x: x[0])
    ctx = []
    if pd.notna(row.get("dif_fortes_fracos")) and row.get("games_strong", 0) >= 3 and row.get("games_weak", 0) >= 3:
        d = row["dif_fortes_fracos"]
        ctx.append(f"Contra o terço mais forte da competição a nota média é {row['rating_strong']:.2f} "
                   f"({'+' if d >= 0 else ''}{d:.2f} em relação aos jogos contra o terço mais fraco) — "
                   + ("mantém o nível em jogo grande." if d > -0.25 else "rende menos contra os fortes."))
    if pd.notna(row.get("rating_home")) and pd.notna(row.get("rating_away")) and row.get("games_away", 0) >= 3:
        ctx.append(f"Casa {row['rating_home']:.2f} × fora {row['rating_away']:.2f}.")
    if pd.notna(row.get("share_att")) and fam in ("AM", "WIDE", "ST", "CM"):
        ctx.append(f"Responde por {100 * row['share_att']:.0f}% do xG + xA do time nos jogos dele "
                   + ("— protagonista." if row["share_att"] >= .22 else "— produção dividida com o time."))
    if pd.notna(row.get("trend")):
        t = row["trend"]
        ctx.append("Fase: " + ("em alta" if t > .25 else "em queda" if t < -.25 else "estável")
                   + f" (últimos 5 jogos {t:+.2f} na nota em relação à temporada).")
    fit = []
    if any("passes" in s for _, s in strengths) or row.get("funcao") in ("organizador", "zagueiro construtor", "lateral construtor"):
        fit.append("time que tem a bola e constrói desde trás")
    if any("drible" in s or "terço final" in s for _, s in strengths):
        fit.append("time que ataca espaços e isola os pontas no 1×1")
    if any("ajustadas pela posse" in s or "duelos" in s for _, s in strengths):
        fit.append("time que defende em bloco e disputa muito a bola")
    if any("aéreos" in s for _, s in strengths):
        fit.append("time que usa bola longa e jogo aéreo")
    return {"fortes": [s for _, s in strengths[:6]], "limitacoes": [s for _, s in weaknesses[:4]],
            "nao_avaliado_por_falta_de_dado": unobserved, "nao_observavel": NOT_OBSERVED, "contexto": ctx,
            "rende_mais_em": fit or ["perfil equilibrado — sem um estilo de time claramente favorável nos números"],
            "amostra": (f"{int(row.get('games', 0))} jogos, {int(row.get('minutes', 0))} min, {int(row.get('starts', 0))} como "
                        f"titular, {int(row.get('subs', 0))} saindo do banco, {100 * row.get('min_share', 0):.0f}% dos minutos "
                        f"do time — confiança {row.get('confianca_amostra')}")}


# ------------------------------------------------------------------ validação (o ranking ficou mais justo?)
def validate(games: pd.DataFrame, ev: pd.DataFrame) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if not games.empty:
        g = games[games["minutes"] >= 20].sort_values("day", kind="stable")
        g = g.assign(_i=g.groupby(["core", "comp"]).cumcount())
        half = g.groupby(["core", "comp", g["_i"] % 2])["rating"].mean().unstack()
        half = half.dropna()
        cnt = g.groupby(["core", "comp"]).size()
        half = half[cnt.reindex(half.index).fillna(0) >= 10] if len(half) else half
        if len(half) >= 20:
            r = float(half[0].rank().corr(half[1].rank()))
            out["estabilidade_turnos"] = round(r, 3)
            out["estabilidade_n"] = int(len(half))
            # rodada 28t (TIL-020): escala e leitura. r = correlação de postos (Spearman, −1 a 1) entre a nota média nos
            # jogos ímpares e nos pares do mesmo jogador (≥ 10 jogos). Spearman-Brown estima a confiabilidade da
            # temporada inteira (o dobro de jogos): 2r/(1+r).
            out["estabilidade_temporada_inteira"] = round(2 * r / (1 + r), 3) if r > -1 else None
            out["estabilidade_leitura"] = ("alta" if r >= .7 else "moderada" if r >= .4 else "baixa")
            if "role" in g:
                rr = g[g["role"].astype(str) != ""]
                fam = _group_mode(rr, ["core", "comp"], "role").map(lambda x: FAMILY_OF.get(x, ""))
                per = {}
                for f_, idx in half.groupby(fam.reindex(half.index).fillna("")).groups.items():
                    sub = half.loc[idx]
                    if f_ and len(sub) >= 20:
                        per[f_] = {"r": round(float(sub[0].rank().corr(sub[1].rank())), 3), "n": int(len(sub))}
                out["estabilidade_por_familia"] = per
    if not ev.empty:
        zero = ev[(ev["minutes"] <= 0) & ev["temporada"].notna()]
        out["sem_minutos_no_ranking"] = int(len(zero))
        both = ev.dropna(subset=["temporada"])
        # rodada 28t (TIL-020): a regra do ranking da temporada é ≥ 35% dos minutos; antes contava < 40% e chamava de
        # "reservas" 434 jogadores que a regra aceita (35–40%). Agora: violações reais × limítrofes, separados.
        out["reservas_no_ranking_temporada"] = int((both["min_share"] < .35).sum())
        out["limitrofes_35_40_no_ranking"] = int(((both["min_share"] >= .35) & (both["min_share"] < .4)).sum())
        cov = ev.groupby(pd.cut(ev["n_metrics"], [-1, 8, 16, 99], labels=["básica", "média", "completa"]),
                         observed=False)["desempenho_90"].mean()
        out["media_por_cobertura"] = {str(k): (None if pd.isna(v) else round(float(v), 1)) for k, v in cov.items()}
    return out


# ------------------------------------------------------------------ montagem, idades/valores, cache
def _ages_values() -> tuple:
    try:
        from src.data_lake.ids import player_core
        from src.squad import data as D

        tm = D.table("tm_jogadores", ["nome", "nascimento", "valor_mercado_eur", "posicao", "funcao"])
    except Exception:
        return {}, {}, {}
    if tm.empty:
        return {}, {}, {}
    tm = tm.copy()
    tm["core"] = tm["nome"].astype(str).map(player_core)
    tm = tm[~tm["core"].duplicated(keep=False)]           # homônimo no cadastro: sem idade/valor (não chuta)
    born = pd.to_datetime(tm["nascimento"], errors="coerce")
    age = ((pd.Timestamp.today() - born).dt.days / 365.25).round(1)
    from src.squad.formations import natural_role

    roles = {c: natural_role(str(f or ""), str(p or "")) for c, p, f in zip(tm["core"], tm.get("posicao", ""), tm.get("funcao", ""))}
    return (dict(zip(tm["core"], age)), dict(zip(tm["core"], pd.to_numeric(tm["valor_mercado_eur"], errors="coerce"))),
            {c: r for c, r in roles.items() if r and not r.endswith("?")})


def _fotmob_ages_values(db) -> tuple:
    """Elenco ATUAL da FotMob: nascimento e valor de mercado de quem não está no Transfermarkt (Série B/C, ligas
    sul-americanas). Nome repetido em dois clubes fica de fora (não chuta)."""
    try:
        with db.connect() as conn:
            r = pd.read_sql_query("SELECT name, birth, market_value FROM fotmob_rosters", conn)
    except Exception:
        return {}, {}
    if r.empty:
        return {}, {}
    from src.data_lake.ids import player_core

    r["core"] = r["name"].astype(str).map(player_core)
    r = r[~r["core"].duplicated(keep=False)]
    born = pd.to_datetime(r["birth"], errors="coerce")
    age = ((pd.Timestamp.today() - born).dt.days / 365.25).round(1)
    return (dict(zip(r["core"], age)), dict(zip(r["core"], pd.to_numeric(r["market_value"], errors="coerce"))))


def league_model(db, years: int = 3, prior_weight: float = 15.0) -> pd.DataFrame:
    """MODELO APRENDIDO do nível das competições (rodada 16): nota de cada jogador por competição e temporada nos
    últimos `years` anos (≥ 450 min). Ajuste conjunto  nota = habilidade do jogador + facilidade da competição,
    estimado por mínimos quadrados alternados com regularização para a estimativa prévia (ridge). Quem jogou em duas
    competições (transferência, Libertadores × liga, Copa × liga) é o que liga as réguas. Facilidade alta (notas
    infladas) = nível mais baixo. Competição sem pares fica na estimativa prévia e é marcada assim."""
    since = (date.today() - timedelta(days=365 * int(years))).isoformat()
    from src.data_hub.gender import comp_sql

    q = f"""SELECT p.player_name, m.competition_name AS comp, m.season_name AS season,
                   SUM(p.rating * p.minutes) / NULLIF(SUM(CASE WHEN p.rating IS NOT NULL THEN p.minutes END), 0) AS rating,
                   SUM(p.minutes) AS mins
            FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id
            WHERE m.match_date >= ? AND p.rating IS NOT NULL AND COALESCE(p.minutes, 0) > 0{comp_sql([], "m")}
            GROUP BY p.player_name, m.competition_name, m.season_name HAVING SUM(p.minutes) >= 450"""
    try:
        with db.connect() as conn:
            d = pd.read_sql_query(q, conn, params=[since])
    except Exception:
        return pd.DataFrame()
    if d.empty:
        return pd.DataFrame()
    from src.data_lake.ids import player_core

    d["core"] = d["player_name"].map(player_core)
    d = d.assign(_rm=d["rating"] * d["mins"]).groupby(["core", "comp"], as_index=False)[["_rm", "mins"]].sum()
    d["rating"] = d["_rm"] / d["mins"]                    # média ponderada pelos minutos (sem laço por grupo)
    d = d.drop(columns="_rm")
    comps = sorted(d["comp"].unique())
    prior = {c: prior_level(c) for c in comps}
    # prior em "pontos de nota": competição mais fraca infla a nota (~0,4 por 0,1 de nível abaixo de 0,8)
    prior_b = {c: -4.0 * (prior[c] - .8) for c in comps}
    linked = d.groupby("core")["comp"].transform("nunique") >= 2
    pairs = d[linked].groupby("comp")["core"].nunique().to_dict()
    b = pd.Series(prior_b)
    for _ in range(30):
        a = (d["rating"] - d["comp"].map(b)).groupby(d["core"]).mean()
        resid = d["rating"] - d["core"].map(a)
        num = resid.groupby(d["comp"]).sum() + prior_weight * pd.Series(prior_b)
        den = d.groupby("comp").size() + prior_weight
        b = (num / den).reindex(comps).fillna(pd.Series(prior_b))
    # ancora: a média ponderada dos níveis aprendidos igual à média da estimativa prévia (só a ORDEM e as distâncias vêm
    # dos dados)
    b = b - (b - pd.Series(prior_b)).mean()
    rows = []
    for c in comps:
        lvl = float(np.clip(.8 - b[c] / 4.0, .25, 1.0))
        n = int(pairs.get(c, 0))
        rows.append({"comp": c, "nivel": round(lvl if n >= 3 else prior[c], 3), "nivel_previo": prior[c],
                     "nivel_aprendido": round(lvl, 3), "pares": n,
                     "base": ("modelo aprendido" if n >= 3 else "estimativa prévia (menos de 3 jogadores ligando réguas)")})
    return pd.DataFrame(rows)


def build(db, days: int = 400) -> Dict[str, Any]:
    t0 = time.time()
    say = lambda m: print(f"  [{time.time() - t0:5.0f} s] {m}", flush=True)   # rodada 25c: andamento visível
    say("lendo os jogos de cada jogador (último ano)…")
    g = player_games(db, days)
    say(f"{len(g):,} atuações em {g['game'].nunique() if not g.empty else 0:,} jogos".replace(",", "."))
    if g.empty:
        return {"jogadores": pd.DataFrame(), "niveis": pd.DataFrame(), "validacao": {}, "segundos": 0}
    say("força dos adversários por competição…")
    st = opponent_strength(db, g["comp"].unique().tolist(), days)
    say("somando por jogador e competição…")
    agg = aggregate(g, st)
    say("idade e valor (Transfermarkt, FotMob, Wikidata)…")
    ages, values, roles = _ages_values()
    fa, fv = _fotmob_ages_values(db)                      # quem não está no Transfermarkt: elenco da FotMob
    try:                                                  # e, por último, a Wikidata (nome único de jogador)
        from src.data_hub.sources import wikidata as WD

        for k, v in WD.ages(db).items():
            fa.setdefault(k, v)
    except Exception:
        pass
    for k, v in fa.items():
        if pd.notna(v) and pd.isna(ages.get(k, np.nan)):
            ages[k] = v
    for k, v in fv.items():
        if pd.notna(v) and v > 0 and pd.isna(values.get(k, np.nan)):
            values[k] = v
    say("nível das ligas (aprendido pelos jogadores que atuaram em duas)…")
    model = league_model(db)
    say("avaliando…")
    miss = agg["family"] == ""                            # sem posição nos jogos: cadastro do Transfermarkt
    agg.loc[miss, "role"] = agg.loc[miss, "core"].map(roles).fillna("")
    agg.loc[miss, "family"] = agg.loc[miss, "role"].map(FAMILY_OF).fillna("")
    ev = evaluate(agg, ages, values, levels=model)
    return {"jogadores": ev, "niveis": model if not model.empty else league_factors(ev), "validacao": validate(g, ev),
            "segundos": round(time.time() - t0, 1), "jogos": int(g["game"].nunique())}


def uncertainty_columns(df: pd.DataFrame, niveis: Any, value_col: str = "desempenho_90") -> pd.DataFrame:
    """RANKING-UNCERTAINTY-001: cada linha do ranking diz o nível da liga usado (e se foi APRENDIDO pelos jogadores
    que atuaram em duas competições ou é a ESTIMATIVA prévia) e uma margem aproximada pela amostra.

    Margem = 15 pontos × √(900 / minutos), limitada a 4–30: com 900 min ≈ ±15, com 3.600 min ≈ ±7,5. É uma faixa por
    regra do laboratório (cai com a raiz dos minutos, como o erro de uma média), não um intervalo calibrado.
    Rodada 28j: na tela a coluna se chama "Faixa pela amostra (regra, não é IC)" — heurística sem nível de confiança."""
    out = df.copy()
    lv = pd.DataFrame(niveis or []) if not isinstance(niveis, pd.DataFrame) else niveis
    if not lv.empty and "comp" in lv and "comp" in out:
        lvl = dict(zip(lv["comp"], lv.get("nivel", pd.Series(dtype=float))))
        base = dict(zip(lv["comp"], lv.get("base", pd.Series("", index=lv.index)).astype(str)))
        out["nivel_liga"] = out["comp"].map(lvl)
        out["nivel_base"] = out["comp"].map(lambda c: ("aprendido" if str(base.get(c, "")).startswith("modelo")
                                                       else "estimado" if c in base else "sem nível"))
    else:
        out["nivel_liga"] = np.nan
        out["nivel_base"] = "sem nível"
    mins = pd.to_numeric(out.get("minutes"), errors="coerce")
    marg = (15.0 * np.sqrt(900.0 / mins.clip(lower=90))).clip(4, 30)
    out["margem"] = marg.where(mins > 0).round(0)
    if value_col in out:
        out.loc[pd.to_numeric(out[value_col], errors="coerce").isna(), "margem"] = np.nan
    return out


def save(res: Dict[str, Any]) -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    ev = res["jogadores"]
    if not ev.empty:
        ev.to_parquet(OUT_PATH, index=False)
    META_PATH.write_text(json.dumps({"validacao": res.get("validacao"), "segundos": res.get("segundos"),
                                     "jogos": res.get("jogos"), "gerado": time.strftime("%Y-%m-%d %H:%M"),
                                     "niveis": res["niveis"].to_dict("records") if not res["niveis"].empty else []},
                                    ensure_ascii=False, default=str), encoding="utf-8")


def load() -> Optional[Dict[str, Any]]:
    if not OUT_PATH.exists():
        return None
    try:
        meta = json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.exists() else {}
        return {"jogadores": pd.read_parquet(OUT_PATH), **meta}
    except Exception:
        return None


def main() -> None:
    from src.data_hub.db import DataHubDB

    res = build(DataHubDB())
    save(res)
    print(f"Avaliações: {len(res['jogadores'])} jogador(es)-competição em {res.get('segundos')} s · "
          f"validação: {res.get('validacao')}")


if __name__ == "__main__":
    main()
