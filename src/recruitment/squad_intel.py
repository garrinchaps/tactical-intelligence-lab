"""Rodada 30 — RAIO-X DO ELENCO: o que cada clube REALMENTE precisa, posição por posição.

Para cada grupo de posição (`DEPTH_GROUPS`, os mesmos do painel de profundidade) cada atleta recebe um PAPEL NO ELENCO:

* **titular** — o melhor da posição pela qualidade do Scout (desempate pelos minutos do ano);
* **reserva** / **3ª opção** — os seguintes;
* **jovem em desenvolvimento** — até 21 anos com potencial ≥ qualidade + 5 (projeto, não solução de hoje);
* **pode sair** — contrato termina até a próxima janela (cadastro) ou nota "deve sair/quer sair" (registro);
* **sem nível competitivo** — 24+ anos e 8+ pontos abaixo do titular típico do PRÓPRIO elenco;
* **improvisado** — vem de posição vizinha (só quando a posição natural tem menos de 2 opções).

Depois, a posição é classificada em quatro situações (pedido do usuário, rodada 30):

* **A · Necessidade estrutural** — sem jogador adequado depois das saídas prováveis (0 opções, ou 1 sem reserva);
* **B · Necessidade de melhoria** — há jogadores, mas o melhor que fica está 6+ pontos abaixo do titular típico do
  elenco, OU o titular cai nos jogos grandes (nota contra fortes 0,4+ abaixo da nota contra fracos, 3+ jogos de cada)
  e não há reserva à altura;
* **C · Oportunidade de mercado** — bem servida; só um nome MUITO acima do titular (+6) justificaria contratar
  (o motor de oportunidades preenche);
* **D · Sem necessidade** — nenhuma justificativa esportiva.

Modificadores: **rejuvenescer** (todos com 27+ e nenhum jovem), **experiência** (todos com até 22 anos ou com menos de
900 min no ano), **característica ausente** (o grupo inteiro abaixo de P40 numa dimensão-chave da posição, ex.: lateral
sem desarme). Nada é inventado: sem qualidade medida, o atleta aparece "sem nota" e não conta como certeza.
Os limites (6, 8, 0,4, P40) são EDITORIAIS, declarados aqui, não calibrados.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from src.recruitment import market_intel as MI
from src.scout import roles as R

GROUPS = [  # (chave, rótulo, posições naturais, vizinhas para improviso, dimensões-chave da posição)
    ("GK", "Goleiro", ["GK"], [], ["goleiro", "distribuicao"]),
    ("RB", "Lateral direito", ["RB", "RWB"], ["RM", "CB"], ["desarme", "contencao", "progressao", "cruzamento"]),
    ("CB", "Zagueiro", ["CB"], ["DM"], ["protecao", "desarme", "leitura", "distribuicao"]),
    ("LB", "Lateral esquerdo", ["LB", "LWB"], ["LM", "CB"], ["desarme", "contencao", "progressao", "cruzamento"]),
    ("DM", "Volante", ["DM"], ["CM", "CB"], ["desarme", "leitura", "distribuicao", "volume"]),
    ("CM", "Meia central", ["CM"], ["DM", "AM"], ["progressao", "distribuicao", "volume", "criacao"]),
    ("AM", "Meia ofensivo", ["AM"], ["CM", "LW", "RW"], ["criacao", "progressao", "finalizacao"]),
    ("RW", "Ponta direita", ["RW", "RM"], ["AM", "RWB"], ["drible", "criacao", "finalizacao"]),
    ("LW", "Ponta esquerda", ["LW", "LM"], ["AM", "LWB"], ["drible", "criacao", "finalizacao"]),
    ("ST", "Centroavante", ["ST"], ["LW", "RW", "AM"], ["finalizacao", "presenca", "referencia"]),
]
GROUP_LABEL = {g[0]: g[1] for g in GROUPS}
# vagas de titular por posição: dois zagueiros começam em quase todo desenho (com 3 zagueiros, o 3º já aparece como
# "reserva" e o raio-X fica um pouco mais exigente — o lado seguro)
STARTERS = {"CB": 2}
YOUNG = 21
STARTER_MINUTES = 1350
QUALITY_GAP = 6.0
NO_LEVEL_GAP = 8.0
BIG_GAMES_DROP = .4
MISSING_TRAIT_PCT = 40.0
SITUATION = {
    "A": ("A · Necessidade estrutural", "#EF4444"),
    "B": ("B · Necessidade de melhoria", "#F59E0B"),
    "C": ("C · Só oportunidade de mercado", "#3B82F6"),
    "D": ("D · Sem necessidade", "#22C55E"),
}


def _n(v) -> Optional[float]:
    x = pd.to_numeric(v, errors="coerce")
    return None if pd.isna(x) else float(x)


def club_reference(roster: pd.DataFrame) -> Optional[float]:
    """Titular típico do PRÓPRIO elenco: mediana dos 11 melhores (com 6+ notas)."""
    q = pd.to_numeric(roster.get("qualidade"), errors="coerce").dropna().sort_values(ascending=False) \
        if roster is not None and not roster.empty and "qualidade" in roster else pd.Series(dtype=float)
    return float(q.head(11).median()) if len(q) >= 6 else None


def big_games(evaluations: Optional[pd.DataFrame], name: Any, club_aliases: List[str]) -> Optional[Dict[str, Any]]:
    """Nota contra adversários fortes × fracos (avaliações do laboratório, `src/scout/evaluation.py`)."""
    if evaluations is None or evaluations.empty or not name:
        return None
    from src.data_lake.ids import player_core, team_core

    core = player_core(str(name))
    tcs = {team_core(a) for a in club_aliases if a}
    ev = evaluations[evaluations["core"].astype(str) == core] if "core" in evaluations else evaluations.iloc[0:0]
    if tcs and "team_name" in ev:
        ev = ev[ev["team_name"].map(lambda t: team_core(str(t)) in tcs)]
    if ev.empty:
        return None
    ev = ev.sort_values(["season", "minutes"], ascending=[False, False]) if "season" in ev else ev
    r = ev.iloc[0]
    gs, gw = _n(r.get("games_strong")), _n(r.get("games_weak"))
    rs, rw = _n(r.get("rating_strong")), _n(r.get("rating_weak"))
    if not gs or not gw or gs < 3 or gw < 3 or rs is None or rw is None:
        return {"medido": False, "texto": "poucos jogos contra fortes/fracos para comparar", "temporada": r.get("season")}
    d = rs - rw
    return {"medido": True, "nota_fortes": round(rs, 2), "nota_fracos": round(rw, 2), "dif": round(d, 2),
            "jogos_fortes": int(gs), "jogos_fracos": int(gw), "temporada": r.get("season"),
            "competicao": r.get("comp"),
            "texto": (f"nota {rs:.2f} contra fortes ({int(gs)} jogos) × {rw:.2f} contra fracos ({int(gw)}) — "
                      + ("cai nos jogos grandes" if d <= -BIG_GAMES_DROP else "mantém o nível nos jogos grandes"
                         if d > -.25 else "cai um pouco nos jogos grandes"))}


def _dims(row: Dict[str, Any], refs: Dict[str, Dict[str, np.ndarray]]) -> Dict[str, float]:
    fam = R.family(row.get("papel"))
    ref = refs.get(fam) or {}
    if not ref:
        return {}
    m = R.metrics_from_row(row)
    mins = _n(row.get("minutos_12m")) or 0
    if mins < 300 or not m:
        return {}
    return {k: round(v["pct"]) for k, v in R.dim_scores(m, ref).items()}


def _with_metrics(roster: pd.DataFrame, universe: Optional[pd.DataFrame]) -> pd.DataFrame:
    """Completa os números por 90 do elenco com a linha do mesmo atleta no universo (pelo `pid`)."""
    if universe is None or universe.empty or "pid" not in roster or "pid" not in universe:
        return roster
    keys = [k for k in R.METRICS if k in universe.columns]
    if not keys:
        return roster
    u = universe.drop_duplicates("pid").set_index("pid")[keys]
    r = roster.copy()
    for k in keys:
        mapped = r["pid"].map(u[k])
        r[k] = pd.to_numeric(r[k], errors="coerce").combine_first(mapped) if k in r else mapped
    return r


def xray(roster: pd.DataFrame, universe: Optional[pd.DataFrame] = None, all_notes: Optional[List[Dict]] = None,
         evaluations: Optional[pd.DataFrame] = None, club: str = "", club_aliases: Optional[List[str]] = None,
         used_roles: Optional[set] = None, today: Optional[_dt.date] = None,
         starters: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """Raio-X completo do elenco: grupos com papéis no elenco, situação A/B/C/D e o alvo de cada posição.
    `starters` (rodada 34): titulares por posição da formação escolhida (ex.: 2 volantes no 4-2-3-1); padrão STARTERS."""
    st_map = {**STARTERS, **(starters or {})}
    all_notes = all_notes or []
    aliases = list(club_aliases or ([club] if club else []))
    if roster is None or roster.empty or "papel" not in roster:
        return {"grupos": [], "referencia": None, "avisos": ["elenco sem posições identificadas"], "clube": club}
    r = _with_metrics(roster.reset_index(drop=True), universe)
    ref_q = club_reference(r)
    refs = R.reference(universe) if universe is not None and not universe.empty else R.reference(r)
    groups = []
    used = set(used_roles or [])
    for key, label, natural, neighbors, key_dims in GROUPS:
        g = r[r["papel"].isin(natural)].copy()
        if g.empty and used and not (set(natural) & used):
            continue                                   # o time nem usa essa posição (ex.: sem pontas no 3-5-2)
        g["_q"] = pd.to_numeric(g.get("qualidade"), errors="coerce").where(lambda x: x > 0)
        g["_m"] = pd.to_numeric(g.get("minutos_12m"), errors="coerce").fillna(0)
        g = g.sort_values(["_q", "_m"], ascending=[False, False], na_position="last")
        players = []
        for i, row in enumerate(g.to_dict("records")):
            q, age, pot = _n(row.get("qualidade")), _n(row.get("idade")), _n(row.get("potencial"))
            q = None if q is not None and q <= 0 else q          # nota 0 = sem nota (desconhecido não vira zero)
            pot = None if pot is not None and pot <= 0 else pot
            mins = _n(row.get("minutos_12m"))
            contract = MI.contract_status(row, all_notes, club or row.get("clube"), today=today)
            bg = big_games(evaluations, row.get("nome"), aliases)
            tags = []
            leaving = contract["situacao"] == "sai" or (contract["situacao"] == "incerto"
                                                         and contract.get("meses") is not None
                                                         and contract["meses"] <= 7)
            young = (age is not None and age <= YOUNG and pot is not None and q is not None and pot >= q + 5
                     and not (i < st_map.get(key, 1) and (mins or 0) >= STARTER_MINUTES))      # titular que joga muito já está pronto
            no_level = (ref_q is not None and q is not None and age is not None and age >= 24
                        and q <= ref_q - NO_LEVEL_GAP)
            n_st = st_map.get(key, 1)
            role = "titular" if i < n_st else "reserva" if i == n_st else "3ª opção" if i == n_st + 1 \
                else "opção de elenco"
            if young and i > 0:
                role = "jovem em desenvolvimento"
            if leaving:
                tags.append("pode sair")
            if no_level:
                tags.append("sem nível competitivo")
            if q is None:
                tags.append("sem nota")
            pn = MI.player_notes(all_notes, row.get("nome"), club or None)
            players.append({
                "nome": row.get("nome"), "pid": row.get("pid"), "papel": row.get("papel"), "idade": age,
                "qualidade": q, "potencial": pot, "minutos_12m": _n(row.get("minutos_12m")),
                "valor_mercado_eur": _n(row.get("valor_mercado_eur")), "papel_no_elenco": role, "marcas": tags,
                "contrato": contract, "jogos_grandes": bg, "dimensoes": _dims(row, refs),
                "notas": [{"texto": n.get("texto"), "status": n["status_rotulo"], "tipo": n.get("tipo")} for n in pn],
                "fica": not leaving, "jovem": young, "sem_nivel": no_level,
            })
        improvised = []
        if len(players) < 2:
            imp = r[r["papel"].isin(neighbors)].copy()
            imp["_q"] = pd.to_numeric(imp.get("qualidade"), errors="coerce")
            for row in imp.sort_values("_q", ascending=False, na_position="last").head(2).to_dict("records"):
                improvised.append({"nome": row.get("nome"), "papel": row.get("papel"),
                                   "qualidade": _n(row.get("qualidade")), "papel_no_elenco": "improvisado"})
        grp = classify(key, label, players, improvised, ref_q, key_dims, n_starters=st_map.get(key, 1))
        grp["excesso"] = surplus(players, st_map.get(key, 1))
        grp["horizonte"] = succession(players, st_map.get(key, 1), ref_q)
        groups.append(grp)
    order = {"A": 0, "B": 1, "C": 2, "D": 3}
    groups.sort(key=lambda x: (order[x["situacao"]], -(x["urgencia"] or 0)))
    return {"clube": club, "grupos": groups, "referencia": None if ref_q is None else round(ref_q, 1),
            "avisos": [] if ref_q is not None else ["menos de 6 notas no elenco: sem titular típico de referência"],
            "regras": {"diferenca_qualidade": QUALITY_GAP, "sem_nivel": NO_LEVEL_GAP, "queda_jogos_grandes": BIG_GAMES_DROP,
                       "caracteristica_ausente_pct": MISSING_TRAIT_PCT, "jovem_ate": YOUNG}}


def current_profile(players: List[Dict[str, Any]]) -> Dict[str, float]:
    """Perfil das OPÇÕES ATUAIS que ficam: a MEDIANA de cada característica entre quem tem números (regra declarada:
    "melhor que as opções atuais" = acima do atleta típico da posição, não acima do melhor número de cada um)."""
    vals: Dict[str, List[float]] = {}
    for p in players:
        if p.get("fica"):
            for d, v in (p.get("dimensoes") or {}).items():
                vals.setdefault(d, []).append(float(v))
    return {d: float(np.median(v)) for d, v in vals.items() if v}


def classify(key: str, label: str, players: List[Dict], improvised: List[Dict], ref_q: Optional[float],
             key_dims: List[str], n_starters: Optional[int] = None) -> Dict[str, Any]:
    """Situação A/B/C/D da posição + alvo (o que o reforço precisa ser) + porquês."""
    staying = [p for p in players if p["fica"]]
    ready = [p for p in staying if p["qualidade"] is not None and not p["sem_nivel"] and not p["jovem"]]
    youngs = [p for p in staying if p["jovem"]]
    leaving = [p for p in players if not p["fica"]]
    n_st = n_starters or STARTERS.get(key, 1)
    rated = sorted([p for p in staying if p["qualidade"] is not None], key=lambda p: -p["qualidade"])
    # com 2 vagas, a régua é o titular MAIS FRACO (é a vaga que o reforço disputa)
    starter = rated[n_st - 1] if len(rated) >= n_st else (rated[-1] if rated else None)
    best = starter["qualidade"] if starter else None
    why: List[str] = []
    mods: List[str] = []
    if leaving:
        why.append("pode(m) sair: " + ", ".join(f"{p['nome']} ({p['contrato']['texto']})" for p in leaving))
    situation, urg = "D", 10.0
    if not ready and not staying:
        situation, urg = "A", 90.0
        why.append("ninguém fica na posição" + (" — hoje só improvisos: " + ", ".join(
            str(i["nome"]) for i in improvised) if improvised else ""))
    elif n_st > 1 and len(rated) < n_st:
        situation, urg = "A", 85.0
        why.append(f"só {len(rated)} {label.lower()} com nota que fica para {n_st} vagas de titular")
    elif len(ready) <= n_st and not youngs and len(staying) <= n_st:
        situation, urg = "A", 80.0
        why.append(f"só {len(staying)} opção(ões) que fica(m) para {n_st} vaga(s) de titular e nenhum reserva — "
                   "uma lesão deixa a posição sem ninguém")
    elif ref_q is not None and best is not None and ref_q - best >= QUALITY_GAP:
        situation, urg = "B", float(min(85, 55 + 3 * (ref_q - best - QUALITY_GAP)))
        why.append(f"o melhor que fica tem {best:.0f}, {ref_q - best:.0f} abaixo do titular típico do elenco "
                   f"({ref_q:.0f}) — falta qualidade, não quantidade")
    if starter and starter.get("jogos_grandes") and starter["jogos_grandes"].get("medido") \
            and starter["jogos_grandes"]["dif"] <= -BIG_GAMES_DROP and situation in ("C", "D"):
        backup_ok = any(p is not starter and p["qualidade"] is not None and p["qualidade"] >= best - 3 for p in ready)
        if not backup_ok:
            situation, urg = "B", 60.0
            why.append(f"o titular {starter['nome']} cai nos jogos grandes ({starter['jogos_grandes']['texto']}) e não "
                       "há reserva à altura")
    k = n_st - 1                                       # 2 vagas = um titular a mais antes de contar reservas
    deep = len(ready) >= 3 + k or (len(ready) >= 2 + k and len(youngs) >= 1) or \
        (len(ready) >= 1 + k and len(youngs) >= 2)
    if situation == "D" and not deep:
        situation, urg = "C", 35.0
        why.append(f"{len(ready)} opção(ões) pronta(s)" + (f" + {len(youngs)} jovem(ns) em formação" if youngs else "")
                   + ": elenco raso — um reserva à altura ou um nome claramente acima do titular seria ganho real")
    elif situation == "D":
        why.append(f"{len(ready)} opção(ões) pronta(s)" + (f" + {len(youngs)} jovem(ns) em formação" if youngs else "")
                   + " — posição profunda: não precisa contratar (só uma oportunidade rara, muito acima do titular)")
    ages = [p["idade"] for p in staying if p["idade"] is not None]
    if staying and ages and len(ages) == len(staying) and min(ages) >= 27 and not youngs:
        mods.append("rejuvenescer")
        why.append("todos os que ficam têm 27+ anos e não há jovem: o reforço deve ser JOVEM")
    mins = [p["minutos_12m"] for p in staying if p["minutos_12m"] is not None]
    if len(staying) >= 2 and ages and len(ages) == len(staying) and max(ages) <= 22:
        mods.append("experiencia")
        why.append("todos os que ficam têm até 22 anos: falta alguém experiente para a posição")
    elif len(staying) >= 2 and len(mins) == len(staying) and max(mins) < 900:
        mods.append("experiencia")
        why.append("nenhum dos que ficam jogou 900 minutos no ano: falta alguém rodado para a posição")
    bar = (ref_q if ref_q is not None else best)
    prospects = [p for p in staying if p["idade"] is not None and p["idade"] <= 24 and p["potencial"] is not None
                 and bar is not None and p["potencial"] >= bar + 3]
    if len(staying) >= 2 and situation in ("C", "D") and bar is not None and not prospects \
            and "rejuvenescer" not in mods:
        mods.append("potencial")
        why.append("nenhum jogador de até 24 anos com potencial acima do titular típico do elenco: falta um JOVEM de "
                   "potencial para o futuro da posição")
        if situation == "D":
            situation, urg = "C", max(urg, 40.0)
    missing = []
    measured = [p for p in staying if p["dimensoes"]]
    if measured:
        for d in key_dims:
            vals = [p["dimensoes"][d] for p in measured if d in p["dimensoes"]]
            if vals and max(vals) < MISSING_TRAIT_PCT:
                missing.append(d)
    if missing:
        mods.append("caracteristica")
        why.append("ninguém da posição tem " + ", ".join(R.DIMS[d][0].lower() for d in missing)
                   + f" acima de P{MISSING_TRAIT_PCT:.0f} da mesma posição — o reforço precisa trazer isso")
        if situation in ("C", "D"):
            situation, urg = "B", max(urg, 50.0)
    target = _target(situation, starter, staying, youngs, mods, missing, ref_q, n_st)
    if n_st > 1 and starter:
        why.append(f"{n_st} vagas de titular: a régua é o titular mais fraco que fica ({starter['nome']}, "
                   f"{best:.0f})")
    return {"chave": key, "rotulo": label, "situacao": situation, "situacao_rotulo": SITUATION[situation][0],
            "cor": SITUATION[situation][1], "urgencia": round(urg), "jogadores": players, "improvisados": improvised,
            "ficam": len(staying), "prontos": len(ready), "jovens": len(youngs), "saem": len(leaving),
            "melhor": best, "titular": starter["nome"] if starter else None, "vagas": n_st, "modificadores": mods,
            "faltando": missing, "porques": why, "alvo": target}


def _target(situation, starter, staying, youngs, mods, missing, ref_q, n_st: int = 1) -> Dict[str, Any]:
    """O que o reforço precisa ser para MELHORAR o elenco (nunca "mais um")."""
    best = starter["qualidade"] if starter else None
    second = sorted([p["qualidade"] for p in staying if p["qualidade"] is not None], reverse=True)[n_st:n_st + 1]
    second = second[0] if second else None
    young_pot = max((p["potencial"] for p in youngs if p["potencial"] is not None), default=None)
    t = {"minimo_titular": None, "minimo_reserva": None, "potencial_minimo_jovem": None, "idade_max": None,
         "idade_min": None, "dimensoes": list(missing), "papel": "titular", "texto": ""}
    if situation == "A":
        t["minimo_titular"] = round((ref_q - 4) if ref_q is not None else 0, 1) if ref_q is not None else None
        t["texto"] = "um titular para a posição (nível do titular típico do elenco ou acima)"
    elif situation == "B":
        t["minimo_titular"] = round(max(best or 0, (ref_q or 0) - 2) + 2, 1) if (best or ref_q) else None
        t["texto"] = (f"melhor que {starter['nome']} ({best:.0f})" if starter and best is not None
                      else "um titular de nível") + (" e com " + ", ".join(R.DIMS[d][0].lower() for d in missing)
                                                     if missing else "")
    elif situation == "C":
        t["minimo_titular"] = round((best or 0) + 6, 1) if best is not None else None
        t["texto"] = (f"só vale se for MUITO acima de {starter['nome']} ({best:.0f} → {best + 6:.0f}+)"
                      if starter and best is not None else "só oportunidade excepcional")
    else:
        t["minimo_titular"] = round((best or 0) + 8, 1) if best is not None else None
        t["texto"] = "não contratar (só uma oportunidade rara, muito acima do titular)"
    if second is not None:
        t["minimo_reserva"] = round(second + 2, 1)
    if young_pot is not None:
        t["potencial_minimo_jovem"] = round(young_pot + 2, 1)
    if "rejuvenescer" in mods:
        t["idade_max"] = 24
    if "experiencia" in mods:
        t["idade_min"] = 25
    if "potencial" in mods or "rejuvenescer" in mods:
        t["jovem_prioridade"] = True
        if bar_young := (t.get("potencial_minimo_jovem") or (round(ref_q + 3, 1) if ref_q is not None else None)):
            t["potencial_minimo_jovem"] = bar_young
        t["texto"] += " · prioridade: um JOVEM de potencial (até 24 anos)"
    return t


def summary_text(x: Dict[str, Any]) -> List[str]:
    """Frases do raio-X em linguagem de futebol (para o Chat e o dossiê)."""
    out = []
    for g in x.get("grupos", []):
        if g["situacao"] in ("A", "B"):
            out.append(f"{g['rotulo']} — {g['situacao_rotulo']}: " + "; ".join(g["porques"][:3]) + ".")
    if not out:
        out.append("Nenhuma posição com necessidade estrutural ou de melhoria pela regra: contratações só por "
                   "oportunidade de mercado.")
    return out


def formation_plan(formation: str) -> Optional[Dict[str, Any]]:
    """Rodada 34: posições usadas e titulares por grupo do raio-X numa formação ("4-2-3-1" → 2 volantes, 1 meia
    ofensivo, pontas, 1 centroavante). None quando a formação não existe na lista do laboratório."""
    from src.squad.formations import FORMATIONS

    slots = FORMATIONS.get(str(formation or "").strip())
    if not slots:
        return None
    used, starters = set(), {}
    for role, _x, _y in slots:
        used.add(role)
        key = next((g[0] for g in GROUPS if role == g[0] or role in g[2]), None)
        if key:
            starters[key] = starters.get(key, 0) + 1
            used |= set(next(g[2] for g in GROUPS if g[0] == key))
    return {"formacao": formation, "usadas": used, "titulares": starters}


SURPLUS_AGE = 25             # abaixo disto, sobra de elenco ainda é desenvolvimento
SURPLUS_MINUTES = 900        # joga pouco no último ano


def surplus(players: List[Dict[str, Any]], n_starters: int = 1) -> List[Dict[str, Any]]:
    """Rodada 34 — detector de redundância: quem sobra na posição além dos titulares + 2 reservas, não é jovem em
    desenvolvimento, tem 25+ anos e jogou menos de 900 min no último ano. É sugestão de liberar/emprestar, com o
    motivo; idade ou minutos desconhecidos = não entra (nunca chuta)."""
    staying = [p for p in players if p.get("fica")]
    depth = n_starters + 2
    if len(staying) <= depth:
        return []
    out = []
    for p in staying[depth:]:                              # já vêm ordenados por qualidade (melhor primeiro)
        age, mins = p.get("idade"), p.get("minutos_12m")
        if p.get("jovem") or age is None or mins is None or age < SURPLUS_AGE or mins >= SURPLUS_MINUTES:
            continue
        out.append({"nome": p.get("nome"), "idade": age, "minutos_12m": mins, "qualidade": p.get("qualidade"),
                    "motivo": f"possível excedente — {len(staying)} opções para {n_starters} vaga(s); {age:.0f} anos e "
                              f"{mins:.0f} min no último ano (critério: além de titulares + 2 reservas, "
                              f"{SURPLUS_AGE}+ anos e < {SURPLUS_MINUTES} min). Avaliar empréstimo ou saída: o critério "
                              "não vê lesão, contrato nem o que o técnico pensa"})
    return out


DECLINE_AGE = 33             # limiar editorial do ALERTA de planejamento (não é previsão de queda)
SUCCESSOR_GAP = 4            # sucessor = fica, tem nota e está a até 4 pontos do titular (ou é jovem de potencial)


def succession(players: List[Dict[str, Any]], n_starters: int = 1, ref_q: Optional[float] = None,
               years: int = 3) -> Dict[str, Any]:
    """Rodada 34 — planejamento de 3 temporadas por IDADE (regra declarada, não previsão): em que temporada cada
    titular chega aos 33 e se há opção interna parecida. Idade desconhecida = não entra."""
    staying = [p for p in players if p.get("fica")]
    starters = staying[:n_starters]
    bench = staying[n_starters:]
    alerts = []
    for s in starters:
        age, q = s.get("idade"), s.get("qualidade")
        if age is None:
            continue
        when = max(0, int(DECLINE_AGE - age + 0.999))
        if when > years:
            continue
        succ = [b for b in bench if b.get("idade") is not None and b["idade"] + when < DECLINE_AGE - 3
                and ((q is not None and b.get("qualidade") is not None and b["qualidade"] >= q - SUCCESSOR_GAP)
                     or (b.get("jovem") and b.get("potencial") is not None and q is not None
                         and b["potencial"] >= q))]
        alerts.append({"titular": s.get("nome"), "idade": age, "em_temporadas": when,
                       "sucessor": succ[0].get("nome") if succ else None,
                       "texto": (f"Alerta de planejamento: {s.get('nome')} ({age:.0f}) chega aos {DECLINE_AGE} "
                                 + ("já nesta temporada" if when == 0 else f"em {when} temporada(s)")
                                 + (f" — opção interna com nota parecida: {succ[0].get('nome')}" if succ else
                                    " — nenhuma opção interna com nota parecida: vale pensar na reposição"))})
    return {"regra": f"alerta por idade, critério editorial (não é previsão): titular que chega aos {DECLINE_AGE}; "
                     f"opção interna = até {SUCCESSOR_GAP} pontos abaixo dele ou jovem com potencial ≥ a nota dele. "
                     "A idade sozinha não prevê queda — muitos rendem bem depois disso.", "alertas": alerts}

