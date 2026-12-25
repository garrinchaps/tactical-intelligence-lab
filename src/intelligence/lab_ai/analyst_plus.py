"""
Rodada 27t — auditoria do Assistente (perguntas reais do Internacional 1 x 0 RB Bragantino, só estatísticas FotMob).

Cada pergunta de treinador tem a SUA lógica: escolhe só os números que respondem a ela, cruza (por 100 passes, por
chute, antes × depois), separa FATO / CÁLCULO / INTERPRETAÇÃO / HIPÓTESE e diz o que não dá para concluir.

Leituras: controle por dimensões com peso (posse ≠ controle), com bola × sem bola, passes × criação, eficiência
ofensiva definida, comparação posição por posição, setor com mais dificuldade, erro mais caro (sem valor de mercado),
números × produção, padrão estatístico, problema não óbvio, quem deveria mudar mais, bom jogo × onde melhorar,
jogador × jogador, impacto de quem entrou, troca que eu faria antes, trocas para melhorar × administrar, reserva que
não entrou, próximo adversário, e se o outro marcasse primeiro, plano para empatar, chutar de fora × entrar tocando,
pontas × triangulações × por dentro, posse → chances, o placar representa o jogo?, quem executou o plano, como
neutralizar a construção do rival.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from src.intelligence.lab_ai.reasoning import Game, _block, _f, _fold, fmt
from src.intelligence.lab_ai.situations import (_shots_by, col, has_col, mentions, pos_pt, positions, setor_of,
                                                 starters, team_word)


# ------------------------------------------------------------------------------------------------- utilidades
def _players(g: Game, team: Optional[str] = None) -> pd.DataFrame:
    from src.intelligence.lab_ai.brain import _players as P

    return P(g, team)


def _v(g: Game, key: str, t: str) -> Optional[float]:
    return g.v(key, t)


def _pct(a, b) -> Optional[float]:
    a, b = _f(a), _f(b)
    return 100 * a / b if a is not None and b else None


def _focus(g: Game, q: str, team: str) -> str:
    m = mentions(g, q)
    return m[0] if m else team


def _lead_timeline(g: Game) -> List[Tuple[float, str]]:
    return sorted([((_f(e.get("minute")) or 0), str(e.get("team"))) for e in g.timeline if e.get("type") == "Goal"])


def _score_at(g: Game, minute: float) -> Dict[str, int]:
    sc = {t: 0 for t in g.teams}
    for m, t in _lead_timeline(g):
        if m <= minute and t in sc:
            sc[t] += 1
    return sc


def _minutes_ahead(g: Game) -> Dict[str, float]:
    """Minutos à frente de cada time — a MESMA conta do estado do jogo (reasoning.game_state)."""
    from src.intelligence.lab_ai.reasoning import game_state

    return dict(game_state(g)["lead"])


def _subs(g: Game, team: Optional[str] = None) -> List[Dict]:
    return [e for e in g.timeline if e.get("type") == "Substitution" and (team is None or e.get("team") == team)]


def _shots_window(g: Game, team: str, a: float, b: float) -> Tuple[int, Optional[float]]:
    """(chutes, xG) entre os minutos; xG None quando a fonte não o mede."""
    from src.intelligence.lab_ai.reasoning import measures_xg

    s, known = _shots_by(g, team), measures_xg(g)
    if s.empty or "minute" not in s:
        return 0, 0.0 if known else None
    m = pd.to_numeric(s["minute"], errors="coerce")
    w = s[(m >= a) & (m < b)]
    return len(w), float(pd.to_numeric(w["xg"], errors="coerce").sum()) if known else None


def _p90(v, mins) -> Optional[float]:
    v, mins = _f(v), _f(mins)
    return 90 * v / mins if v is not None and mins and mins >= 20 else None


def _scout_row(name: str, club: str) -> Optional[Dict]:
    try:
        from src.data_lake.ids import player_core
        from src.scout import snapshot as S

        return S.find_player(player_core(name), names=[name], club=club or "")
    except Exception:                                       # noqa: BLE001
        return None


def _sector_by_name(g: Game, team: str, name: str) -> str:
    ps = positions(g).get((team, name), "")
    s = setor_of(ps)
    if s and ps.upper() != "SUB":
        return s
    r = _scout_row(name, g.pt(team)) or _scout_row(name, team)
    return setor_of(str((r or {}).get("posicao") or (r or {}).get("papel") or "")) if r else ""


SECT_RANK = {"goleiro": 0, "defesa": 1, "meio": 2, "ataque": 3}
ART = {"defesa": "a defesa", "meio": "o meio-campo", "ataque": "o ataque", "goleiro": "o gol"}


# ------------------------------------------------------------------------------------------------- controle
DIMS = [  # rótulo, chave, peso, maior é melhor
    ("posse", "possession_pct", .5, True), ("território (passes no campo de ataque)", "passes_opp_half", .75, True),
    ("presença na área (toques)", "touches_opp_box", 1.0, True), ("volume de finalizações", "shots_total", 1.0, True),
    ("qualidade das chances (xG)", "xg", 1.5, True), ("grandes chances", "big_chances", 1.0, True),
]


def control_profile(g: Game) -> Optional[Dict]:
    if len(g.teams) != 2:
        return None
    a, b = g.teams
    score, rows = {a: 0.0, b: 0.0}, []
    for lab, k, w, hi in DIMS:
        va, vb = g.v(k, a), g.v(k, b)
        if va is None or vb is None:
            continue
        if abs(va - vb) <= max(abs(va), abs(vb), 1e-9) * .05:
            rows.append((lab, w, None, va, vb))
            continue
        win = a if (va > vb) == hi else b
        score[win] += w
        rows.append((lab, w, win, va, vb))
    if not rows:
        return None
    parts = [f"{lab} ({fmt(w, 2)}) → {g.pt(win) if win else 'parelho'}" for lab, w, win, _, _ in rows]
    best = max(score, key=score.get)
    tot = sum(w for _, w, _, _, _ in rows)
    linha = ("Controle por dimensão (peso entre parênteses — chance vale mais que posse): " + "; ".join(parts)
             + f". Ponderado: {g.pt(a)} {fmt(score[a], 2)} × {fmt(score[b], 2)} {g.pt(b)} (de {fmt(tot, 2)}).")
    return {"linha": linha, "score": score, "rows": rows, "best": best, "total": tot}


CONTROL = re.compile(r"quem (realmente )?(dominou|controlou|mandou no jogo)|controle (do|de) jogo|control\w* (o )?jogo|"
                     r"mais dominante|dominio (real )?(do|de) jogo|sem (ter |a )bola|jogar (exatamente )?onde (queria|quis)|"
                     r"cruz(e|ar|ando|em) .{0,60}(posse|xg|finaliza|toques)|melhor sem a bola")


def h_control(g: Game, q: str, team: str, memory) -> Optional[str]:
    prof = control_profile(g)
    if not prof:
        return None
    fq = _fold(q)
    t = _focus(g, q, prof["best"])
    o = g.other(t)
    nums = [f"{lab}: {g.pt(g.teams[0])} {fmt(va)} × {fmt(vb)} {g.pt(g.teams[1])}" for lab, _, _, va, vb in prof["rows"]]
    best = prof["best"]
    reading = [prof["linha"]]
    pos_win = max(g.teams, key=lambda x: g.v("possession_pct", x) or 0) if g.has("possession_pct") else None
    if pos_win and pos_win != best:
        reading.append(f"{g.pt(pos_win)} teve mais a bola, mas {g.pt(best)} levou as dimensões que pesam mais (área e "
                       f"chances): posse aqui foi volume, não domínio.")
    ah = _minutes_ahead(g)
    lead = max(ah, key=ah.get) if ah else None
    if lead and ah[lead] >= 30:
        reading.append(f"Contexto: {g.pt(lead)} esteve na frente ~{fmt(ah[lead], 0)} min — parte da posse do outro vem "
                       f"de estar atrás no placar, não só de escolha.")
    if re.search(r"sem (ter |a )bola|jogar (exatamente )?onde|melhor sem", fq):
        conc = [f"xG cedido {fmt(g.v('xg', o))}" if g.has("xg") else None,
                f"chutes cedidos {fmt(g.v('shots_total', o), 0)}" if g.has("shots_total") else None,
                f"toques do rival na área {fmt(g.v('touches_opp_box', o), 0)}" if g.has("touches_opp_box") else None,
                f"grandes chances cedidas {fmt(g.v('big_chances', o), 0)}" if g.has("big_chances") else None]
        dact = (g.v("tackles_won", t) or 0) + (g.v("interceptions", t) or 0)
        reading.append(f"Sem a bola, {g.pt(t)}: " + ", ".join(c for c in conc if c) +
                       (f"; {int(dact)} desarmes + interceptações" if dact else "") + ".")
        if g.has("xg") and g.has("shots_total"):
            xs_with = (g.v("xg", t) or 0) / max(1, g.v("shots_total", t) or 1)
            reading.append(f"Com a bola: {fmt(g.v('shots_total', t), 0)} chutes, xG {fmt(g.v('xg', t))} "
                           f"({fmt(xs_with, 2)} por chute).")
        if "exatamente" in fq or "onde queria" in fq:
            reading.append("“Exatamente onde queria” exige ver o vídeo (para onde a defesa empurrou o rival): os números "
                           "mostram só o RESULTADO — quanto o rival chegou à área e quanto perigo criou.")
    verdict = (f"pelos pesos (chance > território > posse), quem controlou o que decide jogo foi **{g.pt(best)}** "
               f"({fmt(prof['score'][best], 2)} de {fmt(prof['total'], 2)}).")
    return _block(verdict, nums, reading, "controle = conjunto de dimensões; sem lances não dá para medir ritmo, altura do "
                                          "bloco nem para onde a defesa conduziu o rival.")


# ------------------------------------------------------------------------------------------------- passes × criação
PASS_CREATION = re.compile(r"relacao entre .{0,40}passes?.{0,40}(criacao|chances|oportunidades|perigo)|"
                           r"passes? .{0,25}sem (criar|perigo|gerar)|xg por (100 )?passes?|"
                           r"(pior|melhor) relacao .{0,30}passes?")


def h_pass_creation(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not g.has("passes_accurate"):
        return None
    nums, per = [], {}
    for t in g.teams:
        p = g.v("passes_accurate", t) or 0
        if p <= 0:
            continue
        per[t] = {"xg": 100 * g.v("xg", t) / p if g.has("xg") else None, "sh": 100 * (g.v("shots_total", t) or 0) / p,
                  "box": 100 * (g.v("touches_opp_box", t) or 0) / p if g.has("touches_opp_box") else None}
        nums.append(f"{g.pt(t)}: {fmt(p, 0)} passes certos → " + (f"xG {fmt(per[t]['xg'], 2)}, " if g.has("xg") else "") + f"{fmt(per[t]['sh'], 1)} chutes"
                    + (f" e {fmt(per[t]['box'], 1)} toques na área" if per[t]["box"] is not None else "")
                    + " por 100 passes certos")
    if len(per) < 2 or not (g.has("xg") or g.has("shots_total")):
        return None
    k, unit = ("xg", "xG {}") if g.has("xg") else ("sh", "{} chutes")           # rodada 34: sem xG na fonte, pelos chutes (antes comparava 0 com 0)
    worst = min(per, key=lambda t: per[t][k])
    reading = [f"{g.pt(worst)} precisou de muito mais passes para gerar o mesmo perigo — circulação sem penetração."]
    p = _players(g)
    if not p.empty and has_col(p, "accurate_passes"):
        pp = p[col(p, "accurate_passes") >= 25]
        if not pp.empty:
            crea = col(pp, "chances_created") + col(pp, "xa") * 3
            ratio = crea / col(pp, "accurate_passes") * 100
            low = pp.loc[ratio.sort_values().index[:3]]
            reading.append("Jogadores com muito passe e pouca criação (≥ 25 passes certos): " + "; ".join(
                f"{r.player} ({g.pt(r.team)}) {int(col(low, 'accurate_passes')[i])} passes, "
                f"{int(col(low, 'chances_created')[i])} passes para finalização"
                for i, r in low.iterrows()) + " — zagueiros e volantes de construção naturalmente aparecem aqui.")
    return _block(f"a pior relação passe → criação foi de **{g.pt(worst)}**: {unit.format(fmt(per[worst][k], 2))} por 100 passes "
                  f"certos × {fmt(per[g.other(worst)][k], 2)} do rival.", nums, reading,
                  ("" if g.has("xg") else "esta fonte não mede o xG: a conta é por chutes; ") + "indicador exploratório (CÁLCULO sobre os totais): não mede a dificuldade do passe, o estado do jogo "
                  "nem o tempo de posse.")


# ------------------------------------------------------------------------------------------------- eficiência ofensiva
OFF_EFF = re.compile(r"eficiencia ofensiva|mais eficiente (no ataque|ofensivamente|nas (chances|oportunidades))|"
                     r"aproveitou melhor (as )?(chances|oportunidades)|maior eficiencia|foi mais eficiente")


def h_off_eff(g: Game, q: str, team: str, memory) -> Optional[str]:
    if re.search(r"defensiv|desarm|intercept", _fold(q)) or not (g.has("shots_total") and g.has("xg")):
        return None
    rows, m = [], {}
    for t in g.teams:
        sh, xg, gl = g.v("shots_total", t) or 0, g.v("xg", t) or 0, g.goals(t) or 0
        on = g.v("shots_on_target", t)
        m[t] = {"xg": xg, "xs": xg / sh if sh else 0, "conv": gl - xg, "sh": sh}
        rows.append(f"{g.pt(t)}: {fmt(sh, 0)} chutes, xG {fmt(xg)} ({fmt(m[t]['xs'], 3)} por chute), {fmt(gl, 0)} gol(s) "
                    f"({'+' if gl - xg >= 0 else ''}{fmt(gl - xg, 2)} sobre o xG)"
                    + (f", {fmt(100 * on / sh, 0)}% no alvo" if on is not None and sh else "")
                    + (f", posse {fmt(g.v('possession_pct', t), 0)}%" if g.has("possession_pct") else ""))
    a, b = g.teams
    prod = max(g.teams, key=lambda t: m[t]["xg"])
    qual = max(g.teams, key=lambda t: m[t]["xs"])
    conv = max(g.teams, key=lambda t: m[t]["conv"])
    reading = ["Eficiência aqui tem três medidas: PRODUÇÃO (xG total), QUALIDADE por chute (xG/chute) e CONVERSÃO "
               "(gols − xG).",
               f"Produção: {g.pt(prod)} · qualidade por chute: {g.pt(qual)} · conversão: {g.pt(conv)}."]
    if g.has("possession_pct"):
        eff = {t: m[t]["xg"] / max(1, g.v("possession_pct", t) or 1) * 10 for t in g.teams}
        e = max(eff, key=eff.get)
        reading.append(f"xG por 10% de posse: {g.pt(a)} {fmt(eff[a], 2)} × {fmt(eff[b], 2)} {g.pt(b)} — "
                       f"{g.pt(e)} transformou cada pedaço de posse em mais perigo.")
    if abs(m[a]["xg"] - m[b]["xg"]) < .4:
        reading.append("A diferença de produção foi pequena: vantagem modesta, não superioridade ofensiva esmagadora.")
    who = prod if prod == conv else prod
    return _block(f"pela produção de chances, **{g.pt(who)}** foi mais eficiente ofensivamente"
                  + (f"; em qualidade por chute, {g.pt(qual)} levou" if qual != who else "") + ".", rows, reading,
                  "um jogo é amostra pequena; gols − xG varia muito de jogo para jogo.")


# ------------------------------------------------------------------------------------------------- posição × posição
POS_CMP = re.compile(r"cada posicao|por posicao|posicao (a|por) posicao|setor (a|por) setor|vantagem individual|"
                     r"jogadores de cada (posicao|setor)")
GROUPS = [("goleiro", ("GK",), [("saves", "defesas"), ("goals_prevented", "gols evitados")]),
          ("zaga", ("CB", "RCB", "LCB"), [("duel_won", "duelos ganhos"), ("clearances", "cortes"), ("dribbled_past", "vezes driblado")]),
          ("laterais/alas", ("RB", "LB", "RWB", "LWB"), [("accurate_crosses", "cruzamentos certos"),
                                                       ("matchstats.headers.tackles", "desarmes"), ("dribbled_past", "vezes driblado")]),
          ("meio-campo", ("DM", "CM", "AM", "RM", "LM", "CDM", "CAM"), [("line_breaking_passes", "passes que quebram linhas"),
                                                                       ("chances_created", "passes para finalização"),
                                                                       ("recoveries", "recuperações")]),
          ("ataque", ("RW", "LW", "ST", "CF", "SS"), [("totalShots", "finalizações"), ("xg", "xG"),
                                                      ("dribbles_succeeded", "dribles certos")])]


def h_position_compare(g: Game, q: str, team: str, memory) -> Optional[str]:
    p = _players(g)
    pos = positions(g)
    if p.empty or not pos:
        return None
    lines, wins = [], {t: 0 for t in g.teams}
    for lab, codes, metrics in GROUPS:
        side = {}
        for t in g.teams:
            names = [n for (tt, n), ps in pos.items() if tt == t and ps.upper() in codes]
            sub = p[(p["team"] == t) & p["player"].isin(names) & (pd.to_numeric(p["minutes"], errors="coerce") >= 30)]
            if not sub.empty:
                side[t] = sub
        if len(side) < 2:
            continue
        avg = {t: pd.to_numeric(side[t]["rating"], errors="coerce").mean() for t in side}
        mbits = []
        for k, ml in metrics:
            if all(has_col(side[t], k) for t in side):
                mbits.append(f"{ml} {' × '.join(fmt(col(side[t], k).sum(), 2 if k in ('xg', 'goals_prevented') else 0) for t in g.teams)}")
        a, b = g.teams
        if pd.notna(avg[a]) and pd.notna(avg[b]) and abs(avg[a] - avg[b]) >= .3:
            w = a if avg[a] > avg[b] else b
            wins[w] += 1
            verdict = f"vantagem **{g.pt(w)}**"
        else:
            verdict = "parelho"
        names = " × ".join(", ".join(side[t]["player"].head(3)) for t in g.teams)
        lines.append(f"**{lab}** ({names}) — nota média {fmt(avg[a], 1)} × {fmt(avg[b], 1)}"
                     + (f"; {'; '.join(mbits)}" if mbits else "") + f" → {verdict}")
    if not lines:
        return None
    best = max(wins, key=wins.get)
    return _block(f"setor a setor, {g.pt(best)} levou vantagem em {wins[best]} de {len(lines)} setores "
                  f"({g.pt(g.teams[0])} primeiro em cada linha).", lines,
                  ["Vantagem = nota média da fonte com diferença ≥ 0,3 entre os titulares do setor; os números de cada "
                   "setor mostram em quê. Funções diferentes no mesmo setor (lateral que constrói × que fica) pesam a "
                   "comparação — leia como indício."],
                  "posição pela escalação da fonte; só quem jogou 30+ min.")


# ------------------------------------------------------------------------------------------------- setor com dificuldade
SECTOR = re.compile(r"(qual|que) (setor|linha)|setor .{0,40}(dificuldade|sofreu|pior|fragil|problema)")


def h_sector_difficulty(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Setor DEFENSIVO com mais dificuldade: zaga, laterais/alas e meio (atacante perde duelo atacando — não entra)."""
    t = _focus(g, q, team)
    p = _players(g, t)
    if p.empty:
        return None
    pos = positions(g)
    grp = {"CB": "zaga", "RCB": "zaga", "LCB": "zaga", "RB": "laterais/alas", "LB": "laterais/alas", "RWB": "laterais/alas",
           "LWB": "laterais/alas", "DM": "meio-campo", "CM": "meio-campo", "CDM": "meio-campo", "AM": "meio-campo",
           "RM": "meio-campo", "LM": "meio-campo"}
    if re.search(r"ataque|atacantes", _fold(q)):
        grp.update({"RW": "ataque", "LW": "ataque", "ST": "ataque", "CF": "ataque"})
    p = p[pd.to_numeric(p["minutes"], errors="coerce") >= 15].copy()
    p["setor"] = [grp.get(pos.get((t, n), "").upper(), "") for n in p["player"]]
    p = p[p["setor"] != ""]
    if p.empty:
        return None
    rows, sc = [], {}
    for s_, d in p.groupby("setor"):
        n = len(d)
        drib, lost, fouls = col(d, "dribbled_past").sum(), col(d, "duel_lost").sum(), col(d, "foulsCommitted").sum()
        acts = (col(d, "matchstats.headers.tackles") + col(d, "interceptions") + col(d, "clearances")).sum()
        sc[s_] = (drib * 2 + lost * .5 + fouls * .5) / n
        worst = d.loc[(col(d, "dribbled_past") * 2 + col(d, "duel_lost") * .5).idxmax()]
        rows.append(f"**{s_}** ({n}): driblados {int(drib)}x, duelos perdidos {int(lost)}, faltas {int(fouls)}, desarmes + "
                    f"interceptações + cortes {int(acts)} — quem mais sofreu: {worst.player}")
    s_ = max(sc, key=sc.get)
    d = p[p["setor"] == s_]
    ind = col(d, "dribbled_past") * 2 + col(d, "duel_lost") * .5
    share = ind.sort_values(ascending=False).head(1).sum() / max(1e-9, ind.sum())
    reading = [f"Índice por jogador = (driblado × 2 + duelos perdidos × ½ + faltas × ½) ÷ jogadores do setor: "
               + "; ".join(f"{k} {fmt(v, 1)}" for k, v in sorted(sc.items(), key=lambda kv: -kv[1])) + ".",
               "Problema mais INDIVIDUAL (concentrado num jogador)" if share >= .6 else
               "Problema mais COLETIVO (espalhado pelo setor) — pode ser sobrecarga criada pelo sistema do rival."]
    return _block(f"o setor de {g.pt(t)} com mais dificuldade sem a bola foi **{s_}**.", rows, reading,
                  "o volume também depende de quanto o rival atacou por ali; posicionamento sem bola não é medido.")


