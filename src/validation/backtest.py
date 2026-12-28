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
GATE_BOOT = 2000             # sorteios das portas dos motores (≈ 200 testes por alvo, corrigidos por Holm)
RULE_BOOT = 5000             # sorteios dos intervalos da RÉGUA (decidem a conclusão): com 300 a ponta mudava de sinal
SEED = 29
NEW_CLUB_MIN_RATED = 450     # minutos no clube novo para medir a nota lá
SUCCESS_MIN = 900            # "virou jogador do clube novo" = 900+ min no horizonte
MAX_CASES_PUBLIC = 12        # casos com nome no resumo público (sem valor, taxa nem contrato)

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


def _boot_weights(clusters: np.ndarray, n_boot: int, seed: int, chunk: int = 200):
    """As MESMAS reamostras de `_boot_indices` (mesma semente), como peso: quantas vezes cada jogador saiu em cada
    sorteio. Entrega (pesos chunk × jogadores, jogador de cada linha) — somas ponderadas em vez de 5.000 cópias."""
    rng = np.random.default_rng(seed)
    uniq, inv = np.unique(clusters, return_inverse=True)
    k = len(uniq)
    for i in range(0, int(n_boot), chunk):
        yield np.stack([np.bincount(rng.integers(0, k, k), minlength=k) for _ in range(min(chunk, int(n_boot) - i))]
                       ).astype(float), inv


def _boot_sums(clusters: np.ndarray, X: np.ndarray, n_boot: int, seed: int) -> np.ndarray:
    """Soma de cada coluna de `X` em cada sorteio (n_boot × colunas)."""
    out, G = [], None
    for W, inv in _boot_weights(clusters, n_boot, seed):
        if G is None:
            G = np.zeros((W.shape[1], X.shape[1]))
            np.add.at(G, inv, X)
        out.append(W @ G)
    return np.concatenate(out) if out else np.zeros((0, X.shape[1]))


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


def games_needed(min_minutes: float) -> int:
    """Jogos medidos que o clube precisa ter para alguém poder chegar a `min_minutes` (900 min = 10 jogos)."""
    return max(1, int(np.ceil(float(min_minutes) / 90)))


def coverage_after(games: pd.DataFrame, last_team: pd.Series, start: str, end: str) -> pd.Series:
    """Para cada jogador (índice de `last_team`): jogos COM NÚMEROS POR JOGADOR do clube dele em [start, end) — o clube
    em que jogou no período ou, se não jogou, o último antes. 3ª conferência do PR #52: antes bastava o clube ter um
    jogo com PLACAR na base; sem números por jogador ninguém sabe se ele jogou, e a lacuna virava 0 minuto."""
    from src.validation.market_history import ClubIndex

    w = _window(games, start, end)
    if w is None or w.empty:
        return pd.Series(0, index=last_team.index)
    idx = ClubIndex.from_games(w)
    n = {t: idx.count(t, start, end) for t in pd.unique(pd.concat([w["team_name"], last_team]).dropna().astype(str))}
    x = w[["core", "team_name"]].drop_duplicates()
    best = x["team_name"].astype(str).map(n).groupby(x["core"]).max()
    out = pd.Series(last_team.index.map(best), index=last_team.index, dtype=float)
    return out.fillna(last_team.astype(str).map(n)).fillna(0).astype(int)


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
    # auditoria r29: "não jogou = 0 min" só vale quando o time dele jogou e ele não. Time que some da base (liga fora da
    # cobertura, rebaixado para série não coberta) = minutos DESCONHECIDOS (NaN, contados), nunca zero.
    # 3ª conferência do PR #52: "o time jogou" = jogos COM números por jogador, e bastantes para os minutos exigidos
    # serem possíveis; com menos, nem o zero nem os poucos minutos dizem que ele não jogou.
    mins_after = pd.to_numeric(df["minutos_depois"], errors="coerce")
    cov = coverage_after(games, df.set_index("core")["ultimo_time"], cutoff, _shift(cutoff, cfg["horizonte"]))
    unknown = (cov.to_numpy() < games_needed(cfg["min_depois"])) & ~(mins_after >= cfg["min_depois"]).to_numpy()
    df["minutos_depois"] = mins_after.fillna(0.0).where(~unknown)                  # não jogou com o time medido = 0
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


def past_only(db, since: str, cutoff: str, cfg: Dict[str, Any], S: pd.DataFrame, rows: pd.DataFrame) -> Dict[str, Any]:
    """O nome único do clube e do atleta e o rótulo da temporada (`data_hub.same_match`) são decididos com a base INTEIRA, inclusive jogos de depois do
    corte. É identidade, não resultado, mas o tamanho disso tem de ser medido: o estado `S` refeito lendo só o que existia antes do corte.
    `rows`: as linhas do corte (`cutoff_rows`), com o que aconteceu depois."""
    games, matches = load_games(db, since, until=cutoff)
    a, b = S.set_index("core"), state_at(games, matches, cutoff, cfg["janela"]).set_index("core")
    both = a.index.intersection(b.index)
    cols = ("modelo", "nota_anterior", "minutos")
    x, y = ({c: pd.to_numeric(d.loc[both, c], errors="coerce").to_numpy(dtype=float) for c in cols} for d in (a, b))
    same = {c: np.isclose(x[c], y[c], rtol=0, atol=1e-9, equal_nan=True) for c in cols}
    gap = np.abs(x["modelo"] - y["modelo"])[~np.isnan(x["modelo"]) & ~np.isnan(y["modelo"])]
    t = pd.DataFrame({"x": pd.to_numeric(rows["modelo"], errors="coerce").to_numpy(), "y": rows["core"].map(b["modelo"]).to_numpy(dtype=float),
                      "z": pd.to_numeric(rows["nota"], errors="coerce").to_numpy()}).dropna()
    rho = (lambda c: _r(_spearman(t[c].to_numpy(), t["z"].to_numpy()))) if len(t) >= 3 else (lambda c: None)
    return {"corte": cutoff, "jogadores": len(both), "so_num_dos_dois": len(a) + len(b) - 2 * len(both), "iguais": {c: int(v.sum()) for c, v in same.items()},
            "maior_diferenca": _r(float(gap.max()) if len(gap) else 0.0, 2), "com_nota": int(len(gap)),
            "diferenca": {"nenhuma": int((gap <= 1e-9).sum()), "ate_1": int(((gap > 1e-9) & (gap <= 1)).sum()),
                          "de_1_a_5": int(((gap > 1) & (gap <= 5)).sum()), "acima_de_5": int((gap > 5).sum())},
            "rho_nota": {"base_inteira": rho("x"), "so_o_passado": rho("y"), "n": len(t)}}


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


def transfers_from_tm(transfers: Optional[pd.DataFrame], until: Optional[str] = None) -> pd.DataFrame:
    """Contratações do cadastro (sem volta de empréstimo, base, movimento interno) — ver `market_history.signings`."""
    from src.validation.market_history import signings

    return signings(transfers, until)[0]


