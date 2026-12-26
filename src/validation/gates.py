"""Rodada 34 (3ª conferência do PR #52) — a PORTA DE ENTRADA de cada motor do Scout, aplicada a contratações reais.

O dono pediu "descobrir qual motor é mais preciso em cada contexto". O motor inteiro não pode ser refeito no passado: a nota
oficial, o potencial, o fim de contrato e a viabilidade daquela época não existem na base. Dá para refazer a condição mínima
que cada um exige de um nome — quanto melhor que o elenco, idade e minutos — e ver quem ela deixava passar:

* a referência é o MAIS BEM AVALIADO do clube novo na função (no Raio-X, com 2 vagas de zagueiro, o 2º): é com ele que os
  motores comparam. A régua de `backtest.starter_rule` usa quem mais jogou, que nem sempre é a mesma pessoa;
* a margem dos motores está em pontos de overall e a nota do passado é a de desempenho: `escala` converte uma na outra;
* quem só entraria por exceção que o passado não guarda (jovem pelo potencial) é "indeterminado", nunca "barrado";
* "mesmo número de nomes": se a porta deixou passar k, a regra simples também escolhe k, entre os mesmos elegíveis. É o que
  separa o mérito da nota do mérito de ser mais exigente.

Laterais e pontas não são separados por lado, e contrato, preço e mercado da época não entram.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

PASS, BARRED, UNKNOWN = "passa", "barrado", "indeterminado"
MIN_SIDE = 15                          # passam ou são barrados menos que isto: conta mostrada, sem veredito
SIMPLE = {"minutos": ("minutos", "titular_minutos_total"), "nota externa": ("nota_anterior", "titular_nota_anterior"),
          "valor de mercado": ("valor", "titular_valor")}
BANDS = [(-np.inf, -10, "10 ou mais abaixo"), (-10, -3, "de 10 a 3 abaixo"), (-3, -2, "de 3 a 2 abaixo"),
         (-2, 0, "até 2 abaixo"), (0, 2, "igual ou até 2 acima"), (2, 6, "de 2 a 6 acima"), (6, np.inf, "6 ou mais acima")]
SCALE_MINUTES, SCALE_MIN_N = 900, 200


@dataclass(frozen=True)
class Gate:
    nome: str
    margem: Optional[float]            # pontos de overall em relação à referência; None = não olha o elenco
    idade: Tuple[float, float]
    anos_completos: bool = False       # o motor arredonda a idade para baixo (30,9 anos = 30)
    minutos: float = 0.0
    jovem: Optional[float] = None      # até esta idade, abaixo da margem, ainda entra pelo potencial
    segundo: bool = False              # com 2 vagas de zagueiro, compara com o 2º mais bem avaliado

    def texto(self) -> str:
        level = {None: "não compara com o elenco", 0: "no nível do titular ou acima"}.get(
            self.margem, f"no máximo {-(self.margem or 0):.0f} pontos abaixo do titular")
        lo, hi = self.idade
        return f"{level}; {'até' if not lo else f'{lo:.0f} a'} {hi:.0f} anos" + (f"; {self.minutos:.0f}+ min" if self.minutos else "")


def engine_gates() -> Dict[str, Gate]:
    """As portas, com os números lidos dos próprios motores."""
    from src.intelligence.agents.team import Fiscalizador
    from src.recruitment import decide as Dc
    from src.recruitment import opportunities as OP
    from src.recruitment import profile as PR
    from src.recruitment import squad_intel as SI
    from src.scout import engine as E

    # Raio-X: a porta de quem vem para ser TITULAR (faixas "pronto" e "acima da verba"); reserva barato entra por outra
    return {"A": Gate("Raio-X", 0, (0, OP.READY_AGE), False, Fiscalizador.MIN_MINUTES, max(SI.YOUNG, OP.YOUNG_WHEN_ASKED), True),
            "B": Gate("Top 5", -E.TOP5_BELOW, E.TOP3_DEFAULTS["age"], True, 0, E.TOP5_YOUNG),
            "C": Gate("Recrutamento", -Dc.BELOW_STARTER, PR.FORM_AGE, False, Dc.MIN_MINUTES_BASE),
            "D": Gate("Joias U23", None, (0, E.GEM_AGE), True)}


def _n(D: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(D[col], errors="coerce") if col in D else pd.Series(np.nan, index=D.index)


def reference(D: pd.DataFrame, g: Gate) -> pd.Series:
    best, second = _n(D, "melhor_modelo"), _n(D, "segundo_modelo")
    return second.where(D["familia"].eq("CB") & second.notna(), best) if g.segundo and "familia" in D else best


def decide(D: pd.DataFrame, g: Gate, escala: float = 1.0) -> pd.DataFrame:
    """decisao (passa / barrado / indeterminado), motivo e se a linha é elegível (idade e minutos na regra)."""
    age, mins, me = _n(D, "idade"), _n(D, "minutos"), _n(D, "modelo")
    years = np.floor(age) if g.anos_completos else age
    in_age, enough = years.between(*g.idade), mins.fillna(0) >= g.minutos
    level = pd.Series(True, index=D.index) if g.margem is None else me - reference(D, g) >= g.margem * escala - 1e-9
    young = age <= g.jovem if g.jovem is not None else pd.Series(False, index=D.index)
    rules = [(age.isna(), UNKNOWN, "sem idade da época"), (~in_age, BARRED, "idade"),
             (young & ~(level & enough), UNKNOWN, "jovem que poderia entrar pelo potencial"), (~enough, BARRED, "minutos"),
             (~level, BARRED, "nível")]
    if g.margem is not None:
        rules = [(me.isna(), UNKNOWN, "sem nota antes"),
                 (reference(D, g).isna(), UNKNOWN, "ninguém medido na função no clube novo")] + rules
    cond = [r[0].to_numpy(bool) for r in rules]
    out = pd.DataFrame({"decisao": np.select(cond, [r[1] for r in rules], PASS),
                        "motivo": np.select(cond, [r[2] for r in rules], "")}, index=D.index)
    return out.assign(elegivel=in_age & enough & out["decisao"].ne(UNKNOWN))


def scale_from(u: Optional[pd.DataFrame]) -> Optional[Dict[str, Any]]:
    """Quantos pontos da nota por desempenho valem 1 ponto de overall: a razão dos desvios-padrão entre quem tem as duas
    notas e 900+ min no mercado de hoje. É conversão de unidade; não usa resultado nenhum."""
    if u is None or not {"qualidade", "nota_rankings"} <= set(u.columns):
        return None
    q, r = _n(u, "qualidade"), _n(u, "nota_rankings")
    ok = q.notna() & r.notna() & (_n(u, "minutos_12m") >= SCALE_MINUTES)
    if ok.sum() < SCALE_MIN_N or not q[ok].std() > 0:
        return None
    return {"escala": float(r[ok].std() / q[ok].std()), "n": int(ok.sum()), "dp_overall": float(q[ok].std()),
            "dp_desempenho": float(r[ok].std())}


def scale_today() -> Optional[Dict[str, Any]]:
    """A mesma razão na fotografia do Scout que estiver no disco; sem fotografia, None (e o resumo diz)."""
    try:
        from src.scout import snapshot as S

        return scale_from((S.load() or {}).get("universe"))
    except Exception:                                    # noqa: BLE001 — é só a conversão; sem ela a margem fica literal
        return None


def appreciation(D: pd.DataFrame, market: Any, after: int = 120, until: int = 365) -> pd.Series:
    """1 = o último valor publicado entre 4 e 12 meses depois é maior que o de antes; 0 = não; vazio = sem publicação."""
    from src.validation.backtest import _shift

    out = []
    for r in D[["core", "tid", "data", "valor"]].itertuples(index=False) if market is not None else []:
        new = market.values.between(_shift(r.data, after), _shift(r.data, until), r.core, r.tid) if pd.notna(r.valor) else None
        out.append(np.nan if new is None else float(np.log1p(new) > r.valor + 1e-9))
    return pd.Series(out if market is not None else np.nan, index=D.index, dtype=float)


# ------------------------------------------------------------------ medidas
def _volume(ok: np.ndarray, y: np.ndarray, s: Optional[np.ndarray], who: np.ndarray, n_boot: int, seed: int) -> tuple:
    """Acerto da porta, da regra simples com o MESMO número de nomes e de todos os elegíveis — no dado e em cada sorteio (os
    mesmos de `backtest._boot_indices`, como peso). Empate na regra simples: a ordem das linhas."""
    from src.validation.backtest import _boot_weights

    order = np.argsort(-s, kind="stable") if s is not None else None

    def score(w):
        with np.errstate(invalid="ignore", divide="ignore"):
            k = (w * ok).sum(axis=1)
            r = {"porta": (w * ok * y).sum(axis=1) / k, "base": (w * y).sum(axis=1) / w.sum(axis=1),
                 "barrados": (w * ~ok * y).sum(axis=1) / (w * ~ok).sum(axis=1)}
            if order is not None:
                ws = w[:, order]
                take = np.clip(k[:, None] - (np.cumsum(ws, axis=1) - ws), 0, ws)
                r["simples"] = (take * y[order]).sum(axis=1) / k
        return r

    point = {k: float(v[0]) for k, v in score(np.ones((1, len(y)))).items()}
    parts = [score(W[:, inv]) for W, inv in _boot_weights(who, n_boot, seed, chunk=100)]
    return point, {k: np.concatenate([p[k] for p in parts]) for k in point} if parts else {k: np.array([]) for k in point}


def _contrast(point: Dict[str, float], draws: Dict[str, np.ndarray], b: str) -> Dict[str, Any]:
    from src.validation.backtest import _ci, _r
    from src.validation.contexts import _p

    d = 100 * (draws["porta"] - draws[b])
    lo, hi = _ci(d)
    delta = 100 * (point["porta"] - point[b])
    return {"diferenca": _r(delta, 1), "ic95": [_r(lo, 1), _r(hi, 1)] if lo is not None else None, "_p": _p(delta, d)}


def _signal(D: pd.DataFrame, name: str, g: Gate) -> pd.Series:
    """A regra simples: distância ao titular do clube novo (ou o valor puro, no motor que não olha o elenco)."""
    a, b = SIMPLE[name]
    return _n(D, a) - _n(D, b) if g.margem is not None else _n(D, a)


def _measure(D: pd.DataFrame, y: pd.Series, dec: pd.DataFrame, g: Gate, signals: Sequence[str], n_boot: int, seed: int
             ) -> Dict[str, Any]:
    known = dec["decisao"].ne(UNKNOWN) & y.notna()
    ok = dec["decisao"].eq(PASS)
    row: Dict[str, Any] = {"n": int((y.notna()).sum()), "passa": int((known & ok).sum()), "barrado": int((known & ~ok).sum()),
                           "elegiveis": int((known & dec["elegivel"]).sum())}
    who, t = D["core"].astype(str), y.astype(float)
    pct = lambda m: round(100 * float(t[m].mean()), 1) if m.any() else None
    row.update(acerto=pct(known & ok), acerto_barrado=pct(known & ~ok), base=pct(known))
    good = known & t.gt(0)
    row["achou"] = round(100 * float((good & ok).sum() / good.sum()), 1) if good.any() else None
    if min(row["passa"], row["barrado"]) < MIN_SIDE:
        row["status"] = "inconclusivo (amostra pequena)"
        return row
    k = known.to_numpy()
    row.update(_contrast(*_volume(ok[k].to_numpy(), t[k].to_numpy(), None, who[k].to_numpy(), n_boot, seed), b="barrados"))
    row["mesmo_volume"] = {}
    for name in signals:
        s = _signal(D, name, g)
        use = (known & dec["elegivel"] & s.notna()).to_numpy()
        kk, rest = int((ok & use).sum()), int((~ok & use).sum())
        if min(kk, rest) < MIN_SIDE:
            row["mesmo_volume"][name] = {"n": int(use.sum()), "k": kk, "status": "inconclusivo (amostra pequena)"}
            continue
        pt, dr = _volume(ok[use].to_numpy(), t[use].to_numpy(), s[use].to_numpy(float), who[use].to_numpy(), n_boot, seed)
        row["mesmo_volume"][name] = {"n": int(use.sum()), "k": kk, "porta": round(100 * pt["porta"], 1),
                                     "simples": round(100 * pt["simples"], 1), "acaso": round(100 * pt["base"], 1),
                                     **_contrast(pt, dr, "simples")}
    return row


def _verdicts(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    """Holm sobre todos os testes da família; troca o p cru pelo veredito."""
    from src.validation.contexts import holm

    tests = [(r, None) for r in rows if "_p" in r] + [(v, k) for r in rows for k, v in r.get("mesmo_volume", {}).items()
                                                     if "_p" in v]
    raw = [c["_p"] for c, _ in tests]
    for (c, name), adj in zip(tests, holm(raw)):
        c.pop("_p")
        c["p_corrigido"] = None if adj is None else round(adj, 4)
        c["demonstrado"] = bool(adj is not None and adj < .05)
        if name:
            c["veredito"] = ("sem diferença demonstrada" if not c["demonstrado"] else "a porta acerta mais"
                             if c["diferenca"] > 0 else f"só {name} acerta mais")
    return {"testes": len(tests), "sem_correcao": sum(p is not None and p < .05 for p in raw),
            "demonstrados": sum(c["demonstrado"] for c, _ in tests), "por_acaso": round(.05 * len(tests), 1)}


def by_distance(D: pd.DataFrame, y: pd.Series, escala: float, n_boot: int, seed: int) -> Dict[str, Any]:
    """Quanto melhor (ou pior) que o mais bem avaliado da função × o que aconteceu; a distância em pontos de overall."""
    from src.validation.backtest import _auc, _boot_indices, _ci, _r

    gap = (_n(D, "modelo") - _n(D, "melhor_modelo")) / escala
    use = gap.notna() & y.notna()
    g, t, who = gap[use], y[use].astype(float), D.loc[use, "core"].astype(str).to_numpy()
    faixas = []
    for lo, hi, name in BANDS:
        m = (g >= lo) & (g < hi)
        faixas.append({"faixa": name, "n": int(m.sum()), "acerto": round(100 * float(t[m].mean()), 1) if m.any() else None})
    out: Dict[str, Any] = {"n": int(use.sum()), "faixas": faixas, "auc": None, "auc_ic95": None}
    if use.sum() >= 2 * MIN_SIDE and t.nunique() == 2:
        gg, tt = g.to_numpy(), t.to_numpy()
        lo, hi = _ci([_auc(gg[i], tt[i]) for i in _boot_indices(who, min(n_boot, 500), seed)])
        out.update(auc=_r(_auc(gg, tt)), auc_ic95=[_r(lo), _r(hi)] if lo is not None else None)
    return out


def evaluate(D: pd.DataFrame, target: str = "sucesso", groups: Optional[Dict[str, pd.Series]] = None, escala: float = 1.0,
             n_boot: int = 2000, seed: int = 29) -> Dict[str, Any]:
    """Cada porta em todas as contratações e em cada contexto. `target`: 1 = deu certo, 0 = não, vazio = não medido."""
    from src.validation.contexts import labels

    D = D.sort_values([c for c in ("core", "data", "para") if c in D]).reset_index(drop=True)
    y = pd.to_numeric(D[target], errors="coerce") if D[target].dtype != bool else D[target].astype(float)
    groups = labels(D, "familia", "competicao") if groups is None else {k: v.reindex(D.index) for k, v in groups.items()}
    geral, ctx = [], []
    for m, g in engine_gates().items():
        dec = decide(D, g, escala)
        why = lambda kind: dec.loc[dec["decisao"].eq(kind) & y.notna(), "motivo"].value_counts().to_dict()
        geral.append({"motor": m, "nome": g.nome, "porta": g.texto(), **_measure(D, y, dec, g, list(SIMPLE), n_boot, seed),
                      "indeterminado": why(UNKNOWN), "barrado_por": why(BARRED)})
        for c, lab in groups.items():
            for v in sorted(lab.dropna().unique(), key=str):
                inside = lab.eq(v)
                ctx.append({"contexto": c, "grupo": str(v), "motor": m, "nome": g.nome,
                            **_measure(D[inside], y[inside], dec[inside], g, ["minutos"], n_boot, seed)})
    return {"alvo": target, "escala": escala, "geral": geral, "contextos": ctx, "conta_geral": _verdicts(geral),
            "conta_contextos": _verdicts(ctx), "por_distancia": by_distance(D, y, escala, n_boot, seed)}


# ------------------------------------------------------------------ resumo
def _ic(r: Dict[str, Any]) -> str:
    return "—" if r.get("ic95") is None else f"{r['diferenca']:+.1f} [{r['ic95'][0]:.1f}; {r['ic95'][1]:.1f}]" + (
        "*" if r.get("demonstrado") else "")


def _pct(v: Optional[float]) -> str:
    return "—" if v is None else f"{v}%"


def to_md(res: Dict[str, Dict[str, Any]], scale: Optional[Dict[str, Any]] = None) -> List[str]:
    L = ["### A porta de entrada de cada motor nas contratações reais", "",
         "Mede a porta de entrada, não o motor inteiro: a nota oficial, o potencial, o contrato e a viabilidade da época não "
         "existem na base. Titular = o mais bem avaliado do clube novo na função, só com jogos de antes da contratação. "
         "* = continua depois da correção de Holm.", ""]
    L.append(f"1 ponto de overall = {scale['escala']:.2f} da nota por desempenho (razão dos desvios-padrão, {scale['n']} jogadores "
             f"do mercado de hoje com {SCALE_MINUTES}+ min)." if scale else
             "Margens sem conversão de escala: o mercado de hoje não estava disponível para calcular a razão.")
    for title, r in res.items():
        L += ["", f"#### Deu certo = {title}", "",
              "| motor | porta | decididas | passa | acerto: passa × barrado | diferença (IC 95%) | dos que deram certo, deixou "
              "passar |", "|---|---|---|---|---|---|---|"]
        for x in r["geral"]:
            L.append(f"| {x['nome']} | {x['porta']} | {x['passa'] + x['barrado']} de {x['n']} | {x['passa']} | "
                     f"{_pct(x['acerto'])} × {_pct(x['acerto_barrado'])} | {_ic(x) if 'ic95' in x else x['status']} | "
                     f"{_pct(x['achou'])} |")
        L += ["", "Com o mesmo número de nomes, entre quem tem idade e minutos para passar:", "",
              "| motor | " + " | ".join(f"porta × só {s}" for s in SIMPLE) + " |", "|---" * (len(SIMPLE) + 1) + "|"]
        for x in r["geral"]:
            cells = [x.get("mesmo_volume", {}).get(s) or {} for s in SIMPLE]
            L.append(f"| {x['nome']} | " + " | ".join(
                f"{v['porta']}% × {v['simples']}% (acaso {v['acaso']}%); {_ic(v)}; {v['k']} de {v['n']}" if "porta" in v else
                f"{v.get('status', '—')}" for v in cells) + " |")
        L += ["", "Fora da conta e barrados, por motivo:"]
        L += [f"- {x['nome']}: indeterminado {_why(x['indeterminado'])} · barrado {_why(x['barrado_por'])}" for x in r["geral"]]
        f = r["por_distancia"]
        L += ["", f"Distância ao mais bem avaliado da função, em pontos de overall ({f['n']} contratações; AUC {f['auc'] or '—'} "
                  f"{f['auc_ic95'] or ''}): " + " · ".join(f"{b['faixa']}: {_pct(b['acerto'])} de {b['n']}" for b in f["faixas"])]
        c = r["conta_contextos"]
        L += ["", f"Por contexto — {c['testes']} testes, {c['sem_correcao']} com p < 0,05 sem correção (por acaso, ≈ "
                  f"{c['por_acaso']}), {c['demonstrados']} depois dela:", "",
              "| contexto | grupo | motor | passa / decididas | acerto (base do grupo) | passa × barrado | com o mesmo nº de nomes, "
              "contra só minutos |", "|---|---|---|---|---|---|---|"]
        for x in sorted(r["contextos"], key=lambda x: (x["contexto"], x["grupo"], x["motor"])):
            v = x.get("mesmo_volume", {}).get("minutos") or {}
            L.append(f"| {x['contexto']} | {x['grupo']} | {x['nome']} | {x['passa']} / {x['passa'] + x['barrado']} | "
                     f"{_pct(x['acerto'])} ({_pct(x['base'])}) | {_ic(x) if 'ic95' in x else x['status']} | "
                     f"{_ic(v) if 'porta' in v else '—'} |")
    return L + [""]


def _why(d: Dict[str, int]) -> str:
    return ", ".join(f"{n} {k}" for k, n in d.items()) or "nenhum"
