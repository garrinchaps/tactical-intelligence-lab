"""
Rodada 29 — BACKTEST FORA DA AMOSTRA das notas do laboratório (protocolo em docs/TIL_MODEL_VALIDATION.md).

Pergunta: a nota que o Scout daria a um jogador numa data D, usando SÓ o que existia antes de D, antecipa como ele
jogou DEPOIS de D? E nas contratações: o que se sabia antes da transferência dizia algo sobre como foi no clube novo?

Regras (inegociáveis):
- holdout TEMPORAL: o estado em D usa só jogos com data < D (`player_games(..., until=D)` e `_window`); o desempenho
  medido vem de [D, D + horizonte). Nada do futuro entra na nota (teste em tests/test_r29_validacao.py).
- idade e valor de mercado ATUAIS não entram na nota reconstruída (seriam vazamento); o valor de mercado só entra como
  BASELINE e só o último valor publicado ANTES de D (tm_valores do lake), quando existe.
- ausente ≠ zero: quem não tem nota/valor não vira 0; fica fora daquela comparação e a amostra é dita.
- toda métrica diz o tamanho da amostra; abaixo de `MIN_N` o resultado é "inconclusivo".
- sem viés de sobrevivência na parte de contratações: jogar pouco no clube novo é RESULTADO (entra como minutos baixos);
  só sai da conta quem não dá para medir (clube novo fora da cobertura da base, identidade não confirmada ou janela
  depois do fim da base), e cada exclusão é contada por motivo.

A nota reconstruída é a avaliação por desempenho do laboratório (`src/scout/evaluation.py`: percentil na função e na
competição, encolhido pelos minutos, levado ao nível da liga = `geral_entre_ligas`). A nota OFICIAL do Scout (overall)
mistura reputação/valor ATUAL, âncoras de referência escritas depois e elencos de hoje — não dá para reconstruí-la
honestamente numa data passada; por isso o backtest valida a parte medida pelos jogos (ver limites no documento).

CLI:
    python -m src.validation.backtest                     # cortes automáticos (1º de julho de cada ano possível)
    python -m src.validation.backtest --cortes 2024-07-01,2025-07-01 --horizonte 365 --janela 365
    python -m src.validation.backtest --resumo-md caminho.md   # resumo agregado (GitHub Actions)
    python -m src.validation.backtest --drift a.pkl b.pkl --coluna overall
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

import numpy as np
import pandas as pd

OUT_PATH = Path("data/processed/validacao.json")

LOOKBACK_DAYS = 365          # janela de informação antes do corte
HORIZON_DAYS = 365           # janela de desempenho depois do corte
MIN_MIN_BEFORE = 900         # minutos antes do corte para ter nota
MIN_MIN_AFTER = 900          # minutos depois do corte para medir desempenho
MIN_RATED_GAMES = 3          # jogos com nota (≥ 20 min) para a nota média valer
MIN_N = 30                   # abaixo disto: inconclusivo
N_BOOT = 500
RULE_BOOT = 5000             # sorteios dos intervalos da RÉGUA (decidem a conclusão): com 300 a ponta mudava de sinal
SEED = 29
NEW_CLUB_MIN_RATED = 450     # minutos no clube novo para medir a nota lá
SUCCESS_MIN = 900            # "virou jogador do clube novo" = 900+ min no horizonte

PREDICTORS = {"modelo": "nota do laboratório (desempenho, reconstruída antes do corte)",
              "valor": "só valor de mercado (último antes do corte)",
              "minutos": "só minutos antes do corte",
              "nota_anterior": "só nota média FotMob/ESPN do ano anterior"}
TARGETS = {"nota": "nota média FotMob/ESPN depois do corte (jogos ≥ 20 min)",
           "producao": "produção por 90 na função depois do corte (percentil bruto na competição)"}


# ------------------------------------------------------------------ dados
def _iso(d: Any) -> str:
    return pd.Timestamp(d).date().isoformat()


def _shift(d: str, days: int) -> str:
    return (pd.Timestamp(d) + pd.Timedelta(days=int(days))).date().isoformat()


def load_games(db, since: str, until: Optional[str] = None):
    """Atuações (mesmo preparo do Scout) e partidas com placar em [since, until). `until` exclusivo."""
    from src.scout import evaluation as EV

    g = EV.player_games(db, since=since, until=until)
    q = ("SELECT match_id, match_date, competition_name AS comp, home_team_name, away_team_name, home_score, away_score "
         "FROM matches WHERE match_date >= ?" + (" AND match_date < ?" if until else "") + " AND home_score IS NOT NULL "
         "AND COALESCE(data_source, '') NOT IN ('simulated', 'upload')")
    with db.connect() as conn:
        m = pd.read_sql_query(q, conn, params=[since, until] if until else [since])
    m["day"] = m["match_date"].astype(str).str[:10]
    return g, m


def data_span(db) -> Dict[str, Optional[str]]:
    """Primeira e última data com números por jogador (minutos > 0)."""
    with db.connect() as conn:
        r = conn.execute("SELECT MIN(m.match_date), MAX(m.match_date) FROM match_player_stats p JOIN matches m "
                         "ON m.match_id = p.match_id WHERE COALESCE(p.minutes, 0) > 0 "
                         "AND COALESCE(m.data_source, '') NOT IN ('simulated', 'upload')").fetchone()
    return {"inicio": str(r[0])[:10] if r and r[0] else None, "fim": str(r[1])[:10] if r and r[1] else None}


def _window(df: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    if df is None or df.empty:
        return df.iloc[0:0] if df is not None else pd.DataFrame()
    d = df["day"].astype(str)
    return df[(d >= start) & (d < end)]


def _strength(matches: pd.DataFrame, comps: Iterable[str], start: str, end: str) -> Dict[tuple, float]:
    from src.analytics.pagerank import team_strength

    m = _window(matches, start, end)
    comps = set(c for c in comps if c)
    out: Dict[tuple, float] = {}
    for comp, grp in m[m["comp"].isin(comps)].groupby("comp"):
        st = team_strength(grp)
        for r in st.itertuples():
            out[(comp, r.time)] = float(r.forca_pagerank)
    return out


@lru_cache(maxsize=200_000)
def club_like(a: str, b: str) -> bool:
    from src.data_lake.ids import team_core
    from src.scout.engine import _club_like

    return bool(_club_like(team_core(str(a or "")), team_core(str(b or ""))))


def ambiguous_cores(g: pd.DataFrame, days: int = 3) -> set:
    """Mesmo nome normalizado jogando por dois clubes diferentes com ≤ `days` dias de diferença = provavelmente duas
    pessoas (homônimos). Ficam fora (contadas), porque juntar duas carreiras falsearia tanto a nota quanto o alvo."""
    if g is None or g.empty:
        return set()
    x = g[["core", "day", "team_name"]].drop_duplicates().sort_values(["core", "day"])
    same = x["core"].eq(x["core"].shift())
    gap = (pd.to_datetime(x["day"]) - pd.to_datetime(x["day"].shift())).dt.days
    diff_team = x["team_name"].ne(x["team_name"].shift())
    cand = x[same & diff_team & (gap <= days)]
    prev = x["team_name"].shift()[cand.index]
    return {c for c, t, p in zip(cand["core"], cand["team_name"], prev) if not club_like(t, p)}


# ------------------------------------------------------------------ estado antes do corte / desempenho depois
STATE_COLS = ["core", "player_name", "comp", "family", "team_name", "ultimo_time", "modelo", "desempenho_90",
              "minutos", "jogos", "nota_anterior"]


def _rating_mean(w: pd.DataFrame, min_games: int = MIN_RATED_GAMES) -> pd.Series:
    r = w[(w["minutes"] >= 20) & w["rating"].notna()]
    G = r.groupby("core")["rating"]
    return G.mean().where(G.size() >= min_games)


def _main_row(ev: pd.DataFrame) -> pd.DataFrame:
    """A linha principal de cada jogador (competição × temporada em que mais jogou). Empate nos minutos: mais jogos,
    temporada mais recente e, sem mérito nenhum (só para a resposta ser sempre a mesma), competição, função, time e nome.
    3ª conferência do PR #52: sem isso, duas execuções com a mesma base davam contagens diferentes (4.201 × 4.207
    linhas) e a conclusão com controles mudava de lado."""
    keys = [("minutes", False), ("games", False), ("season", False), ("comp", True), ("family", True),
            ("team_name", True), ("core", True)]
    keys = [(k, a) for k, a in keys if k in ev]
    return ev.sort_values([k for k, _ in keys], ascending=[a for _, a in keys]).drop_duplicates("core")


def _evaluate_window(w: pd.DataFrame, matches: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    from src.scout import evaluation as EV

    if w.empty:
        return pd.DataFrame()
    st = _strength(matches, w["comp"].unique().tolist(), start, end)
    agg = EV.aggregate(w, st)
    if agg.empty:
        return agg
    # idade/valor NÃO são passados: os cadastros guardam o valor de HOJE (vazamento); nível da liga só pelos dados da
    # própria janela (`league_factors`, dentro de evaluate), nunca pelo modelo de 3 anos que olha até hoje.
    return EV.evaluate(agg)


def state_at(games: pd.DataFrame, matches: pd.DataFrame, cutoff: str, lookback: int = LOOKBACK_DAYS) -> pd.DataFrame:
    """O que o Scout saberia ANTES de `cutoff` (só jogos com data < cutoff). Uma linha por jogador (núcleo do nome)."""
    start = _shift(cutoff, -lookback)
    w = _window(games, start, cutoff)
    if w is None or w.empty:
        return pd.DataFrame(columns=STATE_COLS)
    ev = _evaluate_window(w, matches, start, cutoff)
    if ev.empty:
        return pd.DataFrame(columns=STATE_COLS)
    ev = _main_row(ev)
    ev["modelo"] = pd.to_numeric(ev["geral_entre_ligas"], errors="coerce").fillna(
        pd.to_numeric(ev["desempenho_90"], errors="coerce") * (0.45 + 0.55 * ev["nivel_competicao"]))
    tot = w.groupby("core").agg(minutos=("minutes", "sum"), jogos=("match_id", "nunique"))
    last = w.sort_values(["day", "team_name"]).drop_duplicates("core", keep="last").set_index("core")["team_name"]
    out = ev[["core", "player_name", "comp", "family", "team_name", "modelo", "desempenho_90"]].set_index("core")
    out = out.join(tot).join(last.rename("ultimo_time")).join(_rating_mean(w).rename("nota_anterior"))
    return out.reset_index()[STATE_COLS]


def club_minutes_at(games: pd.DataFrame, cutoff: str, lookback: int = LOOKBACK_DAYS) -> pd.DataFrame:
    """Minutos de cada jogador POR CLUBE e POR FUNÇÃO na janela [cutoff − lookback, cutoff) — só jogos com data < cutoff.
    Revisão do PR #52 (P1-1): o titular do clube novo tem de ser escolhido pelos minutos NAQUELE clube e naquela função,
    nunca pelo total da janela (que somava os minutos do clube anterior)."""
    from src.scout.evaluation import FAMILY_OF

    cols = ["core", "team_name", "family", "minutos_clube"]
    w = _window(games, _shift(cutoff, -lookback), cutoff)
    if w is None or w.empty:
        return pd.DataFrame(columns=cols)
    fam = w["role"].map(FAMILY_OF).fillna("") if "role" in w else pd.Series("", index=w.index)
    out = (w.assign(family=fam).groupby(["core", "team_name", "family"], as_index=False)["minutes"].sum()
           .rename(columns={"minutes": "minutos_clube"}))
    return out[cols]


def outcome_after(games: pd.DataFrame, matches: pd.DataFrame, cutoff: str, horizon: int = HORIZON_DAYS) -> pd.DataFrame:
    """Desempenho em [cutoff, cutoff + horizonte): minutos, nota média e produção na função (percentil bruto)."""
    end = _shift(cutoff, horizon)
    w = _window(games, cutoff, end)
    cols = ["core", "minutos_depois", "nota", "producao"]
    if w is None or w.empty:
        return pd.DataFrame(columns=cols)
    ev = _evaluate_window(w, matches, cutoff, end)
    prod = (_main_row(ev).set_index("core")["desempenho_bruto"]
            if not ev.empty else pd.Series(dtype=float))
    out = pd.DataFrame({"minutos_depois": w.groupby("core")["minutes"].sum()})
    out["nota"] = _rating_mean(w)
    out["producao"] = pd.to_numeric(prod, errors="coerce")
    return out.reset_index().rename(columns={"index": "core"})[cols]


# ------------------------------------------------------------------ valor de mercado (baseline, ponto no tempo)
def market_values_at(valuations: Optional[pd.DataFrame], names: Optional[pd.DataFrame], cutoff: str) -> Dict[str, float]:
    """Último valor publicado ANTES do corte, por núcleo do nome. Nome com 2+ cadastros (homônimos) fica fora."""
    if valuations is None or names is None or valuations.empty or names.empty:
        return {}
    from src.data_lake.ids import player_core

    nm = names[["transfermarkt_id", "nome"]].dropna().copy()
    nm["tid"] = nm["transfermarkt_id"].astype(str).str.replace(".0", "", regex=False)
    nm["core"] = nm["nome"].map(player_core)
    uniq = nm.groupby("core")["tid"].nunique()
    nm = nm[nm["core"].map(uniq) == 1].drop_duplicates("tid")
    v = valuations.copy()
    v["tid"] = v["transfermarkt_id"].astype(str).str.replace(".0", "", regex=False)
    v["d"] = v["data"].astype(str).str[:10]
    v = v[(v["d"] < cutoff) & pd.to_numeric(v["valor_mercado_eur"], errors="coerce").gt(0)]
    last = v.sort_values(["d", "valor_mercado_eur"]).drop_duplicates("tid", keep="last").set_index("tid")["valor_mercado_eur"]
    m = nm.set_index("tid")["core"]
    out = {}
    for tid, val in last.items():
        if tid in m.index:
            out[m[tid]] = float(val)
    return out


def _lake_table(name: str) -> pd.DataFrame:
    try:
        from src.squad.data import table

        return table(name)
    except Exception:
        return pd.DataFrame()


# ------------------------------------------------------------------ métricas
def _status(n: int, lo: Optional[float], hi: Optional[float], min_n: int = MIN_N) -> str:
    if n < min_n or lo is None or hi is None:
        return "inconclusivo (amostra pequena)"
    if lo > 0:
        return "antecipa (IC 95% acima de zero)"
    if hi < 0:
        return "contrário (IC 95% abaixo de zero)"
    return "inconclusivo (IC 95% inclui zero)"


def _spearman(x: np.ndarray, y: np.ndarray) -> float:
    from scipy.stats import spearmanr

    if len(x) < 3 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return float("nan")
    return float(spearmanr(x, y).statistic)


def _kendall(x: np.ndarray, y: np.ndarray) -> float:
    from scipy.stats import kendalltau

    if len(x) < 3 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return float("nan")
    return float(kendalltau(x, y).statistic)


def _auc(score: np.ndarray, label: np.ndarray) -> float:
    from scipy.stats import rankdata

    pos = label.astype(bool)
    n1, n0 = int(pos.sum()), int((~pos).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = rankdata(score)
    return float((r[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def _boot_indices(clusters: np.ndarray, n_boot: int, seed: int) -> List[np.ndarray]:
    """Reamostra JOGADORES (clusters) com reposição: o mesmo jogador em vários cortes entra/sai junto. O sorteio é sobre
    a lista de NOMES em ordem alfabética, nunca sobre a posição da linha (3ª conferência do PR #52: a mesma base em
    outra ordem dava outro intervalo)."""
    rng = np.random.default_rng(seed)
    uniq, inv = np.unique(clusters, return_inverse=True)
    first = np.argsort(inv, kind="stable")                 # com um jogador por linha: a linha de cada nome, em ordem
    rows_of = [np.flatnonzero(inv == k) for k in range(len(uniq))] if len(uniq) != len(clusters) else None
    out = []
    for _ in range(int(n_boot)):
        pick = rng.integers(0, len(uniq), len(uniq))
        out.append(first[pick] if rows_of is None else np.concatenate([rows_of[k] for k in pick]))
    return out


def _ci(vals: Sequence[float]) -> tuple:
    a = np.array([v for v in vals if np.isfinite(v)])
    if len(a) < 20:
        return None, None
    return float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))


def _ci_edge(vals: Sequence[float], q: float = .025) -> Optional[List[float]]:
    """Quanto a ponta de baixo do intervalo pode andar só por causa do SORTEIO (número finito de reamostras): faixa de
    95% do percentil `q` pelas estatísticas de ordem (binomial). Se ela contém o zero, o sinal da ponta é sorte."""
    a = np.sort(np.array([v for v in vals if np.isfinite(v)], dtype=float))
    if len(a) < 20:
        return None
    k, d = len(a) * q, 1.96 * np.sqrt(len(a) * q * (1 - q))
    lo, hi = int(max(0, np.floor(k - d))), int(min(len(a) - 1, np.ceil(k + d)))
    return [float(a[lo]), float(a[hi])]


def _r(x: Optional[float], k: int = 3) -> Optional[float]:
    return None if x is None or not np.isfinite(x) else round(float(x), k)


def rank_metrics(pred: Sequence[float], real: Sequence[float], clusters: Optional[Sequence[Any]] = None,
                 n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N) -> Dict[str, Any]:
    """Spearman e Kendall com IC 95% (bootstrap por jogador), erro médio de colocação (pontos percentuais) e status."""
    p = pd.to_numeric(pd.Series(list(pred)), errors="coerce").to_numpy(float)
    y = pd.to_numeric(pd.Series(list(real)), errors="coerce").to_numpy(float)
    c = np.asarray(list(clusters) if clusters is not None else range(len(p)), dtype=object)
    ok = np.isfinite(p) & np.isfinite(y)
    p, y, c = p[ok], y[ok], c[ok].astype(str)
    n = int(len(p))
    res: Dict[str, Any] = {"n": n, "jogadores": int(len(np.unique(c))) if n else 0}
    if n < 3:
        res.update(spearman=None, kendall=None, spearman_ic95=None, kendall_ic95=None, mae_colocacao=None,
                   status=_status(n, None, None, min_n))
        return res
    rho, tau = _spearman(p, y), _kendall(p, y)
    pr = pd.Series(p).rank(pct=True).to_numpy() * 100
    yr = pd.Series(y).rank(pct=True).to_numpy() * 100
    mae = float(np.mean(np.abs(pr - yr)))
    lo = hi = tlo = thi = None
    if n >= min_n:
        bs, bt = [], []
        for idx in _boot_indices(c, n_boot, seed):
            bs.append(_spearman(p[idx], y[idx]))
            bt.append(_kendall(p[idx], y[idx]))
        lo, hi = _ci(bs)
        tlo, thi = _ci(bt)
    res.update(spearman=_r(rho), kendall=_r(tau), spearman_ic95=[_r(lo), _r(hi)] if lo is not None else None,
               kendall_ic95=[_r(tlo), _r(thi)] if tlo is not None else None, mae_colocacao=_r(mae, 1),
               mae_colocacao_acaso=33.3, status=_status(n, lo, hi, min_n))
    return res


def paired_delta(model: Sequence[float], base: Sequence[float], real: Sequence[float], clusters: Sequence[Any],
                 n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N) -> Dict[str, Any]:
    """Spearman(modelo) − Spearman(baseline) nas MESMAS linhas (onde os dois existem), bootstrap pareado por jogador."""
    m = pd.to_numeric(pd.Series(list(model)), errors="coerce").to_numpy(float)
    b = pd.to_numeric(pd.Series(list(base)), errors="coerce").to_numpy(float)
    y = pd.to_numeric(pd.Series(list(real)), errors="coerce").to_numpy(float)
    c = np.asarray(list(clusters), dtype=object).astype(str)
    ok = np.isfinite(m) & np.isfinite(b) & np.isfinite(y)
    m, b, y, c = m[ok], b[ok], y[ok], c[ok]
    n = int(len(y))
    if n < 3:
        return {"n": n, "delta_spearman": None, "ic95": None, "status": _status(n, None, None, min_n)}
    d = _spearman(m, y) - _spearman(b, y)
    lo = hi = None
    if n >= min_n:
        vals = [_spearman(m[i], y[i]) - _spearman(b[i], y[i]) for i in _boot_indices(c, n_boot, seed)]
        lo, hi = _ci(vals)
    st = _status(n, lo, hi, min_n).replace("antecipa", "modelo melhor").replace("contrário", "baseline melhor")
    return {"n": n, "delta_spearman": _r(d), "ic95": [_r(lo), _r(hi)] if lo is not None else None, "status": st}


def calibration_bins(pred: Sequence[float], real: Sequence[float], bins: int = 5) -> List[Dict[str, Any]]:
    """Faixas da nota (quantis) × colocação média do desempenho depois (0–100). Bom modelo = escada crescente."""
    df = pd.DataFrame({"p": pd.to_numeric(pd.Series(list(pred)), errors="coerce"),
                       "y": pd.to_numeric(pd.Series(list(real)), errors="coerce")}).dropna()
    if len(df) < bins * 5:
        return []
    df["yr"] = df["y"].rank(pct=True) * 100
    df["faixa"] = pd.qcut(df["p"].rank(method="first"), bins, labels=False)
    out = []
    for k, g in df.groupby("faixa"):
        out.append({"faixa": int(k) + 1, "n": int(len(g)), "nota_media": _r(g["p"].mean(), 1),
                    "colocacao_media_depois": _r(g["yr"].mean(), 1)})
    return out


# ------------------------------------------------------------------ drift
def distribution_drift(old: Sequence[float], new: Sequence[float], bins: int = 10) -> Dict[str, Any]:
    """Compara duas distribuições de notas: PSI (faixas pelos decis da antiga), KS, média/mediana/desvio e quantis."""
    from scipy.stats import ks_2samp

    a = pd.to_numeric(pd.Series(list(old)), errors="coerce").dropna().to_numpy(float)
    b = pd.to_numeric(pd.Series(list(new)), errors="coerce").dropna().to_numpy(float)
    res: Dict[str, Any] = {"n_antiga": int(len(a)), "n_nova": int(len(b))}
    if len(a) < MIN_N or len(b) < MIN_N:
        res["status"] = "inconclusivo (amostra pequena)"
        return res
    edges = np.unique(np.quantile(a, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    pa = np.histogram(a, edges)[0] / len(a)
    pb = np.histogram(b, edges)[0] / len(b)
    pa, pb = np.clip(pa, 1e-4, None), np.clip(pb, 1e-4, None)
    psi = float(np.sum((pb - pa) * np.log(pb / pa)))
    ks = ks_2samp(a, b)
    q = [0.05, 0.25, 0.5, 0.75, 0.95]
    res.update(psi=_r(psi), ks=_r(float(ks.statistic)), ks_p=_r(float(ks.pvalue), 4),
               media=[_r(a.mean(), 2), _r(b.mean(), 2)], mediana=[_r(np.median(a), 2), _r(np.median(b), 2)],
               desvio=[_r(a.std(), 2), _r(b.std(), 2)],
               quantis={str(k): [_r(np.quantile(a, k), 2), _r(np.quantile(b, k), 2)] for k in q},
               status="estável (PSI < 0,10)" if psi < 0.1 else "mudança moderada (PSI 0,10–0,25)" if psi < 0.25
               else "mudança forte (PSI ≥ 0,25)")
    return res


def snapshot_drift(folder: Path = Path("data/processed"), column: Optional[str] = None) -> Dict[str, Any]:
    """Drift entre as DUAS fotografias do Scout mais novas na pasta (arquivos do próprio laboratório)."""
    files = sorted(folder.glob("scout_universe_v*.pkl"), key=lambda p: p.stat().st_mtime)
    if len(files) < 2:
        return {"status": "sem duas fotografias do Scout para comparar", "fotografias": len(files)}
    frames = []
    for f in files[-2:]:
        obj = pd.read_pickle(f)
        df = obj.get("universe") if isinstance(obj, dict) else obj
        frames.append(df if isinstance(df, pd.DataFrame) else pd.DataFrame())
    col = column or next((c for c in ("overall", "ovr", "qualidade") if all(c in f for f in frames)), None)
    if not col:
        return {"status": "fotografias sem coluna de nota em comum"}
    out = distribution_drift(frames[0][col], frames[1][col])
    out.update(coluna=col, antiga=files[-2].name, nova=files[-1].name)
    return out


# ------------------------------------------------------------------ backtest principal
def auto_cutoffs(span: Dict[str, Optional[str]], lookback: int = LOOKBACK_DAYS, horizon: int = HORIZON_DAYS) -> List[str]:
    """1º de julho de cada ano com `lookback` dias antes e `horizon` depois dentro da base."""
    if not span.get("inicio") or not span.get("fim"):
        return []
    ini, fim = pd.Timestamp(span["inicio"]), pd.Timestamp(span["fim"])
    out = []
    for y in range(ini.year, fim.year + 1):
        d = pd.Timestamp(f"{y}-07-01")
        if d - pd.Timedelta(days=lookback) >= ini and d + pd.Timedelta(days=horizon) <= fim + pd.Timedelta(days=1):
            out.append(d.date().isoformat())
    return out


def covered_teams(matches: pd.DataFrame, start: str, end: str) -> set:
    """Núcleos dos times com partida na base em [start, end)."""
    from src.data_lake.ids import team_core

    m = _window(matches, start, end)
    if m is None or m.empty:
        return set()
    return {team_core(str(t)) for t in pd.concat([m["home_team_name"], m["away_team_name"]]).dropna().unique()}


def cutoff_rows(games: pd.DataFrame, matches: pd.DataFrame, cutoff: str, cfg: Dict[str, Any],
                values: Optional[Dict[str, float]] = None, state: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """Linhas (jogador × corte) com previsores (só passado) e alvos (só futuro) + contagem de cada filtro."""
    S = state if state is not None else state_at(games, matches, cutoff, cfg["janela"])
    O = outcome_after(games, matches, cutoff, cfg["horizonte"])
    # auditoria r29 (falha aberta → corrigida): homônimo é decidido SÓ com o passado (janela antes do corte). Quem
    # vira ambíguo apenas DEPOIS do corte sai por outro motivo, contado à parte: o ALVO não pode ser medido (dois
    # atletas somados no futuro) — isso não usa o previsor e vale igual para todos os previsores.
    amb_past = ambiguous_cores(_window(games, _shift(cutoff, -cfg["janela"]), cutoff))
    amb_future = ambiguous_cores(_window(games, cutoff, _shift(cutoff, cfg["horizonte"]))) - set(amb_past)
    counts = {"com_jogos_antes": int(len(S))}
    S = S[pd.to_numeric(S["minutos"], errors="coerce") >= cfg["min_antes"]]
    counts["com_minutos_antes"] = int(len(S))
    S = S[~S["core"].isin(amb_past)]
    counts["homonimos_fora"] = counts["com_minutos_antes"] - int(len(S))
    n0 = int(len(S))
    S = S[~S["core"].isin(amb_future)]
    counts["alvo_ambiguo_depois"] = n0 - int(len(S))
    df = S.merge(O, on="core", how="left")
    # auditoria r29: "não jogou = 0 min" só vale quando o ÚLTIMO time dele aparece na base depois do corte (o time
    # jogou e ele não). Time que some da base (liga fora da cobertura, rebaixado para série não coberta) = minutos
    # DESCONHECIDOS (NaN, contados), nunca zero.
    mins_after = pd.to_numeric(df["minutos_depois"], errors="coerce")
    covered = covered_teams(matches, cutoff, _shift(cutoff, cfg["horizonte"]))
    from src.data_lake.ids import team_core

    team_ok = df["ultimo_time"].map(lambda t: team_core(str(t or "")) in covered)
    unknown = mins_after.isna() & ~team_ok
    df["minutos_depois"] = mins_after.where(mins_after.notna() | unknown, 0.0)    # não jogou com o time em campo = 0
    counts["sem_cobertura_depois"] = int(unknown.sum())
    enough = df["minutos_depois"] >= cfg["min_depois"]
    counts["com_minutos_depois"] = int(enough.sum())
    counts["menos_minutos_depois"] = int((~enough & df["minutos_depois"].notna()).sum())
    for t in TARGETS:
        df.loc[~enough, t] = np.nan                         # desempenho só se jogou o bastante para medir
    df["valor"] = df["core"].map(values or {})
    df["valor"] = np.log1p(pd.to_numeric(df["valor"], errors="coerce"))
    df["corte"] = cutoff
    return {"linhas": df, "contagens": counts}


def evaluate_rows(df: pd.DataFrame, n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N) -> Dict[str, Any]:
    out: Dict[str, Any] = {"n_linhas": int(len(df)), "jogadores": int(df["core"].nunique()) if len(df) else 0}
    cl = df["core"].astype(str).tolist() if len(df) else []
    for t in TARGETS:
        block: Dict[str, Any] = {}
        for p in PREDICTORS:
            if p not in df or df[p].notna().sum() == 0:
                block[p] = {"n": 0, "status": "indisponível (sem esse dado antes do corte)"}
                continue
            block[p] = rank_metrics(df[p], df[t], cl, n_boot, seed, min_n)
            if p != "modelo":
                block[p]["modelo_menos_baseline"] = paired_delta(df["modelo"], df[p], df[t], cl, n_boot, seed, min_n)
        block["calibracao_modelo"] = calibration_bins(df["modelo"], df[t])
        out[t] = block
    # sem viés de sobrevivência: correlação com os minutos depois inclui quem jogou pouco ou nada
    out["minutos_depois_todos"] = rank_metrics(df["modelo"], df["minutos_depois"], cl, n_boot, seed, min_n) if len(df) \
        else {"n": 0, "status": "inconclusivo (amostra pequena)"}
    return out


def by_group(df: pd.DataFrame, col: str, n_boot: int, seed: int, min_n: int, top: int = 25) -> List[Dict[str, Any]]:
    rows = []
    for k, g in df.groupby(col):
        r = {col: str(k), "n_nota": int(g["nota"].notna().sum()), "n_producao": int(g["producao"].notna().sum())}
        for t in TARGETS:
            m = rank_metrics(g["modelo"], g[t], g["core"].astype(str).tolist(), n_boot, seed, min_n)
            r[f"{t}_spearman"], r[f"{t}_ic95"], r[f"{t}_status"] = m["spearman"], m.get("spearman_ic95"), m["status"]
        rows.append(r)
    rows.sort(key=lambda r: -(r["n_nota"] + r["n_producao"]))
    return rows[:top]


# ------------------------------------------------------------------ contratações
def detect_transfers(games: pd.DataFrame, min_old_games: int = 3, horizon: int = HORIZON_DAYS) -> pd.DataFrame:
    """Mudança de clube pelos JOGOS (quando não há tm_transferencias): A (≥ 3 jogos) → B, sem voltar a jogar por A no
    horizonte (volta de empréstimo/homônimo fica fora). Limite declarado: só detecta quem entrou em campo pelo clube
    novo — quem nunca jogou lá não aparece (viés de sobrevivência; o caminho pelo Transfermarkt não tem esse viés)."""
    cols = ["core", "player_name", "data", "de_clube", "para_clube", "origem"]
    if games is None or games.empty:
        return pd.DataFrame(columns=cols)
    x = games[["core", "player_name", "day", "team_name"]].sort_values(["core", "day"]).reset_index(drop=True)
    rows = []
    for core, g in x.groupby("core", sort=False):
        teams, days, names = g["team_name"].tolist(), g["day"].tolist(), g["player_name"].tolist()
        run_len = 1
        for i in range(1, len(teams)):
            if club_like(teams[i], teams[i - 1]):
                run_len += 1
                continue
            old, new, t = teams[i - 1], teams[i], days[i]
            back = any(club_like(teams[j], old) for j in range(i, len(teams)) if days[j] < _shift(t, horizon))
            if run_len >= min_old_games and not back:
                rows.append({"core": core, "player_name": names[i], "data": t, "de_clube": old, "para_clube": new,
                             "origem": "jogos (mudança de clube nas escalações)"})
            run_len = 1
    return pd.DataFrame(rows, columns=cols)


def transfers_from_tm(transfers: Optional[pd.DataFrame]) -> pd.DataFrame:
    cols = ["core", "player_name", "data", "de_clube", "para_clube", "origem"]
    if transfers is None or transfers.empty or not {"nome", "data", "para_clube"} <= set(transfers.columns):
        return pd.DataFrame(columns=cols)
    from src.data_lake.ids import player_core

    t = transfers.copy()
    t["core"] = t["nome"].map(player_core)
    t["data"] = t["data"].astype(str).str[:10]
    t["de_clube"] = t.get("de_clube", pd.Series("", index=t.index)).fillna("")
    out = pd.DataFrame({"core": t["core"], "player_name": t["nome"], "data": t["data"], "de_clube": t["de_clube"],
                        "para_clube": t["para_clube"].fillna(""), "origem": "Transfermarkt (tm_transferencias)"})
    return out[(out["core"] != "") & (out["para_clube"] != "")].drop_duplicates(["core", "data"])[cols]


def _quarter_start(d: str) -> str:
    ts = pd.Timestamp(d)
    return date(ts.year, 3 * ((ts.month - 1) // 3) + 1, 1).isoformat()


# Revisão do PR #52 (P1-2): o estado era reconstruído no INÍCIO DO TRIMESTRE da transferência (data < q), não na data
# da transferência. Não vaza futuro, mas joga fora o que aconteceu entre q e a transferência. "exato" corta em data < t;
# custa uma reconstrução por data (≈ 20 s cada na base real), por isso o relatório completo usa o trimestre e mede a
# diferença numa amostra de datas com corte exato (`cut_sensitivity`).
CUT_MODE = "trimestre"
CUT_LABEL = {"trimestre": "estado reconstruído no início do trimestre da transferência (jogos com data < 1º dia do "
                          "trimestre; defasagem de até 3 meses, medida em `sensibilidade_do_corte`)",
             "exato": "estado reconstruído na data da transferência (jogos com data < data da transferência)"}


def cut_for(t: str, mode: str = CUT_MODE) -> str:
    if mode == "exato":
        return str(t)[:10]
    if mode == "trimestre":
        return _quarter_start(t)
    raise ValueError(f"corte desconhecido: {mode}")


def _transfer_rows(games: pd.DataFrame, matches: pd.DataFrame, cfg: Dict[str, Any], T: pd.DataFrame,
                   values_fn: Optional[Callable[[str], Dict]], state_cache: Optional[Dict[Any, pd.DataFrame]],
                   span: Optional[Dict], mode: str = CUT_MODE, only_dates: Optional[set] = None):
    """Uma linha por transferência medível; `excl` conta as exclusões por motivo. O estado (nota, titular) vem só de
    jogos com data < `cut_for(t, mode)` ≤ t."""
    span = span or {"inicio": games["day"].min(), "fim": games["day"].max()}
    state_cache = state_cache if state_cache is not None else {}
    # auditoria r29: homônimo decidido pela janela ANTES da transferência; ambíguo só depois = alvo não medível
    excl = {"censurado": 0, "sem_cobertura": 0, "identidade_nao_confirmada": 0, "homonimos": 0,
            "alvo_ambiguo_depois": 0, "sem_estado_antes": 0}
    rows = []
    starter_memo: Dict[Any, Any] = {}
    teams_by_day = pd.concat([matches[["day", "home_team_name"]].rename(columns={"home_team_name": "t"}),
                              matches[["day", "away_team_name"]].rename(columns={"away_team_name": "t"})])
    by_core = {c: g for c, g in games.groupby("core")}
    for tr in T.itertuples(index=False):
        t = str(tr.data)[:10]
        if only_dates is not None and t not in only_dates:
            continue
        if _shift(t, -cfg["janela"]) < str(span["inicio"]) or _shift(t, cfg["horizonte"]) > _shift(str(span["fim"]), 1):
            excl["censurado"] += 1
            continue
        g = by_core.get(tr.core)
        if g is not None and tr.core in ambiguous_cores(_window(g, _shift(t, -cfg["janela"]), t)):
            excl["homonimos"] += 1
            continue
        if g is not None and tr.core in ambiguous_cores(_window(g, t, _shift(t, cfg["horizonte"]))):
            excl["alvo_ambiguo_depois"] += 1
            continue
        before = _window(g, _shift(t, -cfg["janela"]), t) if g is not None else None
        if before is None or before.empty or (tr.de_clube and not before["team_name"].map(
                lambda x: club_like(x, tr.de_clube)).astype(bool).any()):
            excl["identidade_nao_confirmada"] += 1
            continue
        tw = _window(teams_by_day, t, _shift(t, cfg["horizonte"]))
        if not tw["t"].map(lambda x: club_like(x, tr.para_clube)).any():
            excl["sem_cobertura"] += 1
            continue
        q = cut_for(t, mode)
        if q not in state_cache:
            state_cache[q] = state_at(games, matches, q, cfg["janela"])
        if ("clube", q) not in state_cache:
            state_cache[("clube", q)] = club_minutes_at(games, q, cfg["janela"])
        st = state_cache[q].set_index("core")
        if tr.core not in st.index:
            excl["sem_estado_antes"] += 1
            continue
        s = st.loc[tr.core]
        tit = _starter_before(state_cache, q, tr.para_clube, s["family"], tr.core, starter_memo)
        after = _window(g, t, _shift(t, cfg["horizonte"]))
        after = after[after["team_name"].map(lambda x: club_like(x, tr.para_clube)).astype(bool)]
        mins = float(after["minutes"].sum()) if not after.empty else 0.0
        rated = after[(after["minutes"] >= 20) & after["rating"].notna()]
        nota_novo = float(rated["rating"].mean()) if (mins >= NEW_CLUB_MIN_RATED and len(rated) >= MIN_RATED_GAMES) \
            else np.nan
        vals = values_fn(q) if values_fn else {}
        v = vals.get(tr.core)
        rows.append({"core": tr.core, "jogador": tr.player_name, "data": t, "de": tr.de_clube, "para": tr.para_clube,
                     "modelo": s["modelo"], "nota_anterior": s["nota_anterior"], "minutos": s["minutos"],
                     "valor": np.log1p(v) if v else np.nan, "minutos_novo": mins, "nota_novo": nota_novo,
                     "sucesso": mins >= SUCCESS_MIN, "familia": s["family"],
                     "competicao": s.get("comp"), "titular": tit.get("core"), "titular_modelo": tit.get("modelo"),
                     "titular_minutos": tit.get("minutos"),
                     "titular_minutos_total": tit.get("minutos_total"),
                     "titular_nota_anterior": tit.get("nota_anterior"), "corte_usado": q})
    return pd.DataFrame(rows), excl


def discordance_detail(both: pd.DataFrame, pt: pd.Series, px: pd.Series, max_cases: int = 40) -> Dict[str, Any]:
    """2ª conferência do PR #52: os CASOS em que trimestral e exato discordam — quem, função, competição, motivo e
    direção — e se eles se concentram em alguma função ou competição (taxa ≥ 2× a geral com ≥ 3 casos)."""
    if both is None or both.empty:
        return {"discordancias": [], "concentracao": []}
    dis = pt != px
    cases = []
    for i in both.index[dis.to_numpy()]:
        r = both.loc[i]
        if r.get("titular_tri") != r.get("titular_exa"):
            why = "titular trocado (outro jogador era o titular na data exata)"
        else:
            dm = abs(float(r["modelo_exa"]) - float(r["modelo_tri"]))
            dt = abs(float(r["titular_modelo_exa"]) - float(r["titular_modelo_tri"]))
            why = ("nota do contratado mudou com os jogos do trimestre" if dm >= dt else
                   "nota do titular mudou com os jogos do trimestre")
        cases.append({"jogador": r.get("jogador_tri"), "data": r.get("data"), "de": r.get("de_tri"),
                      "para": r.get("para"), "funcao": r.get("familia_tri"), "competicao": r.get("competicao_tri"),
                      "motivo": why, "direcao": "passa só no exato" if bool(px[i]) else "passa só no trimestral",
                      "folga_trimestral": _r(float(r["modelo_tri"]) - float(r["titular_modelo_tri"]), 1),
                      "folga_exato": _r(float(r["modelo_exa"]) - float(r["titular_modelo_exa"]), 1),
                      "virou_jogador": bool(r.get("sucesso_exa"))})
    rate = float(dis.mean())
    conc = []
    for col, label in (("familia_tri", "função"), ("competicao_tri", "competição")):
        if col not in both:
            continue
        for k, g in both.groupby(both[col].astype(str)):
            d = int(dis[g.index].sum())
            if len(g) >= 5 and d >= 3 and d / len(g) >= 2 * rate:
                conc.append({"grupo": f"{label}: {k}", "casos": d, "n": int(len(g)), "taxa": _r(100 * d / len(g), 1)})
    folga = [abs(c["folga_exato"]) for c in cases if c["folga_exato"] is not None]
    return {"discordancias": cases[:max_cases], "n_discordancias": len(cases),
            "por_motivo": {m: sum(c["motivo"] == m for c in cases) for m in sorted({c["motivo"] for c in cases})},
            "por_direcao": {m: sum(c["direcao"] == m for c in cases) for m in sorted({c["direcao"] for c in cases})},
            "folga_mediana_ao_titular": _r(float(np.median(folga)), 1) if folga else None,
            "concentracao": conc,
            "leitura_concentracao": ("nenhuma função/competição concentra as discordâncias (≥ 2× a taxa geral com ≥ 3 "
                                     "casos)" if not conc else "há concentração — ver 'concentracao'")}


def cut_sensitivity(games: pd.DataFrame, matches: pd.DataFrame, cfg: Dict[str, Any], T: pd.DataFrame,
                    values_fn: Optional[Callable[[str], Dict]] = None, state_cache: Optional[Dict] = None,
                    span: Optional[Dict] = None, n_dates: int = 20, seed: int = SEED,
                    dates: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """As MESMAS transferências com corte trimestral × corte exato, numa amostra sorteada de datas (semente fixa):
    quantas mudam de passa/barrado, quantas trocam de titular, quanto muda a nota do contratado."""
    cand = sorted({str(d)[:10] for d in T["data"]}) if T is not None and not T.empty else []
    if dates is None:
        rng = np.random.default_rng(seed)
        dates = sorted(rng.choice(cand, size=min(n_dates, len(cand)), replace=False).tolist()) if cand else []
    only = set(dates)
    cache = state_cache if state_cache is not None else {}
    Q, _ = _transfer_rows(games, matches, cfg, T, values_fn, cache, span, mode="trimestre", only_dates=only)
    X, _ = _transfer_rows(games, matches, cfg, T, values_fn, cache, span, mode="exato", only_dates=only)
    out: Dict[str, Any] = {"datas": len(dates), "regra": "mesma transferência, corte no início do trimestre × na data"}
    if Q.empty or X.empty:
        out.update(n=0, status="inconclusivo (nenhuma transferência medível nas datas sorteadas)")
        return out
    k = ["core", "data", "para"]
    M = Q.merge(X, on=k, suffixes=("_tri", "_exa"))
    out["n"] = int(len(M))
    out["so_no_trimestral"] = int(len(Q) - len(M))
    out["so_no_exato"] = int(len(X) - len(M))
    both = M.dropna(subset=["modelo_tri", "titular_modelo_tri", "modelo_exa", "titular_modelo_exa"])
    pt = both["modelo_tri"] >= both["titular_modelo_tri"]
    px = both["modelo_exa"] >= both["titular_modelo_exa"]
    out["com_titular_nos_dois"] = int(len(both))
    out["decisao_igual_pct"] = _r(100 * float((pt == px).mean()), 1) if len(both) else None
    out["passa_trimestral"] = int(pt.sum())
    out["passa_exato"] = int(px.sum())
    # quem é o titular (o jogador), não os minutos dele: no corte exato os minutos crescem mesmo sem trocar de titular
    tm = M["titular_tri"].fillna("—") != M["titular_exa"].fillna("—")
    out["titular_mudou_pct"] = _r(100 * float(tm.mean()), 1)
    tmm = M["titular_minutos_tri"].fillna(-1) != M["titular_minutos_exa"].fillna(-1)
    out["minutos_do_titular_mudaram_pct"] = _r(100 * float(tmm.mean()), 1)
    dm = (pd.to_numeric(M["modelo_exa"], errors="coerce") - pd.to_numeric(M["modelo_tri"], errors="coerce")).abs()
    out["nota_contratado_dif_mediana"] = _r(float(dm.median()), 2) if dm.notna().any() else None
    out["nota_contratado_dif_p90"] = _r(float(dm.quantile(.9)), 2) if dm.notna().any() else None
    pass_x = X.dropna(subset=["modelo", "titular_modelo"])
    if len(pass_x):
        ok = pass_x["modelo"] >= pass_x["titular_modelo"]
        a, b = pass_x.loc[ok, "sucesso"], pass_x.loc[~ok, "sucesso"]
        out["exato_virou_jogador_passa_pct"] = _r(100 * float(a.mean()), 1) if len(a) else None
        out["exato_virou_jogador_barrado_pct"] = _r(100 * float(b.mean()), 1) if len(b) else None
    out.update(discordance_detail(both, pt, px))
    out["status"] = ("inconclusivo (amostra pequena)" if len(both) < MIN_N else
                     "o corte trimestral quase não muda a decisão (≥ 90% iguais)" if out["decisao_igual_pct"] >= 90 else
                     "o corte trimestral MUDA decisões (< 90% iguais) — usar o corte exato")
    return out


def transfers_backtest(games: pd.DataFrame, matches: pd.DataFrame, cfg: Dict[str, Any],
                       transfers: Optional[pd.DataFrame] = None, values_fn: Optional[Callable[[str], Dict]] = None,
                       state_cache: Optional[Dict[str, pd.DataFrame]] = None, span: Optional[Dict] = None,
                       n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N,
                       rule_boot: Optional[int] = None) -> Dict[str, Any]:
    """Cada transferência: informação ANTES (estado no início do trimestre da transferência, que é ≤ a data — nada
    depois dela) × desempenho DEPOIS no clube novo. Exclusões só por impossibilidade de medir, contadas por motivo."""
    tm = transfers_from_tm(transfers)
    T = tm if not tm.empty else detect_transfers(games, horizon=cfg["horizonte"])
    fonte = "Transfermarkt (tm_transferencias)" if not tm.empty else "jogos (mudança de clube nas escalações)"
    regra = ("inclui quem jogou pouco ou nada no clube novo (minutos baixos = resultado). Fora só: janela depois do fim "
             "da base (censurado), clube novo sem jogos na base no período (sem cobertura), jogador sem jogos pelo clube "
             "antigo antes da data (identidade não confirmada) e nomes com dois clubes ao mesmo tempo (homônimos).")
    if tm.empty:
        # auditoria r29: pelos jogos, só aparece quem ENTROU EM CAMPO no clube novo — ninguém tem 0 min; a frase
        # "inclui quem não jogou" seria falsa aqui e a % que "virou jogador" fica inflada.
        regra = ("VIÉS DE SOBREVIVÊNCIA: transferências detectadas pelos jogos só incluem quem entrou em campo pelo "
                 "clube novo (ninguém com 0 min); a % que 'virou jogador' é um teto, não a taxa real. " + regra.split(
                     ". ", 1)[1])
    res: Dict[str, Any] = {"fonte": fonte, "regra": regra}
    if T.empty:
        res.update(n=0, status="inconclusivo (nenhuma transferência encontrada)")
        return res
    D, excl = _transfer_rows(games, matches, cfg, T, values_fn, state_cache, span, mode=CUT_MODE)
    res["corte"] = CUT_LABEL[CUT_MODE]
    res.update(candidatas=int(len(T)), exclusoes=excl, n=int(len(D)))
    if D.empty:
        res["status"] = "inconclusivo (nenhuma transferência medível)"
        return res
    cl = D["core"].astype(str).tolist()
    res["resultado"] = {"pct_viraram_jogador_900min": _r(100 * D["sucesso"].mean(), 1),
                        "mediana_minutos_novo": _r(D["minutos_novo"].median(), 0),
                        "com_nota_no_clube_novo": int(D["nota_novo"].notna().sum()),
                        "sem_minutos_para_nota_no_clube_novo": int(D["nota_novo"].isna().sum())}
    var = {}
    for p in PREDICTORS:
        if D[p].notna().sum() == 0:
            var[p] = {"status": "indisponível"}
            continue
        ok = D[p].notna()
        auc = _auc(D.loc[ok, p].to_numpy(float), D.loc[ok, "sucesso"].to_numpy())
        aucs = []
        if ok.sum() >= min_n:
            sub = D[ok].reset_index(drop=True)
            for i in _boot_indices(sub["core"].astype(str).to_numpy(), n_boot, seed):
                aucs.append(_auc(sub[p].to_numpy(float)[i], sub["sucesso"].to_numpy()[i]))
        lo, hi = _ci(aucs) if aucs else (None, None)
        var[p] = {"vs_minutos_novo_todos": rank_metrics(D[p], D["minutos_novo"], cl, n_boot, seed, min_n),
                  "vs_nota_novo": rank_metrics(D[p], D["nota_novo"], cl, n_boot, seed, min_n),
                  "auc_virar_jogador": _r(auc), "auc_ic95": [_r(lo), _r(hi)] if lo is not None else None,
                  "auc_status": "inconclusivo (amostra pequena)" if lo is None else
                  ("tem poder preditivo (IC acima de 0,5)" if lo > .5 else
                   "contrário (IC abaixo de 0,5)" if hi < .5 else "sem poder preditivo claro (IC inclui 0,5)")}
    res["variaveis"] = var
    # erro da previsão: colocação prevista (nota antes) × colocação real (nota no clube novo), entre as medíveis
    E = D.dropna(subset=["modelo", "nota_novo"]).copy()
    if len(E) >= 3:
        E["prev"] = E["modelo"].rank(pct=True) * 100
        E["real"] = E["nota_novo"].rank(pct=True) * 100
        E["erro"] = (E["prev"] - E["real"]).abs()
        res["erro_previsao"] = {"n": int(len(E)), "mae_colocacao": _r(E["erro"].mean(), 1), "acaso": 33.3}
        top = E.sort_values(["erro", "core"], ascending=[False, True]).head(10)
        res["maiores_erros"] = [{"jogador": r.jogador, "data": r.data, "de": r.de, "para": r.para,
                                 "colocacao_prevista": _r(r.prev, 0), "colocacao_real": _r(r.real, 0)}
                                for r in top.itertuples()]
    res["regra_do_titular"] = starter_rule(D, rule_boot or n_boot, seed, min_n)
    res["status"] = var.get("modelo", {}).get("auc_status", "inconclusivo")
    return res


# ------------------------------------------------------------------ rodada 34: a régua do núcleo no tempo
STARTER_MIN = 450            # "titular" do clube novo na função = quem mais jogou nela antes, com pelo menos isto


def _starter_before(state_cache: Dict[Any, pd.DataFrame], q: str, club: str, family: Any, exclude: str,
                    memo: Dict[Any, Any]) -> Dict[str, Any]:
    """Titular do clube NOVO na mesma função ANTES da transferência: quem mais jogou PELO CLUBE NA FUNÇÃO na janela
    (`club_minutes_at`, só jogos < q), com ≥ STARTER_MIN min, e cujo último clube antes do corte é esse (quem já tinha
    saído não é o titular). Devolve {} quando não há ninguém medido (clube/função sem cobertura).
    A nota comparada é a do estado do jogador na janela (`modelo`, uma por jogador, na função em que ele mais jogou).
    Revisão do PR #52 (P1-1): antes ordenava pelos minutos TOTAIS da janela, somando outros clubes."""
    st = state_cache.get(q)
    cm = state_cache.get(("clube", q))
    if st is None or st.empty or cm is None or cm.empty or not isinstance(family, str):
        return {}
    key = ("idx", q)
    if key not in memo:                                   # por corte: núcleo do clube → linhas da tabela por clube
        from src.data_lake.ids import team_core

        tc = cm["team_name"].astype(str).map(team_core)
        last = st.set_index("core")["ultimo_time"].astype(str).map(team_core)
        memo[key] = ({c: list(ix) for c, ix in tc.groupby(tc).groups.items()}, last)
    groups, last = memo[key]
    mk = ("clube", q, str(club))
    if mk not in memo:
        from src.data_lake.ids import team_core
        from src.scout.engine import _club_like

        cc = team_core(str(club or ""))
        memo[mk] = ([i for c, ix in groups.items() if c == cc or _club_like(c, cc) for i in ix], cc)
    ix, cc = memo[mk]
    rows = cm.loc[ix] if ix else cm.iloc[0:0]
    rows = rows[(rows["family"] == family) & (rows["core"] != exclude)]
    rows = rows.groupby("core", as_index=False)["minutos_clube"].sum()      # grafias do mesmo clube somam
    rows = rows[pd.to_numeric(rows["minutos_clube"], errors="coerce") >= STARTER_MIN]
    if rows.empty:
        return {}
    from src.scout.engine import _club_like

    still = rows["core"].map(lambda c: c in last.index and (last[c] == cc or bool(_club_like(last[c], cc))))
    rows = rows[still.astype(bool)]
    if rows.empty:
        return {}
    top = rows.sort_values(["minutos_clube", "core"], ascending=[False, True]).iloc[0]
    me = st.set_index("core").loc[top["core"]]
    num = lambda v: (lambda x: None if pd.isna(x) else float(x))(pd.to_numeric(pd.Series([v]), errors="coerce").iloc[0])
    return {"core": str(top["core"]), "modelo": num(me.get("modelo")), "minutos": float(top["minutos_clube"]),
            "minutos_total": num(me.get("minutos")), "nota_anterior": num(me.get("nota_anterior"))}


