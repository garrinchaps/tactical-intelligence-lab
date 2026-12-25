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


def main() -> int:
    logging.disable(logging.WARNING)
    import _base_real as BR

    info = BR.prepare()
    print(BR.banner(info))
    BR.write_summary(BR.banner(info))
    from src.data_hub.db import DataHubDB
    from src.scout import evaluation as EV

    text = to_md(EV.player_games(DataHubDB(), since="2023-01-01"), EV.METRICS)
    print(text)
    BR.write_summary(text)
    return 0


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
