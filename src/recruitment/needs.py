"""
Rodada 29 — DIAGNÓSTICO DO ELENCO antes de qualquer nome.

Para cada posição do elenco: quantos jogadores, qualidade (média e do melhor), profundidade pela regra do usuário
(`engine.depth_status`: profundo/raso/carente), idade média, DEPENDÊNCIA (minutos concentrados num jogador sem
substituto à altura) e FUNÇÕES: cada atleta recebe a função em que mais rende pelo catálogo de `src/scout/roles.py`
(com os números dele contra a mesma família de posição). A carência pode ser de FUNÇÃO e não de posição: quatro
laterais do mesmo perfil defensivo e nenhum que construa por dentro = falta um "lateral invertido", não "um lateral".

Necessidades são detectadas por regra (escrita em `NEED_RULES`) e o usuário pode editar (`apply_edits`). Nada vira
zero por falta de dado: sem números do atleta, a função dele é "não medida" e não entra na contagem.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from src.scout import roles as R

# Regras de urgência (0–100) — editoriais, ajustadas à mão; o usuário edita a urgência na tela.
NEED_RULES = {
    "posicao": 85,          # carente: 1 opção ou nenhuma
    "qualidade": 60,        # o melhor da posição está 6+ pontos abaixo do titular típico do próprio elenco (+2/ponto, teto 90)
    "profundidade": 55,     # raso: só 2 opções
    "funcao": 50,           # família homogênea (≥ 75% na mesma função) e função do catálogo sem ninguém com encaixe ≥ 55
    "dependencia": 50,      # um jogador com ≥ 75% dos minutos da posição e o 2º 8+ pontos abaixo
    "renovacao": 45,        # todos com 27+ e nenhum jovem (regra do depth_status)
}
QUALITY_GAP = 6.0
FUNCTION_FIT_MIN = 55.0
HOMOGENEOUS_SHARE = .75
DEPENDENCE_SHARE = .75
DEPENDENCE_GAP = 8.0
MIN_MEASURED_FOR_FUNCTION = 3
TYPE_LABEL = {"posicao": "Posição carente", "qualidade": "Falta qualidade", "profundidade": "Elenco raso",
              "funcao": "Função ausente", "dependencia": "Dependência de um jogador", "renovacao": "Renovar (só veteranos)"}


def _num(s: pd.DataFrame, c: str) -> pd.Series:
    return pd.to_numeric(s[c], errors="coerce") if c in s else pd.Series(np.nan, index=s.index, dtype=float)


def player_functions(row: Dict[str, Any], refs: Dict[str, Dict[str, np.ndarray]]) -> Dict[str, Any]:
    """Encaixe do atleta em cada função da família dele (só posição de origem). Sem números → funções vazias."""
    fam = R.family(row.get("papel"))
    ref = refs.get(fam) or {}
    if not fam or not ref:
        return {"familia": fam, "principal": None, "encaixes": {}}
    met = R.metrics_from_row(row)
    mins = pd.to_numeric(row.get("minutos_12m"), errors="coerce")
    mins = 0.0 if pd.isna(mins) else float(mins)
    fits = {}
    for rid in R.roles_of(fam):
        f = R.fit(met, ref, rid, mins or 1.0)
        if f.get("encaixe") is not None and f.get("cobertura", 0) >= .5:
            fits[rid] = f["encaixe"]
    best = max(fits, key=fits.get) if fits else None
    return {"familia": fam, "principal": best, "encaixes": fits}


def _cos(a: Dict[str, float], b: Dict[str, float]) -> float:
    keys = set(a) | set(b)
    va = np.array([a.get(k, 0.0) for k in keys])
    vb = np.array([b.get(k, 0.0) for k in keys])
    d = np.linalg.norm(va) * np.linalg.norm(vb)
    return float(va @ vb / d) if d else 0.0


def function_gaps(roster: pd.DataFrame, refs: Dict[str, Dict[str, np.ndarray]]) -> List[Dict[str, Any]]:
    """Por família de posição: funções principais do elenco, duplicadas e ausentes."""
    out = []
    if roster is None or roster.empty or "papel" not in roster:
        return out
    rec = roster.to_dict("records")
    per = [(r, player_functions(r, refs)) for r in rec]
    fams = sorted({pf["familia"] for _, pf in per if pf["familia"]})
    for fam in fams:
        members = [(r, pf) for r, pf in per if pf["familia"] == fam]
        measured = [(r, pf) for r, pf in members if pf["principal"]]
        cnt = Counter(pf["principal"] for _, pf in measured)
        best_fit = {rid: max((pf["encaixes"].get(rid, -1) for _, pf in measured), default=-1)
                    for rid in R.roles_of(fam)}
        absent = [rid for rid, v in best_fit.items() if v < FUNCTION_FIT_MIN] if measured else []
        dup = [rid for rid, n in cnt.items() if n >= 2]
        top, top_n = (cnt.most_common(1)[0] if cnt else (None, 0))
        homogeneous = len(measured) >= MIN_MEASURED_FOR_FUNCTION and top_n / max(1, len(measured)) >= HOMOGENEOUS_SHARE
        complement = None
        if homogeneous and absent:
            wt = R.ROLES[top]["pesos"]
            complement = min(absent, key=lambda rid: _cos(wt, R.ROLES[rid]["pesos"]))
        roles_cnt = Counter(str(r.get("papel")) for r, _ in members)
        out.append({
            "familia": fam, "familia_rotulo": R.FAMILY_LABEL.get(fam, fam), "jogadores": len(members),
            "medidos": len(measured), "nao_medidos": [str(r.get("nome")) for r, pf in members if not pf["principal"]],
            "principais": {rid: n for rid, n in cnt.items()},
            "por_jogador": [{"nome": r.get("nome"), "papel": r.get("papel"), "funcao": pf["principal"],
                             "funcao_nome": R.ROLES[pf["principal"]]["nome"] if pf["principal"] else "não medida",
                             "encaixe": pf["encaixes"].get(pf["principal"]) if pf["principal"] else None}
                            for r, pf in members],
            "duplicadas": dup, "ausentes": absent, "homogenea": homogeneous, "dominante": top,
            "complementar": complement,
            "papel_menos_coberto": min(roles_cnt, key=roles_cnt.get) if roles_cnt else None,
        })
    return out


def position_table(roster: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por posição: n, qualidade média/melhor, idade média, profundidade, dependência."""
    from src.scout.engine import ROLE_LABELS, depth_status

    if roster is None or roster.empty or "papel" not in roster:
        return pd.DataFrame()
    q_all = _num(roster, "qualidade").dropna().sort_values(ascending=False)
    club_ref = float(q_all.head(11).median()) if len(q_all) >= 6 else None
    rows = []
    for papel, g in roster.groupby("papel"):
        if not isinstance(papel, str) or papel not in ROLE_LABELS:
            continue
        q, age, mins = _num(g, "qualidade"), _num(g, "idade"), _num(g, "minutos_12m")
        dep = depth_status(roster, papel)
        share, dep_name, gap2 = None, None, None
        if mins.notna().any() and mins.fillna(0).sum() > 0:
            order = mins.fillna(0).sort_values(ascending=False, kind="stable")
            share = float(order.iloc[0] / order.sum())
            dep_name = str(g.loc[order.index[0], "nome"]) if "nome" in g else None
            if len(order) >= 2:
                q1, q2 = q.get(order.index[0]), q.get(order.index[1])
                gap2 = None if (pd.isna(q1) or pd.isna(q2)) else float(q1 - q2)
        rows.append({
            "papel": papel, "posicao": ROLE_LABELS[papel], "jogadores": int(len(g)),
            "qualidade_media": None if q.dropna().empty else round(float(q.mean()), 1),
            "melhor": None if q.dropna().empty else round(float(q.max()), 1),
            "idade_media": None if age.dropna().empty else round(float(age.mean()), 1),
            "profundidade": dep["nivel"], "profundidade_texto": dep["texto"], "prefere_jovem": dep["prefere_jovem"],
            "minutos_do_principal_pct": None if share is None else round(100 * share),
            "principal": dep_name, "gap_para_o_2o": gap2,
            "referencia_titular": None if club_ref is None else round(club_ref, 1),
        })
    return pd.DataFrame(rows)


