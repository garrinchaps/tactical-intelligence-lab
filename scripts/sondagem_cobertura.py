"""Rodada 34 — o que cada fonte publica POR JOGADOR na base real (GitHub Actions; só contagens, nenhum nome).

    cd app && python ../tool/scripts/sondagem_cobertura.py

Duas perguntas que decidem se uma nota existe:
* por métrica: em quantas atuações, em quantas atuações de GOLEIRO e em quantas partidas ela aparece (a FotMob omite o
  zero, então "ausente" só vira zero se a partida tiver a ficha detalhada);
* por posição: em quantas atuações a função do jogador é conhecida e por que falta (código da fonte que o cálculo das
  notas não lia, posição só do setor, sem escalação).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))      # src/ do checkout `tool`
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd

DETAIL = "pass"                     # passe certo: existe em toda ficha detalhada (FotMob e Opta da ESPN), nunca na súmula


def metric_table(g: pd.DataFrame, metrics) -> pd.DataFrame:
    """Uma linha por fonte × métrica: % das atuações, % das atuações de goleiro e % das partidas (todas / detalhadas)."""
    rows = []
    for src, w in g.groupby("src"):
        gk = w["role"] == "GK"
        has = w[list(metrics)].notna()
        by_match = has.groupby(w["match_id"]).any()
        detailed = by_match[DETAIL]
        in_detail = w["match_id"].isin(detailed[detailed].index)
        for m in metrics:
            rows.append({"fonte": src, "metrica": m, "atuacoes_pct": round(100 * has[m].mean(), 1),
                         "goleiro_pct": round(100 * has.loc[gk, m].mean(), 1) if gk.any() else None,
                         "goleiro_detalhada_pct": round(100 * has.loc[gk & in_detail, m].mean(), 1) if (gk & in_detail).any() else None,
                         "linha_detalhada_pct": round(100 * has.loc[in_detail, m].mean(), 1) if in_detail.any() else None,
                         "partidas_pct": round(100 * by_match[m].mean(), 1),
                         "partidas_detalhadas_pct": round(100 * by_match.loc[detailed, m].mean(), 1) if detailed.any() else None,
                         "fora_da_detalhada": int((has[m] & ~in_detail).sum())})
    return pd.DataFrame(rows)


def role_table(g: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por fonte × (titular/entrou): quantas atuações com função, só setor, código não lido, sem posição."""
    from src.squad.positions import classify

    raw = g["lpos"].where(g["lpos"].notna() & (g["lpos"].astype(str).str.strip() != ""), g["position"])
    raw = raw.fillna("").astype(str).str.strip()
    keys = pd.DataFrame({"src": g["src"], "raw": raw}).drop_duplicates()
    known = {(s, r): classify(r, s) for s, r in keys.itertuples(index=False)}
    got = [known[(s, r)] for s, r in zip(g["src"], raw)]
    d = pd.DataFrame({"fonte": g["src"].to_numpy(), "titular": g["starter"].to_numpy() >= 1, "codigo": raw.to_numpy(),
                      "hoje": g["role"].astype(str).ne("").to_numpy(), "classify": [bool(r and ok) for r, ok in got],
                      "setor": [bool(r and not ok) for r, ok in got]})
    return d


def missing_table(db, g: pd.DataFrame) -> pd.DataFrame:
    """Quem está sem posição na escalação: a partida não tem escalação, o time está escrito de outro jeito, o nome do
    atleta está escrito de outro jeito ou ele não aparece na lista. Uma linha por fonte × motivo × competição."""
    from src.data_lake.ids import player_core

    raw = g["lpos"].fillna("").astype(str).str.strip()
    w = g.loc[raw == "", ["match_id", "team_name", "player_name", "core", "src", "comp", "season", "starter"]]
    ids = sorted({int(x) for x in w["match_id"].unique()})
    with db.connect() as conn:
        conn.execute("CREATE TEMP TABLE IF NOT EXISTS _sonda (match_id INTEGER PRIMARY KEY)")
        conn.execute("DELETE FROM _sonda")
        conn.executemany("INSERT INTO _sonda VALUES (?)", [(i,) for i in ids])
        lu = pd.read_sql_query("SELECT l.match_id, l.team_name, l.player_name, l.position FROM _sonda t JOIN match_lineups l "
                               "ON l.match_id = t.match_id", conn)
    have = set(lu["match_id"])
    by_name = {(m, n): (t, p) for m, n, t, p in zip(lu["match_id"], lu["player_name"], lu["team_name"], lu["position"])}
    cores = set(zip(lu["match_id"], lu["player_name"].map(player_core)))
    why, other = [], []
    for m, t, n, c in zip(w["match_id"], w["team_name"], w["player_name"], w["core"]):
        hit = by_name.get((m, n))
        other.append(hit[0] if hit else "")
        why.append("partida sem escalação guardada" if m not in have else
                   ("time escrito de outro jeito" if hit[0] != t else "posição vazia na escalação") if hit else
                   "nome escrito de outro jeito" if (m, c) in cores else "não está na escalação")
    return w.assign(motivo=why, time_escalacao=other)


