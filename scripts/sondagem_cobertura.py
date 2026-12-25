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
    g = EV.player_games(db, since="2023-01-01")
    w = missing_table(db, g)
    text = to_md(g, EV.METRICS) + "\n" + gap_md(w, g) + "\n" + side_md(side_table(db, g), w) + "\n" + twice_md(g)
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
