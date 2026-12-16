"""
Rodada 27s — perguntas de treinador que o Assistente interpretava errado (transcript Fluminense × Cruzeiro):

* "onde ficou o buraco que permitiu o gol?"          → como saiu cada gol sofrido (lugar, situação, setor, cadeia)
* "quem foi o mais influente defensivamente?"        → índice defensivo por jogador (desarmes, cortes, …)
* "se o Arroyo fosse titular, seria melhor que o Gerson?" → troca hipotética pela temporada (Scout) × jogo
* "o que o Internacional precisa fazer para vencer o Cruzeiro…" (time que NÃO jogou) → diz isso e explora o rival
* "o que o Fluminense faz bem, mas deixa de fazer…"   → ponto forte × o custo dele
* "qual equipe deveria explorar mais os escanteios?" → recomendação pelo jogo aéreo e xG de bola parada
* "como aumentar a chance de finalizar em situação difícil para o goleiro?" → finalização: lugar, bloqueios, colocação
* "a rede neural analisou esse jogo?"                 → só com lances; senão diz o porquê e o que serve no lugar

Tudo pelos números do jogo (FotMob/ESPN ou lances). O que não é medido aparece como limite, nunca como número.
"""

from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from src.intelligence.lab_ai.reasoning import SIT, Game, _block, _f, _fold, fmt

# ------------------------------------------------------------------------------------------------- utilidades
POS_SETOR = {"GK": "goleiro", "GOALKEEPER": "goleiro"}
_DEF = ("RB", "LB", "CB", "RCB", "LCB", "RWB", "LWB", "BACK", "DEFENDER", "D")
_MID = ("DM", "CM", "AM", "RM", "LM", "CDM", "CAM", "MIDFIELD", "M")
_ATT = ("RW", "LW", "ST", "CF", "SS", "WING", "FORWARD", "F")


def setor_of(pos: str) -> str:
    """Posição da escalação (FotMob 'RB'/'DM'… ou StatsBomb 'Right Back'…) → setor."""
    p = str(pos or "").upper().strip()
    if not p or p in ("NAN", "NONE"):
        return ""
    if p in POS_SETOR or "GOALKEEPER" in p:
        return "goleiro"
    if p in _DEF or "BACK" in p:
        return "defesa"
    if p in _ATT or "WING" in p or "FORWARD" in p:
        return "ataque"
    if p in _MID or "MIDFIELD" in p:
        return "meio"
    import unicodedata as _u                     # rodada 27w: posições escritas em português (Scout)

    f = "".join(c for c in _u.normalize("NFKD", p.lower()) if not _u.combining(c))
    if "goleir" in f:
        return "goleiro"
    if any(w in f for w in ("zagueir", "lateral", "defensor", "beque", "ala ")):
        return "defesa"
    if any(w in f for w in ("atacante", "centroavante", "ponta", "extremo", "avancado")):
        return "ataque"
    if any(w in f for w in ("volante", "meia", "meio")):
        return "meio"
    return ""


def side_of(pos: str) -> str:
    p = str(pos or "").upper()
    if p.startswith("R") or "RIGHT" in p:
        return "direita"
    if p.startswith("L") or "LEFT" in p:
        return "esquerda"
    return "meio"


POS_PT = {"GK": "goleiro", "RB": "lateral-direito", "LB": "lateral-esquerdo", "CB": "zagueiro", "RCB": "zagueiro",
          "LCB": "zagueiro", "RWB": "ala direito", "LWB": "ala esquerdo", "DM": "volante", "CM": "meia central",
          "AM": "meia", "RM": "meia direita", "LM": "meia esquerda", "RW": "ponta direita", "LW": "ponta esquerda",
          "ST": "centroavante", "CF": "centroavante"}


def pos_pt(pos: str) -> str:
    p = str(pos or "").strip()
    if p.upper() in POS_PT:
        return POS_PT[p.upper()]
    low = p.lower()
    for en, pt_ in (("goalkeeper", "goleiro"), ("wing back", "ala"), ("center back", "zagueiro"), ("back", "lateral"),
                    ("defensive midfield", "volante"), ("attacking midfield", "meia"), ("midfield", "meio-campista"),
                    ("wing", "ponta"), ("forward", "atacante"), ("defender", "defensor")):
        if en in low:
            side = " direito" if "right" in low else (" esquerdo" if "left" in low else "")
            return pt_ + side
    return p


def positions(g: Game) -> Dict[Tuple[str, str], str]:
    """(time, jogador) → posição (escalação; senão a posição mais comum nos lances)."""
    out: Dict[Tuple[str, str], str] = {}
    lu = g.lineups
    if lu is not None and not lu.empty and "position" in lu:
        for r in lu.itertuples(index=False):
            pos = str(getattr(r, "position", "") or "")
            if pos and pos.lower() not in ("nan", "none"):
                out[(str(r.team_name), str(r.player_name))] = pos
    ev = g.events
    if ev is not None and not ev.empty and "position_name" in ev:
        d = ev[["team_name", "player_name", "position_name"]].dropna()
        for (t, p), s in d.groupby(["team_name", "player_name"])["position_name"]:
            out.setdefault((str(t), str(p)), str(s.mode().iloc[0]))
    return out


def starters(g: Game, team: str) -> List[str]:
    lu = g.lineups
    if lu is not None and not lu.empty and "is_starter" in lu:
        s = lu[(lu["team_name"] == team) & (pd.to_numeric(lu["is_starter"], errors="coerce") == 1)]
        if not s.empty:
            return list(s["player_name"].astype(str))
    from src.intelligence.lab_ai.brain import _players

    p = _players(g, team)
    if p.empty:
        return []
    return list(p[pd.to_numeric(p["minutes"], errors="coerce") >= 60]["player"].astype(str))


def col(p: pd.DataFrame, *names: str) -> pd.Series:
    for n in names:
        if n in p:
            return pd.to_numeric(p[n], errors="coerce").fillna(0)
    return pd.Series(0.0, index=p.index)


def has_col(p: pd.DataFrame, *names: str) -> bool:
    return any(n in p and pd.to_numeric(p[n], errors="coerce").notna().any() for n in names)


def mentions(g: Game, q: str) -> List[str]:
    """Times citados na ORDEM em que aparecem na pergunta."""
    from src.intelligence.lab_ai.brain import _sim

    words = re.sub(r"[^a-z0-9 ]", " ", _fold(q)).split()
    pos = {}
    for t in g.teams:
        tw = [w for w in re.sub(r"[^a-z0-9 ]", " ", _fold(t) + " " + _fold(g.pt(t))).split() if len(w) >= 4
              and w not in {"club", "clube", "futbol", "football", "sport", "esporte", "associacao", "plata"}]
        for i, w in enumerate(words):
            if len(w) >= 4 and any(_sim(w, b) >= .8 for b in tw):
                pos[t] = i
                break
    return sorted(pos, key=pos.get)


def team_word(g: Game, word: str) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _sim

    for t in g.teams:
        tw = [w for w in re.sub(r"[^a-z0-9 ]", " ", _fold(t) + " " + _fold(g.pt(t))).split() if len(w) >= 4]
        if len(word) >= 4 and any(_sim(word, b) >= .8 for b in tw):
            return t
    return None


def _yd_m(x: float, y: float) -> float:
    return math.hypot(120 - x, 40 - y) * 0.9144


def _corr(y) -> str:
    y = _f(y)
    if y is None:
        return ""
    return "esquerda" if y < 80 / 3 else ("direita" if y > 160 / 3 else "meio")


def _flip(side: str) -> str:
    return {"esquerda": "direita", "direita": "esquerda"}.get(side, side)


def _is_goal(v) -> bool:
    return "goal" in str(v or "").lower() or str(v or "").lower() == "gol"