def diagnose(roster: pd.DataFrame, universe: Optional[pd.DataFrame] = None,
             used_roles: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Diagnóstico completo + necessidades detectadas (ordenadas pela urgência)."""
    refs = R.reference(universe) if universe is not None and not universe.empty else (
        R.reference(roster) if roster is not None and not roster.empty else {})
    pos = position_table(roster)
    funcs = function_gaps(roster, refs)
    needs: List[Dict[str, Any]] = []
    present = set(pos["papel"]) if not pos.empty else set()
    for papel in (used_roles or []):              # posição que o técnico escala e não tem ninguém no elenco
        if papel not in present:
            needs.append({"papel": papel, "funcao": None, "tipo": "posicao", "urgencia": NEED_RULES["posicao"],
                          "motivo": "o time escala essa posição e o elenco não tem ninguém nela",
                          "evidencias": {"jogadores": 0}})
    for p in (pos.to_dict("records") if not pos.empty else []):
        base = {"papel": p["papel"], "funcao": None, "evidencias": {"jogadores": p["jogadores"],
                                                                    "qualidade_melhor": p["melhor"],
                                                                    "idade_media": p["idade_media"]}}
        if p["profundidade"] == "carente":
            needs.append({**base, "tipo": "posicao", "urgencia": NEED_RULES["posicao"],
                          "motivo": f"{p['posicao']}: só {p['jogadores']} opção — {p['profundidade_texto']}"})
        elif p["profundidade"] == "raso":
            needs.append({**base, "tipo": "profundidade", "urgencia": NEED_RULES["profundidade"],
                          "motivo": f"{p['posicao']}: elenco raso — {p['profundidade_texto']}"})
        ref, best = p["referencia_titular"], p["melhor"]
        if ref is not None and best is not None and ref - best >= QUALITY_GAP:
            gap = ref - best
            needs.append({**base, "tipo": "qualidade",
                          "urgencia": float(min(90, NEED_RULES["qualidade"] + 2 * (gap - QUALITY_GAP))),
                          "motivo": f"{p['posicao']}: o melhor tem {best:.0f}, {gap:.0f} abaixo do titular típico do "
                                    f"elenco ({ref:.0f})"})
        if p["prefere_jovem"]:
            needs.append({**base, "tipo": "renovacao", "urgencia": NEED_RULES["renovacao"], "prefere_jovem": True,
                          "motivo": f"{p['posicao']}: todos com 27+ anos e nenhum jovem — a próxima contratação deve ser jovem"})
        sh, g2 = p["minutos_do_principal_pct"], p["gap_para_o_2o"]
        if sh is not None and sh >= 100 * DEPENDENCE_SHARE and p["jogadores"] >= 2 and g2 is not None and g2 >= DEPENDENCE_GAP:
            needs.append({**base, "tipo": "dependencia", "urgencia": NEED_RULES["dependencia"],
                          "motivo": f"{p['posicao']}: {p['principal']} jogou {sh}% dos minutos da posição e o 2º "
                                    f"está {g2:.0f} pontos abaixo — sem ele, a posição cai"})
    for f in funcs:
        if f["homogenea"] and f["complementar"]:
            dom = R.ROLES[f["dominante"]]["nome"]
            comp = R.ROLES[f["complementar"]]
            needs.append({"papel": f["papel_menos_coberto"], "funcao": f["complementar"], "tipo": "funcao",
                          "urgencia": NEED_RULES["funcao"],
                          "motivo": (f"{f['familia_rotulo']}: {f['principais'].get(f['dominante'])} de {f['medidos']} "
                                     f"jogadores medidos rendem mais como {dom}; ninguém tem encaixe ≥ "
                                     f"{FUNCTION_FIT_MIN:.0f} como {comp['nome']} ({comp['missao']}) — a carência é a "
                                     f"FUNÇÃO, não a posição"),
                          "evidencias": {"principais": f["principais"], "ausentes": f["ausentes"]}})
    needs.sort(key=lambda n: -float(n.get("urgencia") or 0))
    for i, n in enumerate(needs):
        n["id"] = f"n{i}"
        n.setdefault("editado", False)
    ages = _num(roster, "idade") if roster is not None and not roster.empty else pd.Series(dtype=float)
    return {"posicoes": pos, "funcoes": funcs, "necessidades": needs,
            "idade_media": None if ages.dropna().empty else round(float(ages.mean()), 1),
            "jogadores": 0 if roster is None else int(len(roster))}


def apply_edits(needs: List[Dict[str, Any]], edits: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Aplica a edição do usuário (por `id`): desligar (`ativo=False`), mudar urgência/função/posição ou acrescentar
    uma necessidade nova (sem `id`). O que o usuário mudou fica marcado `editado=True` com motivo "editado por você"."""
    by_id = {n.get("id"): dict(n) for n in needs}
    out, seen = [], set()
    for e in edits or []:
        nid = e.get("id")
        if nid in by_id:
            seen.add(nid)
            if e.get("ativo") is False:
                continue
            n = by_id[nid]
            changed = False
            for k in ("papel", "funcao", "urgencia"):
                if k in e and e[k] != n.get(k) and not (e[k] is None and n.get(k) is None):
                    n[k] = e[k]
                    changed = True
            if changed:
                n["editado"] = True
                n["motivo"] = str(n.get("motivo") or "") + " · editado por você"
            out.append(n)
        elif e.get("papel") and e.get("ativo", True) is not False:
            out.append({"id": f"u{len(out)}", "papel": e["papel"], "funcao": e.get("funcao"), "tipo": "manual",
                        "urgencia": e.get("urgencia", 50), "motivo": e.get("motivo") or "necessidade escrita por você",
                        "editado": True, "evidencias": {}})
    out += [by_id[k] for k in by_id if k not in seen and not any(e.get("id") == k for e in edits or [])]
    for n in out:
        u = pd.to_numeric(n.get("urgencia"), errors="coerce")
        n["urgencia"] = None if pd.isna(u) else float(np.clip(u, 0, 100))
    out.sort(key=lambda n: -(n.get("urgencia") if n.get("urgencia") is not None else -1))
    return out