def starter_rule(D: pd.DataFrame, n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N,
                 margins: Sequence[float] = (0.0, -3.0)) -> Dict[str, Any]:
    """A regra central do núcleo canônico ("só entra quem é melhor que o titular da posição"), aplicada a contratações
    REAIS com o que se sabia antes delas: "passaria" = nota do laboratório antes ≥ nota do titular do clube novo
    (+ margem). Resultado depois: virou jogador (≥ 900 min no horizonte), minutos e nota no clube novo.
    Limites: a nota oficial do Scout não é reconstruível no passado (usa a nota por desempenho); a exceção do jovem de
    potencial não entra (idade no passado não é confiável na base); quem o clube novo não tinha medido fica fora."""
    out: Dict[str, Any] = {"regra": "passa = nota do laboratório antes da transferência ≥ nota do titular do clube novo "
                                    f"na mesma função (quem mais jogou nela antes, ≥ {STARTER_MIN} min)",
                           "limites": "nota por desempenho (a oficial não é reconstruível no passado); sem a exceção "
                                      "do jovem de potencial; só contratações com titular medido no clube novo"}
    if D is None or D.empty or "titular_modelo" not in D:
        out.update(n=0, status="inconclusivo (sem contratações)")
        return out
    E = D.dropna(subset=["modelo", "titular_modelo"]).copy()
    out["sem_titular_medido"] = int(len(D) - len(E))
    out["n"] = int(len(E))
    if len(E) < 2:
        out["status"] = "inconclusivo (amostra pequena)"
        return out
    rng = np.random.default_rng(seed)
    res = {}
    for mg in margins:
        ok = (E["modelo"] >= E["titular_modelo"] + mg).to_numpy()
        suc = E["sucesso"].astype(bool).to_numpy()
        a, b = suc[ok], suc[~ok]
        row = {"passa": int(ok.sum()), "barrado": int((~ok).sum()),
               "pct_virou_jogador_passa": _r(100 * a.mean(), 1) if len(a) else None,
               "pct_virou_jogador_barrado": _r(100 * b.mean(), 1) if len(b) else None,
               "mediana_min_passa": _r(float(np.median(E.loc[ok, "minutos_novo"])), 0) if len(a) else None,
               "mediana_min_barrado": _r(float(np.median(E.loc[~ok, "minutos_novo"])), 0) if len(b) else None}
        na, nb = E.loc[ok, "nota_novo"].dropna(), E.loc[~ok, "nota_novo"].dropna()
        row["nota_clube_novo_passa"] = _r(float(na.mean()), 2) if len(na) else None
        row["nota_clube_novo_barrado"] = _r(float(nb.mean()), 2) if len(nb) else None
        diffs = []
        if len(a) >= 5 and len(b) >= 5:
            for i in _boot_indices(E["core"].astype(str).to_numpy(), n_boot, int(rng.integers(1 << 30))):
                oi, si = ok[i], suc[i]
                if oi.any() and (~oi).any():
                    diffs.append(100 * (si[oi].mean() - si[~oi].mean()))
        lo, hi = _ci(diffs) if diffs else (None, None)
        row["diferenca_pontos"] = _r(100 * (a.mean() - b.mean()), 1) if len(a) and len(b) else None
        row["diferenca_ic95"] = [_r(lo, 1), _r(hi, 1)] if lo is not None else None
        small = min(len(a), len(b)) < min_n
        row["status"] = ("inconclusivo (amostra pequena)" if small or lo is None else
                         ASSOC_POS if lo > 0 else
                         "contrário (IC abaixo de 0)" if hi < 0 else "sem diferença clara (IC inclui 0)")
        res["margem_%+.0f" % mg] = row
    out["resultado"] = res
    out["status"] = res.get("margem_+0", {}).get("status", "inconclusivo")
    out["controles"] = rule_controls(E, n_boot, seed, min_n)
    out["conclusao"] = rule_conclusion(out)
    return out