def side_table(db, g: pd.DataFrame) -> pd.DataFrame:
    """O time do atleta é o mandante ou o visitante do jogo? Quando o nome não bate com nenhum dos dois, `player_games` trata todo
    mundo como visitante: o adversário e o resultado saem errados. E a posse do time só entra com o nome idêntico."""
    from src.data_lake.ids import team_core

    t = g[["src", "match_id", "team_name", "home_team_name", "away_team_name", "team_poss"]].drop_duplicates(["match_id", "team_name"])
    c, h, a = (t[x].map(team_core) for x in ("team_name", "home_team_name", "away_team_name"))
    lado = pd.Series("nenhum dos dois", index=t.index).mask(c == a, "visitante").mask(c == h, "mandante").mask((c == h) & (c == a), "os dois")
    with db.connect() as conn:
        poss = pd.read_sql_query("SELECT DISTINCT match_id FROM match_team_stats WHERE stat_key = 'possession_pct'", conn)["match_id"]
    return t.assign(lado=lado, posse_no_jogo=t["match_id"].isin(set(poss)), posse_lida=t["team_poss"].notna())


def main() -> int:
    logging.disable(logging.WARNING)
    import _base_real as BR

    info = BR.prepare()
    print(BR.banner(info))
    BR.write_summary(BR.banner(info))
    from src.data_hub.db import DataHubDB
    from src.scout import evaluation as EV

    db = DataHubDB()
    seen = {}
    g = EV.player_games(db, since="2023-01-01", audit=seen)
    w = missing_table(db, g)
    text = "\n".join([to_md(g, EV.METRICS), gap_md(w, g), side_md(side_table(db, g), w), twice_md(g), linked_md(seen["antes"], g), barred_md(db, seen["antes"]), names_md(db), xg_md(db)])
    print(text)
    BR.write_summary(text)
    return 0


def twice_table(g: pd.DataFrame) -> pd.DataFrame:
    """A mesma atuação contada 2×: o mesmo atleta em duas FONTES, até 1 dia de diferença (fuso) e o mesmo placar."""
    from src.data_lake.ids import team_core

    x = g[["core", "day", "src", "match_id", "team_name", "home_team_name", "away_team_name", "home_score", "away_score", "comp", "minutes"]].copy()
    x["d"] = pd.to_datetime(x["day"], errors="coerce")
    e, f = x[x["src"] == "espn"], x[x["src"] != "espn"]
    p = e.merge(f, on=["core", "home_score", "away_score"], suffixes=("", "_b"))
    p = p[(p["d"] - p["d_b"]).abs().dt.days <= 1]
    c = {k: p[k].map(team_core) for k in ("team_name", "team_name_b", "home_team_name", "home_team_name_b", "away_team_name", "away_team_name_b")}
    ends = (c["home_team_name"] == c["home_team_name_b"]).astype(int) + (c["away_team_name"] == c["away_team_name_b"]).astype(int)
    return p.assign(times_iguais=ends, clube_igual=c["team_name"] == c["team_name_b"], dias=(p["d"] - p["d_b"]).dt.days)


