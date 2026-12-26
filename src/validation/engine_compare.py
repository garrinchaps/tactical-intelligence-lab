"""3ª conferência do PR #52 (rodada 34) — por que os 4 motores do Scout quase não concordam?

Duas medições, sempre com o denominador ao lado:

* NA TELA: cada motor como a aba o usa (mesmo comprador, filtros de fábrica). Para cada nome que um motor mostra e outro
  não, o registro preenchido pelo próprio motor (`scout.trace`) diz a etapa em que ele saiu, e a etapa cai em uma de
  quatro causas: filtro, critério, cobertura ou qualidade dos dados. A conta fecha: nomes ausentes = soma das causas.
* NA ARENA: os MESMOS jogadores para todos — posição exata, disponíveis, com todos os dados que algum motor usa e dentro do
  limite mais apertado entre eles (idade, preço, mercado). O que sobra de diferença é critério. Se mesmo ali alguém sair
  por filtro ou por falta de dado, é vazamento da medição e aparece como tal.

Concordância é comparada com a que o sorteio daria (a·b/n). Nada daqui muda o app nem liga o núcleo experimental, e a
comparação não diz qual motor ACERTA mais: isso pede desfecho (ver `gates`, contratações reais).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from src.scout.engine import TOP3_DEFAULTS
from src.scout.trace import Trace

TOP = 5
NAMES = {"A": "A Raio-X", "B": "B Top 5", "C": "C Recrutamento", "D": "D Joias U23"}
FILTRO, CRITERIO, COBERTURA, DADOS = "filtro", "critério", "cobertura", "qualidade dos dados"
CAUSES = (FILTRO, CRITERIO, COBERTURA, DADOS)
UNKNOWN = "não classificado"
STAGES: Dict[str, Tuple[str, str]] = {                      # etapa → (causa, em palavras)
    "posicao": (FILTRO, "joga em outra posição"), "proprio_clube": (FILTRO, "já é do clube"),
    "nosso_elenco": (FILTRO, "é do elenco ou está emprestado pelo clube"), "recusado": (FILTRO, "recusado pelo clube"),
    "idade": (FILTRO, "fora da faixa de idade"), "preco": (FILTRO, "acima do preço que o motor aceita"),
    "contrato": (FILTRO, "fim de contrato não confirmado"), "rivalidade": (FILTRO, "rivalidade ou ídolo de rival"),
    "fluxo": (FILTRO, "mercado de onde não se vem para este clube"),
    "adaptacao": (FILTRO, "nacionalidade rara na liga do clube"), "porte": (FILTRO, "clube de origem muito maior"),
    "patamar": (FILTRO, "estrela fora do patamar do clube"), "nota_minima": (FILTRO, "nota abaixo do filtro da tela"),
    "nivel": (CRITERIO, "não melhora o elenco na régua do motor"),
    "pre_selecao": (CRITERIO, "caiu na pré-seleção do motor"), "faixa_cheia": (CRITERIO, "a faixa dele já estava cheia"),
    "custo": (CRITERIO, "útil, mas caro para quem não seria titular"),
    "caracteristicas": (CRITERIO, "não atende às características"), "risco": (CRITERIO, "risco acima do aceito"),
    "ordem": (CRITERIO, "passou em tudo, mas ficou abaixo do 5º"),
    "sem_nota": (COBERTURA, "sem nota no Scout"), "amostra": (COBERTURA, "poucos minutos medidos"),
    "idade_desconhecida": (COBERTURA, "idade desconhecida"), "sem_potencial": (COBERTURA, "sem potencial calculado"),
    "valor_desconhecido": (COBERTURA, "valor de mercado não publicado"),
    "mesma_pessoa": (DADOS, "outra linha da mesma pessoa"),
    "historico_ambiguo": (DADOS, "histórico ambíguo entre homônimos"),
}
VARIABLES = (("idade", "idade"), ("qualidade", "qualidade"), ("potencial", "potencial"),
             ("valor_mercado_eur", "valor de mercado"), ("minutos_12m", "minutos no ano"), ("rating_12m", "nota no ano"),
             ("fim_contrato", "fim de contrato"), ("nacionalidade", "nacionalidade"),
             ("clube_valor_soma_eur", "valor do elenco de origem"))
MIN_MINUTES, MIN_QUALITY, MIN_AFFINITY, MAX_SIZE = 450.0, float(TOP3_DEFAULTS["q"]), 45.0, 1.5
YOUNGEST, OLDEST = (float(x) for x in TOP3_DEFAULTS["age"])
COHORTS = {"até 23 anos (A, B, C e D)": (YOUNGEST, 24.0, "ABCD"), "18 a 30 anos (A, B e C)": (YOUNGEST, OLDEST, "ABC")}
LOW_COVERAGE = .8


@dataclass
class Cell:
    """Um clube procurando uma posição: tudo o que os quatro motores leem, montado uma vez só."""

    clube: str
    papel: str
    elenco: pd.DataFrame
    comprador: Dict[str, Any]
    grupo: Dict[str, Any]                                   # a posição no raio-X (régua e situação), do mercado INTEIRO
    financas: Dict[str, Any]
    aliases: List[str]
    pais: str = ""
    liga: str = ""
    notas: List[Dict[str, Any]] = field(default_factory=list)
    temporada: Optional[int] = None
    urgencia: float = 40.0
    refs: Optional[Dict] = None                             # percentis do mercado inteiro, nunca da arena
    nossos: Callable[[pd.DataFrame], pd.DataFrame] = lambda df: df            # a aba tira elenco e emprestados
    filtros_b: Sequence[Tuple[str, Callable[[pd.DataFrame], pd.DataFrame]]] = ()      # filtros de fábrica da aba


@dataclass
class Run:
    """O que um motor fez numa célula. `ordem`: quem passou por tudo, do 1º ao último; `lista`: o que ele mostra."""

    motor: str
    ordem: List[Any] = field(default_factory=list)
    lista: List[Any] = field(default_factory=list)
    trace: Trace = field(default_factory=Trace)
    segundos: float = 0.0
    regua: Optional[float] = None                           # nota mínima para disputar a vaga, na conta do motor
    erro: Optional[str] = None


def num(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(df[col], errors="coerce") if col in df else pd.Series(np.nan, index=df.index)


def market(u: pd.DataFrame) -> pd.DataFrame:
    """Só as posições que a aba conhece (o mesmo recorte que ela passa aos motores B, C e D)."""
    from src.scout import engine as E

    return u[u["papel"].isin(E.ROLE_LABELS)]


# ------------------------------------------------------------------------------------------------ os quatro motores
def raio_x(u: pd.DataFrame, cell: Cell, per_band: int = 4) -> Run:
    """A: varredura por faixas + Tático, Desempenho, Fiscalizador e Auditor, na ordem em que a resposta mostra."""
    from src.intelligence.agents import team as T
    from src.intelligence.agents.bus import Board
    from src.recruitment import opportunities as OP

    run = Run("A", regua=_minimum(cell.grupo))
    b = Board({"clube": cell.clube, "posicao": cell.grupo["chave"]})
    r = OP.scan(u, cell.grupo, cell.clube, cell.financas, cell.notas, club_aliases=cell.aliases, refs=cell.refs,
                per_band=per_band, trace=run.trace, nossos=cell.nossos)
    b.facts.update(grupo=cell.grupo, xray={"grupos": [cell.grupo]}, financas=cell.financas, varredura=[r])
    for step in (T.Tatico(), T.Desempenho(), T.Fiscalizador(), T.Auditor()):
        step.run(b, None)
    for band in r["faixas"].values():
        for c in band:
            if c.get("barrado"):
                run.trace.out(c["barrado"], [c["_linha"]], "; ".join(b.vetos.get(str(c["nome"]), [])))
    run.trace.ordem = [c["_linha"] for c in T.shown_order(r, cell.grupo, b.pedido)]
    run.ordem, run.lista = run.trace.ordem, run.trace.ordem[:TOP]
    return run


def top5(u: pd.DataFrame, cell: Cell) -> Run:
    """B: "Três melhores por posição" com os filtros de fábrica da aba (a lista aqui vai até o 5º)."""
    from src.scout import engine as E

    run = Run("B", regua=_roster_best(cell, exact=True, below=E.TOP5_BELOW))
    out = E.recommend(market(u), [{"papel": cell.papel, "urgencia": cell.urgencia}], cell.comprador, cell.pais, cell.liga,
                      roster=cell.elenco, season=cell.temporada, trace=run.trace)
    lines = pd.Series(run.trace.ordem, index=out.index, dtype=object)
    for stage, rule in (("nosso_elenco", cell.nossos), *cell.filtros_b):
        kept = rule(out) if not out.empty else out
        gone = out.index[~out.index.isin(kept.index)]
        unknown = gone[num(out, "qualidade")[gone].isna()] if stage == "nota_minima" else gone[:0]
        run.trace.out("sem_nota", lines[unknown], "sem nota: o filtro da tela não aceita")
        run.trace.out(stage, lines[gone])
        out = kept
    run.trace.ordem = lines[out.index].tolist() if not out.empty else []
    run.ordem, run.lista = run.trace.ordem, run.trace.ordem[:TOP]
    return run


def recrutamento(u: pd.DataFrame, cell: Cell) -> Run:
    """C: o perfil que o formulário abre preenchido (16 a 34 anos, verba do clube, para ser titular)."""
    from src.recruitment import decide as Dc

    run = Run("C", regua=_roster_best(cell, exact=False, below=Dc.BELOW_STARTER))
    r = Dc.evaluate(market(u), search_profile(cell), buyer={**cell.comprador, "liga": cell.liga}, buyer_country=cell.pais,
                    roster=cell.elenco, refs=cell.refs, competition=cell.liga, buyer_league=cell.liga, trace=run.trace, nossos=cell.nossos)
    if r["erros"]:
        raise ValueError("perfil inválido: " + "; ".join(r["erros"]))
    run.ordem, run.lista = run.trace.ordem, run.trace.ordem[:TOP]
    return run


def joias(u: pd.DataFrame, cell: Cell) -> Run:
    """D: a aba Joias U23, com a posição escolhida ANTES do corte dos 60 (na aba as posições dividem os 60 lugares)."""
    from src.scout import engine as E

    run = Run("D")
    base = market(u)
    run.trace.start(base.index)
    pool = base[base["papel"] == cell.papel]
    run.trace.drop("posicao", base.index, pool.index)
    kept = cell.nossos(pool)
    run.trace.drop("nosso_elenco", pool.index, kept.index)
    E.young_gems(kept, cell.comprador, trace=run.trace)
    run.ordem, run.lista = run.trace.ordem, run.trace.ordem[:TOP]
    return run


ENGINES: Dict[str, Callable[[pd.DataFrame, Cell], Run]] = {"A": raio_x, "B": top5, "C": recrutamento, "D": joias}


def run_all(u: pd.DataFrame, cell: Cell, engines: str = "ABCD") -> Dict[str, Run]:
    """Os motores pedidos na mesma célula. Um erro fica registrado e NÃO vira "zero nomes"."""
    out = {}
    for m in engines:
        t0 = time.perf_counter()
        try:
            r = ENGINES[m](u, cell)
        except Exception as exc:                            # noqa: BLE001
            r = Run(m, erro=type(exc).__name__)
        r.segundos = time.perf_counter() - t0
        out[m] = r
    return out


def search_profile(cell: Cell):
    from src.recruitment import profile as PR

    p = PR.from_need({"papel": cell.papel}, cell.clube, cell.comprador.get("orcamento_proxy_eur"))
    p.idade_min = float(PR.FORM_AGE[0]) if p.idade_min is None else p.idade_min
    p.idade_max = float(PR.FORM_AGE[1]) if p.idade_max is None else p.idade_max
    return p


def _minimum(group: Dict[str, Any]) -> Optional[float]:
    t = group.get("alvo") or {}
    known = [x for x in (t.get("minimo_reserva"), t.get("minimo_titular"), group.get("melhor")) if x is not None]
    return float(min(known)) if known else None


def _roster_best(cell: Cell, exact: bool, below: float) -> Optional[float]:
    from src.squad.formations import fit

    r = cell.elenco
    if r is None or r.empty or not {"papel", "qualidade"} <= set(r.columns):
        return None
    same = r["papel"].eq(cell.papel) if exact else r["papel"].map(lambda p: fit(cell.papel, p) >= .8)
    q = num(r, "qualidade")[same].dropna()
    return None if q.empty else float(q.max()) - below


def people(u: pd.DataFrame) -> pd.Series:
    """Linha → pessoa (id da FotMob, depois o da base, depois nome + idade): a mesma regra do Recrutamento."""
    from src.recruitment import decide as Dc

    cols = [c for c in ("fotmob_id", "pid", "idade", "_core", "nome") if c in u]
    return pd.Series([Dc.person_key(r) for r in u[cols].to_dict("records")], index=u.index, dtype=object)


# --------------------------------------------------------------------------------------------- por que um nome falta
def cause(stage: str) -> str:
    return STAGES.get(stage, (UNKNOWN, ""))[0]


def absences(runs: Dict[str, Run], who: pd.Series, base: Optional[pd.Index] = None) -> List[Dict[str, Any]]:
    """Um registro por (motor que mostra, motor que não mostra, nome): etapa e causa pelo registro de quem não mostra.
    Mesma pessoa em outra linha conta como presente. Motor com erro fica fora (não é ausência). `base`: as linhas que a
    aba passa aos motores (posições que ela conhece)."""
    ok = {m: r for m, r in runs.items() if r.erro is None}
    rows = []
    for x, rx in ok.items():
        for y, ry in ok.items():
            if x == y:
                continue
            shown = {who[i] for i in ry.lista}
            rank = {who[i]: k for k, i in reversed(list(enumerate(ry.ordem, 1)))}
            for i in rx.lista:
                if who[i] in shown:
                    continue
                place = rank.get(who[i])
                if place is not None:
                    stage = "ordem"
                elif i in ry.trace.fora:
                    stage = ry.trace.fora[i][0]
                    if stage == "mesma_pessoa":             # vale o motivo da linha que ficou no lugar desta
                        stage = next((s for j, (s, _) in ry.trace.fora.items() if s != stage and who[j] == who[i]), stage)
                else:                                       # nem chegou ao motor: a posição não é das que a aba conhece
                    stage = "posicao" if base is not None and i not in base else UNKNOWN
                rows.append({"mostra": x, "nao_mostra": y, "linha": i, "etapa": stage, "causa": cause(stage),
                             "posto": place, "de": len(ry.ordem)})
    return rows


def cause_table(rows: Sequence[Dict[str, Any]], runs: Sequence[Dict[str, Run]], who: pd.Series) -> List[Dict[str, Any]]:
    """Por par de motores: nomes mostrados pelo 1º, quantos o 2º também mostra e por que faltam os outros."""
    out = []
    F = pd.DataFrame(list(rows), columns=["mostra", "nao_mostra", "linha", "etapa", "causa", "posto", "de"])
    for x in NAMES:
        for y in NAMES:
            cells = [r for r in runs if x in r and y in r and r[x].erro is None and r[y].erro is None]
            if x == y or not cells:
                continue
            shown = sum(len(r[x].lista) for r in cells)
            both = sum(len({who[i] for i in r[x].lista} & {who[i] for i in r[y].lista}) for r in cells)
            sub = F[(F["mostra"] == x) & (F["nao_mostra"] == y)]
            by = {c: int((sub["causa"] == c).sum()) for c in (*CAUSES, UNKNOWN)}
            out.append({"mostra": x, "nao_mostra": y, "celulas": len(cells), "nomes": shown, "em_comum": both,
                        "ausentes": len(sub), "fecha": shown - both == len(sub) == sum(by.values()), "causas": by,
                        "etapas": {k: int(v) for k, v in sub["etapa"].value_counts().items()}})
    return out


# ------------------------------------------------------------------------------------------------------------- arena
def price_cap(cell: Cell) -> Dict[str, Optional[float]]:
    """O preço mais alto que cada motor aceita SEM exceção (o da arena é o menor deles)."""
    from src.recruitment import opportunities as OP
    from src.scout import engine as E

    top, typical = cell.financas.get("teto_eur"), cell.financas.get("tipica_eur")
    cheap = max(OP.CHEAP_EUR, .25 * typical) if typical else OP.CHEAP_EUR
    # rodada 34: a faixa mais apertada do Raio-X é a "jovem" (60% do teto); no clube restrito vale ela ou o "barato", o que for menor
    a = min(cheap, .6 * top if top else cheap) if cell.financas.get("nivel") == "restrita" else (.6 * top if top else None)
    budget = cell.comprador.get("orcamento_proxy_eur")
    return {"A": a, "B": TOP3_DEFAULTS["fee"] * 1e6, "C": 1.2 * budget if budget else None,
            "D": E.gem_capacity(cell.comprador)[1]}


def arena(u: pd.DataFrame, cell: Cell, lo: float, hi: float) -> Tuple[pd.DataFrame, List[Tuple[str, int]]]:
    """Os mesmos jogadores para todos os motores e o funil até eles: [(passo, quantos ficaram)]."""
    from src.data_lake.ids import team_core
    from src.recruitment import decide as Dc
    from src.recruitment import opportunities as OP
    from src.scout import engine as E

    own = {team_core(a) for a in cell.aliases if a}
    country = OP.buyer_country(u, own)
    d = market(u)
    funnel = [("mercado", len(d))]

    def step(label, keep):
        nonlocal d
        d = d[np.asarray(keep, dtype=bool)]
        funnel.append((label, len(d)))

    step("posição exata", d["papel"].eq(cell.papel))
    step("de outro clube", ~d["clube"].map(lambda c: team_core(str(c)) in own))
    step("fora do elenco e dos emprestados", d.index.isin(cell.nossos(d).index))
    step("com idade, nota, potencial, valor e minutos conhecidos",
         pd.concat([num(d, c).notna() for c in ("idade", "qualidade", "potencial", "potencial_teto", "valor_mercado_eur",
                                                "minutos_12m")], axis=1).all(axis=1))
    amb = d["historico_ambiguo"] if "historico_ambiguo" in d else pd.Series(False, index=d.index)
    step("sem homônimo misturado", ~E._boolean_mask(amb))
    step("uma linha por pessoa", d.index.isin(Dc.dedupe_people(d).index))
    limit = (cell.grupo.get("alvo") or {}).get("idade_max")
    top = hi if limit is None else min(hi, float(limit) + 3)
    step(f"{MIN_MINUTES:.0f}+ min e nota {MIN_QUALITY:.0f}+",
         num(d, "minutos_12m").ge(MIN_MINUTES) & num(d, "qualidade").ge(MIN_QUALITY))
    step("idade dentro de todas as faixas", num(d, "idade").ge(lo) & num(d, "idade").lt(top))
    step("preço dentro de todos os tetos", num(d, "valor_mercado_eur").le(min(v for v in price_cap(cell).values() if v)))
    nm = cell.comprador.get("nat_market") or {}
    nat = d["nacionalidade"].map(lambda n: (nm.get(E._first_nat(n)) or (50, ""))[0]).astype(float) \
        if "nacionalidade" in d else pd.Series(50.0, index=d.index)
    size, mine = num(d, "clube_valor_total_eur").combine_first(num(d, "clube_valor_soma_eur")), cell.comprador.get("valor_elenco_eur")
    step("nacionalidade e porte aceitos",
         nat.ge(MIN_AFFINITY) & (size.isna() | (True if not mine else size.le(MAX_SIZE * float(mine)))))
    step("mercado possível (rival, fluxo, patamar, contrato, preço estimado)",
         [_reachable(r, cell, country) for r in d.to_dict("records")])
    return d, funnel


def _reachable(row: Dict[str, Any], cell: Cell, country: str) -> bool:
    """As barreiras de mercado de TODOS os motores, com as funções deles."""
    from src.recruitment import dimensions as Dm
    from src.recruitment import market_intel as MI
    from src.recruitment import opportunities as OP

    if any(n.get("tipo") == "idolo_rival" for n in MI.player_notes(cell.notas, row.get("nome"))):
        return False
    fr = OP._friction(row, cell.clube).get("friccao")
    flow = OP._flow(row, country)[0]
    if (fr is not None and fr >= OP.RIVAL_BLOCK) or (flow is not None and flow <= OP.FLOW_BLOCK):
        return False
    p = search_profile(cell)
    v = Dm.viability(row, {**cell.comprador, "liga": cell.liga}, cell.pais, p.negociacao, p.orcamento_eur, cell.liga)
    ratio, level = v.get("razao_verba"), (v.get("mercado") or {}).get("teto_patamar")
    return not ((ratio is not None and ratio > Dm.BUDGET_HARD_CAP) or (level is not None and level <= 20)
                or "fim de contrato não confirmado" in ((v.get("preco") or {}).get("avisos") or []))


def full_order(u: pd.DataFrame, cell: Cell, runs: Dict[str, Run]) -> Dict[str, List[Any]]:
    """Ordem COMPLETA de cada motor (o Raio-X guarda 4 por faixa; aqui a faixa não enche)."""
    out = {m: r.ordem for m, r in runs.items() if r.erro is None}
    if "A" in out:
        out["A"] = raio_x(u, cell, per_band=len(u) + 1).ordem
    return out


def leaks(runs: Dict[str, Run]) -> Dict[str, Dict[str, int]]:
    """Exclusões na arena que NÃO são critério: tinham de ser zero."""
    out: Dict[str, Dict[str, int]] = {}
    for m, r in runs.items():
        for stage, _ in r.trace.fora.values():
            if cause(stage) != CRITERIO:
                out.setdefault(m, {}).setdefault(stage, 0)
                out[m][stage] += 1
    return out


def agreement(orders: Dict[str, List[Any]], n: int, shown: Optional[Dict[str, List[Any]]] = None,
              ks: Sequence[int] = (5, 10, 20)) -> List[Dict[str, Any]]:
    """Par a par: nomes em comum nos k primeiros que o motor MOSTRA (`shown`) × o esperado por sorteio; e, na ordem
    completa, aceitação igual e correlação entre os aceitos pelos dois (Spearman, só com 5 ou mais)."""
    rows = []
    shown = shown or orders
    ms = list(orders)
    for a, x in enumerate(ms):
        for y in ms[a + 1:]:
            ox, oy = orders[x], orders[y]
            sx, sy = set(ox), set(oy)
            row: Dict[str, Any] = {"par": x + y, "n": n, "aceitos": [len(ox), len(oy)], "aceitos_pelos_dois": len(sx & sy),
                                   "decisao_igual": n - len(sx ^ sy)}
            for k in ks:
                tx, ty = shown[x][:k], shown[y][:k]
                row[f"comuns_{k}"] = len(set(tx) & set(ty))
                row[f"possiveis_{k}"] = min(len(tx), len(ty))
                row[f"sorteio_{k}"] = len(tx) * len(ty) / n if n else 0.0
            both = [i for i in ox if i in sy]
            if len(both) >= 5:
                ry = {i: k for k, i in enumerate(oy)}
                row["rho"] = float(pd.Series(range(len(both))).corr(pd.Series([ry[i] for i in both]), method="spearman"))
            rows.append(row)
    return rows


def signature(u: pd.DataFrame, cell: Cell, orders: Dict[str, List[Any]], least: int = 8) -> List[Dict[str, Any]]:
    """O que cada motor premia: correlação (Spearman) entre estar no alto da ordem e cada variável, na mesma arena."""
    from src.scout import engine as E

    nm = cell.comprador.get("nat_market") or {}
    rows = []
    for m, order in orders.items():
        if len(order) < least:
            continue
        d = u.loc[order]
        top = pd.Series(range(len(d), 0, -1), index=d.index, dtype=float)
        cols = {lab: num(d, c) for c, lab in VARIABLES if c not in ("fim_contrato", "nacionalidade")}
        cols["folga até o potencial"] = num(d, "potencial") - num(d, "qualidade")
        if "nacionalidade" in d:
            cols["nacionalidade comum na liga"] = d["nacionalidade"].map(
                lambda n: (nm.get(E._first_nat(n)) or (50, ""))[0]).astype(float)
        for lab, s in cols.items():
            ok = s.notna()
            if ok.sum() >= least and s[ok].nunique() > 1:
                rows.append({"motor": m, "variavel": lab, "rho": float(top[ok].corr(s[ok], method="spearman")),
                             "n": int(ok.sum())})
    return rows


# ----------------------------------------------------------------------------------- perfil, sempre com denominador
def known(d: pd.DataFrame) -> Dict[str, List[int]]:
    """variável → [conhecidos, total]. Coluna que não existe = 0 conhecidos (lacuna, não zero)."""
    out = {}
    for c, lab in VARIABLES:
        s = d[c] if c in d else pd.Series(np.nan, index=d.index)
        s = pd.to_datetime(s, errors="coerce") if c == "fim_contrato" else s if c == "nacionalidade" else \
            pd.to_numeric(s, errors="coerce")
        blank = s.astype(str).str.strip().isin(("", "nan", "None")) if c == "nacionalidade" else s.isna()
        out[lab] = [int((~blank & s.notna()).sum()), len(d)]
    return out


def listed(u: pd.DataFrame, cell: Cell, run: Run, bar: Optional[float]) -> List[Dict[str, Any]]:
    """As linhas dos nomes que o motor mostra, com a folga até o titular mais fraco que fica na posição."""
    rows = []
    for i in run.lista:
        q = pd.to_numeric(pd.Series([u.at[i, "qualidade"]]), errors="coerce").iloc[0] if "qualidade" in u else np.nan
        rows.append({"motor": run.motor, "linha": i, "folga": np.nan if bar is None or pd.isna(q) else float(q) - bar,
                     "posicao_exata": str(u.at[i, "papel"]) == cell.papel, "nosso": False,
                     **{c: (u.at[i, c] if c in u else np.nan) for c, _ in VARIABLES}})
    mine = set(run.lista) - set(cell.nossos(u.loc[run.lista]).index) if run.lista else set()
    for r in rows:
        r["nosso"] = r["linha"] in mine
    return rows


def median(s: pd.Series) -> Dict[str, Any]:
    v = pd.to_numeric(s, errors="coerce").dropna()
    return {"mediana": None if v.empty else round(float(v.median()), 2), "n": int(len(v)), "de": int(len(s))}


def profile(rows: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Por motor: mediana de cada variável com quantos nomes tinham o dado, e as proporções com o mesmo cuidado."""
    out = {}
    P = pd.DataFrame(list(rows))
    if P.empty:
        return out
    for m, g in P.groupby("motor"):
        gap = pd.to_numeric(g["folga"], errors="coerce").dropna()
        out[str(m)] = {"nomes": len(g), "dados": known(g),
                       "medianas": {lab: median(g[c]) for c, lab in VARIABLES if c not in ("fim_contrato", "nacionalidade")},
                       "folga": median(g["folga"]), "acima_do_titular": [int((gap >= 0).sum()), len(gap)],
                       "posicao_exata": [int(g["posicao_exata"].sum()), len(g)],
                       "do_proprio_clube": [int(g["nosso"].sum()), len(g)]}
    return out


