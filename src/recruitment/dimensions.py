"""
Rodada 29 — as QUATRO DIMENSÕES independentes de um candidato.

Cada dimensão devolve o mesmo formato:
    {"valor": 0–100 ou None, "confianca": 0–1, "status": "medido"|"estimado"|"inconclusivo"|"sem dado",
     "indicadores": [(rótulo, valor)], "evidencia": "texto em linguagem de futebol"}
`valor=None` = não há base para dizer (nunca zero). A confiança é SEPARADA do valor: dado ruim derruba a confiança,
não mexe no valor para esconder.

A — Qualidade esportiva: overall do Scout + desempenho medido (nota sem mercado ou percentil na família), amostra
    pela minutagem.
B — Adequação tática: encaixe na FUNÇÃO pedida (`roles.fit`) + encaixe da posição dele no desenho do clube
    (`formations.fit`).
C — Potencial: projeção de `potential.py`, encolhida pela evidência; pouca evidência = "inconclusivo" com intervalo
    largo. Juventude sozinha não é potencial: sem projeção na base, não há valor.
D — Viabilidade: financeira (preço ESTIMADO em faixa, contra a verba) + mercado (`engine.transfer_realism`, que já
    inclui fluxo de mercado, patamar e rivalidade). Salário sem fonte = "indeterminado".

Aceitação do jogador e disponibilidade física são lidas à parte (sem número inventado).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.scout import roles as R

# ---- regras escritas (editoriais) ------------------------------------------------------------------------------
QUALITY_PERF_SHARE = .30          # A = 70% overall + 30% desempenho medido (quando existe)
QUALITY_MIN_SHRINK = 900.0        # percentil medido puxado para 50: min/(min+900)
QUALITY_CONF_MIN = 600.0          # confiança da amostra: min/(min+600)
TACTIC_ROLE_SHARE = .75           # B = 75% encaixe na função + 25% encaixe da posição no desenho
POTENTIAL_MIN_EVIDENCE = .35      # abaixo disso o potencial é "inconclusivo"
POTENTIAL_MIN_MINUTES = 450       # e também com menos de 450 min (salvo seleção de base, que é evidência)
PRICE_OPTIMISTIC = .75            # faixa do preço: otimista = base × 0,75; pessimista = base × 1,35
PRICE_PESSIMISTIC = 1.35
BUDGET_HARD_CAP = 1.20            # preço-base acima de 120% da verba = fora do orçamento (sai do ranking, fica listado)
VIAB_FINANCE_SHARE = .40          # D = 60% mercado (transfer_realism) + 40% encaixe na verba (quando há verba e preço)


def _num(v: Any) -> Optional[float]:
    if v is None or v is pd.NA:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) else None


def minutes(c: Dict[str, Any]) -> Optional[float]:
    m = _num(c.get("minutos_12m"))
    return m if m is not None else _num(c.get("minutos"))


def _dim(valor, conf, status, ind, ev, **extra) -> Dict[str, Any]:
    v = None if valor is None else round(float(np.clip(valor, 0, 100)), 1)
    return {"valor": v, "confianca": round(float(np.clip(conf, 0, 1)), 2), "status": status,
            "indicadores": ind, "evidencia": ev, **extra}


# ---------------------------------------------------------------------------------------------- A — qualidade
def measured_percentile(c: Dict[str, Any], refs: Dict[str, Dict[str, np.ndarray]],
                        role: Optional[str] = None) -> Tuple[Optional[float], float, List[str]]:
    """Percentil médio (0–100) das dimensões medidas, pesado pela função (ou todas as dimensões da família)."""
    fam = R.family(c.get("papel"))
    if role and role in R.ROLES:
        fam = R.ROLES[role]["familia"]
    ref = refs.get(fam) or {}
    if not ref:
        return None, 0.0, []
    ds = R.dim_scores(R.metrics_from_row(c), ref)
    if not ds:
        return None, 0.0, []
    if role and role in R.ROLES:
        w = {d: wt for d, wt in R.ROLES[role]["pesos"].items() if d in ds}
        cov = sum(w.values()) / sum(R.ROLES[role]["pesos"].values())
    else:
        w = {d: 1.0 for d in ds}
        cov = len(ds) / len(R.DIMS)
    if not w:
        return None, 0.0, []
    pct = sum(ds[d]["pct"] * wt for d, wt in w.items()) / sum(w.values())
    return float(pct), float(cov), [ds[d]["rotulo"] for d in w]


def quality(c: Dict[str, Any], refs: Dict[str, Dict[str, np.ndarray]], role: Optional[str] = None) -> Dict[str, Any]:
    q = _num(c.get("qualidade"))
    m = minutes(c)
    ind: List[Tuple[str, Any]] = [("Overall do Scout", q), ("Minutos nos últimos 12 meses", m)]
    if q is None:
        return _dim(None, 0, "sem dado", ind, "Sem overall no Scout (sem minutos ou sem números): não há base para "
                                               "dizer a qualidade.")
    perf, perf_label = None, ""
    qd = _num(c.get("qualidade_desempenho"))
    if qd is not None:
        perf, perf_label = qd, "nota de desempenho sem mercado"
    else:
        pct, cov, used = measured_percentile(c, refs, role)
        if pct is not None:
            shrink = (m or 0) / ((m or 0) + QUALITY_MIN_SHRINK)
            # auditoria r29: encolhimento ASSIMÉTRICO — pouca amostra tira crédito de quem vai bem, mas nunca tira
            # o débito de quem vai mal (antes, menos minutos puxavam um percentil 10 para ~50 e o índice SUBIA).
            perf = min(pct, 50 + (pct - 50) * shrink)
            perf_label = (f"percentil medido na posição ({', '.join(used[:4])}), puxado para 50 pela minutagem "
                          "só quando está acima da média")
    ind.append(("Desempenho medido", None if perf is None else round(perf, 1)))
    value = q if perf is None else (1 - QUALITY_PERF_SHARE) * q + QUALITY_PERF_SHARE * perf
    cp = _num(c.get("confianca_pct"))
    sample = (m / (m + QUALITY_CONF_MIN)) if m is not None else .15
    conf = sample * ((cp / 100) if cp is not None else .8)
    if perf is None:
        conf *= .8
    status = "medido" if (perf is not None and m is not None and m >= 900) else "estimado"
    ev = f"Overall {q:.0f}"
    ev += f" + {perf_label} ({perf:.0f})" if perf is not None else " (sem desempenho medido à parte)"
    ev += f"; {m:.0f} min no ano." if m is not None else "; minutagem desconhecida."
    if m is not None and m < 900:
        ev += " Amostra pequena: confiança baixa."
    return _dim(value, conf, status, ind, ev)


# ---------------------------------------------------------------------------------------------- B — tática
def _conservative_fit(f: Dict[str, Any], c: Dict[str, Any], ref: Dict[str, np.ndarray], role: str,
                      natural: bool) -> Dict[str, Any]:
    """Auditoria r29: o encaixe de `roles.fit` é puxado para 50 com pouca minutagem — para quem encaixa MAL isso é
    um prêmio por ter jogado pouco. Aqui vale o menor entre o encaixe encolhido e o encaixe sem encolhimento: menos
    minutos nunca melhoram o encaixe (só tiram crédito de quem encaixa bem)."""
    if not ref or f.get("encaixe") is None:
        return f
    full = R.fit(R.metrics_from_row(c), ref, role, 1e9, natural=natural)
    if full.get("encaixe") is not None and full["encaixe"] < f["encaixe"]:
        f = {**f, "encaixe": full["encaixe"]}
    return f


def tactical(c: Dict[str, Any], refs: Dict[str, Dict[str, np.ndarray]], position: str,
             role: Optional[str] = None) -> Dict[str, Any]:
    from src.squad.formations import fit as pos_fit

    papel = c.get("papel")
    pf = float(pos_fit(position, papel)) if position else None
    m = minutes(c) or 0.0
    ind: List[Tuple[str, Any]] = [("Encaixe da posição no desenho", None if pf is None else round(100 * pf))]
    if role and role in R.ROLES:
        spec = R.ROLES[role]
        ref = refs.get(spec["familia"]) or {}
        nat = R.family(papel) == spec["familia"]
        f = R.fit(R.metrics_from_row(c), ref, role, m or 1.0, natural=nat) if ref else \
            {"encaixe": None, "cobertura": 0.0}
        f = _conservative_fit(f, c, ref, role, nat)
        ind.append((f"Encaixe na função {spec['nome']}", f.get("encaixe")))
        if f.get("encaixe") is None:
            return _dim(None, 0, "sem dado", ind,
                        f"Sem números para medir a função {spec['nome']} ({spec['missao']}).")
        value = TACTIC_ROLE_SHARE * f["encaixe"] + (1 - TACTIC_ROLE_SHARE) * 100 * (pf if pf is not None else .5)
        conf = f["cobertura"] * (m / (m + 900))
        ev = R.explain(f, str(c.get("nome") or "Ele"))
        if f.get("sem_numero"):
            ev += " Sem número: " + ", ".join(f["sem_numero"]) + "."
        ev += f" {R.NOT_MEASURED.capitalize()}."
        return _dim(value, conf, "medido" if conf >= .5 else "estimado", ind, ev,
                    funcao=role, cobertura=f["cobertura"])
    best = R.best_roles(R.metrics_from_row(c), R.family(papel), refs, m or 1.0, k=1, neighbors=False) \
        if R.family(papel) else []
    if pf is None:
        return _dim(None, 0, "sem dado", ind, "Posição alvo não informada.")
    if best:
        b = _conservative_fit(best[0], c, refs.get(best[0].get("familia") or R.family(papel)) or {}, best[0]["funcao"],
                              best[0].get("natural", True))
        ind.append((f"Melhor função: {b['nome']}", b["encaixe"]))
        value = .5 * b["encaixe"] + .5 * 100 * pf
        conf = b["cobertura"] * (m / (m + 900))
        ev = f"Sem função pedida: posição {100 * pf:.0f}/100 no desenho; rende mais como {b['nome']} ({b['encaixe']:.0f})."
        return _dim(value, conf, "estimado", ind, ev)
    return _dim(100 * pf, .2, "estimado", ind,
                f"Só a posição: {100 * pf:.0f}/100 no desenho (sem números para medir função).")


# ---------------------------------------------------------------------------------------------- C — potencial
def potential(c: Dict[str, Any]) -> Dict[str, Any]:
    pot, q, age = _num(c.get("potencial")), _num(c.get("qualidade")), _num(c.get("idade"))
    m = minutes(c) or 0.0
    pc = _num(c.get("potencial_confianca_pct"))
    base = bool(c.get("potencial_piso_base") is True)
    ind = [("Potencial projetado (Scout)", pot), ("Overall hoje", q), ("Idade", age),
           ("Confiança da projeção (%)", pc)]
    if pot is None:
        return _dim(None, 0, "sem dado", ind, "Sem projeção de potencial na base — a idade sozinha não é potencial.",
                    intervalo=None)
    evidence = (pc / 100) if pc is not None else min(1.0, m / 1800) * .6
    if base:
        evidence = max(evidence, .40)              # seleção de base é evidência observada (contagem de jogos)
    if age is not None and age >= 28:
        cur = q if q is not None else pot
        # auditoria r29: a confiança também depende da minutagem (antes 150 min davam confiança 100% aqui)
        return _dim(cur, min(1.0, .3 + evidence) * (m / (m + QUALITY_CONF_MIN)), "estimado", ind,
                    "No auge ou depois dele: o potencial é o nível de hoje.", intervalo=(cur, cur))
    lo = q if q is not None else max(35.0, pot - 20)
    gain = max(0.0, pot - lo)
    if evidence < POTENTIAL_MIN_EVIDENCE or (m < POTENTIAL_MIN_MINUTES and not base):
        return _dim(None, evidence, "inconclusivo", ind,
                    f"Inconclusivo: {m:.0f} min no ano e confiança {100 * evidence:.0f}% — a projeção ({pot:.0f}) "
                    f"não se sustenta com tão pouca evidência. Intervalo largo: de {lo:.0f} a {pot:.0f}.",
                    intervalo=(round(lo), round(pot)))
    val = lo + gain * evidence
    half = gain * (1 - evidence)
    iv = (round(max(lo, val - half)), round(pot))
    return _dim(val, evidence, "estimado", ind,
                f"Projeção {pot:.0f}, encolhida pela evidência ({100 * evidence:.0f}%) para {val:.0f}; intervalo "
                f"{iv[0]}–{iv[1]}." + (" Inclui seleção de base." if base else ""), intervalo=iv)


# ---------------------------------------------------------------------------------------------- D — viabilidade
def price_range(c: Dict[str, Any], realism: Dict[str, Any], deal: str) -> Dict[str, Any]:
    """Valor de mercado ≠ preço. Preço = ESTIMATIVA com a regra escrita; salário sem fonte = indeterminado."""
    mv = _num(c.get("valor_mercado_eur"))
    months = _num(realism.get("meses_contrato"))
    sal = _num(c.get("salario_eur"))
    out = {"valor_mercado_eur": mv, "valor_mercado_rotulo": "Valor de mercado (referência do Transfermarkt, não é preço)",
           "preco_rotulo": "Preço estimado de transferência (ESTIMATIVA)", "preco_base_eur": None,
           "preco_otimista_eur": None, "preco_pessimista_eur": None, "regra_preco": "",
           "salario_eur": sal, "salario": "indeterminado" if sal is None else "informado",
           "salario_rotulo": "Salário: indeterminado (nenhuma fonte aberta publica)" if sal is None else "Salário informado",
           "custo_total": "", "avisos": []}
    if deal == "emprestimo":
        out["regra_preco"] = "empréstimo: taxa de empréstimo indeterminada (nenhuma fonte aberta publica)"
        out["custo_total"] = "taxa de empréstimo + parte do salário: ambos indeterminados"
        return out
    if deal == "fim_contrato":
        if months is not None and months <= 12:
            out.update(preco_base_eur=0.0, preco_otimista_eur=0.0, preco_pessimista_eur=0.0,
                       regra_preco=f"fim de contrato em {months:.0f} mês(es): sem taxa (luvas e salário indeterminados)")
            out["custo_total"] = "sem taxa; luvas e salário indeterminados"
        else:
            out["regra_preco"] = ("data de fim de contrato desconhecida" if months is None else
                                  f"contrato vai até daqui a {months:.0f} meses — não é fim de contrato nesta janela")
            out["avisos"].append("fim de contrato não confirmado")
            out["custo_total"] = "indeterminado"
        return out
    base = _num(realism.get("taxa_estimada_eur"))
    if base is None:
        out["regra_preco"] = "sem valor de mercado confiável: preço não estimado"
        out["custo_total"] = "indeterminado"
        return out
    out.update(preco_base_eur=base, preco_otimista_eur=base * PRICE_OPTIMISTIC,
               preco_pessimista_eur=base * PRICE_PESSIMISTIC)
    out["regra_preco"] = (f"base = valor de mercado × fator do contrato/uso ({realism.get('base_taxa')}); "
                          f"otimista = base × {PRICE_OPTIMISTIC:g}; pessimista = base × {PRICE_PESSIMISTIC:g}")
    out["custo_total"] = ("preço + salário (indeterminado) — custo total desconhecido" if sal is None else
                          "preço + salário informado")
    return out


def budget_fit(price_base: Optional[float], budget: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
    """(encaixe na verba 0–100, razão preço/verba). Sem verba ou sem preço = (None, None)."""
    if price_base is None or not budget:
        return None, None
    r = price_base / budget
    if r <= .5:
        f = 100.0
    elif r <= 1.0:
        f = 100 - (r - .5) * 100          # 0,5 → 100 · 1,0 → 50
    elif r <= BUDGET_HARD_CAP:
        f = 50 - (r - 1.0) * 150          # 1,0 → 50 · 1,2 → 20
    else:
        f = 0.0
    return float(f), float(r)


def viability(c: Dict[str, Any], buyer: Dict[str, Any], buyer_country: str, deal: str,
              budget: Optional[float], competition: str = "") -> Dict[str, Any]:
    from src.scout.engine import transfer_realism

    try:
        real = transfer_realism(c, buyer or {}, buyer_country, competition)
    except Exception as exc:  # noqa: BLE001 — sem o fator, sem número (lacuna)
        real = {"score": None, "motivos": [f"viabilidade não calculada ({type(exc).__name__})"], "fatores_neutros": []}
    pr = price_range(c, real, deal)
    fin, ratio = budget_fit(pr["preco_base_eur"], budget)
    mk = _num(real.get("score"))
    ind = [("Mercado (fluxo, patamar, adaptação, contrato)", mk), ("Encaixe na verba", None if fin is None else round(fin)),
           ("Preço/verba", None if ratio is None else round(ratio, 2))]
    if mk is None:
        return _dim(None, 0, "sem dado", ind, "Viabilidade não calculada.", preco=pr, mercado=real, razao_verba=None)
    value = mk if fin is None else (1 - VIAB_FINANCE_SHARE) * mk + VIAB_FINANCE_SHARE * fin
    neutral = list(real.get("fatores_neutros") or [])
    conf = max(.2, 1 - .12 * len(neutral))
    if pr["preco_base_eur"] is None:
        conf *= .7
    ev = f"{real.get('rotulo', '')}: mercado {mk:.0f}/100."
    if fin is not None:
        ev += f" Preço-base {ratio:.0%} da verba."
    elif budget and pr["preco_base_eur"] is None:
        ev += " Preço indeterminado: a verba não pôde ser conferida."
    elif not budget:
        ev += " Verba do clube desconhecida: o preço não foi cortado."
    if real.get("patamar"):
        ev += f" Patamar: {real['patamar']}."
    if neutral:
        ev += " Sem dado (entrou neutro): " + ", ".join(neutral) + "."
    return _dim(value, conf, "estimado", ind, ev, preco=pr, mercado=real, razao_verba=ratio)


# ---------------------------------------------------------------------------------------------- leituras à parte
def acceptance(c: Dict[str, Any], buyer_country: str, buyer_league: str = "",
               realism: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Aceitação do jogador: NUNCA um número. "indeterminada" sem indício na base; indícios listados quando existem."""
    from src.scout.engine import LANGUAGES, _fold

    nat = _fold(str(c.get("nacionalidade") or ""))
    bc = _fold(buyer_country or "")
    fav, contra = [], []
    if nat and bc and (nat == bc or nat in bc or bc in nat):
        fav.append("é do mesmo país do clube (sem barreira de idioma nem adaptação ao país)")
    elif nat and bc:
        ln = set().union(*[v for k, v in LANGUAGES.items() if k in nat] or [set()])
        lb = set().union(*[v for k, v in LANGUAGES.items() if k in bc] or [set()])
        if ln and lb and ln & lb:
            fav.append("fala a língua do país do clube")
    lg = _fold(str(c.get("clube_liga") or c.get("liga") or ""))
    if buyer_league and lg and _fold(buyer_league) == lg:
        fav.append("já joga na mesma liga (não muda de país nem de calendário)")
    hist = [_fold(x) for x in str(c.get("times_hist") or "").split("|") if x]
    if bc and any(bc in h for h in hist):
        fav.append("já atuou em clube do país")
    real = realism or {}
    cap = _num(real.get("teto_patamar"))
    if cap is not None and cap <= 22:
        contra.append(str(real.get("patamar") or "fora do patamar do clube"))
    fr = real.get("friccao_rivalidade") or {}
    if _num(fr.get("friccao")) and float(fr["friccao"]) >= .85:
        contra.append("rivalidade forte com o clube atual dele")
    estado = ("indeterminada" if not fav and not contra else
              "há indícios contrários" if contra and not fav else
              "há indícios favoráveis" if fav and not contra else "indícios mistos")
    return {"estado": estado, "numero": None, "indicios_favoraveis": fav, "indicios_contrarios": contra,
            "nota": "Aceitação do jogador não é medida por nenhuma fonte: só indícios da base, nunca probabilidade."}