def twice_md(g: pd.DataFrame) -> str:
    from src.data_lake.ids import team_core
    from src.scout.evaluation import canonical_league

    p = twice_table(g)
    L = ["", f"### A mesma atuação lida em duas fontes e contada 2× ({len(p)} pares prováveis em {len(g)} atuações)", "",
         "| times do jogo com o mesmo núcleo | diferença de dias | clube do atleta igual | pares |", "|---|---|---|---|"]
    for (n, d, c), x in p.groupby(["times_iguais", "dias", "clube_igual"]):
        L.append(f"| {n} de 2 | {d} | {'sim' if c else 'não'} | {len(x)} |")
    top = p.groupby(["team_name", "team_name_b"]).size().sort_values(ascending=False).head(15)
    L += ["", "Clubes: " + " · ".join(f"{a} | {b} | {n}" for (a, b), n in top.items())]
    own = g["home_team_name"].where(g["side"] == "h", g["away_team_name"]).where(g["side"] != "", g["team_name"]) if "side" in g else g["team_name"]
    k = pd.DataFrame({"core": g["core"], "comp": g["comp"], "liga": g["comp"].map(canonical_league), "season": g["season"], "time": g["team_name"],
                      "clube": own.map(team_core), "min": g["minutes"]})
    t = k.groupby(["core", "comp", "season", "clube"]).agg(nomes=("time", "nunique"), min=("min", "sum"))
    u = k.groupby(["core", "liga", "season", "clube"]).agg(nomes=("time", "nunique"), comps=("comp", "nunique"), min=("min", "sum"))
    L += ["", f"Temporada partida pela grafia do clube: {int((t['nomes'] > 1).sum())} de {len(t)} (atleta × competição × temporada × clube), "
              f"{int(t.loc[t['nomes'] > 1, 'min'].sum())} minutos. Pela grafia da competição: {int((u['comps'] > 1).sum())} de {len(u)}, "
              f"{int(u.loc[u['comps'] > 1, 'min'].sum())} minutos."]
    m = k.drop_duplicates(["core", "season", "liga", "comp"]).merge(k.drop_duplicates(["core", "season", "liga", "comp"]), on=["core", "season", "liga"])
    m = m[m["comp_x"] < m["comp_y"]].groupby(["comp_x", "comp_y"]).size().sort_values(ascending=False).head(12)
    L += ["", "Competições com duas grafias: " + (" · ".join(f"{a} = {b} ({n})" for (a, b), n in m.items()) or "nenhuma")]
    s = k.drop_duplicates(["core", "comp", "clube", "season"])[["comp", "season"]].value_counts()
    L += ["", "Temporadas por competição (as 6 com mais atletas): " + " · ".join(
        f"{c}: " + ", ".join(f"{y} ({n})" for y, n in s[c].items()) for c in k["comp"].value_counts().index[:6])]
    return "\n".join(L)


def barred_md(db, a: pd.DataFrame) -> str:
    """Os pares de nomes que os jogos juntariam e as listas (relação da partida, elenco do clube) separaram, com a prova de cada um: um par que é a
    mesma pessoa apareceria aqui com camisas iguais ou nascimentos iguais."""
    from src.data_hub import same_match as SM
    from src.data_lake.ids import player_core
    from src.scout import evaluation as EV

    class Log(SM.Lists):
        """As mesmas listas, anotando cada "são dois" e qual delas respondeu."""
        said: dict = {}

        def read(self, matches, codes):
            self.names = {v: k for k, v in codes.items()}
            return super().read(matches, codes)

        def two(self, x, y, matches):
            yes = super().two(x, y, matches)
            if yes:
                sheet = [i for i in self.sheets.get(x, set()) & self.sheets.get(y, set()) if self.match[i] in matches]
                same = [k for k in self.squads.get(x, {}).keys() & self.squads.get(y, {}).keys()]
                why = f"relação da partida {self.match[sheet[0]]} ({self.club[sheet[0]]})" if sheet else f"elenco {same}"
                for i, j in ((x, y), (y, x)):
                    self.said.setdefault(self.names[i], {})[self.names[j]] = why
            return yes

    raw, log = a.assign(core=a["written"]), Log(db)
    log.said = {}
    now = SM.athlete_names(raw, EV.registry_cores(), log)
    free = SM.athlete_names(raw, EV.registry_cores())
    odd = int(now.ne(a["core"]).sum())
    x = a.assign(livre=free)[free.ne(a["core"])]
    x = x[x["written"].ne(x["livre"])]
    pairs = x.groupby(["written", "livre"]).agg(n=("match_id", "size"), t=("team_name", lambda t: t.mode().iat[0]),
                                                fica=("core", lambda t: " / ".join(sorted(set(t))))).reset_index()
    pairs = pairs.sort_values(["n", "written"], ascending=[False, True])
    L = ["", f"Pares que as listas separaram: {len(pairs)}, em {int(pairs['n'].sum())} atuações. Repetindo a conta aqui, {odd} atuações saem com outro nome.", ""]
    with db.connect() as conn:
        have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE name IN ('fotmob_rosters', 'espn_rosters')")}
        rosters = {t: pd.read_sql_query(f"SELECT team, name, birth FROM {t}", conn) for t in have}
        for t in rosters.values():
            t["c"] = t["name"].map(lambda n: player_core(str(n)))
        for r in pairs.head(40).itertuples():
            ids = [int(m) for m in a.loc[a["core"].isin([r.written, r.livre]) | a["written"].isin([r.written, r.livre]), "match_id"].unique()][:900]
            s = pd.read_sql_query(f"SELECT match_id, team_name, player_name, shirt_number AS n, is_starter AS st FROM match_lineups WHERE match_id IN "
                                  f"({','.join('?' * len(ids))})", conn, params=ids)
            s["c"] = s["player_name"].map(lambda n: player_core(str(n)))
            s = s[s["c"].isin([r.written, r.livre])]
            m = s[s["c"].eq(r.written)].merge(s[s["c"].eq(r.livre)], on=["match_id", "team_name"])
            shirt = m[m["n_x"].notna() & m["n_y"].notna()]
            same = int(shirt["n_x"].astype(str).eq(shirt["n_y"].astype(str)).sum())
            both = {t: v[v["c"].eq(r.written)].merge(v[v["c"].eq(r.livre)], on="team") for t, v in rosters.items()}
            fm, es = both.get("fotmob_rosters"), both.get("espn_rosters")
            es_txt = "não" if es is None or es.empty else "nascimentos " + (
                "desconhecidos" if es[["birth_x", "birth_y"]].isna().any(axis=None) else "iguais" if es["birth_x"].eq(es["birth_y"]).all() else "diferentes")
            L.append(f"- {r.written} × {r.livre} ({r.t}, {r.n}): relações com os dois: {len(m)} (camisas diferentes {len(shirt) - same}, iguais {same}; um titular e "
                     f"outro no banco {int(m['st_x'].ne(m['st_y']).sum())}); elenco da FotMob: {'sim' if fm is not None and len(fm) else 'não'}; elenco da ESPN: {es_txt}")
            direct = log.said.get(r.written, {}).get(r.livre)
            L.append(f"  - ficou como: {r.fica}; o veto disse: " + (direct or "nada sobre este par; sobre os dois nomes: " + "; ".join(
                f"{n} × {k}: {v}" for n in (r.written, r.livre) for k, v in list(log.said.get(n, {}).items())[:4])))
    return "\n".join(L)


