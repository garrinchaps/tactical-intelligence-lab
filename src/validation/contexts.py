"""Rodada 34 (3ª conferência do PR #52) — em que CONTEXTO cada previsor acerta mais.

A pergunta do dono: "descobrir qual motor é mais preciso em cada contexto, não forçar todos a produzirem a mesma lista".
O que dá para medir no passado são os sinais em que os motores se apoiam (nota do laboratório, minutos, nota externa,
valor de mercado) e as portas de entrada deles. Aqui cada comparação:

* usa as MESMAS linhas para todos os previsores do grupo (quem não tem um deles fica fora de todos, contado);
* traz a diferença pareada para a nota do laboratório, com IC 95% por reamostragem de jogador;
* passa pela correção de Holm — são dezenas de grupos, e sem ela 1 em cada 20 "diferenças" seria sorte.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

MIN_GROUP = 60                      # abaixo disto o grupo aparece com n e sem veredito
NO_VALUE, NO_AGE = "sem valor publicado", "sem idade"
PREDICTOR_PT = {"modelo": "laboratório", "minutos": "minutos", "nota_anterior": "nota externa", "valor": "valor"}


# ------------------------------------------------------------------ grupos
def _bands(x: pd.Series, edges: Sequence[float], names: Sequence[str], missing: str) -> pd.Series:
    v = pd.to_numeric(x, errors="coerce")
    out = pd.cut(v, [-np.inf, *edges, np.inf], right=False, labels=list(names)).astype(object)
    return out.where(v.notna(), missing)


def _thirds(x: pd.Series, missing: str) -> pd.Series:
    v = pd.to_numeric(x, errors="coerce")
    if v.nunique() < 3:
        return pd.Series(np.where(v.notna(), "único", missing), index=x.index)
    q = pd.qcut(v.rank(method="average"), 3, labels=["1/3 de menor valor", "1/3 do meio", "1/3 de maior valor"],
                duplicates="drop").astype(object)
    return q.where(v.notna(), missing)


def labels(d: pd.DataFrame, family: str, comp: str) -> Dict[str, pd.Series]:
    """Em que grupo cada linha cai, por contexto. Lacuna vira grupo próprio ("sem idade"), nunca um valor."""
    from src.scout.evaluation import FAMILY_PT, prior_level
    from src.validation.market_history import age_band

    level = d[comp].map(lambda c: prior_level(c) if isinstance(c, str) and c else np.nan)
    out = {"função": d[family].map(lambda f: FAMILY_PT.get(f, "sem função medida")),
           "minutos antes": _bands(d["minutos"], [900, 1800, 2700], ["menos de 900", "900 a 1.799", "1.800 a 2.699",
                                                                     "2.700 ou mais"], "sem minutos"),
           "nível da liga de origem": _bands(level, [.6, .74, .9], [
               "baixa (< 0,60)", "média (0,60 a 0,73; inclui liga sem estimativa)", "forte (0,74 a 0,89)",
               "elite (≥ 0,90)"], "sem liga")}
    if "idade" in d and pd.to_numeric(d["idade"], errors="coerce").notna().any():
        out["idade na época"] = pd.Series(age_band(d["idade"]).to_numpy(), index=d.index)
    if "valor" in d and pd.to_numeric(d["valor"], errors="coerce").notna().any():
        out["valor de mercado na época"] = _thirds(d["valor"], NO_VALUE)
    return out


# ------------------------------------------------------------------ medidas
def _score(P: np.ndarray, y: np.ndarray, kind: str) -> np.ndarray:
    """Acerto de cada coluna de `P`: Spearman com `y` ou, em `y` sim/não, a AUC."""
    from scipy.stats import rankdata

    R = rankdata(P, axis=0)
    if kind == "auc":
        pos = y > 0
        n1, n0 = int(pos.sum()), int((~pos).sum())
        return (R[pos].sum(axis=0) - n1 * (n1 + 1) / 2) / (n1 * n0) if n1 and n0 else np.full(P.shape[1], np.nan)
    R = R - R.mean(axis=0)
    r = rankdata(y)
    r = r - r.mean()
    den = np.sqrt((R ** 2).sum(axis=0) * (r ** 2).sum())
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, (R * r[:, None]).sum(axis=0) / den, np.nan)


def holm(ps: Sequence[Optional[float]]) -> List[Optional[float]]:
    """p-valores corrigidos por Holm (ordem original; None continua None)."""
    idx = [i for i, p in enumerate(ps) if p is not None and np.isfinite(p)]
    out: List[Optional[float]] = [None] * len(ps)
    top = 0.0
    for k, i in enumerate(sorted(idx, key=lambda j: ps[j])):
        top = max(top, min(1.0, float(ps[i]) * (len(idx) - k)))
        out[i] = top
    return out


def _p(delta: float, draws: np.ndarray) -> Optional[float]:
    from scipy.stats import norm

    v = draws[np.isfinite(draws)]
    se = float(v.std(ddof=1)) if len(v) >= 50 else 0.0
    return float(2 * norm.sf(abs(delta) / se)) if se > 0 else None


def compare(d: pd.DataFrame, target: str, groups: Dict[str, pd.Series], who: str = "core", kind: str = "spearman",
            predictors: Sequence[str] = ("modelo", "minutos", "nota_anterior", "valor"), n_boot: int = 300,
            seed: int = 29, min_n: int = MIN_GROUP) -> Dict[str, Any]:
    """Uma linha por grupo: acerto de cada previsor nas mesmas linhas e a diferença laboratório − cada um."""
    from src.validation.backtest import _boot_indices, _ci, _r

    preds = [p for p in predictors if p in d and pd.to_numeric(d[p], errors="coerce").notna().any()]
    X = d[preds].apply(pd.to_numeric, errors="coerce")
    y = pd.to_numeric(d[target], errors="coerce")
    full = X.notna().all(axis=1) & y.notna()
    rows: List[Dict[str, Any]] = []
    everyone = pd.Series("todos", index=d.index)
    for ctx, lab in {"todos os contextos juntos": everyone, **groups}.items():
        for g in sorted(lab.dropna().unique(), key=str):
            inside = (lab == g).to_numpy()
            use = inside & full.to_numpy()
            row: Dict[str, Any] = {"contexto": ctx, "grupo": str(g), "n": int(use.sum()),
                                   "sem_algum_previsor": int((inside & y.notna().to_numpy() & ~full.to_numpy()).sum())}
            P, t = X[use].to_numpy(float), y[use].to_numpy(float)
            if use.sum() < min_n or np.ptp(t) == 0:
                row["status"] = "inconclusivo (amostra pequena)"
                rows.append(row)
                continue
            s = _score(P, t, kind)
            row["acerto"] = {p: _r(v) for p, v in zip(preds, s)}
            row["melhor"] = preds[int(np.nanargmax(s))]
            B = np.array([_score(P[i], t[i], kind) for i in _boot_indices(d.loc[use, who].astype(str).to_numpy(),
                                                                          n_boot, seed)])
            row["laboratorio_menos"] = {}
            for j, p in enumerate(preds):
                if p == "modelo":
                    continue
                dr = B[:, 0] - B[:, j]
                lo, hi = _ci(dr)
                row["laboratorio_menos"][p] = {"delta": _r(s[0] - s[j]), "ic95": [_r(lo), _r(hi)] if lo is not None
                                               else None, "p": _p(s[0] - s[j], dr)}
            rows.append(row)
    cells = [(r, p) for r in rows for p in r.get("laboratorio_menos", {})]
    for (r, p), adj in zip(cells, holm([r["laboratorio_menos"][p]["p"] for r, p in cells])):
        c = r["laboratorio_menos"][p]
        c["p_corrigido"] = _r(adj, 4) if adj is not None else None
        c["p"] = _r(c["p"], 4) if c["p"] is not None else None
        sure = adj is not None and adj < .05
        c["veredito"] = ("laboratório melhor" if sure and c["delta"] > 0 else f"{PREDICTOR_PT[p]} melhor" if sure else
                         "sem diferença demonstrada")
    raw = sum(1 for r, p in cells if r["laboratorio_menos"][p]["p"] is not None and r["laboratorio_menos"][p]["p"] < .05)
    kept = sum(1 for r, p in cells if r["laboratorio_menos"][p]["veredito"] != "sem diferença demonstrada")
    return {"alvo": target, "medida": kind, "previsores": preds, "linhas": rows, "comparacoes": len(cells),
            "com_ic_fora_do_zero": raw, "sobrevivem_a_correcao": kept, "esperadas_por_acaso": _r(.05 * len(cells), 1)}


# ------------------------------------------------------------------ cobertura
def window_label(day: str) -> str:
    """Janela de julho a junho (a mesma do corte): '2025-03-01' → 'jul/2024 a jun/2025'."""
    y, m = int(day[:4]), int(day[5:7])
    a = y if m >= 7 else y - 1
    return f"jul/{a} a jun/{a + 1}"


def coverage(games: pd.DataFrame, top: int = 40) -> Dict[str, Any]:
    """Atuações, jogadores e nota externa por temporada, função e competição. As partes somam o total."""
    from src.scout.evaluation import FAMILY_OF, FAMILY_PT

    real = games["game"] if "game" in games else games["match_id"]           # a partida real, não o registro de cada fonte
    g = pd.DataFrame({"core": games["core"], "match_id": real, "comp": games["comp"].fillna("sem nome"),
                      "temporada": games["day"].astype(str).map({d: window_label(d) for d in games["day"].astype(str)
                                                                 .unique()}), "nota": games["rating"].notna(),
                      "funcao": games["role"].map(FAMILY_OF).map(FAMILY_PT).fillna("sem função medida")
                      if "role" in games else "sem função medida", "min": games["minutes"]})

    def table(col: str, n: Optional[int] = None) -> List[Dict[str, Any]]:
        a = g.groupby(col).agg(atuacoes=("core", "size"), jogadores=("core", "nunique"), partidas=("match_id", "nunique"),
                               com_nota=("nota", "mean"), minutos=("min", "sum")).reset_index()
        a = a.sort_values(["atuacoes", col], ascending=[False, True] if n else [False, True])
        a["com_nota"] = (100 * a["com_nota"]).round(1)
        rest = a.iloc[n:] if n else a.iloc[0:0]
        out = [{col: str(r[col]), "atuacoes": int(r["atuacoes"]), "jogadores": int(r["jogadores"]),
                "partidas": int(r["partidas"]), "com_nota_pct": float(r["com_nota"])} for _, r in (a.iloc[:n] if n else a
                                                                                                   ).iterrows()]
        if len(rest):
            who = g[g[col].isin(rest[col])]
            out.append({col: f"outras {len(rest)}", "atuacoes": int(rest["atuacoes"].sum()),
                        "jogadores": int(who["core"].nunique()), "partidas": int(who["match_id"].nunique()),
                        "com_nota_pct": round(100 * float(who["nota"].mean()), 1)})
        return out

    return {"atuacoes": int(len(g)), "jogadores": int(g["core"].nunique()), "partidas": int(g["match_id"].nunique()),
            "competicoes": int(g["comp"].nunique()), "por_temporada": sorted(table("temporada"), key=lambda r: r["temporada"][4:8]),
            "por_funcao": table("funcao"), "por_competicao": table("comp", top)}


# ------------------------------------------------------------------ resumo
def _n(v: Any) -> str:
    return f"{int(v):,}".replace(",", ".")


def coverage_md(c: Dict[str, Any]) -> List[str]:
    L = ["### Cobertura das atuações usadas", "", f"{_n(c['atuacoes'])} atuações · {_n(c['jogadores'])} nomes de jogador · "
         f"{_n(c['partidas'])} partidas · {_n(c['competicoes'])} competições", ""]
    for key, col, title in (("por_temporada", "temporada", "Atuações por temporada (julho a junho)"),
                            ("por_funcao", "funcao", "Atuações por função"),
                            ("por_competicao", "comp", "Atuações por competição (40 maiores)")):
        L += [f"#### {title}", "", "| | atuações | jogadores | partidas | com nota externa |", "|---|---|---|---|---|"]
        L += [f"| {r[col]} | {_n(r['atuacoes'])} | {_n(r['jogadores'])} | {_n(r['partidas'])} | {r['com_nota_pct']}% |"
              for r in c[key]]
        L.append("")
    return L


def compare_md(t: Dict[str, Any], title: str) -> List[str]:
    preds = t["previsores"]
    others = [p for p in preds if p != "modelo"]
    L = [f"#### {title}", "", f"Medida: {'AUC (0,5 = acaso)' if t['medida'] == 'auc' else 'correlação de Spearman'}, todos "
         "os previsores nas mesmas linhas. * = diferença para o laboratório que continua depois da correção de Holm. "
         f"{t['comparacoes']} comparações: {t['com_ic_fora_do_zero']} com p < 0,05 sem correção (por acaso, ≈ "
         f"{t['esperadas_por_acaso']}), {t['sobrevivem_a_correcao']} depois dela.", "",
         "| contexto | grupo | n (fora por faltar um previsor) | " + " | ".join(PREDICTOR_PT[p] for p in preds)
         + " | melhor |", "|---" * (4 + len(preds)) + "|"]
    for r in t["linhas"]:
        head = f"| {r['contexto']} | {r['grupo']} | {_n(r['n'])} ({_n(r['sem_algum_previsor'])}) | "
        if "acerto" not in r:
            L.append(head + " | ".join("—" for _ in preds) + f" | {r['status']} |")
            continue
        star = {p: "*" if r["laboratorio_menos"][p]["veredito"] != "sem diferença demonstrada" else "" for p in others}
        L.append(head + " | ".join(f"{r['acerto'][p]}{star.get(p, '')}" for p in preds) + f" | {PREDICTOR_PT[r['melhor']]} |")
    return L + [""]