def _quarter_start(d: str) -> str:
    ts = pd.Timestamp(d)
    return date(ts.year, 3 * ((ts.month - 1) // 3) + 1, 1).isoformat()


# Revisão do PR #52 (P1-2): o estado era reconstruído no INÍCIO DO TRIMESTRE da transferência (data < q), não na data
# da transferência. Não vaza futuro, mas joga fora o que aconteceu entre q e a transferência. "exato" corta em data < t;
# custa uma reconstrução por data (≈ 20 s cada na base real), por isso o relatório completo usa o trimestre e mede a
# diferença numa amostra de datas com corte exato (`cut_sensitivity`).
CUT_MODE = "trimestre"
CUT_LABEL = {"trimestre": "estado reconstruído no início do trimestre da transferência (jogos com data < 1º dia do "
                          "trimestre; defasagem de até 3 meses)",
             "exato": "estado reconstruído na data da transferência (jogos com data < data da transferência)"}


def cut_for(t: str, mode: str = CUT_MODE) -> str:
    if mode == "exato":
        return str(t)[:10]
    if mode == "trimestre":
        return _quarter_start(t)
    raise ValueError(f"corte desconhecido: {mode}")


EXCLUSIONS = ("antes_da_base", "censurado", "sem_jogos_antes", "homonimos", "alvo_ambiguo_depois",
              "identidade_nao_confirmada", "sem_cobertura", "sem_estado_antes")
_SHARED: Dict[str, Any] = {}          # o que os processos filhos herdam prontos (fork): jogos, partidas, contratações
JOB_TIMEOUT_S = 600                   # nenhum corte leva 10 min; sem resposta até lá, o resto é feito em sequência


def _measured(games: pd.DataFrame, cfg: Dict[str, Any], T: pd.DataFrame, span: Dict[str, Any],
              only_dates: Optional[set] = None) -> tuple:
    """O que NÃO depende do corte escolhido: cada contratação medível, o que aconteceu DEPOIS no clube novo e a conta
    das que ficam fora, pelo primeiro motivo."""
    from src.validation.market_history import ClubIndex

    excl = {k: 0 for k in EXCLUSIONS}
    lo, hi = _shift(str(span["inicio"]), cfg["janela"]), _shift(str(span["fim"]), 1 - cfg["horizonte"])
    slim = games[["core", "day", "team_name", "minutes", "rating"]].reset_index(drop=True)
    where, clubs = slim.groupby("core").indices, ClubIndex.from_games(slim)
    need, rows = games_needed(SUCCESS_MIN), []
    has_ids = "tid" in T.columns
    for tr in T.itertuples(index=False):
        t = str(tr.data)[:10]
        if only_dates is not None and t not in only_dates:
            continue
        if t < lo or t > hi:
            excl["antes_da_base" if t < lo else "censurado"] += 1
            continue
        g = slim.iloc[where[tr.core]] if tr.core in where else slim.iloc[0:0]
        end = _shift(t, cfg["horizonte"])
        before, after = _window(g, _shift(t, -cfg["janela"]), t), _window(g, t, end)
        if before.empty:
            excl["sem_jogos_antes"] += 1
            continue
        # auditoria r29: homônimo decidido pela janela ANTES da transferência; ambíguo só depois = alvo não medível
        if before["team_name"].nunique() > 1 and tr.core in ambiguous_cores(before):
            excl["homonimos"] += 1
            continue
        if after["team_name"].nunique() > 1 and tr.core in ambiguous_cores(after):
            excl["alvo_ambiguo_depois"] += 1
            continue
        known = [c for c in (getattr(tr, "clubes_antes", None) or (tr.de_clube,)) if c]
        if known and not any(club_like(x, c) for x in before["team_name"].unique() for c in known):
            excl["identidade_nao_confirmada"] += 1
            continue
        measured = clubs.count(tr.para_clube, t, end)
        if measured < need:                               # clube novo sem números por jogador bastantes: lacuna, não 0
            excl["sem_cobertura"] += 1
            continue
        after = after[after["team_name"].map(lambda x: club_like(x, tr.para_clube)).astype(bool)]
        mins = float(after["minutes"].sum()) if not after.empty else 0.0
        rated = after[(after["minutes"] >= 20) & after["rating"].notna()]
        nxt = getattr(tr, "proxima", None)
        rows.append({"core": tr.core, "jogador": tr.player_name, "data": t, "de": tr.de_clube, "para": tr.para_clube,
                     "tid": str(tr.tid) if has_ids else "", "minutos_novo": mins,
                     "nota_novo": float(rated["rating"].mean()) if (mins >= NEW_CLUB_MIN_RATED and
                                                                    len(rated) >= MIN_RATED_GAMES) else np.nan,
                     "sucesso": mins >= SUCCESS_MIN, "jogos_medidos_do_clube": measured,
                     "saiu_antes_do_fim": bool(nxt) and str(nxt)[:10] < end})
    return pd.DataFrame(rows), excl


def _prior_columns(q: str, part: pd.DataFrame, cache: Dict[Any, pd.DataFrame], market: Any) -> pd.DataFrame:
    """O que se sabia no corte `q` (só jogos e valores com data < q) para cada contratação de `part`."""
    st, memo, rows = cache[q].set_index("core"), {}, []
    for tr in part.itertuples():
        if tr.core not in st.index:
            continue
        s = st.loc[tr.core]
        tit = _starter_before(cache, q, tr.para, s["family"], tr.core, memo)
        val = market.value(q, tr.core, tr.tid) if market is not None else None
        tval = market.value(q, tit.get("core")) if market is not None and tit else None
        rows.append({"_i": tr.Index, "modelo": s["modelo"], "nota_anterior": s["nota_anterior"], "minutos": s["minutos"],
                     "valor": np.log1p(val) if val else np.nan, "familia": s["family"], "competicao": s.get("comp"),
                     "idade": market.age(tr.data, tr.core, tr.tid) if market is not None else None,
                     "titular": tit.get("core"), "titular_modelo": tit.get("modelo"),
                     "titular_minutos": tit.get("minutos"), "titular_minutos_total": tit.get("minutos_total"),
                     "titular_nota_anterior": tit.get("nota_anterior"),
                     "titular_valor": np.log1p(tval) if tval else np.nan,
                     "titular_idade": market.age(tr.data, tit.get("core")) if market is not None and tit else None,
                     "melhor_modelo": tit.get("melhor"), "segundo_modelo": tit.get("segundo"),
                     "opcoes_no_clube": tit.get("opcoes", 0), "corte_usado": q})
    return pd.DataFrame(rows)


def _state_pair(games: pd.DataFrame, matches: pd.DataFrame, q: str, cfg: Dict[str, Any]) -> Dict[Any, pd.DataFrame]:
    return {q: state_at(games, matches, q, cfg["janela"]), ("clube", q): club_minutes_at(games, q, cfg["janela"])}


def _prior_job(q: str) -> pd.DataFrame:
    """Um corte num processo filho: o estado é montado, usado e jogado fora (365 estados não cabem na memória)."""
    x = _SHARED
    return _prior_columns(q, x["partes"][q], _state_pair(x["games"], x["matches"], q, x["cfg"]), x["market"])


def _prior_for(games: pd.DataFrame, matches: pd.DataFrame, cfg: Dict[str, Any], M: pd.DataFrame, market: Any,
               cache: Dict[Any, pd.DataFrame], mode: str, workers: int = 1,
               say: Callable[[str], None] = lambda m: None) -> pd.DataFrame:
    import multiprocessing as mp

    parts = {q: p for q, p in M.groupby(M["data"].map(lambda t: cut_for(t, mode)))}
    out, todo = [], []
    for q, p in parts.items():
        if q in cache:
            if ("clube", q) not in cache:
                cache[("clube", q)] = club_minutes_at(games, q, cfg["janela"])
            out.append(_prior_columns(q, p, cache, market))
        elif mode == "trimestre":                          # poucos cortes: guardados para os próximos usos
            cache.update(_state_pair(games, matches, q, cfg))
            out.append(_prior_columns(q, p, cache, market))
        else:
            todo.append(q)
    if todo:
        _SHARED.update(games=games, matches=matches, cfg=cfg, market=market, partes=parts)
        try:
            done = 0
            if workers > 1 and len(todo) > 2 and "fork" in mp.get_all_start_methods():
                with mp.get_context("fork").Pool(min(workers, len(todo)), maxtasksperchild=25) as pool:
                    jobs = pool.imap(_prior_job, todo, chunksize=1)
                    try:
                        for done in range(1, len(todo) + 1):
                            out.append(jobs.next(timeout=JOB_TIMEOUT_S))
                            if done % 50 == 0:
                                say(f"  {done} de {len(todo)} datas")
                    except mp.TimeoutError:                # processo filho travado: não perde a medição, segue em um só
                        done -= 1
                        say(f"  processos paralelos sem resposta; {len(todo) - done} datas em sequência")
            out += [_prior_job(q) for q in todo[done:]]
        finally:
            _SHARED.clear()
    got = [d for d in out if len(d)]
    return pd.concat(got, ignore_index=True).set_index("_i") if got else pd.DataFrame()


def _transfer_rows(games: pd.DataFrame, matches: pd.DataFrame, cfg: Dict[str, Any], T: pd.DataFrame,
                   market: Any, state_cache: Optional[Dict[Any, pd.DataFrame]], span: Optional[Dict],
                   mode: str = CUT_MODE, only_dates: Optional[set] = None, workers: int = 1,
                   measured: Optional[tuple] = None, say: Callable[[str], None] = lambda m: None):
    """Uma linha por transferência medível; `excl` conta as exclusões por motivo. O estado (nota, titular, valor) vem só
    do que existia com data < `cut_for(t, mode)` ≤ t. `market` = valor e idade da época (`market_history.Market`)."""
    span = span or {"inicio": games["day"].min(), "fim": games["day"].max()}
    M, excl = measured if measured is not None else _measured(games, cfg, T, span, only_dates)
    excl = dict(excl)
    if M.empty:
        return M, excl
    P = _prior_for(games, matches, cfg, M, market, state_cache if state_cache is not None else {}, mode, workers, say)
    D = M.join(P, how="inner").reset_index(drop=True) if len(P) else M.iloc[0:0]
    excl["sem_estado_antes"] = int(len(M) - len(D))
    return D, excl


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
    jump = lambda c: -abs((c["folga_exato"] or 0) - (c["folga_trimestral"] or 0))
    cases.sort(key=lambda c: (jump(c), str(c["jogador"]), str(c["data"])))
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
                    market: Any = None, state_cache: Optional[Dict] = None, span: Optional[Dict] = None,
                    n_dates: int = 20, seed: int = SEED, dates: Optional[Sequence[str]] = None,
                    workers: int = 1) -> Dict[str, Any]:
    """As MESMAS transferências com corte trimestral × corte exato, numa amostra sorteada de datas (semente fixa)."""
    cand = sorted({str(d)[:10] for d in T["data"]}) if T is not None and not T.empty else []
    if dates is None:
        rng = np.random.default_rng(seed)
        dates = sorted(rng.choice(cand, size=min(n_dates, len(cand)), replace=False).tolist()) if cand else []
    only = set(dates)
    cache = state_cache if state_cache is not None else {}
    Q, _ = _transfer_rows(games, matches, cfg, T, market, cache, span, mode="trimestre", only_dates=only)
    X, _ = _transfer_rows(games, matches, cfg, T, market, cache, span, mode="exato", only_dates=only, workers=workers)
    return compare_cuts(Q, X, len(dates))


def compare_cuts(Q: pd.DataFrame, X: pd.DataFrame, n_dates: int) -> Dict[str, Any]:
    """Quantas contratações mudam de passa/barrado, quantas trocam de titular, quanto muda a nota do contratado e se o
    RESULTADO da régua muda — trimestral (`Q`) × exato (`X`)."""
    out: Dict[str, Any] = {"datas": int(n_dates), "regra": "mesma transferência, corte no início do trimestre × na data"}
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
    out["titular_so_no_trimestral"] = int((M["titular_modelo_tri"].notna() & M["titular_modelo_exa"].isna()).sum())
    out["titular_so_no_exato"] = int((M["titular_modelo_tri"].isna() & M["titular_modelo_exa"].notna()).sum())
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
    suc = both["sucesso_exa"].astype(bool).to_numpy()
    out["virou_jogador_passa_x_barrado"] = {
        lab: [_r(100 * float(suc[ok].mean()), 1) if ok.any() else None,
              _r(100 * float(suc[~ok].mean()), 1) if (~ok).any() else None]
        for lab, ok in (("trimestral", pt.to_numpy()), ("exato", px.to_numpy()))}
    out["diferenca_pontos"] = {lab: _r(_sep(ok, suc), 1) for lab, ok in (("trimestral", pt.to_numpy()),
                                                                         ("exato", px.to_numpy()))}
    out.update(discordance_detail(both, pt, px))
    out["status"] = ("inconclusivo (amostra pequena)" if len(both) < MIN_N else
                     "o corte trimestral quase não muda a decisão (≥ 90% iguais)" if out["decisao_igual_pct"] >= 90 else
                     "o corte trimestral MUDA decisões (< 90% iguais) — usar o corte exato")
    return out


def transfers_backtest(games: pd.DataFrame, matches: pd.DataFrame, cfg: Dict[str, Any],
                       transfers: Optional[pd.DataFrame] = None, market: Any = None,
                       state_cache: Optional[Dict[str, pd.DataFrame]] = None, span: Optional[Dict] = None,
                       n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N,
                       rule_boot: Optional[int] = None, mode: str = CUT_MODE, workers: int = 1,
                       keep: Optional[Dict[str, Any]] = None,
                       say: Callable[[str], None] = lambda m: None) -> Dict[str, Any]:
    """Cada transferência: informação ANTES (estado no corte, que é ≤ a data — nada depois dela) × desempenho DEPOIS no
    clube novo. Exclusões só por impossibilidade de medir, contadas por motivo. `keep` recebe as linhas (`D`) e o que
    foi medido, para outras análises nas mesmas contratações."""
    from src.validation.market_history import signings

    span = span or {"inicio": games["day"].min(), "fim": games["day"].max()}
    tm, conta = signings(transfers, str(span["fim"]))
    T = tm if not tm.empty else detect_transfers(games, horizon=cfg["horizonte"])
    fonte = "Transfermarkt (tm_transferencias)" if not tm.empty else "jogos (mudança de clube nas escalações)"
    regra = ("inclui quem jogou pouco ou nada no clube novo (minutos baixos = resultado). Fora só: sem um ano de jogos "
             "antes (antes da base) ou depois (censurado), jogador sem jogos medidos antes, nome com dois clubes ao mesmo "
             f"tempo (homônimo), identidade não confirmada por clube e clube novo com menos de {games_needed(SUCCESS_MIN)} "
             "jogos com números por jogador no ano seguinte (sem cobertura: ninguém sabe se ele jogou).")
    if tm.empty:
        # auditoria r29: pelos jogos, só aparece quem ENTROU EM CAMPO no clube novo — ninguém tem 0 min; a frase
        # "inclui quem não jogou" seria falsa aqui e a % que "virou jogador" fica inflada.
        regra = ("VIÉS DE SOBREVIVÊNCIA: transferências detectadas pelos jogos só incluem quem entrou em campo pelo "
                 "clube novo (ninguém com 0 min); a % que 'virou jogador' é um teto, não a taxa real. " + regra.split(
                     ". ", 1)[1])
    res: Dict[str, Any] = {"fonte": fonte, "regra": regra, "cadastro": conta}
    if T.empty:
        res.update(n=0, status="inconclusivo (nenhuma transferência encontrada)")
        return res
    measured = _measured(games, cfg, T, span)
    say(f"{len(measured[0])} contratações medíveis de {len(T)}; estado antes de cada uma (corte: {mode})…")
    D, excl = _transfer_rows(games, matches, cfg, T, market, state_cache, span, mode=mode, workers=workers,
                             measured=measured, say=say)
    if keep is not None:
        keep.update(D=D, T=T, medidas=measured)
    res["corte"] = CUT_LABEL[mode]
    res.update(candidatas=int(len(T)), exclusoes=excl, n=int(len(D)))
    if D.empty:
        res["status"] = "inconclusivo (nenhuma transferência medível)"
        return res
    cl = D["core"].astype(str).tolist()
    res["resultado"] = {"pct_viraram_jogador_900min": _r(100 * D["sucesso"].mean(), 1),
                        "pct_zero_minuto": _r(100 * (D["minutos_novo"] == 0).mean(), 1),
                        "mediana_minutos_novo": _r(D["minutos_novo"].median(), 0),
                        "mediana_jogos_medidos_do_clube_novo": _r(D["jogos_medidos_do_clube"].median(), 0),
                        "pct_saiu_de_novo_em_um_ano": _r(100 * D["saiu_antes_do_fim"].mean(), 1)
                        if not tm.empty else None,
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
    res["regra_do_titular"] = starter_rule(D, rule_boot or n_boot, seed, min_n, so_quem_jogou=tm.empty)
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
    `melhor`/`segundo`: as duas maiores notas entre os `opcoes` do clube com os mesmos minutos mínimos na função — é com
    elas, e não com quem mais joga, que os motores do Scout comparam (`gates.py`).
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
    by = st.set_index("core")
    me = by.loc[top["core"]]
    rated = sorted(pd.to_numeric(by.loc[rows["core"], "modelo"], errors="coerce").dropna().astype(float), reverse=True)
    num = lambda v: (lambda x: None if pd.isna(x) else float(x))(pd.to_numeric(pd.Series([v]), errors="coerce").iloc[0])
    return {"core": str(top["core"]), "modelo": num(me.get("modelo")), "minutos": float(top["minutos_clube"]),
            "minutos_total": num(me.get("minutos")), "nota_anterior": num(me.get("nota_anterior")),
            "melhor": rated[0] if rated else None, "segundo": rated[1] if rated[1:] else None, "opcoes": len(rated)}


def starter_rule(D: pd.DataFrame, n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N,
                 margins: Sequence[float] = (0.0, -2.0, -3.0), so_quem_jogou: bool = True) -> Dict[str, Any]:
    """A regra central do núcleo canônico ("só entra quem é melhor que o titular da posição"), aplicada a contratações
    REAIS com o que se sabia antes delas: "passaria" = nota do laboratório antes ≥ nota do titular do clube novo
    (+ margem, em pontos DESTA nota; as folgas do Top 5 e do Recrutamento são em pontos de overall, outra escala, e comparam
    com o mais bem avaliado, não com quem mais jogou: `gates.py`). Resultado depois: virou jogador (≥ 900 min no horizonte),
    minutos e nota no clube novo. `so_quem_jogou`: as contratações vieram dos jogos (só quem entrou em campo).
    Limites: a nota oficial do Scout não é reconstruível no passado (usa a nota por desempenho); a exceção do jovem de
    potencial não entra (o potencial da época não existe na base); quem o clube novo não tinha medido fica fora."""
    out: Dict[str, Any] = {"regra": "passa = nota do laboratório antes da transferência ≥ nota do titular do clube novo "
                                    f"na mesma função (quem mais jogou nela antes, ≥ {STARTER_MIN} min)",
                           "limites": "nota por desempenho (a oficial não é reconstruível no passado); sem a exceção "
                                      "do jovem de potencial; só contratações com titular medido no clube novo",
                           "so_quem_jogou": bool(so_quem_jogou)}
    if D is None or D.empty or "titular_modelo" not in D:
        out.update(n=0, status="inconclusivo (sem contratações)")
        return out
    E = D.dropna(subset=["modelo", "titular_modelo"]).copy()
    out["sem_titular_medido"] = int(len(D) - len(E))
    out["n"] = int(len(E))
    if len(E) < 2:
        out["status"] = "inconclusivo (amostra pequena)"
        return out
    suc, who = E["sucesso"].astype(bool).to_numpy(), E["core"].astype(str).to_numpy()
    oks = {mg: (E["modelo"] >= E["titular_modelo"] + mg).to_numpy() for mg in margins}
    draws = _sep_draws(oks, suc, who, n_boot, seed)
    res = {}
    for mg, ok in oks.items():
        a, b = suc[ok], suc[~ok]
        row = {"passa": int(ok.sum()), "barrado": int((~ok).sum()),
               "pct_virou_jogador_passa": _r(100 * a.mean(), 1) if len(a) else None,
               "pct_virou_jogador_barrado": _r(100 * b.mean(), 1) if len(b) else None,
               "mediana_min_passa": _r(float(np.median(E.loc[ok, "minutos_novo"])), 0) if len(a) else None,
               "mediana_min_barrado": _r(float(np.median(E.loc[~ok, "minutos_novo"])), 0) if len(b) else None}
        na, nb = E.loc[ok, "nota_novo"].dropna(), E.loc[~ok, "nota_novo"].dropna()
        row["nota_clube_novo_passa"] = _r(float(na.mean()), 2) if len(na) else None
        row["nota_clube_novo_barrado"] = _r(float(nb.mean()), 2) if len(nb) else None
        lo, hi = _ci(draws[mg]) if len(a) >= 5 and len(b) >= 5 else (None, None)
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
# medem, nas MESMAS contratações, (a) réguas simples que já se sabiam antes (minutos, nota externa, valor de mercado) e
# (b) a diferença dentro de grupos parecidos e ajustada por regressão — com a idade da época quando o cadastro a traz.
ASSOC_POS = "associação retrospectiva: quem passa virou jogador mais vezes (IC acima de 0)"
BASELINES = {"regua_do_nucleo": ("modelo", "titular_modelo", "nota do laboratório ≥ a do titular (a régua)"),
             "regua_por_minutos": ("minutos", "titular_minutos_total", "minutos antes ≥ os do titular (só minutos)"),
             "regua_por_nota_externa": ("nota_anterior", "titular_nota_anterior",
                                        "nota FotMob/ESPN antes ≥ a do titular (nota externa)"),
             "regua_por_valor": ("valor", "titular_valor", "valor de mercado antes ≥ o do titular (só valor)")}


def _sep(ok: np.ndarray, suc: np.ndarray) -> Optional[float]:
    if ok.any() and (~ok).any():
        return 100 * (suc[ok].mean() - suc[~ok].mean())
    return None


def _sep_draws(oks: Dict[Any, np.ndarray], suc: np.ndarray, clusters: np.ndarray, n_boot: int, seed: int
               ) -> Dict[Any, np.ndarray]:
    """`_sep` de cada régua em cada sorteio, todas nas MESMAS reamostras (a diferença entre réguas é pareada).
    Sorteio sem um dos lados = NaN."""
    y = np.asarray(suc, dtype=float)
    X = np.column_stack([c for ok in oks.values() for c in (ok, ok * y, ~ok, ~ok * y)]).astype(float)
    S = _boot_sums(np.asarray(clusters), X, n_boot, seed)
    with np.errstate(invalid="ignore", divide="ignore"):
        return {k: 100 * (S[:, 4 * i + 1] / S[:, 4 * i] - S[:, 4 * i + 3] / S[:, 4 * i + 2]) for i, k in enumerate(oks)}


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


def _stratified_draws(ok: np.ndarray, suc: np.ndarray, strata: np.ndarray, clusters: np.ndarray, n_boot: int, seed: int,
                      min_cell: int = 3) -> np.ndarray:
    """`_stratified_diff` em cada sorteio (as mesmas reamostras de `_boot_indices`)."""
    y, k = np.asarray(suc, dtype=float), int(strata.max()) + 1
    cell = np.zeros((len(y), k))
    cell[np.arange(len(y)), strata] = 1.0
    X = np.hstack([cell * ok[:, None], cell * (ok * y)[:, None], cell * ~ok[:, None], cell * (~ok * y)[:, None]])
    S = _boot_sums(np.asarray(clusters), X, n_boot, seed)
    na, sa, nb, sb = (S[:, i * k:(i + 1) * k] for i in range(4))
    use = (na >= min_cell) & (nb >= min_cell)
    with np.errstate(invalid="ignore", divide="ignore"):
        w = np.where(use, na * nb / (na + nb), 0.0)
        d = np.where(use, sa / na - sb / nb, 0.0)
        return 100 * (w * d).sum(axis=1) / w.sum(axis=1)


def _logit_fit(Xb: np.ndarray, y: np.ndarray, w: Optional[np.ndarray] = None, beta: Optional[np.ndarray] = None,
               iters: int = 50, ridge: float = 1e-3) -> Optional[np.ndarray]:
    """Regressão logística por IRLS (ridge pequeno). `w` = quantas vezes cada linha entrou no sorteio; `beta` = ponto de
    partida (o ótimo é um só; partir da solução da amostra inteira só poupa passos)."""
    k = Xb.shape[1]
    w = np.ones(len(y)) if w is None else w
    b = np.zeros(k) if beta is None else beta.copy()
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(Xb @ b, -30, 30)))
        H = Xb.T @ (Xb * (w * p * (1 - p) + 1e-9)[:, None]) + ridge * np.eye(k)
        step = np.linalg.solve(H, Xb.T @ (w * (y - p)) - ridge * b)
        b += step
        if np.max(np.abs(step)) < 1e-8:
            break
    return b if np.all(np.isfinite(b)) else None