# Revisão do PR #52 (P1-4): "quem passa virou jogador mais vezes" é ASSOCIAÇÃO retrospectiva. Quem é melhor que o
# titular também costuma ter mais minutos antes, vir de liga forte ou ir para clube mais fraco. Os controles abaixo
# medem, nas MESMAS contratações, (a) réguas simples que já se sabiam antes (minutos, nota externa) e (b) a diferença
# dentro de grupos parecidos e ajustada por regressão. Idade fica fora: a base não guarda a idade da época.
ASSOC_POS = "associação retrospectiva: quem passa virou jogador mais vezes (IC acima de 0)"
BASELINES = {"regua_do_nucleo": ("modelo", "titular_modelo", "nota do laboratório ≥ a do titular (a régua)"),
             "regua_por_minutos": ("minutos", "titular_minutos_total", "minutos antes ≥ os do titular (só minutos)"),
             "regua_por_nota_externa": ("nota_anterior", "titular_nota_anterior",
                                        "nota FotMob/ESPN antes ≥ a do titular (nota externa)")}


def _sep(ok: np.ndarray, suc: np.ndarray) -> Optional[float]:
    if ok.any() and (~ok).any():
        return 100 * (suc[ok].mean() - suc[~ok].mean())
    return None


def _tercile(x: pd.Series) -> pd.Series:
    v = pd.to_numeric(x, errors="coerce")
    if v.notna().sum() < 3 or v.nunique() < 3:
        return pd.Series("único", index=x.index)
    return pd.qcut(v.rank(method="first"), 3, labels=["baixo", "médio", "alto"]).astype(str)


