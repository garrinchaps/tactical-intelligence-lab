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
SHOT_PT = {"Off T": "para fora", "Blocked": "bloqueado", "Saved": "defendido", "Post": "na trave", "Wayward": "torto",
           "Saved Off Target": "defendido", "Saved to Post": "defendido na trave"}   # resultado do chute em português
SKIP = {"calendario"}        # rodada 27o-b: estatística por JOGADOR responde aqui; o resto segue para o motor antigo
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
    goals, missing = R.reconcile_goals(g)                 # rodada 28m: a lista tem de fechar com o placar
    if not goals:
        if (g.hs or 0) + (g.as_ or 0) == 0 and g.hs is not None:
            return f"**Resposta direta:** não houve gols — {g.score()}."
        return (f"**Resposta direta:** o placar foi {g.score()}, mas a fonte deste jogo não registrou quem marcou nem o "
                f"minuto dos gols.")
    s = g.shots if g.shots is not None else pd.DataFrame()
    rows, sh, sa = [], 0, 0
    SIT = R.SIT
    for e in goals:
        if e.get("team") == g.home:
            sh += 1
        elif e.get("team") == g.away:
            sa += 1
        who = e.get('player') or 'autor não informado pela fonte'
        if str(e.get("detail") or "") == "Own Goal" and e.get("player") and e.get("player") != "gol contra":
            who = f"{e.get('player')} (gol contra)"
        bits = [f"**{minute(e.get('minute')) or 'minuto não informado'}** — {who} ({g.pt(e.get('team') or '')})"]
        rel = str(e.get("related") or "").strip()
        if rel and rel.lower() not in ("none", "nan"):
            bits.append("assistência: " + re.sub(r"(?i)^assist(ência)? (by|de)\s*", "", rel))
        if not s.empty and "minute" in s:
            m = pd.to_numeric(s["minute"], errors="coerce")
            hit = s[(m.sub(_f(e.get("minute")) or -99).abs() <= 1) & (s["team_name"] == e.get("team"))]
            if "outcome" in hit:
                hit = hit[hit["outcome"].astype(str).str.contains("Goal|Gol", case=False, na=False)] if \
                    hit["outcome"].astype(str).str.contains("Goal|Gol", case=False, na=False).any() else hit
            if "player_name" in hit and e.get("player") and (hit["player_name"] == e.get("player")).any():
                hit = hit[hit["player_name"] == e.get("player")]
            if not hit.empty:                        # rodada 27o: o chute do MESMO minuto (79' pênalti × 80' voleio)
                dmin = (pd.to_numeric(hit["minute"], errors="coerce") - (_f(e.get("minute")) or 0)).abs()
                hit = hit.loc[dmin.sort_values(kind="stable").index]
                used = getattr(g, "_used_shots", set())
                free = [i for i in hit.index if i not in used]
                hit = hit.loc[free] if free else hit
                g._used_shots = used | {hit.index[0]}
            if not hit.empty:
                h = hit.iloc[0]
                sit = SIT.get(str(h.get("situation") or ""), "")
                if str(h.get("kind") or "") == "Penalty" or str(h.get("situation") or "") == "Penalty":
                    sit = "pênalti"
                elif str(h.get("kind") or "") == "Free Kick":
                    sit = "cobrança de falta direta"
                body = {"Header": "de cabeça", "LeftFoot": "de pé esquerdo", "RightFoot": "de pé direito",
                        "Head": "de cabeça", "Left Foot": "de pé esquerdo", "Right Foot": "de pé direito"}.get(
                    str(h.get("shot_type") or ""), "")
                xg = _f(h.get("xg"))
                inside = _f(h.get("x")) is not None and _f(h.get("x")) >= 102
                extra = ", ".join(x for x in (sit, body, "" if sit == "pênalti" else ("de dentro da área" if inside else (
                    "de fora da área" if _f(h.get("x")) else "")),
                                              f"chance de {xg * 100:.0f}% (xG {fmt(xg)})" if xg is not None else "") if x)
                if extra:
                    bits.append(extra)
        bits.append(f"placar {sh} x {sa}")
        rows.append(" · ".join(bits))
    first = goals[0]
    total = int((g.hs or 0) + (g.as_ or 0)) if g.hs is not None and g.as_ is not None else None
    if missing:
        falta = "; ".join(f"{n} do {g.pt(t)}" for t, n in missing.items())
        direct = (f"O placar foi {g.score()} ({total} gol(s)), mas os eventos desta fonte estão INCOMPLETOS: registram só "
                  f"{len(goals)} gol(s). Sem minuto/autor registrado: {falta}. Não vou inventar quem fez.")
        rows.append(f"⚠️ eventos incompletos — falta(m) {sum(missing.values())} gol(s) para fechar o placar ({falta}).")
    else:
        n = len(goals) if total is None else min(len(goals), total)
        nomes = ", ".join(f"{e.get('player') or 'autor não informado'} {minute(e.get('minute'))}" for e in goals[:n])
        direct = f"{n} gol(s) em {g.score()}: {nomes}."
    return _block(direct, rows, [], "minuto e autor como a fonte registra, conferidos com o placar; a situação "
                  "(contra-ataque, bola parada) e o xG vêm do mapa de chutes quando existe.")


# ------------------------------------------------------------------------------------------------- jogador
# apelido (como o torcedor fala) → palavras do nome de registro que as fontes usam
NICKNAMES = {
    "dibu": "emiliano martinez", "cuti": "cristian romero", "fideo": "angel di maria", "pulga": "lionel messi",
    "toro": "lautaro martinez", "arana": "julian alvarez", "kun": "sergio aguero", "papu": "alejandro gomez",
    "dibu martinez": "emiliano martinez", "cr7": "cristiano ronaldo", "ney": "neymar", "vini": "vinicius junior",
    "vinijr": "vinicius junior", "gabigol": "gabriel barbosa", "bruno g": "bruno guimaraes", "kvara": "khvicha kvaratskhelia",
    "kdb": "kevin bruyne", "trent": "alexander arnold", "taa": "alexander arnold", "cucu": "marc cucurella",
    "mac allister": "alexis allister", "enzo": "enzo fernandez", "depay": "memphis depay", "griezmann": "antoine griezmann",
}


def find_player(g: Game, q: str) -> Tuple[Optional[pd.Series], List[str], List[str]]:
    """(linha do jogador, palavras procuradas, nomes parecidos)."""
    p = _players(g)
    names = list(p["player"].dropna().astype(str)) if not p.empty else []
    lu = g.lineups
    if lu is not None and not lu.empty:
        names += [n for n in lu["player_name"].dropna().astype(str) if n not in names]
    if g.events is not None and "player_name" in g.events:
        names += [n for n in g.events["player_name"].dropna().astype(str).unique() if n not in names]
    words = [w for w in re.sub(r"[^a-z ]", " ", _fold(q)).split() if len(w) >= 3 and w not in STOP]
    tnames = {w for t in g.teams for w in re.sub(r"[^a-z ]", " ", _fold(t) + " " + _fold(g.pt(t))).split()}
    words = [w for w in words if not any(_sim(w, t) >= .8 for t in tnames)]
    if not words or not names:
        return None, words, []
    # rodada 28o: apelido → nome de registro ("Dibu Martínez" respondia sobre o LAUTARO Martínez: só "martinez" casava
    # e o primeiro Martínez da lista vencia). Agora: apelidos conhecidos + nota pela SOMA das palavras que casam.
    look = list(words)
    joined = " ".join(words)
    for nick, real in NICKNAMES.items():
        if re.search(rf"\b{nick}\b", joined):
            look += [w for w in real.split() if w not in look]
    best, score, tie = None, 0.0, []
    for n in names:
        parts = [x for x in re.sub(r"[^a-z ]", " ", _fold(n)).split() if len(x) >= 3]
        if not parts:
            continue
        sims = [max((_sim(w, x) for x in parts), default=0) for w in look]
        top = max(sims, default=0)
        sc = top + 0.5 * sum(v for v in sims if v >= .8) if top >= .8 else top
        if sc > score + 1e-9:
            best, score, tie = n, sc, []
        elif abs(sc - score) <= 1e-9 and best and n != best:
            tie.append(n)
    if best and score >= .8:
        g._player_tie = tie[:3]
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
        # rodada 27v: só diz "não encontrei X" quando X parece um NOME (1–3 palavras ou nome com maiúscula na pergunta);
        # antes saía "não encontrei oferece resposta necessidade tatica especifica"
        caps = re.findall(r"(?<=\s)[A-ZÀ-Ý][a-zà-ÿ]{2,}", " " + str(q).strip()[1:])
        if len(words) > 3 or (len(words) > 1 and not caps):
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
    d.update(jogador=name, minutos=d.get("minutes"), nota=d.get("rating"), fonte_nota=_rating_src(g))
    txt = player_summary(d, g.pt(str(row.get("team") or "")))
    tp = _players(g, row.get("team"))
    tp = tp[tp["minutes"].fillna(0) >= 20].dropna(subset=["rating"]).sort_values("rating", ascending=False)
    if not tp.empty and name in set(tp["player"]):
        pos = list(tp["player"]).index(name) + 1
        txt += f"\n\n_Na {_rating_src(g)}, foi o {pos}º de {len(tp)} do {g.pt(str(row.get('team')))} com 20+ minutos._"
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
    d.update(jogador=top["player"], minutos=d.get("minutes"), nota=d.get("rating"), fonte_nota=_rating_src(g))
    return (f"**Resposta direta:** {'o pior' if worst else 'o melhor'} em campo pela nota foi **{top['player']}** "
            f"({g.pt(top['team'])}, {fmt(top['rating'], 1)}).\n\n**Ranking:**\n" + "\n".join(f"- {r}" for r in rows)
            + "\n\n" + player_summary(d, g.pt(top["team"]))
            + f"\n\n_Limite: {_rating_src(g)}, só quem jogou 20+ minutos._")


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
    extra = []
    sh = g.shots
    if sh is not None and not sh.empty and "kind" in sh:
        pens = sh[(sh["team_name"] == o) & sh["kind"].astype(str).eq("Penalty")]
        if len(pens):
            extra.append((3.5, f"cometeu {len(pens)} pênalti(s) — {int(pens['outcome'].astype(str).eq('Goal').sum())} "
                               f"viraram gol do rival"))
    try:
        stt = R.game_state(g)
        if stt["lead"].get(team, 0) >= 20 and g.winner != team:
            extra.append((3, f"ficou ~{stt['lead'][team]:.0f} min na frente e não segurou a vantagem"))
    except Exception:
        pass
    d = sorted(extra + d, key=lambda x: -x[0])
    nums = [x for _, x in d[:6]]
    reading = []
    cg = _conceded_goals(g, team)
    if cg:
        reading.append("Gols sofridos: " + "; ".join(cg) + ".")
    lows = _low_players(g, team)
    if lows:
        reading.append(f"Atuações mais baixas (pela {_rating_src(g)}, 45+ min): " + "; ".join(lows) + ".")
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
    out = {"n": len(a), "dentro": int(inside.sum()), "centro": int(central.sum()), "xg": float(xg.sum()) if R.measures_xg(g) else None,
           "xg_dentro": float(xg[inside].sum()) if R.measures_xg(g) else None}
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
            nums.append("De onde vieram as finalizações contra: " + ", ".join(
                f"{k if str(k).strip() and str(k).lower() not in ('nan', 'none') else 'outras'} {v}"
                for k, v in sh["situacoes"].items()))
        if sh["n"] and sh["centro"] / sh["n"] >= .35:
            reading.append(f"Sinal de espaço no miolo da área de {g.pt(team)}: {sh['centro']} de {sh['n']} chutes saíram "
                           f"do meio da área. Pode ser zagueiros/volantes sem fechar o corredor, mas também rebote, "
                           f"transição ou boa movimentação do atacante — sem lances não dá para separar (indício, não prova).")
            how.append("Atacar por dentro: passe vertical para o atacante entre os zagueiros e chegada do meia na meia-lua.")
    sides = _attack_sides(g, o)
    if not sides and g.has_events and g.shots is not None and not g.shots.empty:   # rodada 27o: corredor pelos lances
        a = g.shots[g.shots["team_name"] == o]
        y = pd.to_numeric(a.get("y"), errors="coerce").dropna()
        if len(y) >= 4:
            vc = y.map(_lane).value_counts(normalize=True) * 100
            sides = {k: float(vc.get(k, 0)) for k in ("esquerda", "meio", "direita")}
    if sides:
        lado = max(sides, key=sides.get)
        nums.append(f"Por onde {g.pt(o)} atacou: esquerda {fmt(sides['esquerda'], 0)}% · meio {fmt(sides['meio'], 0)}% · "
                    f"direita {fmt(sides['direita'], 0)}%")
        wide = {k: v for k, v in sides.items() if k != "meio"}
        wl = max(wide, key=wide.get)
        if sides[lado] >= 40 and lado != "meio":
            lado_def = {"esquerda": "direito", "direita": "esquerdo"}[lado]
            reading.append(f"O lado mais atacado foi a **{lado}** de {g.pt(o)} — o setor **{lado_def}** da defesa de "
                           f"{g.pt(team)} ({sides[lado]:.0f}% das ações de ataque).")
            how.append(f"Sobrecarregar a {lado}: lateral + ponta + meia do mesmo lado para criar 2 contra 1 sobre o "
                       f"lateral {lado_def} deles.")
        elif lado == "meio" and wide[wl] >= 1.6 * max(1.0, min(wide.values())):
            lado_def = {"esquerda": "direito", "direita": "esquerdo"}[wl]
            reading.append(f"O ataque de {g.pt(o)} foi sobretudo por dentro ({sides['meio']:.0f}%); entre os lados, a "
                           f"**{wl}** dele rendeu mais — setor **{lado_def}** da defesa de {g.pt(team)}.")
    if g.has("crosses_accurate") and g.v("crosses_accurate", o) >= 5:
        nums.append(f"Cruzamentos certos de {g.pt(o)}: {fmt(g.v('crosses_accurate', o), 0)}")
    if g.has("aerials_won") and g.v("aerials_won", o) > g.v("aerials_won", team):
        nums.append(f"Duelos aéreos: {g.pt(o)} {fmt(g.v('aerials_won', o), 0)} × {fmt(g.v('aerials_won', team), 0)}")
        how.append("Bola alta na área e na segunda trave: perderam no alto.")
    if g.events is not None and "player_name" in g.events:
        dpe = g.events[(g.events["type_name"] == "Dribbled Past") & (g.events["team_name"] == team)]
        if len(dpe) >= 2:
            vc = dpe["player_name"].value_counts().head(3)
            reading.append("Quem mais foi driblado (lances): " + "; ".join(f"{k} {v}x" for k, v in vc.items()) + ".")
            how.append(f"Buscar o 1 contra 1 em cima de {vc.index[0]}.")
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
        direct = f"Na defesa do **{g.pt(team)}**: " + re.sub(r"\.$", "", reading[0]) + "."
    else:
        o = g.other(team)
        cede = g.v("xg", o) if g.has("xg") else None
        direct = (f"{g.pt(team)} quase não foi exposto — " if cede is not None and cede < 1 else
                  f"{g.pt(team)} não teve um setor claramente pior; ") + \
            "os números abaixo mostram o que o rival conseguiu (sem mapa de chutes, não dá para apontar o lado)."
    md = _block(direct, nums, reading[1:] if reading else [])
    if how:
        md += "\n\n**Como o rival poderia ter explorado mais:**\n" + "\n".join(f"- {h}" for h in how)
    if g.has_events:
        return md + "\n\n_Limite: pelos lances (chutes, corredores, dribles sofridos); a linha de cada defensor sem bola " \
                    "não é medida._"
    return md + ("\n\n_Limite: corredores e mapa de chutes da fonte; sem lances com coordenadas não medimos a linha de "
                 "cada defensor._")