# ------------------------------------------------------------------------------------------------- erro mais caro
COSTLY = re.compile(r"erro (mais )?caro|erro decisivo|maior erro (individual |da partida|do jogo)|lance mais decisivo|"
                    r"pior erro|erro que (custou|decidiu)")


def h_costly_error(g: Game, q: str, team: str, memory) -> Optional[str]:
    cands = []
    s = g.shots if g.shots is not None else pd.DataFrame()
    if not s.empty and "outcome" in s:
        miss = s[~s["outcome"].astype(str).str.contains("Goal", case=False)].copy()
        miss["xg_"] = pd.to_numeric(miss.get("xg"), errors="coerce")
        for r in miss.sort_values("xg_", ascending=False).head(2).itertuples():
            if (r.xg_ or 0) >= .2:
                cands.append((r.xg_, f"{int(_f(r.minute) or 0)}' chance perdida por {r.player_name} ({g.pt(r.team_name)}), "
                                     f"xG {fmt(r.xg_)} — o gol que não saiu valia ~{fmt(r.xg_, 2)} gol esperado"))
        goals = s[s["outcome"].astype(str).str.contains("Goal", case=False)]
        for r in goals.itertuples():
            sit = str(getattr(r, "situation", "") or "")
            if re.search(r"FastBreak|Counter", sit, re.I):
                cands.append((.9, f"{int(_f(r.minute) or 0)}' perda de bola que virou contra-ataque e gol de {r.player_name} "
                                  f"({g.pt(r.team_name)}) — o erro está na perda/recomposição de {g.pt(g.other(r.team_name))}"))
    for e in g.timeline:
        if "red" in str(e.get("type", "")).lower():
            m = _f(e.get("minute")) or 0
            cands.append((.6 if m < 80 else .2, f"{int(m)}' expulsão de {e.get('player')} ({g.pt(e.get('team') or '')})"
                                                + (" — no fim, pesou pouco no jogo" if m >= 85 else "")))
    if not cands:
        return ("**Resposta direta:** sem vídeo ou lances detalhados não consigo apontar com segurança o erro mais caro: "
                "não houve chance clara perdida, gol de contra-ataque nem expulsão relevante nos dados deste jogo.")
    cands.sort(key=lambda x: -x[0])
    return _block(cands[0][1] + ".", [c[1] for c in cands[1:4]],
                  ["“Caro” medido pelo que custou em gol (xG da chance perdida ou o gol sofrido) — erro de posicionamento "
                   "sem bola não aparece nos dados."], "valor de mercado não entra nesta conta.")