def _stratified_diff(ok: np.ndarray, suc: np.ndarray, strata: np.ndarray, min_cell: int = 3) -> tuple:
    """Diferença passa × barrado DENTRO de cada grupo, média ponderada (peso de Cochran–Mantel–Haenszel
    n_passa·n_barrado/n). Grupos sem os dois lados com ≥ min_cell ficam fora (contados)."""
    if not len(strata):
        return None, 0
    s = strata if np.issubdtype(np.asarray(strata).dtype, np.integer) else np.unique(strata, return_inverse=True)[1]
    k, y = int(s.max()) + 1, np.asarray(suc, dtype=float)
    na, nb = np.bincount(s[ok], minlength=k), np.bincount(s[~ok], minlength=k)
    use = (na >= min_cell) & (nb >= min_cell)
    if not use.any():
        return None, 0
    a = np.bincount(s[ok], weights=y[ok], minlength=k)[use] / na[use]
    b = np.bincount(s[~ok], weights=y[~ok], minlength=k)[use] / nb[use]
    w = na[use] * nb[use] / (na[use] + nb[use])
    return float(100 * (w * (a - b)).sum() / w.sum()), int((na + nb)[use].sum())


def _logit_effect(X: np.ndarray, y: np.ndarray, j: int = 0, iters: int = 50, ridge: float = 1e-3) -> Optional[float]:
    """Regressão logística (IRLS, ridge pequeno) e EFEITO MÉDIO de ligar a coluna j (0→1) em pontos percentuais."""
    n, k = X.shape
    Xb = np.column_stack([np.ones(n), X])
    beta = np.zeros(k + 1)
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(Xb @ beta, -30, 30)))
        W = p * (1 - p) + 1e-9
        H = Xb.T @ (Xb * W[:, None]) + ridge * np.eye(k + 1)
        step = np.linalg.solve(H, Xb.T @ (y - p) - ridge * beta)
        beta += step
        if np.max(np.abs(step)) < 1e-8:
            break
    if not np.all(np.isfinite(beta)):
        return None
    X1, X0 = Xb.copy(), Xb.copy()
    X1[:, j + 1], X0[:, j + 1] = 1.0, 0.0
    f = lambda Z: 1 / (1 + np.exp(-np.clip(Z @ beta, -30, 30)))
    return float(100 * (f(X1) - f(X0)).mean())


