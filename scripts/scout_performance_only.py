"""TIL-SCOUT-086 / TIL-SCOUT-096 — experimento reproduzível: nota OFICIAL do Scout (híbrida) × DESEMPENHO PURO.

A nota oficial (`qualidade`, o overall do Scout) mistura desempenho por posição com nível do clube/liga (medido pelo
valor dos elencos), valor de mercado, pico de valor e reputação. A coluna `qualidade_desempenho` (rodada 28v) usa só
os números da função, puxados para 50 pelos minutos e pela cobertura. Este script compara as duas ORDENS — não muda
nota nenhuma nem a ordem das sugestões (isso é decisão do dono).

Uso (no PC, com o app fechado ou aberto — só LÊ a fotografia):
    python scripts/scout_performance_only.py                        # fotografia em uso (data/processed/...)
    python scripts/scout_performance_only.py --foto caminho.pkl --saida relatorio.md --json relatorio.json
    python scripts/scout_performance_only.py --sintetico /tmp/foto.pkl   # fotografia SINTÉTICA de teste

Saída: Top 5 e Top 20 por posição (quantos continuam), correlação de Spearman de cada nota com o valor de mercado,
quem mais sobe e quem mais desce, e o efeito em quem não tem valor de mercado. Fotografias antigas (sem a coluna
nova) têm o desempenho refeito a partir de `_perf_raw` e `_conf`, guardados desde a rodada 20 — a conta é a mesma.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MIN_PLAYERS_PER_ROLE = 10


def load_universe(path: Optional[Path]) -> tuple[pd.DataFrame, str]:
    if path is None:
        from src.scout import snapshot as S
        candidates = [S.SNAP_PATH] + list(S.OLD_SNAPS)
        path = next((p for p in candidates if Path(p).exists()), None)
        if path is None:
            raise SystemExit("Nenhuma fotografia do Scout encontrada. Rode antes: python -m src.scout.snapshot")
    obj = pd.read_pickle(path) if str(path).endswith((".pkl", ".pickle")) else (
        pd.read_parquet(path) if str(path).endswith(".parquet") else pd.read_csv(path))
    u = obj.get("universe") if isinstance(obj, dict) else obj
    if not isinstance(u, pd.DataFrame) or u.empty:
        raise SystemExit(f"Fotografia sem universo de jogadores: {path}")
    label = "SINTÉTICA" if isinstance(obj, dict) and obj.get("sintetica") else "real"
    return u, f"{path} ({label})"


def performance_column(u: pd.DataFrame) -> tuple[pd.Series, str]:
    """`qualidade_desempenho` se existir; senão refeita de `_perf_raw`/`_conf` (mesma regra do engine)."""
    if "qualidade_desempenho" in u and u["qualidade_desempenho"].notna().any():
        return pd.to_numeric(u["qualidade_desempenho"], errors="coerce"), "coluna qualidade_desempenho da fotografia"
    if {"_perf_raw", "_conf"} <= set(u.columns):
        raw = pd.to_numeric(u["_perf_raw"], errors="coerce")
        conf = pd.to_numeric(u["_conf"], errors="coerce")
        m12 = pd.to_numeric(u.get("minutos_12m"), errors="coerce")
        mall = pd.to_numeric(u.get("minutos"), errors="coerce")
        mins = m12.fillna(0) + (mall.fillna(0) - m12.fillna(0)).clip(lower=0) / 3
        perf = (50 + (raw - 50) * conf).round(1)
        return perf.where((mins >= 90) & ~(m12.notna() & (m12 <= 0))), \
            "refeita de _perf_raw/_conf (fotografia anterior à rodada 28v)"
    raise SystemExit("A fotografia não tem qualidade_desempenho nem _perf_raw/_conf: refaça com a versão nova.")


def _spearman(a: pd.Series, b: pd.Series) -> Optional[float]:
    ok = a.notna() & b.notna()
    if ok.sum() < 5:
        return None
    v = a[ok].rank().corr(b[ok].rank())
    return None if pd.isna(v) else round(float(v), 3)


def compare(u: pd.DataFrame, top_small: int = 5, top_big: int = 20, movers: int = 5) -> Dict[str, Any]:
    d = u.copy()
    d["_oficial"] = pd.to_numeric(d.get("qualidade"), errors="coerce")
    d["_desemp"], origem = performance_column(d)
    mv = pd.to_numeric(d.get("valor_mercado_eur"), errors="coerce")
    d["_logmv"] = np.log1p(mv.where(mv > 0))
    d = d[d["_oficial"].notna() & d["_desemp"].notna()].copy()
    d["papel"] = d.get("papel", pd.Series("?", index=d.index)).fillna("?").astype(str)
    res: Dict[str, Any] = {"origem_desempenho": origem, "jogadores_comparados": int(len(d)), "posicoes": {}}
    gap = d["_desemp"] - d["_oficial"]
    cv = pd.to_numeric(d.get("clube_valor_total_eur"), errors="coerce")
    res["geral"] = {
        "spearman_oficial_desempenho": _spearman(d["_oficial"], d["_desemp"]),
        "spearman_mercado_oficial": _spearman(d["_logmv"], d["_oficial"]),
        "spearman_mercado_desempenho": _spearman(d["_logmv"], d["_desemp"]),
        # viés por riqueza: quem joga em clube rico perde (gap < 0) na nota de desempenho? (correlação negativa = sim)
        "spearman_valor_clube_diferenca": _spearman(np.log1p(cv.where(cv > 0)), gap),
        "sem_valor_mercado": int(d["_logmv"].isna().sum()),
        "diferenca_media_sem_valor": None if d["_logmv"].notna().all() else round(float(gap[d["_logmv"].isna()].mean()), 2),
        "diferenca_media_com_valor": None if d["_logmv"].isna().all() else round(float(gap[d["_logmv"].notna()].mean()), 2),
    }
    for role, g in d.groupby("papel"):
        if len(g) < MIN_PLAYERS_PER_ROLE:
            continue
        ro = g["_oficial"].rank(ascending=False, method="first")
        rd = g["_desemp"].rank(ascending=False, method="first")
        top = {}
        for n in (top_small, top_big):
            a = set(g.index[ro <= n])
            b = set(g.index[rd <= n])
            top[n] = {"mantidos": len(a & b), "de": min(n, len(g)),
                      "saem": g.loc[sorted(a - b, key=lambda i: ro[i]), "nome"].astype(str).tolist(),
                      "entram": g.loc[sorted(b - a, key=lambda i: rd[i]), "nome"].astype(str).tolist()}
        shift = (ro - rd)                                   # > 0 = sobe na ordem por desempenho
        pool = g.index[(ro <= top_big) | (rd <= top_big)]
        cols = [c for c in ("nome", "clube", "idade", "minutos_12m", "valor_mercado_eur") if c in g]

        def rows(idx):
            out = []
            for i in idx:
                r = {c: (None if pd.isna(g.at[i, c]) else (g.at[i, c] if not isinstance(g.at[i, c], np.generic)
                                                            else g.at[i, c].item())) for c in cols}
                r.update({"oficial": round(float(g.at[i, "_oficial"]), 1), "desempenho": float(g.at[i, "_desemp"]),
                          "posicao_oficial": int(ro[i]), "posicao_desempenho": int(rd[i])})
                out.append(r)
            return out

        res["posicoes"][role] = {
            "n": int(len(g)), "top": {str(k): v for k, v in top.items()},
            "spearman_oficial_desempenho": _spearman(g["_oficial"], g["_desemp"]),
            "spearman_mercado_oficial": _spearman(g["_logmv"], g["_oficial"]),
            "spearman_mercado_desempenho": _spearman(g["_logmv"], g["_desemp"]),
            "sobem": rows(shift[pool].sort_values(ascending=False).index[:movers]),
            "descem": rows(shift[pool].sort_values().index[:movers]),
        }
    return res


def to_markdown(res: Dict[str, Any], source: str) -> str:
    g = res["geral"]
    L = ["# Scout — nota oficial (híbrida) × desempenho puro", "",
         f"Fotografia: `{source}`", f"Desempenho: {res['origem_desempenho']}",
         f"Jogadores com as duas notas: {res['jogadores_comparados']}", "",
         "Nenhuma nota nem ordem do app foi alterada: é um relatório.", "",
         "## Geral", "",
         "| Medida | Valor |", "|---|---|",
         f"| Spearman oficial × desempenho | {g['spearman_oficial_desempenho']} |",
         f"| Spearman valor de mercado × oficial | {g['spearman_mercado_oficial']} |",
         f"| Spearman valor de mercado × desempenho | {g['spearman_mercado_desempenho']} |",
         f"| Spearman valor do clube × (desempenho − oficial) | {g['spearman_valor_clube_diferenca']} |",
         f"| Jogadores sem valor de mercado | {g['sem_valor_mercado']} |",
         f"| Diferença média (desempenho − oficial) sem valor | {g['diferenca_media_sem_valor']} |",
         f"| Diferença média (desempenho − oficial) com valor | {g['diferenca_media_com_valor']} |", "",
         "Leitura: se a correlação com o valor de mercado cai muito na coluna de desempenho, a nota oficial está "
         "carregando reputação/mercado. As escalas são diferentes (o overall é reescalado depois; o desempenho fica "
         "em torno de 50): compare ORDENS, não números.", ""]
    for role, p in sorted(res["posicoes"].items()):
        t5, t20 = p["top"]["5"], p["top"]["20"]
        L += [f"## {role} ({p['n']} jogadores)", "",
              f"- Top 5: {t5['mantidos']} de {t5['de']} continuam. Saem: {', '.join(t5['saem']) or '—'}. "
              f"Entram: {', '.join(t5['entram']) or '—'}.",
              f"- Top 20: {t20['mantidos']} de {t20['de']} continuam.",
              f"- Spearman oficial × desempenho {p['spearman_oficial_desempenho']}; com valor de mercado: oficial "
              f"{p['spearman_mercado_oficial']}, desempenho {p['spearman_mercado_desempenho']}.", "",
              "| Sobe | Clube | Oficial (pos.) | Desempenho (pos.) |", "|---|---|---|---|"]
        for r in p["sobem"]:
            L.append(f"| {r.get('nome')} | {r.get('clube') or '—'} | {r['oficial']} ({r['posicao_oficial']}º) | "
                     f"{r['desempenho']} ({r['posicao_desempenho']}º) |")
        L += ["", "| Desce | Clube | Oficial (pos.) | Desempenho (pos.) |", "|---|---|---|---|"]
        for r in p["descem"]:
            L.append(f"| {r.get('nome')} | {r.get('clube') or '—'} | {r['oficial']} ({r['posicao_oficial']}º) | "
                     f"{r['desempenho']} ({r['posicao_desempenho']}º) |")
        L.append("")
    return "\n".join(L)


def synthetic_snapshot(path: Path, seed: int = 28) -> Path:
    """Fotografia FALSA (jogadores inventados) só para testar o script; marcada como sintética."""
    from src.scout import engine as E
    rng = np.random.default_rng(seed)
    rows = []
    for role in ("ST", "CB", "DM", "LW"):
        for i in range(60):
            club = int(rng.integers(0, 15))
            rows.append({"nome": f"{role} sintético {i}", "papel": role, "clube": f"Clube sintético {club}",
                         "clube_valor_total_eur": float(5e6 * (1 + club) ** 1.6), "idade": float(rng.integers(18, 34)),
                         "minutos_12m": float(rng.uniform(200, 3200)), "minutos": float(rng.uniform(3000, 9000)),
                         "valor_mercado_eur": float(rng.lognormal(15, 1.3)) if rng.random() > .15 else np.nan,
                         **{m: float(rng.uniform(0, 1)) for m in
                            ("xg_p90", "goals_p90", "shots_p90", "shots_on_target_p90", "assists_p90",
                             "chances_created_p90", "xa_p90", "def_actions_p90", "interceptions_p90",
                             "clearances_p90", "aerials_won_p90", "line_breaking_p90", "dribbled_past_p90",
                             "errors_p90", "tackles_p90", "sprints_p90")},
                         "pass_accuracy_pct": float(rng.uniform(65, 92)), "rating_media": float(rng.uniform(6.2, 7.8))})
    u = E.add_quality_scores(pd.DataFrame(rows))
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle({"universe": u, "sintetica": True}, path)
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--foto", type=Path, help="fotografia do Scout (.pkl/.parquet/.csv); padrão: a em uso")
    ap.add_argument("--sintetico", type=Path, help="gera uma fotografia SINTÉTICA neste caminho e usa ela")
    ap.add_argument("--saida", type=Path, help="relatório em Markdown (padrão: só imprime)")
    ap.add_argument("--json", type=Path, help="mesmos números em JSON")
    ap.add_argument("--top", type=int, default=5)
    a = ap.parse_args(argv)
    foto = synthetic_snapshot(a.sintetico) if a.sintetico else a.foto
    u, source = load_universe(foto)
    res = compare(u, top_small=a.top)
    md = to_markdown(res, source)
    if a.saida:
        a.saida.parent.mkdir(parents=True, exist_ok=True)
        a.saida.write_text(md, encoding="utf-8")
    else:
        print(md)
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps({"fotografia": source, **res}, ensure_ascii=False, indent=1, default=str),
                          encoding="utf-8")
    print(f"ok: {res['jogadores_comparados']} jogadores, {len(res['posicoes'])} posições", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