def _logit_shift(Xb: np.ndarray, b: Optional[np.ndarray], j: int, w: Optional[np.ndarray] = None) -> Optional[float]:
    """Efeito médio (pontos percentuais) de ligar a coluna `j` (0→1)."""
    if b is None:
        return None
    base = Xb @ b - Xb[:, j] * b[j]
    f = lambda z: 1 / (1 + np.exp(-np.clip(z, -30, 30)))
    d = f(base + b[j]) - f(base)
    return float(100 * (d.mean() if w is None else (w * d).sum() / w.sum()))


def _logit_effect(X: np.ndarray, y: np.ndarray, j: int = 0, iters: int = 50, ridge: float = 1e-3) -> Optional[float]:
    """Regressão logística e EFEITO MÉDIO de ligar a coluna j (0→1) em pontos percentuais."""
    Xb = np.column_stack([np.ones(len(X)), X])
    return _logit_shift(Xb, _logit_fit(Xb, y, iters=iters, ridge=ridge), j + 1)


def _logit_draws(X: np.ndarray, y: np.ndarray, clusters: np.ndarray, n_boot: int, seed: int, j: int = 0) -> List[float]:
    Xb = np.column_stack([np.ones(len(X)), X])
    start = _logit_fit(Xb, y)
    out = []
    for W, inv in _boot_weights(np.asarray(clusters), n_boot, seed):
        for row in W:
            w = row[inv]
            v = _logit_shift(Xb, _logit_fit(Xb, y, w, start, iters=25), j + 1, w)
            if v is not None:
                out.append(v)
    return out