def bar_of(group: Dict[str, Any]) -> Optional[float]:
    """Titular mais fraco que fica na posição (2 vagas de zagueiro, etc.); sem ninguém com nota que fique = None."""
    from src.recruitment import squad_intel as SI

    stay = [p["qualidade"] for p in group.get("jogadores") or [] if p.get("fica") and p.get("qualidade") is not None]
    return float(min(sorted(stay, reverse=True)[:SI.STARTERS.get(group["chave"], 1)])) if stay else None


# ------------------------------------------------------------------------------------------------------- resumo final
def funnel_of(run: Run) -> Dict[str, Any]:
    """Quantos entraram, quantos saíram em cada etapa e quantos ficaram na ordem do motor; a conta tem de fechar."""
    gone = pd.Series([s for s, _ in run.trace.fora.values()], dtype=object).value_counts()
    return {**run.trace.balance(), "lista": len(run.lista), "etapas": {k: int(v) for k, v in gone.items()}}


def add(total: Dict[str, Any], part: Dict[str, Any]) -> Dict[str, Any]:
    """Soma recursiva de contagens (dicionários, listas de números e números)."""
    for k, v in part.items():
        if isinstance(v, dict):
            total[k] = add(total.get(k) or {}, v)
        elif isinstance(v, list):
            total[k] = [a + b for a, b in zip(total.get(k) or [0] * len(v), v)]
        elif isinstance(v, bool):
            total[k] = total.get(k, True) and v
        elif v is not None:
            total[k] = total.get(k, 0) + v
    return total