def _design(E: pd.DataFrame, ok: np.ndarray) -> np.ndarray:
    cols = [ok.astype(float), np.log1p(pd.to_numeric(E["minutos"], errors="coerce").fillna(0).to_numpy(float))]
    tm = pd.to_numeric(E["titular_modelo"], errors="coerce")
    cols.append(((tm - tm.mean()) / (tm.std() or 1)).fillna(0).to_numpy(float))
    fams = sorted(E["familia"].astype(str).unique())[1:] if "familia" in E else []
    cols += [(E["familia"].astype(str) == f).to_numpy(float) for f in fams]
    return np.column_stack(cols)


def rule_controls(E: pd.DataFrame, n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N) -> Dict[str, Any]:
    out: Dict[str, Any] = {"nota": "associação retrospectiva, não efeito causal; idade da época indisponível na base"}
    if E is None or len(E) < 2 or "sucesso" not in E:
        out["status"] = "inconclusivo (amostra pequena)"
        return out
    E = E.reset_index(drop=True).copy()
    for col in ("minutos", "familia"):
        if col not in E:
            E[col] = np.nan if col == "minutos" else ""
    suc = E["sucesso"].astype(bool).to_numpy()
    cl = E["core"].astype(str).to_numpy()
    boots = _boot_indices(cl, n_boot, seed) if len(E) >= min_n else []
    # (a) réguas simples nas MESMAS contratações (onde a régua e a alternativa existem)
    reg = {}
    for key, (a, b, label) in BASELINES.items():
        if a not in E or b not in E:
            reg[key] = {"regra": label, "status": "indisponível"}
            continue
        okm = E[a].notna() & E[b].notna()
        sub = E[okm].reset_index(drop=True)
        if len(sub) < 2:
            reg[key] = {"regra": label, "n": int(len(sub)), "status": "indisponível (sem dado dos dois lados)"}
            continue
        ok = (pd.to_numeric(sub[a]) >= pd.to_numeric(sub[b])).to_numpy()
        ss = sub["sucesso"].astype(bool).to_numpy()
        gap = (pd.to_numeric(sub[a]) - pd.to_numeric(sub[b])).to_numpy(float)
        d = _sep(ok, ss)
        diffs = []
        if len(sub) >= min_n:
            for i in _boot_indices(sub["core"].astype(str).to_numpy(), n_boot, seed):
                v = _sep(ok[i], ss[i])
                if v is not None:
                    diffs.append(v)
        lo, hi = _ci(diffs) if diffs else (None, None)
        reg[key] = {"regra": label, "n": int(len(sub)), "passa": int(ok.sum()), "diferenca_pontos": _r(d, 1),
                    "diferenca_ic95": [_r(lo, 1), _r(hi, 1)] if lo is not None else None,
                    "auc_da_diferenca_para_o_titular": _r(_auc(gap, ss))}
    out["reguas_simples"] = reg
    # mesmas contratações para as três (quando todas existem): comparação justa
    need = [c for k in BASELINES.values() for c in k[:2] if c in E]
    common = E.dropna(subset=need) if len(need) == 6 else E.iloc[0:0]
    out["mesmas_contratacoes_nas_tres"] = int(len(common))
    if len(common) >= 2:
        sc = common["sucesso"].astype(bool).to_numpy()
        out["diferenca_nas_mesmas"] = {k: _r(_sep((pd.to_numeric(common[a]) >= pd.to_numeric(common[b])).to_numpy(),
                                                  sc), 1) for k, (a, b, _l) in BASELINES.items()}
    # (b) dentro de grupos parecidos: posição × minutos antes × nível do clube novo (pela nota do titular de lá)
    ok = (E["modelo"] >= E["titular_modelo"]).to_numpy()
    strata = np.unique((E["familia"].astype(str) + "|" + _tercile(E["minutos"]) + "|" + _tercile(E["titular_modelo"])
                        ).to_numpy(dtype=object).astype(str), return_inverse=True)[1]      # códigos: sorteio rápido
    d, used = _stratified_diff(ok, suc, strata)
    sd = []
    for i in boots:
        v, _u = _stratified_diff(ok[i], suc[i], strata[i])
        if v is not None:
            sd.append(v)
    lo, hi = _ci(sd) if sd else (None, None)
    edge = lambda v: [_r(x, 2) for x in e] if (e := _ci_edge(v)) else None
    out["sorteios"] = len(boots)
    out["estratificada"] = {"grupos": "função × minutos antes (tercis) × nível do clube novo (tercis da nota do titular)",
                            "diferenca_pontos": _r(d, 1), "diferenca_ic95": [_r(lo, 1), _r(hi, 1)] if lo is not None
                            else None, "ponta_ic95_erro_do_sorteio": edge(sd),
                            "contratacoes_em_grupos_comparaveis": used, "n": int(len(E))}
    # (c) ajuste por regressão: passa + log(minutos antes) + nível do clube novo + função
    X = _design(E, ok)
    eff = _logit_effect(X, suc.astype(float))
    le = []
    for i in boots:
        v = _logit_effect(X[i], suc[i].astype(float), iters=25)
        if v is not None:
            le.append(v)
    lo2, hi2 = _ci(le) if le else (None, None)
    out["ajustada"] = {"modelo": "regressão logística: virou jogador ~ passa + log(minutos antes) + nota do titular + "
                                 "função", "efeito_medio_pontos": _r(eff, 1),
                       "efeito_ic95": [_r(lo2, 1), _r(hi2, 1)] if lo2 is not None else None,
                       "ponta_ic95_erro_do_sorteio": edge(le)}
    return out


