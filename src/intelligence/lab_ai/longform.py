"""
Rodada 28o — respostas LONGAS que a pergunta pede (reclamação do usuário, 14/12/2026, com prints da final da Copa 2022):

* "Faça uma análise tática completa…" devolvia só o resultado/pênaltis; "compare Messi e Mbappé" devolvia a ficha de UM
  jogador; "avalie o Emiliano Martínez e compare com o Lloris" devolvia duas fichas de jogador de linha (passes, toques)
  sem defesas, gols sofridos nem pênaltis; "ranking dos melhores defensores por posição" devolvia 3 volantes da França.

Este módulo atende esses quatro formatos com seções próprias e texto corrido (sem os rótulos fixos "Resposta direta /
Os números / Leitura / Limite" em toda resposta). Cada número vem dos dados do jogo (lances ou estatísticas da fonte);
o que a fonte não mede aparece como lacuna, nunca como zero.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from src.intelligence.lab_ai.reasoning import Game, _f, _fold, fmt

# ------------------------------------------------------------------------------------------------- gatilhos
FULL = re.compile(r"analise (tatica )?(completa|detalhada|profunda|geral|inteira)|relatorio (completo|tatico|do jogo|da partida)|"
                  r"raio-?x (do jogo|da partida|completo)|analise (todo|o jogo todo|o jogo inteiro|a partida inteira)|"
                  r"(faca|faz|quero|me de|me da) (uma |um )?(analise|relatorio|leitura) (completa|completo|detalhad|geral|tatic)")
PAIR = re.compile(r"\bcompar\w*|\bversus\b|\bvs\.?\b|\bx\b|quem foi melhor|quem jogou melhor|diferenca entre")
GK = re.compile(r"goleir|\bdefesas?\b|\barqueiro|guarda-?redes|\blloris\b|\bdibu\b")
DEF_POS = re.compile(r"(ranking|lista|melhores|piores|destaques?) .{0,40}(defens|defesa|marcac|zagueir|lateral)\w* .{0,30}"
                     r"(por (posicao|setor|funcao)|em cada (posicao|setor|funcao))|(por posicao|por setor) .{0,30}(defens|defesa)")


def _players(g: Game, team: Optional[str] = None) -> pd.DataFrame:
    from src.intelligence.lab_ai.brain import _players as P

    return P(g, team)


def _num(row: pd.Series, *keys: str) -> Optional[float]:
    for k in keys:
        if k in row.index:
            v = _f(row.get(k))
            if v is not None:
                return v
    return None


def _is_gk(g: Game, name: str, row: Optional[pd.Series] = None) -> bool:
    pos = str((row.get("position") if row is not None else "") or "")
    if re.search(r"goalkeeper|goleiro|^gk$|^g$", pos, flags=re.I):
        return True
    if g.events is not None and "position_name" in g.events:
        p = g.events.loc[g.events["player_name"] == name, "position_name"].dropna()
        if not p.empty and "Goalkeeper" in str(p.mode().iloc[0]):
            return True
    return False


# ------------------------------------------------------------------------------------------------- goleiro
def gk_profile(g: Game, name: str) -> Dict[str, Any]:
    """Números de goleiro: chutes no alvo enfrentados, defesas, gols sofridos, xG enfrentado, pênaltis da disputa."""
    from src.intelligence.lab_ai.brain import _pteam

    team = _pteam(g, name) or ""
    opp = g.other(team) if team else ""
    out: Dict[str, Any] = {"nome": name, "time": team, "rival": opp}
    p = _players(g)
    row = p[p["player"] == name].iloc[0] if not p.empty and (p["player"] == name).any() else pd.Series(dtype=object)
    out["minutos"] = _num(row, "minutes")
    out["passes"] = (_num(row, "accurate_passes"), _num(row, "accurate_passes_total"))
    ev = g.events
    if ev is not None and not ev.empty and opp:
        per = pd.to_numeric(ev["period"], errors="coerce").fillna(1)
        sh = ev[(ev["type_name"] == "Shot") & (ev["team_name"] == opp)]
        reg, so = sh[per[sh.index] <= 4], sh[per[sh.index] == 5]
        oc = reg["shot_outcome_name"].astype(str)
        on = reg[oc.isin(["Goal", "Saved", "Saved to Post", "Saved Off Target"])]
        goals = reg[oc.eq("Goal")]
        pens = goals["shot_type_name"].astype(str).eq("Penalty").sum() if "shot_type_name" in goals else 0
        xg = pd.to_numeric(reg["shot_statsbomb_xg"], errors="coerce")
        xg_on = pd.to_numeric(on["shot_statsbomb_xg"], errors="coerce")
        np_on = on[~on["shot_type_name"].astype(str).eq("Penalty")] if "shot_type_name" in on else on
        out.update(chutes=len(reg), no_alvo=len(on), defesas=int(oc.isin(["Saved", "Saved to Post", "Saved Off Target"]).sum()),
                   gols=len(goals), gols_penalti=int(pens), xg_contra=float(xg.fillna(0).sum()),
                   xg_no_alvo=float(xg_on.fillna(0).sum()), xg_no_alvo_sem_pen=float(pd.to_numeric(
                       np_on["shot_statsbomb_xg"], errors="coerce").fillna(0).sum()),
                   gols_sem_pen=len(goals) - int(pens))
        big = reg[oc.isin(["Saved", "Saved to Post"])].assign(xg_s=pd.to_numeric(reg["shot_statsbomb_xg"], errors="coerce"))
        big = big.sort_values("xg_s", ascending=False).head(2)
        out["grandes_defesas"] = [(int(_f(r.minute) or 0) + 1, str(r.player_name), float(r.xg_s or 0)) for r in big.itertuples()
                                  if (r.xg_s or 0) >= .1]
        if not so.empty:
            so_oc = so["shot_outcome_name"].astype(str)
            out["disputa"] = {"cobrancas": len(so), "defendidas": int(so_oc.isin(["Saved", "Saved to Post"]).sum()),
                              "fora": int(so_oc.isin(["Off T", "Post", "Wayward"]).sum()), "gols": int(so_oc.eq("Goal").sum()),
                              "batedores": [(str(r.player_name), str(r.shot_outcome_name)) for r in so.itertuples()]}
        mine = ev[(ev["player_name"] == name)]
        out["saidas"] = int(mine["type_name"].isin(["Clearance"]).sum()) if not mine.empty else None
        lp = mine[(mine["type_name"] == "Pass")]
        if not lp.empty and "pass_length" in lp:
            longp = lp[pd.to_numeric(lp["pass_length"], errors="coerce") >= 32]
            out["longos"] = (int(longp["pass_outcome_name"].isna().sum()), len(longp))
    else:                                               # estatísticas da fonte (FotMob/ESPN)
        out.update(defesas=_num(row, "defesas_goleiro", "saves"), gols=_num(row, "gols_sofridos_goleiro", "goals_conceded"),
                   xg_no_alvo=_num(row, "expected_goals_on_target_faced", "xgot_faced"),
                   evitados=_num(row, "goals_prevented"))
        if opp:
            out["no_alvo"] = g.v("shots_on_target", opp)
    return out


def _gk_text(d: Dict[str, Any], g: Game) -> Tuple[str, List[str]]:
    name, team = d["nome"], g.pt(d.get("time") or "")
    lines = []
    if d.get("no_alvo") is not None:
        lines.append(f"enfrentou {d.get('chutes', '—') if d.get('chutes') is not None else '—'} finalizações, "
                     f"{int(d['no_alvo'])} no gol; fez {int(d.get('defesas') or 0)} defesa(s) e sofreu {int(d.get('gols') or 0)} "
                     f"gol(s)" + (f" ({d['gols_penalti']} de pênalti)" if d.get("gols_penalti") else ""))
    if d.get("xg_no_alvo") is not None and d.get("gols_sem_pen") is not None:
        prev = d["xg_no_alvo_sem_pen"] - d["gols_sem_pen"]
        lines.append(f"sem contar pênaltis, os chutes no gol contra ele valiam xG {fmt(d['xg_no_alvo_sem_pen'], 2)} e "
                     f"entraram {d['gols_sem_pen']} — " + (f"evitou ~{fmt(prev, 2)} gol(s) a mais que o esperado"
                                                          if prev > .15 else f"levou ~{fmt(-prev, 2)} gol(s) acima do esperado"
                                                          if prev < -.15 else "dentro do esperado")
                     + " (estimativa pelo xG antes do chute; não é o xG pós-chute oficial)")
    elif d.get("evitados") is not None:
        lines.append(f"gols evitados pela fonte: {fmt(d['evitados'], 2)}")
    for m, who, x in d.get("grandes_defesas") or []:
        lines.append(f"defesa importante aos {m}' em chute de {who} (xG {fmt(x, 2)})")
    if d.get("disputa"):
        s = d["disputa"]
        lines.append(f"na disputa de pênaltis enfrentou {s['cobrancas']} cobranças: defendeu {s['defendidas']}, "
                     f"{s['fora']} foram para fora e {s['gols']} entraram")
    if d.get("longos") and d["longos"][1]:
        lines.append(f"no jogo com os pés: {d['longos'][0]}/{d['longos'][1]} passes longos certos")
    elif d.get("passes") and d["passes"][1]:
        lines.append(f"no jogo com os pés: {fmt(d['passes'][0], 0)}/{fmt(d['passes'][1], 0)} passes certos")
    return f"**{name}** ({team})", lines


def h_goalkeepers(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import players_in

    names = [n for n in players_in(g, q) if _is_gk(g, n)]
    if not names:
        if not re.search(r"goleir", _fold(q)):
            return None
        names = [n for n in _players(g)["player"] if _is_gk(g, n)] if not _players(g).empty else []
    if not names:
        return None
    if re.search(r"compar|\bcom o\b|\bx\b|versus|\be o\b", _fold(q)) and len(names) == 1:
        others = [n for n in _players(g)["player"] if _is_gk(g, n) and n not in names]
        names += others[:1]
    profs = [gk_profile(g, n) for n in names[:2]]
    paras = []
    for d in profs:
        head, lines = _gk_text(d, g)
        paras.append(head + ": " + "; ".join(lines) + "." if lines else head + ": a fonte não traz números de goleiro.")
    verdict = ""
    if len(profs) == 2 and all(p.get("xg_no_alvo_sem_pen") is not None for p in profs):
        a, b = profs
        pa, pb = (a["xg_no_alvo_sem_pen"] - a["gols_sem_pen"]), (b["xg_no_alvo_sem_pen"] - b["gols_sem_pen"])
        sa, sb = (a.get("disputa") or {}).get("defendidas", 0), (b.get("disputa") or {}).get("defendidas", 0)
        best = a if (pa + .7 * sa) >= (pb + .7 * sb) else b
        other = b if best is a else a
        why = []
        pbest = pa if best is a else pb
        if abs(pa - pb) > .15:
            why.append("evitou gols acima do esperado com a bola rolando" if pbest > .15 else
                       "com a bola rolando ficou mais perto do esperado que o rival")
        if (best.get("disputa") or {}).get("defendidas", 0) > (other.get("disputa") or {}).get("defendidas", 0):
            why.append("pegou pênalti na disputa")
        if best.get("grandes_defesas"):
            m, who, x = best["grandes_defesas"][0]
            why.append(f"fez a defesa mais difícil do jogo ({who}, {m}')")
        verdict = (f"Pesando o que cada um fez, **{best['nome']}** teve a atuação mais decisiva no gol"
                   + (": " + ", ".join(why) if why else "") + ". " +
                   f"{other['nome']} não ficou devendo em tudo — " +
                   ("sofreu gols de pênalti, que pesam pouco contra o goleiro" if other.get("gols_penalti") else
                    "os gols que levou vieram de chances que já eram boas para o atacante") + ".")
    note = ("A nota geral do laboratório (passes, toques, recuperações) foi feita para jogador de linha e subestima "
            "goleiro — por isso aqui a avaliação é pelos números de goleiro.") if g.has_events else ""
    out = [verdict] if verdict else []
    out += paras
    if note:
        out.append(f"_{note}_")
    return "\n\n".join(x for x in out if x)


# ------------------------------------------------------------------------------------------------- dois jogadores
DIMS = [  # (dimensão, [(rótulo, chaves)], maior é melhor)
    ("Participação", [("toques na bola", ("touches",)), ("passes certos", ("accurate_passes",))], True),
    ("Finalização", [("gols", ("totalGoals", "goals")), ("finalizações", ("totalShots", "shots_total")),
                     ("no gol", ("shotsOnTarget", "shots_on_target")), ("xG", ("xg", "expected_goals"))], True),
    ("Criação", [("assistências", ("goalAssists", "assists")), ("passes para finalização", ("chances_created",)),
                 ("xA", ("xa", "expected_assists")), ("xT (ameaça criada)", ("xt",))], True),
    ("Progressão", [("dribles certos", ("dribbles_succeeded",)), ("conduções", ("conducoes",)),
                    ("passes progressivos", ("passes_progressivos",)), ("passes que quebram linhas",
                                                                       ("quebras_de_linha", "line_breaking_passes"))], True),
    ("Sem a bola", [("desarmes", ("matchstats.headers.tackles", "tackles")), ("interceptações", ("interceptions",)),
                    ("recuperações", ("recoveries",)), ("pressões", ("pressoes",))], True),
    ("Cuidado com a bola", [("perdas de bola", ("dispossessed",)), ("passes errados", ("passes_errados",))], False),
]


def _decisive(g: Game, name: str) -> List[str]:
    out = []
    for e in g.timeline:
        if e.get("type") == "Goal" and e.get("player") == name:
            out.append(f"gol aos {int(_f(e.get('minute')) or 0)}'")
    for s in g.shootout or []:
        if s.get("jogador") == name or s.get("player") == name:
            out.append("converteu na disputa de pênaltis" if s.get("gol") else "errou na disputa de pênaltis")
    return out


def h_two_players(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import players_in

    names = players_in(g, q)
    if len(names) < 2:
        return None
    a, b = names[:2]
    if _is_gk(g, a) and _is_gk(g, b):
        return h_goalkeepers(g, q, team, memory)
    p = _players(g)
    ra, rb = p[p["player"] == a], p[p["player"] == b]
    if ra.empty or rb.empty:
        return None
    ra, rb = ra.iloc[0], rb.iloc[0]
    ma, mb = _num(ra, "minutes") or 0, _num(rb, "minutes") or 0
    rows, wins = [], {a: [], b: []}
    for dim, ks, hi in DIMS:
        cells, score = [], 0
        for lab, keys in ks:
            va, vb = _num(ra, *keys), _num(rb, *keys)
            if va is None and vb is None or (not va and not vb):
                continue                                 # 0 × 0 costuma ser métrica que a fonte não mede: fica de fora
            cells.append(f"{lab} {fmt(va, 2)} × {fmt(vb, 2)}")
            if va is not None and vb is not None and abs(va - vb) >= max(.15 * max(abs(va), abs(vb)), .05):
                score += 1 if (va > vb) == hi else -1
        if score:
            wins[a if score > 0 else b].append(dim)
        if cells:
            rows.append(f"- **{dim}:** " + " · ".join(cells))
    sa, sb = ", ".join(_decisive(g, a)), ", ".join(_decisive(g, b))
    ta, tb = g.pt(str(ra.get("team"))), g.pt(str(rb.get("team")))
    ka = sorted(set(wins[a]), key=wins[a].count, reverse=True)
    kb = sorted(set(wins[b]), key=wins[b].count, reverse=True)
    na, nb = _num(ra, "rating"), _num(rb, "rating")
    lead = (f"**{a}** ({ta}, {fmt(ma, 0)} min) e **{b}** ({tb}, {fmt(mb, 0)} min) fizeram jogos de perfis diferentes."
            if ka and kb else f"**{a}** e **{b}** tiveram números parecidos na maior parte das dimensões.")
    body = [lead, "Os dois lado a lado (" + a.split()[0] + " × " + b.split()[0] + "):", "\n".join(rows)]
    if ka or kb:
        body.append(f"{a.split()[0]} levou vantagem em {', '.join(ka) or 'nenhuma dimensão clara'}; "
                    f"{b.split()[0]} em {', '.join(kb) or 'nenhuma dimensão clara'}.")
    if sa or sb:
        body.append("Nos momentos que decidem: " + "; ".join(x for x in (f"{a.split()[0]} — {sa}" if sa else "",
                                                                           f"{b.split()[0]} — {sb}" if sb else "") if x) + ".")
    if na is not None and nb is not None:
        best = a if na >= nb else b
        body.append(f"Na nota do laboratório ({fmt(na, 1)} × {fmt(nb, 1)}), **{best}** fica à frente"
                    + (" — mas a diferença é pequena; o peso dos gols e das decisões manda na leitura." if abs(na - nb) < .6
                       else "."))
    if abs(ma - mb) >= 30:
        body.append("_Minutagens bem diferentes: os totais favorecem quem jogou mais; olhe também por 90 minutos._")
    return "\n\n".join(body)


# ------------------------------------------------------------------------------------------------- defesa por posição
def h_defenders_by_position(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.situations import DEF_PARTS, col, has_col, pos_pt, positions, setor_of

    p = _players(g)
    if p.empty or not any(has_col(p, *c) for _, c, _ in DEF_PARTS):
        return None
    pos = positions(g)
    mins = pd.to_numeric(p["minutes"], errors="coerce").fillna(0)
    p = p[mins >= 30].copy()
    p["pos_"] = [pos.get((r.team, r.player), "") or str(getattr(r, "position", "") or "") for r in p.itertuples()]
    p["setor_"] = [setor_of(x) for x in p["pos_"]]
    p = p[p["setor_"].isin(["defesa", "meio", "ataque"])]
    if p.empty:
        return None
    idx = sum(col(p, *c) * w for _, c, w in DEF_PARTS) - col(p, "dribbled_past") * .75
    p["idx_"] = idx
    p["p90_"] = idx / pd.to_numeric(p["minutes"], errors="coerce") * 90

    def role(x: str) -> str:
        x = x.lower()
        if "center back" in x or x in ("cb",) or "zagueir" in x:
            return "Zagueiros"
        if "back" in x or x in ("lb", "rb", "lwb", "rwb") or "lateral" in x:
            return "Laterais"
        if "defensive" in x or x == "dm" or "volante" in x:
            return "Volantes"
        if "midfield" in x or x in ("cm", "am") or "meia" in x:
            return "Meias"
        return "Atacantes"
    p["papel_"] = [role(x) for x in p["pos_"]]
    out = ["Ranking defensivo dentro de cada posição — cada um comparado com quem faz a mesma função (um atacante não "
           "disputa com zagueiro):"]
    for papel in ("Zagueiros", "Laterais", "Volantes", "Meias", "Atacantes"):
        sp = p[p["papel_"] == papel].sort_values("p90_", ascending=False)
        if sp.empty:
            continue
        rows = []
        for i, (ix, r) in enumerate(sp.head(4).iterrows(), 1):
            bits = [f"{int(col(sp, *c)[ix])} {lab}" for lab, c, _ in DEF_PARTS[:5] if has_col(sp, *c) and col(sp, *c)[ix] > 0]
            dp = int(col(sp, "dribbled_past")[ix]) if has_col(sp, "dribbled_past") else 0
            if dp:
                bits.append(f"driblado {dp}x")
            rows.append(f"{i}. **{r['player']}** ({g.pt(r['team'])}, {pos_pt(r['pos_']) or r['pos_']}) — índice "
                        f"{fmt(r['p90_'], 1)} por 90 · " + (", ".join(bits) or "pouca ação defensiva"))
        out.append(f"**{papel}**\n" + "\n".join(rows))
    out.append("_Índice por 90 min = desarmes + interceptações + bloqueios + ½ (cortes, recuperações, aéreos) + ¼ duelos − "
               "¾ vezes driblado; só quem jogou 30+ min; goleiros à parte. Posicionamento sem bola não é medido._")
    return "\n\n".join(out)


# ------------------------------------------------------------------------------------------------- análise completa
def _call(mod: str, fn: str) -> Callable:
    def run(g, q, team, memory):
        import importlib

        f = getattr(importlib.import_module("src.intelligence.lab_ai." + mod), fn)
        return f(g, q, team) if mod == "reasoning" else f(g, q, team, memory)
    run.__name__ = f"{mod}.{fn}"
    return run


SECTIONS: List[Tuple[str, str, List[Callable]]] = [  # (título, padrão do sub-pedido, leituras)
    ("Como cada time se organizou", r"organiz|desenho|esquema|formac|estrutura|sistema",
     [_call("scenarios", "h_phase_shapes"), _call("reasoning", "r_formation")]),
    ("Quem controlou o jogo", r"control|domin|melhor (no jogo|em campo)|superior",
     [_call("analyst_plus", "h_control"), _call("reasoning", "r_control")]),
    ("Como o jogo se desenrolou", r"reag|reac|virada|desenrol|momento|historia|como foi o jogo|sequencia",
     [_call("reasoning", "r_story")]),
    ("Onde se ganhou e onde se sofreu", r"ganhou|venceu|onde .{0,15}(ganh|sofr|perd)|ponto forte|fraquez|vulner",
     [_call("analyst_plus", "h_good_bad"), _call("brain", "h_weak_defense")]),
    ("Destaques individuais", r"destac|melhor(es)? jogador|craque|quem jogou bem|individ",
     [_call("brain", "h_best")]),
    ("O que decidiu", r"decid|definiu|titulo|campe|resultado|merec|justo",
     [_call("analyst_plus", "h_fair_result"), _call("reasoning", "r_deserved")]),
]


def _strip(md: str) -> str:
    """Tira os rótulos fixos e deixa o conteúdo em texto corrido + tópicos."""
    md = re.sub(r"\n\n_Fonte:[^\n]*_\s*$", "", md or "")
    md = re.sub(r"\*\*Resposta direta:\*\*\s*", "", md)
    md = re.sub(r"\*\*(Os números|Leitura|Limite|Leitura tática|Em resumo)[^*]*:\*\*\s*\n?", "", md)
    md = re.sub(r"^_?Limite:.*$", "", md, flags=re.M)
    md = re.sub(r"\n{3,}", "\n\n", md).strip()
    return md[:1].upper() + md[1:] if md else md


def _subasks(q: str) -> List[str]:
    tail = q.split(":", 1)[1] if ":" in q else ""
    if not tail:
        return []
    return [x.strip(" ?.") for x in re.split(r",\s*|\s+e\s+(?=(?:o que|quem|onde|como|qual|quais|quando|por que)\b)", tail)
            if len(x.strip().split()) >= 2]


def h_full_report(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai import reasoning as R

    asks = _subasks(q)
    from src.intelligence.lab_ai.coach import teams_in_order

    plan: List[Tuple[str, List[Callable], str, str]] = []
    if asks:
        for a in asks:
            fa = _fold(a)
            hit = next(((t, fns) for t, pat, fns in SECTIONS if re.search(pat, fa)), None)
            if hit:
                cited = teams_in_order(g, a)
                plan.append((a[:1].upper() + a[1:], hit[1], cited[0] if cited else team, a))
    if len(plan) < 3:
        seen = {fns[0].__name__ for _, fns, _, _ in plan}
        plan += [(t, fns, team, q) for t, _, fns in SECTIONS if fns[0].__name__ not in seen]
    out = []
    sc = re.split(r"\s(?=Hipótese pelo desenho)", R.scenario(g) or "")[0].strip()
    head = f"**{g.score()}**" + (f" — {sc}" if sc else "")
    if g.shootout and "pênaltis" not in head:
        conv = {t: sum(1 for s in g.shootout if s.get("team") == t and s.get("gol")) for t in g.teams}
        if any(conv.values()):
            w = max(conv, key=conv.get)
            head += f" Nos pênaltis, **{g.pt(w)}** venceu {conv[w]} x {conv[g.other(w)]}."
    out.append(head)
    seen_lines: set = set()
    for title, fns, tm, sub in plan:
        body = None
        for fn in fns:
            try:
                md = fn(g, sub, tm, memory)
            except Exception as exc:                    # noqa: BLE001
                R._log_error("relatorio_" + fn.__name__, exc)
                md = None
            if md:
                body = _strip(md)
                break
        if not body:
            continue
        keep, n_b = [], 0
        for ln in body.splitlines():
            if ln.lstrip().startswith("- "):
                n_b += 1
                if n_b > 5:
                    continue
                if len(ln) > 320:
                    ln = re.sub(r"\s*\*Como (explorar|se proteger):\*.*$", "", ln)[:320].rstrip(" ,;") + ("…" if len(ln) > 320 else "")
            k = re.sub(r"\W+", "", _fold(ln))[:100]
            if k and k in seen_lines and len(k) > 30:
                continue
            seen_lines.add(k)
            keep.append(ln)
        body = "\n".join(keep).strip()
        so = R.shootout_summary(g)
        if so and re.search(r"decid|titulo|campe|classific|definiu", _fold(sub + " " + title)):
            miss = ", ".join(f"{p} ({g.pt(t)})" for p, t in so["misses"]) or "ninguém"
            saves = [d for d in (gk_profile(g, n) for n in _players(g)["player"] if _is_gk(g, n))
                     if (d.get("disputa") or {}).get("defendidas")] if not _players(g).empty else []
            extra = (f" {saves[0]['nome']} pegou {saves[0]['disputa']['defendidas']} cobrança(s)." if saves else "")
            body = (f"Quem decidiu foram os pênaltis: **{g.pt(so['winner'])}** {so['w']} x {so['l']}. Erraram: {miss}.{extra} "
                    "A disputa de pênaltis não mede quem jogou melhor — por isso o resto da leitura vem dos 120 minutos.\n\n"
                    + body)
        if body:
            out.append(f"### {title}\n{body}")
    if len(out) < 3:
        return None
    out.append("### Em resumo\n" + _synthesis(g))
    return "\n\n".join(out)


def _synthesis(g: Game) -> str:
    """Fecho escrito a partir dos números (quem criou mais, quem decidiu, o melhor em campo) — sem frase-modelo fixa."""
    from src.intelligence.lab_ai import reasoning as R

    bits = []
    xa, xb = g.v("xg", g.home), g.v("xg", g.away)
    if xa is not None and xb is not None and abs(xa - xb) >= .3:
        more = g.home if xa > xb else g.away
        bits.append(f"{g.pt(more)} criou as melhores chances (xG {fmt(max(xa, xb), 2)} × {fmt(min(xa, xb), 2)})")
    elif xa is not None and xb is not None:
        bits.append(f"as chances foram equilibradas (xG {fmt(xa, 2)} × {fmt(xb, 2)})")
    p = _players(g)
    if not p.empty and "rating" in p and p["rating"].notna().any():
        top = p.dropna(subset=["rating"]).sort_values("rating", ascending=False).iloc[0]
        bits.append(f"o jogador que mais pesou foi {top['player']} ({g.pt(top['team'])})")
    so = R.shootout_summary(g)
    if so:
        bits.append(f"e a taça foi decidida nos pênaltis a favor de {g.pt(so['winner'])}")
    elif g.winner:
        bits.append(f"e {g.pt(g.winner)} venceu")
    txt = ", ".join(bits)
    return (txt[:1].upper() + txt[1:] + ".") if txt else f"{g.score()}."


# ------------------------------------------------------------------------------------------------- entrada
def route(g: Game, q: str) -> Optional[Tuple[str, Callable]]:
    fq = _fold(q)
    if DEF_POS.search(fq):
        return "ranking_defensivo", h_defenders_by_position
    from src.intelligence.lab_ai.brain import players_in

    names = players_in(g, q) if (PAIR.search(fq) or GK.search(fq)) else []
    if names and GK.search(fq) and any(_is_gk(g, n) for n in names):
        return "goleiro", h_goalkeepers
    # pergunta de vários pedidos SEM lista ("…: a, b, c") é da pergunta composta (cenário de treinador); aqui só o
    # relatório com itens listados e a comparação curta de dois nomes
    from src.intelligence.lab_ai import composite as _C

    multi = _C.is_composite(q) and ":" not in q
    if len(names) >= 2 and PAIR.search(fq) and not multi:
        return "comparar_jogadores", h_two_players
    if FULL.search(fq) and not multi and not re.search(r"fatos? .{0,60}hipotes", fq):
        return "relatorio", h_full_report
    return None


def answer(g: Game, q: str, team: str, memory=None) -> Optional[Tuple[str, str]]:
    hit = route(g, q)
    if not hit:
        return None
    try:
        md = hit[1](g, q, team, memory)
    except Exception as exc:                            # noqa: BLE001
        from src.intelligence.lab_ai import reasoning as R

        R._log_error("longform_" + hit[0], exc)
        return None
    return (hit[0], md) if md else None
