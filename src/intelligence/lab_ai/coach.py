"""
Rodada 27w — o RACIOCÍNIO DE TREINADOR do Assistente + catálogo de métricas + verificador de cobertura.

Por que existe: no teste Atlético-MG 0 x 2 Boca, o Assistente respondia "grandes chances" quando a pergunta pedia posse e
finalizações, usava a NOTA geral para "participação ofensiva", repetia o bloco de controle em perguntas diferentes e não
transformava análise em decisão (trocas, plano de jogo). Aqui cada tipo de pergunta de treinador tem a sua leitura:

* `METRICS` — catálogo central: sinônimos → chave da fonte, rótulo, unidade e direção. "finalizações" ≠ "no alvo" ≠
  "grandes chances"; a ordem dos padrões garante que o mais específico vence.
* `h_metric_compare` — "qual equipe teve mais X e Y?": responde EXATAMENTE as métricas pedidas, com os dois números.
* `h_offensive_participation` — índice declarado (chutes, chances criadas, toques na área, dribles, passes no terço final,
  gols e assistências), por time quando a pergunta diz "de suas equipes".
* `h_possession_value` — posse × território × presença na área × perigo do time citado, com veredito.
* `h_neutralized_build` — o funil de quem foi neutralizado (campo de ataque → área → chute → chance) e o limite honesto
  (sem lances não se sabe COMO o rival pressionou).
* `h_defensive_transition` — sem lances: o que os totais mostram + correções marcadas como recomendação.
* `h_halftime_plan` — duas trocas com reservas DISPONÍVEIS do time que perde + uma mudança de estrutura, cada uma com o
  problema que resolve.
* `h_space_and_creation` — ocupação (proxies declarados: território, presença na área) + criação (chutes, chances).
* `h_game_plan` — plano por fase (saída, progressão, último terço, pós-perda, defesa) com a evidência de cada item.
* `h_full_report` — FATOS / INTERPRETAÇÕES / HIPÓTESES / O QUE A FONTE NÃO MEDE.
* `coverage_fix` — depois de qualquer motor: se a pergunta pediu uma métrica do catálogo e a resposta não trouxe os dois
  números dela, a linha que falta é acrescentada (nunca um número que a fonte não tem).

Tudo sai dos números do jogo; recomendações aparecem como recomendação, hipóteses como hipótese.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from src.intelligence.lab_ai.reasoning import Game, _fold, _f, fmt

# (padrão na pergunta, chave do time, rótulo, unidade, maior é melhor?) — do mais específico ao mais genérico
METRICS: List[Tuple[str, str, str, str, bool]] = [
    (r"finaliza\w* (no alvo|no gol|certas|enquadrad)|chutes? (no alvo|no gol|certos)|no alvo", "shots_on_target",
     "finalizações no alvo", "", True),
    (r"grandes? chances? perdid|chances? claras? perdid", "big_chances_missed", "grandes chances perdidas", "", False),
    (r"grandes? chances?|chances? claras?", "big_chances", "grandes chances", "", True),
    (r"(chut\w*|finaliz\w*) .{0,15}de fora( da area)?|de fora da area", "shots_outside_box", "finalizações de fora da área", "", True),
    (r"(chut\w*|finaliz\w*) .{0,15}de dentro( da area)?|de dentro da area", "shots_inside_box", "finalizações de dentro da área", "",
     True),
    (r"finaliz\w*|chut\w*|arremat", "shots_total", "finalizações", "", True),
    (r"\bposs?e\b|\bpose de bola", "possession_pct", "posse de bola", "%", True),
    (r"\bxgot\b", "xgot", "xGOT", "", True),
    (r"\bxg\b|gols? esperad", "xg", "xG", "", True),
    (r"toques? na (grande )?area", "touches_opp_box", "toques na área rival", "", True),
    (r"precis\w* (de|dos) passes?|acerto (de|dos) passes?|err\w* (muitos )?passes?|passes? errad", "pass_accuracy_pct",
     "precisão de passe", "%", True),
    (r"passes? (no|do) campo de ataque|passes? no campo advers", "passes_opp_half", "passes no campo de ataque", "", True),
    (r"bolas? longas?|lancamentos?", "long_balls_accurate", "bolas longas certas", "", True),
    (r"passes? certos?|passes?\b", "passes_accurate", "passes certos", "", True),
    (r"escanteios?", "corners", "escanteios", "", True),
    (r"faltas?", "fouls", "faltas cometidas", "", False),
    (r"desarmes?", "tackles_won", "desarmes", "", True),
    (r"intercepta", "interceptions", "interceptações", "", True),
    (r"duelos? aereos?|jogo aereo|bolas? aereas?", "aerials_won", "duelos aéreos ganhos", "", True),
    (r"cruzamentos?|cruz(ou|aram|ar)\b", "crosses_accurate", "cruzamentos certos", "", True),
    (r"dribles?", "dribbles_completed", "dribles certos", "", True),
    (r"impedimentos?", "offsides", "impedimentos", "", False),
    (r"cartoes? amarelos?|amarelos?", "yellow_cards", "cartões amarelos", "", False),
    (r"defesas? do goleiro|defesas difíceis|\bdefesas\b", "saves", "defesas do goleiro", "", True),
]


def requested_metrics(question: str) -> List[Tuple[str, str, str, bool]]:
    """Métricas de EQUIPE pedidas, sem duplicar (o padrão mais específico consome o trecho)."""
    fq = _fold(question)
    out, used = [], []
    for pat, key, lab, unit, up in METRICS:
        for m in re.finditer(pat, fq):
            if any(a <= m.start() < b for a, b in used):
                continue
            used.append((m.start(), m.end()))
            if key == "fouls" and re.search(r"sofr\w* .{0,12}faltas?|faltas? sofrid", fq):
                break                                        # faltas SOFRIDAS não são as cometidas pelo time
            if key not in [o[1] for o in out]:
                out.append((m.start(), key, lab, unit, up))
            break
    return [o[1:] for o in sorted(out)]                 # na ordem em que a pergunta pede


def _n(v, unit: str = "") -> str:
    if v is None:
        return "—"
    s = fmt(v, 0) if float(v).is_integer() or unit == "%" else fmt(v, 2)
    return s + ("%" if unit == "%" else "")


def _pair(g: Game, key: str, unit: str = "") -> Optional[Tuple[float, float]]:
    a, b = g.teams
    va, vb = g.v(key, a), g.v(key, b)
    return None if va is None or vb is None else (va, vb)


def _line(g: Game, key: str, lab: str, unit: str = "") -> Optional[str]:
    p = _pair(g, key)
    if p is None:
        return None
    a, b = g.teams
    pc = g.pct.get(key) or {}
    extra = lambda t: f" ({fmt(pc[t], 0)}% de acerto)" if pc.get(t) is not None else ""  # noqa: E731
    cap = lab if lab[:1] in ("x",) else lab[0].upper() + lab[1:]
    return f"{cap}: {g.pt(a)} {_n(p[0], unit)}{extra(a)} × {_n(p[1], unit)}{extra(b)} {g.pt(b)}"


def _bold(g: Game, t: str) -> str:
    return f"**{g.pt(t)}**"


def _src_has_events(g: Game) -> bool:
    return bool(g.has_events)


# ------------------------------------------------------------------------------------------------- 1. métricas
METRIC_Q = re.compile(r"(qual|que) (equipe|time|lado) (teve|tev|tem|fez|deu|chutou|finalizou|acertou|cometeu)|"
                      r"(qual|que) (equipe|time|lado) \w+ (mais|menos)|quantos?|quantas?|"
                      r"\b(o|a) [\w-]+( [\w-]+)? (chutou|cruzou|errou|finalizou|acertou|cometeu) (muit|pouc|bem|mal)|"
                      r"qual (foi )?(a|o) (posse|numero|total|precisao)|"
                      r"apresente os numeros|mostre os numeros|compare (as|os) (numeros|estatistic)|"
                      r"quem (teve|fez) (mais|maior) (posse|xg|escanteios|grandes chances|toques na area)|"
                      r"quem teve mais posse|quem chutou mais|quem (venceu|ganhou) mais (duelos|bolas|disputas)|"
                      r"quem cometeu mais (faltas|impedimentos)")
CONCEPT = re.compile(r"eficien|domin|deveria|poderia|explorar|merit|desconsider|relacao|pior|neutraliz|rasga|por que|"
                     r"como |explique|considerando|controle|justo|merec")


def h_metric_compare(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    req = requested_metrics(q)
    short_multi = len(req) >= 2 and len(fq.split()) <= 12        # "posse e finalizações dos dois times"
    if not (METRIC_Q.search(fq) or short_multi) or CONCEPT.search(fq) or \
            re.search(r"\bjogador|\bquem foi o|quais jogadores|\?\s+e ", fq):
        return None
    if not req:
        return None
    a, b = g.teams
    lines, verdicts, missing = [], [], []
    for key, lab, unit, up in req:
        p = _pair(g, key)
        if p is None and key in _ALT:                        # rodada 27x: a fonte traz a versão "total"
            for k2, lab2 in _ALT[key]:
                if _pair(g, k2) is not None:
                    key, lab, p = k2, lab2, _pair(g, k2)
                    break
        if p is None and key == "offsides" and g.has_events:
            p = _offsides_from_events(g)
        if p is None and key == "aerials_won" and g.has_events:
            p = _aerials_from_events(g)
            if p is not None:
                lab = "duelos aéreos ganhos (pelos lances: o rival perdeu o duelo)"
        if p is None and key == "big_chances":
            p = _big_chance_proxy(g)
            if p is not None:
                lab = "chances claras (chutes com xG ≥ 0,30 — a fonte não marca 'grande chance')"
        if p is None:
            missing.append(lab)
            continue
        lines.append(_line(g, key, lab, unit))
        if p[0] == p[1]:
            verdicts.append(f"os dois tiveram {_n(p[0], unit)} {lab.split(' (')[0]}" if unit != "%" else
                            f"empate em {lab} ({_n(p[0], unit)})")
        else:
            best = (a if p[0] > p[1] else b) if up else (a if p[0] < p[1] else b)
            hi, lo = (max(p), min(p)) if up else (min(p), max(p))
            word = "mais" if up else "menos"
            if key == "possession_pct":
                verdicts.append(f"{_bold(g, best)} teve mais posse ({_n(hi, unit)} × {_n(lo, unit)})")
            else:
                verdicts.append(f"{_bold(g, best)} teve {word} {lab.split(' (')[0]} ({_n(hi, unit)} × {_n(lo, unit)})")
        if key == "aerials_won" and lab.startswith("duelos aéreos ganhos (pelos"):
            lines.append(f"Duelos aéreos ganhos: {g.pt(a)} {_n(p[0])} × {_n(p[1])} {g.pt(b)}")
            continue
        if key == "big_chances" and lab.startswith("chances claras"):
            lines.append(f"Chances claras (xG ≥ 0,30): {g.pt(a)} {_n(p[0])} × {_n(p[1])} {g.pt(b)}")
            continue
    if not lines and g.has_events:
        return None                                       # com lances, outra leitura calcula pelos eventos
    if not lines:
        cited = teams_in_order(g, q)
        who = (" (nem do " + " nem do ".join(g.pt(t) for t in cited) + ")") if cited else ""
        out = "Esta fonte não traz " + " nem ".join(missing) + f" para este jogo{who} — não há número para comparar."
        if re.search(r"quem (venceu|ganhou)(?! mais)|\bplacar\b|\bresultado\b", fq):   # o resultado a fonte tem
            hs, as_ = int(g.hs or 0), int(g.as_ or 0)
            won = a if hs > as_ else b if as_ > hs else None
            out += f"\n\nO resultado: {g.pt(a)} {hs} x {as_} {g.pt(b)}" + (f" — vitória do {g.pt(won)}." if won else " — empate.")
        return out
    keys = [k for k, *_ in req]
    if "shots_total" in keys and "shots_on_target" not in keys and _pair(g, "shots_on_target"):
        lines.append(_line(g, "shots_on_target", "finalizações no alvo (contexto)"))
    if re.search(r"quem (venceu|ganhou)(?! mais)|\bplacar\b|\bresultado\b", fq):
        hs, as_ = int(g.hs or 0), int(g.as_ or 0)
        won = a if hs > as_ else b if as_ > hs else None
        verdicts.append((f"{_bold(g, won)} venceu" if won else "o jogo terminou empatado") + f" ({g.pt(a)} {hs} x {as_} {g.pt(b)})")
    head = "; ".join(verdicts) + "."
    out = head[0].upper() + head[1:] + "\n\n" + "\n".join(f"- {x}" for x in lines if x)
    if missing:
        out += "\n\n_A fonte não traz: " + ", ".join(missing) + "._"
    return out


_ALT = {"crosses_accurate": [("crosses_total", "cruzamentos (tentados)")],
        "long_balls_accurate": [("long_balls_total", "bolas longas (tentadas)")],
        "tackles_won": [("tackles", "desarmes")]}


def _offsides_from_events(g: Game) -> Optional[Tuple[float, float]]:
    ev = g.events
    if not isinstance(ev, pd.DataFrame) or ev.empty or "type_name" not in ev.columns:
        return None
    off = ev["type_name"] == "Offside"
    if "pass_outcome_name" in ev.columns:
        off = off | (ev["pass_outcome_name"] == "Pass Offside")
    a, b = g.teams
    return float((off & (ev["team_name"] == a)).sum()), float((off & (ev["team_name"] == b)).sum())


def _aerials_from_events(g: Game) -> Optional[Tuple[float, float]]:
    ev = g.events
    if not isinstance(ev, pd.DataFrame) or ev.empty or "duel_type_name" not in ev.columns or "team_name" not in ev.columns:
        return None
    a, b = g.teams
    lost = ev["duel_type_name"] == "Aerial Lost"
    return float((lost & (ev["team_name"] == b)).sum()), float((lost & (ev["team_name"] == a)).sum())


def _big_chance_proxy(g: Game) -> Optional[Tuple[float, float]]:
    """Fonte sem 'grande chance' (StatsBomb) mas com xG por chute: conta chutes com xG ≥ 0,30 (sem pênaltis do
    desempate). É PROXY declarado na resposta, não o número da fonte."""
    sh = g.shots
    if not isinstance(sh, pd.DataFrame) or sh.empty or "xg" not in sh.columns or "team_name" not in sh.columns:
        return None
    d = sh.copy()
    if "minute" in d.columns:
        d = d[pd.to_numeric(d["minute"], errors="coerce").fillna(0) < 121]
    x = pd.to_numeric(d["xg"], errors="coerce")
    a, b = g.teams
    return float(((d["team_name"] == a) & (x >= .3)).sum()), float(((d["team_name"] == b) & (x >= .3)).sum())


# ------------------------------------------------------------------------------------------------- 2. participação ofensiva
PARTICIP = re.compile(r"particip\w* (mais )?(das|nas|de) (acoes|jogadas) ofensiv|participacao ofensiva|"
                      r"mais participativ\w* (no|do) ataque|acoes ofensivas|mais ofensivos|"
                      r"(jogador\w*|quem) .{0,30}(apareceu|apareceram|participou|participaram|envolvid\w*|presentes?|"
                      r"ativos?|contribuiu|contribuiram) .{0,25}(ataque|ofensiv)")
OFF_W = [("totalGoals", "gols", 3.0), ("goalAssists", "assistências", 2.5), ("totalShots", "chutes", 1.0),
         ("chances_created", "passes para finalização", 1.5), ("touches_opp_box", "toques na área", .6),
         ("dribbles_succeeded", "dribles certos", .8), ("passes_into_final_third", "passes para o terço final", .25),
         ("xg", "xG", 2.0), ("xa", "xA", 2.0)]


def h_offensive_participation(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not PARTICIP.search(fq):
        return None
    p = g.players
    if p is None or p.empty:
        return "Esta fonte não traz números por jogador neste jogo — não dá para medir participação ofensiva individual."
    cols = [(c, lab, w) for c, lab, w in OFF_W if c in p and pd.to_numeric(p[c], errors="coerce").notna().any()]
    if len(cols) < 2:
        return "A fonte traz poucos números ofensivos por jogador neste jogo — um ranking seria injusto."
    d = p.copy()
    d["_idx"] = sum(pd.to_numeric(d[c], errors="coerce").fillna(0) * w for c, _, w in cols)
    d = d[pd.to_numeric(d["minutes"], errors="coerce").fillna(0) >= 15]
    n = 3
    per_team = bool(re.search(r"suas equipes|cada (equipe|time)|de cada|dos dois times|por time", fq))
    cited = teams_in_order(g, q)
    groups = [(t, d[d["team"] == t]) for t in g.teams] if per_team else \
        ([(cited[0], d[d["team"] == cited[0]])] if len(cited) == 1 else [(None, d)])
    blocks = []
    for t, part in groups:
        top = part.sort_values(["_idx", "minutes"], ascending=[False, True]).head(n)
        rows = []
        for r in top.itertuples():
            bits = [(f"{fmt(getattr(r, c), 2)} {lab}" if c in ("xg", "xa") else _count(getattr(r, c), lab))
                    for c, lab, _ in cols if (_f(getattr(r, c, None)) or 0) > 0]
            rows.append(f"**{r.player}**" + ("" if t else f" ({g.pt(r.team)})") + f" — {', '.join(bits) or 'pouca ação'}"
                        f" · {fmt(r.minutes, 0)} min")
        title = f"**{g.pt(t)}**" if t else "**Os dois times**"
        blocks.append(title + "\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(rows, 1)))
    lead = ("Pelos números ofensivos de cada jogador (não pela nota geral), os três mais envolvidos no ataque de cada time:"
            if per_team else "Pelos números ofensivos de cada jogador (não pela nota geral), os três mais envolvidos no ataque" +
            (f" do **{g.pt(cited[0])}**:" if len(cited) == 1 else ":"))
    how = ("Índice de participação ofensiva (nosso, declarado): " +
           " + ".join(f"{lab} × {fmt(w, 2)}" for _, lab, w in cols) + ". Mínimo de 15 minutos em campo.")
    return lead + "\n\n" + "\n\n".join(blocks) + f"\n\n_{how}_"


# ------------------------------------------------------------------------------------------------- 3. posse produtiva
POSSE_VALUE = re.compile(r"(transform\w*|convert\w*|traduz\w*) (a |sua |essa )?posse( de bola)? em|"
                         r"posse.{0,40}(virou|gerou|resultou em|se traduziu em|rendeu).{0,15}(perigo|chances?|gols?|ameaca)|"
                         r"posse.{0,40}(improdutiv|produtiv|esteril|inutil|sem perigo|sem efeito|sem objetividade)")


def teams_in_order(g: Game, q: str) -> List[str]:
    """Times citados na ORDEM em que aparecem na pergunta (quem neutralizou vem antes de quem foi neutralizado)."""
    from src.intelligence.lab_ai.brain import named_teams

    nt = named_teams(g, q)
    fq = _fold(q)

    def pos(t):
        best = 10 ** 6
        for name in {t, g.pt(t)}:
            for w in [_fold(name)] + [x for x in re.split(r"[^a-z0-9]+", _fold(name)) if len(x) >= 4]:
                i = fq.find(w)
                if i >= 0:
                    best = min(best, i)
        return best
    return sorted(nt, key=pos)


def _named_or(g: Game, q: str, default: str) -> str:
    nt = teams_in_order(g, q)
    return nt[0] if nt else default


PLURAL = {"gols": "gol", "assistências": "assistência", "chutes": "chute", "passes para finalização": "passe para finalização",
          "toques na área": "toque na área", "dribles certos": "drible certo", "passes para o terço final": "passe para o terço final"}


def _count(v, lab: str) -> str:
    n = _f(v) or 0
    return f"{fmt(n, 0)} {PLURAL.get(lab, lab) if n == 1 else lab}"


def h_possession_value(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not POSSE_VALUE.search(fq) or not g.has("possession_pct") or re.search(r"\b(poderia|deveria|pode|como)\b", fq):
        return None
    t = _named_or(g, q, team)
    o = g.other(t)
    pos = g.v("possession_pct", t)
    rows, share = [f"Posse: {g.pt(t)} {_n(pos, '%')} × {_n(g.v('possession_pct', o), '%')} {g.pt(o)}"], {}
    if g.has("passes_opp_half") and g.has("passes_own_half"):
        att, own = g.v("passes_opp_half", t), g.v("passes_own_half", t)
        rows.append(f"Território: {fmt(att, 0)} passes no campo de ataque ({100 * att / max(1, att + own):.0f}% dos passes do "
                    f"{g.pt(t)}) × {fmt(g.v('passes_opp_half', o), 0)} do {g.pt(o)}")
    for key, lab in (("touches_opp_box", "Toques na área rival"), ("shots_total", "Finalizações"),
                     ("shots_on_target", "No alvo"), ("big_chances", "Grandes chances"), ("xg", "xG")):
        if g.has(key):
            vt, vo = g.v(key, t), g.v(key, o)
            share[key] = vt / (vt + vo) if (vt + vo) else None
            rows.append(f"{lab}: {g.pt(t)} {_n(vt)} × {_n(vo)} {g.pt(o)}")
    danger = [s for k, s in share.items() if k in ("touches_opp_box", "shots_total", "big_chances", "xg") and s is not None]
    dshare = sum(danger) / len(danger) if danger else None
    if dshare is None or pos is None:
        verdict = f"{g.pt(t)}: a fonte não traz números de perigo suficientes para julgar a posse."
    elif dshare >= pos / 100 + .05:
        verdict = (f"**{g.pt(t)}** transformou a posse em perigo: com {_n(pos, '%')} da bola, ficou com "
                   f"{100 * dshare:.0f}% do perigo (média de área, chutes e chances).")
    elif dshare <= pos / 100 - .05:
        verdict = (f"**{g.pt(t)}** teve posse improdutiva: com {_n(pos, '%')} da bola, ficou com só {100 * dshare:.0f}% do "
                   f"perigo (média de área, chutes e chances).")
    else:
        verdict = (f"**{g.pt(t)}** produziu perigo na proporção da posse ({_n(pos, '%')} da bola, {100 * dshare:.0f}% do "
                   "perigo) — nem desperdício nem eficiência fora do normal.")
    read = []
    if g.has("passes_opp_half") and g.has("touches_opp_box"):
        att_pct = 100 * g.v("passes_opp_half", t) / max(1, g.v("passes_opp_half", t) + (g.v("passes_own_half", t) or 0)) \
            if g.has("passes_own_half") else 0
        if att_pct >= 50 and share.get("touches_opp_box", 1) < .4:
            read.append(f"Chegou ao campo de ataque ({att_pct:.0f}% dos passes lá), mas não à área: a posse parou na "
                        "intermediária — o funil travou entre o campo de ataque e a área.")
    if g.has("big_chances") and (g.v("big_chances", t) or 0) == 0:
        read.append("Nenhuma grande chance: os chutes que houve foram de baixa qualidade ou de longe.")
    return verdict + "\n\n" + "\n".join(f"- {r}" for r in rows) + ("\n\n" + "\n".join(f"- {r}" for r in read) if read else "")


# ------------------------------------------------------------------------------------------------- 4. construção neutralizada
NEUTRAL = re.compile(r"(neutralizou|anulou|impediu|bloqueou|travou|segurou|parou|conteve|"
                     r"conseguiu (neutralizar|anular|impedir|bloquear|travar|segurar|parar|conter)|"
                     r"forma .{0,20}(neutraliz|anul|impedi|bloque|trav|segur|parar|conte)\w*) .{0,60}"
                     r"(constru|saida|ataque|criacao|jogadas|chegar|ofensiv)")


def h_neutralized_build(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not NEUTRAL.search(fq) or re.search(r"\bjogador|\bo (meia|atacante|camisa)|deveria|poderia|enfrentasse", fq):
        return None
    nt = teams_in_order(g, q)
    if len(nt) >= 2:
        defender, victim = nt[0], nt[1]
    elif nt:
        defender, victim = nt[0], g.other(nt[0])
    else:
        victim = team
        defender = g.other(team)
    funnel = []
    if g.has("passes_accurate"):
        funnel.append(f"Circulação: {fmt(g.v('passes_accurate', victim), 0)} passes certos"
                      + (f" ({fmt(g.v('pass_accuracy_pct', victim), 0)}%)" if g.has("pass_accuracy_pct") else ""))
    if g.has("passes_opp_half") and g.has("passes_own_half"):
        att, own = g.v("passes_opp_half", victim), g.v("passes_own_half", victim)
        funnel.append(f"Campo de ataque: {fmt(att, 0)} passes ({100 * att / max(1, att + own):.0f}% dos passes)")
    if g.has("touches_opp_box"):
        funnel.append(f"Área: {fmt(g.v('touches_opp_box', victim), 0)} toques na área rival (o {g.pt(defender)} teve "
                      f"{fmt(g.v('touches_opp_box', defender), 0)})")
    if g.has("shots_total"):
        on = f", {fmt(g.v('shots_on_target', victim), 0)} no alvo" if g.has("shots_on_target") else ""
        funnel.append(f"Chute: {fmt(g.v('shots_total', victim), 0)} finalizações{on}")
    if g.has("big_chances"):
        funnel.append(f"Chance clara: {fmt(g.v('big_chances', victim), 0)} grandes chances")
    if not funnel:
        return None
    defense = [x for x in (_line(g, "tackles_won", "desarmes"), _line(g, "interceptions", "interceptações"),
                           _line(g, "aerials_won", "duelos aéreos ganhos"), _line(g, "clearances", "cortes")) if x]
    read = []
    if g.has("passes_opp_half") and g.has("touches_opp_box"):
        att = g.v("passes_opp_half", victim)
        if att >= g.v("passes_opp_half", defender) * .85 and g.v("touches_opp_box", victim) < g.v("touches_opp_box", defender) * .6:
            read.append(f"O {g.pt(victim)} chegou ao campo de ataque quase tanto quanto o {g.pt(defender)}, mas entrou muito "
                        f"menos na área: o {g.pt(defender)} protegeu a entrada da área, não necessariamente a saída de bola.")
    if g.has("long_balls_accurate") and g.has("aerials_won") and g.v("aerials_won", defender) >= g.v("aerials_won", victim):
        read.append(f"O jogo direto do {g.pt(victim)} ({fmt(g.v('long_balls_accurate', victim), 0)} bolas longas certas) "
                    f"esbarrou no alto: o {g.pt(defender)} ganhou mais duelos aéreos "
                    f"({fmt(g.v('aerials_won', defender), 0)} × {fmt(g.v('aerials_won', victim), 0)}).")
    if g.has("big_chances") and (g.v("big_chances", victim) or 0) == 0:
        read.append(f"O resultado prático: nenhuma grande chance do {g.pt(victim)} no jogo.")
    limit = ("Não dá para dizer COMO o " + g.pt(defender) + " fez isso (pressão alta, bloco baixo, encaixes individuais): "
             "esta fonte não registra a sequência das jogadas nem onde cada ação aconteceu." if not _src_has_events(g) else
             "Os lances permitem ver onde as jogadas morreram: pergunte “onde o " + g.pt(victim) + " perdeu mais bolas?”.")
    head = (f"O {g.pt(defender)} travou o {g.pt(victim)} na entrada da área — o funil do {g.pt(victim)} afunila de "
            f"passes para quase nada de perigo:")
    out = head + "\n\n" + "\n".join(f"- {x}" for x in funnel)
    if defense:
        out += "\n\n**Números defensivos:**\n" + "\n".join(f"- {x}" for x in defense)
    if read:
        out += "\n\n**Leitura:**\n" + "\n".join(f"- {x}" for x in read)
    out += f"\n\n**Limite:** {limit}"
    out += ("\n\n**Recomendação para furar esse bloqueio (não medida neste jogo):** atacar a área com mais gente (segundo "
            "atacante ou meia chegando), trocar a bola longa por passe entre linhas e cruzamento rasteiro, e buscar a "
            "linha de fundo para o passe para trás — formas de transformar campo de ataque em toque na área.")
    return out


# ------------------------------------------------------------------------------------------------- 5. transição defensiva
DEF_TRANS = re.compile(r"transic\w* defensiv|depois de perder a bola|ao perder a bola|perda da bola|reacao a perda|"
                       r"contra-?ataques? (sofrid|cedid)|exposto (ao|aos) contra")


def h_defensive_transition(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not DEF_TRANS.search(_fold(q)):
        return None
    t = _named_or(g, q, team)
    o = g.other(t)
    if _src_has_events(g):
        from src.intelligence.lab_ai import themes as TH

        return TH.h_transition(g, q, t, memory)
    rows = [x for x in (_line(g, "shots_total", "finalizações"), _line(g, "big_chances", "grandes chances"),
                        _line(g, "shots_on_target", "finalizações no alvo")) if x]
    goals = [e for e in g.timeline if e.get("type") == "Goal" and e.get("team") == o]
    s = g.shots
    fast = 0
    if s is not None and not s.empty and "situation" in s:
        fast = int(((s["team_name"] == o) & s["situation"].astype(str).str.contains("FastBreak", case=False)).sum())
    facts = [f"O {g.pt(o)} criou {fmt(g.v('big_chances', o), 0)} grandes chances e marcou {len(goals)} gol(s)"
             + (f" ({', '.join(str(int(e['minute'])) + chr(39) for e in goals)})" if goals else "") + "."] \
        if g.has("big_chances") else []
    if fast:
        facts.append(f"{fast} finalização(ões) do {g.pt(o)} vieram de contra-ataque (classificação do mapa de chutes).")
    out = (f"Esta fonte não traz a sequência dos lances, então não separa contra-ataque de ataque organizado: o que dá "
           f"para afirmar sobre a transição defensiva do **{g.pt(t)}** são os totais do que ele cedeu.")
    if rows or facts:
        out += "\n\n**O que os números mostram:**\n" + "\n".join(f"- {x}" for x in facts + rows)
    out += ("\n\n**Como corrigir (recomendação — não dá para provar com estes dados):**\n"
            "- Segurança atrás da bola quando ataca: um volante fixo e um lateral de cada vez subindo.\n"
            "- Reação de 5 segundos na perda: quem perde e os dois mais próximos pressionam; os outros fecham o meio.\n"
            "- Falta tática cedo quando a contrapressão falhar no campo do rival.\n"
            "- Linha de trás recuando junto quando o portador está livre, em vez de ficar alta e exposta.")
    out += ("\n\n**Para confirmar no vídeo:** onde o " + g.pt(t) + " perdeu as bolas que viraram chance do rival e "
            "quantos jogadores estavam atrás da linha da bola nesses lances.")
    return out


# ------------------------------------------------------------------------------------------------- 6. plano do intervalo
HALFTIME = re.compile(r"(duas|2|tres|3) (substituic|trocas?)|substituicoes? e (uma )?(mudanca|ajuste)|"
                      r"mudanca tatica no intervalo|no intervalo,? o que (voce )?faria|o que faria (no|para o) intervalo")
FWD = ("ST", "CF", "LW", "RW", "AM", "SS")
SECTOR = {"GK": "gol", "CB": "zaga", "LB": "lateral", "RB": "lateral", "LWB": "lateral", "RWB": "lateral",
          "DM": "meio", "CM": "meio", "LM": "meio", "RM": "meio", "AM": "ataque", "LW": "ataque", "RW": "ataque",
          "ST": "ataque", "CF": "ataque"}


SB_POS = {"goalkeeper": "GK", "center back": "CB", "centre back": "CB", "left back": "LB", "right back": "RB",
          "wing back": "LWB", "defensive midfield": "DM", "center midfield": "CM", "centre midfield": "CM",
          "attacking midfield": "AM", "left midfield": "LM", "right midfield": "RM", "left wing": "LW", "right wing": "RW",
          "center forward": "ST", "centre forward": "ST", "striker": "ST", "secondary striker": "ST"}


def _sb_pos(name: str) -> str:
    n = str(name or "").lower()
    for k, v in SB_POS.items():
        if k in n:
            return v
    return ""


def _lineups_from_events(g: Game) -> pd.DataFrame:
    """Lances (StatsBomb): titular = jogou e não entrou por substituição; banco conhecido = quem entrou depois."""
    ev = g.events
    if "player_name" not in ev or "team_name" not in ev:
        return pd.DataFrame()
    entered = {e.get("player") for e in g.timeline if e.get("type") == "Substitution"}
    rows = []
    for (team, pl), part in ev.dropna(subset=["player_name"]).groupby(["team_name", "player_name"]):
        pos = part["position_name"].dropna().mode() if "position_name" in part else pd.Series(dtype=str)
        rows.append({"team_name": team, "player_name": pl, "position": _sb_pos(pos.iloc[0] if len(pos) else ""),
                     "is_starter": 0 if pl in entered else 1, "formation": None})
    return pd.DataFrame(rows)


def _score_at(g: Game, minute: float) -> Dict[str, int]:
    sc = {t: 0 for t in g.teams}
    for e in g.timeline:
        if e.get("type") == "Goal" and (_f(e.get("minute")) or 99) <= minute and e.get("team") in sc:
            sc[e["team"]] += 1
    return sc


def h_halftime_plan(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not HALFTIME.search(_fold(q)):
        return None
    lu = g.lineups
    if (lu is None or lu.empty) and g.events is not None and not g.events.empty:
        lu = _lineups_from_events(g)
    if lu is None or lu.empty:
        return "Esta fonte não traz a escalação nem o banco deste jogo — não dá para sugerir trocas com quem estava disponível."
    from src.intelligence.lab_ai.brain import named_teams

    nt = named_teams(g, q)
    ht = _score_at(g, 45)
    if nt:
        t = nt[0]
    else:
        losing = [x for x in g.teams if ht[x] < ht[g.other(x)]]
        t = losing[0] if losing else (g.teams[0] if g.winner is None else g.other(g.winner))
    o = g.other(t)
    early = {e.get("player") for e in g.timeline if e.get("type") == "Substitution" and (_f(e.get("minute")) or 99) <= 45}
    mine = lu[lu["team_name"] == t]
    bench = mine[(pd.to_numeric(mine["is_starter"], errors="coerce").fillna(0) == 0)
                 & (mine["position"].astype(str) != "GK") & (~mine["player_name"].isin(early))]
    starters = mine[pd.to_numeric(mine["is_starter"], errors="coerce").fillna(0) == 1]
    rating = {}
    if g.players is not None and not g.players.empty:
        rating = dict(zip(g.players["player"], pd.to_numeric(g.players["rating"], errors="coerce")))
    need_box = g.has("touches_opp_box") and g.v("touches_opp_box", t) < g.v("touches_opp_box", o) * .7
    need_chance = g.has("big_chances") and (g.v("big_chances", t) or 0) <= 1
    def _scout_pos(name: str) -> str:
        try:                                           # posição do cadastro do Scout quando a escalação diz só "SUB"
            from src.data_lake.ids import player_core
            from src.scout.snapshot import find_player

            row = find_player(player_core(name), club=t) or {}
            p0 = str(row.get("posicao") or "").upper()
            return p0 if p0 in SECTOR else ""
        except Exception:                               # noqa: BLE001
            return ""

    if not bench.empty:
        bench = bench.assign(position=[p0 if str(p0) in SECTOR else (_scout_pos(n) or p0)
                                       for n, p0 in zip(bench["player_name"], bench["position"])])
    chasing = ht[t] < ht[o] or (g.goals(t) is not None and g.goals(o) is not None and g.goals(t) < g.goals(o))
    pri = {"ST": 0, "CF": 0, "LW": 1, "RW": 1, "AM": 1, "LM": 1, "RM": 1, "CM": 2, "DM": 2, "LB": 3, "RB": 3,
           "LWB": 3, "RWB": 3, "CB": 9}
    bench = bench.assign(_o=bench["position"].astype(str).map(lambda x: pri.get(x, 2.5)))
    if chasing:                                        # perdendo: zagueiro não entra para buscar o resultado
        bench = bench[bench["_o"] < 9]
    bench = bench.sort_values("_o")
    subs: List[str] = []
    used_out: set = set()

    def out_of(positions):
        c = starters[starters["position"].astype(str).isin(positions) & ~starters["player_name"].isin(used_out)]
        if c.empty:
            return None
        return min(c["player_name"], key=lambda n: rating.get(n, 9) if pd.notna(rating.get(n, 9)) else 9)

    box_txt = (f"o {g.pt(t)} teve {fmt(g.v('touches_opp_box', t), 0)} toques na área contra "
               f"{fmt(g.v('touches_opp_box', o), 0)}" if g.has("touches_opp_box") else "")
    for _, r in bench.iterrows():
        if len(subs) >= 2:
            break
        pos = str(r["position"])
        if pos in ("ST", "CF"):
            leaving = out_of(["DM", "CM"]) or out_of(["LM", "RM", "AM"])
            why = "para ter dois atacantes ocupando a área" + (f": {box_txt}" if box_txt else "")
        elif pos in ("LW", "RW", "LM", "RM"):
            leaving = out_of(["LW", "RW", "LM", "RM"]) or out_of(["CM", "DM"])
            why = ("para atacar a profundidade pelo lado e levar a bola até a linha de fundo"
                   + (f" — o {g.pt(t)} chegou ao campo de ataque ({fmt(g.v('passes_opp_half', t), 0)} passes), mas pouco à área"
                      if g.has("passes_opp_half") else ""))
        elif pos == "AM":
            leaving = out_of(["DM", "CM"]) or out_of(["AM"])
            why = "para ter um meia chegando à área por trás do centroavante e aumentar as finalizações de dentro"
        elif pos in ("CM", "DM"):
            leaving = out_of(["CM", "DM"])
            why = "para recuperar a bola mais à frente e acelerar a saída, sem perder o equilíbrio do meio"
        elif pos in ("LB", "RB", "LWB", "RWB"):
            leaving = out_of(["LB", "RB", "LWB", "RWB"])
            why = "para ter um lateral que apoie por fora e libere o ponta para atacar por dentro, perto da área"
        elif pos == "CB":
            leaving = out_of(["CB"])
            why = "para refazer a saída de bola com um zagueiro descansado"
        else:
            leaving = out_of(["DM", "CM", "LM", "RM", "AM"])
            why = ("para renovar o meio-campo — a fonte não informa a posição deste reserva; confira no banco"
                   + (f" ({box_txt})" if box_txt else ""))
        if not leaving:
            continue
        used_out.add(leaving)
        lpos = str(starters.loc[starters["player_name"] == leaving, "position"].iloc[0])
        subs.append(f"Sai **{leaving}** ({lpos or 'posição não informada'}, nota {fmt(rating.get(leaving), 1)}) → entra "
                    f"**{r['player_name']}** ({pos or 'posição não informada'}) — {why}.")
    if not subs:
        return f"O banco do {g.pt(t)} registrado pela fonte não tem jogadores de linha disponíveis no intervalo."
    fm = next((str(x) for x in mine.get("formation", pd.Series(dtype=str)).dropna() if str(x)), None)
    change = (f"**Mudança tática:** sair do {fm or 'desenho inicial'} para um 4-4-2 com dois atacantes — mais gente na área "
              f"para converter campo de ataque em chance; os pontas fecham por dentro e os laterais dão a largura."
              if chasing or need_box or need_chance else
              "**Mudança tática:** manter o desenho e subir a marcação em 10 metros na saída do rival, com o meia "
              "pressionando o volante deles.")
    head = (f"No intervalo, com o {g.pt(t)} {ht[t]} x {ht[o]}, eu faria isto (recomendação — a fonte não traz números "
            f"separados por tempo, então as notas são do jogo inteiro):")
    return head + "\n\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(subs, 1)) + "\n\n" + change + \
        f"\n\n_Banco disponível usado: {', '.join(bench['player_name'].head(6))}._"


# ------------------------------------------------------------------------------------------------- 7. espaços e criação
SPACES = re.compile(r"ocup\w*( \w+){0,2} (os |dos |de |o )?espacos?|ocupacao (dos|de) espacos|"
                    r"eficien\w* .{0,30}espacos")


def h_space_and_creation(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not SPACES.search(_fold(q)):
        return None
    a, b = g.teams
    occ = [x for x in (_line(g, "passes_opp_half", "passes no campo de ataque"),
                       _line(g, "touches_opp_box", "toques na área rival"), _line(g, "possession_pct", "posse", "%")) if x]
    cre = [x for x in (_line(g, "shots_total", "finalizações"), _line(g, "shots_on_target", "finalizações no alvo"),
                       _line(g, "big_chances", "grandes chances"), _line(g, "xg", "xG")) if x]
    eff = []
    for t in g.teams:
        if g.has("touches_opp_box") and g.has("shots_total") and g.v("touches_opp_box", t):
            eff.append(f"{g.pt(t)}: {fmt(g.v('shots_total', t) / g.v('touches_opp_box', t), 2)} finalização por toque na área"
                       + (f", {fmt(g.v('big_chances', t), 0)} grandes chances" if g.has("big_chances") else ""))
    score = {t: 0.0 for t in g.teams}
    for key, w in (("touches_opp_box", 1), ("big_chances", 1.5), ("shots_total", 1), ("xg", 1.5)):
        if g.has(key):
            hi = a if g.v(key, a) > g.v(key, b) else b if g.v(key, b) > g.v(key, a) else None
            if hi:
                score[hi] += w
    best = max(score, key=score.get)
    space_note = ("Ocupação dos espaços pelas coordenadas dos lances: pergunte por corredores ou zonas." if _src_has_events(g)
                  else "Esta fonte não tem coordenadas: a ocupação dos espaços aqui é aproximada por território (passes no "
                       "campo de ataque) e presença na área (toques) — não dá para apontar corredor ou entrelinhas.")
    out = (f"**{g.pt(best)}** foi mais eficiente: ocupou melhor a área e criou mais e melhores oportunidades.\n\n"
           "**Ocupação (aproximada):**\n" + "\n".join(f"- {x}" for x in occ) +
           "\n\n**Criação:**\n" + "\n".join(f"- {x}" for x in cre))
    if eff:
        out += "\n\n**Eficiência:**\n" + "\n".join(f"- {x}" for x in eff)
    return out + f"\n\n_{space_note}_"


# ------------------------------------------------------------------------------------------------- 8. plano de jogo
GAME_PLAN = re.compile(r"plano de jogo (alternativo|para)|plano alternativo|desenvolva um plano|monte um plano|"
                       r"como (o \w+ )?(deveria|deve) jogar contra")


def h_game_plan(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not GAME_PLAN.search(_fold(q)):
        return None
    t = _named_or(g, q, team)
    o = g.other(t)
    v = lambda k, x: g.v(k, x)  # noqa: E731
    phases = []
    # saída de bola
    ev = []
    if g.has("long_balls_accurate"):
        ev.append(f"{fmt(v('long_balls_accurate', t), 0)} bolas longas certas")
    if g.has("aerials_won"):
        ev.append(f"duelos aéreos {fmt(v('aerials_won', t), 0)} × {fmt(v('aerials_won', o), 0)}")
    won_air = g.has("aerials_won") and v("aerials_won", t) > v("aerials_won", o)
    phases.append(("Saída de bola", "; ".join(ev) or "sem números de saída nesta fonte",
                   ("manter a bola longa como arma, porque o duelo aéreo foi vencido, mas com dois jogadores perto do pivô "
                    "para ganhar a segunda bola; a saída curta pelo volante fica para quando o rival não pressionar."
                    if won_air else
                    "sair curto com o volante entre os zagueiros e laterais por dentro; a bola longa só como opção para "
                    "atacar as costas, porque o duelo aéreo não foi vencido." if g.has("aerials_won") else
                    "sair curto com o volante entre os zagueiros; a bola longa como alternativa quando houver pressão.")))
    ev = []
    if g.has("passes_opp_half"):
        ev.append(f"{fmt(v('passes_opp_half', t), 0)} passes no campo de ataque")
    if g.has("pass_accuracy_pct"):
        ev.append(f"{fmt(v('pass_accuracy_pct', t), 0)}% de acerto")
    phases.append(("Progressão", "; ".join(ev) or "—",
                   "progredir por dentro com o meia recebendo entre linhas e um ponta fixo aberto para alargar o bloco; "
                   "o objetivo é chegar de frente para a área, não só ao campo de ataque."))
    ev = []
    if g.has("touches_opp_box"):
        ev.append(f"{fmt(v('touches_opp_box', t), 0)} toques na área × {fmt(v('touches_opp_box', o), 0)}")
    if g.has("big_chances"):
        ev.append(f"{fmt(v('big_chances', t), 0)} grandes chances")
    phases.append(("Ocupação dos últimos terços", "; ".join(ev) or "—",
                   "atacar a área com três jogadores (centroavante, ponta do lado oposto e meia chegando), cruzamento "
                   "rasteiro para trás em vez do alto, e um jogador na meia-lua para o rebote."))
    ev = []
    if g.has("big_chances"):
        ev.append(f"o {g.pt(o)} criou {fmt(v('big_chances', o), 0)} grandes chances")
    phases.append(("Pressão pós-perda", "; ".join(ev) or "—",
                   "reação de 5 segundos de quem perde e dos dois mais próximos; se não recuperar, falta tática ou "
                   "recomposição rápida com o volante fixo à frente da zaga."))
    ev = []
    if g.has("touches_opp_box"):
        ev.append(f"o {g.pt(o)} tocou {fmt(v('touches_opp_box', o), 0)} vezes na área")
    if g.has("shots_on_target"):
        ev.append(f"{fmt(v('shots_on_target', o), 0)} finalizações no alvo cedidas")
    phases.append(("Organização defensiva", "; ".join(ev) or "—",
                   "bloco médio compacto (no máximo 30 metros entre a zaga e o ataque), laterais que não sobem juntos e "
                   "prioridade a fechar a entrada da área, onde o rival fez o estrago."))
    out = (f"Plano alternativo para o **{g.pt(t)}** enfrentar o **{g.pt(o)}** — cada fase com a evidência deste jogo e a "
           f"recomendação (recomendação = proposta tática, não comportamento medido):\n\n")
    out += "\n\n".join(f"**{i}. {name}**\n- Evidência: {e}\n- Recomendação: {r}" for i, (name, e, r) in enumerate(phases, 1))
    out += ("\n\n**Como saber se funcionou:** subir os toques na área e as grandes chances do " + g.pt(t) +
            " e reduzir os do rival no próximo confronto.")
    return out


# ------------------------------------------------------------------------------------------------- 10. análise completa
FULL = re.compile(r"analise completa|separando fatos|fatos comprovados|fatos,? interpreta|relatorio completo")


def h_full_report(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not FULL.search(_fold(q)):
        return None
    a, b = g.teams
    facts = [f"Placar: {g.score()}."]
    goals = [e for e in g.timeline if e.get("type") == "Goal"]
    if goals:
        facts.append("Gols: " + "; ".join(f"{int(_f(e['minute']) or 0)}' {e.get('player') or 'autor não informado'} "
                                           f"({g.pt(e['team'])})" for e in goals) + ".")
    for key, lab, unit in (("possession_pct", "posse", "%"), ("shots_total", "finalizações", ""),
                           ("shots_on_target", "finalizações no alvo", ""), ("big_chances", "grandes chances", ""),
                           ("touches_opp_box", "toques na área rival", ""), ("passes_accurate", "passes certos", ""),
                           ("xg", "xG", "")):
        ln = _line(g, key, lab, unit)
        if ln:
            facts.append(ln + ".")
    interp = []
    for fn in (h_possession_value,):
        md = fn(g, f"o {g.pt(a)} transformou a posse em perigo?", a, None)
        if md:
            interp.append(md.split("\n\n")[0])
    if g.has("touches_opp_box") and g.has("passes_opp_half"):
        for t in g.teams:
            o = g.other(t)
            if g.v("passes_opp_half", t) >= g.v("passes_opp_half", o) * .85 and g.v("touches_opp_box", t) < g.v("touches_opp_box", o) * .6:
                interp.append(f"O {g.pt(t)} chegou ao campo de ataque quase tanto quanto o {g.pt(o)}, mas entrou muito menos "
                              "na área: o problema não foi ter a bola, foi transformá-la em presença perto do gol.")
    if g.winner and g.has("big_chances"):
        w = g.winner
        interp.append(f"O resultado é coerente com as chances: o {g.pt(w)} teve {fmt(g.v('big_chances', w), 0)} grandes chances "
                      f"contra {fmt(g.v('big_chances', g.other(w)), 0)}.")
    hyp = ["Se o vencedor protegeu a área de propósito (bloco baixo) ou só ficou com a bola por estar na frente — o placar "
           "muda o comportamento, e a fonte não separa por período.",
           "Se a falta de presença na área do perdedor foi escolha (pouca gente atacando a área) ou bloqueio do rival — exige "
           "vídeo."]
    if not _src_has_events(g):
        hyp.append("Onde as bolas foram perdidas e quem errou antes de cada gol — sem lances, só o vídeo responde.")
    limits = ("Esta fonte traz totais da partida (sem coordenadas): não mede corredores, entrelinhas, altura do bloco, "
              "gatilhos de pressão nem dados físicos." if not _src_has_events(g) else
              "Os lances têm coordenadas, mas não há tracking: posição sem bola e dados físicos não são medidos.")
    return ("Análise do jogo em quatro camadas — do que é certo ao que precisa de vídeo:\n\n"
            "**1. Fatos comprovados (números da fonte)**\n" + "\n".join(f"- {x}" for x in facts) +
            "\n\n**2. Interpretações táticas (leitura desses números)**\n" + "\n".join(f"- {x}" for x in interp) +
            "\n\n**3. Hipóteses (precisam de vídeo ou de mais dados)**\n" + "\n".join(f"- {x}" for x in hyp) +
            f"\n\n**4. O que a fonte não permite concluir**\n- {limits}")


# ------------------------------------------------------------------------------------------------- mérito e ponto forte
MERIT = re.compile(r"\bmerec\w*|\bmereceu\b|resultado (foi )?justo|placar (foi )?justo|vitoria justa|justa a vitoria|"
                   r"contradi\w*.{0,40}(placar|resultado|numeros|estatistic)|(placar|resultado).{0,40}contradi|"
                   r"resultado (foi )?coerente|placar (foi )?coerente|azar\w*|sortud\w*|\bsorte\b|injust\w*")
# (chave, rótulo, peso) — o que decide jogo pesa mais que território
_CHANCE_DIMS = [("xg", "xG", 3.0), ("big_chances", "grandes chances", 3.0), ("shots_on_target", "finalizações no alvo", 2.0),
                ("shots_total", "finalizações", 1.0), ("touches_opp_box", "toques na área rival", 1.0),
                ("possession_pct", "posse de bola", .5)]


def h_merit(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'O X mereceu?' / 'o placar foi justo?' — compara o placar com as dimensões que decidem jogo, com peso."""
    fq = _fold(q)
    if not MERIT.search(fq) or len(g.teams) != 2:
        return None
    a, b = g.teams
    lines, pa, pb, tot = [], 0.0, 0.0, 0.0
    for key, lab, w in _CHANCE_DIMS:
        p = _pair(g, key)
        if p is None:
            continue
        unit = "%" if key == "possession_pct" else ""
        lines.append(f"{lab[0].upper() + lab[1:]}: {g.pt(a)} {_n(p[0], unit)} × {_n(p[1], unit)} {g.pt(b)}")
        tot += w
        if p[0] > p[1]:
            pa += w
        elif p[1] > p[0]:
            pb += w
    if tot < 3:
        return None
    hs, as_ = int(g.hs or 0), int(g.as_ or 0)
    won = a if hs > as_ else b if as_ > hs else None
    best = a if pa > pb * 1.25 else b if pb > pa * 1.25 else None
    cited = teams_in_order(g, q)
    t = cited[0] if cited else (won or a)
    other = b if t == a else a
    sc = f"{g.pt(a)} {hs} x {as_} {g.pt(b)}"
    if best is None:
        head = (f"Pelos números, o jogo foi **equilibrado** nas chances ({sc}) — nenhum lado foi claramente superior no que "
                f"decide jogo, então o resultado ficou dentro do que os números permitiam.")
    elif won == best:
        head = (f"**Sim, o resultado foi coerente**: {_bold(g, best)} venceu ({sc}) e também foi melhor no que decide jogo "
                f"(chances, finalizações no alvo, presença na área).")
        if t != best:
            head = (f"**Não** — {_bold(g, t)} não fez o suficiente para outro resultado: {_bold(g, best)} venceu ({sc}) e "
                    f"foi melhor no que decide jogo.")
    elif won is None:
        head = (f"O empate ({sc}) **foi pouco para {g.pt(best)}**: {_bold(g, best)} foi melhor nas chances e merecia mais.")
    else:
        head = (f"**O placar ({sc}) não traduz os números**: {_bold(g, best)} foi melhor no que decide jogo, mas "
                f"{g.pt(won)} foi mais eficiente.")
    try:
        from src.intelligence.lab_ai.reasoning import shootout_summary

        so = shootout_summary(g)
    except Exception:                                       # noqa: BLE001
        so = None
    if so and won is None and so.get("winner"):
        head += (f" Nos pênaltis, {_bold(g, so['winner'])} venceu {so.get('w')} x {so.get('l')} — disputa de pênaltis não "
                 f"mede quem jogou melhor.")
    md = head + "\n\n**Os números:**\n" + "\n".join(f"- {x}" for x in lines)
    md += ("\n\n**Leitura:**\n- Pesei mais o que decide jogo (xG, grandes chances, no alvo) do que território (posse). "
           "Merecimento aqui é leitura dos números, não opinião sobre arbitragem ou sorte de cada lance.")
    return md


