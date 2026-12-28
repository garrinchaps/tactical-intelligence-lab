"""
Rodada 27x — perguntas frequentes que caíam em leituras vizinhas (achadas com um teste de 60 perguntas novas × 2 jogos).

Cada leitura responde só o que foi perguntado, com os números da fonte, e diz quando a fonte não mede. Nada aqui inventa
número: sem o dado, a resposta é a lacuna.

* pior jogador / quem decepcionou            * destaques de um time
* lateral/zagueiro/volante… que mais X        * "o centroavante do X jogou bem?"
* cartões / expulsão / jogo violento           * teve pênalti?
* placar do intervalo                          * 1º × 2º tempo
* nota de 0 a 10 para o time                   * perdas de bola no campo de defesa (lances)
* pressão alta (sem lances: diz o que falta)   * exploração dos lados
* goleiro falhou? / defesas                    * linha de três / formação
"""

from __future__ import annotations

import re
from typing import List, Optional

import pandas as pd

from src.intelligence.lab_ai.reasoning import Game, _f, _fold, fmt


def _teams_in_order(g: Game, q: str) -> List[str]:
    from src.intelligence.lab_ai.coach import teams_in_order

    return teams_in_order(g, q)


def _team(g: Game, q: str, team: str) -> str:
    cited = _teams_in_order(g, q)
    return cited[0] if cited else team


def _players(g: Game, team: Optional[str] = None) -> pd.DataFrame:
    p = g.players
    if not isinstance(p, pd.DataFrame) or p.empty:
        return pd.DataFrame()
    p = p.copy()
    p["minutes"] = pd.to_numeric(p.get("minutes"), errors="coerce").fillna(0)
    if "rating" in p.columns:
        p["rating"] = pd.to_numeric(p["rating"], errors="coerce")
    return p[p["team"] == team] if team else p


def _brain():
    from src.intelligence.lab_ai import brain as B

    return B


# ------------------------------------------------------------------------------------------------- pior / decepção
WORST = re.compile(r"decepcion|jogou mal|foi mal|abaixo do esperado|pior (jogador|atuacao|em campo)|quem (mais )?falhou")