def _z(x: pd.Series) -> np.ndarray:
    v = pd.to_numeric(x, errors="coerce")
    return ((v - v.mean()) / (v.std() or 1)).fillna(0).to_numpy(float)


def _design(E: pd.DataFrame, ok: np.ndarray, value: bool = False) -> tuple:
    """Colunas do ajuste e o nome delas. A idade da época entra quando há (curva: linha + quadrado; quem não tem ganha
    uma marca, não uma idade inventada); o valor de mercado só na versão pedida."""
    cols = [ok.astype(float), np.log1p(pd.to_numeric(E["minutos"], errors="coerce").fillna(0).to_numpy(float)),
            _z(E["titular_modelo"])]
    names = ["passa", "log(minutos antes)", "nota do titular"]
    age = pd.to_numeric(E["idade"], errors="coerce") if "idade" in E else pd.Series(np.nan, index=E.index)
    if age.notna().sum() >= .5 * len(E):
        c = ((age - 26) / 5).fillna(0).to_numpy(float)
        cols += [c, c ** 2]
        names.append("idade")
        if age.isna().any():
            cols.append(age.isna().to_numpy(float))
    if value:
        cols += [_z(E["valor"]), _z(E["titular_valor"])]
        names.append("valor de mercado dele e do titular")
    fams = sorted(E["familia"].astype(str).unique())[1:] if "familia" in E else []
    cols += [(E["familia"].astype(str) == f).to_numpy(float) for f in fams]
    return np.column_stack(cols), " + ".join(names + ["função"])