def pooled(rows: Sequence[Dict[str, Any]], ks: Sequence[int] = (5, 10, 20)) -> List[Dict[str, Any]]:
    """Concordância somada nas células: comuns ÷ possíveis, contra o sorteio, com o número de células de cada conta."""
    out = []
    F = pd.DataFrame(list(rows))
    if F.empty:
        return out
    for pair, g in F.groupby("par", sort=False):
        r: Dict[str, Any] = {"par": pair, "celulas": len(g), "jogadores": int(g["n"].sum()),
                             "decisao_igual": [int(g["decisao_igual"].sum()), int(g["n"].sum())]}
        for k in ks:
            r[f"top_{k}"] = {"comuns": int(g[f"comuns_{k}"].sum()), "possiveis": int(g[f"possiveis_{k}"].sum()),
                             "sorteio": round(float(g[f"sorteio_{k}"].sum()), 1)}
        rho = g["rho"].dropna() if "rho" in g else pd.Series(dtype=float)
        r["rho"] = {"mediana": None if rho.empty else round(float(rho.median()), 2), "celulas": len(rho), "de": len(g)}
        out.append(r)
    return out


def cell_report(u: pd.DataFrame, cell: Cell, who: pd.Series) -> Dict[str, Any]:
    """Tudo de uma célula: na tela (com causas) e na arena de cada faixa de idade. As linhas ficam para o detalhe."""
    screen = run_all(u, cell)
    bar, base = bar_of(cell.grupo), market(u).index
    out: Dict[str, Any] = {"clube": cell.clube, "papel": cell.papel, "tela": screen,
                           "ausencias": absences(screen, who, base),
                           "perfil": [r for m in screen.values() for r in listed(u, cell, m, bar)],
                           "tetos": price_cap(cell), "arena": {}}
    for label, (lo, hi, engines) in COHORTS.items():
        d, funnel = arena(u, cell, lo, hi)
        rec: Dict[str, Any] = {"funil": funnel, "n": len(d)}
        if len(d):
            runs = run_all(d, cell, engines)
            orders = full_order(d, cell, runs)
            shown = {m: runs[m].ordem for m in orders}
            rec.update(motores=runs, ordens=orders, concordancia=agreement(orders, len(d), shown), vazamentos=leaks(runs),
                       ausencias=absences(runs, who, base), assinatura=signature(d, cell, orders),
                       perfil=[r for m in runs.values() for r in listed(d, cell, m, bar)])
        out["arena"][label] = rec
    return out