def linked_md(a: pd.DataFrame, g: pd.DataFrame) -> str:
    """Auditoria da união das fontes: por qual prova cada partida foi ligada, o que quase foi, o que mudou de nome e o que se perdeu."""
    from src.data_hub import same_match as SM
    from src.data_hub.comp_names import comp_key
    from src.data_hub.match_sides import closeness
    from src.scout.engine import name_match
    from src.scout.evaluation import METRICS, coverage

    raw = a["home_team_name"].where(a["side"].eq("h"), a["away_team_name"]).where(a["side"].ne(""), a["team_name"])
    team = a["side"].where(a["side"].ne(""), "=" + a["team_name"].astype(str))
    d = a[["match_id", "core", "day", "home_score", "away_score"]].assign(team=team, name=raw)
    ids = pd.Series(sorted(a["match_id"].unique()))
    info = a.drop_duplicates("match_id").set_index("match_id")[["src", "comp", "season", "day", "home_team_name", "away_team_name", "home_score", "away_score"]]
    e = SM.links(d, refused=3)
    e = e.assign(ma=e["mi"].map(ids), mb=e["mj"].map(ids))
    near, e = e[e["regra"] < 0].sort_values(["n", "ma"], ascending=[False, True]), e[e["regra"] >= 0]
    pair = lambda r: f"{info.at[r.ma, 'src']} {info.at[r.ma, 'home_team_name']} x {info.at[r.ma, 'away_team_name']} = " \
                     f"{info.at[r.mb, 'src']} {info.at[r.mb, 'home_team_name']} x {info.at[r.mb, 'away_team_name']} ({info.at[r.ma, 'day']}, {r.n})"
    size = a.groupby("game")["match_id"].nunique()
    L = ["", f"### A mesma partida em duas fontes ({len(ids)} registros de partida → {len(size)} partidas reais)", "",
         "Registros por partida real: " + " · ".join(f"{k}: {v}" for k, v in size.value_counts().sort_index().items()), "",
         "| prova | ligações | fontes |", "|---|---|---|"]
    for r, x in e.groupby("regra"):
        src = pd.Series([" + ".join(sorted((info.at[m, "src"], info.at[n, "src"]))) for m, n in zip(x["ma"], x["mb"])]).value_counts()
        L.append(f"| {SM.RULES[r]} | {len(x)} | " + ", ".join(f"{k}: {v}" for k, v in src.items()) + " |")
    for r in (1, 2, 3):
        x = e[e["regra"] == r]
        if len(x):
            L += ["", f"Exemplos — {SM.RULES[r]}: " + " · ".join(pair(t) for t in x.sample(min(14, len(x)), random_state=7).itertuples())]
    L += ["", f"Recusadas com 3 ou mais atletas em comum: {len(near)}. " + " · ".join(pair(t) for t in near.head(14).itertuples())]
    odd = pd.Series([" | ".join(sorted((str(info.at[m, "comp"]), str(info.at[n, "comp"])))) for m, n in zip(e["ma"], e["mb"])
                     if comp_key(info.at[m, "comp"]) != comp_key(info.at[n, "comp"])], dtype=object).value_counts()
    L += ["", f"Competição escrita de outro jeito no mesmo jogo ({int(odd.sum())} ligações): " + " · ".join(f"{k} ({v})" for k, v in odd.head(15).items())]
    names = pd.DataFrame({"antes": raw, "depois": a["team_name"], "m": a["match_id"]}).drop_duplicates()
    names = names[names["antes"] != names["depois"]].groupby(["antes", "depois"]).size().sort_values(ascending=False)
    L += ["", f"Clubes com o nome trocado pelo mais usado: {len(names)} pares. " + " · ".join(f"{x} → {y} ({n})" for (x, y), n in names.head(30).items())]
    far = sorted(names.items(), key=lambda r: (closeness(*r[0]), -r[1], r[0]))           # dois clubes juntados por engano apareceriam aqui
    L += ["", "As trocas MENOS parecidas: " + " · ".join(f"{x} → {y} ({n})" for (x, y), n in far[:60])]
    # atletas: quem cada fonte escreve de um jeito fica com um nome só (`same_match.athlete_names`)
    one = a[a["written"] != a["core"]]
    one = one.groupby(["written", "core"]).agg(n=("match_id", "size"), t=("team_name", lambda t: t.mode().iat[0])).reset_index()
    ids = {k: set(v) for k, v in a[a["_fid"].notna()].groupby(["core", "written"])["_fid"].unique().items()} if "_fid" in a else {}
    others = a.groupby("core")["written"].agg(set)

    def why(old: str, new: str) -> str:
        """A prova da junção: o mesmo id da FotMob com dois nomes, nomes parecidos, uma terceira grafia parecida com as duas, ou só os jogos."""
        if ids.get((new, old), set()) & set().union(*(ids.get((new, o), set()) for o in others[new] - {old})):
            return "id"
        if SM._alike(old, new):
            return "parecido"
        return "terceira" if any(SM._alike(old, o) for o in others[new] - {old, new}) else "jogos"

    one["prova"] = [why(x, y) for x, y in zip(one["written"], one["core"])]
    n = one["prova"].value_counts().to_dict()
    show = lambda t: " · ".join(f"{r.written} = {r.core} ({r.t}, {r.n})" for r in t.itertuples())
    L += ["", f"Atletas com duas grafias que viraram um nome: {len(one)} pares de nomes, {int(one['n'].sum())} atuações renomeadas. Nomes parecidos: "
              f"{n.get('parecido', 0)}; pelo mesmo id da FotMob: {n.get('id', 0)}; por uma terceira grafia parecida: {n.get('terceira', 0)}; "
              f"só pelos jogos e minutos: {n.get('jogos', 0)}."]
    part = lambda k: one[one["prova"].eq(k)].sort_values(["n", "written"], ascending=[True, True])   # o número é o de atuações renomeadas
    odd = part("jogos")                                                                              # um engano apareceria aqui
    L += ["", "Só pelos jogos e minutos, as com menos atuações renomeadas: " + show(odd.head(60)),
          "", "Só pelos jogos e minutos, as com mais: " + show(odd.iloc[::-1].head(30)),
          "", "Pelo mesmo id, amostra: " + show(part("id").sample(min(25, n.get("id", 0)), random_state=7)),
          "", "Por uma terceira grafia, amostra: " + show(part("terceira").sample(min(15, n.get("terceira", 0)), random_state=7)),
          "", "Parecidas, amostra: " + show(part("parecido").sample(min(40, n.get("parecido", 0)), random_state=7))]
    twin = a[a["game"].map(size).gt(1)]
    kept = set(zip(g["match_id"], g["core"]))
    twin = twin.assign(usada=[k in kept for k in zip(twin["match_id"], twin["core"])])
    main = twin[twin["usada"]].groupby("game")["match_id"].agg(lambda x: x.mode().iat[0])
    twin = twin.assign(principal=twin["match_id"].eq(twin["game"].map(main)))
    p, q = twin[twin["principal"]], twin[~twin["principal"]]
    k = lambda x: pd.MultiIndex.from_frame(x[["squad", "core"]])
    only_q, only_p = q[~k(q).isin(k(p))], p[~k(p).isin(k(q))]
    L += ["", f"Atuações na segunda fonte: {len(q)}; com par pelo nome: {len(q) - len(only_q)}; sem par: {len(only_q)} "
              f"(aproveitadas porque a principal não lista o atleta: {int(only_q['usada'].sum())}); na principal, sem par: {len(only_p)}."]
    both = only_q[["squad", "core", "player_name"]].merge(only_p[["squad", "core", "player_name"]], on="squad", suffixes=("", "_p"))
    both = both[[name_match(x, y) for x, y in zip(both["player_name"], both["player_name_p"])]] if len(both) else both
    al = both.groupby(["core", "core_p"]).size().sort_values(ascending=False)
    split = a[a["core"].isin({x for x, _ in al.index}) & ~a["game"].map(size).gt(1)]
    L += [f"Continuam com dois nomes parecidos (mesmo time e jogo): {len(al)} pares de nomes em {int(al.sum())} atuações; o nome da segunda "
          f"fonte aparece em outras {len(split)} atuações que ficam noutra pessoa. " + " · ".join(f"{x} = {y} ({n})" for (x, y), n in al.head(20).items())]
    # o que a fonte escolhida não mede e a outra mede
    cov = coverage(twin)
    grp = twin["role"].eq("GK").map({True: "goleiros", False: "linha"})
    m = cov.assign(game=twin["game"], g=grp, p=twin["principal"]).groupby(["game", "g", "p"])[list(METRICS)].any()
    m = m.reset_index()
    x = m[~m["p"]].merge(m[m["p"]], on=["game", "g"], suffixes=("_q", ""))
    lost = [(METRICS[c][1], w, int((y[f"{c}_q"] & ~y[c]).sum()), len(y)) for w, y in x.groupby("g") for c in METRICS]
    lost = sorted((r for r in lost if r[2]), key=lambda r: -r[2])
    L += ["", "Medido só pela fonte que NÃO ficou (métrica, grupo, jogos): " + (" · ".join(f"{c} ({w}) {n} de {t}" for c, w, n, t in lost[:24]) or "nada")]
    before, after = a.groupby("core")["minutes"].sum(), g.groupby("core")["minutes"].sum()
    r = (after.reindex(before.index).fillna(0) / before)
    L += ["", f"Minutos por atleta depois ÷ soma das fontes: igual {int((r > .999).sum())} · até metade {int((r <= .55).sum())} · entre {int(((r > .55) & (r <= .999)).sum())} "
              f"de {len(r)} nomes"]
    return "\n".join(L)