# ------------------------------------------------------------------------------------------------- números × produção
GAP = re.compile(r"diferenca entre (o que )?(os |seus )?numeros|numeros sugerem|(abaixo|acima) do (que os numeros|esperado)|"
                 r"produziu (menos|mais) do que|rendeu (menos|mais) (do )?que|o que (realmente )?conseguiu produzir")


def h_numbers_vs_output(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not g.has("xg"):
        return None
    rows, gaps = [], {}
    for t in g.teams:
        o = g.other(t)
        bits, gap = [], 0.0
        gl, xg = g.goals(t) or 0, g.v("xg", t) or 0
        bits.append(f"gols − xG {'+' if gl - xg >= 0 else ''}{fmt(gl - xg, 2)}")
        gap += abs(gl - xg)
        if g.has("possession_pct"):
            ps = (g.v("possession_pct", t) or 0) / 100
            xs = xg / max(1e-9, xg + (g.v("xg", o) or 0))
            bits.append(f"posse {fmt(100 * ps, 0)}% × fatia do xG {fmt(100 * xs, 0)}%")
            gap += abs(ps - xs)
        if g.has("xgot"):
            bits.append(f"xGOT − xG {'+' if (g.v('xgot', t) or 0) - xg >= 0 else ''}{fmt((g.v('xgot', t) or 0) - xg, 2)}")
        gaps[t] = gap
        rows.append(f"{g.pt(t)}: " + "; ".join(bits))
    t = max(gaps, key=gaps.get)
    return _block(f"a maior distância entre o que os números sugerem e o que saiu foi de **{g.pt(t)}**.", rows,
                  ["Posse muito maior que a fatia do xG = volume sem ameaça; gols acima do xG = finalização/sorte acima "
                   "da média (num jogo só não dá para separar)."], "CÁLCULO sobre os totais da fonte.")


# ------------------------------------------------------------------------------------------------- padrão
PATTERN = re.compile(r"padrao (de jogo )?(que )?(provavelmente )?(se )?repet|padrao (recorrente|do jogo|provavel)|"
                     r"se repetiu (durante|no jogo|na partida)|tendencia (do|no) jogo")


def h_pattern(g: Game, q: str, team: str, memory) -> Optional[str]:
    pats = []
    if g.has("possession_pct") and g.has("xg"):
        a, b = g.teams
        pa = g.v("possession_pct", a)
        xa = (g.v("xg", a) or 0) / max(1e-9, (g.v("xg", a) or 0) + (g.v("xg", b) or 0)) * 100
        if abs(pa - xa) >= 15:
            vol = a if pa > xa else b
            pats.append(f"**Volume × ameaça:** {g.pt(vol)} teve a bola mais vezes, mas o perigo saiu proporcionalmente "
                        f"mais do outro lado (posse {fmt(pa, 0)}% × {fmt(xa, 0)}% do xG para {g.pt(a)}).")
    for t in g.teams:
        s = _shots_by(g, t)
        if not s.empty and "situation" in s and len(s) >= 5:
            vc = s["situation"].astype(str).value_counts(normalize=True)
            top, share = vc.index[0], vc.iloc[0]
            if share >= .6:
                from src.intelligence.lab_ai.reasoning import SIT

                pats.append(f"**{g.pt(t)} chegou quase sempre do mesmo jeito:** {fmt(100 * share, 0)}% dos chutes em "
                            f"{SIT.get(top, top)} ({len(s)} chutes).")
        if not s.empty and "x" in s and len(s) >= 5:
            ins = ((s["x"] >= 102) & s["y"].between(18, 62)).mean()
            if ins >= .7 or ins <= .35:
                pats.append(f"**{g.pt(t)}:** {fmt(100 * ins, 0)}% dos chutes de dentro da área — "
                            + ("insistiu em entrar." if ins >= .7 else "chutou muito de longe."))
    from src.intelligence.lab_ai.brain import _attack_sides

    for t in g.teams:
        sd = _attack_sides(g, t)
        if sd:
            k = max(sd, key=sd.get)
            if sd[k] >= 45:
                pats.append(f"**{g.pt(t)} atacou muito pela {k}** ({fmt(sd[k], 0)}% das ações de ataque, FotMob).")
    if not pats:
        return None
    return _block(pats[0].replace("**", ""), pats[1:], ["Padrão ESTATÍSTICO do jogo (repetição nos totais), não uma "
                                                        "sequência de lances: sem eventos não dá para ver o mesmo movimento "
                                                        "acontecendo várias vezes."], None)


# ------------------------------------------------------------------------------------------------- problema não óbvio
HIDDEN = re.compile(r"nao (seja |for |e )?obvi|nao aparece no placar|escondid|que (ninguem|poucos) (ve|percebe)|alem do placar|"
                    r"por tras dos numeros")


def h_hidden_problem(g: Game, q: str, team: str, memory) -> Optional[str]:
    c = []
    for t in g.teams:
        o = g.other(t)
        pos, acc = g.v("possession_pct", t), g.v("pass_accuracy_pct", t)
        if pos is not None and acc is not None and pos <= 42 and acc <= 72:
            c.append((2.0 if g.winner == t else 1.2, t,
                      f"{g.pt(t)} quase não conseguiu ter a bola com segurança ({fmt(pos, 0)}% de posse, {fmt(acc, 0)}% "
                      f"de acerto): dependeu de transições e de defender. Contra um rival que feche espaços ou numa "
                      f"desvantagem no placar, pode faltar plano com a bola.",
                      "Outras explicações: escolha consciente de jogo direto ou pressão forte do rival — conferir no vídeo."))
        if g.has("corners") and (g.v("corners", o) or 0) >= 7:
            c.append((1.0 + (g.v("corners", o) or 0) / 10, t,
                      f"{g.pt(t)} cedeu {fmt(g.v('corners', o), 0)} escanteios: cada corte para a linha de fundo vira bola "
                      f"parada — num jogo apertado, é por aí que o resultado escapa.",
                      "Escanteio cedido também nasce de defesa que bloqueia bem (cortes para fora)."))
        if g.has("xg") and g.winner == t and (g.v("xg", t) or 0) < (g.v("xg", o) or 0):
            c.append((1.8, t, f"{g.pt(t)} venceu criando MENOS (xG {fmt(g.v('xg', t))} × {fmt(g.v('xg', o))}): o resultado "
                              f"esconde um desempenho que não se repete com frequência.", "Pode ser goleiro ou finalização "
                                                                                          "acima da média."))
        bc = g.v("big_chances_missed", t)
        if bc and bc >= 2:
            c.append((1.3, t, f"{g.pt(t)} perdeu {fmt(bc, 0)} grandes chances.", "Decisão/finalização sob pressão."))
        if pos is not None and pos <= 40 and g.winner == t:
            c.append((1.1, t, f"{g.pt(t)} venceu com só {fmt(pos, 0)}% de posse: o plano dependeu de defender e acelerar. "
                              f"O risco escondido é ficar sem resposta quando precisar propor o jogo (atrás no placar ou "
                              f"contra quem se fecha).", "Pode ter sido escolha pelo placar cedo, não incapacidade."))
        gl, xg = g.goals(t) or 0, g.v("xg", t) or 0
        if g.has("xg") and gl - xg >= 1.2:
            c.append((1.0 + (gl - xg) / 3, t, f"{g.pt(t)} marcou {fmt(gl, 0)} com xG {fmt(xg)}: finalização muito acima do "
                                             f"esperado — difícil de repetir; o volume de chances é que sustenta resultados.",
                      "Pode ser qualidade individual alta (finalizador acima da média)."))
        aw, ao = g.v("aerials_won", t), g.v("aerials_won", o)
        if aw is not None and ao is not None and ao >= aw * 1.5 and ao - aw >= 6:
            c.append((.9, t, f"{g.pt(t)} perdeu o jogo aéreo ({fmt(aw, 0)} × {fmt(ao, 0)}): bola longa e cruzamento contra ele "
                             f"são um caminho que o placar não mostra.", "Pode refletir o estilo do rival (mais bola alta)."))
    if not c:
        return None
    c.sort(key=lambda x: -x[0])
    return _block(c[0][2], [], [f"Alternativa: {c[0][3]}"] + [x[2] for x in c[1:3]],
                  "INTERPRETAÇÃO a partir de discrepâncias entre números; confiança moderada — vale conferir em mais jogos.")


# ------------------------------------------------------------------------------------------------- quem deveria mudar mais
CHANGE_MORE = re.compile(r"(deveria|precisaria|teria que|precisa) mudar mais|mudar mais coisas|quem (deveria|precisa) mudar|"
                         r"se o jogo fosse repetido|repetido amanha|jogassem de novo")


def h_change_more(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import deficits, strengths

    cost = {}
    rows = []
    for t in g.teams:
        d = deficits(g, t)
        sev = sum(w for w, _ in d[:4])
        xgdiff = (g.v("xg", t) or 0) - (g.v("xg", g.other(t)) or 0) if g.has("xg") else 0
        cost[t] = sev - xgdiff * 2 + (1 if g.winner == g.other(t) else 0)
        rows.append(f"{g.pt(t)} — {'venceu' if g.winner == t else 'perdeu' if g.winner else 'empatou'}; problemas: "
                    + ("; ".join(x.split(' de ')[0] for _, x in d[:3]) or "nenhum claro")
                    + "; funcionou: " + ("; ".join(x.split(':')[0] for _, x in strengths(g, t)[:2]) or "—"))
    t = max(cost, key=cost.get)
    o = g.other(t)
    return _block(f"**{g.pt(t)}** deveria mudar mais; {g.pt(o)} precisa de ajustes pontuais de execução.", rows,
                  [f"{g.pt(t)}: os problemas tocam no que decide jogo (chances/área), então é mudança de mecanismo, não só "
                   f"de detalhe.", f"{g.pt(o)}: manter a ideia e corrigir os pontos fracos listados."],
                  "comparação pelos números deste jogo; um rival diferente pode pedir outro plano.")


# ------------------------------------------------------------------------------------------------- bom jogo × melhorar
GOOD_BAD = re.compile(r"(fez|teve) (um )?bom jogo|em quais aspectos|o que fez (de )?bem|pontos? (positivos?|fortes?) e|"
                      r"onde (deveria|precisa|poderia) melhorar|foi bem e onde")
WEIGHT = {"xg": 1.5, "big_chances": 1.4, "touches_opp_box": 1.2, "shots_on_target": 1.1, "shots_total": 1.0,
          "possession_pct": .5, "passes_opp_half": .6, "pass_accuracy_pct": .6, "corners": .5, "fouls": .4,
          "tackles_won": .7, "interceptions": .7, "aerials_won": .7, "crosses_accurate": .5}


def h_good_bad(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.situations import STATS

    t = _focus(g, q, team)
    o = g.other(t)
    good, bad = [], []
    for k, lab, hi in STATS + [("pass_accuracy_pct", "precisão de passe (%)", True)]:
        a, b = g.v(k, t), g.v(k, o)
        if a is None or b is None or a == b:
            continue
        rel = abs(a - b) / max(abs(a), abs(b), 1e-9) * WEIGHT.get(k, .6)
        (good if (a > b) == hi else bad).append((rel, lab, a, b, k))
    good.sort(key=lambda x: -x[0])
    bad.sort(key=lambda x: -x[0])
    oxg = g.v("xg", o)
    if oxg is not None:
        good.append((.9 if oxg < .8 else 0, "xG cedido baixo", oxg, None, "xg_c"))
        good.sort(key=lambda x: -x[0])
    nums = [f"✅ {lab}: {fmt(a)}" + (f" × {fmt(b)}" if b is not None else "") for w, lab, a, b, _k in good[:4] if w > 0]
    nums += [f"⚠️ {lab}: {fmt(a)} × {fmt(b)}" for w, lab, a, b, _k in bad[:3]]
    reading = []
    if g.winner == t and good:
        reading.append(f"Prioridade: o que decide jogo (chances, área, proteção) pesou a favor de {g.pt(t)} — perder em "
                       f"posse/passes não é defeito por si só, quando o time escolhe jogar assim.")
    if bad:
        k = bad[0][4]
        fix = {"pass_accuracy_pct": "dar segurança à circulação (mais apoios curtos, menos bola dividida) para controlar trechos do jogo",
               "possession_pct": "conseguir ficar com a bola nos momentos de pressão do rival",
               "corners": "defender melhor a bola parada (marcação mista e segunda bola)",
               "passes_opp_half": "ganhar campo com a bola em vez de só defender",
               "xg": "criar chances mais limpas"}.get(k, f"melhorar em {bad[0][1]}")
        reading.append(f"A melhorar primeiro: {fix}.")
    return _block(f"{g.pt(t)} foi bem sobretudo em {good[0][1] if good else '—'}; o ponto a melhorar mais claro é "
                  f"{bad[0][1] if bad else '—'}.", nums, reading,
                  "peso maior para o que decide jogo (xG, grandes chances, área) e menor para volume (posse, passes).")


# ------------------------------------------------------------------------------------------------- jogador × jogador
PLAYER_DIFF = re.compile(r"diferente d|em relacao a|comparad|trouxe (algo|o) que|nao (estava )?(conseguia|conseguindo) "
                         r"(oferecer|dar|fazer)|melhor que o|do que o| versus | vs | x o ")
PROFILE = [("criação", [("chances_created", "passes para finalização"), ("xa", "xA"),
                        ("passes_into_final_third", "passes para o terço final"), ("line_breaking_passes", "passes que quebram linhas")]),
           ("condução", [("dribbles_succeeded", "dribles certos"), ("touches_opp_box", "toques na área")]),
           ("finalização", [("totalShots", "finalizações"), ("xg", "xG")]),
           ("sem a bola", [("recoveries", "recuperações"), ("matchstats.headers.tackles", "desarmes"), ("interceptions", "interceptações")]),
           ("retenção", [("accurate_passes", "passes certos"), ("dispossessed", "perdas de bola")])]


def h_player_diff(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import players_in

    names = players_in(g, q)
    p = _players(g)
    if len(names) < 2 or p.empty:
        return None
    a, b = names[0], names[1]
    ra, rb = p[p["player"] == a], p[p["player"] == b]
    if ra.empty or rb.empty:
        return None
    ma, mb = _f(ra["minutes"].iloc[0]) or 0, _f(rb["minutes"].iloc[0]) or 0
    per = ma >= 20 and mb >= 20
    nums, adv = [], {a: [], b: []}
    for grp, ks in PROFILE:
        for k, lab in ks:
            if not (has_col(ra, k) or has_col(rb, k)):
                continue
            va, vb = col(ra, k).iloc[0], col(rb, k).iloc[0]
            if per:
                va, vb = 90 * va / ma, 90 * vb / mb
            if va == vb == 0:
                continue
            nums.append(f"{lab}{' /90' if per else ''}: {a} {fmt(va, 2)} × {fmt(vb, 2)} {b}")
            hi = k != "dispossessed"
            if abs(va - vb) >= max(.15 * max(abs(va), abs(vb)), .05):
                adv[a if (va > vb) == hi else b].append(grp)
    pa = sorted(set(adv[a]), key=adv[a].count, reverse=True)
    pb = sorted(set(adv[b]), key=adv[b].count, reverse=True)
    reading = [f"{a} ({fmt(ma, 0)} min) ofereceu mais em: {', '.join(pa) or '—'}; {b} ({fmt(mb, 0)} min) em: "
               f"{', '.join(pb) or '—'}."]
    if abs(ma - mb) >= 30:
        reading.append("Minutagens muito diferentes e momentos diferentes do jogo (placar, cansaço do rival): a "
                       "comparação por 90 é indicativa, não definitiva.")
    direct = (f"{a} trouxe mais **{pa[0]}** e {b} mais **{pb[0]}** — perfis diferentes, não um simples melhor × pior."
              if pa and pb else f"pelos números, {a if len(pa) >= len(pb) else b} foi mais participativo; "
                                f"a diferença de perfil é pequena neste jogo.")
    return _block(direct, nums, reading, "posicionamento, movimento sem bola e decisões não aparecem nos números.")


# ------------------------------------------------------------------------------------------------- quem entrou
SUBS_IMPACT = re.compile(r"quem entrou|entrou e (mudou|alterou|melhorou|deu|conseguiu)|substitut\w* (que|alterou|mudou|mudaram|"
                         r"melhorou)|(alterar|alterou|mudar|mudou) o ritmo|impacto das (substitui|trocas)|reserva que entrou")


def h_subs_impact(g: Game, q: str, team: str, memory) -> Optional[str]:
    subs = _subs(g)
    if not subs:
        return None
    from src.intelligence.lab_ai.reasoning import _momentum_window, xgp

    p = _players(g)
    rows, score, measured = [], [], False
    for e in subs:
        t, m = str(e.get("team")), _f(e.get("minute")) or 0
        name, out = e.get("player"), e.get("related") or "?"
        r = p[(p["player"] == name) & (p["team"] == t)] if not p.empty else pd.DataFrame()
        mins = _f(r["minutes"].iloc[0]) if not r.empty else None
        rating = _f(r["rating"].iloc[0]) if not r.empty and "rating" in r else None
        bits = []
        if not r.empty:
            for k, lab in (("totalShots", "chutes"), ("chances_created", "passes p/ finalização"), ("dribbles_succeeded", "dribles"),
                           ("recoveries", "recuperações"), ("matchstats.headers.tackles", "desarmes")):
                v = col(r, k).iloc[0]
                if v:
                    bits.append(f"{int(v)} {lab}")
        timed = g.shots is not None and not g.shots.empty                          # rodada 34: sem o minuto dos chutes, "0 antes → 0 depois" era lacuna
        sb, xb = _shots_window(g, t, max(0, m - 15), m) if timed else (0, None)
        sa, xa = _shots_window(g, t, m, min(95, m + 15)) if timed else (0, None)
        mb, ma = _momentum_window(g, t, max(0, m - 15), m), _momentum_window(g, t, m, m + 15)
        delta = (xa - xb if xa is not None and xb is not None else (sa - sb) / 10) + ((ma - mb) / 50 if mb is not None and ma is not None else 0)
        score.append((delta + (rating or 6) / 10, name, t))
        measured = measured or timed or (mb is not None and ma is not None)
        rows.append(f"{int(m)}' **{name}** ({g.pt(t)}, no lugar de {out})" + (f" — {fmt(mins, 0)} min" if mins is not None else "")
                    + (f", nota {fmt(rating, 1)}" if rating is not None else "") + (f"; {', '.join(bits)}" if bits else "")
                    + (f"; time: {sb} chutes{xgp(xb)} nos 15 min antes → {sa}{xgp(xa)} nos 15 depois" if timed else "")
                    + (f"; pressão {mb:+.0f} → {ma:+.0f}" if mb is not None and ma is not None else ""))
    if not measured:
        return _block("não dá para medir a mudança de ritmo: a fonte deste jogo não traz os chutes minuto a minuto nem a pressão. Abaixo, quem entrou e o que fez.",
                      rows, [], "jogador com poucos minutos tem números instáveis.")
    best = max(score)
    return _block(f"quem mais coincidiu com mudança no ritmo foi **{best[1]}** ({g.pt(best[2])}).", rows,
                  ["Ritmo aqui = chutes, xG e pressão (momentum da FotMob) nos 15 min antes × depois da entrada — "
                   "o que muda depois de uma troca é ASSOCIAÇÃO (placar e cansaço também mudam)."],
                  "jogador com poucos minutos tem números instáveis.")


# ------------------------------------------------------------------------------------------------- troca que eu faria antes
SUB_EARLY = re.compile(r"(faria|teria feito|fazer|faca) (a |uma )?(substitui|troca)\w* antes|qual (substitui|troca)\w* (voce |vc )?"
                       r"(faria|teria feito)|mexeria antes|trocaria antes|(substitui|troca)\w* (que )?(faria|teria feito) antes")


def h_sub_earlier(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.reasoning import _momentum_window

    p = _players(g)
    if p.empty:
        return None
    ment = mentions(g, q)
    teams = ment or list(g.teams)
    pos = positions(g)
    out = []
    for t in teams:
        subs = _subs(g, t)
        first = min([_f(e.get("minute")) or 90 for e in subs] or [90])
        tp = p[p["team"] == t]
        st = tp[(pd.to_numeric(tp["minutes"], errors="coerce") >= 60)]
        st = st[[setor_of(pos.get((t, n), "")) not in ("goleiro", "") for n in st["player"]]]
        if st.empty:
            continue
        low = st.sort_values("rating").iloc[0]
        sect = setor_of(pos.get((t, low.player), ""))
        cand = [e for e in subs if _sector_by_name(g, t, str(e.get("player"))) == sect] or subs
        inn = cand[0].get("player") if cand else None
        when = None
        for a in range(45, int(first) - 4, 5):
            mo = _momentum_window(g, t, a, a + 10)
            if mo is not None and mo < -15:
                when = a
                break
        when = when or max(46, int(first) - 10)
        if when >= first:
            continue
        out.append(f"**{g.pt(t)}:** aos ~{when}' (a 1ª troca real foi aos {int(first)}'), tirar **{low.player}** "
                   f"({pos_pt(pos.get((t, low.player), ''))}, nota {fmt(low.rating, 1)})"
                   + (f" e pôr **{inn}**" if inn else "") + f". Objetivo: renovar {ART.get(sect, 'o setor')} quando o time já caía. "
                   f"Risco: queimar troca cedo e ficar sem opção para o fim.")
    if not out:
        return None
    return _block("a troca que eu anteciparia, por time:", out,
                  ["Escolha = titular de linha com menor nota que jogou 60+ min, substituído por quem entrou no mesmo setor; "
                   "minuto = quando a pressão do time caiu (momentum) ou 10 min antes da 1ª troca real."],
                  "decisão contrafactual (HIPÓTESE); cansaço e instrução do técnico não são medidos.")


# ------------------------------------------------------------------------------------------------- melhorar × administrar
SUBS_INTENT = re.compile(r"(substitui|troca|mexeu|mexidas)\w* .{0,50}(melhorar|administrar|segurar|proteger|fechar|manter o resultado)|"
                         r"(administrar|segurar|proteger) o resultado")


def h_subs_intent(g: Game, q: str, team: str, memory) -> Optional[str]:
    t = _focus(g, q, team)
    subs = _subs(g, t)
    if not subs:
        return None
    p = _players(g, t)
    rows, kinds = [], []
    for e in subs:
        m = _f(e.get("minute")) or 0
        inn, out = str(e.get("player")), str(e.get("related") or "")
        si, so = _sector_by_name(g, t, inn), _sector_by_name(g, t, out)
        sc = _score_at(g, m)
        lead = sc.get(t, 0) - sc.get(g.other(t), 0)
        ro = p[p["player"] == out]
        rr = _f(ro["rating"].iloc[0]) if not ro.empty else None
        if si and so:
            d = SECT_RANK.get(si, 2) - SECT_RANK.get(so, 2)
            shape = "mais ofensiva" if d > 0 else "mais defensiva" if d < 0 else "mesma função"
        else:
            shape = "função não identificada"
        if lead > 0 and (shape == "mais defensiva" or (shape == "mesma função" and m >= 75)):
            kind = "administrar o resultado"
        elif lead < 0 and shape == "mais ofensiva":
            kind = "buscar o resultado"
        elif shape == "mesma função" and rr is not None and rr < 6.6:
            kind = "corrigir desempenho"
        else:
            kind = "renovar/manter"
        kinds.append(kind)
        rows.append(f"{int(m)}' {out} ({so or '?'}, nota {fmt(rr, 1)}) → {inn} ({si or '?'}) · placar "
                    f"{sc.get(t, 0)} x {sc.get(g.other(t), 0)} · {shape} → **{kind}**")
    main = max(set(kinds), key=kinds.count)
    return _block(f"as trocas de {g.pt(t)} foram sobretudo para **{main}**.", rows,
                  ["Leitura pela troca (setor de quem sai × quem entra) e pelo placar no minuto — a intenção do técnico "
                   "não é medida; troca na mesma função com placar a favor tarde costuma ser gestão."],
                  "setor de quem entrou pela escalação/Scout; troca por lesão não aparece na fonte.")


# ------------------------------------------------------------------------------------------------- reserva que não entrou
BENCH_UNUSED = re.compile(r"(do|no) banco|banco de reservas|reservas? (que nao|disponiv)|nao (foi|foram) utilizad")


def h_bench_unused(g: Game, q: str, team: str, memory) -> Optional[str]:
    lu = g.lineups
    if lu is None or lu.empty or "is_starter" not in lu:
        return None
    p = _players(g)
    played = set(p.loc[pd.to_numeric(p["minutes"], errors="coerce").fillna(0) > 0, "player"]) if not p.empty else set()
    ment = mentions(g, q)
    teams = ment or list(g.teams)
    blocks = []
    for t in teams:
        bench = lu[(lu["team_name"] == t) & (pd.to_numeric(lu["is_starter"], errors="coerce") == 0)]
        unused = [n for n in bench["player_name"].astype(str) if n not in played]
        if not unused:
            continue
        sc = _score_at(g, 95)
        need = "ataque" if sc.get(t, 0) <= sc.get(g.other(t), 0) else "defesa"
        info = []
        lpos = dict(zip(bench["player_name"].astype(str), bench.get("position", pd.Series(dtype=str)).astype(str)))
        for n in unused:
            r = _scout_row(n, g.pt(t)) or _scout_row(n, t) or {}
            lp = lpos.get(n, "")                       # rodada 27w: a posição da ESCALAÇÃO do jogo manda no setor
            ps = lp if setor_of(lp) else str(r.get("posicao") or r.get("papel") or "")
            info.append((n, setor_of(ps), _f(r.get("qualidade")), ps))
        info_f = [x for x in info if not str(x[3]).upper().startswith("GK") and "goleir" not in str(x[3]).lower()]
        # o problema do placar manda: gol pede atacante (mesmo sem nota no Scout); só depois a qualidade
        pick = sorted([x for x in info_f if x[1] == need], key=lambda x: -(x[2] if x[2] is not None else 0)) or \
            sorted([x for x in info_f if x[2] is not None], key=lambda x: -x[2])
        lst = ", ".join(f"{n} ({pos_pt(ps) or 'posição não informada'}{', nota ' + str(int(q_)) if q_ is not None else ''})"
                        for n, _, q_, ps in info)
        txt = f"**{g.pt(t)}** — não entraram: {lst}."
        if pick:
            why = (f"nota {int(pick[0][2])} no Scout" if pick[0][2] is not None else "sem nota no Scout")
            txt += (f" Para o que o time precisava ({'gol' if need == 'ataque' else 'segurar o resultado'}), o nome mais "
                    f"indicado era **{pick[0][0]}** ({pos_pt(pick[0][3]) or 'do setor'}, {why}).")
        blocks.append(txt)
    if not blocks:
        return ("**Resposta direta:** a escalação desta fonte não traz reservas não utilizados (todos os relacionados "
                "entraram, ou a fonte não publicou o banco).")
    return _block("reservas que ficaram no banco e quem poderia mudar o cenário:", blocks,
                  ["Qualidade = nota 0–100 do Scout (temporada); a escolha depende do problema que o técnico queria "
                   "resolver — gol pede atacante, vantagem pede quem proteja."],
                  "lesão leve ou poupado não aparecem na fonte.")


# ------------------------------------------------------------------------------------------------- próximo adversário
NEXT_OPP = re.compile(r"proxim[oa] (adversario|rival|oponente)")


def h_next_opponent(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if not re.search(r"pode|poderia|deve|deveria|precisa|fazer|ganhar|vencer|explorar|como|bater|plano", fq):
        return None
    t = _focus(g, q, team)
    try:
        from src.data_hub.db import DataHubDB
        from src.squad.matchday import next_fixtures

        fx = next_fixtures(DataHubDB(), [t], limit=1)
    except Exception:                                       # noqa: BLE001
        fx = pd.DataFrame()
    from src.intelligence.lab_ai.brain import weak_defense

    nums, reading, how = weak_defense(g, t)
    if fx is None or fx.empty:
        opp, when = None, ""
    else:
        r = fx.iloc[0]
        opp = r["away"] if _fold(str(r["home"])) == _fold(t) or team_word(g, _fold(str(r["home"])).split()[0]) == t else r["home"]
        when = str(r.get("kickoff") or "")[:10]
    head = (f"o próximo adversário de {g.pt(t)} é **{opp}** ({when}). Pelo que {g.pt(t)} mostrou neste jogo, o caminho "
            f"para o {opp}: " if opp else f"não achei o próximo jogo de {g.pt(t)} no calendário; pelo que ele mostrou "
                                          f"aqui, o caminho para qualquer rival: ")
    head += (how[0][0].lower() + how[0][1:] if how else "atacar onde ele mais sofreu (abaixo)")
    plan = [f"{i}. {h}" for i, h in enumerate(how[:3], 1)]
    md = _block(head.rstrip(".") + ".", nums, reading)
    if plan:
        md += "\n\n**Plano sugerido para o próximo rival:**\n" + "\n".join(plan)
    md += ("\n\n_Limite: vulnerabilidades de UM jogo; para cruzar com o estilo do " + (opp or "rival") +
           ", abra Escalação › 🔭 Próximo jogo (usa os últimos jogos dos dois)._")
    return md


# ------------------------------------------------------------------------------------------------- e se marcasse primeiro
CF_FIRST = re.compile(r"se (o |a )?[a-z ]{2,30}(tivesse|tivessem|houvesse) (marcado|feito|aberto|saido)|se .{0,30}marcasse primeiro|"
                      r"se .{0,30}saisse na frente|se o jogo (fosse|estivesse|seguisse|ficasse) (empatado|0 a 0)")


def h_first_goal_cf(g: Game, q: str, team: str, memory) -> Optional[str]:
    tl = _lead_timeline(g)
    ment = mentions(g, q)
    if not tl:
        return None
    m0, scorer = tl[0]
    other = ment[0] if ment and ment[0] != scorer else g.other(scorer)
    ah = _minutes_ahead(g)
    facts = [f"Na realidade {g.pt(scorer)} marcou primeiro aos {int(m0)}' e ficou ~{fmt(ah.get(scorer, 0), 0)} min na frente."]
    if g.has("possession_pct"):
        facts.append(f"Posse: {g.pt(scorer)} {fmt(g.v('possession_pct', scorer), 0)}% × {fmt(g.v('possession_pct', other), 0)}% "
                     f"{g.pt(other)}; chutes {fmt(g.v('shots_total', scorer), 0)} × {fmt(g.v('shots_total', other), 0)}.")
    hyp = [f"{g.pt(scorer)} teria de assumir a iniciativa — justamente com a bola, onde "
           + (f"acertou só {fmt(g.v('pass_accuracy_pct', scorer), 0)}% dos passes" if g.has("pass_accuracy_pct") else
              "os números dele foram menores") + ": risco de perder a bola mais vezes no campo de ataque.",
           f"{g.pt(other)} poderia baixar o bloco e jogar nos contra-ataques, em vez de rodar a bola atrás do placar — "
           f"o espaço que {g.pt(scorer)} explorou em transição tenderia a diminuir.",
           "O resultado não é previsível: muda o comportamento dos dois, não a qualidade dos jogadores."]
    return _block(f"HIPÓTESE: se {g.pt(other)} marcasse primeiro, o jogo provavelmente se inverteria em quem tem a bola.",
                  facts, hyp, "cenário contrafactual montado a partir do contexto real — não é previsão.")


# ------------------------------------------------------------------------------------------------- plano para empatar
EQUAL = re.compile(r"buscar (o )?empate|(plano|como) .{0,30}(empatar|virar|reagir)|virar o jogo|buscar o resultado|"
                   r"(depois|apos) (de )?sofrer o gol")


def h_equalizer(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    if re.search(r"empatou|conseguiu empatar|fez .{0,15}empatar|(fez|fizeram|mudou|mexeu|tentou) .{0,30}para buscar", fq):
        return None
    loser = g.other(g.winner) if g.winner else None
    t = _focus(g, q, loser or team)
    o = g.other(t)
    tl = [m for m, s in _lead_timeline(g) if s == o]
    m0 = tl[0] if tl else None
    used = len(_subs(g, t))
    from src.intelligence.lab_ai.brain import weak_defense

    _, _, how = weak_defense(g, o)
    opts = []
    aer = g.v("aerials_won", t), g.v("aerials_won", o)
    if aer[0] is not None and aer[1] is not None and aer[0] >= aer[1]:
        opts.append((1.0, "B — pelos lados e na área: cruzamento e segunda trave",
                     f"ganhou {fmt(aer[0], 0)} × {fmt(aer[1], 0)} no alto", "contra-ataque nas costas dos laterais"))
    tb = g.v("touches_opp_box", t)
    if tb is not None and g.has("passes_opp_half"):
        rat = tb / max(1, g.v("passes_opp_half", t) or 1) * 100
        opts.append((1.2 if rat < 10 else .6, "A — mais gente entre linhas e na área (meia colado no atacante, lateral dando amplitude)",
                     f"só {fmt(rat, 1)} toques na área por 100 passes no campo de ataque", "perder a bola por dentro e sofrer transição"))
    acc_o = g.v("pass_accuracy_pct", o)
    if acc_o is not None and acc_o <= 72:
        opts.append((1.1, "C — pressão alta na saída do rival para roubar perto da área",
                     f"o rival acertou só {fmt(acc_o, 0)}% dos passes", "linha alta exposta a bola longa"))
    if how:
        opts.append((.8, "D — " + how[0], "onde o rival sofreu neste jogo", "ficar previsível se insistir só por ali"))
    if not opts:
        return None
    opts.sort(key=lambda x: -x[0])
    main = opts[0]
    rows = [f"**{lab}** — evidência: {ev}; risco: {risk}" for _, lab, ev, risk in opts]
    ctx = (f"{g.pt(t)} sofreu o gol aos {int(m0)}' — teve ~{max(0, 90 - int(m0))} min para reagir; usou {used} de 5 trocas."
           if m0 is not None else "")
    return _block(f"plano principal para {g.pt(t)}: **{main[1].split(' — ')[1]}** ({main[2]}).", rows,
                  [ctx] if ctx else [], "plano montado pelos números deste jogo; o técnico precisa ver se o elenco tem "
                                        "as peças (quem entra) para cada opção.")


# ------------------------------------------------------------------------------------------------- chutar de fora × entrar
SHOOT_COMB = re.compile(r"(chut|finaliz|arrisc)\w* .{0,40}de fora .{0,40}( ou | x ).{0,30}(entrar|tocando|trabalhar|tabel|penetr)|"
                        r"de longe ou (entrar|tocando)|entrar tocando")


def h_shoot_or_combine(g: Game, q: str, team: str, memory) -> Optional[str]:
    t = _focus(g, q, team)
    s = _shots_by(g, t)
    if s.empty or "x" not in s:
        return None
    ins = (s["x"] >= 102) & s["y"].between(18, 62)
    xg = pd.to_numeric(s.get("xg"), errors="coerce")
    ni, no = int(ins.sum()), int((~ins).sum())
    xi, xo = (xg[ins].mean() if ni else None), (xg[~ins].mean() if no else None)
    nums = [f"De dentro da área: {ni} chutes, xG médio {fmt(xi, 2)}", f"De fora: {no} chutes, xG médio {fmt(xo, 2)}"]
    if g.has("touches_opp_box"):
        nums.append(f"Toques na área rival: {fmt(g.v('touches_opp_box', t), 0)}")
    better_in = xi is not None and (xo is None or xi >= 2 * xo)
    direct = ("**entrar tocando** — cada chute de dentro valeu bem mais" if better_in else
              "os chutes de fora não foram muito piores — vale variar com chute de média distância")
    reading = [f"Chute de fora serve como VARIAÇÃO para tirar o bloco de dentro da área; com a defesa fechada, entrar "
               f"exige passe vertical, tabela curta e alguém atacando a área."]
    return _block(f"para {g.pt(t)}, pelos números deste jogo: {direct}.", nums, reading,
                  "o xG médio depende de onde a defesa permitiu chutar; congestionamento da área não é medido.")


# ------------------------------------------------------------------------------------------------- pontas × triangulação × dentro
THREE = re.compile(r"(pontas|pelos lados|pelas laterais|amplitude|cruzamento).{0,80}(triangula|tabela|por dentro|pelo meio|centro)|"
                   r"(por dentro|pelo meio|triangula).{0,80}(pontas|lados)")


def h_three_ways(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    m = re.search(r"defesa d[oa] ([a-z]+)", fq)
    target = team_word(g, m.group(1)) if m else None
    target = target or (mentions(g, q)[0] if mentions(g, q) else g.winner or team)
    att = g.other(target)
    from src.intelligence.lab_ai.brain import _attack_sides, _side_shots

    sh = _side_shots(g, att) or {}
    sides = _attack_sides(g, att) or {}
    p = _players(g, target)
    pos = positions(g)
    fb = p[[pos.get((target, n), "").upper() in ("RB", "LB", "RWB", "LWB") for n in p["player"]]] if not p.empty else p
    rows, sc = [], {}
    central = (sh.get("centro", 0) / sh["n"]) if sh.get("n") else None
    sc["passes por dentro"] = (central or 0) * 3
    rows.append(f"**Por dentro** — {sh.get('centro', 0)} de {sh.get('n', 0)} chutes cedidos saíram do meio da área"
                if sh.get("n") else "**Por dentro** — sem mapa de chutes para medir o miolo")
    drib_fb = int(col(fb, "dribbled_past").sum()) if not fb.empty else 0
    aer = g.v("aerials_won", target), g.v("aerials_won", att)
    side_txt = ", ".join(f"{k} {fmt(v, 0)}%" for k, v in sides.items()) if sides else "corredores não informados"
    sc["jogo pelas pontas"] = drib_fb * .5 + (1 if aer[0] is not None and aer[1] is not None and aer[1] > aer[0] else 0) + \
        (max(sides.values()) / 100 if sides else 0)
    rows.append(f"**Pelas pontas** — laterais/alas de {g.pt(target)} driblados {drib_fb}x; aéreo {fmt(aer[0], 0)} × "
                f"{fmt(aer[1], 0)}; ataque do rival por corredor: {side_txt}")
    sc["triangulações"] = .4 if g.has("crosses_accurate") else .3
    tri = one_twos(g) if g.has_events else None
    if tri:
        sc["triangulações"] = .3 + min(.6, tri.get(g.other(target), 0) / 20)
        rows.append("**Triangulações** — tabelas (A→B→A em até 10 s) pelos lances: " +
                    " · ".join(f"{g.pt(t)} {n}" for t, n in tri.items()))
    else:
        rows.append("**Triangulações** — sem lances não dá para contar combinações (passe-devolução, terceiro homem): "
                    "opção plausível, mas sem evidência medida neste jogo")
    best = max(sc, key=sc.get)
    alt = sorted(sc, key=sc.get, reverse=True)[1]
    return _block(f"para desmontar a defesa de {g.pt(target)}, a opção mais sustentada pelos números é **{best}**; "
                  f"alternativa: {alt}.", rows,
                  ["Risco: insistir só num caminho deixa o ataque previsível — a alternativa serve para quando o rival "
                   "fechar a primeira."], "comparação pelo que a defesa cedeu neste jogo; confiança moderada.")


# ------------------------------------------------------------------------------------------------- posse → chances
P2C = re.compile(r"transformar (a |os |essa |esses |seus )?(posse|\d+ ?% de posse|dominio).{0,40}(em )?(mais )?(chances|oportunidades|"
                 r"gols|perigo)|posse .{0,25}em (mais )?(chances|oportunidades)")


def h_poss_to_chances(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not g.has("possession_pct"):
        return None
    ment = mentions(g, q)
    t = ment[0] if ment else max(g.teams, key=lambda x: g.v("possession_pct", x) or 0)
    o = g.other(t)
    funnel = []
    for k, lab in (("possession_pct", "posse %"), ("passes_opp_half", "passes no campo de ataque"),
                   ("touches_opp_box", "toques na área"), ("shots_total", "finalizações"), ("xg", "xG")):
        if g.has(k):
            funnel.append((k, lab, g.v(k, t), g.v(k, o)))
    nums = [f"{lab}: {g.pt(t)} {fmt(a)} × {fmt(b)} {g.pt(o)}" for _, lab, a, b in funnel]
    steps = {}
    if g.has("passes_opp_half") and g.has("touches_opp_box"):
        steps["entrar na área"] = (g.v("touches_opp_box", t) / max(1, g.v("passes_opp_half", t))) / \
            max(1e-9, g.v("touches_opp_box", o) / max(1, g.v("passes_opp_half", o)))
    if g.has("touches_opp_box") and g.has("shots_total"):
        steps["finalizar"] = (g.v("shots_total", t) / max(1, g.v("touches_opp_box", t))) / \
            max(1e-9, g.v("shots_total", o) / max(1, g.v("touches_opp_box", o)))
    if g.has("shots_total") and g.has("xg"):
        steps["qualidade do chute"] = (g.v("xg", t) / max(1, g.v("shots_total", t))) / \
            max(1e-9, g.v("xg", o) / max(1, g.v("shots_total", o)))
    if not steps:
        return None
    neck = min(steps, key=steps.get)
    fix = {"entrar na área": ["acelerar o passe vertical quando o meio rival estiver desorganizado",
                              "atacante de ruptura e um segundo homem atacando a área (não só o centroavante)",
                              "superioridade num lado para liberar infiltração por dentro"],
           "finalizar": ["finalizar mais cedo dentro da área, sem o passe a mais", "cruzamento rasteiro para trás (cutback)"],
           "qualidade do chute": ["trabalhar até o chute de dentro da área em vez de arriscar de longe",
                                  "ocupar a pequena área e o segundo pau nos cruzamentos"]}[neck]
    reading = [f"Funil (por unidade, contra o rival = 1,00): " + "; ".join(f"{k} {fmt(v, 2)}" for k, v in steps.items())
               + f" → o gargalo de {g.pt(t)} foi **{neck}**."]
    return _block(f"{g.pt(t)} precisava transformar circulação em penetração — o gargalo foi **{neck}**.",
                  nums, reading + [f"Ajuste {i}: {x}." for i, x in enumerate(fix, 1)],
                  "não dá para dizer qual mecanismo falhou em cada lance sem os lances; o funil mostra ONDE a posse parou.")


# ------------------------------------------------------------------------------------------------- placar representa?
FAIR = re.compile(r"placar .{0,30}(representa|reflete|justo|condiz|traduz)|resultado (foi )?(justo|merecido|condiz)|"
                  r"refletiu o (jogo|que aconteceu)")


def h_fair_result(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not g.has("xg"):
        return None
    from src.intelligence.lab_ai.reasoning import win_probabilities

    a, b = g.teams
    nums = [f"xG {fmt(g.v('xg', a))} × {fmt(g.v('xg', b))}"]
    for k, lab in (("big_chances", "grandes chances"), ("shots_on_target", "chutes no gol"), ("touches_opp_box", "toques na área")):
        if g.has(k):
            nums.append(f"{lab} {fmt(g.v(k, a), 0)} × {fmt(g.v(k, b), 0)}")
    wp = win_probabilities(g)
    if wp:
        from src.intelligence.lab_ai.reasoning import wp_line

        nums.append("repetindo as mesmas chances: " + wp_line(g, wp))
    best = a if g.v("xg", a) > g.v("xg", b) else b
    diff = abs(g.v("xg", a) - g.v("xg", b))
    if g.winner == best and diff >= .8:
        v = "sim, com folga: o vencedor criou bem mais"
    elif g.winner == best:
        v = "em boa parte sim: o vencedor criou mais, mas a diferença foi pequena — um empate também seria coerente"
    elif g.winner is None:
        v = "o empate é coerente" if diff < .5 else f"o empate esconde que {g.pt(best)} criou mais"
    else:
        v = f"não muito: {g.pt(best)} criou mais e não venceu"
    return _block(f"{g.score()} — {v}.", nums, [], "xG mede a qualidade das chances, não o jogo inteiro; um jogo é amostra pequena.")


# ------------------------------------------------------------------------------------------------- execução do plano
PLAN_EXEC = re.compile(r"executar (o |seu )?plano|dificuldade (para|em) (executar|impor)|impor (melhor )?(o |seu )?(estilo|jogo)|"
                       r"plano de jogo .{0,30}(funcionou|deu certo|dificuldade)|conseguiu impor")


def h_plan_exec(g: Game, q: str, team: str, memory) -> Optional[str]:
    if not g.has("possession_pct"):
        return None
    rows, trouble = [], {}
    for t in g.teams:
        o = g.other(t)
        pos = g.v("possession_pct", t)
        plan = "propor o jogo com a bola" if pos >= 55 else "reagir: defender e sair em transição" if pos <= 45 else "jogo misto"
        xs = (g.v("xg", t) or 0) / max(1e-9, (g.v("xg", t) or 0) + (g.v("xg", o) or 0)) if g.has("xg") else .5
        if pos >= 55:
            ok = xs >= .5
            ev = f"{fmt(pos, 0)}% de posse virou {fmt(100 * xs, 0)}% do xG"
        elif pos <= 45:
            ok = (g.v("xg", o) or 9) <= 1.0 and xs >= .45
            ev = f"cedeu xG {fmt(g.v('xg', o))} e ficou com {fmt(100 * xs, 0)}% do xG com {fmt(pos, 0)}% de posse"
        else:
            ok = xs >= .5
            ev = f"{fmt(100 * xs, 0)}% do xG"
        trouble[t] = 0 if ok else 1 + abs(.5 - xs)
        rows.append(f"**{g.pt(t)}** — plano aparente (HIPÓTESE pelos números): {plan}; execução: {ev} → "
                    f"{'funcionou' if ok else 'teve dificuldade'}")
    worst = max(trouble, key=trouble.get)
    if trouble[worst] == 0:
        return _block("os dois executaram razoavelmente o que pareciam querer.", rows, [], None)
    return _block(f"**{g.pt(worst)}** teve mais dificuldade para executar o plano.", rows,
                  ["O plano de cada técnico não é informado pela fonte: é inferido pela posse e conferido pelo que cada "
                   "um produziu e cedeu."], "contexto do placar (quem esteve na frente) também empurra a posse.")


# ------------------------------------------------------------------------------------------------- construção do rival
BUILD = re.compile(r"construcao (de jogo )?(deles|do|da|dele)|saida de bola (deles|do|da|dele)|neutralizar a (construcao|saida)|"
                   r"(parar|anular|travar) a (construcao|saida)")


def h_build_up(g: Game, q: str, team: str, memory) -> Optional[str]:
    ment = mentions(g, q)
    target = ment[-1] if len(ment) >= 2 else (ment[0] if ment and not re.search(r"deles", _fold(q)) else g.other(ment[0])
                                              if ment else g.other(team))
    p = _players(g, target)
    if p.empty or not has_col(p, "accurate_passes"):
        return None
    nums = []
    if g.has("passes_own_half"):
        nums.append(f"Passes no próprio campo: {fmt(g.v('passes_own_half', target), 0)} · no campo de ataque: "
                    f"{fmt(g.v('passes_opp_half', target), 0)}")
    lb = has_col(p, "long_balls_accurate_total")
    if lb:
        tot, ok = col(p, "long_balls_accurate_total").sum(), col(p, "long_balls_accurate").sum()
        nums.append(f"Bolas longas: {int(ok)} de {int(tot)} ({fmt(100 * ok / tot, 0) if tot else '—'}%)")
    top = p.loc[col(p, "accurate_passes").sort_values(ascending=False).index[:3]]
    nums.append("Quem mais passa: " + "; ".join(
        f"{r.player} {int(col(top, 'accurate_passes')[i])}/{int(col(top, 'accurate_passes_total')[i])}" for i, r in top.iterrows()))
    lbk = p.loc[col(p, "line_breaking_passes").idxmax()] if has_col(p, "line_breaking_passes") else None
    pos = positions(g)
    plan = [f"Pressionar **{top.iloc[0].player}** ({pos_pt(pos.get((target, top.iloc[0].player), ''))}) na recepção, com "
            f"cobertura atrás de quem sai — ele é o primeiro passe da saída."]
    if lbk is not None and col(p, "line_breaking_passes").max() >= 3:
        plan.append(f"Fechar a linha de passe de **{lbk.player}** ({int(col(p, 'line_breaking_passes').max())} passes que "
                    f"quebram linhas): marcação por dentro, orientando o jogo para o lado.")
    if lb and col(p, "long_balls_accurate_total").sum():
        acc = col(p, "long_balls_accurate").sum() / col(p, "long_balls_accurate_total").sum()
        plan.append("Forçar a bola longa: eles acertam pouco no lançamento." if acc < .45 else
                    "Cuidado ao forçar a bola longa: eles acertam bem o lançamento — proteger a segunda bola.")
    return _block(f"para neutralizar a construção de {g.pt(target)}:", nums, plan,
                  "sem lances não dá para ver a estrutura da saída (com 3, com 2) nem os gatilhos de pressão; o plano usa "
                  "quem passa e como.")


STAT_RANK = re.compile(r"^(quem|qual jogador|que jogador|quais jogadores)\b.{0,30}\b(mais|menos)\b")


def h_stat_rank(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'quem fez mais desarmes / passes que rasgam linhas?' → ranking por jogador (não a posse do time)."""
    from src.intelligence.lab_ai.brain import STAT_COLS, h_stat_rank as H

    fq = _fold(q)
    if not any(re.search(pat, fq) for pat, _, _ in STAT_COLS) or re.search(r"\b(time|equipe)\b", fq):
        return None
    return H(g, q, team, memory)


# ------------------------------------------------------------------------------------------------- r28o: trocas num minuto
SUBS_AT = re.compile(r"(substitui|troca|mexid|mexer|mexeria|alterac|mudanc)\w*.{0,60}?\b(aos|ao|no|nos|com|ate o|perto dos?|"
                     r"por volta dos?)\s*(\d{2,3})\s*('|min|minutos?|\b)|\b(aos|no minuto|por volta dos?)\s*(\d{2,3})"
                     r"\s*(minutos?|')?.{0,40}(substitu|troca|mexe|mexeria|tiraria|colocaria|poria)")


def _minute_asked(q: str) -> Optional[int]:
    m = SUBS_AT.search(_fold(q))
    if not m:
        return None
    v = m.group(3) or m.group(6)
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if 1 <= n <= 120 else None


def _form_until(g: Game, team: str, minute: int) -> pd.DataFrame:
    """Contribuição de cada jogador ATÉ o minuto pedido (só os lances que já tinham acontecido)."""
    ev = g.events
    d = ev[(ev["team_name"] == team) & (pd.to_numeric(ev["minute"], errors="coerce") < minute)
           & (pd.to_numeric(ev.get("period"), errors="coerce").fillna(1) <= 4)]
    rows = []
    for name, e in d.groupby("player_name"):
        t = e["type_name"]
        passes = e[t == "Pass"]
        bad = int(passes["pass_outcome_name"].notna().sum()) if "pass_outcome_name" in e else 0
        ok = len(passes) - bad
        lost = int(t.isin(["Dispossessed", "Miscontrol"]).sum())
        dfn = int(t.isin(["Interception", "Ball Recovery", "Block", "Clearance"]).sum()) + int(
            ((t == "Duel") & e.get("duel_outcome_name", pd.Series(index=e.index, dtype=object)).astype(str)
             .str.contains("Won|Success", na=False)).sum())
        shots = e[t == "Shot"]
        xg = float(pd.to_numeric(shots.get("shot_statsbomb_xg"), errors="coerce").fillna(0).sum()) if len(shots) else 0.0
        kp = int(passes.get("pass_shot_assist", pd.Series(dtype=object)).fillna(False).astype(bool).sum()) \
            if "pass_shot_assist" in passes else 0
        drb = int(((t == "Dribble") & e.get("dribble_outcome_name", pd.Series(index=e.index, dtype=object))
                   .astype(str).eq("Complete")).sum())
        score = ok * .03 - bad * .07 - lost * .12 + dfn * .12 + len(shots) * .1 + xg * 1.5 + kp * .25 + drb * .1
        rows.append({"player": name, "ok": ok, "bad": bad, "lost": lost, "def": dfn, "shots": len(shots), "xg": xg,
                     "kp": kp, "drb": drb, "score": score, "acoes": len(e)})
    return pd.DataFrame(rows)


def h_subs_at(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'quais substituições você faria aos 65?' — recomendação com o que se sabia NAQUELE minuto: placar, quem estava
    mal até ali, quem ainda estava no banco. (Antes devolvia a lista de impacto das trocas do jogo inteiro.)"""
    m = _minute_asked(q)
    if m is None:
        return None
    pos = positions(g)
    ment = mentions(g, q)
    teams = ment or list(g.teams)
    goals = [e for e in g.timeline if e.get("type") == "Goal" and (_f(e.get("minute")) or 0) <= m]
    sc = {t: sum(1 for e in goals if e.get("team") == t) for t in g.teams}
    out, reading = [], []
    for t in teams:
        o = g.other(t)
        subs = _subs(g, t)
        done = [e for e in subs if (_f(e.get("minute")) or 999) <= m]
        later = [e for e in subs if (_f(e.get("minute")) or 0) > m]
        on = set()
        if g.has_events and g.events is not None:
            xi = g.events[(g.events["type_name"] == "Starting XI") & (g.events["team_name"] == t)]
            played = g.events[(g.events["team_name"] == t) & (pd.to_numeric(g.events["minute"], errors="coerce") < m)]
            on = set(played["player_name"].dropna())
        else:
            p = _players(g, t)
            on = set(p["player"]) if not p.empty else set()
        on -= {str(e.get("related")) for e in done}
        on -= {str(e.get("player")) for e in later}
        on -= {str(e.get("player")) for e in done}        # quem acabou de entrar não sai de novo
        state = ("perdendo" if sc[t] < sc[o] else "ganhando" if sc[t] > sc[o] else "empatando")
        left = max(0, (5 if m <= 90 else 6) - len(done))
        head = (f"**{g.pt(t)}** ({state} por {sc[t]} x {sc[o]} aos {m}', {len(done)} troca(s) feita(s), {left} disponível(is))")
        if g.has_events and g.events is not None:
            f = _form_until(g, t, m)
            f = f[f["player"].isin(on)]
            f = f[[setor_of(pos.get((t, n), "")) not in ("goleiro",) for n in f["player"]]]
        else:
            p = _players(g, t)
            f = p[p["player"].isin(on)].rename(columns={"rating": "score"}) if not p.empty and "rating" in p else pd.DataFrame()
        if f.empty:
            continue
        f = f.assign(_set=[setor_of(pos.get((t, n), "")) or _sector_by_name(g, t, n) for n in f["player"]])
        bench = [str(e.get("player")) for e in later]
        bench_set = {b: _sector_by_name(g, t, b) for b in bench}
        want = ["ataque", "meio"] if state == "perdendo" else (["defesa", "meio"] if state == "ganhando" else ["meio", "ataque"])
        picks, used_in = [], set()
        for setor in want + ["defesa", "meio", "ataque"]:
            if len(picks) >= min(2, left):
                break
            cand = f[(f["_set"] == setor) & ~f["player"].isin([p_[0] for p_ in picks])].sort_values("score")
            if cand.empty:
                continue
            r = cand.iloc[0]
            if len(f[f["_set"] == setor]) >= 2 and r.score >= f[f["_set"] == setor]["score"].median():
                continue
            inn = next((b for b, sct in bench_set.items() if sct == setor and b not in used_in), None)
            if inn is None and state == "perdendo":
                inn = next((b for b, sct in bench_set.items() if sct == "ataque" and b not in used_in), None)
            if inn:
                used_in.add(inn)
            why = []
            if "bad" in r and (r.ok + r.bad) >= 8:
                why.append(f"{int(r.ok)}/{int(r.ok + r.bad)} passes certos")
            if "lost" in r and r.lost:
                why.append(f"{int(r.lost)} perda(s) de bola")
            if "def" in r and setor != "ataque":
                why.append(f"{int(r['def'])} ação(ões) defensiva(s)")
            if "shots" in r and setor == "ataque":
                why.append(f"{int(r.shots)} chute(s), xG {fmt(r.xg, 2)}")
            picks.append((r.player, setor, inn, why))
        lines = []
        for name, setor, inn, why in picks:
            lines.append(f"sai **{name}** ({pos_pt(pos.get((t, name), '')) or setor}) — até ali: {', '.join(why) or 'pouca participação'}"
                         + (f" · entra **{inn}** (mesmo setor, ainda no banco aos {m}')" if inn else
                            " · entra um reserva do mesmo setor (a fonte não lista o banco completo)"))
        goal = {"perdendo": "mais gente perto da área e um passe a mais no último terço",
                "ganhando": "pernas novas para pressionar e proteger o corredor que mais sofreu",
                "empatando": "renovar o meio para não perder o controle e ganhar profundidade"}[state]
        out.append(head + ": " + ("; ".join(lines) if lines else "manteria o time — ninguém destoava no setor até ali")
                   + f". Objetivo: {goal}.")
        if later:
            reading.append(f"O que o técnico do {g.pt(t)} fez depois: " + "; ".join(
                f"{int(_f(e.get('minute')) or 0)}' {e.get('player')} no lugar de {e.get('related')}" for e in later[:4]) + ".")
    if not out:
        return None
    return _block(f"o que eu mudaria aos {m}', com o que se sabia naquele momento:", out, reading,
                  "recomendação (hipótese) feita só com os lances ATÉ o minuto pedido; cansaço, cartão a cumprir e "
                  "instrução do técnico não são medidos.")


OVERRIDES = [
    (SUBS_AT, h_subs_at), (STAT_RANK, h_stat_rank), (CF_FIRST, h_first_goal_cf), (NEXT_OPP, h_next_opponent), (BENCH_UNUSED, h_bench_unused),
    (SUB_EARLY, h_sub_earlier), (SUBS_INTENT, h_subs_intent), (SUBS_IMPACT, h_subs_impact),
    (EQUAL, h_equalizer), (SHOOT_COMB, h_shoot_or_combine), (THREE, h_three_ways), (P2C, h_poss_to_chances),
    (FAIR, h_fair_result), (PLAN_EXEC, h_plan_exec), (BUILD, h_build_up), (COSTLY, h_costly_error),
    (GAP, h_numbers_vs_output), (PATTERN, h_pattern), (HIDDEN, h_hidden_problem), (CHANGE_MORE, h_change_more),
    (GOOD_BAD, h_good_bad), (PASS_CREATION, h_pass_creation), (OFF_EFF, h_off_eff), (POS_CMP, h_position_compare),
    (SECTOR, h_sector_difficulty), (PLAYER_DIFF, h_player_diff), (CONTROL, h_control),
]


def one_twos(g: Game) -> Optional[Dict[str, int]]:
    """Tabelas pelos lances: passe certo A→B seguido de passe certo B→A do mesmo time em até 10 s (sem pênaltis)."""
    df = g.events
    if df is None or df.empty or "pass_recipient_name" not in df:
        return None
    d = df[(df["type_name"] == "Pass") & df["pass_outcome_name"].isna() & (df["period"].fillna(1) <= 4)]
    d = d.assign(t=d["minute"].astype(float) * 60 + d["second"].astype(float)).sort_values(["period", "t"])
    out = {t: 0 for t in g.teams}
    for team, part in d.groupby("team_name"):
        rows = list(zip(part["period"], part["t"], part["player_name"], part["pass_recipient_name"]))
        for i, (per, t0, a, b) in enumerate(rows):
            for per2, t1, a2, b2 in rows[i + 1:i + 3]:
                if per2 != per or t1 - t0 > 10:
                    break
                if a2 == b and b2 == a:
                    out[team] = out.get(team, 0) + 1
                    break
    return out