def summarize(cells: Sequence[Dict[str, Any]], u: pd.DataFrame, who: pd.Series) -> Dict[str, Any]:
    """Agregado de todas as células, sem nenhum nome de atleta."""
    screens = [c["tela"] for c in cells]
    base, slim = market(u).index, u[[c for c, _ in VARIABLES if c in u]]
    out: Dict[str, Any] = {"celulas": len(cells), "motores": {}, "tela": {
        "causas": cause_table([r for c in cells for r in c["ausencias"]], screens, who),
        "perfil": profile([r for c in cells for r in c["perfil"]])}, "arena": {}}
    for m in NAMES:
        rs = [s[m] for s in screens if m in s]
        good = [r for r in rs if r.erro is None]
        total: Dict[str, Any] = {}
        avail: Dict[str, List[int]] = {}
        for r in good:
            add(total, funnel_of(r))
            away = [i for i, (s, _) in r.trace.fora.items() if s in ("posicao", "proprio_clube")]
            seen = (u.index if m == "A" else base).difference(away, sort=False)
            add(avail, known(slim.loc[seen]))
        out["motores"][m] = {"celulas": len(rs), "erros": pd.Series([r.erro for r in rs if r.erro], dtype=object)
                             .value_counts().to_dict(), "funil": total, "dados_dos_candidatos": avail,
                             "sem_nenhum_nome": sum(1 for r in good if not r.lista),
                             "segundos": median(pd.Series([r.segundos for r in good], dtype=float)),
                             "regua": median(pd.Series([r.regua for r in good], dtype=float))}
    for label, (_, _, engines) in COHORTS.items():
        recs = [c["arena"][label] for c in cells if label in c["arena"]]
        used = [r for r in recs if r.get("motores")]
        fun: Dict[str, int] = {}
        for r in recs:
            for step, n in r["funil"]:
                fun[step] = fun.get(step, 0) + n
        sig = pd.DataFrame([s for r in used for s in r["assinatura"]], columns=["motor", "variavel", "rho", "n"])
        leak: Dict[str, Any] = {}
        for r in used:
            add(leak, r["vazamentos"])
        funnels: Dict[str, Any] = {}
        for r in used:
            for m, x in r["motores"].items():
                if x.erro is None:
                    funnels[m] = add(funnels.get(m) or {}, funnel_of(x))
        out["arena"][label] = {
            "motores": engines, "celulas": len(recs), "celulas_com_jogador": len(used),
            "tamanho": median(pd.Series([r["n"] for r in recs], dtype=float)), "funil": fun,
            "concordancia": pooled([a for r in used for a in r["concordancia"]]),
            "causas": cause_table([a for r in used for a in r["ausencias"]], [r["motores"] for r in used], who),
            "vazamentos": leak, "funis": funnels,
            "erros": {m: n for m, n in pd.Series([m for r in used for m, x in r["motores"].items() if x.erro],
                                                 dtype=object).value_counts().items()},
            "assinatura": [{"motor": m, "variavel": v, "rho": round(float(g["rho"].median()), 2), "celulas": len(g),
                            "nomes": int(g["n"].sum())} for (m, v), g in sig.groupby(["motor", "variavel"], sort=False)],
            "perfil": profile([p for r in used for p in r["perfil"]])}
    return out