# ------------------------------------------------------------------------------------------------- 1. buraco do gol
GOAL_HOLE = re.compile(r"(buraco|brecha|furo|espaco|falha|erro|problema)\w*\b.{0,60}\b(permit|deix|facilit|gol\b|gols\b|sofr)|"
                       r"(permitiu|deixou|facilitou|possibilitou)\w* .{0,40}(fazer|marcar|sair) (o |os |um |aquele )?gol|"
                       r"como (sofreu|tomou|levou|saiu|nasceu|foi) (o |os |aquele |esse )?gol|"
                       r"de onde (saiu|veio|nasceu) (o |os |aquele )?gol|"
                       r"(o )?que (deu|aconteceu) errado no gol|como (o |a )?\w+ (fez|marcou|conseguiu) (o |os )?gol")


def _goal_chain(g: Game, team: str, minute: float, scorer: str) -> Optional[str]:
    """Jogo com lances: como começou a jogada do gol (mesma posse)."""
    ev = g.events
    if ev is None or ev.empty or "possession" not in ev or "type_name" not in ev:
        return None
    s = ev[(ev["type_name"] == "Shot") & (ev["team_name"] == team)]
    if "shot_outcome_name" in s:
        s = s[s["shot_outcome_name"] == "Goal"]
    if s.empty:
        return None
    mm = pd.to_numeric(s["minute"], errors="coerce") + 1
    s = s.loc[(mm - minute).abs().sort_values().index[:1]]
    poss = s.iloc[0]["possession"]
    ch = ev[(ev["possession"] == poss)]
    ch = ch[ch["type_name"].isin(["Pass", "Carry", "Dribble", "Shot", "Ball Receipt*", "Ball Recovery", "Interception",
                                  "Duel", "Miscontrol", "Dispossessed"])]
    if ch.empty:
        return None
    first = ch.iloc[0]
    passes = int(((ch["type_name"] == "Pass") & (ch["team_name"] == team)).sum())
    t0 = _f(first.get("minute")) or 0
    t0 = t0 * 60 + (_f(first.get("second")) or 0)
    t1 = (_f(s.iloc[0].get("minute")) or 0) * 60 + (_f(s.iloc[0].get("second")) or 0)
    x0 = _f(first.get("x"))
    zone = ("no campo de defesa" if x0 is not None and x0 < 40 else "no meio-campo" if x0 is not None and x0 < 80
            else "no campo de ataque" if x0 is not None else "")
    who = first.get("player_name") or ""
    fteam = first.get("team_name")
    start = (f"começou com {str(first.get('type_name')).lower()} de {who}" if fteam == team else
             f"começou numa bola do rival ({who}) recuperada")
    start = start.replace("pass ", "passe ").replace("carry ", "condução ").replace("ball recovery", "recuperação") \
        .replace("interception", "interceptação")
    return (f"A jogada {start} {zone}: {passes} passe(s) e {max(0, int(t1 - t0))} s até o chute.").replace("  ", " ")