def rule_conclusion(rt: Dict[str, Any]) -> str:
    """Frase final honesta, ligada às limitações: associação ≠ causa; exploratório quando o controle apaga o sinal ou
    uma régua simples separa tanto quanto a régua."""
    r0 = (rt.get("resultado") or {}).get("margem_+0") or {}
    c = rt.get("controles") or {}
    if not r0 or r0.get("status", "").startswith("inconclusivo"):
        return "inconclusivo: amostra pequena."
    base = (f"Associação retrospectiva: entre contratações reais, quem passava na régua virou jogador do clube novo "
            f"{r0.get('pct_virou_jogador_passa')}% × {r0.get('pct_virou_jogador_barrado')}% (diferença "
            f"{r0.get('diferenca_pontos')} pontos). Não prova que USAR a régua melhora contratações.")
    # 3ª conferência: a ponta do intervalo só vale como "acima de zero" se o erro do sorteio também estiver acima
    keep = [(b.get(k), b.get("ponta_ic95_erro_do_sorteio") or [(b.get(k) or [None])[0]] * 2)
            for b, k in ((c.get("ajustada") or {}, "efeito_ic95"), (c.get("estratificada") or {}, "diferenca_ic95"))
            if b.get(k)]
    survives = bool(keep) and all(e[0] is not None and e[0] > 0 for _ic, e in keep)
    edge = bool(keep) and not survives and all(e[1] is not None and e[1] > 0 for _ic, e in keep)
    reg = c.get("reguas_simples") or {}
    rn = (reg.get("regua_do_nucleo") or {}).get("diferenca_pontos")
    rivals = [v.get("diferenca_pontos") for k, v in reg.items() if k != "regua_do_nucleo" and v.get("diferenca_pontos")
              is not None]
    beaten = rn is not None and any(x >= rn for x in rivals)
    tail = " Limites: só quem entrou em campo no clube novo (viés de sobrevivência), nota por desempenho (não a oficial)" \
           ", sem idade da época."
    if edge:
        return base + " Com controles (função, minutos antes, nível do clube novo) o sinal fica no limite do zero: a " \
                      "ponta do intervalo muda de sinal com outro sorteio, então não dá para dizer que resiste — " \
                      "exploratório." + (" E uma régua simples (minutos ou nota externa) separa tanto quanto ela."
                                         if beaten else "") + tail
    if not survives:
        return base + " Com controles (função, minutos antes, nível do clube novo) o sinal NÃO se sustenta: exploratório." \
            + tail
    if beaten:
        return base + " O sinal resiste aos controles, mas uma régua simples (minutos ou nota externa) separa tanto " \
                      "quanto ela: a régua não mostrou valor ACIMA do óbvio — exploratório." + tail
    return base + " O sinal resiste aos controles e é maior que o das réguas simples: indício a favor, ainda " \
                  "exploratório para decisão causal." + tail