def _pct(a: float, b: float) -> str:
    return "—" if not b else f"{100 * a / b:.0f}%"


def _of(v: Sequence[int]) -> str:
    return f"{v[0]} de {v[1]} ({_pct(v[0], v[1])})" if v[1] else "sem nenhum caso"


def _med(v: Dict[str, Any], scale: float = 1.0, digits: int = 0) -> str:
    if v["mediana"] is None:
        return f"sem dado (0 de {v['de']})"
    low = " ⚠️" if v["n"] < LOW_COVERAGE * v["de"] else ""
    return f"{v['mediana'] / scale:.{digits}f} ({v['n']} de {v['de']}){low}"


def to_md(s: Dict[str, Any]) -> str:
    """O resumo público: só contagens, medianas com denominador e causas."""
    L = [f"#### O que cada motor recebeu e onde os candidatos saíram ({s['celulas']} buscas: clube × posição)", "",
         "| motor | buscas | entraram | saíram antes | na ordem final | mostrados | buscas sem nome | nota mínima da vaga | "
         "s por busca | erros |", "|---|---|---|---|---|---|---|---|---|---|"]
    for m, r in s["motores"].items():
        f = r["funil"]
        if not r["celulas"]:
            continue
        L.append(f"| {NAMES[m]} | {r['celulas']} | {f.get('entrada', 0)} | {f.get('fora', 0)} | {f.get('ordem', 0)}"
                 f"{'' if f.get('fecha', True) else ' ❗ a conta não fecha'} | {f.get('lista', 0)} | {r['sem_nenhum_nome']} | "
                 f"{'não usa' if m == 'D' else _med(r['regua'])} | {_med(r['segundos'], digits=1)} | "
                 f"{', '.join(f'{k} ({v})' for k, v in r['erros'].items()) or 'nenhum'} |")
    L += ["", "Onde os candidatos mais saíram, depois da posição e do próprio clube:", ""]
    for m, r in s["motores"].items():
        st = sorted(((k, v) for k, v in (r["funil"].get("etapas") or {}).items() if k not in ("posicao", "proprio_clube")),
                    key=lambda x: (-x[1], x[0]))
        if st:
            L.append(f"- **{NAMES[m]}:** " + "; ".join(f"{STAGES.get(k, ('', k))[1]} {v}" for k, v in st[:6]))
    L += ["", "#### Dados que cada motor tinha dos candidatos da posição (conhecidos de total, somados nas buscas)", "",
          "| variável | " + " | ".join(NAMES[m] for m in s["motores"]) + " |", "|---|" + "---|" * len(s["motores"])]
    for _, lab in VARIABLES:
        L.append(f"| {lab} | " + " | ".join(_of(r["dados_dos_candidatos"].get(lab) or [0, 0])
                                            for r in s["motores"].values()) + " |")
    L += ["", "#### Perfil dos nomes mostrados na tela", "", *_profile_md(s["tela"]["perfil"]),
          "", "#### Na tela: por que o nome de um motor não aparece no outro", "", *_cause_md(s["tela"]["causas"])]
    for label, a in s["arena"].items():
        L += ["", f"#### Arena justa — {label}", "",
              f"{a['celulas_com_jogador']} de {a['celulas']} buscas têm jogador que TODOS poderiam sugerir; mediana de "
              f"{_med(a['tamanho'])} por busca. Funil somado: " + " → ".join(f"{k} {v}" for k, v in a["funil"].items()) + ".",
              "", "| par | buscas | nomes em comum no top 5 | no top 10 | no top 20 | mesma decisão (aceita/não aceita) | "
              "ordens parecidas (ρ, buscas) |", "|---|---|---|---|---|---|---|"]
        for r in a["concordancia"]:
            t = [f"{r[f'top_{k}']['comuns']} de {r[f'top_{k}']['possiveis']} "
                 f"({_pct(r[f'top_{k}']['comuns'], r[f'top_{k}']['possiveis'])}; sorteio daria {r[f'top_{k}']['sorteio']})"
                 for k in (5, 10, 20)]
            rho = "—" if r["rho"]["mediana"] is None else f"{r['rho']['mediana']:.2f}"
            L.append(f"| {r['par'][0]} × {r['par'][1]} | {r['celulas']} | {' | '.join(t)} | {_of(r['decisao_igual'])} | "
                     f"{rho} ({r['rho']['celulas']} de {r['rho']['de']}) |")
        L += ["", "Vazamentos (saídas na arena que não são critério; o certo é nenhuma): " +
              ("nenhum." if not a["vazamentos"] else "; ".join(
                  f"{NAMES[m]}: " + ", ".join(f"{STAGES.get(k, ('', k))[1]} {v}" for k, v in x.items())
                  for m, x in a["vazamentos"].items()) + "."),
              "", *_cause_md(a["causas"]), "", *_profile_md(a["perfil"]), "",
              "O que cada motor premia: correlação entre estar no alto da ordem dele e cada variável (mediana; n = buscas com "
              "8 ou mais aceitos):", "",
              *_signature_md(a["assinatura"])]
    return "\n".join(L)