def rule_controls(E: pd.DataFrame, n_boot: int = N_BOOT, seed: int = SEED, min_n: int = MIN_N) -> Dict[str, Any]:
    aged = int(pd.to_numeric(E["idade"], errors="coerce").notna().sum()) if E is not None and "idade" in E else 0
    out: Dict[str, Any] = {"nota": "associação retrospectiva, não efeito causal; " + (
        f"idade da época em {aged} de {len(E)}" if aged else "idade da época indisponível na base")}
    if E is None or len(E) < 2 or "sucesso" not in E:
        out["status"] = "inconclusivo (amostra pequena)"
        return out
    E = E.reset_index(drop=True).copy()
    for col in ("minutos", "familia"):
        if col not in E:
            E[col] = np.nan if col == "minutos" else ""
    suc = E["sucesso"].astype(bool).to_numpy()
    cl = E["core"].astype(str).to_numpy()
    enough = len(E) >= min_n
    has = {k: (E[a].notna() & E[b].notna()).to_numpy() if a in E and b in E else np.zeros(len(E), bool)
           for k, (a, b, _l) in BASELINES.items()}
    passes = {k: (pd.to_numeric(E[a], errors="coerce") >= pd.to_numeric(E[b], errors="coerce")).to_numpy()
              for k, (a, b, _l) in BASELINES.items() if has[k].any()}
    ic = lambda v: (lambda lo, hi: [_r(lo, 1), _r(hi, 1)] if lo is not None else None)(*_ci(v))
    # (a) réguas simples, cada uma onde existe dos dois lados
    reg = {}
    for key, (a, b, label) in BASELINES.items():
        use = has[key]
        if use.sum() < 2:
            reg[key] = {"regra": label, "n": int(use.sum()), "status": "indisponível"}
            continue
        ok, ss = passes[key][use], suc[use]
        gap = (pd.to_numeric(E[a], errors="coerce") - pd.to_numeric(E[b], errors="coerce")).to_numpy(float)[use]
        reg[key] = {"regra": label, "n": int(use.sum()), "passa": int(ok.sum()), "diferenca_pontos": _r(_sep(ok, ss), 1),
                    "diferenca_ic95": ic(_sep_draws({0: ok}, ss, cl[use], n_boot, seed)[0]) if use.sum() >= min_n else None,
                    "auc_da_diferenca_para_o_titular": _r(_auc(gap, ss))}
    out["reguas_simples"] = reg
    # (b) a comparação que decide: a régua MENOS cada régua simples, nas mesmas contratações e nos mesmos sorteios
    core, pairs = "regua_do_nucleo", {}
    for key in passes:
        use = has[key] & has[core]
        if key == core or use.sum() < 2:
            continue
        a, b, ss = passes[core][use], passes[key][use], suc[use]
        d = _sep_draws({"r": a, "s": b}, ss, cl[use], n_boot, seed) if use.sum() >= min_n else None
        sa, sb = _sep(a, ss), _sep(b, ss)
        pairs[key] = {"n": int(use.sum()), "regua": _r(sa, 1), "simples": _r(sb, 1),
                      "diferenca": _r(sa - sb, 1) if sa is not None and sb is not None else None,
                      "ic95": ic(d["r"] - d["s"]) if d else None, "decisao_igual_pct": _r(100 * float((a == b).mean()), 1)}
        c = pairs[key]["ic95"]
        pairs[key]["status"] = ("inconclusivo (amostra pequena)" if c is None else "a régua separa mais" if c[0] > 0 else
                                "a régua simples separa mais" if c[1] < 0 else "sem diferença demonstrada (IC inclui 0)")
    out["regua_menos_simples"] = pairs
    common = np.logical_and.reduce([has[k] for k in passes]) if passes else np.zeros(len(E), bool)
    out["mesmas_contratacoes"] = int(common.sum())
    if common.sum() >= 2:
        out["diferenca_nas_mesmas"] = {k: _r(_sep(v[common], suc[common]), 1) for k, v in passes.items()}
    # (c) dentro de grupos parecidos: posição × minutos antes × nível do clube novo (pela nota do titular de lá)
    ok = (E["modelo"] >= E["titular_modelo"]).to_numpy()
    strata = np.unique((E["familia"].astype(str) + "|" + _tercile(E["minutos"]) + "|" + _tercile(E["titular_modelo"])
                        ).to_numpy(dtype=object).astype(str), return_inverse=True)[1]
    d, used = _stratified_diff(ok, suc, strata)
    sd = _stratified_draws(ok, suc, strata, cl, n_boot, seed) if enough else []
    edge = lambda v: [_r(x, 2) for x in e] if (e := _ci_edge(v)) else None
    out["sorteios"] = int(n_boot) if enough else 0
    out["estratificada"] = {"grupos": "função × minutos antes (tercis) × nível do clube novo (tercis da nota do titular)",
                            "diferenca_pontos": _r(d, 1), "diferenca_ic95": ic(sd) if len(sd) else None,
                            "ponta_ic95_erro_do_sorteio": edge(sd),
                            "contratacoes_em_grupos_comparaveis": used, "n": int(len(E))}
    # (d) ajuste por regressão; e a versão que também controla o valor de mercado (o que o mercado já sabia)
    y = suc.astype(float)
    X, names = _design(E, ok)
    le = _logit_draws(X, y, cl, n_boot, seed) if enough else []
    out["ajustada"] = {"modelo": f"regressão logística: virou jogador ~ {names}", "n": int(len(E)), "com_idade": aged,
                       "efeito_medio_pontos": _r(_logit_effect(X, y), 1), "efeito_ic95": ic(le) if le else None,
                       "ponta_ic95_erro_do_sorteio": edge(le)}
    use = has["regua_por_valor"]
    if use.sum() >= max(min_n, 2):
        sub = E[use].reset_index(drop=True)
        X, names = _design(sub, ok[use], value=True)
        lv = _logit_draws(X, y[use], cl[use], n_boot, seed)
        out["ajustada_com_valor"] = {"modelo": f"regressão logística: virou jogador ~ {names}", "n": int(use.sum()),
                                     "efeito_medio_pontos": _r(_logit_effect(X, y[use]), 1), "efeito_ic95": ic(lv),
                                     "ponta_ic95_erro_do_sorteio": edge(lv)}
    return out