def names_md(db) -> str:
    """O time escrito em cada tabela é o mesmo da partida? Quem liga pelo nome exato (a maioria das telas) perde o resto."""
    from src.data_hub.gender import comp_sql

    L = ["", "### O nome do time em cada tabela é o da partida?", "", "| tabela | fonte | times-jogo | com o nome da partida | partidas com algum time de "
         "outro nome |", "|---|---|---|---|---|"]
    tables = {"estatísticas do time": "SELECT DISTINCT match_id, team_name FROM match_team_stats", "xG do time":
              "SELECT DISTINCT match_id, team_name FROM match_team_stats WHERE stat_key = 'xg'", "escalações":
              "SELECT DISTINCT match_id, team_name FROM match_lineups", "números por jogador": "SELECT DISTINCT match_id, team_name FROM match_player_stats",
              "chutes": "SELECT DISTINCT match_id, team_name FROM match_shots"}
    with db.connect() as conn:
        for label, sql in tables.items():
            try:
                d = pd.read_sql_query(f"SELECT m.data_source AS src, t.match_id, t.team_name, (t.team_name IN (m.home_team_name, m.away_team_name)) AS ok "
                                      f"FROM ({sql}) t JOIN matches m ON m.match_id = t.match_id WHERE m.match_date >= '2023-01-01'{comp_sql([], 'm')}", conn)
            except Exception as e:
                L.append(f"| {label} | — | {type(e).__name__} | | |")
                continue
            for src, x in d.groupby("src"):
                L.append(f"| {label} | {src} | {len(x)} | {100 * x['ok'].mean():.1f}% | {x.loc[x['ok'] == 0, 'match_id'].nunique()} |")
    return "\n".join(L)