STRENGTH = re.compile(r"ponto(s)? forte|o que (o |a )?\w+ fez de melhor|melhor coisa (do|da|que)|qualidade (do|da) |"
                      r"(maior|principal) virtude|virtudes? (do|da)|ponto (alto|positivo)|fez de bom")
_GOOD = [("big_chances", "grandes chances"), ("shots_on_target", "finalizações no alvo"), ("xg", "xG"),
         ("touches_opp_box", "toques na área rival"), ("shots_total", "finalizações"),
         ("possession_pct", "posse de bola"), ("passes_accurate", "passes certos"), ("aerials_won", "duelos aéreos ganhos"),
         ("long_balls_accurate", "bolas longas certas"), ("tackles_won", "desarmes"), ("interceptions", "interceptações"),
         ("corners", "escanteios"), ("dribbles_completed", "dribles certos")]


def h_strength(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not STRENGTH.search(fq) or re.search(r"fraco|fraquez|defeito|pior", fq) or len(g.teams) != 2:
        return None
    cited = teams_in_order(g, q)
    t = cited[0] if cited else team
    if t not in g.teams:
        return None
    o = g.teams[1] if t == g.teams[0] else g.teams[0]
    rows = []
    for key, lab in _GOOD:
        vt, vo = g.v(key, t), g.v(key, o)
        if vt is None or vo is None or vt <= vo:
            continue
        rel = (vt - vo) / max(abs(vo), 1.0)
        unit = "%" if key == "possession_pct" else ""
        rows.append((rel, f"{lab[0].upper() + lab[1:]}: {g.pt(t)} {_n(vt, unit)} × {_n(vo, unit)} {g.pt(o)}", key))
    if not rows:
        return (f"Pelos números de equipe, {_bold(g, t)} não ficou à frente do {g.pt(o)} em nenhum indicador de ataque ou "
                f"defesa que a fonte traz — o jogo não mostra um ponto forte claro dele.")
    rows.sort(key=lambda x: -x[0])
    top = rows[:3]
    md = f"O ponto forte do **{g.pt(t)}** foi **{top[0][1].split(':')[0].lower()}** — onde mais superou o rival."
    md += "\n\n**Os números:**\n" + "\n".join(f"- {x[1]}" for x in top)
    pl = g.players
    if isinstance(pl, pd.DataFrame) and not pl.empty and "rating" in pl.columns and "team" in pl.columns:
        sub = pl[(pl["team"] == t) & pl["rating"].notna()].sort_values("rating", ascending=False)
        if not sub.empty:
            r0 = sub.iloc[0]
            md += f"\n- Destaque individual: {r0['player']} (nota {fmt(r0['rating'], 1)})"
    keys = {x[2] for x in top}
    tip = ("chegou com qualidade à área — o que mais decide jogo" if keys & {"big_chances", "shots_on_target", "xg",
                                                                              "touches_opp_box"}
           else "controlou a bola e o território" if keys & {"possession_pct", "passes_accurate"}
           else "ganhou as disputas" if keys & {"aerials_won", "tackles_won", "interceptions"} else "teve mais volume")
    md += f"\n\n**Leitura:**\n- {g.pt(t)} {tip}."
    return md


SCORE_Q = re.compile(r"^(qual|quanto) (foi |ficou |e )?(o )?(placar|resultado)( final| do jogo)?\??$|^como (terminou|acabou) "
                     r"(o jogo|a partida)\??$|^quanto (foi|ficou) o jogo\??$")


def h_score(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not SCORE_Q.search(_fold(q).strip()) or len(g.teams) != 2:
        return None
    a, b = g.teams
    hs, as_ = int(g.hs or 0), int(g.as_ or 0)
    won = a if hs > as_ else b if as_ > hs else None
    md = f"**{g.pt(a)} {hs} x {as_} {g.pt(b)}**" + (f" — vitória do {g.pt(won)}." if won else " — empate.")
    try:
        from src.intelligence.lab_ai.reasoning import shootout_summary

        so = shootout_summary(g)
    except Exception:                                       # noqa: BLE001
        so = None
    if so and won is None:
        md += f" Nos pênaltis, **{g.pt(so['winner'])}** venceu {so['w']} x {so['l']}."
    goals = [e for e in g.timeline if e.get("type") == "Goal"]
    if goals:
        md += "\n\n**Gols:**\n" + "\n".join(f"- {int(_f(e.get('minute')) or 0)}' {e.get('player') or 'autor não informado'} "
                                               f"({g.pt(str(e.get('team')))})" for e in goals)
    return md


STOP_BEST = re.compile(r"(parar|marcar|anular|neutralizar|conter|segurar|travar) (o |a )?(melhor|principal|craque|destaque|"
                       r"maior) (jogador|atleta|nome|ameaca|ameaca)?")


def h_stop_best(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'Como parar o melhor jogador do X?' — acha o jogador mais perigoso do X pelos números e usa a leitura de anular."""
    fq = _fold(q)
    if not STOP_BEST.search(fq):
        return None
    cited = teams_in_order(g, q)
    t = cited[0] if cited else (g.teams[1] if (g.as_ or 0) > (g.hs or 0) else g.teams[0])
    p = g.players
    if not isinstance(p, pd.DataFrame) or p.empty or "team" not in p.columns:
        return None
    d = p[p["team"] == t].copy()
    if d.empty:
        return None
    w = {"totalGoals": 3, "goalAssists": 2.5, "totalShots": 1, "chances_created": 1.5, "xg": 3, "dribbles_succeeded": .7,
         "touches_opp_box": .3}
    d["_i"] = sum(pd.to_numeric(d[c], errors="coerce").fillna(0) * k for c, k in w.items() if c in d.columns)
    name = str(d.sort_values("_i", ascending=False).iloc[0]["player"])
    from src.intelligence.lab_ai import brain as B

    md = B.h_neutralize(g, f"como anular o {name}?", team, memory)
    if not md:
        return None
    return (f"O jogador mais perigoso do **{g.pt(t)}** neste jogo, pelos números ofensivos (gols, assistências, "
            f"finalizações, passes para chute, dribles), foi **{name}**.\n\n" + md)


EFF = re.compile(r"(qual|que) (time|equipe|lado) (foi )?(mais )?eficien|quem foi mais eficien|eficiencia (de cada|dos dois)")


def h_efficiency(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Eficiência sem xG (fontes só com totais): gols por finalização, por finalização no alvo e por grande chance."""
    if not EFF.search(_fold(q)) or g.has("xg") or len(g.teams) != 2:
        return None
    a, b = g.teams
    goals = {a: int(g.hs or 0), b: int(g.as_ or 0)}
    rows, score = [], {}
    for t in (a, b):
        sh, ot, bc = g.v("shots_total", t), g.v("shots_on_target", t), g.v("big_chances", t)
        bits = [f"{goals[t]} gol(s)"]
        if sh:
            bits.append(f"{_n(sh)} finalizações ({fmt(100 * goals[t] / sh, 0)}% viraram gol)")
        if ot:
            bits.append(f"{_n(ot)} no alvo ({fmt(100 * goals[t] / ot, 0)}% de conversão)")
        if bc is not None:
            bits.append(f"{_n(bc)} grandes chances")
        rows.append(f"{g.pt(t)}: " + ", ".join(bits))
        score[t] = goals[t] / sh if sh else 0
    if not any(score.values()):
        return None
    best = max(score, key=score.get)
    return (f"**{g.pt(best)}** foi mais eficiente: transformou mais finalizações em gol."
            "\n\n**Os números:**\n" + "\n".join(f"- {x}" for x in rows) +
            "\n\n**Leitura:**\n- Sem xG nesta fonte, eficiência = conversão (gols ÷ finalizações e ÷ no alvo); não mede a "
            "dificuldade de cada chute.")


TRAIN_Q = re.compile(r"(que|qual|quais|como seria o|monte um) (treino|treinamento|exercicio)|treinar (com|o|a) |"
                     r"precisa (treinar|melhorar)|deve treinar|o que treinar|"
                     r"\b(treino|exercicio)s? (voce|vc) (faria|montaria|proporia)")


def h_training(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not TRAIN_Q.search(_fold(q)):
        return None
    from src.intelligence.lab_ai import composite as CP

    cited = teams_in_order(g, q)
    t = cited[0] if cited else team
    try:
        md = CP._a_training(g, q, t, memory)
    except Exception:                                       # noqa: BLE001
        md = None
    return md or None


PLAYER_RANK = re.compile(r"^(quem|qual jogador|que jogador) (mais (criou|deu|fez|acertou|errou|cometeu|sofreu|ganhou|venceu|"
                         r"recuperou|interceptou|desarmou|driblou|cruzou|tocou|perdeu)|(criou|deu|fez|acertou|errou|cometeu|"
                         r"sofreu|ganhou|venceu|recuperou|interceptou|desarmou|driblou|cruzou|tocou|perdeu) mais) ")


def h_player_rank(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'Quem criou mais chances?' é ranking POR JOGADOR (antes caía no tema de criação do time)."""
    from src.intelligence.lab_ai import direct as D

    fq = _fold(q).strip()
    if not PLAYER_RANK.search(fq) or CONCEPT.search(fq) or len(fq.split()) > 10:
        return None
    k = D.detect(q)
    if k == "fouls" and re.search(r"sofr\w* .{0,12}faltas?|faltas? sofrid", fq):
        k = "fouled"                                       # "quem sofreu mais faltas" ≠ quem cometeu
    col = (D.FOTMOB_KEYS.get(k) or k) if k else None      # coluna POR JOGADOR (FACT_KEY é a do time)
    p = g.players
    if not col:
        return None
    from src.intelligence.lab_ai import brain as B

    md = B.h_stat_rank(g, q, team, memory)            # o ranking sabe calcular colunas derivadas (passes errados…)
    if md:
        return md
    if not isinstance(p, pd.DataFrame) or col not in p.columns:      # rodada 27x: diz que falta, não troca de assunto
        lab = (D.METRICS.get(k) or (k,))[0] if hasattr(D, "METRICS") else k
        return f"Esta fonte não traz {lab} por jogador neste jogo — não dá para dizer quem teve mais."
    return None


BENCH_Q = re.compile(r"(quem|qual jogador|que jogador|quais jogadores) do banco|reservas? (que )?(poderia|deveria|podia)|"
                     r"do banco (poderia|deveria|podia)|quem poderia ter entrado|quem deveria ter entrado")


def h_bench(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not BENCH_Q.search(_fold(q)):
        return None
    from src.intelligence.lab_ai import analyst_plus as AP

    md = AP.h_bench_unused(g, q, team, memory)
    if md and "não traz reservas" not in md:
        return md
    cited = teams_in_order(g, q)
    t = cited[0] if cited else team
    subs = [e for e in g.timeline if e.get("type") == "Substitution" and e.get("team") == t]
    used = ", ".join(f"{e.get('player')} (no lugar de {e.get('related')}, {int(_f(e.get('minute')) or 0)}')" for e in subs)
    return (f"A fonte deste jogo **não lista os reservas que ficaram no banco** do {g.pt(t)} — só quem entrou. Sem a lista "
            f"do banco, apontar um nome seria invenção." + (f"\n\n**Quem entrou:** {used}." if used else ""))


def _coverage_routes():
    from src.intelligence.lab_ai import coverage as CV       # rodada 27x: perguntas frequentes que caíam no vizinho

    return CV.ROUTES


ROUTES = [h_full_report, h_game_plan, h_halftime_plan, h_offensive_participation, h_possession_value,
          h_neutralized_build, h_defensive_transition, h_space_and_creation, h_merit, h_strength, h_score, h_stop_best, h_efficiency, h_training,
          h_player_rank, h_bench, *_coverage_routes(),
          h_metric_compare]


def route(g: Game, q: str, team: str, memory=None) -> Optional[Tuple[str, str]]:
    for fn in ROUTES:
        try:
            md = fn(g, q, team, memory)
        except Exception as exc:                            # noqa: BLE001
            from src.intelligence.lab_ai import reasoning as R

            R._log_error("treinador_" + fn.__name__, exc)
            md = None
        if md:
            return fn.__name__, md
    return None


def coverage_fix(g: Game, q: str, md: str) -> str:
    """Verificador semântico: métrica de EQUIPE pedida que a resposta não trouxe com os dois números → acrescenta a linha."""
    if not md or len(g.teams) != 2:
        return md
    fq = _fold(q)
    if re.search(r"\bjogador|quais jogadores|quem (foi|mais) ", fq):
        return md
    add = []
    for key, lab, unit, _ in requested_metrics(q):
        p = _pair(g, key)
        if p is None:
            continue
        vals = [_n(p[0], unit), _n(p[1], unit)]
        if re.search(re.escape(lab.split()[0]), md, flags=re.I) and all(re.search(rf"(?<![\d,]){re.escape(x)}(?![\d,])", md)
                                                                          for x in vals):
            continue
        add.append(_line(g, key, lab, unit))
    if not add:
        return md
    return md.rstrip() + "\n\n**Números pedidos na pergunta:**\n" + "\n".join(f"- {x}" for x in add if x)
