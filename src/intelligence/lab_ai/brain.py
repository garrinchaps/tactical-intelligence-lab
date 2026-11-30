"""
Rodada 27n — O CÉREBRO do Assistente: entende a intenção (intent.py) e responde com uma análise PRÓPRIA para cada tipo
de pergunta, usando os números do jogo aberto e, quando precisa, a base inteira (jogos anteriores do time).

Cada resposta segue o mesmo esqueleto de analista: resposta direta → o que os números mostram → leitura → o que fazer →
limite (o que a fonte não mede). Lacuna aparece como lacuna; nada é inventado.

Memória da conversa (`memory`): última intenção e último time — "detalhe isso", "dê um veredito", "e o outro time?"
continuam o assunto anterior.
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from src.intelligence.lab_ai import intent as INTENT
from src.intelligence.lab_ai import reasoning as R
from src.intelligence.lab_ai.reasoning import Game, _block, _f, _fold, fmt, minute

MIN_CONF = 0.55
SKIP = {"estatistica", "calendario"}        # o roteador/analista atual já resolve bem (ranking e calendário)
STOP = set("o a os as de do da dos das e em no na nos nas um uma que quem qual como foi jogou jogo partida time "
           "deveria poderia fez faz por porque pq se ele ela isso esse essa nesse nessa nesta neste com para pra mais "
           "menos melhor pior bem mal hoje ontem contra x vs sobre seu sua teve tem ter atuacao desempenho analise".split())


# ------------------------------------------------------------------------------------------------- quem é o alvo
def _sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def named_teams(g: Game, question: str) -> List[str]:
    """Times citados — tolera erro de digitação ('esztudiantes') e o nome traduzido."""
    words = [w for w in re.sub(r"[^a-z0-9 ]", " ", _fold(question)).split() if len(w) >= 4]
    out = []
    for t in g.teams:
        tw = [w for w in re.sub(r"[^a-z0-9 ]", " ", _fold(t) + " " + _fold(g.pt(t))).split() if len(w) >= 4
              and w not in {"club", "clube", "futbol", "football", "sport", "esporte", "associacao", "plata"}]
        if any(_sim(a, b) >= .8 for a in words for b in tw):
            out.append(t)
    return out


def coach_team(g: Game, question: str) -> Tuple[Optional[str], Optional[str]]:
    """'o que o Abel Ferreira fez…' → (time do Abel, nome do técnico) pela escalação do jogo."""
    lu = g.lineups
    if lu is None or lu.empty or "coach" not in lu:
        return None, None
    fq = _fold(question)
    words = [w for w in re.sub(r"[^a-z ]", " ", fq).split() if len(w) >= 4]
    for t, c in lu[["team_name", "coach"]].dropna().drop_duplicates().itertuples(index=False):
        parts = [w for w in re.sub(r"[^a-z ]", " ", _fold(c)).split() if len(w) >= 4]
        if parts and any(_sim(a, b) >= .82 for a in words for b in parts):
            return t, str(c)
    return None, None


def team_coach(g: Game, team: str) -> Optional[str]:
    lu = g.lineups
    if lu is None or lu.empty or "coach" not in lu:
        return None
    v = lu.loc[lu["team_name"] == team, "coach"].dropna()
    v = v[v.astype(str).str.strip() != ""]
    return str(v.iloc[0]) if not v.empty else None


def pick_team(g: Game, question: str, focus: str, memory: Optional[Dict[str, Any]], default: str = "loser") -> str:
    named = named_teams(g, question)
    if len(named) == 1:
        return named[0]
    ct, _ = coach_team(g, question)
    if ct in g.teams:
        return ct
    mem_team = (memory or {}).get("team")
    if mem_team in g.teams and re.search(r"\b(ele|eles|dele|deles|isso|esse time|o time)\b", _fold(question)):
        return mem_team
    if focus in g.teams:
        return focus
    if default == "loser" and g.winner:
        return g.other(g.winner)
    if default == "winner" and g.winner:
        return g.winner
    if g.has("xg"):
        return min(g.teams, key=lambda t: g.v("xg", t)) if default == "loser" else max(g.teams, key=lambda t: g.v("xg", t))
    return g.home


def _players(g: Game, team: Optional[str] = None) -> pd.DataFrame:
    p = g.players
    if p is None or p.empty:
        return pd.DataFrame()
    p = p.copy()
    p["minutes"] = pd.to_numeric(p.get("minutes"), errors="coerce")
    p["rating"] = pd.to_numeric(p.get("rating"), errors="coerce")
    return p[p["team"] == team] if team else p


def _num(p: pd.DataFrame, key: str) -> pd.Series:
    return pd.to_numeric(p[key], errors="coerce").fillna(0) if key in p else pd.Series(0, index=p.index)


def _pos_map(g: Game) -> Dict[str, str]:
    lu = g.lineups
    if lu is None or lu.empty or "position" not in lu:
        return {}
    return {str(r.player_name): str(r.position or "") for r in lu.itertuples(index=False)}


# ------------------------------------------------------------------------------------------------- gols
def h_goals(g: Game, q: str, team: str, memory) -> Optional[str]:
    goals = sorted([e for e in g.timeline if e.get("type") == "Goal"], key=lambda e: _f(e.get("minute")) or 999)
    if not goals:
        if (g.hs or 0) + (g.as_ or 0) == 0 and g.hs is not None:
            return f"**Resposta direta:** não houve gols — {g.score()}."
        return (f"**Resposta direta:** o placar foi {g.score()}, mas a fonte deste jogo não registrou quem marcou nem o "
                f"minuto dos gols.")
    s = g.shots if g.shots is not None else pd.DataFrame()
    rows, sh, sa = [], 0, 0
    SIT = {"RegularPlay": "jogada trabalhada", "FastBreak": "contra-ataque", "SetPiece": "bola parada",
           "FromCorner": "escanteio", "Penalty": "pênalti", "FreeKick": "falta", "ThrowInSetPiece": "lateral"}
    for e in goals:
        if e.get("team") == g.home:
            sh += 1
        elif e.get("team") == g.away:
            sa += 1
        bits = [f"**{minute(e.get('minute')) or 'minuto não informado'}** — {e.get('player') or 'autor não informado pela fonte'}"
                f" ({g.pt(e.get('team') or '')})"]
        rel = str(e.get("related") or "").strip()
        if rel and rel.lower() not in ("none", "nan"):
            bits.append("assistência: " + re.sub(r"(?i)^assist(ência)? (by|de)\s*", "", rel))
        if not s.empty and "minute" in s:
            m = pd.to_numeric(s["minute"], errors="coerce")
            hit = s[(m.sub(_f(e.get("minute")) or -99).abs() <= 1) & (s["team_name"] == e.get("team"))]
            if "outcome" in hit:
                hit = hit[hit["outcome"].astype(str).str.contains("Goal|Gol", case=False, na=False)] if \
                    hit["outcome"].astype(str).str.contains("Goal|Gol", case=False, na=False).any() else hit
            if not hit.empty:
                h = hit.iloc[0]
                sit = SIT.get(str(h.get("situation") or ""), "")
                body = {"Header": "de cabeça", "LeftFoot": "de pé esquerdo", "RightFoot": "de pé direito"}.get(
                    str(h.get("shot_type") or ""), "")
                xg = _f(h.get("xg"))
                inside = _f(h.get("x")) is not None and _f(h.get("x")) >= 102
                extra = ", ".join(x for x in (sit, body, "de dentro da área" if inside else ("de fora da área" if _f(h.get("x"))
                                                                                            else ""),
                                              f"chance de {xg * 100:.0f}% (xG {fmt(xg)})" if xg is not None else "") if x)
                if extra:
                    bits.append(extra)
        bits.append(f"placar {sh} x {sa}")
        rows.append(" · ".join(bits))
    first = goals[0]
    direct = f"{len(goals)} gol(s) em {g.score()}; o primeiro foi de {first.get('player') or '—'} aos {minute(first.get('minute'))}."
    return _block(direct, rows, [], "minuto e autor como a fonte registra; a situação (contra-ataque, bola parada) e o xG vêm "
                  "do mapa de chutes quando existe.")


# ------------------------------------------------------------------------------------------------- jogador
def find_player(g: Game, q: str) -> Tuple[Optional[pd.Series], List[str], List[str]]:
    """(linha do jogador, palavras procuradas, nomes parecidos)."""
    p = _players(g)
    names = list(p["player"].dropna().astype(str)) if not p.empty else []
    lu = g.lineups
    if lu is not None and not lu.empty:
        names += [n for n in lu["player_name"].dropna().astype(str) if n not in names]
    words = [w for w in re.sub(r"[^a-z ]", " ", _fold(q)).split() if len(w) >= 3 and w not in STOP]
    tnames = {w for t in g.teams for w in re.sub(r"[^a-z ]", " ", _fold(t) + " " + _fold(g.pt(t))).split()}
    words = [w for w in words if not any(_sim(w, t) >= .8 for t in tnames)]
    if not words or not names:
        return None, words, []
    best, score = None, 0.0
    for n in names:
        parts = re.sub(r"[^a-z ]", " ", _fold(n)).split()
        sc = max((_sim(w, x) for w in words for x in parts if len(x) >= 3), default=0)
        if sc > score:
            best, score = n, sc
    if best and score >= .8:
        row = p[p["player"] == best].iloc[0] if not p.empty and (p["player"] == best).any() else pd.Series({"player": best})
        return row, words, []
    close = difflib.get_close_matches(" ".join(words), names, n=4, cutoff=.4)
    return None, words, close


def h_player(g: Game, q: str, team: str, memory) -> Optional[str]:
    row, words, close = find_player(g, q)
    if row is None:
        generic = {"lateral", "zagueiro", "zagueiros", "goleiro", "atacante", "atacantes", "meia", "meias", "volante",
                   "volantes", "ponta", "pontas", "centroavante", "camisa", "titular", "titulares", "reserva", "reservas",
                   "banco", "equipe", "defesa", "ataque", "jogador", "jogadores", "elenco", "direito", "esquerdo", "time"}
        if not words or all(w in generic or w.isdigit() for w in words):
            return None
        txt = (f"**Resposta direta:** não encontrei **{' '.join(words)}** entre os relacionados de {g.score()} — "
               f"ele não jogou esta partida (ou a fonte escreve o nome de outro jeito).")
        if close:
            txt += "\n\nNomes parecidos neste jogo: " + ", ".join(f"**{c}**" for c in close) + "."
        return txt
    name = str(row.get("player"))
    if pd.isna(row.get("minutes")) if "minutes" in row else True:
        lu = g.lineups
        st = None
        if lu is not None and not lu.empty and (lu["player_name"] == name).any():
            st = lu.loc[lu["player_name"] == name].iloc[0]
        if st is not None and int(_f(st.get("is_starter")) or 0) == 0:
            return f"**Resposta direta:** **{name}** ficou no banco e não entrou em {g.score()} — não há atuação para avaliar."
        if st is None and "minutes" not in row:
            return f"**Resposta direta:** **{name}** aparece na escalação, mas a fonte não trouxe os números dele neste jogo."
    from src.intelligence.player_line import player_summary

    d = {k: v for k, v in row.to_dict().items() if not (isinstance(v, float) and pd.isna(v))}
    d.update(jogador=name, minutos=d.get("minutes"), nota=d.get("rating"))
    txt = player_summary(d, g.pt(str(row.get("team") or "")))
    tp = _players(g, row.get("team"))
    tp = tp[tp["minutes"].fillna(0) >= 20].dropna(subset=["rating"]).sort_values("rating", ascending=False)
    if not tp.empty and name in set(tp["player"]):
        pos = list(tp["player"]).index(name) + 1
        txt += f"\n\n_Na nota da fonte, foi o {pos}º de {len(tp)} do {g.pt(str(row.get('team')))} com 20+ minutos._"
    return txt


def h_best(g: Game, q: str, team: str, memory) -> Optional[str]:
    p = _players(g)
    if p.empty or p["rating"].isna().all():
        return None
    p = p[p["minutes"].fillna(0) >= 20].dropna(subset=["rating"])
    worst = bool(re.search(r"\bpior", _fold(q)))
    named = named_teams(g, q)
    if len(named) == 1:
        p = p[p["team"] == named[0]]
    p = p.sort_values("rating", ascending=worst)
    if p.empty:
        return None
    top = p.iloc[0]
    rows = [f"{r.player} ({g.pt(r.team)}) — nota {fmt(r.rating, 1)} em {fmt(r.minutes, 0)} min" for r in p.head(5).itertuples()]
    from src.intelligence.player_line import player_summary

    d = {k: v for k, v in top.to_dict().items() if not (isinstance(v, float) and pd.isna(v))}
    d.update(jogador=top["player"], minutos=d.get("minutes"), nota=d.get("rating"))
    return (f"**Resposta direta:** {'o pior' if worst else 'o melhor'} em campo pela nota foi **{top['player']}** "
            f"({g.pt(top['team'])}, {fmt(top['rating'], 1)}).\n\n**Ranking:**\n" + "\n".join(f"- {r}" for r in rows)
            + "\n\n" + player_summary(d, g.pt(top["team"]))
            + "\n\n_Limite: nota da fonte (FotMob), só quem jogou 20+ minutos._")


# ------------------------------------------------------------------------------------------------- comparações do time
CMP = [  # chave, rótulo, maior é melhor?, peso
    ("xg", "xG (qualidade das chances)", True, 3), ("big_chances", "grandes chances", True, 3),
    ("shots_on_target", "chutes no gol", True, 2), ("shots_inside_box", "chutes de dentro da área", True, 2),
    ("passes_opp_half", "passes no campo de ataque", True, 1.5), ("pass_accuracy_pct", "precisão de passe (%)", True, 1),
    ("duels_won", "duelos ganhos", True, 1.5), ("aerials_won", "duelos aéreos ganhos", True, 1),
    ("tackles_won", "desarmes certos", True, 1), ("interceptions", "interceptações", True, .8),
    ("corners", "escanteios", True, .6), ("fouls", "faltas cometidas", False, .6), ("yellow_cards", "amarelos", False, .5),
]


def deficits(g: Game, team: str) -> List[Tuple[float, str]]:
    o = g.other(team)
    out = []
    for key, lab, up, w in CMP:
        if not g.has(key):
            continue
        a, b = g.v(key, team), g.v(key, o)
        worse = (a < b) if up else (a > b)
        if not worse or a == b:
            continue
        gap = abs(a - b) / max(abs(a), abs(b), 1)
        out.append((w * gap, f"{lab}: {fmt(a)} × {fmt(b)} de {g.pt(o)}"))
    return sorted(out, key=lambda x: -x[0])


def strengths(g: Game, team: str) -> List[Tuple[float, str]]:
    o = g.other(team)
    out = []
    for key, lab, up, w in CMP:
        if not g.has(key):
            continue
        a, b = g.v(key, team), g.v(key, o)
        better = (a > b) if up else (a < b)
        if better and a != b:
            out.append((w * abs(a - b) / max(abs(a), abs(b), 1), f"{lab}: {fmt(a)} × {fmt(b)}"))
    return sorted(out, key=lambda x: -x[0])


def _conceded_goals(g: Game, team: str) -> List[str]:
    o = g.other(team)
    s = g.shots
    out = []
    for e in [e for e in g.timeline if e.get("type") == "Goal" and e.get("team") == o]:
        txt = f"{minute(e.get('minute'))} {e.get('player') or ''}".strip()
        if s is not None and not s.empty and "situation" in s:
            m = pd.to_numeric(s["minute"], errors="coerce")
            hit = s[(m.sub(_f(e.get("minute")) or -99).abs() <= 1) & (s["team_name"] == o)]
            if not hit.empty:
                sit = R.SIT.get(str(hit.iloc[0].get("situation") or ""), "")
                if sit:
                    txt += f" ({sit})"
        out.append(txt)
    return out


def _low_players(g: Game, team: str, n: int = 3, min_minutes: float = 45) -> List[str]:
    p = _players(g, team)
    if p.empty:
        return []
    p = p[p["minutes"].fillna(0) >= min_minutes].dropna(subset=["rating"]).sort_values("rating").head(n)
    out = []
    for r in p.itertuples():
        why = []
        d = r._asdict()
        for k, lab in (("dispossessed", "perdeu a bola"), ("dribbled_past", "foi driblado"),
                       ("foulsCommitted", "faltas")):
            v = _f(d.get(k))
            if v and v >= 2:
                why.append(f"{lab} {fmt(v, 0)}x")
        out.append(f"{r.player} — nota {fmt(r.rating, 1)}" + (f" ({', '.join(why)})" if why else ""))
    return out


def _advice_lines(g: Game, team: str) -> List[str]:
    md = R.r_advice(g, "", team) or ""
    return [re.sub(r"^\d+\.\s*", "", x) for x in md.splitlines() if re.match(r"^\d+\.", x)]


def h_errors(g: Game, q: str, team: str, memory) -> Optional[str]:
    d = deficits(g, team)
    if not d and not g.has("xg"):
        return None
    o = g.other(team)
    res = "venceu" if g.winner == team else ("perdeu" if g.winner == o else "empatou")
    nums = [x for _, x in d[:6]]
    reading = []
    cg = _conceded_goals(g, team)
    if cg:
        reading.append("Gols sofridos: " + "; ".join(cg) + ".")
    lows = _low_players(g, team)
    if lows:
        reading.append("Atuações mais baixas (nota da fonte, 45+ min): " + "; ".join(lows) + ".")
    main = d[0][1].split(":")[0] if d else "detalhes do jogo"
    direct = (f"{g.pt(team)} {res} ({g.score()}) e o que mais pesou contra foi **{main}**"
              + (f", seguido de {d[1][1].split(':')[0]}" if len(d) > 1 else "") + ".")
    tips = _advice_lines(g, team)
    md = _block(direct, nums, reading)
    if tips:
        md += "\n\n**O que corrigir:**\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(tips[:4], 1))
    return md + "\n\n_Limite: comparação dos números dos dois times neste jogo; o vídeo pode mostrar causas que a estatística não mede._"


def _side_shots(g: Game, attacker: str) -> Optional[Dict[str, Any]]:
    s = g.shots
    if s is None or s.empty or "x" not in s:
        return None
    a = s[s["team_name"] == attacker].copy()
    if a.empty:
        return None
    x, y = pd.to_numeric(a["x"], errors="coerce"), pd.to_numeric(a["y"], errors="coerce")
    inside = (x >= 102) & (y.between(18, 62))
    central = (x >= 102) & (y.between(30, 50))
    xg = pd.to_numeric(a.get("xg"), errors="coerce")
    sit = a.get("situation").astype(str).map(lambda v: R.SIT.get(v, v)) if "situation" in a else None
    out = {"n": len(a), "dentro": int(inside.sum()), "centro": int(central.sum()), "xg": float(xg.sum()) if xg is not None else None,
           "xg_dentro": float(xg[inside].sum()) if xg is not None else None}
    if sit is not None:
        out["situacoes"] = sit.value_counts().head(3).to_dict()
    return out


def _attack_sides(g: Game, attacker: str) -> Optional[Dict[str, float]]:
    az = (g.extra or {}).get("zonas_ataque") or {}
    side = "home" if attacker == g.home else "away"
    t = ((az.get(side) or {}).get("total") or {})
    if not t:
        return None
    return {"esquerda": _f(t.get("left")) or 0, "meio": _f(t.get("center")) or 0, "direita": _f(t.get("right")) or 0}


def weak_defense(g: Game, team: str) -> Tuple[List[str], List[str], List[str]]:
    """(números, leitura, como explorar) do ponto de vista de quem ATACA o `team`."""
    o = g.other(team)
    nums, reading, how = [], [], []
    sh = _side_shots(g, o)
    if not sh and g.has("shots_total"):             # sem mapa de chutes: o que o rival conseguiu pelos totais
        nums.append(f"Finalizações cedidas: {fmt(g.v('shots_total', o), 0)}"
                    + (f" ({fmt(g.v('shots_inside_box', o), 0)} de dentro da área)" if g.has("shots_inside_box") else "")
                    + (f", xG cedido {fmt(g.v('xg', o))}" if g.has("xg") else ""))
        if g.has("shots_inside_box") and g.v("shots_total", o) and g.v("shots_inside_box", o) / g.v("shots_total", o) >= .6:
            reading.append(f"O problema foi o miolo: {fmt(g.v('shots_inside_box', o), 0)} de {fmt(g.v('shots_total', o), 0)} "
                           f"chutes do rival saíram de dentro da área.")
        if g.has("corners") and g.v("corners", o) >= 6:
            nums.append(f"Escanteios cedidos: {fmt(g.v('corners', o), 0)}")
        if g.has("tackles_won") and g.v("tackles_won", team) < g.v("tackles_won", o):
            nums.append(f"Desarmes certos: {fmt(g.v('tackles_won', team), 0)} × {fmt(g.v('tackles_won', o), 0)} do rival")
    if sh:
        nums.append(f"{g.pt(o)} finalizou {sh['n']} vezes, {sh['dentro']} de dentro da área ({sh['centro']} pelo meio da área)"
                    + (f"; xG {fmt(sh['xg'])}, {fmt(sh['xg_dentro'])} de dentro da área" if sh.get("xg") is not None else ""))
        if sh.get("situacoes"):
            nums.append("De onde vieram as finalizações contra: " + ", ".join(f"{k} {v}" for k, v in sh["situacoes"].items()))
        if sh["n"] and sh["centro"] / sh["n"] >= .35:
            reading.append(f"O miolo da área de {g.pt(team)} ficou exposto: {sh['centro']} de {sh['n']} chutes saíram "
                           f"do meio da área — zagueiros e volantes não fecharam o corredor central.")
            how.append("Atacar por dentro: passe vertical para o atacante entre os zagueiros e chegada do meia na meia-lua.")
    sides = _attack_sides(g, o)
    if sides:
        lado = max(sides, key=sides.get)
        nums.append(f"Por onde {g.pt(o)} atacou: esquerda {fmt(sides['esquerda'], 0)}% · meio {fmt(sides['meio'], 0)}% · "
                    f"direita {fmt(sides['direita'], 0)}%")
        if sides[lado] >= 40:
            lado_def = {"esquerda": "direito", "direita": "esquerdo", "meio": "central"}[lado]
            reading.append(f"O lado mais atacado foi a **{lado}** de {g.pt(o)} — o setor **{lado_def}** da defesa de "
                           f"{g.pt(team)} ({sides[lado]:.0f}% das ações de ataque).")
            how.append(f"Sobrecarregar a {lado}: lateral + ponta + meia do mesmo lado para criar 2 contra 1 sobre o "
                       f"lateral {lado_def} deles.")
    if g.has("crosses_accurate") and g.v("crosses_accurate", o) >= 5:
        nums.append(f"Cruzamentos certos de {g.pt(o)}: {fmt(g.v('crosses_accurate', o), 0)}")
    if g.has("aerials_won") and g.v("aerials_won", o) > g.v("aerials_won", team):
        nums.append(f"Duelos aéreos: {g.pt(o)} {fmt(g.v('aerials_won', o), 0)} × {fmt(g.v('aerials_won', team), 0)}")
        how.append("Bola alta na área e na segunda trave: perderam no alto.")
    p = _players(g, team)
    if not p.empty and "dribbled_past" in p:
        dp = p.assign(dp=_num(p, "dribbled_past")).sort_values("dp", ascending=False)
        dp = dp[dp["dp"] >= 2].head(2)
        if not dp.empty:
            pos = _pos_map(g)
            reading.append("Quem mais foi driblado: " + "; ".join(
                f"{r.player}{' (' + pos.get(r.player) + ')' if pos.get(r.player) else ''} {fmt(r.dp, 0)}x"
                for r in dp.itertuples()) + ".")
            how.append(f"Buscar o 1 contra 1 em cima de {dp.iloc[0]['player']}.")
    if g.has("big_chances") and g.v("big_chances", o) >= 2:
        nums.append(f"Grandes chances cedidas: {fmt(g.v('big_chances', o), 0)}")
    cg = _conceded_goals(g, team)
    if cg:
        reading.append("Gols sofridos: " + "; ".join(cg) + ".")
    return nums, reading, how


def h_weak_defense(g: Game, q: str, team: str, memory) -> Optional[str]:
    nums, reading, how = weak_defense(g, team)
    if not nums and not reading:
        return (f"**Resposta direta:** a fonte deste jogo não traz o mapa de chutes nem os corredores de ataque — não dá para "
                f"dizer por onde {g.pt(team)} defendeu pior sem inventar.")
    if reading:
        direct = re.sub(r"\.$", "", reading[0]) + "."
    else:
        o = g.other(team)
        cede = g.v("xg", o) if g.has("xg") else None
        direct = (f"{g.pt(team)} quase não foi exposto — " if cede is not None and cede < 1 else
                  f"{g.pt(team)} não teve um setor claramente pior; ") + \
            "os números abaixo mostram o que o rival conseguiu (sem mapa de chutes, não dá para apontar o lado)."
    md = _block(direct, nums, reading[1:] if reading else [])
    if how:
        md += "\n\n**Como o rival poderia ter explorado mais:**\n" + "\n".join(f"- {h}" for h in how)
    return md + ("\n\n_Limite: corredores e mapa de chutes da fonte; sem lances com coordenadas não medimos a linha de "
                 "cada defensor._")


def h_explore(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    named = named_teams(g, q)
    target = team
    if named and re.search(r"(deveria|poderia|devia|podia|precisava) (ter )?explor", fq):
        target = g.other(named[0])                     # "o Estudiantes deveria ter explorado" → explorar o Palmeiras
    nums, reading, how = weak_defense(g, target)
    if not how and not nums:
        return None
    att = g.other(target)
    direct = (f"para explorar {g.pt(target)}, o caminho mais claro pelos números de {g.score()} é: "
              + (how[0][0].lower() + how[0][1:] if how else "atacar onde ele mais sofreu (abaixo)."))
    md = _block(direct, nums, reading)
    if how:
        md += f"\n\n**Plano para {g.pt(att)}:**\n" + "\n".join(f"{i}. {h}" for i, h in enumerate(how, 1))
    try:
        fa, fb = R.formation_of(g, att), R.formation_of(g, target)
        if fa and fb:
            from src.intelligence.lab_ai import tactical_kb as K

            ach = K.matchup(fa, fb, g.pt(att), g.pt(target))["achados"][:2]
            if ach:
                md += f"\n\n**Pelo desenho ({fa} × {fb}):**\n" + "\n".join(
                    f"- {a['titulo']}: {a.get('como_explorar') or a.get('porque') or ''}" for a in ach)
    except Exception:
        pass
    return md


# ------------------------------------------------------------------------------------------------- técnico
def usual_setup(db, team: str, date: str, n: int = 10) -> Optional[Dict[str, Any]]:
    """Formação mais usada e titulares mais frequentes nos N jogos ANTERIORES do time (base inteira)."""
    if db is None or not team or not date:
        return None
    try:
        with db.connect() as conn:
            ids = [r[0] for r in conn.execute(
                "SELECT match_id FROM matches WHERE (home_team_name = ? OR away_team_name = ?) AND match_date < ? "
                "ORDER BY match_date DESC LIMIT 40", (team, team, str(date)[:10])).fetchall()]
            if not ids:
                return None
            qm = ",".join("?" * len(ids))
            lu = pd.read_sql_query(f"SELECT match_id, player_name, formation, is_starter FROM match_lineups "
                                   f"WHERE team_name = ? AND match_id IN ({qm})", conn, params=[team] + ids)
    except Exception:
        return None
    if lu.empty:
        return None
    games = list(dict.fromkeys(m for m in ids if m in set(lu["match_id"])))[:n]
    lu = lu[lu["match_id"].isin(games)]
    st = lu[pd.to_numeric(lu["is_starter"], errors="coerce").fillna(1) == 1]
    form = st.groupby("match_id")["formation"].first().dropna()
    return {"jogos": len(games), "formacao": form.mode().iloc[0] if not form.empty else None,
            "formacoes": form.value_counts().to_dict(),
            "titulares": st["player_name"].value_counts().to_dict()}


def h_coach(g: Game, q: str, team: str, memory, db=None) -> Optional[str]:
    ct, cname = coach_team(g, q)
    team = ct or team
    cname = cname or team_coach(g, team)
    o = g.other(team)
    who = f"{cname} ({g.pt(team)})" if cname else g.pt(team)
    res = "venceu" if g.winner == team else ("perdeu" if g.winner == o else "empatou")
    nums, reading = [], []
    fm = R.formation_of(g, team)
    usual = usual_setup(db, team, g.meta.get("match_date") or g.meta.get("date"))
    if fm:
        nums.append(f"Desenho neste jogo: {fm}")
    diff = []
    lu = g.lineups
    xi = []
    if lu is not None and not lu.empty:
        xi = list(lu.loc[(lu["team_name"] == team) & (pd.to_numeric(lu["is_starter"], errors="coerce").fillna(1) == 1),
                         "player_name"].astype(str))
    if usual and usual.get("jogos"):
        uf = usual.get("formacao")
        if uf and fm and str(uf) != str(fm):
            diff.append(f"**mudou o desenho**: {fm} neste jogo, contra o {uf} que usou na maioria dos últimos "
                        f"{usual['jogos']} jogos")
        elif uf:
            nums.append(f"Desenho habitual (últimos {usual['jogos']} jogos): {uf} — manteve")
        if xi:
            freq = usual["titulares"]
            regular = [p for p, c in sorted(freq.items(), key=lambda kv: -kv[1]) if c >= max(3, .5 * usual["jogos"])][:11]
            out = [p for p in regular if p not in xi]
            new = [p for p in xi if freq.get(p, 0) < .3 * usual["jogos"]]
            if out:
                diff.append("deixou fora do XI quem costuma começar: " + ", ".join(out[:4]))
            if new:
                diff.append("deu chance a quem pouco começava: " + ", ".join(new[:4]))
    subs = sorted([e for e in g.timeline if e.get("type") == "Substitution" and e.get("team") == team],
                  key=lambda e: _f(e.get("minute")) or 999)
    if subs:
        nums.append("Trocas: " + "; ".join(f"{minute(e.get('minute'))} entra {e.get('player')}"
                                           + (f" (sai {e.get('related')})" if e.get("related") else "") for e in subs))
        m0 = _f(subs[0].get("minute"))
        if m0 is not None:
            b, a = R._momentum_window(g, team, max(0, m0 - 15), m0), R._momentum_window(g, team, m0, m0 + 15)
            if b is not None and a is not None:
                reading.append(f"Depois da 1ª troca ({minute(m0)}) a pressão do time foi de {b:+.0f} para {a:+.0f} "
                               f"(momentum) — {'melhorou' if a > b + 5 else 'piorou' if a < b - 5 else 'quase não mudou'}.")
    else:
        nums.append("Não fez substituições (ou a fonte não registrou)")
    errs = deficits(g, team)
    tips = _advice_lines(g, team)
    if errs:
        reading.append("Onde o plano não funcionou: " + "; ".join(x for _, x in errs[:3]) + ".")
    good = strengths(g, team)
    if good:
        reading.append("Onde funcionou: " + "; ".join(x for _, x in good[:2]) + ".")
    fq = _fold(q)
    if re.search(r"diferent|mudou|novidade", fq):
        direct = (f"{who} " + ("; ".join(diff) if diff else "não mudou o desenho nem o time-base em relação aos jogos "
                                                          "anteriores na base") + f". Resultado: {res} ({g.score()}).")
    else:
        direct = (f"{who} {res} ({g.score()})" + (f"; o que mais pesou contra o plano foi {errs[0][1].split(':')[0]}" if errs
                                                    else "") + ".")
        if diff:
            reading.insert(0, "Em relação aos jogos anteriores: " + "; ".join(diff) + ".")
    md = _block(direct, nums, reading)
    if tips and not re.search(r"diferent", fq):
        md += "\n\n**O que eu faria diferente:**\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(tips[:3], 1))
    if not usual:
        md += "\n\n_Sem jogos anteriores com escalação na base para comparar o que mudou._"
    return md + "\n\n_Limite: decisões do técnico vistas pelos números (desenho, escalação, trocas, momentum); a instrução " \
                "de treino e o vestiário não são medidos._"


# ------------------------------------------------------------------------------------------------- trocas que faltaram
def h_missing_sub(g: Game, q: str, team: str, memory) -> Optional[str]:
    _, cname = coach_team(g, q)
    p = _players(g, team)
    if p.empty or p["rating"].isna().all():
        return None
    subs = [e for e in g.timeline if e.get("type") == "Substitution" and e.get("team") == team]
    subbed_out = {str(e.get("related")) for e in subs if e.get("related")}
    full = p[(p["minutes"].fillna(0) >= 80) & ~p["player"].isin(subbed_out)].dropna(subset=["rating"])
    pos = _pos_map(g)
    full = full[~full["player"].map(lambda n: str(pos.get(n, "")).upper().startswith("GK"))]
    cand = full.sort_values("rating").head(3)
    cand = cand[(cand["rating"] < 6.8) | (cand.index == cand.index[0])] if not cand.empty else cand
    nums = [f"Trocas feitas: {len(subs)} de 5 permitidas" + (f" (última aos {minute(max(_f(e.get('minute')) or 0 for e in subs))})"
                                                             if subs else "")]
    for r in cand.itertuples():
        d = r._asdict()
        why = []
        for k, lab in (("dispossessed", "perdeu a bola"), ("dribbled_past", "foi driblado"), ("foulsCommitted", "faltas")):
            v = _f(d.get(k))
            if v and v >= 2:
                why.append(f"{lab} {fmt(v, 0)}x")
        acc, tot = _f(d.get("accurate_passes")), _f(d.get("accurate_passes_total"))
        if acc is not None and tot:
            why.append(f"passes {fmt(acc, 0)}/{fmt(tot, 0)}")
        nums.append(f"{r.player}{' (' + pos.get(r.player) + ')' if pos.get(r.player) else ''} jogou {fmt(r.minutes, 0)} min, "
                    f"nota {fmt(r.rating, 1)}" + (f" — {', '.join(why)}" if why else ""))
    reading = []
    worst_window = None
    for a in range(45, 90, 15):
        m = R._momentum_window(g, team, a, a + 15)
        if m is not None and (worst_window is None or m < worst_window[1]):
            worst_window = (a, m)
    if worst_window and worst_window[1] < -10:
        reading.append(f"O pior trecho foi entre {worst_window[0]}' e {worst_window[0] + 15}' (momentum {worst_window[1]:+.0f}) — "
                       f"era a hora de mexer" + (", e a 1ª troca só veio aos " + minute(min(_f(e.get('minute')) or 99 for e in subs))
                                                 if subs else ", e não houve troca") + ".")
    if cand.empty:
        return None
    first = cand.iloc[0]
    who = cname or team_coach(g, team) or g.pt(team)
    low = _f(first["rating"]) is not None and _f(first["rating"]) < 6.6
    direct = (f"{'sim' if low and len(subs) < 5 else 'pouco'} — o candidato mais claro a sair em {g.pt(team)} era "
              f"**{first['player']}** (nota {fmt(first['rating'], 1)}, jogou até o fim)"
              + (f"; {who} ainda tinha {5 - len(subs)} troca(s)" if len(subs) < 5 else "") + "."
              if low else f"não há um caso claro: quem jogou até o fim em {g.pt(team)} teve nota ≥ 6,6.")
    return _block(direct, nums, reading, "nota e números da fonte; cansaço, cartão e instrução tática não são medidos — "
                  "quem 'deveria sair' é uma leitura pelos números, não certeza.")


# ------------------------------------------------------------------------------------------------- intervalo
def h_halftime(g: Game, q: str, team: str, memory) -> Optional[str]:
    w1, w2 = R._window_stats(g, 0, 45), R._window_stats(g, 45, 95)
    g1 = [e for e in g.timeline if e.get("type") == "Goal" and (_f(e.get("minute")) or 99) <= 45]
    h1 = {t: sum(1 for e in g1 if e.get("team") == t) for t in g.teams}
    if not any(w1.get(t) for t in g.teams) and not g1:
        return None
    o = g.other(team)
    nums = [f"1º tempo: {g.pt(g.home)} {h1[g.home]} x {h1[g.away]} {g.pt(g.away)}"]
    f1 = R._fmt_window(g, w1)
    if f1:
        nums.append("Chutes no 1º tempo: " + f1)
    sides = (g.extra or {}).get("zonas_ataque") or {}
    zs = (sides.get("home" if o == g.home else "away") or {}).get("firstHalf") or {}
    if zs:
        nums.append(f"Por onde {g.pt(o)} atacou no 1º tempo: esquerda {zs.get('left')}% · meio {zs.get('center')}% · direita "
                    f"{zs.get('right')}%")
    tips = []
    a, b = w1.get(team) or {}, w1.get(o) or {}
    if b.get("chutes", 0) > a.get("chutes", 0) + 3:
        tips.append(f"Encurtar o espaço: {g.pt(o)} chutou {fmt(b.get('chutes'), 0)} vezes contra {fmt(a.get('chutes'), 0)} — "
                    f"bloco mais compacto e volante mais perto dos zagueiros.")
    if b.get("xg") is not None and a.get("xg") is not None and b["xg"] > a["xg"] + .4:
        tips.append(f"Proteger a área: o rival teve xG {fmt(b['xg'])} só no 1º tempo — cortar a bola antes do último passe.")
    if zs:
        lado = max((("esquerda", zs.get("left") or 0), ("meio", zs.get("center") or 0), ("direita", zs.get("right") or 0)),
                   key=lambda kv: kv[1])
        if lado[1] >= 40:
            tips.append(f"Fechar a {lado[0]} deles ({lado[1]}% dos ataques): dobrar a marcação com o ponta voltando.")
    if a.get("chutes", 0) <= 3:
        tips.append("Criar mais: só " + fmt(a.get("chutes"), 0) + " chute(s) no 1º tempo — mais gente na área e passe "
                    "vertical cedo.")
    if h1[team] < h1[o]:
        tips.append("Atrás no placar: subir a linha e colocar um homem a mais no meio para ganhar a segunda bola.")
    reading = []
    f2 = R._fmt_window(g, w2)
    if f2:
        reading.append("O que aconteceu depois (2º tempo): " + f2 + ".")
    direct = (f"no intervalo, o ponto de atenção para {g.pt(team)} era: " + (tips[0][0].lower() + tips[0][1:] if tips
                                                                            else "manter o que funcionava — o 1º tempo foi equilibrado nos números."))
    md = _block(direct, nums, reading)
    if len(tips) > 1:
        md += "\n\n**Outros ajustes do intervalo:**\n" + "\n".join(f"- {t}" for t in tips[1:4])
    return md + "\n\n_Limite: só os números que a fonte separa por tempo (chutes, xG, momentum, corredores)._"


# ------------------------------------------------------------------------------------------------- próximo jogo
def h_next_plan(g: Game, q: str, team: str, memory) -> Optional[str]:
    o = g.other(team)
    nums, tips = [], []
    if g.has("xg") and g.has("shots_total"):
        xs = g.v("xg", team) / max(g.v("shots_total", team), 1)
        nums.append(f"{fmt(g.v('shots_total', team), 0)} finalizações, xG {fmt(g.v('xg', team))} ({fmt(xs)} por chute)")
        if xs < .09:
            tips.append("Chegar mais perto do gol antes de chutar: muita finalização de longe/travada. Jogada ensaiada de "
                        "infiltração (passe nas costas do lateral + cruzamento rasteiro para trás).")
    if g.has("shots_inside_box") and g.has("shots_total"):
        share = g.v("shots_inside_box", team) / max(g.v("shots_total", team), 1)
        nums.append(f"{fmt(share * 100, 0)}% dos chutes de dentro da área")
        if share < .55:
            tips.append("Mais presença na área: ponta do lado oposto fechando na segunda trave e o meia chegando na entrada.")
    if g.has("big_chances"):
        nums.append(f"Grandes chances: {fmt(g.v('big_chances', team), 0)} × {fmt(g.v('big_chances', o), 0)}")
    p = _players(g, team)
    if not p.empty:
        tb = _num(p, "touches_opp_box").sum()
        if tb:
            nums.append(f"Toques na área rival: {fmt(tb, 0)}")
        cc = p.assign(cc=_num(p, "chances_created")).sort_values("cc", ascending=False)
        cc = cc[cc["cc"] > 0].head(2)
        if not cc.empty:
            tips.append("Manter quem criou: " + ", ".join(f"{r.player} ({fmt(r.cc, 0)} passe(s) para chute)" for r in cc.itertuples())
                        + " — dar a bola a ele mais perto da área.")
    if g.has("possession_pct") and g.has("passes_opp_half") and g.v("possession_pct", team) >= 55 and g.has("xg") and \
            g.v("xg", team) <= g.v("xg", o):
        tips.append("Posse com mais profundidade: menos passe lateral na intermediária, mais ataque ao espaço atrás da linha.")
    if g.has("crosses_accurate") and (g.pct.get("crosses_accurate") or {}).get(team) is not None and \
            g.pct["crosses_accurate"][team] < 25:
        tips.append(f"Cruzar melhor ou cruzar menos: só {g.pct['crosses_accurate'][team]:.0f}% de acerto — trocar por "
                    f"passe rasteiro da linha de fundo.")
    sides = _attack_sides(g, team)
    if sides:
        lado = min(sides, key=sides.get)
        nums.append(f"Corredores de ataque: esquerda {fmt(sides['esquerda'], 0)}% · meio {fmt(sides['meio'], 0)}% · direita "
                    f"{fmt(sides['direita'], 0)}%")
        if sides[lado] < 22:
            tips.append(f"Variar o lado: quase não atacou pela {lado} ({sides[lado]:.0f}%) — inversão rápida para lá.")
    if not tips and not nums:
        return None
    direct = (f"para {g.pt(team)} criar mais no próximo jogo, a partir do que faltou em {g.score()}: "
              + (tips[0][0].lower() + tips[0][1:] if tips else "os números abaixo não mostram um defeito claro de criação."))
    md = _block(direct, nums, [])
    if len(tips) > 1:
        md += "\n\n**Plano:**\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(tips[1:5], 1))
    return md + ("\n\n_Plano pelo que este jogo mostrou; o próximo adversário pode mudar a receita — abra Escalação › "
                 "Próximo jogo para o plano contra ele._")


# ------------------------------------------------------------------------------------------------- resultado e veredito
def h_why(g: Game, q: str, team: str, memory) -> Optional[str]:
    parts = [x for x in (R.r_story(g, _fold(q), team), R.r_deserved(g, _fold(q), team)) if x]
    sc = R.scenario(g)
    if not parts and not sc:
        return None
    return ((f"**Leitura do cenário:** {sc}\n\n---\n\n" if sc else "") + "\n\n---\n\n".join(parts))


def verdict(g: Game, team: str) -> str:
    o = g.other(team)
    res = "venceu" if g.winner == team else ("perdeu" if g.winner == o else "empatou")
    d, s = deficits(g, team), strengths(g, team)
    xg = f" (xG {fmt(g.v('xg', team))} × {fmt(g.v('xg', o))})" if g.has("xg") else ""
    fair = ""
    if g.has("xg"):
        best = team if g.v("xg", team) > g.v("xg", o) else o
        fair = (" e o resultado foi coerente com as chances" if (g.winner == best) or (not g.winner and abs(g.v("xg", team) - g.v("xg", o)) < .4)
                else " mesmo com o jogo das chances apontando o contrário")
    txt = f"**Veredito:** {g.pt(team)} {res}{xg}{fair}. "
    if s:
        txt += f"Foi melhor em {s[0][1].split(':')[0]}"
        txt += f" e em {s[1][1].split(':')[0]}" if len(s) > 1 else ""
        txt += ". "
    if d:
        txt += f"Perdeu o jogo em {d[0][1].split(':')[0]}"
        txt += f" e em {d[1][1].split(':')[0]}" if len(d) > 1 else ""
        txt += ". "
    lows = _low_players(g, team, 1)
    tips = _advice_lines(g, team)
    if tips:
        txt += "O ajuste número 1: " + re.sub(r"\*\*", "", tips[0]).split(":")[0].lower() + "."
    if lows:
        txt += f" A atuação mais baixa: {lows[0]}."
    return txt


def h_verdict(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    mem = memory or {}
    if re.search(r"e o outro|e do outro|e o adversario|e o rival", fq) and mem.get("team") in g.teams and mem.get("intent") \
            and mem.get("intent") != "veredito":
        h = HANDLERS.get(mem["intent"])
        if h:
            return h(g, q, g.other(mem["team"]), mem)
    t = mem.get("team") if mem.get("team") in g.teams else team
    head = ""
    if mem.get("intent") in ("erros_time", "defesa_fragil", "tecnico", "sub_faltou", "intervalo", "proximo_plano", "explorar"):
        head = f"Detalhando o que conversamos ({INTENT.INTENTS.get(mem['intent'], '').lower()}):\n\n"
    sc = R.scenario(g)
    return head + (f"{sc}\n\n" if sc else "") + verdict(g, t) + \
        "\n\n_Veredito montado pelos números do jogo; para ver cada número, pergunte o detalhe (ex.: 'por onde sofreu?')._"


def h_scenario(g, q, team, memory):
    return R.r_scenario(g, _fold(q), team)


def h_subs(g, q, team, memory):
    return R.r_subs(g, _fold(q), team)


def h_formation(g, q, team, memory):
    return R.r_formation(g, _fold(q), team)


HANDLERS: Dict[str, Callable] = {
    "gols": h_goals, "jogador": h_player, "melhor": h_best, "cenario": h_scenario, "porque_resultado": h_why,
    "erros_time": h_errors, "defesa_fragil": h_weak_defense, "explorar": h_explore, "tecnico": h_coach,
    "proximo_plano": h_next_plan, "substituicoes": h_subs, "sub_faltou": h_missing_sub, "intervalo": h_halftime,
    "formacao": h_formation, "veredito": h_verdict,
}
DEFAULT_TEAM = {"porque_resultado": "winner", "melhor": "winner"}


def respond(question: str, meta: Dict[str, Any], df, box, focus: str = "", db=None, pt: Callable[[str], str] = lambda x: x,
            memory: Optional[Dict[str, Any]] = None, min_conf: float = MIN_CONF) -> Optional[Dict[str, Any]]:
    """Resposta do cérebro ou None (intenção incerta, tipo que outro motor resolve, ou o jogo não tem os números)."""
    y, p, probs = INTENT.classify(question)
    if not y or y in SKIP or p < min_conf:
        return None
    g = R.build_game(meta, df, box, db, pt)
    if not g.teams:
        return None
    team = pick_team(g, question, focus, memory, DEFAULT_TEAM.get(y, "loser"))
    h = HANDLERS.get(y)
    if h is None:
        return None
    try:
        md = h(g, question, team, memory, db=db) if h is h_coach else h(g, question, team, memory)
    except Exception as exc:
        R._log_error("cerebro_" + y, exc)
        md = None
    if not md and y in ("erros_time", "defesa_fragil", "tecnico", "sub_faltou", "intervalo", "proximo_plano", "explorar"):
        sc = R.scenario(g)                    # sem o número específico: cenário + veredito, nunca a tabela genérica
        md = ((sc + "\n\n") if sc else "") + verdict(g, team) + \
            f"\n\n_Não achei os números específicos dessa pergunta neste jogo ({meta.get('data_source') or 'fonte'})._"
    if not md:
        return None
    src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
    return {"markdown": md + f"\n\n_Fonte: {src}; {g.score()}._", "intent": y, "confianca": round(p, 3), "team": team,
            "probs": {k: round(v, 3) for k, v in sorted(probs.items(), key=lambda kv: -kv[1])[:3]}}