def xg_md(db, clubs: int = 120) -> str:
    """Aba "Temporada (xG)": partidas contadas 2× pela regra antiga (nome do adversário) nos clubes com mais xG de duas fontes."""
    from unittest import mock

    from src.ui import understat_tabs as UT
    from src.ui.pages.clubs import same_team_names

    dedupe = UT.dedupe_fixtures

    with db.connect() as conn:
        top = pd.read_sql_query("SELECT m.home_team_name AS t, COUNT(*) AS n, COUNT(DISTINCT m.data_source) AS f FROM matches m WHERE m.match_date >= "
                                "'2023-01-01' AND EXISTS (SELECT 1 FROM match_team_stats s WHERE s.match_id = m.match_id AND s.stat_key = 'xg') "
                                "GROUP BY 1 HAVING f > 1 ORDER BY n DESC LIMIT ?", conn, params=[int(clubs)])
    tot = {"registros": 0, "antiga": 0, "nova": 0}
    rows, one, apart = [], 0, []
    for t in top["t"]:
        names = same_team_names(t) or [t]
        raw = []
        with mock.patch.object(UT, "dedupe_fixtures", side_effect=lambda o: (raw.append(o), dedupe(o))[1]):
            new = UT.club_xg_base(db, names)
        if not raw:
            continue
        o = raw[0]
        with mock.patch("src.data_hub.match_sides.closeness", return_value=0.0):          # a regra antiga: só o mesmo nome
            old = dedupe(o.assign(_jogo=range(len(o))))
        key = ["data", "_casa", "_placar"]
        final = dedupe(o).groupby(key).size()
        for k, x in o[o.duplicated(key, keep=False)].groupby(key):
            if x["_comp"].nunique() > 1:
                if final.get(k, 1) == 1:
                    one += 1
                else:
                    apart.append(f"{t}, {k[0]}: " + " × ".join(f"{c} ({f}, {a})" for c, f, a in zip(x["_comp"], x["fonte"], x["adversario"])))
        tot = {"registros": tot["registros"] + len(o), "antiga": tot["antiga"] + len(old), "nova": tot["nova"] + len(new)}
        rows.append((len(old) - len(new), t, len(o), len(old), len(new)))
    rows.sort(key=lambda r: (-r[0], r[1]))
    L = ["", f"### xG do clube: a mesma partida em duas fontes ({len(rows)} clubes com xG de duas fontes)", "",
         f"Registros com xG dos dois times: {tot['registros']} · partidas pela regra do nome do adversário: {tot['antiga']} · pela regra nova: {tot['nova']} "
         f"(contadas 2×: {tot['antiga'] - tot['nova']}). Mesmo dia, mando e placar com competições escritas de jeitos diferentes: {one + len(apart)} casos "
         f"({one} {'virou' if one == 1 else 'viraram'} uma partida só; {len(apart)} {'ficou' if len(apart) == 1 else 'ficaram'} como partidas separadas)."]
    if apart:
        L += ["", "As que ficaram separadas: " + " · ".join(apart[:20])]
    L += ["", "Clubes mais afetados (a mais → registros | antes | agora): " + " · ".join(f"{t} +{d} → {n} | {a} | {b}" for d, t, n, a, b in rows[:15] if d)]
    return "\n".join(L)