SIMPLE_PT = {"regua_por_minutos": "minutos", "regua_por_nota_externa": "nota externa", "regua_por_valor": "valor de mercado"}


def rule_conclusion(rt: Dict[str, Any]) -> str:
    """Frase final honesta, ligada às limitações: associação ≠ causa; exploratório quando o controle apaga o sinal ou
    quando a régua não mostra vantagem sobre uma régua simples nas mesmas contratações."""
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
    aged = (c.get("ajustada") or {}).get("com_idade")
    ctl = "função, minutos antes, nível do clube novo" + (", idade" if aged else "")
    pairs = c.get("regua_menos_simples") or {}
    if pairs:                                             # pareado, nas mesmas contratações: é esta a comparação que vale
        weak = {SIMPLE_PT.get(k, k): p for k, p in pairs.items() if not p.get("ic95") or p["ic95"][0] <= 0}
        txt = "; ".join(f"{k}: régua − simples = {p.get('diferenca')} {p.get('ic95') or ''}".strip() for k, p in weak.items())
    else:                                                 # relatório antigo: só as diferenças de cada uma
        reg = c.get("reguas_simples") or {}
        rn = (reg.get("regua_do_nucleo") or {}).get("diferenca_pontos")
        weak = {SIMPLE_PT.get(k, k): v for k, v in reg.items() if k != "regua_do_nucleo" and rn is not None
                and v.get("diferenca_pontos") is not None and v["diferenca_pontos"] >= rn}
        txt = ", ".join(weak)
    no_edge = f" Não mostrou vantagem sobre a comparação simples ({txt})." if weak else ""
    tail = " Limites: " + ("só quem entrou em campo no clube novo (viés de sobrevivência), " if rt.get("so_quem_jogou", True)
                           else "") + "nota por desempenho (não a oficial)" + ("." if aged else ", sem idade da época.")
    if edge:
        return base + f" Com controles ({ctl}) o sinal fica no limite do zero: a ponta do intervalo muda de sinal com " \
                      "outro sorteio, então não dá para dizer que resiste — exploratório." + no_edge + tail
    if not survives:
        return base + f" Com controles ({ctl}) o sinal NÃO se sustenta: exploratório." + no_edge + tail
    if weak:
        return base + f" O sinal resiste aos controles ({ctl}), mas não é maior que o óbvio — exploratório." + no_edge + tail
    return base + f" O sinal resiste aos controles ({ctl}) e é maior que o das réguas simples: indício a favor, ainda " \
                  "exploratório para decisão causal." + tail


# ------------------------------------------------------------------ orquestração
def config(janela: int = LOOKBACK_DAYS, horizonte: int = HORIZON_DAYS, min_antes: int = MIN_MIN_BEFORE,
           min_depois: int = MIN_MIN_AFTER) -> Dict[str, Any]:
    return {"janela": int(janela), "horizonte": int(horizonte), "min_antes": int(min_antes), "min_depois": int(min_depois)}