def _profile_md(p: Dict[str, Any]) -> List[str]:
    if not p:
        return ["Nenhum nome."]
    rows = [("nomes", lambda r: str(r["nomes"]))]
    fmt = {"valor de mercado": (1e6, 1, " (€ mi)"), "valor do elenco de origem": (1e6, 0, " (€ mi)"),
           "nota no ano": (1, 2, "")}
    for c, lab in VARIABLES:
        if c in ("fim_contrato", "nacionalidade"):
            rows.append((f"{lab} conhecido", lambda r, lab=lab: _of(r["dados"][lab])))
            continue
        sc, dg, unit = fmt.get(lab, (1, 0, ""))
        rows.append((f"{lab}{unit}, mediana", lambda r, lab=lab, sc=sc, dg=dg: _med(r["medianas"][lab], sc, dg)))
    rows += [("folga até o titular mais fraco que fica, mediana", lambda r: _med(r["folga"], digits=1)),
             ("igual ou acima desse titular", lambda r: _of(r["acima_do_titular"])),
             ("na posição exata", lambda r: _of(r["posicao_exata"])),
             ("do elenco ou emprestado pelo clube", lambda r: _of(r["do_proprio_clube"]))]
    ms = [m for m in NAMES if m in p]
    return ["| | " + " | ".join(NAMES[m] for m in ms) + " |", "|---|" + "---|" * len(ms),
            *(f"| {lab} | " + " | ".join(f(p[m]) for m in ms) + " |" for lab, f in rows),
            "", "Entre parênteses, quantos nomes tinham o dado; ⚠️ = menos de 80% deles."]