def h_goal_hole(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _players

    fq = _fold(q)
    if re.search(r"\bvira(ram|u|m)\b|resultaram|terminaram em|acabaram em|perdas? de bola", fq):
        return None                                          # "erros que viraram gol" é outra pergunta (erros_chance)
    scorer_team = None
    m = re.search(r"(permitiu|deixou|facilitou|possibilitou)\w* (que )?(o |a |ao )?([a-z]+)", fq)
    if m:
        scorer_team = team_word(g, m.group(4))
    m2 = re.search(r"como (o |a )?([a-z]+) (fez|marcou|conseguiu)", fq)
    if not scorer_team and m2:
        scorer_team = team_word(g, m2.group(2))
    ment = mentions(g, q)
    if scorer_team:
        defender = g.other(scorer_team)
    elif ment:
        defender = ment[0]
    else:
        defender = team
    attacker = g.other(defender)
    s = g.shots if g.shots is not None else pd.DataFrame()
    goals = pd.DataFrame()
    if not s.empty and "outcome" in s:
        goals = s[(s["team_name"] == attacker) & s["outcome"].map(_is_goal)]
    tl = [e for e in g.timeline if e.get("type") == "Goal" and e.get("team") == attacker]
    if goals.empty and not tl:
        if g.goals(defender) is not None and (g.goals(attacker) or 0) == 0:
            return f"**Resposta direta:** {g.n(defender)} não sofreu gol neste jogo ({g.score()})."
        return None
    pos = positions(g)
    p = _players(g, defender)
    lines, reading, sectors = [], [], []
    rows = list(goals.sort_values("minute").itertuples(index=False)) if not goals.empty else []
    for e in (rows or tl):
        if isinstance(e, dict):
            minute_, who, x, y, xg, sit, body, own = _f(e.get("minute")), e.get("player"), None, None, None, "", "", 0
        else:
            minute_, who = _f(getattr(e, "minute", None)), getattr(e, "player_name", "")
            x, y, xg = _f(getattr(e, "x", None)), _f(getattr(e, "y", None)), _f(getattr(e, "xg", None))
            sit, body = str(getattr(e, "situation", "") or ""), str(getattr(e, "shot_type", "") or "")
            own = int(_f(getattr(e, "own_goal", 0)) or 0)
        rel = next((str(t.get("related") or "") for t in tl if abs((_f(t.get("minute")) or -99) - (minute_ or 0)) <= 1
                    and (not who or t.get("player") == who)), "")
        rel = "" if rel.lower() in ("none", "nan") else rel
        sit_pt = SIT.get(sit, sit.lower())
        bits = [f"**{int(minute_ or 0)}'** {who or 'autor não informado'}" + (" (gol contra)" if own else "")]
        if rel:
            bits.append(f"passe de {rel}")
        if sit_pt:
            bits.append(sit_pt)
        where = ""
        if x is not None and y is not None:
            d = _yd_m(x, y)
            inside = x >= 102 and 18 <= y <= 62
            small = x >= 114 and 30 <= y <= 50
            corr = _corr(y)
            where = ("na pequena área" if small else "dentro da área" if inside else "de fora da área")
            where += f", pelo {'meio' if corr == 'meio' else 'lado ' + corr} do ataque ({fmt(d, 0)} m do gol)"
            bits.append(where)
            dside = _flip(corr)                                  # esquerda do ataque = direita da defesa
            sectors.append(dside)
        if "head" in body.lower() or "cabe" in body.lower():
            bits.append("de cabeça")
        if xg is not None:
            bits.append(f"xG {fmt(xg)} ({'chance clara' if xg >= .3 else 'chance difícil' if xg < .08 else 'chance média'})")
        lines.append(" — ".join(bits))
        # leitura por situação
        sl = sit.lower()
        if "fastbreak" in sl or "counter" in sl:
            reading.append(f"{int(minute_ or 0)}': o buraco foi a TRANSIÇÃO — {g.pt(defender)} perdeu a bola com gente à "
                           f"frente da linha e não recompôs a tempo; não foi a linha posicionada que falhou.")
        elif "freekick" in sl or "free kick" in sl:
            reading.append(f"{int(minute_ or 0)}': falta perto da área — o erro começa na falta cometida (e na barreira/"
                           f"goleiro), não numa jogada trabalhada.")
        elif "corner" in sl or "setpiece" in sl or "throw" in sl:
            reading.append(f"{int(minute_ or 0)}': bola parada — marcação na área (primeiro contato ou rebote).")
        elif "head" in body.lower() and x is not None:
            reading.append(f"{int(minute_ or 0)}': cabeceio {where.split(',')[0]} — o atacante ganhou pelo alto no setor; "
                           f"faltou o defensor no primeiro contato ou pressão em quem cruzou.")
        elif x is not None:
            reading.append(f"{int(minute_ or 0)}': jogada trabalhada terminando {where.split(',')[0]} — "
                           + ("espaço no miolo entre zagueiros e volantes." if _corr(y) == "meio" else
                              f"o setor {'direito' if _flip(_corr(y)) == 'direita' else 'esquerdo'} da defesa de "
                              f"{g.pt(defender)} cedeu o espaço."))
        ch = _goal_chain(g, attacker, minute_ or 0, who)
        if ch:
            reading.append(f"{int(minute_ or 0)}': {ch}")
    # quem cobria o setor (pela escalação) e quem foi mais driblado/perdeu duelos na defesa
    if sectors:
        main = max(set(sectors), key=sectors.count)
        guard = [f"{n} ({pos_pt(ps)})" for (t, n), ps in pos.items() if t == defender and setor_of(ps) in ("defesa", "meio")
                 and (side_of(ps) == main or (main == "meio" and side_of(ps) == "meio"))
                 and n in starters(g, defender)][:3]
        if guard:
            reading.append(f"Setor mais atacado nos gols: {'meio' if main == 'meio' else 'lado ' + main} da defesa de "
                           f"{g.pt(defender)} — quem fazia esse setor pela escalação: {', '.join(guard)}.")
    if not p.empty and has_col(p, "dribbled_past", "duel_lost"):
        sc = col(p, "dribbled_past") * 2 + col(p, "duel_lost")
        top = p.loc[sc.sort_values(ascending=False).index[:2]]
        top = top[sc.loc[top.index] > 0]
        if not top.empty:
            reading.append("No jogo todo, quem mais sofreu na defesa: " + "; ".join(
                f"{r.player} (driblado {int(col(top, 'dribbled_past')[i])}x, duelos perdidos {int(col(top, 'duel_lost')[i])})"
                for i, r in top.iterrows()) + ".")
    n = len(lines)
    direct = (f"{g.pt(defender)} sofreu {n} gol(s); " +
              (f"o setor mais exposto foi o {'meio' if max(set(sectors), key=sectors.count) == 'meio' else 'lado ' + max(set(sectors), key=sectors.count)} da defesa."
               if sectors else "a fonte não traz o lugar dos chutes, só o minuto e o autor."))
    lim = ("sem vídeo/rastreamento não dá para afirmar quem estava fora de posição no lance; o setor vem do lugar do chute "
           "e da escalação." + ("" if g.has_events else " Este jogo não tem lances com coordenadas (só mapa de chutes)."))
    return _block(direct, lines, reading, lim)


# ------------------------------------------------------------------------------------------------- 2. influência defensiva
DEF_INFL = re.compile(r"influente\w* (defensivamente|na defesa|sem a bola|na marcacao|defensiv)|"
                      r"(mais )?(importante|decisivo|influente|util) (na|para a|pra) (defesa|marcacao)|"
                      r"destaque (defensivo|na defesa|da defesa)|melhor (defensor|marcador|na defesa|na marcacao|defensivamente)|"
                      r"quem (mais )?(defendeu|desarmou|roubou (mais )?bola|interceptou|recuperou (mais )?bola)|"
                      r"quem (foi )?(o )?(muro|paredao|xerife)|defensivamente (foi|quem)|(jogador|atleta) .{0,30}defensivamente|"
                      r"melhor atuacao defensiva|quem segurou a defesa|acoes defensivas|eficiencia defensiva|"
                      r"(mais )?eficientes? (na defesa|defensivamente)|"
                      r"(menos|pouco) (participou|participaram|contribuiu|ajudou|colaborou|apareceu)\w* (na |da |de )?"
                      r"(defesa|marcacao|defensivamente|sem a bola|recomposicao)|"
                      r"(participou|contribuiu|ajudou) menos (na |da )?(defesa|marcacao|defensivamente|sem a bola)|"
                      r"quem (menos )?(desarmou|interceptou) (menos|mais)?")

DEF_PARTS = [  # (rótulo, colunas candidatas, peso)
    ("desarmes", ("matchstats.headers.tackles", "tackles", "desarmes"), 1.0),
    ("interceptações", ("interceptions", "interceptacoes"), 1.0),
    ("chutes bloqueados", ("shot_blocks",), 1.0),
    ("cortes", ("clearances", "cortes"), .5),
    ("recuperações", ("recoveries", "recuperacoes"), .5),
    ("duelos aéreos ganhos", ("aerials_won",), .5),
    ("duelos ganhos", ("duel_won",), .25),
]


def h_def_influence(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _players

    if re.search(r"\bsetor|linha (defensiva|de)", _fold(q)):
        return None                                          # "qual setor…" é outra leitura (analyst_plus.h_sector_difficulty)
    p = _players(g)
    if p.empty or not any(has_col(p, *c) for _, c, _ in DEF_PARTS):
        return None
    ment = mentions(g, q)
    if len(ment) == 1:
        p = p[p["team"] == ment[0]]
    p = p[pd.to_numeric(p["minutes"], errors="coerce").fillna(0) >= 15]
    pos = positions(g)
    p = p[[setor_of(pos.get((r.team, r.player), "")) != "goleiro" for r in p.itertuples()]]
    if p.empty:
        return None
    fq = _fold(q)
    # rodada 28o: "quem mais desarmou?" é um NÚMERO (desarmes), não o índice de influência; "quem menos participou
    # defensivamente?" é o fundo da tabela por 90 min, separado por setor (atacante marca menos por função)
    single = [(lab, c) for lab, c, _ in DEF_PARTS if lab in ("desarmes", "interceptações", "recuperações")]
    want = None
    if re.search(r"desarm", fq) and not re.search(r"influen|eficien|destaque|melhor", fq):
        want = single[0]
    elif re.search(r"intercept", fq) and not re.search(r"influen|eficien|destaque|melhor", fq):
        want = single[1]
    elif re.search(r"\brecuper", fq) and not re.search(r"influen|eficien|destaque|melhor", fq):
        want = single[2]
    if want and has_col(p, *want[1]):
        return _single_def_rank(g, p, pos, want, least=bool(re.search(r"\bmenos\b", fq)))
    if re.search(r"\b(menos|pouco)\b", fq):
        return _least_defensive(g, p, pos)
    idx = sum(col(p, *c) * w for _, c, w in DEF_PARTS) - col(p, "dribbled_past") * .75
    p = p.assign(_idx=idx).sort_values("_idx", ascending=False)
    top = p.head(4)
    nums = []
    for i, r in top.iterrows():
        bits = [f"{int(col(top, *c)[i])} {lab}" for lab, c, _ in DEF_PARTS if has_col(top, *c) and col(top, *c)[i] > 0]
        dp = int(col(top, "dribbled_past")[i])
        if dp:
            bits.append(f"driblado {dp}x")
        nums.append(f"**{r.player}** ({g.pt(r.team)}, {pos_pt(pos.get((r.team, r.player), '')) or 'posição não informada'}, "
                    f"{int(_f(r.minutes) or 0)} min) — " + ", ".join(bits[:6]))
    best = top.iloc[0]
    reading = []
    if re.search(r"efici", _fold(q)) and has_col(p, "duel_won"):       # rodada 27t: volume × eficiência
        dw, dl = col(p, "duel_won"), col(p, "duel_lost")
        eff = (dw / (dw + dl).where(dw + dl >= 5)).dropna()
        if not eff.empty:
            e = p.loc[eff.sort_values(ascending=False).index[:3]]
            reading.append("Mais EFICIENTES (duelos ganhos ÷ disputados, mínimo 5): " + "; ".join(
                f"{r.player} {int(col(e, 'duel_won')[i])}/{int(col(e, 'duel_won')[i] + col(e, 'duel_lost')[i])} "
                f"({100 * eff[i]:.0f}%)" for i, r in e.iterrows()) + ". Volume alto pode ser só porque o time foi muito "
                "atacado por ali; eficiência mostra quem ganhou o que disputou.")
    if len(top) > 1:
        reading.append(f"{best.player} somou mais ações defensivas úteis e foi pouco superado no 1 contra 1 — "
                       f"índice {fmt(best._idx, 1)} × {fmt(top.iloc[1]._idx, 1)} do segundo ({top.iloc[1].player}).")
    for t in (ment or g.teams):
        tp = p[p["team"] == t]
        if not tp.empty and has_col(tp, "dribbled_past"):
            w = tp.loc[col(tp, "dribbled_past").idxmax()]
            if col(tp, "dribbled_past").max() >= 2:
                reading.append(f"Do lado oposto: em {g.pt(t)}, o mais driblado foi {w.player} "
                               f"({int(col(tp, 'dribbled_past').max())}x).")
    return _block(f"o mais influente sem a bola foi **{best.player}** ({g.pt(best.team)}).", nums, reading,
                  "índice = desarmes + interceptações + bloqueios + ½(cortes, recuperações, aéreos) + ¼ duelos − ¾ "
                  "vezes driblado; goleiro fora (defesas são outra conta). Posicionamento sem bola não é medido.")


def _single_def_rank(g: Game, p: pd.DataFrame, pos, want, least: bool = False) -> Optional[str]:
    lab, cols = want
    v = col(p, *cols)
    mins = pd.to_numeric(p["minutes"], errors="coerce").fillna(0)
    p = p.assign(v_=v, p90_=(v / mins.where(mins > 0) * 90))
    p = p.sort_values(["v_", "minutes"], ascending=[least, not least])
    top = p.head(6)
    nums = [f"**{r.player}** ({g.pt(r.team)}, {pos_pt(pos.get((r.team, r.player), '')) or 'posição não informada'}) — "
            f"{int(r.v_)} {lab} em {int(_f(r.minutes) or 0)} min"
            + (f" ({fmt(r.p90_, 1)} por 90)" if _f(r.minutes) and _f(r.minutes) >= 30 else "") for r in top.itertuples()]
    best = top.iloc[0]
    tied = [r.player for r in top.itertuples() if r.v_ == best.v_ and r.player != best.player]
    direct = (f"quem {'menos' if least else 'mais'} teve {lab} foi **{best.player}** ({g.pt(best.team)}), com "
              f"{int(best.v_)}" + (f" — empatado com {', '.join(tied[:2])}" if tied else "") + ".")
    reading = []
    per = p[pd.to_numeric(p["minutes"], errors="coerce").fillna(0) >= 30].sort_values("p90_", ascending=least)
    if not per.empty and per.iloc[0].player != best.player:
        r = per.iloc[0]
        reading.append(f"Pelo tempo em campo (por 90 min, 30+ min jogados) quem lidera é {r.player} "
                       f"({fmt(r.p90_, 1)} por 90) — {int(_f(r.minutes) or 0)} min contra {int(_f(best.minutes) or 0)} do 1º.")
    for t in g.teams:
        tp = p[p["team"] == t]
        if not tp.empty:
            reading.append(f"Total de {lab} do {g.pt(t)}: {int(tp['v_'].sum())}.")
    return _block(direct, nums, reading, f"{lab} como a fonte registra (desarme ganho); goleiro fora.")


def _least_defensive(g: Game, p: pd.DataFrame, pos) -> Optional[str]:
    mins = pd.to_numeric(p["minutes"], errors="coerce").fillna(0)
    acts = sum(col(p, *c) for lab, c, _ in DEF_PARTS if lab in ("desarmes", "interceptações", "chutes bloqueados",
                                                                 "cortes", "recuperações"))
    p = p.assign(acts_=acts, p90_=acts / mins.where(mins > 0) * 90, set_=[setor_of(pos.get((r.team, r.player), ""))
                                                                       for r in p.itertuples()])
    p = p[mins >= 30].sort_values("p90_")
    if p.empty:
        return None
    worst = p.iloc[0]
    nums = [f"**{r.player}** ({g.pt(r.team)}, {pos_pt(pos.get((r.team, r.player), '')) or 'posição não informada'}) — "
            f"{int(r.acts_)} ações defensivas em {int(_f(r.minutes) or 0)} min ({fmt(r.p90_, 1)} por 90)"
            for r in p.head(5).itertuples()]
    reading = []
    for setor in ("defesa", "meio", "ataque"):
        sp = p[p["set_"] == setor]
        if len(sp) >= 2:
            r = sp.iloc[0]
            med = sp["p90_"].median()
            reading.append(f"Entre os de {setor}: {r.player} ({g.pt(r.team)}) com {fmt(r.p90_, 1)} por 90 — a mediana "
                           f"do setor neste jogo foi {fmt(med, 1)}.")
    reading.append("Atacante participa menos da defesa por função; o número pesa mais quando é zagueiro, lateral ou volante "
                   "abaixo da mediana do próprio setor.")
    direct = (f"quem menos participou da defesa (30+ min em campo) foi **{worst.player}** ({g.pt(worst.team)}): "
              f"{int(worst.acts_)} ações defensivas em {int(_f(worst.minutes) or 0)} min.")
    return _block(direct, nums, reading, "ações defensivas = desarmes + interceptações + bloqueios + cortes + recuperações; "
                  "posicionamento e recomposição sem tocar na bola não são medidos.")


# ------------------------------------------------------------------------------------------------- 3. troca hipotética
HYPO = re.compile(r"se (o |a )?[a-z]+ (fosse|tivesse sido|estivesse|tivesse|comecasse|jogasse|entrasse|tivesse entrado|"
                  r"tivesse jogado|tivesse comecado)( de| como| no| desde| em)? ?(titular|desde o inicio|jogando|lugar|campo|"
                  r"jogo|comeco|inicio|time)|"
                  r"[a-z]+ (seria|faria|jogaria|renderia|teria sido|teria jogado) melhor (que|do que)|"
                  r"melhor (que|do que) (o |a )?[a-z]+ (nessa|nesta|neste|no|na) (partida|jogo|funcao|posicao)|"
                  r"e se (o |a )?[a-z]+ (jogasse|entrasse|fosse titular|comecasse)")

HYPO_METRICS = {  # setor → (rótulo, coluna do Scout por 90, coluna do jogo, maior é melhor)
    "ataque": [("xG", "xg_p90", ("xg",), True), ("finalizações no alvo", "shots_on_target_p90", ("shotsOnTarget",), True),
               ("passes para finalização", "chances_created_p90", ("chances_created",), True),
               ("dribles", "dribbles_p90", ("dribbles_succeeded",), True),
               ("toques na área", "touches_opp_box_p90", ("touches_opp_box",), True),
               ("perdas de posse", "dispossessed_p90", ("dispossessed",), False)],
    "meio": [("passes que quebram linhas", "line_breaking_p90", ("line_breaking_passes",), True),
             ("passes no terço final", "final_third_passes_p90", ("passes_into_final_third",), True),
             ("passes para finalização", "chances_created_p90", ("chances_created",), True),
             ("xA", "xa_p90", ("xa",), True), ("desarmes", "tackles_p90", ("matchstats.headers.tackles",), True),
             ("recuperações", "recoveries_p90", ("recoveries",), True),
             ("perdas de posse", "dispossessed_p90", ("dispossessed",), False)],
    "defesa": [("desarmes", "tackles_p90", ("matchstats.headers.tackles",), True),
               ("interceptações", "interceptions_p90", ("interceptions",), True),
               ("cortes", "clearances_p90", ("clearances",), True), ("aéreos ganhos", "aerials_won_p90", ("aerials_won",), True),
               ("vezes driblado", "dribbled_past_p90", ("dribbled_past",), False),
               ("passes que quebram linhas", "line_breaking_p90", ("line_breaking_passes",), True)],
}
_HYPO_STOP = {"fosse", "titular", "melhor", "seria", "faria", "jogasse", "entrasse", "tivesse", "estivesse", "comecasse",
              "desde", "inicio", "lugar", "campo", "jogo", "partida", "nessa", "nesta", "neste", "time", "funcao", "posicao",
              "quem", "teria", "sido", "jogado", "entrado", "comecado", "jogaria", "renderia"}


def _season_row(name: str, club: str) -> Optional[Dict]:
    try:
        from src.data_lake.ids import player_core
        from src.scout import snapshot as S

        return S.find_player(player_core(name), names=[name], club=club or "")
    except Exception:                                       # noqa: BLE001
        return None


def h_hypo_swap(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _players, players_in

    fq = _fold(q)
    p = _players(g)
    in_match = players_in(g, q)
    played = lambda n: (not p.empty and (p["player"] == n).any()  # noqa: E731
                        and (_f(p.loc[p["player"] == n, "minutes"].iloc[0]) or 0) > 0)
    mins = lambda n: (_f(p.loc[p["player"] == n, "minutes"].iloc[0]) or 0) if played(n) else 0  # noqa: E731
    ma = re.search(r"(?:se|e se) (?:o |a )?([a-z]{3,})", fq)
    mb = re.search(r"(?:que|lugar d[oe]|vez d[oe]|ao inves d[oe]|substituindo) (?:o |a )?([a-z]{3,})", fq)
    a_word = ma.group(1) if ma and ma.group(1) not in _HYPO_STOP else None
    b_word = mb.group(1) if mb and mb.group(1) not in _HYPO_STOP else None
    if not a_word:                                           # "X seria melhor que Y"
        m0 = re.search(r"([a-z]{3,}) (?:seria|faria|jogaria|renderia|teria)", fq)
        a_word = m0.group(1) if m0 and m0.group(1) not in _HYPO_STOP else None
    to_match = lambda w: next(iter(players_in(g, w)), None) if w else None  # noqa: E731
    a_in, b_name = to_match(a_word), to_match(b_word)
    if b_name and not played(b_name):
        b_name = None
    if not b_name:                                           # quem jogou mais entre os citados (≠ A)
        rest = [n for n in in_match if n != a_in and played(n)]
        b_name = max(rest, key=mins) if rest else None
    if a_in:
        a_name = a_in
    elif a_word:
        a_name = a_word.capitalize()
    elif len(in_match) >= 2:
        a_name = min([n for n in in_match if n != b_name], key=mins)
    else:
        return None
    if a_name == b_name:
        b_name = None
    pos = positions(g)
    tm = team if not b_name else str(p.loc[p["player"] == b_name, "team"].iloc[0])
    a_row = _season_row(a_name, g.pt(tm)) or _season_row(a_name, tm)
    if a_row and str(a_row.get("nome") or ""):
        a_name = str(a_row.get("nome"))
    if not b_name and a_row:                                 # quem jogou na posição dele
        fam = setor_of(a_row.get("posicao") or a_row.get("papel") or "")
        opts = [(n, ps) for (t, n), ps in pos.items() if t == tm and setor_of(ps) == fam and n in starters(g, tm)]
        if opts:
            b_name = opts[0][0]
    if not b_name:
        return (f"**Resposta direta:** não consegui saber quem sairia para {a_name} entrar — diga os dois nomes "
                f"(ex.: “se o {a_name} fosse titular no lugar do X”).")
    b_pos = pos.get((tm, b_name), "")
    setor = setor_of(b_pos) or setor_of((a_row or {}).get("posicao") or "") or "meio"
    if setor == "goleiro":
        setor = "defesa"
    b_row = _season_row(b_name, g.pt(tm)) or _season_row(b_name, tm)
    bp = p[p["player"] == b_name]
    nums, a_w, b_w = [], 0, 0
    for lab, ucol, gcols, hi in HYPO_METRICS[setor]:
        av = _f((a_row or {}).get(ucol))
        bv = _f((b_row or {}).get(ucol))
        if av is None or bv is None:
            continue
        better = (av > bv) if hi else (av < bv)
        if abs(av - bv) > 1e-9:
            a_w += better
            b_w += not better
        nums.append(f"{lab} por 90 (temporada): {a_name} {fmt(av, 2)} × {b_name} {fmt(bv, 2)}")
    if not bp.empty:
        m = _f(bp["minutes"].iloc[0]) or 0
        game_bits = []
        for lab, ucol, gcols, hi in HYPO_METRICS[setor][:4]:
            if has_col(bp, *gcols):
                game_bits.append(f"{lab} {fmt(col(bp, *gcols).iloc[0], 2)}")
        r = _f(bp["rating"].iloc[0]) if "rating" in bp else None
        nums.append(f"{b_name} NESTE jogo ({int(m)} min" + (f", nota {fmt(r, 1)}" if r is not None else "") + "): "
                    + (", ".join(game_bits) or "sem números por jogador"))
    qa, qb = _f((a_row or {}).get("qualidade")), _f((b_row or {}).get("qualidade"))
    if qa is not None and qb is not None:
        nums.insert(0, f"Nota do Scout (0–100): {a_name} {int(round(qa))} × {b_name} {int(round(qb))}")
    if not a_row or not b_row:
        miss = " e ".join(n for n, r in ((a_name, a_row), (b_name, b_row)) if not r)
        ap = p[p["player"] == a_name]
        if not ap.empty and played(a_name):
            m = int(mins(a_name))
            nums.append(f"{a_name} NESTE jogo ({m} min" + (", pouco tempo para comparar" if m < 30 else "") + ")")
        return _block(f"não achei os números da temporada de {miss} na fotografia do Scout — sem a temporada dos dois na "
                      f"mesma régua, dizer quem seria melhor seria chute.", nums, [],
                      "rode a atualização (passo do Scout) para a fotografia incluir o jogador.")
    if a_w + b_w == 0:
        direct = f"não há números comparáveis dos dois na mesma função para responder com segurança."
    elif a_w > b_w:
        direct = (f"pelo perfil da temporada, **{a_name}** tende a render mais do que {b_name} nessa função "
                  f"(melhor em {a_w} de {a_w + b_w} números).")
    elif b_w > a_w:
        direct = (f"pelos números da temporada, **{b_name}** (quem jogou) continua à frente de {a_name} "
                  f"({b_w} de {a_w + b_w} números) — trocar não garantiria um jogo melhor.")
    else:
        direct = f"empate técnico pelo perfil da temporada ({a_w} × {b_w} números)."
    reading = ["Comparação justa é temporada × temporada (mesma régua por 90); o jogo de hoje entra só como contexto.",
               "O que muda com a troca: o perfil acima diz em que o time ganharia/perderia (ex.: mais passe vertical × "
               "mais recuperação)."]
    return _block(direct, nums, reading, "é estimativa pelo perfil — não mede encaixe nas instruções do técnico, "
                                         "entrosamento nem o adversário daquele dia.")


# ------------------------------------------------------------------------------------------------- 4. time de fora
OUTSIDE = re.compile(r"(o|a) ([a-z]+(?: [a-z]+)?) (precisa|precisaria|deve|deveria|tem que|teria que|pode|poderia|faria)\w*"
                     r" .{0,30}(vencer|ganhar|bater|derrotar|superar|enfrentar|jogar contra|parar) (d?o |d?a )?([a-z]+)|"
                     r"como (o |a )?([a-z]+) (venceria|ganharia|bateria|derrotaria|enfrentaria|pararia) (d?o |d?a )?([a-z]+)")
_NOT_TEAM = {"time", "equipe", "treinador", "tecnico", "ele", "eles", "jogador", "clube", "rival", "adversario", "que"}


def outside_team(g: Game, q: str) -> Optional[Tuple[str, str]]:
    """(nome do time citado que NÃO jogou, time do jogo que ele enfrentaria)."""
    from src.intelligence.lab_ai.brain import players_in

    fq = _fold(q)
    m = OUTSIDE.search(fq)
    if not m:
        return None
    who, target = (m.group(2), m.group(6)) if m.group(2) else (m.group(8), m.group(11))
    first = (who or "").split()[0] if who else ""
    if not first or first in _NOT_TEAM or team_word(g, first) or players_in(g, first):
        return None
    tgt = team_word(g, target or "")
    if not tgt:
        return None
    raw = re.search(re.escape(first), q, re.I)
    label = q[raw.start():raw.end()] if raw else first.capitalize()
    return label[:1].upper() + label[1:], tgt


def h_outside_team(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import h_explore

    hit = outside_team(g, q)
    if not hit:
        return None
    other, target = hit
    md = h_explore(g, f"como explorar o {g.pt(target)}", target, memory) or ""
    head = (f"**{other}** não jogou esta partida ({g.score()}). Abaixo está o que **{g.pt(target)}** mostrou AQUI e que "
            f"qualquer rival — inclusive o {other} — pode atacar; os números do {other} não entram nesta leitura "
            f"(para isso, abra um jogo do {other} ou a página do time).")
    return head + ("\n\n" + md if md else "")


# ------------------------------------------------------------------------------------------------- 5. faz bem × deixa de fazer
TRADEOFF = re.compile(r"faz(ia)? bem,? (mas|e|porem)|(bom|boa|forte|bem) (em|no|na|nos|nas) .{0,40}(mas|porem) (deixa|esquece|abre|perde|nao)|"
                      r"deix\w* de fazer|o preco (de|do|da|disso)|abr\w* mao|custo (de|do|da|disso)|"
                      r"o que (ganha|perde) (quando|ao|por|com)|ponto forte .{0,30}(custo|preco|deixa|abre)")

STATS = [  # chave, rótulo, maior é melhor
    ("possession_pct", "posse de bola (%)", True), ("shots_total", "finalizações", True), ("xg", "xG", True),
    ("shots_on_target", "chutes no gol", True), ("big_chances", "grandes chances", True),
    ("touches_opp_box", "toques na área rival", True), ("crosses_accurate", "cruzamentos certos", True),
    ("tackles_won", "desarmes", True), ("interceptions", "interceptações", True), ("aerials_won", "duelos aéreos ganhos", True),
    ("duels_won", "duelos ganhos", True), ("passes_opp_half", "passes no campo de ataque", True),
    ("corners", "escanteios", True), ("dribbles_completed", "dribles certos", True), ("fouls", "faltas cometidas", False),
]


def _shots_by(g: Game, team: str) -> pd.DataFrame:
    s = g.shots if g.shots is not None else pd.DataFrame()
    return s[s["team_name"] == team] if not s.empty and "team_name" in s else pd.DataFrame()


def h_tradeoff(g: Game, q: str, team: str, memory) -> Optional[str]:
    ment = mentions(g, q)
    t = ment[0] if ment else team
    o = g.other(t)
    good, bad = [], []
    for k, lab, hi in STATS:
        a, b = g.v(k, t), g.v(k, o)
        if a is None or b is None or (a == 0 and b == 0):
            continue
        r = (a + .01) / (b + .01)
        if not hi:
            r = 1 / r
        if r >= 1.25 and abs(a - b) >= (3 if k == "possession_pct" else .15 if k == "xg" else 2):
            good.append((r, k, lab, a, b))
        elif r <= .8 and abs(a - b) >= (3 if k == "possession_pct" else .15 if k == "xg" else 2):
            bad.append((r, k, lab, a, b))
    good.sort(reverse=True)
    bad.sort()
    v = lambda k, tt: g.v(k, tt)  # noqa: E731
    pairs: List[str] = []
    so = _shots_by(g, o)
    st = _shots_by(g, t)
    fb = int(so["situation"].astype(str).str.contains("FastBreak|Counter", case=False).sum()) if not so.empty and "situation" in so else 0
    if (v("possession_pct", t) or 0) >= 55:
        if fb or (v("xg", o) or 0) >= (v("xg", t) or 0):
            pairs.append(f"**Fica com a bola ({fmt(v('possession_pct', t), 0)}%) — mas deixa de proteger a perda:** o rival "
                         f"criou xG {fmt(v('xg', o))}" + (f", {fb} chute(s) em contra-ataque" if fb else "")
                         + ". Faltou gente atrás da linha da bola (balanço defensivo) quando a posse acabava.")
        if g.has("touches_opp_box") and (v("touches_opp_box", t) or 0) <= (v("touches_opp_box", o) or 0) * 1.1:
            pairs.append(f"**Posse sem profundidade:** muita bola, mas {fmt(v('touches_opp_box', t), 0)} toques na área × "
                         f"{fmt(v('touches_opp_box', o), 0)} do rival — rodou a bola sem atacar o espaço.")
    if g.has("shots_total") and g.has("xg") and (v("shots_total", t) or 0) >= 10:
        xs = (v("xg", t) or 0) / max(1, v("shots_total", t) or 1)
        if xs < .08:
            pairs.append(f"**Chuta muito ({fmt(v('shots_total', t), 0)}) — mas de lugar ruim:** {fmt(xs, 2)} de xG por chute; "
                         f"deixou de trabalhar a bola até a área.")
    if g.has("crosses_accurate") and (v("crosses_accurate", t) or 0) >= (v("crosses_accurate", o) or 0) + 3 and not st.empty:
        mid = int((st["y"].between(80 / 3, 160 / 3) & (st["x"] >= 102)).sum()) if "y" in st and "x" in st else None
        pairs.append(f"**Vive de cruzamento ({fmt(v('crosses_accurate', t), 0)} certos)** — " +
                     (f"mas só {mid} chute(s) do miolo da área: deixa de jogar por dentro." if mid is not None else
                      "o jogo por dentro fica em segundo plano."))
    def_act = (v("tackles_won", t) or 0) + (v("interceptions", t) or 0)
    if def_act and def_act >= ((v("tackles_won", o) or 0) + (v("interceptions", o) or 0)) + 4:
        if (v("fouls", t) or 0) > (v("fouls", o) or 0):
            pairs.append(f"**Marca forte ({int(def_act)} desarmes+interceptações) — mas faz falta:** {fmt(v('fouls', t), 0)} faltas "
                         f"× {fmt(v('fouls', o), 0)}; bola parada de graça para o rival.")
        if (v("possession_pct", t) or 50) < 45:
            pairs.append(f"**Recupera bem, mas devolve rápido:** só {fmt(v('possession_pct', t), 0)}% de posse — "
                         f"rouba e perde de novo, sem pausa para o time subir.")
    if g.has("shots_on_target") and (v("shots_total", t) or 0) and (v("shots_total", t) or 0) <= 8:
        acc = (v("shots_on_target", t) or 0) / max(1, v("shots_total", t) or 1)
        if acc >= .5:
            pairs.append(f"**Finaliza com precisão ({fmt(100 * acc, 0)}% no gol) — mas finaliza pouco** ({fmt(v('shots_total', t), 0)} "
                         f"chutes): falta volume de chegada.")
    if not good and not bad and not pairs:
        return None
    nums = [f"faz bem: {lab} {fmt(a, 2)} × {fmt(b, 2)}" for _, _, lab, a, b in good[:3]]
    nums += [f"fica devendo: {lab} {fmt(a, 2)} × {fmt(b, 2)}" for _, _, lab, a, b in bad[:3]]
    if not pairs and good and bad:
        pairs.append(f"Hipótese pelos números: o foco em **{good[0][2]}** pode ter custado **{bad[0][2]}** — conferir no vídeo.")
    direct = (pairs[0].split(":**")[0].replace("**", "") + "." if pairs else
              f"{g.pt(t)} se destacou em {good[0][2] if good else '—'} e ficou devendo em {bad[0][2] if bad else '—'}.")
    return _block(f"{g.pt(t)} — {direct[0].lower() + direct[1:]}", nums, pairs,
                  "o 'preço' de cada ponto forte é uma leitura pelos números do jogo (associação), não prova de causa.")


# ------------------------------------------------------------------------------------------------- 6. quem deve explorar escanteio
CORNER_REC = re.compile(r"(qual|que|quem) (time|equipe|lado)?.{0,40}(deveria|devia|precisa|tinha que|poderia|vale)\w* .{0,30}"
                        r"(escanteio|bola parada|bola aerea|jogo aereo|cobranca)|"
                        r"explorar (mais )?(os |as |a |o )?(escanteio|bola parada|cobranca|jogo aereo|bola aerea)|"
                        r"(escanteio|bola parada|jogo aereo).{0,40}(deveria|devia|vale a pena|compensa)")


def h_corner_rec(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _players

    nums, score = [], {}
    for t in g.teams:
        o = g.other(t)
        aw, ao = g.v("aerials_won", t), g.v("aerials_won", o)
        if aw is None:
            p = _players(g, t)
            aw = float(col(p, "aerials_won").sum()) if not p.empty and has_col(p, "aerials_won") else None
            po = _players(g, o)
            ao = float(col(po, "aerials_won").sum()) if not po.empty and has_col(po, "aerials_won") else None
        corners = g.v("corners", t)
        s = _shots_by(g, t)
        sp = s[s["situation"].astype(str).str.contains("Corner|SetPiece|Free Kick|FreeKick|Throw", case=False)] \
            if not s.empty and "situation" in s else pd.DataFrame()
        heads = int(s["shot_type"].astype(str).str.contains("Head", case=False).sum()) if not s.empty and "shot_type" in s else 0
        xsp = g.v("xg_set_play", t)
        if xsp is None and not sp.empty:
            xsp = float(pd.to_numeric(sp["xg"], errors="coerce").sum())
        share = (aw / (aw + ao)) if aw is not None and ao is not None and aw + ao > 0 else None
        bits = [f"escanteios {fmt(corners, 0)}" if corners is not None else None,
                f"duelos aéreos ganhos {fmt(aw, 0)} × {fmt(ao, 0)} ({fmt(100 * share, 0)}%)" if share is not None else None,
                f"xG de bola parada {fmt(xsp)}" if xsp is not None else None,
                f"{heads} cabeceio(s) a gol" if heads else None]
        nums.append(f"**{g.pt(t)}** — " + "; ".join(b for b in bits if b))
        score[t] = (share or .5) * 2 + (xsp or 0) * 2 + heads * .15
    if not score:
        return None
    best = max(score, key=score.get)
    o = g.other(best)
    reading = [f"{g.pt(best)} leva vantagem no alto — escanteio fechado na área e cobrança na segunda trave aproveitam isso.",
               f"{g.pt(o)}, se perde no alto, ganha mais com escanteio CURTO (tabela e cruzamento de outro ângulo) ou bola "
               f"rasteira na entrada da área, fugindo do duelo aéreo."]
    if abs(score[best] - score[o]) < .15:
        reading.insert(0, "Diferença pequena entre os dois — recomendação fraca, vale conferir mais jogos.")
    return _block(f"**{g.pt(best)}** deveria explorar mais os escanteios (ganhou mais no alto e/ou criou mais em bola parada).",
                  nums, reading, "a fonte não diz quem cobrou nem onde a bola caiu em cada escanteio; altura dos jogadores "
                                 "não entra (só duelos aéreos do jogo).")


# ------------------------------------------------------------------------------------------------- 7. finalizar difícil para o goleiro
FINISH_HARD = re.compile(r"(dificil|dificeis|dificultar|complicar|complicad|trabalho)\w* (para|pro|ao|a vida do|do) (o )?goleiro|"
                         r"(aumentar|melhorar) .{0,30}(probabilidade|chance|chances)\w* de (finalizar|marcar|fazer gol|gol|acertar)|"
                         r"finalizar (melhor|com mais qualidade|com qualidade)|melhorar (a |as )?finaliza|chutar melhor|"
                         r"caprichar na finaliza|finalizacoes mais perigosas|chutes mais perigosos")


def h_finish_hard(g: Game, q: str, team: str, memory) -> Optional[str]:
    ment = mentions(g, q)
    t = ment[0] if ment else team
    s = _shots_by(g, t)
    if s.empty:
        return None
    n = len(s)
    out_ = s["outcome"].astype(str) if "outcome" in s else pd.Series("", index=s.index)
    on = out_.str.contains("Goal|Saved|AttemptSaved", case=False) & ~out_.str.contains("Blocked", case=False)
    blocked = out_.str.contains("Blocked", case=False)
    xg = pd.to_numeric(s.get("xg"), errors="coerce")
    inside = (s["x"] >= 102) & s["y"].between(18, 62) if "x" in s and "y" in s else pd.Series(False, index=s.index)
    heads = s["shot_type"].astype(str).str.contains("Head", case=False) if "shot_type" in s else pd.Series(False, index=s.index)
    nums = [f"{n} finalizações: {int(on.sum())} no gol, {int(blocked.sum())} bloqueadas, {n - int(on.sum()) - int(blocked.sum())} "
            f"para fora/trave", f"{int(inside.sum())} de dentro da área × {n - int(inside.sum())} de fora"]
    if xg.notna().any():
        nums.append(f"xG médio por chute {fmt(xg.mean(), 2)} (dentro {fmt(xg[inside].mean(), 2) if inside.any() else '—'}, "
                    f"fora {fmt(xg[~inside].mean(), 2) if (~inside).any() else '—'})")
    xgot = pd.to_numeric(s.get("xgot"), errors="coerce") if "xgot" in s else pd.Series(dtype=float)
    tips: List[str] = []
    notes: List[str] = []
    if n - int(inside.sum()) >= max(3, .45 * n):
        tips.append(f"**Chegar mais perto:** {n - int(inside.sum())} de {n} chutes de fora — de longe o goleiro vê a bola sair. "
                    f"Trabalhar a jogada até o passe para dentro da área (cutback, infiltração).")
    if blocked.sum() >= max(2, .25 * n):
        tips.append(f"**Tirar o marcador antes de chutar:** {int(blocked.sum())} chutes travados — finta curta/condução para abrir "
                    f"o ângulo ou chutar de primeira antes do bloqueio fechar.")
    if n and on.sum() / n < .35:
        tips.append(f"**Acertar o alvo:** só {int(on.sum())} de {n} no gol — chute colocado (rasteiro, no canto) vale mais que força.")
    if xgot.notna().any() and on.any():
        xg_on, xgot_on = xg[on].sum(), xgot[on].sum()
        nums.append(f"Colocação nos chutes no gol: xGOT {fmt(xgot_on)} × xG {fmt(xg_on)} das mesmas chances")
        if xgot_on < xg_on:
            tips.append("**Colocar melhor a bola:** os chutes no gol foram mais perto do goleiro do que a chance permitia "
                        "(xGOT < xG) — mirar os cantos baixos e mudar o lado do corpo do goleiro.")
        else:
            notes.append("A colocação foi boa (xGOT ≥ xG): o problema não é a mira, é a quantidade/qualidade das chegadas.")
    if heads.sum() >= 3 and xg[heads].mean() < .08:
        tips.append(f"**Cabeceio mais perto do gol:** {int(heads.sum())} cabeceios com xG médio {fmt(xg[heads].mean(), 2)} — "
                    f"cruzar para a pequena área / primeira trave, não para a marca do pênalti.")
    bc = g.v("big_chances_missed", t)
    if bc:
        tips.append(f"**Decisão na cara do gol:** {fmt(bc, 0)} grande(s) chance(s) perdida(s) — treino de finalização sob pressão.")
    if not tips:
        tips.append("**Mais chegadas de dentro da área:** os números de chute não mostram um defeito claro de mira; "
                    "o caminho é finalizar mais vezes perto do gol.")
    first = tips[0].split(":**")[0].replace("**", "").strip().rstrip(".")
    return _block(f"para {g.pt(t)} complicar a vida do goleiro, o que os chutes deste jogo apontam primeiro é: "
                  f"**{first[0].lower() + first[1:]}**.", nums, tips + notes,
                  "a fonte não mede a posição do goleiro nem a pressão no chutador; a leitura sai do lugar, do resultado "
                  "e do xG/xGOT de cada chute.")


# ------------------------------------------------------------------------------------------------- 8. rede neural
NEURAL = re.compile(r"rede neural|rede de perigo|ia de perigo|modelo de perigo|perigo \(ia\)|perigo da ia|"
                    r"inteligencia artificial .{0,30}(perigo|analis|avali)|(modelo|ia) .{0,20}(analisou|avaliou) (o|esse|este) jogo")


def h_neural(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not g.has_events or g.events is None:
        s = g.shots if g.shots is not None else pd.DataFrame()
        nums = []
        if not s.empty and "xg" in s:
            top = s.assign(xg_sort=pd.to_numeric(s["xg"], errors="coerce")).sort_values("xg_sort", ascending=False).head(3)
            nums = [f"{int(_f(r.minute) or 0)}' {r.player_name} ({g.pt(r.team_name)}) — xG {fmt(r.xg_sort)}"
                    for r in top.itertuples()]
        return _block("não — a rede neural de perigo só avalia jogos com LANCES (coordenadas de cada passe e condução). "
                      f"Este jogo ({g.score()}) veio de {g.meta.get('data_source') or 'uma fonte'} só com estatísticas e mapa de "
                      "chutes. No lugar dela, o que mede perigo aqui é o xG de cada chute (as maiores chances abaixo).",
                      nums, ["Na página do jogo, a seção 🧠 Perigo (IA) aparece só nos jogos com lances (StatsBomb, Wyscout, "
                             "OpenPlay)."], None)
    try:
        from src.machine_learning.model_registry import champion_cached, score_actions

        sc = score_actions(g.events, champion_cached())
    except Exception:                                       # noqa: BLE001
        sc = pd.DataFrame()
    if sc is None or sc.empty or "p_perigo" not in sc:
        return _block("o jogo tem lances, mas a rede neural de perigo não está treinada/carregada neste computador.", [],
                      ["Treine em Bastidores › Treinar a IA › 🎯 Rede de perigo."], None)
    tcol = "team_name" if "team_name" in sc else ("team" if "team" in sc else None)
    nums = []
    if tcol:
        for t in g.teams:
            st = sc[sc[tcol] == t]
            if st.empty:
                continue
            nums.append(f"**{g.pt(t)}** — {len(st)} ações avaliadas; {int((st['p_perigo'] >= .3).sum())} com chance ≥ 30% de virar "
                        f"finalização; soma do perigo {fmt(st['p_perigo'].sum(), 1)}")
    top = sc.groupby("player_name")["p_perigo"].sum().sort_values(ascending=False).head(3) if "player_name" in sc else pd.Series()
    reading = [f"Quem mais gerou perigo pela rede: " + "; ".join(f"{k} ({fmt(v, 1)})" for k, v in top.items())] if len(top) else []
    reading.append("A rede dá a probabilidade de cada passe/condução terminar em finalização naquela posse — é uma 2ª opinião "
                   "ao lado do xT e do xG.")
    return _block("sim — este jogo tem lances e a rede neural de perigo avaliou cada passe e condução.", nums, reading,
                  "probabilidade estimada pelo modelo em uso (ver Bastidores); não é certeza de lance.")


# ------------------------------------------------------------------------------------------------- r28o: chance perdida
MISSED = re.compile(r"(perdeu|perderam|desperdic\w*|errou|isolou|mandou pra fora|chutou pra fora) (a |uma |as )?"
                    r"(chance|oportunidade|gol feito|grande chance|chances)|chance mais clara|chances? (mais )?claras? "
                    r"(perdidas?|desperdicadas?)|maior(es)? chances? (perdidas?|desperdicadas?)|gol feito|"
                    r"(chance|oportunidade) (mais )?(clara|incrivel|inacreditavel) (que )?(perdeu|desperdic)")


def h_missed_chance(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'quem perdeu a chance mais clara?' → os chutes SEM gol de maior xG (antes caía em 'erros que viraram chance')."""
    s = g.shots
    if s is None or s.empty or "xg" not in s:
        return None
    s = s.copy()
    s["xg"] = pd.to_numeric(s["xg"], errors="coerce")
    per = s["period"].astype(str) if "period" in s else pd.Series("", index=s.index)
    s = s[~per.isin(["5", "PenaltyShootout"])]
    goal = s["outcome"].astype(str).str.contains("Goal|Gol", case=False, na=False) if "outcome" in s else False
    pen = (s.get("kind").astype(str).eq("Penalty") if "kind" in s else False) | \
          (s.get("situation").astype(str).eq("Penalty") if "situation" in s else False)
    miss = s[~goal & s["xg"].notna()]
    ment = mentions(g, q)
    if len(ment) == 1:
        miss = miss[miss["team_name"] == ment[0]]
    if miss.empty:
        return None
    miss = miss.assign(pen_=pen[miss.index] if not isinstance(pen, bool) else False).sort_values("xg", ascending=False)
    out_pt = {"Saved": "defendido pelo goleiro", "Off T": "para fora", "Missed": "para fora", "Blocked": "bloqueado",
              "Post": "na trave", "Wayward": "sem direção", "Saved Off Target": "defendido", "Saved to Post": "na trave"}
    rows = []
    for r in miss.head(5).itertuples():
        x = _f(getattr(r, "x", None))
        where = ("dentro da pequena área" if x is not None and x >= 114 else "dentro da área" if x is not None and x >= 102
                 else "de fora da área" if x is not None else "")
        rows.append(f"{int(_f(r.minute) or 0)}' — **{r.player_name}** ({g.pt(r.team_name)}) · xG {fmt(r.xg, 2)} "
                    f"({100 * r.xg:.0f}% de chance) · {out_pt.get(str(r.outcome), str(r.outcome).lower())}"
                    + (f" · {where}" if where else "") + (" · pênalti" if bool(r.pen_) else ""))
    top = miss.iloc[0]
    direct = (f"a chance mais clara desperdiçada foi de **{top.player_name}** ({g.pt(top.team_name)}) aos "
              f"{int(_f(top.minute) or 0)}': xG {fmt(top.xg, 2)} — de cada 100 chutes assim, uns {100 * top.xg:.0f} viram gol.")
    reading = []
    for t in g.teams:
        tm = miss[miss["team_name"] == t]
        if not tm.empty:
            big = tm[tm["xg"] >= .3]
            reading.append(f"{g.pt(t)}: {len(big)} chance(s) clara(s) (xG ≥ 0,30) sem gol, somando xG {fmt(big['xg'].sum(), 2)}."
                           if len(big) else f"{g.pt(t)}: nenhuma chance de xG ≥ 0,30 desperdiçada.")
    return _block(direct, rows, reading, "chance clara = xG do chute (probabilidade de gol pelo lugar e tipo do chute); "
                  "disputa de pênaltis fora. Defesa do goleiro conta como chance perdida pelo atacante.")


OVERRIDES = [(MISSED, h_missed_chance), (NEURAL, h_neural), (OUTSIDE, h_outside_team), (GOAL_HOLE, h_goal_hole), (DEF_INFL, h_def_influence),
             (HYPO, h_hypo_swap), (TRADEOFF, h_tradeoff), (CORNER_REC, h_corner_rec), (FINISH_HARD, h_finish_hard)]