def side_md(t: pd.DataFrame, w: pd.DataFrame) -> str:
    L = ["", f"### De que lado está o time do atleta ({len(t)} times em {t['match_id'].nunique()} partidas)", "",
         "| fonte | lado lido | times | com a posse publicada no jogo | com a posse lida |", "|---|---|---|---|---|"]
    for (s, k), x in t.groupby(["src", "lado"]):
        L.append(f"| {s} | {k} | {len(x)} | {int(x['posse_no_jogo'].sum())} | {int(x['posse_lida'].sum())} |")
    both = t.groupby("match_id")["lado"].agg(lambda v: "+".join(sorted(v)))
    L += ["", "Lados lidos por partida: " + " · ".join(f"{k}: {v}" for k, v in both.value_counts().head(8).items())]
    no = t[t["lado"] == "nenhum dos dois"].groupby(["src", "team_name", "home_team_name"]).size().sort_values(ascending=False).head(15)
    L += ["", "Nomes sem lado (no número do atleta | mandante do jogo | times-jogo): " + " · ".join(f"{k[1]} | {k[2]} | {v}" for k, v in no.items())]
    p = w[w["motivo"] == "time escrito de outro jeito"].groupby(["src", "team_name", "time_escalacao"])
    p = p.agg(n=("core", "size"), m=("match_id", "nunique")).reset_index().sort_values("n", ascending=False)
    L += ["", f"### O mesmo time com dois nomes no mesmo jogo ({len(p)} pares)", "", "| fonte | nos números do atleta | na escalação | atuações | partidas |",
          "|---|---|---|---|---|"]
    L += [f"| {r.src} | {r.team_name} | {r.time_escalacao} | {r.n} | {r.m} |" for r in p.head(45).itertuples()]
    return "\n".join(L)


