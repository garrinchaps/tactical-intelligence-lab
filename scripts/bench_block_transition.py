"""Rodada 28v (TIL-PERF-111) — benchmark reproduzível de `ScopedEvidenceBuilder.block_transition`.

Gera partidas SINTÉTICAS (nenhum dado real é lido) com 2 mil a 100 mil lances, roda a versão de referência
(o laço antigo: para cada perda, filtra o DataFrame inteiro) e a versão em uso, confere que o resultado é IDÊNTICO e
imprime o tempo de cada uma.

    python scripts/bench_block_transition.py                 # 2k, 10k, 50k, 100k
    python scripts/bench_block_transition.py --tamanhos 2000 5000 --repeticoes 3
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.intelligence.query_understanding import QueryScope  # noqa: E402
from src.intelligence.scoped_evidence import ScopedEvidenceBuilder, _pct  # noqa: E402

TYPES = np.array(["Pass", "Carry", "Ball Receipt*", "Pressure", "Shot", "Duel", "Ball Recovery", "Dispossessed"])
PROBS = np.array([0.40, 0.25, 0.15, 0.08, 0.02, 0.04, 0.04, 0.02])


def synthetic_match(n: int, seed: int = 0, teams=("Azul", "Vermelho")) -> pd.DataFrame:
    """Partida sintética: `n` lances espalhados por 4 períodos (2 tempos + prorrogação) e 1 disputa de pênaltis."""
    rng = np.random.default_rng(seed)
    period = rng.choice([1, 2, 3, 4, 5], size=n, p=[0.45, 0.45, 0.04, 0.04, 0.02])
    dur = np.where(period <= 2, 2900.0, np.where(period <= 4, 950.0, 300.0))
    ts = np.round(rng.random(n) * dur, 1)                  # décimos de segundo: há empates de tempo
    off = np.select([period == 1, period == 2, period == 3, period == 4], [0, 45, 90, 105], 120)
    tname = rng.choice(TYPES, size=n, p=PROBS)
    df = pd.DataFrame({
        "period": period, "time_seconds": ts, "minute": (off + ts // 60).astype(int),
        "team_name": rng.choice(list(teams), size=n), "type_name": tname,
        "is_turnover": ((tname == "Dispossessed") | (rng.random(n) < 0.03)).astype(int),
        "is_ball_recovery": (tname == "Ball Recovery").astype(int),
        "x": rng.random(n) * 120, "y": rng.random(n) * 80,
    })
    df.loc[rng.random(n) < 0.002, "time_seconds"] = np.nan   # lances sem tempo (existem nas fontes)
    return df


def reference(df: pd.DataFrame, sc: QueryScope, team: str, opp: str) -> Dict[str, Any]:
    """Cópia FIEL do laço anterior à rodada 28v (perdas × filtro do DataFrame inteiro)."""
    S = ScopedEvidenceBuilder
    d = df.sort_values(["period", "time_seconds"]) if "time_seconds" in df else df
    tm = S._time_mask(d, sc)
    losses = d[(d["team_name"] == team) & tm & (d["is_turnover"] == 1)]
    if sc.side:
        losses = losses[S._zone_mask(losses, QueryScope(raw="", side=sc.side))]
    shots_after, recov_5s = 0, 0
    for r in losses.itertuples():
        nxt = d[(d["period"] == r.period) & (d["time_seconds"] > r.time_seconds) &
                (d["time_seconds"] <= r.time_seconds + 15)]
        if ((nxt["team_name"] == opp) & (nxt["type_name"] == "Shot")).any():
            shots_after += 1
        n5 = nxt[nxt["time_seconds"] <= r.time_seconds + 5]
        if ((n5["team_name"] == team) & (n5["is_ball_recovery"] == 1)).any():
            recov_5s += 1
    return {
        "perdas_de_posse": int(len(losses)),
        "perdas_no_terco_defensivo": int((losses["x"] < 40).sum()),
        "finalizacoes_adversarias_em_ate_15s_apos_perda": int(shots_after),
        "recuperacoes_em_ate_5s_apos_perda": int(recov_5s),
        "taxa_recuperacao_5s_pct": _pct(recov_5s, len(losses)),
        "amostra_N": int(len(losses)),
    }


def _time(fn, reps: int) -> float:
    best = float("inf")
    for _ in range(reps):
        t0 = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - t0)
    return best


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tamanhos", type=int, nargs="*", default=[2000, 10000, 50000, 100000])
    ap.add_argument("--repeticoes", type=int, default=1)
    ap.add_argument("--sem-referencia-acima", type=int, default=100000,
                    help="não roda o laço antigo acima deste tamanho (ele é lento)")
    a = ap.parse_args(argv)
    sc = QueryScope(raw="")
    print(f"{'lances':>8} {'perdas':>7} {'antes (s)':>10} {'depois (s)':>11} {'ganho':>7}  igual?")
    ok = True
    for n in a.tamanhos:
        df = synthetic_match(n, seed=n)
        new = ScopedEvidenceBuilder.block_transition(df, sc, "Azul", "Vermelho")
        t_new = _time(lambda: ScopedEvidenceBuilder.block_transition(df, sc, "Azul", "Vermelho"), a.repeticoes)
        if n <= a.sem_referencia_acima:
            old = reference(df, sc, "Azul", "Vermelho")
            t_old = _time(lambda: reference(df, sc, "Azul", "Vermelho"), a.repeticoes)
            same = old == new
            ok &= same
            print(f"{n:>8} {new['amostra_N']:>7} {t_old:>10.3f} {t_new:>11.4f} {t_old / max(t_new, 1e-9):>6.0f}x  "
                  f"{'sim' if same else 'NÃO'}")
        else:
            print(f"{n:>8} {new['amostra_N']:>7} {'—':>10} {t_new:>11.4f} {'—':>7}  (referência pulada)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