def _cause_md(rows: Sequence[Dict[str, Any]]) -> List[str]:
    if not rows:
        return ["Nenhuma busca com os dois motores."]
    out = ["| mostra → não mostra | nomes | em comum | ausentes | filtro | critério | cobertura | qualidade dos dados | "
           "principais etapas |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        c = r["causas"]
        extra = ("" if r["fecha"] else " ❗ não fecha") + (f" ❗ {c[UNKNOWN]} sem classificação" if c[UNKNOWN] else "")
        top = sorted(r["etapas"].items(), key=lambda x: (-x[1], x[0]))[:3]
        out.append(f"| {r['mostra']} → {r['nao_mostra']} | {r['nomes']} | {r['em_comum']} | {r['ausentes']}{extra} | "
                   + " | ".join(f"{c[k]} ({_pct(c[k], r['ausentes'])})" for k in CAUSES) + " | "
                   + ("; ".join(f"{STAGES.get(k, ('', k))[1]} {v}" for k, v in top) or "—") + " |")
    return out


def _signature_md(rows: Sequence[Dict[str, Any]]) -> List[str]:
    if not rows:
        return ["Arena pequena demais (menos de 8 aceitos) em todas as buscas."]
    ms = [m for m in NAMES if any(r["motor"] == m for r in rows)]
    val = {(r["variavel"], r["motor"]): r for r in rows}
    return ["| variável | " + " | ".join(NAMES[m] for m in ms) + " |", "|---|" + "---|" * len(ms),
            *(f"| {v} | " + " | ".join(f"{val[v, m]['rho']:+.2f} (n = {val[v, m]['celulas']})" if (v, m) in val else "—"
                                       for m in ms) + " |" for v in dict.fromkeys(r["variavel"] for r in rows))]