def availability(c: Dict[str, Any]) -> Dict[str, Any]:
    """Disponibilidade física = só o observado (minutos e jogos). Sem diagnóstico médico."""
    m = minutes(c)
    j = _num(c.get("jogos_12m")) if _num(c.get("jogos_12m")) is not None else _num(c.get("jogos"))
    if m is None:
        return {"texto": "minutagem desconhecida — disponibilidade não observada", "minutos_12m": None, "jogos": j}
    txt = f"{m:.0f} min nos últimos 12 meses" + (f" em {j:.0f} jogos" if j else "")
    if m < 450:
        txt += " — jogou pouco (motivo não observado: pode ser lesão, banco ou fonte incompleta)"
    return {"texto": txt + ". Lesões e diagnóstico médico não são medidos.", "minutos_12m": m, "jogos": j}


def risk(dims: Dict[str, Dict[str, Any]], weights: Dict[str, float]) -> float:
    """Risco 0–1 = falta de evidência (1 − confiança ponderada) misturada com viabilidade baixa."""
    conf = sum(weights[k] * (dims[k]["confianca"] if dims[k]["valor"] is not None else 0) for k in weights)
    v = dims["D"]["valor"]
    via = .5 if v is None else 1 - v / 100
    return round(float(np.clip(.65 * (1 - conf) + .35 * via, 0, 1)), 2)
