"""Rodada 30 — RELATÓRIO DO OLHEIRO em quatro universos, com a prova de cada rótulo.

Cada característica (dimensões de `src/scout/roles.DIMS`, feitas de números por 90/percentuais) é comparada em:

1. **própria evolução** — temporada a temporada (`historico_temporadas`): evoluindo / estável / caindo;
2. **liga** — mesma posição (família) e mesma liga do clube, 450+ min no ano;
3. **nacionalidade e idade** — mesma nacionalidade e faixa etária (±2 anos), mesma posição;
4. **mundo** — todos da mesma posição no mercado do Scout, 900+ min no ano.

Rótulos só com prova (regras declaradas, editoriais):

* "entre os melhores da liga em X" — ≥ P90 na liga, com 20+ comparáveis;
* "referência entre os <nacionalidade> da idade em X" — ≥ P90 com 15+ comparáveis;
* "acima da média mundial em X" — ≥ P75 no mundo (100+ comparáveis); "nível de elite mundial em X" — ≥ P95 E liga do
  atleta com nível ≥ 0,70 (sem isso, número alto em liga fraca não vira "elite mundial");
* sem comparáveis suficientes → "sem dados suficientes para classificar" (nunca vira rótulo).

Também: identidade (funções em que mais rende, `roles.best_roles`), pontos fortes (≥ P80 no mundo) e fracos (≤ P25),
nível atual (qualidade do Scout) e projeção (potencial), riscos (amostra, idade, cobertura, dado estimado) e o que NÃO
é observável com dados abertos (velocidade pura, decisão, posicionamento sem bola, lesões).
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from src.scout import roles as R

LEAGUE_MIN, NAT_MIN, WORLD_MIN = 20, 15, 100
TOP, NAT_TOP, WORLD_ABOVE, WORLD_ELITE = 90, 90, 75, 95
ELITE_LEAGUE_LEVEL = .70
STRONG, WEAK = 80, 25


def _n(v) -> Optional[float]:
    x = pd.to_numeric(v, errors="coerce")
    return None if pd.isna(x) else float(x)


def _ref(pool: pd.DataFrame, fam: str, min_minutes: int) -> Dict[str, np.ndarray]:
    m = pd.to_numeric(pool.get("minutos_12m"), errors="coerce").fillna(0)
    sub = pool[(pool["papel"].map(R.family) == fam) & (m >= min_minutes)]
    out = {}
    for k in R.METRICS:
        if k in sub:
            v = pd.to_numeric(sub[k], errors="coerce").dropna().values
            if len(v) >= 5:
                out[k] = np.sort(v)
    return out, len(sub)


def _dims(metrics: Dict[str, float], ref: Dict[str, np.ndarray]) -> Dict[str, float]:
    return {d: round(v["pct"]) for d, v in R.dim_scores(metrics, ref).items()}


def _history(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    h = row.get("historico_temporadas")
    if isinstance(h, str):
        try:
            h = json.loads(h.replace("NaN", "null"))
        except Exception:
            return []
    return [x for x in (h or []) if isinstance(x, dict)]


def evolution(row: Dict[str, Any], ref_world: Dict[str, np.ndarray]) -> Dict[str, Any]:
    """Temporada a temporada: nota média e cada característica (percentil contra o mundo de HOJE, mesma régua)."""
    hist = [h for h in _history(row) if (_n(h.get("minutos")) or 0) >= 450]
    if len(hist) < 2:
        return {"medido": False, "texto": "menos de duas temporadas com 450+ min na base: sem leitura de evolução",
                "temporadas": []}
    seasons = []
    for h in hist:
        m = R.metrics_from_row(h)
        seasons.append({"temporada": h.get("temporada"), "minutos": _n(h.get("minutos")),
                        "nota": _n(h.get("rating_media")), "dimensoes": _dims(m, ref_world)})
    out = {"medido": True, "temporadas": seasons, "tendencias": {}}
    for d in R.DIMS:
        vals = [s["dimensoes"].get(d) for s in seasons if s["dimensoes"].get(d) is not None]
        if len(vals) >= 2:
            delta = vals[-1] - vals[0]
            out["tendencias"][d] = {"de": vals[0], "para": vals[-1], "delta": delta,
                                    "leitura": "evoluindo" if delta >= 10 else "caindo" if delta <= -10 else "estável"}
    notes = [s["nota"] for s in seasons if s["nota"] is not None]
    up = [d for d, t in out["tendencias"].items() if t["leitura"] == "evoluindo"]
    down = [d for d, t in out["tendencias"].items() if t["leitura"] == "caindo"]
    if len(notes) >= 2:
        dn = notes[-1] - notes[0]
        overall = "evoluindo" if dn >= .15 or (len(up) >= 2 and len(up) > len(down)) else \
            "caindo" if dn <= -.15 or (len(down) >= 2 and len(down) > len(up)) else "estável"
    else:
        overall = "evoluindo" if len(up) > len(down) + 1 else "caindo" if len(down) > len(up) + 1 else "estável"
    out["leitura"] = overall
    out["texto"] = (f"{overall.upper()} em {len(seasons)} temporadas"
                    + (f" (nota {notes[0]:.2f} → {notes[-1]:.2f})" if len(notes) >= 2 else "")
                    + (f"; sobe em {', '.join(R.DIMS[d][0].lower() for d in up[:3])}" if up else "")
                    + (f"; cai em {', '.join(R.DIMS[d][0].lower() for d in down[:3])}" if down else ""))
    return out


def report(row: Dict[str, Any], universe: pd.DataFrame) -> Dict[str, Any]:
    """Relatório completo de UM atleta (linha do universo do Scout)."""
    fam = R.family(row.get("papel"))
    if not fam or universe is None or universe.empty:
        return {"ok": False, "motivo": "posição desconhecida ou mercado vazio"}
    metrics = R.metrics_from_row(row)
    mins = _n(row.get("minutos_12m")) or 0
    world_ref, n_world = _ref(universe, fam, 900)
    lg = row.get("clube_liga")
    league_pool = universe[universe.get("clube_liga", pd.Series("", index=universe.index)).astype(str) == str(lg)] \
        if lg else universe.iloc[0:0]
    league_ref, n_league = _ref(league_pool, fam, 450)
    nat, age = row.get("nacionalidade"), _n(row.get("idade"))
    if nat and age is not None and "nacionalidade" in universe:
        a = pd.to_numeric(universe.get("idade"), errors="coerce")
        nat_pool = universe[(universe["nacionalidade"].astype(str) == str(nat)) & ((a - age).abs() <= 2)]
    else:
        nat_pool = universe.iloc[0:0]
    nat_ref, n_nat = _ref(nat_pool, fam, 450)
    d_world, d_league, d_nat = _dims(metrics, world_ref), _dims(metrics, league_ref), _dims(metrics, nat_ref)
    level = _n(row.get("ovr_nivel")) or _n(row.get("nivel_competicao_principal"))
    claims: List[Dict[str, Any]] = []
    gaps: List[str] = []
    for d, (lab, _) in R.DIMS.items():
        lab_l = lab.lower()
        if n_league >= LEAGUE_MIN and d_league.get(d, 0) >= TOP:
            claims.append({"tipo": "liga", "dim": d, "texto": f"entre os melhores da {lg} em {lab_l} "
                           f"(P{d_league[d]:.0f} de {n_league} da posição)", "pct": d_league[d], "n": n_league})
        if n_nat >= NAT_MIN and d_nat.get(d, 0) >= NAT_TOP:
            claims.append({"tipo": "nacional", "dim": d, "texto": f"referência entre os {nat} de {age:.0f}±2 anos em "
                           f"{lab_l} (P{d_nat[d]:.0f} de {n_nat})", "pct": d_nat[d], "n": n_nat})
        if n_world >= WORLD_MIN and d in d_world:
            if d_world[d] >= WORLD_ELITE and level is not None and level >= ELITE_LEAGUE_LEVEL:
                claims.append({"tipo": "mundial", "dim": d, "texto": f"nível de elite mundial em {lab_l} "
                               f"(P{d_world[d]:.0f} de {n_world}, liga de nível {level:.2f})", "pct": d_world[d],
                               "n": n_world})
            elif d_world[d] >= WORLD_ABOVE:
                claims.append({"tipo": "mundial", "dim": d, "texto": f"acima da média mundial da posição em {lab_l} "
                               f"(P{d_world[d]:.0f} de {n_world})" + ("" if level is None or level >= ELITE_LEAGUE_LEVEL
                                                                     else " — numa liga de nível mais baixo"),
                               "pct": d_world[d], "n": n_world})
    if n_world < WORLD_MIN:
        gaps.append(f"só {n_world} comparáveis no mundo (mínimo {WORLD_MIN}): sem classificação mundial")
    if n_league < LEAGUE_MIN:
        gaps.append(f"só {n_league} comparáveis na liga (mínimo {LEAGUE_MIN}): sem classificação na liga")
    if n_nat < NAT_MIN:
        gaps.append(f"só {n_nat} comparáveis da mesma nacionalidade e idade (mínimo {NAT_MIN})")
    if mins < 900:
        gaps.append(f"{int(mins)} min no ano: percentis instáveis (amostra pequena)")
    strengths = [(d, v) for d, v in d_world.items() if v >= STRONG]
    weaknesses = [(d, v) for d, v in d_world.items() if v <= WEAK]
    roles = R.best_roles(metrics, fam, R.reference(universe), mins or 1, _n(row.get("qualidade")), k=3) if metrics else []
    q, pot = _n(row.get("qualidade")), _n(row.get("potencial"))
    risks = []
    if mins < 900:
        risks.append("pouca minutagem no último ano")
    if age is not None and age >= 31:
        risks.append(f"{age:.0f} anos: curva de queda física e revenda baixa")
    if row.get("idade_estimada") is True or str(row.get("idade_estimada")).lower() == "true":
        risks.append("idade ESTIMADA pela categoria de base (nenhuma fonte tem o nascimento)")
    if _n(row.get("confianca_pct")) is not None and _n(row.get("confianca_pct")) < 50:
        risks.append(f"nota de baixa confiança ({_n(row.get('confianca_pct')):.0f}%)")
    proj = None
    if q is not None and pot is not None:
        gap = pot - q
        proj = ("pronto: o nível de hoje é o teto provável" if gap < 2 else
                f"pode crescer até {pot:.0f} (+{gap:.0f})" + (" — aposta de médio prazo" if gap >= 8 else ""))
    return {
        "ok": True, "nome": row.get("nome"), "familia": R.FAMILY_LABEL.get(fam, fam), "qualidade": q, "potencial": pot,
        "projecao": proj, "rotulos": sorted(claims, key=lambda c: -c["pct"]), "lacunas": gaps,
        "fortes": [{"dim": d, "rotulo": R.DIMS[d][0], "pct": v} for d, v in sorted(strengths, key=lambda kv: -kv[1])],
        "fracos": [{"dim": d, "rotulo": R.DIMS[d][0], "pct": v} for d, v in sorted(weaknesses, key=lambda kv: kv[1])],
        "funcoes": [{"nome": R.ROLES[r["funcao"]]["nome"] if "funcao" in r and r["funcao"] in R.ROLES else
                     r.get("nome"), "encaixe": r.get("encaixe"), "natural": r.get("familia") == fam} for r in roles],
        "universos": {"mundo": {"n": n_world, "dimensoes": d_world}, "liga": {"n": n_league, "dimensoes": d_league,
                                                                              "nome": lg},
                      "nacional": {"n": n_nat, "dimensoes": d_nat, "nome": nat}},
        "evolucao": evolution(row, world_ref), "riscos": risks,
        "nao_observavel": R.NOT_MEASURED + "; histórico de lesões e salário não estão em fonte aberta",
    }