def gap_md(w: pd.DataFrame, g: pd.DataFrame) -> str:
    L = ["", f"### Por que falta a posição na escalação ({len(w)} atuações)", "", "| fonte | motivo | atuações | partidas |", "|---|---|---|---|"]
    t = w.groupby(["src", "motivo"]).agg(n=("core", "size"), m=("match_id", "nunique")).reset_index()
    L += [f"| {r.src} | {r.motivo} | {r.n} | {r.m} |" for r in t.sort_values("n", ascending=False).itertuples()]
    no = w[w["motivo"] == "partida sem escalação guardada"]
    allm = g.groupby(["src", "comp", "season"])["match_id"].nunique()
    c = no.groupby(["src", "comp", "season"])["match_id"].nunique().sort_values(ascending=False)
    L += ["", "Competições com mais partidas sem escalação guardada:", "", "| fonte | competição | temporada | sem escalação | de |", "|---|---|---|---|---|"]
    L += [f"| {k[0]} | {k[1]} | {k[2]} | {v} | {allm[k]} |" for k, v in c.head(25).items()]
    return "\n".join(L)


def to_md(g: pd.DataFrame, metrics) -> str:
    L = [f"## O que cada fonte publica por jogador ({len(g)} atuações, {g['match_id'].nunique()} partidas)", ""]
    n = g.groupby("src").agg(atuacoes=("match_id", "size"), partidas=("match_id", "nunique"))
    det = g[g[DETAIL].notna()].groupby("src")["match_id"].nunique()
    gk = g[g["role"] == "GK"].groupby("src").size()
    L += ["| fonte | atuações | partidas | partidas com ficha detalhada | atuações de goleiro |", "|---|---|---|---|---|"]
    L += [f"| {s} | {r.atuacoes} | {r.partidas} | {int(det.get(s, 0))} | {int(gk.get(s, 0))} |" for s, r in n.iterrows()]
    t = metric_table(g, metrics)
    L += ["", "### Por métrica", "", "| fonte | métrica | % das atuações | % na ficha detalhada | % dos goleiros | % dos goleiros na detalhada "
          "| % das partidas | % das partidas detalhadas | atuações com o número fora da detalhada |", "|---|" + "---|" * 8]
    L += ["| " + " | ".join("—" if v is None or v != v else str(v) for v in (r.fonte, metrics[r.metrica][1], r.atuacoes_pct,
          r.linha_detalhada_pct, r.goleiro_pct, r.goleiro_detalhada_pct, r.partidas_pct, r.partidas_detalhadas_pct,
          r.fora_da_detalhada)) + " |" for r in t.itertuples()]
    d = role_table(g)
    L += ["", "### Função do jogador", "", "| fonte | papel | atuações | com função hoje | com função lendo todos os códigos | só o setor "
          "| sem posição nenhuma |", "|---|---|---|---|---|---|---|"]
    for (s, tit), w in d.groupby(["fonte", "titular"]):
        L.append(f"| {s} | {'titular' if tit else 'entrou'} | {len(w)} | {100 * w['hoje'].mean():.1f}% | {100 * w['classify'].mean():.1f}% "
                 f"| {100 * w['setor'].mean():.1f}% | {100 * (w['codigo'] == '').mean():.1f}% |")
    lost = d[~d["hoje"] & (d["codigo"] != "")].groupby(["fonte", "codigo"]).agg(n=("codigo", "size"), lido=("classify", "max"),
                                                                                setor=("setor", "max")).reset_index()
    L += ["", "Códigos que hoje ficam sem função:", "", "| fonte | código | atuações | leitura |", "|---|---|---|---|"]
    L += [f"| {r.fonte} | {r.codigo} | {r.n} | {'função exata' if r.lido else 'só o setor' if r.setor else 'desconhecido'} |"
          for r in lost.sort_values("n", ascending=False).head(40).itertuples()]
    return "\n".join(L)


if __name__ == "__main__":
    raise SystemExit(main())