def h_explore(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    from src.intelligence.lab_ai.coach import teams_in_order

    named = teams_in_order(g, q)                         # rodada 27w: ordem em que aparecem na pergunta
    target = team
    m_ex = re.search(r"(deveria|poderia|devia|podia|precisava|pode|podem|consegue|conseguiria|vai|deve) (ter )?explor", fq)
    if named and m_ex:
        after = [t for t in named if _fold(g.pt(t)).split()[0] in fq[m_ex.end():] or _fold(t).split()[0] in fq[m_ex.end():]]
        # "o França poderia ter explorado o Argentina" → explorar a Argentina (o time citado DEPOIS do verbo)
        target = after[0] if after and after[0] != named[0] else g.other(named[0])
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
                md += (f"\n\n**Pelo desenho nominal ({fa} × {fb}) — hipóteses, não fatos observados:**\n" + "\n".join(
                    f"- {a['titulo']}: {a.get('como_explorar') or a.get('porque') or ''}" for a in ach)
                    + "\n- " + R.formation_hypothesis(g, fa, fb, ach[0]).split(". ", 1)[-1])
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
    _keys = {(str(e.get("player")), str(e.get("related"))) for e in subs}          # sem repetir a mesma troca
    _et = any((_f(e.get("minute")) or 0) > 95 for e in g.timeline if e.get("type") == "Goal") or \
        any((_f(e.get("minute")) or 0) > 100 for e in subs)
    _lim = 6 if _et else 5                                   # prorrogação: 1 troca a mais
    _lab = f"{len(_keys)} de {_lim} permitidas" if len(_keys) <= _lim else f"{len(_keys)}"
    nums = [f"Trocas feitas: {_lab}" + (f" (última aos {minute(max(_f(e.get('minute')) or 0 for e in subs))})"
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
    _left = max(0, _lim - len(_keys))
    direct = (f"{'sim' if low and _left > 0 else 'pouco'} — o candidato mais claro a sair em {g.pt(team)} era "
              f"**{first['player']}** (nota {fmt(first['rating'], 1)}, jogou até o fim)"
              + (f"; {who} ainda tinha {_left} troca(s)" if _left > 0 else "; as trocas já tinham acabado") + "."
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
    has_sh = a.get("chutes") is not None and b.get("chutes") is not None    # rodada 27x: sem mapa, sem dica de chutes
    if has_sh and b["chutes"] > a["chutes"] + 3:
        tips.append(f"Encurtar o espaço: {g.pt(o)} chutou {fmt(b.get('chutes'), 0)} vezes contra {fmt(a.get('chutes'), 0)} — "
                    f"bloco mais compacto e volante mais perto dos zagueiros.")
    if b.get("xg") is not None and a.get("xg") is not None and b["xg"] > a["xg"] + .4:
        tips.append(f"Proteger a área: o rival teve xG {fmt(b['xg'])} só no 1º tempo — cortar a bola antes do último passe.")
    if zs:
        lado = max((("esquerda", zs.get("left") or 0), ("meio", zs.get("center") or 0), ("direita", zs.get("right") or 0)),
                   key=lambda kv: kv[1])
        if lado[1] >= 40:
            tips.append(f"Fechar a {lado[0]} deles ({lado[1]}% dos ataques): dobrar a marcação com o ponta voltando.")
    if has_sh and a["chutes"] <= 3:
        tips.append("Criar mais: só " + fmt(a.get("chutes"), 0) + " chute(s) no 1º tempo — mais gente na área e passe "
                    "vertical cedo.")
    if h1[team] < h1[o]:
        tips.append("Atrás no placar: subir a linha e colocar um homem a mais no meio para ganhar a segunda bola.")
    reading = []
    f2 = R._fmt_window(g, w2)
    if f2:
        reading.append("O que aconteceu depois (2º tempo): " + f2 + ".")
    direct = (f"no intervalo, o ponto de atenção para {g.pt(team)} era: " + (tips[0][0].lower() + tips[0][1:] if tips
                                                                            else ("manter o que funcionava — o 1º tempo foi equilibrado nos números."
                                                                                  if has_sh else "a fonte não separa os chutes por tempo; "
                                                                                  "o que há é o placar do 1º tempo acima.")))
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
def _shootout_head(g: Game, q: str, team: str) -> str:
    """Rodada 27q — "por que a Argentina foi campeã?" num jogo de 3 x 3 decidido nos pênaltis: a resposta tem de
    separar o tempo de jogo (empate) da disputa (4 x 2) e dizer como o título foi decidido."""
    so = R.shootout_summary(g)
    if not so:
        return ""
    # rodada 27r: só quando a pergunta é sobre resultado/título/classificação ("o que fez a França empatar em tão pouco
    # tempo?" não é sobre os pênaltis)
    if not re.search(r"campe|titulo|taca|venc|ganh|perd|classific|elimin|avanc|passou|decid|merec|resultado|levou",
                     _fold(q)):
        return ""
    w, l = so["winner"], so["loser"]
    final_hint = bool(re.search(r"campe|titulo|taca|final", _fold(q))) or \
        bool(re.search(r"\bfinal\b", _fold(" ".join(str(v) for v in g.meta.values() if isinstance(v, str)))))
    extra = g.events is not None and (pd.to_numeric(g.events.get("period"), errors="coerce") >= 3).any()
    tempo = "em 120 minutos (com prorrogação)" if extra else "no tempo normal"
    direct = (f"{g.pt(w)} {'ficou com o título' if final_hint else 'avançou'} nos **pênaltis "
              f"({so['w']} x {so['l']})**, depois do empate em **{g.score()}** {tempo}. "
              + ("O título não saiu do placar do jogo: saiu da disputa de pênaltis." if final_hint else
                 "A vaga não saiu do placar do jogo: saiu da disputa de pênaltis."))
    nums = []
    if g.has("xg"):
        nums.append(f"Chances no jogo (xG): {g.pt(g.home)} {fmt(g.v('xg', g.home))} × {g.pt(g.away)} "
                    f"{fmt(g.v('xg', g.away))}")
    lmiss = [p for p, t in so["misses"] if t == l]
    wmiss = [p for p, t in so["misses"] if t == w]
    if so["misses"]:
        nums.append(f"Pênaltis: {g.pt(w)} converteu {so['w']}" + (f" (errou: {', '.join(map(str, wmiss))})" if wmiss else "")
                    + f"; {g.pt(l)} converteu {so['l']}" + (f" (errou: {', '.join(map(str, lmiss))})" if lmiss else ""))
    reading = []
    if g.has("xg"):
        better = g.home if g.v("xg", g.home) > g.v("xg", g.away) else g.away
        reading.append(f"No jogo, quem criou mais foi {g.pt(better)}; "
                       + ("o título confirmou o volume de chances." if better == w else
                          "o título foi para quem criou menos — pênalti é loteria só em parte: goleiro e cobrança decidem."))
    if lmiss:
        reading.append(f"Na disputa, a diferença foram os erros de {g.pt(l)} ({', '.join(map(str, lmiss))}).")
    return _block(direct, nums, reading) + "\n\n---\n\n"


def h_why(g: Game, q: str, team: str, memory) -> Optional[str]:
    parts = [x for x in (R.r_story(g, _fold(q), team), R.r_deserved(g, _fold(q), team)) if x]
    sc = R.scenario(g)
    head = _shootout_head(g, q, team)
    if not parts and not sc and not head:
        return None
    return head + ((f"**Leitura do cenário:** {sc}\n\n---\n\n" if sc else "") + "\n\n---\n\n".join(parts))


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


# ================================================================================================ rodada 27o
def _rating_src(g: Game) -> str:
    return "nota do laboratório, pelos lances" if getattr(g, "_lab_rating", False) else "nota da fonte (FotMob)"


EV_MAP = {"equipe": "team", "jogador": "player", "minutos": "minutes", "nota": "rating", "gols": "totalGoals",
          "assistencias": "goalAssists", "finalizacoes": "totalShots", "finalizacoes_no_alvo": "shotsOnTarget",
          "xg": "xg", "passes_decisivos": "chances_created", "passes_certos": "accurate_passes",
          "passes": "accurate_passes_total", "dribles": "dribbles_succeeded", "toques": "touches",
          "perdas_de_posse": "dispossessed", "desarmes": "matchstats.headers.tackles", "interceptacoes": "interceptions",
          "recuperacoes": "recoveries", "faltas_cometidas": "foulsCommitted", "faltas_sofridas": "was_fouled",
          "posicao": "position"}


def ensure_players(g: Game) -> None:
    """Jogo com LANCES não traz a tabela por jogador da FotMob: monta a mesma tabela pelos lances (nota do laboratório)."""
    if (g.players is not None and not g.players.empty) or g.events is None:
        return
    try:
        from src.metrics.player_rating import match_ratings

        t = match_ratings(g.events)
    except Exception:
        return
    if t is None or t.empty:
        return
    g.players = t.rename(columns=EV_MAP)
    g._lab_rating = True


def all_names(g: Game) -> List[str]:
    names: List[str] = []
    if g.players is not None and not g.players.empty:
        names += list(g.players["player"].dropna().astype(str))
    if g.lineups is not None and not g.lineups.empty and "player_name" in g.lineups:
        names += list(g.lineups["player_name"].dropna().astype(str))
    if g.events is not None and "player_name" in g.events:
        names += list(g.events["player_name"].dropna().astype(str).unique())
    return list(dict.fromkeys(names))


def coaches(g: Game) -> List[str]:
    lu = g.lineups
    if lu is None or lu.empty or "coach" not in lu:
        return []
    return [str(c) for c in lu["coach"].dropna().unique() if str(c).strip()]


def players_in(g: Game, q: str) -> List[str]:
    """Todos os jogadores citados na pergunta (na ordem), tolerando erro de digitação e nome curto ('messi').
    Rodada 28o: apelidos ("Dibu") e nome em duas palavras ("Emiliano Martínez") viram UM jogador — antes "martinez"
    puxava também o Lautaro Martínez."""
    fq = _fold(q)
    for nick, real in NICKNAMES.items():
        fq = re.sub(rf"\b{nick}\b", real, fq)
    words = [w for w in re.sub(r"[^a-z ]", " ", fq).split() if len(w) >= 3 and w not in STOP]
    tnames = {w for t in g.teams for w in re.sub(r"[^a-z ]", " ", _fold(t) + " " + _fold(g.pt(t))).split()}
    words = [w for w in words if not any(_sim(w, t) >= .8 for t in tnames)]
    parts = {n: [x for x in re.sub(r"[^a-z ]", " ", _fold(n)).split() if len(x) >= 3] for n in all_names(g)}

    def cands(w):
        return {n for n, xs in parts.items() if any(_sim(w, x) >= .8 for x in xs)}
    out: List[str] = []
    for i, w in enumerate(words):
        c = cands(w)
        if not c or c & set(out):
            continue
        if len(c) > 1:                                   # sobrenome repetido: desempata pela palavra vizinha
            near = [words[j] for j in (i - 1, i + 1) if 0 <= j < len(words)]
            both = {n for n in c if any(_sim(v, x) >= .8 for v in near for x in parts[n])}
            if both:
                c = both
        best = max(c, key=lambda n: max(_sim(w, x) for x in parts[n]))
        out.append(best)
    return out


def _pteam(g: Game, name: str) -> Optional[str]:
    p = _players(g)
    if not p.empty and (p["player"] == name).any():
        return str(p.loc[p["player"] == name, "team"].iloc[0])
    if g.events is not None and "player_name" in g.events:
        t = g.events.loc[g.events["player_name"] == name, "team_name"].dropna()
        if not t.empty:
            return str(t.mode().iloc[0])
    lu = g.lineups
    if lu is not None and not lu.empty and (lu["player_name"] == name).any():
        return str(lu.loc[lu["player_name"] == name, "team_name"].iloc[0])
    return None


def _prow(g: Game, name: str) -> Dict[str, Any]:
    p = _players(g)
    if p.empty or not (p["player"] == name).any():
        return {}
    return {k: v for k, v in p[p["player"] == name].iloc[0].to_dict().items() if not (isinstance(v, float) and pd.isna(v))}


def _lane(y: float) -> str:
    return "esquerda" if y < 26.7 else ("direita" if y > 53.3 else "meio")


DEF_SIDE = {"esquerda": "o lado DIREITO da defesa adversária", "direita": "o lado ESQUERDO da defesa adversária",
            "meio": "o meio (entre os zagueiros e os volantes)"}


# ------------------------------------------------------------------------------------------------- resultado / pênaltis
def h_result(g: Game, q: str, team: str, memory) -> Optional[str]:
    so = g.shootout or []
    nums = [f"Placar: {g.score()}" + (" (com prorrogação)" if g.events is not None and
                                      (pd.to_numeric(g.events.get("period"), errors="coerce") >= 3).any() else "")]
    final_hint = bool(re.search(r"\bfinal\b", _fold(" ".join(str(v) for v in g.meta.values() if isinstance(v, str))))) or \
        bool(re.search(r"campe|titulo|final", _fold(q)))
    if g.winner:
        direct = f"**{g.pt(g.winner)}** venceu: {g.score()}."
        if final_hint:
            direct += f" Se esta é a final, {g.pt(g.winner)} ficou com o título."
        return _block(direct, nums, [])
    if so:
        tally = {t: sum(1 for x in so if x["team"] == t and x["gol"]) for t in g.teams}
        win = max(g.teams, key=lambda t: tally[t]) if tally[g.home] != tally[g.away] else None
        seq = "; ".join(f"{x['player']} ({g.pt(x['team'])}) {'✅' if x['gol'] else '❌'}" for x in so)
        direct = (f"empate em {g.score()} no tempo de jogo; nos pênaltis **{g.pt(win)}** venceu "
                  f"{tally[win]} x {tally[g.other(win)]}." if win else f"empate em {g.score()}; pênaltis empatados na fonte.")
        if win and final_hint:
            direct += f" **{g.pt(win)} foi campeã(o).**"
        nums.append("Cobranças, na ordem: " + seq)
        misses = [x for x in so if not x["gol"]]
        reading = ["Erraram: " + ", ".join(f"{x['player']} ({g.pt(x['team'])})" for x in misses) + "."] if misses else []
        return _block(direct, nums, reading)
    return _block(f"empate em {g.score()}.", nums, [], "se o jogo foi para os pênaltis, esta fonte não registra a disputa "
                  "(só os lances do StatsBomb trazem as cobranças).")


_MINUTES_Q = re.compile(r"quantos minutos|quanto tempo .*(jogou|em campo|ficou)|minutos .*(jogou|em campo)|"
                        r"jogou quantos minutos|tempo em campo|que minuto .*(entrou|saiu)|quando .*(entrou|saiu)|"
                        r"\b(entrou|saiu) (em|aos|no) que minuto")


def h_player_minutes(g: Game, q: str) -> Optional[str]:
    """Rodada 28r: tempo em campo pela súmula (titular/entrada/saída/vermelho) — antes caía em "finalizações"."""
    if not _MINUTES_Q.search(_fold(q)) or len(str(q).split()) > 18:   # pergunta longa = composta, não é isso
        return None
    who = players_in(g, q)
    if not who:
        return None
    out = []
    p = _players(g)
    lu = g.lineups if isinstance(g.lineups, pd.DataFrame) else pd.DataFrame()
    tl = g.timeline
    for name in who[:3]:
        row = p[p["player"] == name] if not p.empty and "player" in p else pd.DataFrame()
        mins = row["minutes"].iloc[0] if len(row) and "minutes" in row else None
        st = lu.loc[lu["player_name"] == name].iloc[0] if not lu.empty and "player_name" in lu and \
            (lu["player_name"] == name).any() else None
        starter = None if st is None else bool(int(_f(st.get("is_starter")) or 0))
        sub_in = sub_out = None
        for e in tl or []:
            if e.get("type") != "Substitution" or _f(e.get("minute")) is None:
                continue
            if e.get("player") == name and sub_in is None:
                sub_in = int(_f(e.get("minute")))
            if e.get("related") == name and sub_out is None:
                sub_out = int(_f(e.get("minute")))
        how = ("titular" if starter else "reserva" if starter is False else "")
        if starter and sub_out is not None:
            how += f", saiu aos {sub_out}'"
        elif starter is False and sub_in is not None:
            how += f", entrou aos {sub_in}'" + (f" e saiu aos {sub_out}'" if sub_out is not None else "")
        if mins is not None and pd.notna(mins):
            if float(mins) == 0:
                out.append(f"**{name}** ficou no banco e não entrou ({g.score()}).")
            else:
                out.append(f"**{name}** jogou **{int(mins)} min**" + (f" ({how})" if how else "") + ".")
        elif starter is False and sub_in is None:
            out.append(f"**{name}** estava no banco e não aparece entrando ({g.score()}).")
        else:
            out.append(f"Não tenho os minutos de **{name}** neste jogo" + (f" ({how})" if how else "") +
                       " — a fonte não trouxe.")
    if not out:
        return None
    return "**Resposta direta:** " + " ".join(out) + \
        "\n\n_Minutos pela súmula: titular conta do início; quem entra, do minuto da troca; acréscimos não entram._"


# ------------------------------------------------------------------------------------------------- jogador: gols
def _player_shots(g: Game, name: str) -> pd.DataFrame:
    s = g.shots
    if s is None or s.empty or "player_name" not in s:
        return pd.DataFrame()
    return s[s["player_name"] == name].copy()


def h_player_goals(g: Game, q: str, team: str, memory) -> Optional[str]:
    who = players_in(g, q)
    if not who:
        return h_player(g, q, team, memory)
    name = who[0]
    sh = _player_shots(g, name)
    if sh.empty:
        return f"**Resposta direta:** não há finalizações de **{name}** registradas neste jogo ({g.score()})."
    sh["xg"] = pd.to_numeric(sh.get("xg"), errors="coerce")
    sh["gol"] = sh["outcome"].astype(str).str.contains("Goal|Gol", case=False, na=False)
    sh["pen"] = sh.get("kind", pd.Series("", index=sh.index)).astype(str).eq("Penalty") | \
        sh.get("situation", pd.Series("", index=sh.index)).astype(str).eq("Penalty")
    goals = sh[sh["gol"]]
    rows = []
    for r in sh.sort_values("minute").itertuples():
        tags = []
        if r.pen:
            tags.append("pênalti")
        else:
            sit = R.SIT.get(str(getattr(r, "situation", "") or ""), "")
            if sit:
                tags.append(sit)
            x, y = _f(getattr(r, "x", None)), _f(getattr(r, "y", None))
            if x is not None:
                tags.append("dentro da área" if x >= 102 and 18 <= (y or 40) <= 62 else "de fora da área")
        rows.append(f"{minute(r.minute)} · {'⚽ GOL' if r.gol else SHOT_PT.get(str(r.outcome), str(r.outcome))} · xG {fmt(r.xg)}"
                    + (f" · {', '.join(tags)}" if tags else ""))
    n, gl, xg = len(sh), int(sh["gol"].sum()), float(sh["xg"].sum())
    pens = int((goals["pen"]).sum())
    npxg = float(sh.loc[~sh["pen"], "xg"].sum())
    reading = []
    if pens:
        reading.append(f"{pens} dos {gl} gols foram de **pênalti** (cada um vale ~0,78 de xG): metade do trabalho foi "
                       f"sofrer/converter penalidade, não criar a chance.")
    if gl - xg >= .8:
        reading.append(f"Fez {gl} gols com xG {fmt(xg)}: **acima do esperado** — finalização de qualidade (ou goleiro mal).")
    elif xg - gl >= .8:
        reading.append(f"xG {fmt(xg)} para {gl} gol(s): desperdiçou chances boas.")
    inside = sum(1 for r in rows if "dentro da área" in r)
    if inside:
        reading.append(f"{inside} das {n - int(sh['pen'].sum())} finalizações de bola rolando saíram de dentro da área: "
                       f"ele aparece onde o gol acontece.")
    gm = sorted(float(x) for x in goals["minute"].dropna())
    for a, b in zip(gm, gm[1:]):
        if b - a <= 3:
            reading.append(f"Dois gols em ~{int(b - a) or 1} minuto(s) ({int(a)}' e {int(b)}'): o rival não se reorganizou "
                           f"depois do primeiro.")
    direct = (f"**{name}** fez {gl} gol(s) em {n} finalização(ões) (xG {fmt(xg)}" +
              (f"; sem pênaltis, xG {fmt(npxg)}" if pens else "") + ").")
    return _block(direct, rows, reading, "xG = chance média de gol daquele chute; pênalti ~0,78. A leitura do 'porquê' vem "
                  "dos números (local, tipo de jogada, minutos); o movimento sem bola não é medido.")


# ------------------------------------------------------------------------------------------------- jogador: melhorar
def h_player_improve(g: Game, q: str, team: str, memory) -> Optional[str]:
    who = players_in(g, q)
    if not who:
        return h_player(g, q, team, memory)
    name = who[0]
    d = _prow(g, name)
    if not d:
        return h_player(g, q, team, memory)
    items: List[Tuple[float, str, str]] = []

    def n(k):
        return _f(d.get(k)) or 0

    if n("totalShots") >= 2 and n("shotsOnTarget") / max(n("totalShots"), 1) < .4:
        items.append((2, f"finalizou {fmt(n('totalShots'), 0)} vezes e acertou o gol só {fmt(n('shotsOnTarget'), 0)}",
                      "escolher melhor a finalização: buscar o passe a mais ou chutar de posição melhor"))
    if n("xg") - n("totalGoals") >= .5:
        items.append((2.5, f"xG {fmt(n('xg'))} para {fmt(n('totalGoals'), 0)} gol(s) — deixou gol na mesa",
                      "converter as chances claras (frieza no 1 contra 1)"))
    tot, acc = n("accurate_passes_total"), n("accurate_passes")
    if tot >= 15 and acc / tot < .78:
        items.append((1.5, f"acertou {fmt(acc, 0)} de {fmt(tot, 0)} passes ({100 * acc / tot:.0f}%)",
                      "dar o passe mais simples quando pressionado; arriscar só no último terço"))
    if n("dispossessed") >= 3:
        items.append((2, f"perdeu a bola {fmt(n('dispossessed'), 0)} vezes",
                      "soltar a bola em 1–2 toques quando dois marcadores chegam; proteger com o corpo"))
    if n("passes_errados") >= 8:
        items.append((1, f"{fmt(n('passes_errados'), 0)} passes errados", "reduzir o passe forçado na intermediária"))
    if n("duelos_perdidos") >= 4:
        items.append((1.5, f"perdeu {fmt(n('duelos_perdidos'), 0)} duelos", "ganhar a posição antes do contato"))
    if n("foulsCommitted") >= 3:
        items.append((1, f"cometeu {fmt(n('foulsCommitted'), 0)} faltas", "marcar de lado, sem dar o bote de frente"))
    if n("dribbles_succeeded") == 0 and n("touches") >= 40 and str(d.get("setor", "")) == "ataque":
        items.append((1, "não completou drible", "variar o 1 contra 1 (mudar de ritmo, não só de direção)"))
    if n("matchstats.headers.tackles") + n("interceptions") + n("recoveries") <= 2 and n("minutes") >= 60:
        items.append((1, "quase não participou sem a bola (desarmes + interceptações + recuperações ≤ 2)",
                      "pressionar o primeiro passe do rival quando perde a bola (5 segundos de pressão)"))
    # perdas que viraram chance do rival (lances)
    try:
        if g.events is not None:
            from src.intelligence.lab_ai import player_intel as PI

            facts = PI.match_intel(g.events, name).get("afirmacoes") or []
            for f_ in facts:
                t = str(f_.get("texto") or "")
                if "viraram finaliza" in t and not re.search(r"\b0 delas\b", t):
                    items.append((2.5, t.rstrip("."), "proteger a bola no próprio campo — ali a perda vira chance do rival"))
    except Exception:
        pass
    if not items:
        return (f"**Resposta direta:** pelos números, **{name}** não teve um defeito claro neste jogo"
                + (f" (nota {fmt(d.get('rating'), 1)})" if d.get("rating") is not None else "") + " — o que melhorar "
                "estaria em detalhes que a estatística não mede (posicionamento, timing do movimento).")
    items.sort(key=lambda x: -x[0])
    rows = [f"**{a[0].upper() + a[1:]}** → {b}." for _, a, b in items[:5]]
    direct = f"o que mais pesou contra **{name}** foi: {items[0][1]}."
    return _block(direct, rows, [], "pelos números do jogo dele; a decisão em cada lance (opção de passe livre, "
                  "movimento sem bola) só o vídeo confirma.")


# ------------------------------------------------------------------------------------------------- anular jogador
def h_neutralize(g: Game, q: str, team: str, memory) -> Optional[str]:
    who = players_in(g, q)
    if not who:
        return None
    name = who[0]
    his = _pteam(g, name) or ""
    opp = g.other(his) if his in g.teams else ""
    d = _prow(g, name)
    nums, plan, reading = [], [], []

    def n(k):
        return _f(d.get(k)) or 0

    if d:
        # r28v: número que a fonte NÃO traz fica de fora (antes virava "xG 0" e "0 toques" — ausência ≠ zero)
        def has(k):
            return _f(d.get(k)) is not None

        shots = f"{fmt(n('totalShots'), 0)} finalizações" + (f" (xG {fmt(n('xg'))})" if has("xg") else "")
        parts = [f"{fmt(n('minutes'), 0)} min" if has("minutes") else "",
                 f"{fmt(n('totalGoals'), 0)} gol(s)" if has("totalGoals") else "",
                 shots if has("totalShots") else "",
                 f"{fmt(n('chances_created'), 0)} passes para finalização" if has("chances_created") else "",
                 f"{fmt(n('dribbles_succeeded'), 0)} dribles certos" if has("dribbles_succeeded") else "",
                 f"{fmt(n('touches'), 0)} toques" if has("touches") else ""]
        if any(parts):
            nums.append(" · ".join(p for p in parts if p))
    ev = g.events
    if ev is not None and "player_name" in ev:
        me = ev[ev["player_name"] == name]
        rec = ev[(ev.get("pass_recipient_name") == name)] if "pass_recipient_name" in ev else ev.iloc[0:0]
        rec = rec[rec["pass_outcome_name"].isna()] if "pass_outcome_name" in rec else rec
        if not me.empty:
            act = me[me["type_name"].isin(["Ball Receipt*", "Carry", "Dribble", "Shot", "Pass"])].dropna(subset=["x", "y"])
            if not act.empty:
                lanes = act["y"].map(_lane).value_counts(normalize=True)
                lane = lanes.idxmax()
                adv = act[act["x"] >= 80]
                z14 = adv[(adv["x"].between(80, 102)) & (adv["y"].between(26.7, 53.3))]
                nums.append("Onde ele joga: " + " · ".join(f"{k} {v * 100:.0f}%" for k, v in lanes.items())
                            + f" · {len(adv)} ações no terço final ({len(z14)} na entrada da área, a 'zona 14')")
                plan.append(f"**Fechar o corredor dele:** {lanes.max() * 100:.0f}% das ações foram pela {lane} — isso é "
                            f"{DEF_SIDE[lane]}. Lateral + volante do lado fazem a dobra; o ponta volta para fechar a "
                            f"linha de passe por fora.")
                if len(z14) >= 5:
                    plan.append(f"**Tirar a entrada da área:** {len(z14)} ações dele na zona 14 — um volante fixo na "
                                f"frente da zaga, sem sair na pressão, e a linha de 4 curta (sem espaço entre zagueiro e "
                                f"volante).")
            drb = me[me["type_name"] == "Dribble"]
            if len(drb):
                ok = drb["dribble_outcome_name"].eq("Complete").sum() if "dribble_outcome_name" in drb else None
                if ok is not None:
                    nums.append(f"Dribles: {int(ok)} certos de {len(drb)}")
                    if len(drb) >= 3:
                        plan.append("**Não dar o bote de frente:** marcar de lado, mandando-o para o pé ruim/linha de "
                                    "fundo, com cobertura pronta atrás (ele tenta o 1 contra 1).")
        if not rec.empty:
            feeders = rec["player_name"].value_counts().head(3)
            nums.append("Quem mais passou para ele: " + ", ".join(f"{k} ({v})" for k, v in feeders.items()))
            top = feeders.index[0]
            plan.append(f"**Cortar a fonte:** {top} deu {feeders.iloc[0]} passes certos para ele — pressionar {top} "
                        f"quando recebe e fechar a linha de passe entre os dois (marcação na sombra).")
        if "under_pressure" in me:
            pr = me[me["type_name"] == "Pass"]
            if len(pr) >= 10:
                up = pr[pr["under_pressure"].fillna(False).astype(bool)]
                if len(up) >= 4:
                    a1 = 100 * up["pass_outcome_name"].isna().mean()
                    a0 = 100 * pr[~pr["under_pressure"].fillna(False).astype(bool)]["pass_outcome_name"].isna().mean()
                    nums.append(f"Passe pressionado {a1:.0f}% certo × sem pressão {a0:.0f}%")
                    if a1 + 8 < a0:
                        plan.append("**Pressioná-lo na recepção:** sob pressão ele acerta bem menos — chegar junto no "
                                    "primeiro toque, sem deixá-lo girar.")
        if opp and "player_name" in ev:
            dp = ev[(ev["type_name"] == "Dribbled Past") & (ev["team_name"] == opp)]
            if not dp.empty:
                worst = dp["player_name"].value_counts().head(2)
                reading.append(f"Em {g.pt(opp)}, quem mais foi driblado no jogo: " +
                               ", ".join(f"{k} ({v}x)" for k, v in worst.items()) +
                               " — evitar deixar esse jogador sozinho no lado dele.")
    elif d:
        if n("dribbles_succeeded") >= 3:
            plan.append("**Dobrar a marcação no 1 contra 1:** completou vários dribles — marcação de lado e cobertura.")
        if n("chances_created") >= 3:
            plan.append("**Cortar o último passe:** criou várias finalizações — volante perto dele quando recebe de costas.")
        if n("totalShots") >= 4:
            plan.append("**Encurtar a distância de chute:** finalizou muito — não deixar o espaço da meia-lua livre.")
    if not plan:
        return None
    sh = _player_shots(g, name)
    if not sh.empty:
        pen = sh.get("kind", pd.Series("", index=sh.index)).astype(str).eq("Penalty").sum()
        if pen:
            reading.append(f"{int(pen)} finalização(ões) dele foram de pênalti — a falta dentro da área custou caro; "
                           f"marcar sem derrubar (corpo, não perna).")
    direct = (f"para anular **{name}** ({g.pt(his)}), {g.pt(opp) if opp else 'o rival'} deveria: "
              + re.sub(r"\*\*", "", plan[0]).split(":")[0].lower() + " — e os outros ajustes abaixo.")
    md = _block(direct, nums, reading)
    md += "\n\n**Plano para anulá-lo:**\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(plan, 1))
    return md + "\n\n_Limite: pelos lances/estatísticas do jogo; o movimento sem bola e a comunicação da defesa não são medidos._"


# ------------------------------------------------------------------------------------------------- comparar jogadores
def h_compare(g: Game, q: str, team: str, memory) -> Optional[str]:
    who = players_in(g, q)
    if len(who) < 2:
        return h_player(g, q, team, memory)
    a, b = who[:2]
    da, db_ = _prow(g, a), _prow(g, b)
    keys = [("rating", "Nota", 1), ("minutes", "Minutos", 0), ("totalGoals", "Gols", 0), ("goalAssists", "Assistências", 0),
            ("totalShots", "Finalizações", 0), ("xg", "xG", 2), ("chances_created", "Passes para finalização", 0),
            ("dribbles_succeeded", "Dribles certos", 0), ("touches", "Toques", 0), ("dispossessed", "Perdas de bola", 0)]
    rows = [f"{lab}: {a} {fmt(da.get(k), dec)} × {fmt(db_.get(k), dec)} {b}" for k, lab, dec in keys
            if da.get(k) is not None or db_.get(k) is not None]
    ra, rb = _f(da.get("rating")), _f(db_.get("rating"))
    if ra is not None and rb is not None and ra != rb:
        best = a if ra > rb else b
        direct = f"**{best}** foi melhor pela nota ({fmt(max(ra, rb), 1)} × {fmt(min(ra, rb), 1)}; {_rating_src(g)})."
    else:
        direct = f"comparação de {a} e {b} neste jogo:"
    return _block(direct, rows, [])


# ------------------------------------------------------------------------------------------------- ajuste por período
def _period(q: str) -> Tuple[float, float, str]:
    fq = _fold(q)
    if "prorrog" in fq:
        return 90, 125, "na prorrogação"
    if re.search(r"fim do jogo|final do jogo|acrescimo|ultimos minutos", fq):
        return 75, 95, "no fim do jogo"
    if re.search(r"primeiro tempo|1o tempo", fq):
        return 0, 45, "no primeiro tempo"
    return 45, 95, "no segundo tempo"


def h_adjust(g: Game, q: str, team: str, memory) -> Optional[str]:
    a, b, label = _period(q)
    if label == "na prorrogação" and not (g.events is not None and
                                          (pd.to_numeric(g.events.get("period"), errors="coerce") >= 3).any()) and \
            not any((_f(e.get("minute")) or 0) > 95 for e in g.timeline):
        return f"**Resposta direta:** este jogo não teve prorrogação ({g.score()})."
    w = R._window_stats(g, a, b)
    gl = [e for e in g.timeline if e.get("type") == "Goal" and a <= (_f(e.get("minute")) or -1) < b]
    subs = [e for e in g.timeline if e.get("type") == "Substitution" and a <= (_f(e.get("minute")) or -1) < b]
    nums = [f"Chutes {label}: " + (R._fmt_window(g, w) or "sem mapa de chutes nesse trecho")]
    if gl:
        nums.append("Gols " + label + ": " + "; ".join(f"{minute(e.get('minute'))} {e.get('player')} ({g.pt(e.get('team') or '')})"
                                                        for e in gl))
    if subs:
        nums.append("Trocas " + label + ": " + "; ".join(f"{minute(e.get('minute'))} {g.pt(e.get('team') or '')}: entra "
                                                          f"{e.get('player')}" for e in subs))
    tilt = {}
    if g.events is not None:
        m = pd.to_numeric(g.events["minute"], errors="coerce")
        part = g.events[(m >= a) & (m < b)]
        pas = part[part["type_name"] == "Pass"]
        for t in g.teams:
            tilt[t] = int(((pas["team_name"] == t) & (pd.to_numeric(pas["x"], errors="coerce") >= 80)).sum())
        if sum(tilt.values()):
            nums.append("Passes no terço final " + label + ": " + " × ".join(f"{g.pt(t)} {tilt[t]}" for t in g.teams))
    named = named_teams(g, q)
    targets = named if len(named) == 1 and not re.search(r"cada time|os dois|ambos", _fold(q)) else g.teams
    plans = []
    for t in targets:
        o = g.other(t)
        mine, theirs = w.get(t) or {}, w.get(o) or {}
        tips = []
        has_sh = mine.get("chutes") is not None and theirs.get("chutes") is not None   # rodada 27x: sem mapa, sem dica
        if has_sh and ((theirs.get("xg") or 0) > (mine.get("xg") or 0) + .3 or theirs["chutes"] > mine["chutes"] + 2):
            tips.append(f"proteger a entrada da área e encurtar o espaço entre meio e defesa: {g.pt(o)} chutou "
                        f"{fmt(theirs.get('chutes'), 0)} vezes{R.xgp(theirs.get('xg'))} {label} (a altura exata do bloco "
                        f"não é medida)")
        if has_sh and mine["chutes"] <= 2:
            tips.append(f"criar mais: só {fmt(mine.get('chutes'), 0)} chute(s) {label} — um meia a mais na área e "
                        f"cruzamento rasteiro para trás")
        if tilt and tilt.get(t, 0) < .6 * max(1, tilt.get(o, 0)):
            tips.append(f"recuperar o campo: {tilt.get(t, 0)} × {tilt.get(o, 0)} passes no terço final — saída mais longa "
                        f"no pivô e pressão no primeiro passe deles")
        tired = [e for e in g.timeline if e.get("type") == "Substitution" and e.get("team") == t]
        if len(tired) < 5 and label in ("na prorrogação", "no fim do jogo"):
            tips.append(f"usar as trocas que sobravam ({5 - len(tired)}) em quem já estava cansado, de preferência nos "
                        f"lados (onde mais se corre)")
        lead = (g.goals(t) or 0) - (g.goals(o) or 0)
        if not tips:                                     # rodada 27t: "equilibrado" só quando os números são parecidos
            mc, tc = mine.get("chutes", 0) or 0, theirs.get("chutes", 0) or 0
            mx, tx = mine.get("xg", 0) or 0, theirs.get("xg", 0) or 0
            if mc >= tc + 3 or mx >= tx + .3:
                both = f"{fmt(mc, 0)} chutes, xG {fmt(mx)} × {fmt(tc, 0)} e {fmt(tx)}" if mine.get("xg") is not None else f"{fmt(mc, 0)} × {fmt(tc, 0)} chutes"
                tips.append(f"manter a proposta que funcionou {label} ({both}) e só ajustar a execução — atenção ao contra-ataque se o rival subir")
            elif has_sh:
                tips.append("manter o plano — os números do trecho foram parecidos para os dois")
            else:                                        # rodada 27x: sem mapa de chutes não há como dizer "parecidos"
                tips.append("sem o mapa de chutes deste trecho não dá para medir o ajuste; o que há são os gols e as "
                            "trocas acima")
        plans.append(f"**{g.pt(t)}:** " + "; ".join(tips) + ".")
    direct = f"{label}, o ajuste mais claro: " + re.sub(r"\*\*[^*]+\*\*\s*", "", plans[0]).split(";")[0].rstrip(".") + "."
    md = _block(direct, nums, [])
    md += "\n\n**Ajuste por time:**\n" + "\n".join(f"- {x}" for x in plans)
    return md + "\n\n_Limite: leitura pelos números daquele trecho do jogo; cansaço e instrução do técnico não são medidos._"


# ------------------------------------------------------------------------------------------------- rodada 27o-b
STAT_COLS = [  # padrão da pergunta, coluna, rótulo, maior = "mais"
    (r"err\w* (mais )?passes?|passes? errad", "passes_errados", "passes errados"),
    (r"perd\w* (mais )?(a )?bola|perdas?|desarmad", "dispossessed", "perdas de bola"),
    (r"finaliz|chut|arremat", "totalShots", "finalizações"),
    (r"\bno gol\b|no alvo|enquadr", "shotsOnTarget", "finalizações no gol"),
    (r"\bxg\b|gols? esperad", "xg", "xG"),
    (r"driblou|dribles?", "dribbles_succeeded", "dribles certos"),
    (r"desarm", "matchstats.headers.tackles", "desarmes"),
    (r"(rasg|quebr)\w* (as |a )?linhas?|passes? verticais", "line_breaking_passes", "passes que quebram linhas"),
    (r"terco final", "passes_into_final_third", "passes para o terço final"),
    (r"chances? criad|passes? (para|de) finaliza|passes? decisiv|passes?[- ]chave", "chances_created", "passes para finalização"),
    (r"intercept", "interceptions", "interceptações"),
    (r"recuper", "recoveries", "recuperações"),
    (r"cri\w* (mais )?(chances?|jogadas?)|passes? (decisivos?|para finaliza)|assist", "chances_created",
     "passes para finalização"),
    (r"(sofreu|recebeu) (mais )?faltas?", "was_fouled", "faltas sofridas"),
    (r"(fez|cometeu|cometeram) (mais )?faltas?|mais faltoso|faltas? cometid", "foulsCommitted", "faltas cometidas"),
    (r"toques|tocou (mais )?na bola|participou", "touches", "toques na bola"),
    (r"acert\w* (mais )?passes?|passes? cert", "accurate_passes", "passes certos"),
    (r"cruzamentos?|cruzou", "cruzamentos", "cruzamentos"),
    (r"pressionou|pressoes|pressão", "pressoes", "pressões no portador"),
    (r"\bgols?\b|marcou", "totalGoals", "gols"),
]


def h_stat_rank(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'quem errou mais passes?' → ranking POR JOGADOR (antes respondia o total do time)."""
    fq = _fold(q)
    from src.intelligence.lab_ai.danger import DANGER, h_danger

    if DANGER.search(fq):                     # r28i: perigo tem várias faces — não só passes para finalização
        return h_danger(g, q, team, memory)
    if re.search(r"defensiv|\bdefesa\b|marcac|sem a bola|recompos", fq):   # r28o: "menos participou defensivamente"
        from src.intelligence.lab_ai.situations import h_def_influence     # não é ranking de toques na bola

        return h_def_influence(g, q, team, memory)
    if not re.search(r"\bquem\b|qual jogador|quais jogadores|que jogador|jogador(es)? (que|com)", fq):
        return None
    p = _players(g)
    if p.empty:
        return None
    hit = next(((col, lab) for pat, col, lab in STAT_COLS if re.search(pat, fq) and col in p), None)
    if not hit:
        return None
    col, lab = hit
    least = bool(re.search(r"\bmenos\b", fq))
    named = named_teams(g, q)
    t = p[p["team"] == named[0]] if len(named) == 1 else p
    t = t.assign(v=pd.to_numeric(t[col], errors="coerce")).dropna(subset=["v"])
    if least:
        t = t[t["minutes"].fillna(0) >= 45]
    if col in ("passes_errados", "dispossessed") and "position" in t and not re.search(r"goleir", fq):
        t = t[~t["position"].astype(str).str.contains("Goalkeeper|GK|Goleiro", case=False, na=False)]   # chutão do goleiro
    t = t.sort_values(["v", "minutes"], ascending=[least, True]).head(6)
    if t.empty:
        return f"**Resposta direta:** esta fonte não traz {lab} por jogador neste jogo."
    top = t.iloc[0]
    def _acc(r):
        tot, ok = _f(getattr(r, "accurate_passes_total", None)), _f(getattr(r, "accurate_passes", None))
        return f" · {fmt(ok, 0)}/{fmt(tot, 0)} certos ({100 * ok / tot:.0f}%)" if col == "passes_errados" and tot and ok is not None \
            else ""
    rows = [f"{r.player} ({g.pt(r.team)}) — {fmt(r.v, 2 if col == 'xg' else 0)} {lab} em {fmt(r.minutes, 0)} min{_acc(r)}"
            for r in t.itertuples()]
    per90 = (f" ({fmt(90 * top['v'] / top['minutes'], 1)} por 90 min)" if (_f(top.get("minutes")) or 0) >= 30 else
             (f" em só {fmt(top['minutes'], 0)} min (pouco tempo: taxa por 90 seria enganosa)" if _f(top.get("minutes")) else ""))
    direct = (f"quem {'menos' if least else 'mais'} teve {lab} foi **{top['player']}** ({g.pt(top['team'])}): "
              f"{fmt(top['v'], 2 if col == 'xg' else 0)}{per90}.")
    reading = []
    if col == "passes_errados" and "accurate_passes_total" in p:
        tot = _f(top.get("accurate_passes_total"))
        if tot:
            reading.append(f"Ele tentou {fmt(tot, 0)} passes: errar muito também é sinal de que a bola passava por ele "
                           f"(volume) — compare com a precisão de cada um.")
    return _block(direct, rows, reading, f"{_rating_src(g) if getattr(g, '_lab_rating', False) else 'números da fonte'}; "
                  "o ranking empata pelo menor tempo em campo.")


def h_errors_to_chances(g: Game, q: str, team: str, memory) -> Optional[str]:
    """'quais erros viraram chance do adversário?' → perdas de bola seguidas de finalização do rival em até 15 s."""
    ev = g.events
    if ev is None or ev.empty:
        return ("**Resposta direta:** para ligar cada erro à chance do rival preciso dos LANCES do jogo; esta fonte só "
                "traz estatísticas (não mostra o que aconteceu depois de cada perda de bola).")
    d = ev[pd.to_numeric(ev.get("period"), errors="coerce").fillna(1) <= 4].copy()
    d["t"] = pd.to_numeric(d["period"], errors="coerce").fillna(1) * 10000 + \
        pd.to_numeric(d["minute"], errors="coerce").fillna(0) * 60 + pd.to_numeric(d["second"], errors="coerce").fillna(0)
    d = d.sort_values(["t", "index_num"] if "index_num" in d else ["t"])
    lost = d[(d["type_name"].isin(["Dispossessed", "Miscontrol"])) |
             ((d["type_name"] == "Pass") & d["pass_outcome_name"].notna() &
              ~d["pass_outcome_name"].astype(str).isin(["Injury Clearance", "Unknown"])) |
             ((d["type_name"] == "Dribble") & d.get("dribble_outcome_name", pd.Series(index=d.index)).astype(str).eq("Incomplete"))]
    shots = d[d["type_name"] == "Shot"]
    rows, by_team = [], {}
    for r in lost.itertuples():
        nxt = shots[(shots["t"] > r.t) & (shots["t"] <= r.t + 15) & (shots["team_name"] != r.team_name)]
        if nxt.empty:
            continue
        sh = nxt.iloc[0]
        xg = _f(sh.get("shot_statsbomb_xg"))
        kind = {"Dispossessed": "perdeu a bola na disputa", "Miscontrol": "errou o domínio", "Pass": "errou o passe",
                "Dribble": "perdeu no drible"}.get(r.type_name, r.type_name)
        zone = "no próprio campo" if (_f(r.x) or 60) < 60 else "no campo de ataque"
        goal = str(sh.get("shot_outcome_name")) == "Goal"
        rows.append((xg or 0, f"{minute(r.minute)} — **{r.player_name}** ({g.pt(r.team_name)}) {kind} {zone} → "
                              f"{int(sh['t'] - r.t)} s depois, {sh.get('player_name')} finalizou (xG {fmt(xg)})"
                              + (" · ⚽ **GOL**" if goal else "")))
        by_team[r.team_name] = by_team.get(r.team_name, 0) + 1
    if not rows:
        return f"**Resposta direta:** nenhum erro com a bola virou finalização do rival em até 15 segundos em {g.score()}."
    rows.sort(key=lambda x: -x[0])
    tot = " · ".join(f"{g.pt(t)} {n}" for t, n in by_team.items())
    direct = f"{len(rows)} erro(s) viraram finalização do rival em até 15 s ({tot}). Os mais perigosos:"
    return _block(direct, [x for _, x in rows[:8]], [], "ligação por tempo (até 15 s entre a perda e o chute do rival); "
                  "erro de posicionamento sem a bola não é um lance registrado.")


HANDLERS: Dict[str, Callable] = {
    "estatistica": h_stat_rank, "erros_chance": h_errors_to_chances,
    "gols": h_goals, "jogador": h_player, "melhor": h_best, "cenario": h_scenario, "porque_resultado": h_why,
    "erros_time": h_errors, "defesa_fragil": h_weak_defense, "explorar": h_explore, "tecnico": h_coach,
    "proximo_plano": h_next_plan, "substituicoes": h_subs, "sub_faltou": h_missing_sub, "intervalo": h_halftime,
    "formacao": h_formation, "veredito": h_verdict,
    "resultado": h_result, "jogador_gols": h_player_goals, "jogador_melhorar": h_player_improve,
    "anular_jogador": h_neutralize, "comparar_jogadores": h_compare, "ajuste_tatico": h_adjust,
}
from src.intelligence.lab_ai.themes import COMBINABLE, THEME_HANDLERS  # noqa: E402  (rodada 27q)

HANDLERS.update(THEME_HANDLERS)
DEFAULT_TEAM = {"porque_resultado": "winner", "melhor": "winner"}
TEAM_INTENTS = ("erros_time", "defesa_fragil", "tecnico", "sub_faltou", "intervalo", "proximo_plano", "explorar",
                "ajuste_tatico")


_GAMES: Dict[Any, Game] = {}


def _game_memo(meta: Dict[str, Any], df, box, db, pt) -> Game:
    """Rodada 27q — o jogo montado (linha do tempo, chutes, notas por jogador) fica guardado para as próximas perguntas
    sobre o MESMO jogo (antes refeito a cada pergunta: ~0,3 s). Chave: id do jogo + os mesmos objetos de dados."""
    # o cache da tela devolve CÓPIAS (id muda a cada clique) → chave pelo conteúdo: tamanho e primeiro/último lance
    def _fp(d):
        try:
            if d is None or getattr(d, "empty", True):
                return None
            c = "event_id" if "event_id" in d else d.columns[0]
            return (len(d), str(d[c].iloc[0]), str(d[c].iloc[-1]))
        except Exception:                                   # noqa: BLE001
            return id(d)
    bfp = tuple(sorted((str(k), _fp(v) if hasattr(v, "columns") else str(type(v))) for k, v in (box or {}).items()))
    key = (meta.get("match_id"), meta.get("home_score"), meta.get("away_score"), _fp(df), bfp)
    g = _GAMES.get(key)
    if g is None:
        g = R.build_game(meta, df, box, db, pt)
        if g.teams:
            ensure_players(g)
        if len(_GAMES) >= 6:
            _GAMES.pop(next(iter(_GAMES)))
        _GAMES[key] = g
    g.pt = pt
    return g


def respond_cached(question: str, match_id: Any, force_intent: Optional[str] = None, pt: Callable[[str], str] = lambda x: x,
                   memory: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Rodada 27r — responde de novo SEM remontar o jogo (o "Era outra coisa?" do Assistente): usa o jogo guardado
    pelo `_game_memo`. `force_intent` = a interpretação escolhida pelo usuário; sem ela, reinterpreta o texto."""
    g = next((v for k, v in reversed(list(_GAMES.items())) if k[0] == match_id), None)
    if g is None:
        return None
    return respond(question, g.meta, g.events, {}, db=None, pt=pt, memory=memory, force_intent=force_intent, _game=g)


# rodada 28m (TIL-MATCH-002): "autores dos marcadores", "quem balançou a rede", "goleadores" = pergunta de GOLS
_SCORER_RX = re.compile(r"\b(marcador(es)?|goleador(es)?|autor(es)? d[oa]s? (gols?|marcador\w*|tentos?)|"
                        r"balanc\w* (a|as) redes?|quem (marcou|fez|anotou|converteu) (os |o |um |o primeiro |o segundo )?(gols?|tentos?)|"
                        r"quem (marcou|anotou)\??$|artilheir\w* d[oa] (jogo|partida)|quem fez os gols)")
_SCORER_NOT = re.compile(r"\b(por ?que|como evitar|como (o|a) .* sofreu|xg|deveria|poderia|faltou|melhor|pior)\b")


def is_scorer_question(question: str) -> bool:
    q = _fold(question)
    return bool(_SCORER_RX.search(q)) and not _SCORER_NOT.search(q)


def _respond_core(question: str, meta: Dict[str, Any], df, box, focus: str = "", db=None, pt: Callable[[str], str] = lambda x: x,
            memory: Optional[Dict[str, Any]] = None, min_conf: float = MIN_CONF, force_intent: Optional[str] = None,
            _game: Optional[Game] = None, _split_done: bool = False) -> Optional[Dict[str, Any]]:
    """Resposta do cérebro ou None (intenção incerta, tipo que outro motor resolve, ou o jogo não tem os números).
    Rodada 27o: monta o jogo ANTES de classificar — os nomes do jogo viram marcadores (xtimex/xjogadorx/xtecnicox)."""
    g = _game if _game is not None else _game_memo(meta, df, box, db, pt)
    if not g.teams:
        return None
    if force_intent and str(force_intent).startswith("cenario:"):     # rodada 27t: leitura de cenário escolhida
        from src.intelligence.lab_ai import scenarios as SC

        fn = SC.handler_by_name(force_intent)
        team = pick_team(g, question, focus, memory, "loser")
        try:
            md = fn(g, question, team, memory) if fn else None
        except Exception as exc:                           # noqa: BLE001
            R._log_error("cerebro_forcado_" + force_intent, exc)
            md = None
        if not md:
            return None
        src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
        return {"markdown": md + f"\n\n_Fonte: {src}; {g.score()}._", "intent": force_intent, "confianca": 1.0,
                "team": team, "probs": {}}
    if not force_intent:                                   # rodada 28r: "quantos minutos o Dudu jogou?"
        mins_md = h_player_minutes(g, question)
        if mins_md:
            return {"markdown": mins_md, "intent": "minutos", "confianca": 1.0, "team": focus or g.home, "probs": {}}
    if not force_intent and is_scorer_question(question):
        force_intent = "gols"
    if force_intent:                                       # rodada 27r: interpretação escolhida pelo usuário
        h = HANDLERS.get(force_intent)
        if h is None:
            return None
        team = pick_team(g, question, focus, memory, DEFAULT_TEAM.get(force_intent, "loser"))
        try:
            md = h(g, question, team, memory, db=db) if h is h_coach else h(g, question, team, memory)
        except Exception as exc:                           # noqa: BLE001
            R._log_error("cerebro_forcado_" + force_intent, exc)
            md = None
        if not md:
            sc = R.scenario(g)
            md = ((sc + "\n\n") if sc else "") + verdict(g, team) + \
                f"\n\n_Não achei números específicos para essa leitura neste jogo ({meta.get('data_source') or 'fonte'})._"
        src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
        return {"markdown": md + f"\n\n_Fonte: {src}; {g.score()}._", "intent": force_intent, "confianca": 1.0,
                "team": team, "probs": {}}
    teams = list(g.teams) + [pt(t) for t in g.teams]
    from src.intelligence.lab_ai import answer_judge as J

    # rodada 27u: pergunta COMPOSTA de treinador (vários pedidos numa mensagem longa) → um pedido por vez
    if not _split_done:
        from src.intelligence.lab_ai import composite as CP

        if CP.is_composite(question):
            team_c = pick_team(g, question, focus, memory, "loser")
            try:
                rc = CP.answer(g, question, team_c, memory)
            except Exception as exc:                       # noqa: BLE001
                R._log_error("cerebro_composta", exc)
                rc = None
            if rc:
                src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
                md = rc["markdown"] + f"\n\n_Fonte: {src}; {g.score()}._"
                return {"markdown": md, "intent": "composta", "confianca": 1.0, "team": team_c, "probs": {},
                        "fidelidade": round(J.score(question, md), 2), "partes": rc["n_parts"], "respondidas": rc["n_items"]}
    # rodada 27t: duas perguntas na mesma mensagem ("quem fez mais desarmes? e passes que rasgam linhas?") → uma cada
    if not _split_done:
        parts = split_questions(question)
        if len(parts) >= 2:
            outs = [respond(p_, meta, df, box, focus, db, pt, memory, min_conf, None, g, _split_done=True) for p_ in parts]
            outs = [o for o in outs if o]
            if len(outs) == len(parts):
                md = "\n\n---\n\n".join(f"**{i}. {parts[i - 1].strip().rstrip('?')}?**\n\n" +
                                          re.sub(r"\n\n_Fonte:[^\n]*_$", "", o["markdown"]) for i, o in enumerate(outs, 1))
                src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
                return {"markdown": md + f"\n\n_Fonte: {src}; {g.score()}._", "intent": "+".join(o["intent"] for o in outs),
                        "confianca": min(o["confianca"] for o in outs), "team": outs[0]["team"], "probs": {},
                        "fidelidade": min(o.get("fidelidade", 0) for o in outs)}
    names = J.cited_names(question, g)
    # rodada 27r/27t: TODAS as leituras de cenário que casam viram candidatas; o juiz escolhe a mais fiel à pergunta
    scen = None
    try:
        from src.intelligence.lab_ai import scenarios as SC

        cands = []
        for hit in SC.routes(question)[:6]:
            team0 = pick_team(g, question, focus, memory, "loser")
            try:
                md0 = hit[1](g, question, team0, memory)
            except Exception as exc:                         # noqa: BLE001
                R._log_error("cerebro_cenario_" + hit[0], exc)
                md0 = None
            if md0:
                cands.append(("cenario:" + hit[0], md0, team0))
        if cands:
            b = J.best(question, [(c[0], c[1]) for c in cands], names)
            team0 = next(c[2] for c in cands if c[0] == b[0])
            scen = (b, team0, [c[0] for c in cands])
    except Exception as exc:                                 # noqa: BLE001
        R._log_error("cerebro_cenario", exc)
    src0 = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
    if scen and scen[0][0] == "cenario:h_stat_rank":       # o ranking por jogador É a intenção "estatistica"
        scen = ((("estatistica",) + scen[0][1:]), scen[1], scen[2])
    if scen and scen[0][2] >= .5:
        (lab, md0, fid), team0, alts = scen
        return {"markdown": md0 + f"\n\n_Fonte: {src0}; {g.score()}._", "intent": lab, "confianca": 1.0,
                "team": team0, "probs": {}, "fidelidade": round(fid, 2), "alternativas": alts}
    cls = _classified(question, meta, g, focus, db, pt, memory, min_conf, J, names)
    if scen and (cls is None or scen[0][2] >= (cls.get("fidelidade") or 0)):
        (lab, md0, fid), team0, alts = scen
        return {"markdown": md0 + f"\n\n_Fonte: {src0}; {g.score()}._", "intent": lab, "confianca": 1.0,
                "team": team0, "probs": {}, "fidelidade": round(fid, 2), "alternativas": alts}
    return cls



def _focus_of(g: Game, question: str, md: str):
    """Rodada 27v: o que fica na MEMÓRIA da conversa — o jogador protagonista da resposta e o número perguntado."""
    fq = _fold(question)
    stat = next((lab for pat, col, lab in STAT_COLS if re.search(pat, fq)), None)
    head = (md or "").split("\n\n")[0][:500]
    names = set(all_names(g))
    foco = next((b for b in re.findall(r"\*\*([^*]+)\*\*", head) if b in names), None)
    return foco, stat


def respond(question: str, meta: Dict[str, Any], df, box, focus: str = "", db=None, pt: Callable[[str], str] = lambda x: x,
            memory: Optional[Dict[str, Any]] = None, min_conf: float = MIN_CONF, force_intent: Optional[str] = None,
            _game: Optional[Game] = None, _split_done: bool = False) -> Optional[Dict[str, Any]]:
    """Rodada 27v: (1) pergunta de CONTINUAÇÃO ("como isso influenciou o Y?") liga à resposta anterior pela memória;
    (2) o cérebro de sempre; (3) sem resposta (ou com confiança baixa), a leitura direta do tema da pergunta; (4) guarda
    na resposta o protagonista e o número, para a próxima pergunta."""
    g = _game if _game is not None else _game_memo(meta, df, box, db, pt)
    if not g.teams:
        return None
    # "Argentina x França 2022: por que…" → o prefixo só localiza o jogo; a pergunta é o resto
    m_pref = re.match(r"^\s*[^:?]{3,70}?\s(x|vs\.?|contra)\s[^:?]{2,50}?(19|20)\d{2}\s*[:,\-–]\s*(.{8,})$", question or "",
                      flags=re.I)
    if m_pref:
        question = m_pref.group(3)
    mem = memory or {}
    so = _score_only_answer(g, question) if not force_intent else None
    if so:                                                 # rodada 27x: jogo só com placar → diz o que existe e o que falta
        return {"markdown": so, "intent": "dados_limites", "confianca": 1.0, "team": g.teams[0], "probs": {},
                "fidelidade": 1.0, "foco_jogador": mem.get("foco_jogador"), "estat": mem.get("estat")}
    if not force_intent and len((question or "").split()) <= 25 and re.search(
            r"temperatura|\bclima\b|choveu|\bchuva\b|publico (no|do|presente)|público (no|do|presente)|quantos torcedores|"
            r"\brenda\b|bilheteria|horario do jogo|que horas", question or "", flags=re.I):
        src = "🟢 lances" if g.has_events else "📊 estatísticas"
        md = (f"Esse dado **não é medido** pelas fontes deste jogo ({src}): clima, temperatura, público e renda não vêm "
              f"nos dados que o laboratório recebe — qualquer número seria invenção.\n\nPosso responder sobre o que "
              f"aconteceu em campo: placar, chances, posse, passes, duelos e cada jogador.")
        return {"markdown": md, "intent": "dados_limites", "confianca": 1.0, "team": g.teams[0], "probs": {},
                "fidelidade": 1.0, "foco_jogador": mem.get("foco_jogador"), "estat": mem.get("estat")}
    if not force_intent and len((question or "").split()) <= 25 and re.search(r"quil[oô]metr|\bkm\b|correu|distancia percorrida|distância percorrida|"
                                      r"velocidade m[aá]xima|sprints?\b", question or "", flags=re.I):
        from src.intelligence.lab_ai import themes as TH        # físico: nunca inventa — diz o que a fonte mede

        md = TH.h_data_limits(g, question, g.teams[0], memory)
        from src.intelligence.lab_ai import coach as _CO

        _cited = _CO.teams_in_order(g, question)
        if md and _cited:                                       # rodada 27w: diz de qual time está falando
            md = f"Sobre **{g.pt(_cited[0])}**: " + md[:1].lower() + md[1:]
        if md:
            return {"markdown": md, "intent": "dados_limites", "confianca": 1.0, "team": g.teams[0], "probs": {},
                    "fidelidade": 1.0, "foco_jogador": mem.get("foco_jogador"), "estat": mem.get("estat")}
    if not force_intent and not _split_done and mem.get("intent"):
        from src.intelligence.lab_ai import followup as FU

        try:
            fu = FU.answer(g, question, mem)
        except Exception as exc:                           # noqa: BLE001
            R._log_error("cerebro_continuacao", exc)
            fu = None
        if fu:
            return {"markdown": fu, "intent": "continuacao", "confianca": 1.0, "team": mem.get("team") or g.teams[0],
                    "probs": {}, "fidelidade": 1.0, "foco_jogador": mem.get("foco_jogador"), "estat": mem.get("estat")}
    if not force_intent and not _split_done:          # rodada 28o: relatório completo, dois jogadores, goleiros
        from src.intelligence.lab_ai import longform as LF

        team_lf = pick_team(g, question, focus, memory, "loser")
        lf = LF.answer(g, question, team_lf, memory)
        if lf:
            from src.intelligence.lab_ai import answer_judge as J

            src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
            md = lf[1] + f"\n\n_Fonte: {src}; {g.score()}._"
            r = {"markdown": md, "intent": lf[0], "confianca": 1.0, "team": team_lf, "probs": {},
                 "fidelidade": round(J.score(question, md), 2)}
            r["foco_jogador"], r["estat"] = _focus_of(g, question, md)
            return r
    from src.intelligence.lab_ai import composite as _CP

    _hit_full = None
    if not force_intent and not _CP._is_long(question):
        from src.intelligence.lab_ai import coach as CO

        _hit_full = CO.route(g, question, pick_team(g, question, focus, memory, "loser"), memory)
    if not force_intent and not _split_done and not _hit_full and not _CP._is_long(question):
        # rodada 27w: duas perguntas curtas na mesma mensagem → cada uma passa pelo cérebro INTEIRO (inclusive as
        # leituras de treinador) e as respostas saem numeradas; antes a 2ª parte caía numa leitura vizinha
        parts = split_questions(question)
        if len(parts) >= 2:
            outs = [respond(p_, meta, df, box, focus, db, pt, memory, min_conf, None, g, _split_done=True) for p_ in parts]
            if all(outs):
                from src.intelligence.lab_ai.clean import LEAD as _LEAD

                def _cap(x):
                    x = x.strip().rstrip("?")
                    return x[:1].upper() + x[1:]

                def _body(o):
                    b = _LEAD.sub("", re.sub(r"\n\n_Fonte:[^\n]*_$", "", o["markdown"]).strip())
                    return b[:1].upper() + b[1:]
                md = "\n\n---\n\n".join(f"**{i}. {_cap(parts[i - 1])}?**\n\n" + _body(o) for i, o in enumerate(outs, 1))
                src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
                r = {"markdown": md + f"\n\n_Fonte: {src}; {g.score()}._", "intent": "+".join(o["intent"] for o in outs),
                     "confianca": min(float(o.get("confianca") or 0) for o in outs), "team": outs[0].get("team"),
                     "probs": {}, "fidelidade": min(float(o.get("fidelidade") or 0) for o in outs)}
                r["foco_jogador"], r["estat"] = outs[-1].get("foco_jogador"), outs[-1].get("estat")
                return r
    if not force_intent:                              # rodada 27w: perguntas de treinador com leitura própria
        from src.intelligence.lab_ai import coach as CO

        hit = _hit_full
        if hit:
            src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
            md = CO.coverage_fix(g, question, hit[1])
            from src.intelligence.lab_ai import answer_judge as J

            _alias = {"h_formation": "formacao", "h_player_rank": "estatistica", "h_merit": "veredito", "h_worst": "melhor",
                      "h_goalkeeper": "goleiro", "h_high_press": "pressao"}      # rodada 27x: mesma intenção = mesmo nome
            r = {"markdown": md + f"\n\n_Fonte: {src}; {g.score()}._", "intent": _alias.get(hit[0], "treinador:" + hit[0]),
                 "confianca": 1.0,
                 "team": pick_team(g, question, focus, memory, "loser"), "probs": {},
                 "fidelidade": round(J.score(question, md), 2)}
            r["foco_jogador"], r["estat"] = _focus_of(g, question, md)
            return r
    r = _respond_core(question, meta, df, box, focus, db, pt, memory, min_conf, force_intent, g, _split_done)
    if not force_intent and not _split_done and (r is None or float(r.get("confianca") or 1) < .5):
        from src.intelligence.lab_ai import answer_judge as J
        from src.intelligence.lab_ai import composite as CP

        team = pick_team(g, question, focus, memory, "loser")
        try:
            sm = CP.single(g, question, team, memory)
        except Exception as exc:                           # noqa: BLE001
            R._log_error("cerebro_tema_direto", exc)
            sm = None
        if sm:
            fs = J.score(question, sm[1])
            fr = None if r is None else float(r.get("fidelidade") or J.score(question, r["markdown"]))
            low = r is not None and float(r.get("confianca") or 1) < .35
            if fr is None or fs >= fr + (0 if low else .1) or (low and fs >= fr - .05):
                src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
                r = {"markdown": sm[1] + f"\n\n_Fonte: {src}; {g.score()}._", "intent": "tema:" + sm[0],
                     "confianca": .6, "team": team, "probs": {}, "fidelidade": round(fs, 2)}
    if r:
        r["foco_jogador"], r["estat"] = _focus_of(g, question, r.get("markdown") or "")
        if not _split_done:                              # rodada 27w: o número pedido tem de estar na resposta
            from src.intelligence.lab_ai import coach as CO

            body = re.sub(r"\n\n_Fonte:[^\n]*_\s*$", "", r.get("markdown") or "")
            fixed = CO.coverage_fix(g, question, body)
            if fixed != body:
                r["markdown"] = fixed + (r["markdown"][len(body):] if r["markdown"].startswith(body) else "")
            r = _coverage_note(question, r)
    return r


def _coverage_note(question: str, r: Dict[str, Any]) -> Dict[str, Any]:
    """r28i (ASSIST-COVERAGE-AND-INFERENCE-001): confiança na INTENÇÃO ≠ cobertura da PERGUNTA. Quando a resposta não
    trata de algo que a pergunta pediu, o próprio texto diz o que ficou de fora (antes só o painel dizia "cobre 65%")."""
    from src.intelligence.lab_ai import answer_judge as J

    md = r.get("markdown") or ""
    miss = J.missing(question, md)
    if not miss:
        return r
    r["fidelidade"] = round(J.score(question, md), 2)
    r["nao_coberto"] = miss
    note = (f"_Esta resposta cobre só parte da pergunta: não tratou de {', '.join(miss)} — reformule pedindo só "
            f"isso para uma resposta própria._")
    m = re.search(r"\n\n_Fonte:[^\n]*_\s*$", md)
    r["markdown"] = (md[:m.start()] + "\n\n" + note + md[m.start():]) if m else (md + "\n\n" + note)
    return r


SCORE_OK = re.compile(r"placar|resultado|quem (venceu|ganhou)|\bgols?\b|marcou|marcaram|intervalo|primeiro tempo|"
                      r"segundo tempo|virada|virou o (jogo|placar)|empat|ganho\b|ganhou|venceu|perdeu|quanto (foi|ficou)|"
                      r"como terminou|"
                      r"penalti|expuls|cart|quilomet|velocidade|sprint|temperatura|clima|publico")


def _score_only_answer(g: Game, question: str) -> Optional[str]:
    """Rodada 27x (crítica do ChatGPT: a prova não tinha jogo só com placar). Quando a base tem só placar e gols
    (sem estatística de time, números por jogador, escalação nem lances), pergunta que precisa desses dados recebe a
    resposta honesta — o que existe e o que falta — em vez de vazio ou do "não achei" genérico."""
    p = g.players
    rich = bool(g.T) or g.has_events or (isinstance(p, pd.DataFrame) and not p.empty) or \
        (isinstance(g.lineups, pd.DataFrame) and not g.lineups.empty)
    fq = _fold(question or "")
    if rich or (SCORE_OK.search(fq) and not re.search(r"merec|justo|azar|sorte|domin|eficien|posse|finaliz|chut", fq)):
        return None
    src = (g.meta or {}).get("data_source") or "fonte"
    goals = [e for e in g.timeline if e.get("type") == "Goal"]
    md = (f"Este jogo só tem **o placar e os gols** na base ({src}): {g.score()}. Não há estatísticas dos times, "
          f"números por jogador, escalação nem lances — responder isso seria inventar.")
    if goals:
        md += "\n\n**O que existe:**\n" + "\n".join(
            f"- {int(_f(e.get('minute')) or 0)}' {e.get('player') or 'autor não informado'} ({g.pt(str(e.get('team')))})"
            for e in goals)
    return md + ("\n\nSe o jogo tiver estatísticas em outra fonte (FotMob/ESPN), elas aparecem quando a partida for "
                 "baixada com detalhes.")


def split_questions(question: str) -> List[str]:
    """Separa '…? …?' em perguntas; a 2ª curta ('e passes que rasgam linhas?') herda o começo da 1ª ('quem fez mais')."""
    parts = [p.strip() for p in re.split(r"\?\s+", question.strip()) if len(p.strip().split()) >= 2]
    # rodada 27w: "…? Justifique com os dados." / "…? Apresente os números." é complemento da pergunta, não outra pergunta
    parts = [p for p in parts if not re.match(r"^(justifique|explique|apresente|mostre|detalhe|use|cite|fundamente|"
                                              r"responda)\b", _fold(p)) or len(p.split()) > 9]
    if len(parts) < 2 and len(question.split()) <= 25:
        # "qual foi o ponto forte do X e qual foi o ponto fraco do Y?" — dois pedidos sem "?" no meio
        m = re.split(r",?\s+e\s+(?=(?:qual|quais|quem|quantos|quantas|como|onde|por que|o que)\b)", question.strip(),
                     maxsplit=1, flags=re.I)
        if len(m) == 2 and min(len(x.split()) for x in m) >= 2:
            parts = [m[0].strip().rstrip("?"), m[1].strip()]
    if len(parts) < 2:
        return []
    out = [parts[0]]
    head = re.match(r"^((quem|qual|quais|que|quanto)\w*( (foi|teve|fez|deu|time|equipe|jogador))?( o| a| os| as)?( mais| menos)?)",
                    _fold(parts[0]))
    for p in parts[1:]:
        fp = _fold(p)
        if re.match(r"^e (o|a|os|as )?\w", fp) and len(fp.split()) <= 6 and head:
            p = head.group(1) + " " + re.sub(r"^e\s+", "", p, flags=re.I)
        out.append(p)
    return out


def _classified(question, meta, g, focus, db, pt, memory, min_conf, J, names):
    """Intenção pelo classificador (Naive Bayes / rede). Rodada 27t: as 3 leituras mais prováveis viram candidatas e o
    juiz escolhe a mais fiel; abaixo da confiança mínima só responde se a fidelidade à pergunta for alta (≥ 0,6)."""
    teams = list(g.teams) + [pt(t) for t in g.teams]
    y, p, probs = INTENT.classify(question, teams, all_names(g), coaches(g))
    if not y or y in SKIP:
        return None
    ranked = [(k, v) for k, v in sorted(probs.items(), key=lambda kv: -kv[1]) if k not in SKIP and k in HANDLERS]
    tries = [k for k, v in ranked[:3] if v >= .12] or [y]
    cands = []
    for yy in tries:
        team = pick_team(g, question, focus, memory, DEFAULT_TEAM.get(yy, "loser"))
        h = HANDLERS.get(yy)
        try:
            md = h(g, question, team, memory, db=db) if h is h_coach else h(g, question, team, memory)
        except Exception as exc:
            R._log_error("cerebro_" + yy, exc)
            md = None
        if md:
            cands.append((yy, md, team))
    if not cands:
        if p >= min_conf and y in TEAM_INTENTS:
            team = pick_team(g, question, focus, memory, DEFAULT_TEAM.get(y, "loser"))
            sc = R.scenario(g)                # sem o número específico: cenário + veredito, nunca a tabela genérica
            md = ((sc + "\n\n") if sc else "") + verdict(g, team) + \
                f"\n\n_Não achei os números específicos dessa pergunta neste jogo ({meta.get('data_source') or 'fonte'})._"
            cands = [(y, md, team)]
        else:
            return None
    lab, md, fid = J.best(question, [(c[0], c[1]) for c in cands], names)
    team = next(c[2] for c in cands if c[0] == lab)
    pl = probs.get(lab, p)
    if p < min_conf and not (fid >= .6 and pl >= .2):
        r2 = ranked[:2]                                    # rodada 27q: dividida entre dois temas vizinhos
        if not (len(r2) == 2 and p >= .3 and r2[0][0] in COMBINABLE and r2[1][0] in COMBINABLE
                and r2[0][1] + r2[1][1] >= .65):
            return None
    # rodada 27q: tema vizinho só entra se cobrir algo que a 1ª leitura não cobriu (rodada 27t: sem blocos repetidos)
    other = [c for c in cands if c[0] != lab and lab in COMBINABLE and c[0] in COMBINABLE and probs.get(c[0], 0) >= .2]
    for yy, md2, _ in other[:1]:
        if J.score(question, md + "\n\n" + md2, names) > fid + .08:
            md += f"\n\n---\n\n#### Também ligado à pergunta: {INTENT.INTENTS.get(yy, yy).lower()}\n\n{md2}"
            fid = J.score(question, md, names)
    src = "lances do jogo" if g.has_events else f"estatísticas da partida ({meta.get('data_source') or 'fonte'})"
    return {"markdown": md + f"\n\n_Fonte: {src}; {g.score()}._", "intent": lab, "confianca": round(pl, 3), "team": team,
            "probs": {k: round(v, 3) for k, v in sorted(probs.items(), key=lambda kv: -kv[1])[:3]},
            "fidelidade": round(fid, 2)}