# ------------------------------------------------------------------ orquestração
def config(janela: int = LOOKBACK_DAYS, horizonte: int = HORIZON_DAYS, min_antes: int = MIN_MIN_BEFORE,
           min_depois: int = MIN_MIN_AFTER) -> Dict[str, Any]:
    return {"janela": int(janela), "horizonte": int(horizonte), "min_antes": int(min_antes), "min_depois": int(min_depois)}


def run(db, cutoffs: Optional[List[str]] = None, cfg: Optional[Dict[str, Any]] = None, n_boot: int = N_BOOT,
        seed: int = SEED, min_n: int = MIN_N, valuations: Optional[pd.DataFrame] = None,
        names: Optional[pd.DataFrame] = None, transfers: Optional[pd.DataFrame] = None,
        use_lake: bool = True, say: Callable[[str], None] = lambda m: None,
        exact_dates: int = 0, rule_boot: Optional[int] = None) -> Dict[str, Any]:
    t0 = time.time()
    cfg = dict(cfg or config())
    span = data_span(db)
    report: Dict[str, Any] = {"gerado": time.strftime("%Y-%m-%d %H:%M"), "base": span, "config": cfg,
                              "min_n": min_n, "bootstrap": {"n": n_boot, "semente": seed, "unidade": "jogador"}}
    cutoffs = list(cutoffs or auto_cutoffs(span, cfg["janela"], cfg["horizonte"]))
    if not cutoffs and span.get("inicio") and span.get("fim"):
        # base curta (o site guarda ~1 GB, os detalhes mais antigos saem): janela reduzida, declarada
        dias = (pd.Timestamp(span["fim"]) - pd.Timestamp(span["inicio"])).days
        if dias >= 240:
            half = dias // 2
            cfg.update(janela=half, horizonte=half, min_antes=int(900 * half / 365), min_depois=int(900 * half / 365))
            cutoffs = [_shift(span["inicio"], half)]
            report["config"] = cfg
            report["aviso"] = f"base com {dias} dias de números por jogador: janela reduzida para {half} dias"
    report["cortes"] = cutoffs
    if not cutoffs:
        report["status"] = "inconclusivo (base sem histórico suficiente antes e depois de um corte)"
        return report
    if use_lake:
        valuations = valuations if valuations is not None else _lake_table("tm_valores")
        names = names if names is not None else _lake_table("tm_jogadores")
        transfers = transfers if transfers is not None else _lake_table("tm_transferencias")
    report["baseline_valor"] = ("tm_valores (último valor antes do corte)" if valuations is not None and not valuations.empty
                                else "indisponível nesta base (sem tm_valores no lake)")
    since = _shift(min(cutoffs), -cfg["janela"])
    say(f"lendo atuações desde {since}…")
    games, matches = load_games(db, since)
    say(f"{len(games):,} atuações".replace(",", "."))
    state_cache: Dict[str, pd.DataFrame] = {}
    parts, per_cut = [], []
    for c in cutoffs:
        say(f"corte {c}: estado antes e desempenho depois…")
        state_cache[c] = state_at(games, matches, c, cfg["janela"])
        out = cutoff_rows(games, matches, c, cfg, market_values_at(valuations, names, c), state=state_cache[c])
        parts.append(out["linhas"])
        ev = evaluate_rows(out["linhas"], n_boot, seed, min_n)
        per_cut.append({"corte": c, "contagens": out["contagens"], "nota": ev["nota"]["modelo"],
                        "producao": ev["producao"]["modelo"]})
    rows = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    report["por_temporada"] = per_cut
    say("métricas agregadas (bootstrap por jogador)…")
    report["geral"] = evaluate_rows(rows, n_boot, seed, min_n)
    report["por_competicao"] = by_group(rows, "comp", n_boot, seed, min_n) if len(rows) else []
    report["por_funcao"] = by_group(rows, "family", n_boot, seed, min_n) if len(rows) else []
    if len(cutoffs) >= 2:
        report["drift_entre_cortes"] = distribution_drift(state_cache[cutoffs[0]]["modelo"],
                                                          state_cache[cutoffs[-1]]["modelo"])
    report["drift_fotografias"] = snapshot_drift()
    say("contratações…")
    report["contratacoes"] = transfers_backtest(
        games, matches, cfg, transfers, values_fn=lambda q: market_values_at(valuations, names, q),
        state_cache=state_cache, span=span, n_boot=n_boot, seed=seed, min_n=min_n, rule_boot=rule_boot)
    if exact_dates > 0:
        say(f"sensibilidade do corte: trimestral × exato em {exact_dates} datas sorteadas…")
        tm = transfers_from_tm(transfers)
        T = tm if not tm.empty else detect_transfers(games, horizon=cfg["horizonte"])
        report["contratacoes"]["sensibilidade_do_corte"] = cut_sensitivity(
            games, matches, cfg, T, values_fn=lambda q: market_values_at(valuations, names, q),
            state_cache=state_cache, span=span, n_dates=exact_dates, seed=seed)
    st = report["geral"]["nota"]["modelo"].get("status", "")
    report["status"] = st
    report["segundos"] = round(time.time() - t0, 1)
    return report