def run(db, cutoffs: Optional[List[str]] = None, cfg: Optional[Dict[str, Any]] = None, n_boot: int = N_BOOT,
        seed: int = SEED, min_n: int = MIN_N, valuations: Optional[pd.DataFrame] = None,
        names: Optional[pd.DataFrame] = None, transfers: Optional[pd.DataFrame] = None,
        use_lake: bool = True, say: Callable[[str], None] = lambda m: None,
        exact_dates: int = 0, rule_boot: Optional[int] = None, workers: int = 1,
        scale: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """`exact_dates`: 0 = só o corte trimestral; N = mede o corte exato em N datas sorteadas; −1 = corte EXATO em todas as
    contratações (o resultado principal passa a ser o exato, e o trimestral vira a comparação). `scale` (`gates.scale_from`):
    quantos pontos da nota por desempenho valem 1 ponto de overall, para as margens dos motores."""
    from src.validation import contexts as CX
    from src.validation import gates as GT
    from src.validation.market_history import Market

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
    market = Market(valuations, names)
    report["baseline_valor"] = ("tm_valores (último valor antes do corte)" if not market.values.empty
                                else "indisponível nesta base (sem tm_valores no lake)")
    report["idade_da_epoca"] = (f"nascimento de {len(market.births.by_id)} cadastros" if not market.births.empty
                                else "indisponível nesta base (sem tm_jogadores no lake)")
    # as contratações são medidas desde o primeiro dia com um ano de jogos antes (`_measured`), que vem ANTES do corte
    # principal: lê a base desde o começo — carregar só a janela do corte dava meio histórico às contratações de janeiro
    since = min(_shift(min(cutoffs), -cfg["janela"]), str(span["inicio"] or cutoffs[0]))
    report["atuacoes_desde"] = since
    say(f"lendo atuações desde {since}…")
    games, matches = load_games(db, since)
    say(f"{len(games):,} atuações".replace(",", "."))
    report["cobertura"] = CX.coverage(games)
    state_cache: Dict[str, pd.DataFrame] = {}
    parts, per_cut = [], []
    for c in cutoffs:
        say(f"corte {c}: estado antes e desempenho depois…")
        state_cache[c] = state_at(games, matches, c, cfg["janela"])
        out = cutoff_rows(games, matches, c, cfg, market.values.at(c), state=state_cache[c])
        out["linhas"]["idade"] = [market.age(c, k) for k in out["linhas"]["core"]]
        parts.append(out["linhas"])
        ev = evaluate_rows(out["linhas"], n_boot, seed, min_n)
        per_cut.append({"corte": c, "contagens": out["contagens"], "nota": ev["nota"]["modelo"],
                        "producao": ev["producao"]["modelo"]})
    rows = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    report["por_temporada"] = per_cut
    if len(parts):
        say("o mesmo corte lendo só o que existia antes dele…")
        report["identidade_so_com_o_passado"] = past_only(db, since, cutoffs[-1], cfg, state_cache[cutoffs[-1]], parts[-1])
    say("métricas agregadas (bootstrap por jogador)…")
    report["geral"] = evaluate_rows(rows, n_boot, seed, min_n)
    report["por_competicao"] = by_group(rows, "comp", n_boot, seed, min_n) if len(rows) else []
    report["por_funcao"] = by_group(rows, "family", n_boot, seed, min_n) if len(rows) else []
    say("qual previsor acerta mais em cada contexto…")
    groups = CX.labels(rows, "family", "comp") if len(rows) else {}
    report["contextos"] = {t: CX.compare(rows, t, groups, n_boot=n_boot, seed=seed) for t in TARGETS} if len(rows) else {}
    if len(cutoffs) >= 2:
        report["drift_entre_cortes"] = distribution_drift(state_cache[cutoffs[0]]["modelo"],
                                                          state_cache[cutoffs[-1]]["modelo"])
    report["drift_fotografias"] = snapshot_drift()
    say("contratações…")
    kept: Dict[str, Any] = {}
    exact = exact_dates < 0
    shared = dict(market=market, state_cache=state_cache, span=span, n_boot=n_boot, seed=seed, min_n=min_n,
                  rule_boot=rule_boot, say=say)
    con = transfers_backtest(games, matches, cfg, transfers, mode="exato" if exact else CUT_MODE, workers=workers,
                             keep=kept, **shared)
    report["contratacoes"] = con
    D = kept.get("D", pd.DataFrame())
    if len(D):
        D = D.assign(sucesso_num=D["sucesso"].astype(float))
        con["contextos"] = CX.compare(D, "sucesso_num", CX.labels(D, "familia", "competicao"), kind="auc", n_boot=n_boot,
                                      seed=seed)
        say("a porta de entrada de cada motor…")
        con["escala"], ratio = scale, (scale or {}).get("escala", 1.0)
        draws = dict(escala=ratio, n_boot=min(rule_boot or n_boot, GATE_BOOT), seed=seed)
        con["portas"] = {"virou jogador do clube novo (900+ min em um ano)": GT.evaluate(D, **draws),
                         "o valor de mercado publicado subiu (4 a 12 meses depois)":
                             GT.evaluate(D.assign(valorizou=GT.appreciation(D, market)), "valorizou", **draws)}
    if exact and len(D):
        say("o mesmo com o corte trimestral, para comparar…")
        Q, _ = _transfer_rows(games, matches, cfg, kept["T"], market, state_cache, span, mode="trimestre",
                              measured=kept["medidas"])
        con["sensibilidade_do_corte"] = compare_cuts(Q, D, D["data"].nunique())
    elif exact_dates > 0 and len(D):
        say(f"sensibilidade do corte: trimestral × exato em {exact_dates} datas sorteadas…")
        con["sensibilidade_do_corte"] = cut_sensitivity(games, matches, cfg, kept["T"], market, state_cache, span,
                                                        n_dates=exact_dates, seed=seed, workers=workers)
    if con.get("fonte", "").startswith("Transfermarkt"):
        say("contratações detectadas pelos jogos (método das execuções anteriores), para comparar…")
        report["contratacoes_pelos_jogos"] = transfers_backtest(games, matches, cfg, None, **shared)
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


def _cut_md(report: Dict[str, Any], g: Dict[str, Any]) -> List[str]:
    L = [f"Linhas (jogador × corte): {g['n_linhas']} · jogadores: {g['jogadores']} · baseline de valor: "
         f"{report.get('baseline_valor')} · idade da época: {report.get('idade_da_epoca')}", ""]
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
    from src.scout.evaluation import FAMILY_PT

    for key, col, title in (("por_competicao", "comp", "Por competição (as 25 com mais amostra)"),
                            ("por_funcao", "family", "Por função")):
        L += ["", f"### {title}", "", "| | n nota | ρ nota | n produção | ρ produção |", "|---|---|---|---|---|"]
        for r in report.get(key, []):
            L.append(f"| {FAMILY_PT.get(r[col], r[col]) or 'sem função medida'} | {r['n_nota']} | {r['nota_spearman']} "
                     f"{r['nota_ic95'] or ''} | {r['n_producao']} | {r['producao_spearman']} {r['producao_ic95'] or ''} |")
    return L


def _signings_md(c: Dict[str, Any]) -> List[str]:
    L = ["", f"Fonte: {c.get('fonte')} · candidatas {c.get('candidatas', 0)} · medidas {c.get('n', 0)} · exclusões "
             f"{c.get('exclusoes', {})}", "", f"Regra: {c.get('regra', '')}", ""]
    if c.get("cadastro"):
        L += ["Cadastro de transferências (o que não é contratação ficou de fora): "
              + " · ".join(f"{k.replace('_', ' ')} {v}" for k, v in c["cadastro"].items()), ""]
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
    return L


def _past_md(r: Dict[str, Any]) -> List[str]:
    n, same, rho, d = r["jogadores"], r["iguais"], r["rho_nota"], r["diferenca"]
    return ["", f"**O futuro entra na identidade?** O nome único do clube, do atleta e da temporada é decidido com a base inteira. Refazendo o corte {r['corte']} "
                f"só com o que existia antes: nota do laboratório igual em {d['nenhuma']} de {r['com_nota']} jogadores com nota nas duas contas (muda até 1 ponto em "
                f"{d['ate_1']}, de 1 a 5 em {d['de_1_a_5']}, mais de 5 em {d['acima_de_5']}; a maior, {r['maior_diferenca']}); de {n} jogadores, nota média dos jogos "
                f"igual em {same['nota_anterior']} e minutos em {same['minutos']}; {r['so_num_dos_dois']} jogador(es) só num dos dois. ρ com a nota depois: "
                f"{rho['base_inteira']} com a base inteira × {rho['so_o_passado']} só com o passado (n={rho['n']})."]


def summary_md(report: Dict[str, Any]) -> str:
    """Só números agregados (e no máximo 10 + 12 casos com nome, sem valor de mercado, taxa nem contrato)."""
    from src.validation import contexts as CX
    from src.validation import gates as GT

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
    if report.get("cobertura"):
        L += CX.coverage_md(report["cobertura"])
    L += _cut_md(report, g)
    if report.get("identidade_so_com_o_passado"):
        L += _past_md(report["identidade_so_com_o_passado"])
    if report.get("contextos"):
        L += ["", "### Em que contexto cada previsor acerta mais (depois do corte)", ""]
        for t, lab in TARGETS.items():
            L += CX.compare_md(report["contextos"][t], lab)
    c = report.get("contratacoes") or {}
    L += ["", "### Contratações"] + _signings_md(c) + _starter_md(c)
    if c.get("contextos"):
        L += ["", "### Contratações: em que contexto cada previsor acerta mais quem vira jogador", ""]
        L += CX.compare_md(c["contextos"], "virou jogador do clube novo (900+ min em um ano)")
    if c.get("portas"):
        L += [""] + GT.to_md(c["portas"], c.get("escala"))
    old = report.get("contratacoes_pelos_jogos")
    if old:
        L += ["", "### O método das execuções anteriores (contratações detectadas pelos jogos), para comparar"]
        L += _signings_md(old) + _starter_md(old)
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
            L.append(f"\nNas {ct.get('mesmas_contratacoes')} contratações com todas as medidas: "
                     + " · ".join(f"{k} {v}" for k, v in ct["diferenca_nas_mesmas"].items()))
        if ct.get("regua_menos_simples"):
            L += ["", "| régua do núcleo × | nas mesmas contratações | régua | simples | régua − simples (IC 95%) | "
                      "decisão igual | leitura |", "|---|---|---|---|---|---|---|"]
            L += [f"| {SIMPLE_PT.get(k, k)} | {q['n']} | {q['regua']} | {q['simples']} | {q['diferenca']} {q['ic95'] or ''} | "
                  f"{q['decisao_igual_pct']}% | {q['status']} |" for k, q in ct["regua_menos_simples"].items()]
        es, aj = ct.get("estratificada") or {}, ct.get("ajustada") or {}
        L += ["", f"- dentro de grupos parecidos ({es.get('grupos')}): {es.get('diferenca_pontos')} pontos "
                  f"{es.get('diferenca_ic95') or ''} · {es.get('contratacoes_em_grupos_comparaveis')} de {es.get('n')} "
                  "contratações em grupos comparáveis",
              f"- ajustada ({aj.get('modelo')}): {aj.get('efeito_medio_pontos')} pontos {aj.get('efeito_ic95') or ''} · "
              f"idade da época em {aj.get('com_idade', 0)} de {aj.get('n', es.get('n'))}",
              f"- {ct.get('sorteios')} sorteios; a ponta de baixo pode andar, só pelo sorteio, em "
              f"{es.get('ponta_ic95_erro_do_sorteio')} (grupos) e {aj.get('ponta_ic95_erro_do_sorteio')} (ajustada)"]
        av = ct.get("ajustada_com_valor")
        if av:
            L.append(f"- o que a régua acrescenta ao que o mercado já sabia ({av['modelo']}): {av['efeito_medio_pontos']} "
                     f"pontos {av['efeito_ic95'] or ''} em {av['n']} contratações com valor dos dois lados")
    if rt.get("conclusao"):
        L += ["", f"**Conclusão:** {rt['conclusao']}"]
    if (c or {}).get("corte"):
        L += ["", f"Corte: {c['corte']}."]
    sc = (c or {}).get("sensibilidade_do_corte") or {}
    if sc:
        L += ["", "#### Sensibilidade do corte (trimestral × data exata, mesmas transferências)", "",
              f"Datas: {sc.get('datas')} · transferências nas duas versões: {sc.get('n', 0)} "
              f"(com titular medido nas duas: {sc.get('com_titular_nos_dois', 0)}; só no trimestral "
              f"{sc.get('so_no_trimestral', 0)}, só no exato {sc.get('so_no_exato', 0)}; titular medido só no trimestral "
              f"{sc.get('titular_so_no_trimestral', 0)}, só no exato {sc.get('titular_so_no_exato', 0)})", "",
              f"- decisão passa/barrado igual: {sc.get('decisao_igual_pct')}% · passa trimestral {sc.get('passa_trimestral')}"
              f" × exato {sc.get('passa_exato')}",
              f"- titular do clube novo mudou (outro jogador): {sc.get('titular_mudou_pct')}% · minutos do titular "
              f"mudaram: {sc.get('minutos_do_titular_mudaram_pct')}%",
              f"- nota do contratado (diferença absoluta): mediana {sc.get('nota_contratado_dif_mediana')}, "
              f"90% até {sc.get('nota_contratado_dif_p90')}",
              "- virou jogador, passa × barrado: " + " · ".join(
                  f"{k} {v[0]}% × {v[1]}%" for k, v in (sc.get("virou_jogador_passa_x_barrado") or {}).items())
              + " · diferença em pontos: " + " · ".join(f"{k} {v}" for k, v in (sc.get("diferenca_pontos") or {}).items()),
              f"- status: {sc.get('status')}"]
        if sc.get("n_discordancias"):
            L += ["", f"Discordâncias: {sc['n_discordancias']} · por motivo {sc.get('por_motivo')} · por direção "
                      f"{sc.get('por_direcao')} · folga mediana ao titular (corte exato) {sc.get('folga_mediana_ao_titular')}"
                      f" pontos · {sc.get('leitura_concentracao')}", "",
                  "| jogador | data | de → para | função | competição | motivo | direção | folga tri → exato | "
                  "virou jogador |", "|---|---|---|---|---|---|---|---|---|"]
            for c in (sc.get("discordancias") or [])[:MAX_CASES_PUBLIC]:
                L.append(f"| {c['jogador']} | {c['data']} | {c['de']} → {c['para']} | {c['funcao']} | {c['competicao']} | "
                         f"{c['motivo']} | {c['direcao']} | {c['folga_trimestral']} → {c['folga_exato']} | "
                         f"{'sim' if c['virou_jogador'] else 'não'} |")
            if sc["n_discordancias"] > MAX_CASES_PUBLIC:
                L.append(f"\n(os {MAX_CASES_PUBLIC} de maior mudança; os demais estão só nas contagens acima)")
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
                    help="N = mede trimestral × corte exato em N datas sorteadas; -1 = corte EXATO em todas as contratações")
    ap.add_argument("--processos", type=int, default=1, help="processos para o corte exato (Linux; padrão 1)")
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
    from src.validation.gates import scale_today

    rep = run(DataHubDB(), cuts or None, config(a.janela, a.horizonte, a.min_antes, a.min_depois),
              n_boot=a.bootstrap, seed=a.semente, say=say, exact_dates=a.corte_exato, rule_boot=a.bootstrap_regua,
              workers=a.processos, scale=scale_today())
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