def h_worst(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not WORST.search(fq) or re.search(r"goleir|time|equipe|setor|defesa", fq):
        return None
    cited = _teams_in_order(g, q)
    q2 = "quem foi o pior jogador" + (f" do {cited[0]}" if cited else "") + "?"
    fn = _brain().HANDLERS.get("melhor")
    return fn(g, q2, cited[0] if cited else team, memory) if fn else None


# ------------------------------------------------------------------------------------------------- destaques
HIGHLIGHTS = re.compile(r"(quais|que) jogadores .{0,25}(se destacaram|foram bem|jogaram bem|brilharam)|destaques? (do|da|de)")


def h_highlights(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not HIGHLIGHTS.search(_fold(q)):
        return None
    cited = _teams_in_order(g, q)
    p = _players(g, cited[0] if cited else None)
    if p.empty or "rating" not in p.columns or p["rating"].isna().all():
        return None
    top = p[p["minutes"] >= 20].dropna(subset=["rating"]).sort_values(["rating", "minutes"], ascending=[False, False]).head(3)
    if top.empty:
        return None
    src = _brain()._rating_src(g)
    who = f" do **{g.pt(cited[0])}**" if cited else ""
    rows = [f"**{r.player}**" + ("" if cited else f" ({g.pt(r.team)})") + f" — nota {fmt(r.rating, 1)} em {fmt(r.minutes, 0)} min"
            for r in top.itertuples()]
    return (f"Os destaques{who} pela {src}: " + ", ".join(str(r.player) for r in top.itertuples()) + "."
            "\n\n**Os números:**\n" + "\n".join(f"- {x}" for x in rows))


# ------------------------------------------------------------------------------------------------- por posição
POS_WORDS = {
    "lateral": (r"\b(?:RB|LB|RWB|LWB|WB)\b|RIGHT BACK|LEFT BACK|WING BACK|LATERAL", "laterais"),
    "zagueiro": (r"\bCB\b|CENTER BACK|CENTRE BACK|ZAGUEIR", "zagueiros"),
    "volante": (r"\b(?:DM|CDM)\b|DEFENSIVE MIDFIELD|VOLANTE", "volantes"),
    "meia": (r"\b(?:CM|AM|CAM|LCM|RCM)\b|CENTER MIDFIELD|CENTRE MIDFIELD|ATTACKING MIDFIELD|\bMEIA", "meias"),
    "ponta": (r"\b(?:LW|RW|LM|RM)\b|WING\b|LEFT MIDFIELD|RIGHT MIDFIELD|PONTA", "pontas"),
    "centroavante": (r"\b(?:ST|CF|LCF|RCF)\b|CENTER FORWARD|CENTRE FORWARD|STRIKER|CENTROAVANTE", "centroavantes"),
    "atacante": (r"\b(?:ST|CF|LW|RW|LCF|RCF)\b|FORWARD|WING\b|ATACANTE|CENTROAVANTE|PONTA", "atacantes"),
    "goleiro": (r"\bGK\b|GOALKEEPER|GOLEIR", "goleiros"),
}
POS_RANK = re.compile(r"(qual|que|quem foi o) (lateral|zagueiro|volante|meia|ponta|atacante|centroavante|goleiro)\b")
POS_ONE = re.compile(r"(o|a) (lateral|zagueiro|volante|meia|ponta|atacante|centroavante|goleiro)( \w+)? (do|da|de) .{2,40}"
                     r"(jogou|foi|esteve|atuou|rendeu)")


def _by_pos(g: Game, word: str, team: Optional[str] = None) -> pd.DataFrame:
    p = _players(g, team)
    if p.empty or "position" not in p.columns:
        return pd.DataFrame()
    pat = POS_WORDS[word][0]
    pos = p["position"].fillna("").astype(str).str.upper()
    sub = p[pos.str.contains(pat, regex=True)]
    if word == "lateral":                                 # "Center Back" não é lateral
        sub = sub[~sub["position"].astype(str).str.upper().str.contains("CENTER|CENTRE|\\bCB\\b", regex=True)]
    return sub


def h_position_rank(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    m = POS_RANK.search(fq)
    if not m:
        return None
    word = m.group(2)
    cited = _teams_in_order(g, q)
    sub = _by_pos(g, word, cited[0] if cited else None)
    sub = sub[sub["minutes"] >= 15] if not sub.empty else sub
    if sub.empty:
        return (f"A escalação desta fonte não traz a posição dos jogadores de um jeito que permita separar os "
                f"{POS_WORDS[word][1]} — não dá para responder sem chutar.")
    attack = re.search(r"apoi|ataque|ofensiv|criou|chance|cruz|subiu", fq)
    defend = re.search(r"defend|marc|desarm|segur|sem a bola", fq)
    cols = ([("goalAssists", 2.5), ("chances_created", 1.5), ("touches_opp_box", .6), ("passes_into_final_third", .3),
             ("cruzamentos", .5), ("totalShots", .5), ("dribbles_succeeded", .5)] if attack else
            [("matchstats.headers.tackles", 1), ("interceptions", 1), ("recoveries", .5), ("clearances", .5)] if defend
            else [])
    have = [(c, w) for c, w in cols if c in sub.columns and pd.to_numeric(sub[c], errors="coerce").fillna(0).sum() > 0]
    if have:
        sub = sub.assign(_i=sum(pd.to_numeric(sub[c], errors="coerce").fillna(0) * w for c, w in have))
        crit = "pelos números " + ("ofensivos" if attack else "defensivos")
    elif "rating" in sub.columns and sub["rating"].notna().any():
        sub = sub.assign(_i=sub["rating"])
        crit = "pela nota da partida"
        have = []
    else:
        return None
    top = sub.sort_values(["_i", "minutes"], ascending=[False, False]).head(4)
    labels = {"goalAssists": "assistências", "chances_created": "passes para finalização", "touches_opp_box": "toques na área",
              "passes_into_final_third": "passes para o terço final", "cruzamentos": "cruzamentos",
              "totalShots": "finalizações", "dribbles_succeeded": "dribles certos",
              "matchstats.headers.tackles": "desarmes", "interceptions": "interceptações", "recoveries": "recuperações",
              "clearances": "cortes"}
    rows = []
    for r in top.to_dict("records"):
        bits = [f"{fmt(r.get(c), 0)} {labels[c]}" for c, _ in have if (_f(r.get(c)) or 0) > 0]
        if not have and r.get("rating") is not None:
            bits = [f"nota {fmt(r['rating'], 1)}"]
        rows.append(f"**{r['player']}** ({g.pt(str(r['team']))}, {r.get('position')}) — {', '.join(bits) or 'pouca ação'} · "
                    f"{fmt(r['minutes'], 0)} min")
    first = top.iloc[0]
    return (f"Entre os {POS_WORDS[word][1]}, quem mais se destacou {crit} foi **{first['player']}** "
            f"({g.pt(str(first['team']))})." + "\n\n**Os números:**\n" + "\n".join(f"- {x}" for x in rows))


def h_position_player(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'O centroavante do França jogou bem?' → acha o jogador da posição (mais minutos) e lê a atuação dele."""
    fq = _fold(q)
    m = POS_ONE.search(fq)
    if not m:
        return None
    word = m.group(2)
    t = _team(g, q, team)
    sub = _by_pos(g, word, t)
    if sub.empty:
        return None
    row = sub.sort_values("minutes", ascending=False).iloc[0]
    md = describe_player(g, row)
    return (f"O {word} do **{g.pt(t)}** com mais minutos foi **{row['player']}**.\n\n" + md) if md else None


def describe_player(g: Game, row: pd.Series) -> Optional[str]:
    """Leitura da atuação a partir da LINHA exata do jogador (sem procurar pelo nome — "Centroavante ATL" virava outro)."""
    from src.intelligence.player_line import player_summary

    B = _brain()
    name = str(row.get("player"))
    d = {k: v for k, v in row.to_dict().items() if not (isinstance(v, float) and pd.isna(v))}
    d.update(jogador=name, minutos=d.get("minutes"), nota=d.get("rating"), fonte_nota=B._rating_src(g))
    txt = player_summary(d, g.pt(str(row.get("team") or "")))
    tp = _players(g, row.get("team"))
    if "rating" in tp.columns:
        tp = tp[tp["minutes"] >= 20].dropna(subset=["rating"]).sort_values("rating", ascending=False)
        if name in set(tp["player"]):
            txt += (f"\n\n_Na {B._rating_src(g)}, foi o {list(tp['player']).index(name) + 1}º de {len(tp)} do "
                    f"{g.pt(str(row.get('team')))} com 20+ minutos._")
    return txt


# ------------------------------------------------------------------------------------------------- cartões / violência
CARDS = re.compile(r"expuls|cartao vermelho|cartoes? vermelhos?|\bcartoes?\b|\bcartao\b|violent|jogo (pegado|truncado|faltoso)|"
                   r"(muitas|quantas) faltas")


def _card_counts(g: Game):
    yel, red = {t: 0 for t in g.teams}, {t: 0 for t in g.teams}
    names = {t: [] for t in g.teams}
    src = False
    for e in g.timeline:
        ty = str(e.get("type") or "")
        if "card" in ty.lower() or "cart" in ty.lower():
            src = True
            t = e.get("team")
            if t not in yel:
                continue
            if "red" in ty.lower() or "vermelh" in ty.lower() or "second" in ty.lower():
                red[t] += 1
                names[t].append(f"{e.get('player') or 'jogador não informado'} (vermelho, {int(_f(e.get('minute')) or 0)}')")
            else:
                yel[t] += 1
    if not src:
        for t in g.teams:
            y, r = g.v("yellow_cards", t), g.v("red_cards", t)
            if y is not None or r is not None:
                src = True
                yel[t], red[t] = int(y or 0), int(r or 0)
    ev = g.events
    if isinstance(ev, pd.DataFrame) and "foul_committed_card_name" in ev.columns and not any(red.values()):
        cards = ev[ev["foul_committed_card_name"].fillna("").astype(str).str.contains("Red|Second", regex=True)]
        if "bad_behaviour_card_name" in ev.columns:
            cards = pd.concat([cards, ev[ev["bad_behaviour_card_name"].fillna("").astype(str).str.contains("Red|Second",
                                                                                                         regex=True)]])
        for r in cards.itertuples():
            t = getattr(r, "team_name", None)
            if t in red:
                red[t] += 1
                names[t].append(f"{getattr(r, 'player_name', '')} (vermelho, {int((_f(getattr(r, 'minute', 0)) or 0) + 1)}')")
    return yel, red, names, src


def h_cards(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not CARDS.search(fq):
        return None
    yel, red, names, src = _card_counts(g)
    fouls = {t: g.v("fouls", t) for t in g.teams}
    a, b = g.teams
    if not src and all(v is None for v in fouls.values()):
        return "Esta fonte não traz cartões nem faltas para este jogo — não dá para dizer quantos houve."
    lines = []
    if src:
        lines.append(f"Amarelos: {g.pt(a)} {yel[a]} × {yel[b]} {g.pt(b)}")
        lines.append(f"Vermelhos: {g.pt(a)} {red[a]} × {red[b]} {g.pt(b)}")
    if all(v is not None for v in fouls.values()):
        lines.append(f"Faltas cometidas: {g.pt(a)} {fmt(fouls[a], 0)} × {fmt(fouls[b], 0)} {g.pt(b)}")
    nred = sum(red.values())
    if re.search(r"expuls|vermelh", fq):
        head = ("**Não houve expulsão.**" if src and nred == 0 else
                f"**Sim:** {'; '.join(x for t in g.teams for x in names[t]) or f'{nred} cartão(ões) vermelho(s)'}." if nred
                else "A fonte não registra cartões vermelhos neste jogo.")
    elif re.search(r"violent|pegado|truncado|faltoso|faltas", fq):
        tf = sum(_f(v) or 0 for v in fouls.values())
        ty = sum(yel.values())
        level = ("bem pegado" if tf >= 32 or ty >= 7 else "normal" if tf >= 18 or ty >= 3 else "limpo")
        head = (f"Pelos números, um jogo **{level}**: " + (f"{fmt(tf, 0)} faltas" if tf else "") +
                (f"{', ' if tf else ''}{ty} amarelo(s)" if src else "") + (f" e {nred} vermelho(s)" if nred else "") + ".")
    else:
        head = f"Foram **{sum(yel.values())} amarelo(s)** e **{nred} vermelho(s)** no jogo." if src else \
            "A fonte não traz cartões; só as faltas abaixo."
    return head + "\n\n**Os números:**\n" + "\n".join(f"- {x}" for x in lines)


# ------------------------------------------------------------------------------------------------- pênalti
PEN = re.compile(r"(teve|houve|marcou|cobrou|perdeu|errou|foi) .{0,15}penalti|penaltis? (no jogo|na partida)|\bpenalti\?")


def h_penalty(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not PEN.search(fq) or re.search(r"disputa|decis\w* por penaltis|nos penaltis", fq):
        return None
    sh = g.shots
    rows, known = [], False
    if isinstance(sh, pd.DataFrame) and not sh.empty:
        cols = [c for c in ("situation", "shot_type", "kind") if c in sh.columns]
        if cols:
            known = True
            d = sh[pd.to_numeric(sh.get("minute"), errors="coerce").fillna(0) < 121]
            pen = d[d[cols].fillna("").astype(str).apply(lambda s: s.str.contains("enalt|enalty", regex=True)).any(axis=1)]
            for r in pen.to_dict("records"):
                res = str(r.get("outcome") or "")
                rows.append(f"{int(_f(r.get('minute')) or 0)}' {r.get('player_name') or ''} ({g.pt(str(r.get('team_name')))})"
                            f" — {'gol' if 'Goal' in res or 'gol' in res.lower() else 'não converteu'}")
    goals_pen = [e for e in g.timeline if e.get("type") == "Goal" and "pen" in _fold(str(e.get("situation") or e.get("detail") or ""))]
    if not known and goals_pen:
        known = True
        rows = [f"{int(_f(e.get('minute')) or 0)}' {e.get('player')} ({g.pt(str(e.get('team')))}) — gol" for e in goals_pen]
    if not known:
        return ("Esta fonte não marca o tipo de cada finalização nem dos gols — não dá para dizer se houve pênalti (os gols "
                "foram: " + "; ".join(f"{int(_f(e.get('minute')) or 0)}' {e.get('player')}" for e in g.timeline
                                      if e.get("type") == "Goal") + ").")
    if not rows:
        return "**Não houve pênalti** no tempo de jogo, pelos chutes que a fonte registra."
    return f"**Sim — {len(rows)} pênalti(s)** no tempo de jogo:\n\n" + "\n".join(f"- {x}" for x in rows)


# ------------------------------------------------------------------------------------------------- intervalo / tempos
HT_SCORE = re.compile(r"placar (no|do|ao) (intervalo|primeiro tempo|fim do primeiro)|como (terminou|acabou) o primeiro tempo|"
                      r"(quanto|como) estava no intervalo|resultado do primeiro tempo")
HALVES = re.compile(r"primeiro ou (no )?segundo tempo|segundo ou (no )?primeiro tempo|(melhor|pior) em qual tempo|"
                    r"primeiro tempo .{0,20} segundo tempo|qual tempo (foi )?melhor")


def _ht(g: Game):
    goals = [e for e in g.timeline if e.get("type") == "Goal"]
    first = [e for e in goals if (_f(e.get("minute")) or 99) <= 45 and str(e.get("period") or "1") in ("1", "1.0")]
    return {t: sum(1 for e in first if e.get("team") == t) for t in g.teams}, first


def h_halftime_score(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not HT_SCORE.search(_fold(q)):
        return None
    h1, first = _ht(g)
    a, b = g.teams
    md = f"**No intervalo: {g.pt(a)} {h1[a]} x {h1[b]} {g.pt(b)}.**"
    if first:
        md += "\n\n**Gols do 1º tempo:**\n" + "\n".join(f"- {int(_f(e.get('minute')) or 0)}' {e.get('player') or ''} "
                                                         f"({g.pt(str(e.get('team')))})" for e in first)
    return md + f"\n\nPlacar final: {g.pt(a)} {int(g.hs or 0)} x {int(g.as_ or 0)} {g.pt(b)}."


def h_halves(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not HALVES.search(_fold(q)):
        return None
    t = _team(g, q, team)
    o = g.other(t)
    goals = [e for e in g.timeline if e.get("type") == "Goal"]
    gl = lambda tm, lo, hi: sum(1 for e in goals if e.get("team") == tm and lo < (_f(e.get("minute")) or 0) <= hi)  # noqa: E731
    lines = [f"Gols: 1º tempo {g.pt(t)} {gl(t, 0, 45)} × {gl(o, 0, 45)} · 2º tempo {g.pt(t)} {gl(t, 45, 95)} × {gl(o, 45, 95)}"]
    sh = g.shots
    verdict = None
    if isinstance(sh, pd.DataFrame) and not sh.empty and "xg" in sh.columns:
        m = pd.to_numeric(sh["minute"], errors="coerce").fillna(0)
        from src.intelligence.lab_ai.reasoning import measures_xg, xgp

        known = measures_xg(g)                          # rodada 34: sem xG na fonte, a comparação é pelo número de chutes, e a resposta diz isso
        x = pd.to_numeric(sh["xg"], errors="coerce").fillna(0)
        st = {}
        for lab, lo, hi in (("1º tempo", 0, 45), ("2º tempo", 45, 95)):
            part = (m > lo) & (m <= hi)
            mine, theirs = part & (sh["team_name"] == t), part & (sh["team_name"] == o)
            st[lab] = (int(mine.sum()), float(x[mine].sum()), int(theirs.sum()), float(x[theirs].sum()))
            xs = (st[lab][1], st[lab][3]) if known else (None, None)
            lines.append(f"{lab}: {g.pt(t)} {st[lab][0]} chutes{xgp(xs[0])} × {st[lab][2]}{xgp(xs[1])}")
        k, gap = (1, .2) if known else (0, 2)
        d1 = st["1º tempo"][k] - st["1º tempo"][k + 2]
        d2 = st["2º tempo"][k] - st["2º tempo"][k + 2]
        verdict = ("no **1º tempo**" if d1 > d2 + gap else "no **2º tempo**" if d2 > d1 + gap else "**de forma parecida nos dois**")
    if verdict:
        head = f"Pelo saldo de {'chances (xG a favor − contra)' if known else 'chutes (a favor − contra; esta fonte não mede o xG)'}, {g.pt(t)} jogou melhor {verdict}."
    else:
        head = (f"Esta fonte não separa os chutes por tempo; pelos gols, {g.pt(t)} marcou {gl(t, 0, 45)} no 1º e "
                f"{gl(t, 45, 95)} no 2º tempo (sofreu {gl(o, 0, 45)} e {gl(o, 45, 95)}).")
    return head + "\n\n**Os números:**\n" + "\n".join(f"- {x}" for x in lines)


# ------------------------------------------------------------------------------------------------- nota do time
TEAM_GRADE = re.compile(r"nota (de )?0 a 10|nota (para|pro|ao|do|da) (o |a )?(time|equipe|\w+)|que nota (voce )?(da|daria)")


def h_team_grade(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not TEAM_GRADE.search(fq) or re.search(r"jogador|goleiro|atacante|zagueiro", fq):
        return None
    t = _team(g, q, team)
    p = _players(g, t)
    if p.empty or "rating" not in p.columns or p["rating"].isna().all():
        return "Esta fonte não traz nota dos jogadores deste jogo — não dá para dar uma nota ao time sem inventar."
    p = p[(p["minutes"] > 0) & p["rating"].notna()]
    avg = float((p["rating"] * p["minutes"]).sum() / max(p["minutes"].sum(), 1))
    src = _brain()._rating_src(g)
    best = p.sort_values("rating", ascending=False).iloc[0]
    worst = p[p["minutes"] >= 45].sort_values("rating").head(1)
    md = (f"**Nota {fmt(avg, 1)}** para o {g.pt(t)} — média das notas dos jogadores ({src}), pesada pelos minutos.")
    md += ("\n\n**Os números:**\n" + f"- Melhor: {best['player']} ({fmt(best['rating'], 1)})" +
           (f"\n- Mais baixa (45+ min): {worst.iloc[0]['player']} ({fmt(worst.iloc[0]['rating'], 1)})" if not worst.empty else "") +
           f"\n- Jogadores avaliados: {len(p)}")
    return md


# ------------------------------------------------------------------------------------------------- perdas no próprio campo
OWN_LOSS = re.compile(r"perd\w* (muitas |a )?bolas? (no|em seu|no seu|na) (campo de defesa|proprio campo|campo defensivo|saida)|"
                      r"perdas? (de bola )?(na saida|no campo de defesa|no proprio campo)")


def h_own_half_losses(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not OWN_LOSS.search(_fold(q)):
        return None
    t = _team(g, q, team)
    ev = g.events
    if not isinstance(ev, pd.DataFrame) or ev.empty or "x" not in ev.columns:
        return ("Esta fonte não traz onde cada perda de bola aconteceu (não há coordenadas) — não dá para separar as perdas "
                "no campo de defesa.")
    x = pd.to_numeric(ev["x"], errors="coerce")
    lost = ev["type_name"].isin(["Dispossessed", "Miscontrol"]) | ((ev["type_name"] == "Pass") & ev.get(
        "pass_outcome_name", pd.Series(index=ev.index, dtype=object)).isin(["Incomplete", "Out"]))
    out = {}
    for tm in g.teams:
        mine = lost & (ev["team_name"] == tm)
        out[tm] = (int((mine & (x < 40)).sum()), int((mine & (x >= 40) & (x < 80)).sum()), int((mine & (x >= 80)).sum()))
    o = g.other(t)
    lines = [f"**{g.pt(tm)}** — terço de defesa {v[0]}, meio {v[1]}, ataque {v[2]}" for tm, v in out.items()]
    much = out[t][0] > out[o][0] * 1.3 and out[t][0] >= 8
    return ((f"**Sim** — {g.pt(t)} perdeu {out[t][0]} bolas no próprio terço de defesa ({out[o][0]} do rival)." if much else
             f"**Não muitas** — {g.pt(t)} perdeu {out[t][0]} bolas no próprio terço de defesa ({out[o][0]} do rival).")
            + "\n\n**Os números (passes errados, bolas tomadas e domínios errados, por terço):**\n"
            + "\n".join(f"- {x}" for x in lines))


# ------------------------------------------------------------------------------------------------- pressão alta / lados
HIGH_PRESS = re.compile(r"pression\w* (alto|la em cima|na saida)|pressao (alta|na saida)|marc\w* (alto|em cima|na saida)|"
                        r"marcacao (alta|pressao)")
SIDES = re.compile(r"(explor\w*|atac\w*|us\w*) (os|pelos|pelas) (lados|pontas|beiradas|corredores)|amplitude|"
                   r"(mais|muito) pel[ao]s? (lados|pontas)")


def h_high_press(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not HIGH_PRESS.search(_fold(q)):
        return None
    if g.has_events:
        fn = _brain().HANDLERS.get("pressao")
        return fn(g, q, _team(g, q, team), memory) if fn else None
    t = _team(g, q, team)
    o = g.other(t)
    ph = g.v("passes_opp_half", o)
    return ("Esta fonte não tem lances, então não mede pressões nem onde o time recuperou a bola — não dá para afirmar "
            "pressão alta." + (f"\n\nO indício disponível: o {g.pt(o)} trocou {fmt(ph, 0)} passes no campo de ataque "
                               f"(muitos passes do rival no nosso campo sugerem que ele saiu jogando sem ser apertado)."
                               if ph is not None else ""))


def h_sides(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not SIDES.search(_fold(q)):
        return None
    t = _team(g, q, team)
    sides = (g.extra or {}).get("zonas_ataque") or {}
    z = (sides.get("home" if t == g.home else "away") or {}).get("total") or (sides.get("home" if t == g.home else "away") or {})
    if z and any(k in z for k in ("left", "center", "right")):
        l, c, r = z.get("left") or 0, z.get("center") or 0, z.get("right") or 0
        lado = max((("esquerda", l), ("meio", c), ("direita", r)), key=lambda kv: kv[1])
        return (f"{g.pt(t)} atacou mais pela **{lado[0]}** ({lado[1]}% dos ataques)." +
                f"\n\n**Os números:**\n- Esquerda {l}% · meio {c}% · direita {r}%")
    sh = g.shots
    if isinstance(sh, pd.DataFrame) and not sh.empty and "y" in sh.columns:
        mine = sh[sh["team_name"] == t]
        y = pd.to_numeric(mine["y"], errors="coerce")
        left, mid, right = int((y < 26.7).sum()), int(((y >= 26.7) & (y <= 53.3)).sum()), int((y > 53.3).sum())
        tot = max(left + mid + right, 1)
        lados = (left + right) / tot
        return ((f"**Pouco** — {g.pt(t)} finalizou mais pelo meio ({mid} de {tot} chutes)." if lados < .4 else
                 f"**Sim** — {round(100 * lados)}% dos chutes do {g.pt(t)} saíram pelos lados.") +
                f"\n\n**Os números (onde saíram as finalizações):**\n- Esquerda {left} · meio {mid} · direita {right}")
    return (f"Esta fonte não traz por onde o {g.pt(t)} atacou (sem corredores nem mapa de chutes) — não dá para afirmar "
            f"se explorou os lados.")


# ------------------------------------------------------------------------------------------------- goleiro / formação
GK_Q = re.compile(r"goleiro .{0,20}(falhou|foi bem|salvou|errou|jogou bem|decisivo)|(falha|erro) do goleiro")
FORM_Q = re.compile(r"linha de (3|tres|4|quatro|5|cinco)|(tres|3|cinco|5) zagueiros|com (tres|3) atras|esquema tatico|"
                    r"\bqual (foi )?(a )?(formacao|esquema|desenho)\b")


def h_goalkeeper(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not GK_Q.search(_fold(q)):
        return None
    fn = _brain().HANDLERS.get("goleiro")
    md = fn(g, q, _team(g, q, team), memory) if fn else None
    if md:
        return md
    t = _team(g, q, team)
    o = g.other(t)
    ot, sv = g.v("shots_on_target", o), g.v("saves", t)
    goals = int(g.as_ or 0) if t == g.home else int(g.hs or 0)
    if ot is None:
        return "Esta fonte não traz chutes no gol nem defesas — não dá para avaliar o goleiro sem inventar."
    return (f"O goleiro do {g.pt(t)} enfrentou {fmt(ot, 0)} chutes no gol e sofreu {goals} gol(s)"
            + (f", com {fmt(sv, 0)} defesas" if sv is not None else "") + ". Sem o xG de cada chute, não dá para dizer se "
            "algum gol era defensável.")


def h_formation(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not FORM_Q.search(fq):
        return None
    t = _team(g, q, team)
    fn = _brain().HANDLERS.get("formacao")
    md = fn(g, q, t, memory) if fn else None
    m = re.search(r"linha de (3|tres|4|quatro|5|cinco)|(tres|3|cinco|5) zagueiros|com (tres|3) atras", fq)
    if m and md:                                          # pergunta de sim/não: a resposta começa pelo sim/não
        from src.intelligence.lab_ai.reasoning import formation_of

        f = formation_of(g, t)
        asked = {"3": 3, "tres": 3, "4": 4, "quatro": 4, "5": 5, "cinco": 5}[next(x for x in m.groups() if x)]
        if f and f[0].isdigit():
            back = int(f[0])
            yes = back == asked or (asked == 3 and back == 5) or (asked == 5 and back == 3 and "5" in f[:3])
            md = ((f"**Sim** — {g.pt(t)} saiu no {f} ({back} atrás)." if yes else
                   f"**Não** — {g.pt(t)} saiu no {f}, com linha de {back} atrás.") + "\n\n" + md)
    return md


ROUTES = [h_worst, h_highlights, h_position_player, h_position_rank, h_cards, h_penalty, h_halftime_score, h_halves,
          h_team_grade, h_own_half_losses, h_high_press, h_sides, h_goalkeeper, h_formation]