def save(report: Dict[str, Any], path: Path = OUT_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return path


# ------------------------------------------------------------------ resumo (só números agregados)
def _fmt(m: Dict[str, Any]) -> str:
    if not m or m.get("spearman") is None:
        return f"n={m.get('n', 0) if m else 0} · {m.get('status', '—') if m else '—'}"
    ic = m.get("spearman_ic95")
    ics = f" [{ic[0]}; {ic[1]}]" if ic else ""
    return f"ρ={m['spearman']}{ics} · τ={m.get('kendall')} · erro de colocação {m.get('mae_colocacao')} pp · n={m['n']}"


def summary_md(report: Dict[str, Any]) -> str:
    L = ["## Validação fora da amostra das notas (rodada 29)", "",
         f"Base: {report.get('base')} · cortes: {', '.join(report.get('cortes') or []) or '—'} · "
         f"janela {report['config']['janela']} d antes / {report['config']['horizonte']} d depois · "
         f"bootstrap {report['bootstrap']['n']}× por jogador (semente {report['bootstrap']['semente']})", ""]
    if report.get("aviso"):
        L += [f"> {report['aviso']}", ""]
    g = report.get("geral")
    if not g:
        L.append(f"**{report.get('status')}**")
        return "\n".join(L)
    L += [f"Linhas (jogador × corte): {g['n_linhas']} · jogadores: {g['jogadores']} · baseline de valor: "
          f"{report.get('baseline_valor')}", ""]
    for t, lab in TARGETS.items():
        L += [f"### Alvo: {lab}", "", "| previsor | resultado | modelo − baseline |", "|---|---|---|"]
        for p, plab in PREDICTORS.items():
            m = g[t].get(p, {})
            d = m.get("modelo_menos_baseline") or {}
            ds = (f"{d.get('delta_spearman')} {d.get('ic95') or ''} · {d.get('status')}" if d else "—")
            L.append(f"| {plab} | {_fmt(m)} · {m.get('status', '')} | {ds} |")
        cal = g[t].get("calibracao_modelo") or []
        if cal:
            L.append("")
            L.append("Faixas da nota → colocação média depois: " +
                     " · ".join(f"{c['faixa']}ª ({c['n']}): {c['colocacao_media_depois']}" for c in cal))
        L.append("")
    L += [f"Sem sobrevivência (modelo × minutos depois, todos): {_fmt(g.get('minutos_depois_todos', {}))}", "",
          "### Por temporada (corte)", "", "| corte | contagens | nota | produção |", "|---|---|---|---|"]
    for r in report.get("por_temporada", []):
        L.append(f"| {r['corte']} | {r['contagens']} | {_fmt(r['nota'])} | {_fmt(r['producao'])} |")
    L += ["", "### Por competição (as 25 com mais amostra)", "", "| competição | n nota | ρ nota | n produção | ρ produção |",
          "|---|---|---|---|---|"]
    for r in report.get("por_competicao", []):
        L.append(f"| {r['comp']} | {r['n_nota']} | {r['nota_spearman']} {r['nota_ic95'] or ''} | {r['n_producao']} | "
                 f"{r['producao_spearman']} {r['producao_ic95'] or ''} |")
    c = report.get("contratacoes") or {}
    L += ["", "### Contratações", "", f"Fonte: {c.get('fonte')} · candidatas {c.get('candidatas', 0)} · medidas "
          f"{c.get('n', 0)} · exclusões {c.get('exclusoes', {})}", "", f"Regra: {c.get('regra', '')}", ""]
    if c.get("resultado"):
        L.append(f"Resultado: {c['resultado']}")
        L += ["", "| variável | AUC virar jogador (900+ min) | ρ minutos no clube novo (todos) | ρ nota no clube novo |",
              "|---|---|---|---|"]
        for p, plab in PREDICTORS.items():
            v = c.get("variaveis", {}).get(p, {})
            if "auc_virar_jogador" not in v:
                L.append(f"| {plab} | {v.get('status', '—')} | — | — |")
                continue
            L.append(f"| {plab} | {v['auc_virar_jogador']} {v.get('auc_ic95') or ''} · {v['auc_status']} | "
                     f"{_fmt(v['vs_minutos_novo_todos'])} | {_fmt(v['vs_nota_novo'])} |")
        if c.get("erro_previsao"):
            L += ["", f"Erro da previsão (colocação, pp): {c['erro_previsao']}"]
        if c.get("maiores_erros"):
            L += ["", "Maiores erros (até 10): " + "; ".join(
                f"{e['jogador']} ({e['data']}: prevista {e['colocacao_prevista']} × real {e['colocacao_real']})"
                for e in c["maiores_erros"][:10])]
    L += _starter_md(c)
    for k in ("drift_entre_cortes", "drift_fotografias"):
        if report.get(k):
            d = report[k]
            L += ["", f"**{k.replace('_', ' ')}**: {d.get('status')} · PSI {d.get('psi')} · KS {d.get('ks')} · "
                      f"n {d.get('n_antiga')}→{d.get('n_nova')}"]
    L += ["", f"Status geral (nota): **{report.get('status')}** · {report.get('segundos')} s"]
    return "\n".join(L)


def _starter_md(c: Dict[str, Any]) -> List[str]:
    """Rodada 34: tabela da régua do núcleo no tempo para o resumo (sem nomes)."""
    L: List[str] = []
    rt = (c or {}).get("regra_do_titular") or {}
    if rt:
        L += ["", "### Régua do núcleo no tempo (rodada 34)", "", f"Regra: {rt.get('regra')}. Limites: {rt.get('limites')}.",
              f"Medidas: {rt.get('n', 0)} · sem titular medido no clube novo: {rt.get('sem_titular_medido', 0)}", ""]
        if rt.get("resultado"):
            L += ["| margem | passa / barrado | virou jogador: passa × barrado | diferença (IC 95%) | mediana min | "
                  "nota no clube novo | status |", "|---|---|---|---|---|---|---|"]
            for k, r in rt["resultado"].items():
                L.append(f"| {k.replace('margem_', '')} | {r['passa']} / {r['barrado']} | "
                         f"{r['pct_virou_jogador_passa']}% × {r['pct_virou_jogador_barrado']}% | "
                         f"{r['diferenca_pontos']} {r['diferenca_ic95'] or ''} | {r['mediana_min_passa']} × "
                         f"{r['mediana_min_barrado']} | {r['nota_clube_novo_passa']} × {r['nota_clube_novo_barrado']} | "
                         f"{r['status']} |")
    ct = rt.get("controles") or {}
    if ct.get("reguas_simples"):
        L += ["", "#### A régua contra réguas simples e com controles (revisão do PR #52)", "",
              "| régua (mesma informação de antes da transferência) | n | passa | diferença virou jogador (IC 95%) | "
              "AUC da distância ao titular |", "|---|---|---|---|---|"]
        for k, r in ct["reguas_simples"].items():
            L.append(f"| {r.get('regra')} | {r.get('n', '—')} | {r.get('passa', '—')} | {r.get('diferenca_pontos', '—')} "
                     f"{r.get('diferenca_ic95') or ''} | {r.get('auc_da_diferenca_para_o_titular', '—')} |")
        if ct.get("diferenca_nas_mesmas"):
            L.append(f"\nNas {ct.get('mesmas_contratacoes_nas_tres')} contratações com as três medidas: "
                     + " · ".join(f"{k} {v}" for k, v in ct["diferenca_nas_mesmas"].items()))
        es, aj = ct.get("estratificada") or {}, ct.get("ajustada") or {}
        L += ["", f"- dentro de grupos parecidos ({es.get('grupos')}): {es.get('diferenca_pontos')} pontos "
                  f"{es.get('diferenca_ic95') or ''} · {es.get('contratacoes_em_grupos_comparaveis')} de {es.get('n')} "
                  "contratações em grupos comparáveis",
              f"- ajustada ({aj.get('modelo')}): {aj.get('efeito_medio_pontos')} pontos {aj.get('efeito_ic95') or ''}",
              f"- {ct.get('sorteios')} sorteios; a ponta de baixo pode andar, só pelo sorteio, em "
              f"{es.get('ponta_ic95_erro_do_sorteio')} (grupos) e {aj.get('ponta_ic95_erro_do_sorteio')} (ajustada)"]
    if rt.get("conclusao"):
        L += ["", f"**Conclusão:** {rt['conclusao']}"]
    if (c or {}).get("corte"):
        L += ["", f"Corte: {c['corte']}."]
    sc = (c or {}).get("sensibilidade_do_corte") or {}
    if sc:
        L += ["", "#### Sensibilidade do corte (trimestral × data exata, mesmas transferências)", "",
              f"Datas sorteadas: {sc.get('datas')} · transferências nas duas versões: {sc.get('n', 0)} "
              f"(com titular medido nas duas: {sc.get('com_titular_nos_dois', 0)}; só no trimestral "
              f"{sc.get('so_no_trimestral', 0)}, só no exato {sc.get('so_no_exato', 0)})", "",
              f"- decisão passa/barrado igual: {sc.get('decisao_igual_pct')}% · passa trimestral {sc.get('passa_trimestral')}"
              f" × exato {sc.get('passa_exato')}",
              f"- titular do clube novo mudou (outro jogador): {sc.get('titular_mudou_pct')}% · minutos do titular "
              f"mudaram: {sc.get('minutos_do_titular_mudaram_pct')}%",
              f"- nota do contratado (diferença absoluta): mediana {sc.get('nota_contratado_dif_mediana')}, "
              f"90% até {sc.get('nota_contratado_dif_p90')}",
              f"- no corte exato, virou jogador: passa {sc.get('exato_virou_jogador_passa_pct')}% × barrado "
              f"{sc.get('exato_virou_jogador_barrado_pct')}%",
              f"- status: {sc.get('status')}"]
        if sc.get("n_discordancias"):
            L += ["", f"Discordâncias: {sc['n_discordancias']} · por motivo {sc.get('por_motivo')} · por direção "
                      f"{sc.get('por_direcao')} · folga mediana ao titular (corte exato) {sc.get('folga_mediana_ao_titular')}"
                      f" pontos · {sc.get('leitura_concentracao')}", "",
                  "| jogador | data | de → para | função | competição | motivo | direção | folga tri → exato | "
                  "virou jogador |", "|---|---|---|---|---|---|---|---|---|"]
            for c in sc.get("discordancias") or []:
                L.append(f"| {c['jogador']} | {c['data']} | {c['de']} → {c['para']} | {c['funcao']} | {c['competicao']} | "
                         f"{c['motivo']} | {c['direcao']} | {c['folga_trimestral']} → {c['folga_exato']} | "
                         f"{'sim' if c['virou_jogador'] else 'não'} |")
            for c in sc.get("concentracao") or []:
                L.append(f"\n- concentração: {c['grupo']} — {c['casos']} de {c['n']} ({c['taxa']}%)")
    return L


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Backtest fora da amostra das notas do laboratório")
    ap.add_argument("--cortes", default="", help="datas de corte AAAA-MM-DD separadas por vírgula (padrão: automático)")
    ap.add_argument("--janela", type=int, default=LOOKBACK_DAYS)
    ap.add_argument("--horizonte", type=int, default=HORIZON_DAYS)
    ap.add_argument("--min-antes", type=int, default=MIN_MIN_BEFORE)
    ap.add_argument("--min-depois", type=int, default=MIN_MIN_AFTER)
    ap.add_argument("--bootstrap", type=int, default=N_BOOT)
    ap.add_argument("--bootstrap-regua", type=int, default=RULE_BOOT,
                    help="sorteios dos intervalos da régua (decidem a conclusão); padrão 5.000")
    ap.add_argument("--semente", type=int, default=SEED)
    ap.add_argument("--corte-exato", type=int, default=0,
                    help="mede trimestral × corte exato em N datas sorteadas de transferências (≈ 20 s por data)")
    ap.add_argument("--resumo-md", default="", help="grava o resumo agregado (markdown) neste arquivo (acrescenta)")
    ap.add_argument("--saida", default=str(OUT_PATH))
    ap.add_argument("--drift", nargs=2, metavar=("ANTIGA", "NOVA"), help="compara duas fotografias do Scout (.pkl)")
    ap.add_argument("--coluna", default="overall")
    a = ap.parse_args(argv)
    if a.drift:
        frames = []
        for f in a.drift:
            obj = pd.read_pickle(f)
            frames.append(obj.get("universe") if isinstance(obj, dict) else obj)
        print(json.dumps(distribution_drift(frames[0][a.coluna], frames[1][a.coluna]), ensure_ascii=False, indent=1))
        return 0
    from src.data_hub.db import DataHubDB

    t0 = time.time()
    say = lambda m: print(f"  [{time.time() - t0:6.0f} s] {m}", flush=True)
    cuts = [_iso(c.strip()) for c in a.cortes.split(",") if c.strip()]
    rep = run(DataHubDB(), cuts or None, config(a.janela, a.horizonte, a.min_antes, a.min_depois),
              n_boot=a.bootstrap, seed=a.semente, say=say, exact_dates=a.corte_exato, rule_boot=a.bootstrap_regua)
    p = save(rep, Path(a.saida))
    md = summary_md(rep)
    print(md)
    if a.resumo_md:
        with open(a.resumo_md, "a", encoding="utf-8") as fh:
            fh.write(md + "\n")
    print(f"\nRelatório: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
