"""
Rodada 27q — respostas por TEMA para as intenções do banco de perguntas do usuário (criação, posse e construção,
transição, pressão, meio-campo, finalização, goleiro, bola parada, gestão do placar, comparar os times, escolha de
jogadores, alvo no rival e limites dos dados).

Padrão de toda resposta (pedido do usuário): conclusão direta → números do jogo → o que isso significa taticamente →
como aproveitar/corrigir → limite do dado. Nada é inventado: com LANCES (coordenadas StatsBomb, ataque para a direita
de cada time) os números saem dos eventos; só com ESTATÍSTICAS usa os raciocínios por número (reasoning.r_*); o que a
fonte não mede vira lacuna escrita.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.intelligence.lab_ai import reasoning as R
from src.intelligence.lab_ai.reasoning import Game, _block, _f, _fold, fmt

SET_PIECES = {"From Corner": "escanteio", "From Free Kick": "falta", "From Throw In": "lateral"}
CORR = ("esquerda", "meio", "direita")


# ------------------------------------------------------------------------------------------------- utilitários
def _ev(g: Game) -> Optional[pd.DataFrame]:
    df = g.events
    if df is None or getattr(df, "empty", True) or "type_name" not in df:
        return None
    per = pd.to_numeric(df.get("period"), errors="coerce")
    return df[per.fillna(1) < 5]                      # disputa de pênaltis não é jogo


def _focus(g: Game, q: str, team: str) -> List[str]:
    """Times da resposta: o citado na pergunta; "qual equipe/qual seleção/cada" → os dois."""
    from src.intelligence.lab_ai.brain import named_teams

    named = named_teams(g, q)
    fq = _fold(q)
    if len(named) == 1 and not re.search(r"\bqual (equipe|time|selecao)\b|\bcada\b|\bas equipes\b|\bos times\b|"
                                         r"\bas duas\b|\bos dois\b|\bambas\b", fq):
        return named
    return list(g.teams)


def _corridor(y: float) -> str:
    if y is None or pd.isna(y):
        return ""
    return "esquerda" if y < 80 / 3 else ("direita" if y > 160 / 3 else "meio")


def _shots(ev: pd.DataFrame, team: str) -> pd.DataFrame:
    s = ev[(ev["type_name"] == "Shot") & (ev["team_name"] == team)].copy()
    s["xg"] = pd.to_numeric(s.get("shot_statsbomb_xg"), errors="coerce").fillna(0)
    return s


def _n(v) -> str:
    return fmt(v, 0)


def _pct(a: float, b: float) -> str:
    return f"{100 * a / b:.0f}%" if b else "—"


def _src(g: Game) -> str:
    return "lances do jogo" if g.has_events else f"estatísticas da partida ({g.meta.get('data_source') or 'fonte'})"


def _join(parts: List[Optional[str]]) -> Optional[str]:
    parts = [p for p in parts if p]
    return "\n\n---\n\n".join(parts) if parts else None


def _r(fn, g: Game, q: str, team: str) -> Optional[str]:
    try:
        return fn(g, _fold(q), team)
    except Exception as exc:                          # noqa: BLE001
        R._log_error("tema_" + getattr(fn, "__name__", "?"), exc)
        return None


def _assists(ev: pd.DataFrame) -> pd.DataFrame:
    """Passe que antecede o chute (mesmo time, mesma posse, recebedor = quem chutou) — o 'passe-chave' dos lances."""
    rows = []
    ev = ev.sort_values(["period", "minute", "second", "index_num"] if "index_num" in ev else ["period", "minute", "second"])
    last_pass: Dict[Tuple, pd.Series] = {}
    for r in ev.itertuples(index=False):
        key = (getattr(r, "possession", None), r.team_name)
        if r.type_name == "Pass" and not (isinstance(getattr(r, "pass_outcome_name", None), str)
                                          and getattr(r, "pass_outcome_name")):
            last_pass[key] = r
        elif r.type_name == "Shot":
            p = last_pass.get(key)
            if p is not None and getattr(p, "pass_recipient_name", None) == r.player_name:
                rows.append({"team": r.team_name, "player": p.player_name, "xg": _f(getattr(r, "shot_statsbomb_xg", 0)) or 0,
                             "goal": getattr(r, "shot_outcome_name", None) == "Goal"})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------- criação
def h_creation(g: Game, q: str, team: str, memory) -> Optional[str]:
    ev = _ev(g)
    teams = _focus(g, q, team)
    if ev is None:
        return _join([_r(R.r_big_chances, g, q, team), _r(R.r_area, g, q, team)]) and \
            (_join([_r(R.r_big_chances, g, q, team), _r(R.r_area, g, q, team)]) +
             "\n\n_Limite: sem lances não há corredor nem tipo de jogada de cada chance; com o mapa de chutes da fonte, "
             "pergunte 'de onde saíram os chutes?'._")
    ast = _assists(ev)
    nums, reading, direct = [], [], []
    for t in teams:
        s = _shots(ev, t)
        if s.empty:
            nums.append(f"{g.pt(t)}: nenhuma finalização")
            continue
        s["corr"] = s["y"].map(_corridor)
        by = s.groupby("corr")["xg"].agg(["size", "sum"])
        corr_txt = " · ".join(f"{c} {int(by.loc[c, 'size'])} chutes (xG {fmt(by.loc[c, 'sum'])})" for c in CORR if c in by.index)
        pat = s["play_pattern_name"].fillna("Regular Play")
        sp = s[pat.isin(SET_PIECES)]
        ctr = s[pat.eq("From Counter")]
        box = s[(pd.to_numeric(s["x"], errors="coerce") >= 102) & pd.to_numeric(s["y"], errors="coerce").between(18, 62)]
        nums.append(f"**{g.pt(t)}** — {len(s)} chutes, xG {fmt(s['xg'].sum())}; por corredor: {corr_txt}; de dentro da área "
                    f"{len(box)} ({_pct(len(box), len(s))}); em contra-ataque {len(ctr)}; de bola parada {len(sp)} "
                    f"(xG {fmt(sp['xg'].sum())})")
        main = by["sum"].idxmax() if not by.empty else ""
        top = ast[ast["team"] == t].groupby("player")["xg"].agg(["size", "sum"]).sort_values("sum", ascending=False) \
            if not ast.empty else pd.DataFrame()
        served = []
        for pname, row in top.head(2).iterrows():
            k = int(row["size"])
            served.append(f"{pname} ({k} passe{'s' if k != 1 else ''} para chute, xG {fmt(row['sum'])})")
        who = f"; quem mais serviu: {', '.join(served)}" if served else ""
        kind = ("bola parada" if sp["xg"].sum() > .45 * s["xg"].sum() else
                "contra-ataque" if ctr["xg"].sum() > .35 * s["xg"].sum() else "jogada trabalhada")
        direct.append(f"{g.pt(t)} criou mais pelo **{main}** (maior xG) e principalmente em **{kind}**{who}")
        if main and by.loc[main, "sum"] > .5 * s["xg"].sum():
            reading.append(f"{g.pt(t)} concentrou mais da metade do perigo pelo {main}: o rival sabia por onde vinha — "
                           f"quem defende contra {g.pt(t)} começa protegendo esse corredor; para {g.pt(t)}, variar o lado "
                           f"evita ficar previsível.")
        if len(s) and len(box) / len(s) < .45:
            reading.append(f"Menos da metade dos chutes de {g.pt(t)} saiu de dentro da área: chegou, mas sem infiltrar — "
                           f"falta passe entre linhas/para trás da defesa, não volume.")
    return _block(". ".join(direct) + ".", nums, reading,
                  "corredor pela posição do chute (terços da largura); 'passe para chute' = último passe certo antes do "
                  "chute, na mesma posse.")


# ------------------------------------------------------------------------------------------------- posse e construção
def _passes(ev: pd.DataFrame, team: str) -> pd.DataFrame:
    p = ev[(ev["type_name"] == "Pass") & (ev["team_name"] == team)].copy()
    p["ok"] = p["pass_outcome_name"].isna() | p["pass_outcome_name"].astype(str).str.strip().eq("")
    for c in ("x", "end_x", "y", "end_y", "pass_length"):
        p[c] = pd.to_numeric(p.get(c), errors="coerce")
    return p


def h_possession(g: Game, q: str, team: str, memory) -> Optional[str]:
    ev = _ev(g)
    if ev is None:
        md = _join([_r(R.r_control, g, q, team), _r(R.r_passes, g, q, team), _r(R.r_long_balls, g, q, team)])
        return md
    teams = list(g.teams)
    tot = {t: len(_passes(ev, t)) for t in teams}
    allp = sum(tot.values()) or 1
    nums, reading, rank = [], [], {}
    for t in teams:
        p = _passes(ev, t)
        if p.empty:
            continue
        ok = p[p["ok"]]
        final3 = ok[ok["end_x"] >= 80]
        prog = ok[(ok["end_x"] - ok["x"] >= 10) & (ok["end_x"] >= 60)]
        longb = p[p["pass_length"] >= 32]
        up = p[p["under_pressure"].fillna(False).astype(bool)] if "under_pressure" in p else p.iloc[0:0]
        carries = ev[(ev["type_name"] == "Carry") & (ev["team_name"] == t)]
        cprog = carries[(pd.to_numeric(carries["end_x"], errors="coerce") - pd.to_numeric(carries["x"], errors="coerce") >= 10)]
        rank[t] = (len(final3), len(prog))
        nums.append(f"**{g.pt(t)}** — {_pct(len(p), allp)} dos passes do jogo, acerto {_pct(len(ok), len(p))}; "
                    f"{len(final3)} passes certos no terço final; {len(prog)} passes progressivos e {len(cprog)} conduções "
                    f"progressivas; bolas longas {len(longb)} ({_pct(int(longb['ok'].sum()), len(longb))} certas); "
                    f"sob pressão {len(up)} passes ({_pct(int(up['ok'].sum()), len(up))} certos)")
        org = ok.groupby("player_name").size().sort_values(ascending=False).head(2)
        pr = pd.concat([prog["player_name"], cprog["player_name"]]).value_counts().head(2)
        if len(org):
            reading.append(f"Em {g.pt(t)}, quem mais distribuiu: {', '.join(f'{n} ({v})' for n, v in org.items())}; quem mais "
                           f"levou a bola para frente: {', '.join(f'{n} ({v})' for n, v in pr.items())}.")
    named = _focus(g, q, team)
    if len(rank) == 2 and len(named) == 1:
        t = named[0]
        o = g.other(t)
        good = rank[t][0] >= rank[o][0]
        reading.insert(0, f"{g.pt(t)}: {rank[t][0]} passes certos no terço final contra {rank[o][0]} do rival — posse "
                          + ("produtiva (virou chegada)." if good else "pouco produtiva (circulou mais atrás do que chegou)."))
    if len(rank) == 2:
        a, b = teams
        poss = g.n(a) if tot[a] > tot[b] else g.n(b)
        terr = a if rank[a][0] > rank[b][0] else b
        direct = (f"{poss} teve mais a bola (pela parcela de passes); {g.n(terr)} chegou mais ao terço final "
                  f"({rank[terr][0]} × {rank[g.other(terr)][0]} passes certos lá)")
        if (tot[a] > tot[b]) != (terr == a):
            reading.insert(0, "Posse e chegada não andaram juntas: quem tinha a bola circulou atrás; o outro foi mais "
                              "direto — posse territorial não é controle de jogo.")
    else:
        direct = "construção pelos passes do jogo"
    return _block(direct + ".", nums, reading, "posse estimada pela parcela de passes (os lances não trazem o "
                  "cronômetro de posse); progressivo = avança 10+ m e termina no campo de ataque.")


# ------------------------------------------------------------------------------------------------- transição
def _recovery_to_shot(ev: pd.DataFrame, team: str, window: float = 15) -> Tuple[int, float, int]:
    ev = ev.copy()
    ev["t"] = pd.to_numeric(ev["minute"], errors="coerce") * 60 + pd.to_numeric(ev["second"], errors="coerce")
    rec = ev[(ev["team_name"] == team) & ev["type_name"].isin(["Ball Recovery", "Interception"])]
    shots = ev[(ev["team_name"] == team) & (ev["type_name"] == "Shot")]
    n, xg, goals = 0, 0.0, 0
    for r in rec.itertuples(index=False):
        hit = shots[(shots["period"] == r.period) & (shots["t"] >= r.t) & (shots["t"] <= r.t + window)]
        if not hit.empty:
            h = hit.iloc[0]
            n += 1
            xg += _f(h.get("shot_statsbomb_xg")) or 0
            goals += int(h.get("shot_outcome_name") == "Goal")
    return n, xg, goals


def h_transition(g: Game, q: str, team: str, memory) -> Optional[str]:
    ev = _ev(g)
    if ev is None:
        return ("**Resposta direta:** este jogo não tem lances, então não dá para separar contra-ataque de ataque "
                "organizado — a fonte só traz totais.\n\n" + (_r(R.r_big_chances, g, q, team) or "") +
                "\n\n_Limite: transição exige saber onde e quando a bola foi recuperada (lances com coordenadas)._")
    nums, reading, best = [], [], None
    for t in g.teams:
        s = _shots(ev, t)
        ctr = s[s["play_pattern_name"].eq("From Counter")]
        n, xg, gl = _recovery_to_shot(ev, t)
        nums.append(f"**{g.pt(t)}** — chutes em contra-ataque (classificação do StatsBomb): {len(ctr)} (xG {fmt(ctr['xg'].sum())}, "
                    f"{int((ctr['shot_outcome_name'] == 'Goal').sum())} gol); recuperação → chute em até 15 s: {n} "
                    f"(xG {fmt(xg)}, {gl} gol)")
        score = ctr["xg"].sum() + xg
        if best is None or score > best[1]:
            best = (t, score)
    o = g.other(best[0])
    reading.append(f"Se {g.pt(best[0])} ameaçou mais logo depois de recuperar, o problema de {g.pt(o)} foi a "
                   f"reorganização: perdeu a bola com gente demais à frente. Correção: proteger o meio na perda "
                   f"(volante fixo/pressão imediata) ou fazer a falta tática cedo; para explorar, atacar o espaço "
                   f"nas costas dos laterais que sobem.")
    return _block(f"{g.n(best[0])} foi mais perigoso na transição.", nums, reading,
                  "contra-ataque = jogada assim classificada nos lances; recuperação → chute conta só chute do mesmo "
                  "time em até 15 s.")


# ------------------------------------------------------------------------------------------------- pressão
def h_press(g: Game, q: str, team: str, memory) -> Optional[str]:
    ev = _ev(g)
    if ev is None:
        md = _r(R.r_defensive, g, q, team)
        return (md + "\n\n_Limite: sem lances não há altura nem número de pressões — só desarmes/interceptações._") if md else None
    nums, rows = [], {}
    for t in g.teams:
        o = g.other(t)
        pr = ev[(ev["team_name"] == t) & (ev["type_name"] == "Pressure")]
        x = pd.to_numeric(pr["x"], errors="coerce")
        rec = ev[(ev["team_name"] == t) & (ev["type_name"] == "Ball Recovery")]
        rx = pd.to_numeric(rec["x"], errors="coerce")
        cp = int(ev[(ev["team_name"] == t)]["counterpress"].fillna(False).astype(bool).sum()) if "counterpress" in ev else 0
        # PPDA: passes do rival no campo dele (60% de trás) ÷ ações defensivas nossas nessa zona (desarme, interceptação, falta)
        opp = _passes(ev, o)
        opp_build = int((opp["x"] < 72).sum())
        dfa = ev[(ev["team_name"] == t) & (pd.to_numeric(ev["x"], errors="coerce") >= 48) &
                 (ev["type_name"].isin(["Interception", "Foul Committed"]) |
                  ((ev["type_name"] == "Duel") & ev["duel_type_name"].astype(str).str.contains("Tackle", na=False)))]
        ppda = opp_build / len(dfa) if len(dfa) else None
        rows[t] = (len(pr), int((x >= 80).sum()), int((rx >= 60).sum()), ppda)
        nums.append(f"**{g.pt(t)}** — {len(pr)} pressões ({int((x >= 80).sum())} no terço de ataque, "
                    f"{_pct(int((x >= 80).sum()), len(pr))}); {len(rec)} recuperações ({int((rx >= 60).sum())} no campo "
                    f"de ataque); contrapressão logo após perder: {cp}; PPDA {fmt(ppda, 1) if ppda else '—'}")
        top = pr["player_name"].value_counts().head(2)
        if len(top):
            nums[-1] += f"; quem mais pressionou: {', '.join(f'{n} ({v})' for n, v in top.items())}"
    a, b = g.teams
    hi = a if rows[a][1] > rows[b][1] else b
    lo_ppda = min((t for t in g.teams if rows[t][3]), key=lambda t: rows[t][3], default=None)
    reading = [f"PPDA menor = pressão mais agressiva (o rival troca menos passes antes de sofrer uma ação defensiva)"
               + (f": {g.pt(lo_ppda)} ({fmt(rows[lo_ppda][3], 1)})." if lo_ppda else ".")]
    reading.append(f"Para escapar da pressão de {g.pt(hi)}: tirar a bola do lado pressionado rápido (inversão), usar o "
                   f"goleiro/terceiro zagueiro como apoio e atacar o espaço que a linha alta deixa atrás.")
    return _block(f"{g.n(hi)} pressionou mais alto ({rows[hi][1]} pressões no terço de ataque × {rows[g.other(hi)][1]}).",
                  nums, reading, "pressão e recuperação pelos lances; PPDA calculado aqui (passes do rival antes da "
                  "linha de 72 m ÷ desarmes, interceptações e faltas nossas a partir de 48 m).")


# ------------------------------------------------------------------------------------------------- meio-campo
def h_midfield(g: Game, q: str, team: str, memory) -> Optional[str]:
    ev = _ev(g)
    if ev is None:
        md = _join([_r(R.r_aerial, g, q, team), _r(R.r_control, g, q, team)])
        return (md + "\n\n_Limite: sem lances não dá para separar os duelos por zona do campo._") if md else None
    nums, sc = [], {}
    for t in g.teams:
        e = ev[ev["team_name"] == t]
        x = pd.to_numeric(e["x"], errors="coerce")
        mid = e[x.between(40, 80)]
        duel = e[e["type_name"] == "Duel"]
        won = duel["duel_outcome_name"].astype(str).str.contains("Won|Success", na=False).sum()
        aer_lost_opp = int(((ev["team_name"] == g.other(t)) & (ev["duel_type_name"] == "Aerial Lost")).sum())
        rec_mid = int((mid["type_name"] == "Ball Recovery").sum())
        pass_mid = int(((mid["type_name"] == "Pass") & mid["pass_outcome_name"].isna()).sum())
        sc[t] = rec_mid + won + pass_mid / 20
        nums.append(f"**{g.pt(t)}** — no terço do meio: {rec_mid} recuperações e {pass_mid} passes certos; duelos no "
                    f"chão ganhos: {int(won)}; duelos aéreos ganhos (o rival perdeu): {aer_lost_opp}")
        top = mid[mid["type_name"].isin(["Ball Recovery", "Interception", "Duel"])]["player_name"].value_counts().head(2)
        if len(top):
            nums[-1] += f"; quem mais apareceu no meio: {', '.join(f'{n} ({v})' for n, v in top.items())}"
    best = max(g.teams, key=lambda t: sc[t])
    reading = [f"Quem ganha as segundas bolas e recupera no meio decide onde o jogo acontece: com {g.pt(best)} "
               f"dominando essa faixa, {g.pt(g.other(best))} precisava de um volante a mais perto da bola ou de jogo "
               f"mais direto para pular o meio."]
    return _block(f"{g.n(best)} venceu a disputa do meio-campo pelos números de recuperação, duelos e passes nessa faixa.",
                  nums, reading, "terço do meio = 40 a 80 m do campo de cada time; duelos pelos lances.")


# ------------------------------------------------------------------------------------------------- finalização
def h_finishing(g: Game, q: str, team: str, memory) -> Optional[str]:
    parts = [_r(R.r_efficiency, g, q, team), _r(R.r_big_chances, g, q, team)]
    ev = _ev(g)
    if ev is not None:
        s = pd.concat([_shots(ev, t) for t in g.teams])
        if not s.empty:
            top = s.sort_values("xg", ascending=False).head(4)
            res = {"Goal": "gol", "Saved": "defendido", "Off T": "para fora", "Blocked": "bloqueado", "Post": "na trave",
                   "Wayward": "torto", "Saved to Post": "defendido na trave"}
            rows = [f"{int(_f(r.minute) or 0) + 1}' {r.player_name} ({g.pt(r.team_name)}) — xG {fmt(r.xg)}, "
                    f"{res.get(r.shot_outcome_name, r.shot_outcome_name)}" for r in top.itertuples()]
            parts.insert(0, "**As melhores chances do jogo:**\n" + "\n".join(f"- {x}" for x in rows))
    return _join(parts) or _r(R.r_shots, g, q, team)


# ------------------------------------------------------------------------------------------------- goleiro
def h_goalkeeper(g: Game, q: str, team: str, memory) -> Optional[str]:
    ev = _ev(g)
    if ev is None:
        return _r(R.r_on_target, g, q, team)
    nums, reading, saved_more = [], [], {}
    for t in g.teams:
        o = g.other(t)
        s = _shots(ev, o)
        on = s[s["shot_outcome_name"].isin(["Goal", "Saved", "Saved to Post"])]
        goals = int((on["shot_outcome_name"] == "Goal").sum())
        saves = len(on) - goals
        gk = ev[(ev["team_name"] == t) & (ev["position_name"].astype(str) == "Goalkeeper")]["player_name"].dropna()
        name = gk.mode().iloc[0] if len(gk) else f"goleiro de {g.pt(t)}"
        prevented = on["xg"].sum() - goals
        saved_more[t] = prevented
        nums.append(f"**{name}** ({g.pt(t)}) — {len(on)} chutes no alvo enfrentados, {saves} defesas, {goals} gols sofridos; "
                    f"xG dos chutes no alvo {fmt(on['xg'].sum())} → {'+' if prevented >= 0 else ''}{fmt(prevented)} "
                    f"gols evitados (estimativa)")
    best = max(g.teams, key=lambda t: saved_more[t])
    if all(v <= 0 for v in saved_more.values()):
        reading.append("Nenhum dos dois evitou gols além do esperado pelas chances — os gols saíram de chances que "
                       "costumam entrar (pênaltis contam aqui); o placar não foi decidido por milagre de goleiro.")
    reading.append("'Gols evitados' aqui = xG dos chutes no alvo menos gols sofridos — estimativa pela chance ANTES do "
                   "chute (o xG pós-chute/xGOT, que mede a colocação da bola, não vem nestes lances).")
    return _block(f"pelos chutes no alvo, a melhor atuação foi a do goleiro de {g.pt(best)} "
                  f"({'+' if saved_more[best] >= 0 else ''}{fmt(saved_more[best])} gols evitados, estimativa).", nums, reading,
                  "pênaltis da disputa não entram.")


# ------------------------------------------------------------------------------------------------- bola parada
def h_set_pieces(g: Game, q: str, team: str, memory) -> Optional[str]:
    ev = _ev(g)
    if ev is None:
        return _r(R.r_corners, g, q, team)
    nums, best = [], None
    for t in g.teams:
        s = _shots(ev, t)
        sp = s[s["play_pattern_name"].isin(SET_PIECES)]
        corners = int(((ev["team_name"] == t) & (ev["type_name"] == "Pass") &
                       (ev["pass_type_name"].astype(str) == "Corner")).sum())
        by = sp.groupby(sp["play_pattern_name"].map(SET_PIECES))["xg"].agg(["size", "sum"])
        det = " · ".join(f"{k} {int(r['size'])} (xG {fmt(r['sum'])})" for k, r in by.iterrows()) or "nenhum"
        goals = int((sp["shot_outcome_name"] == "Goal").sum())
        nums.append(f"**{g.pt(t)}** — {corners} escanteios; chutes de jogada de bola parada: {len(sp)}, xG "
                    f"{fmt(sp['xg'].sum())}, {goals} gol(s) — {det}")
        if best is None or sp["xg"].sum() > best[1]:
            best = (t, sp["xg"].sum())
    reading = [f"Bola parada foi arma de {g.pt(best[0])} (maior xG nessas jogadas)." if best[1] >= .3 else
               "Nenhum dos dois transformou bola parada em perigo real (xG baixo nessas jogadas): escanteio sem "
               "chute de qualidade é só volume."]
    reading.append("Defender bola parada: ver quem ganha o primeiro contato (duelos aéreos) e a segunda bola na entrada "
                   "da área — onde nasce o rebote.")
    return _block(f"{g.n(best[0])} tirou mais das bolas paradas.", nums, reading,
                  "jogada de bola parada = posse que começou em escanteio, falta ou lateral (classificação dos lances).")


# ------------------------------------------------------------------------------------------------- gestão do placar
def h_score_management(g: Game, q: str, team: str, memory) -> Optional[str]:
    teams = _focus(g, q, team)
    goals = sorted([e for e in g.timeline if e.get("type") == "Goal"], key=lambda e: _f(e.get("minute")) or 999)
    s = g.shots if g.shots is not None else pd.DataFrame()
    if s.empty or "minute" not in s:
        return _r(R.r_state, g, q, team) or _r(R.r_story, g, q, team)
    s = s.copy()
    s["m"] = pd.to_numeric(s["minute"], errors="coerce")
    xgcol = next((c for c in ("xg", "expected_goals", "shot_statsbomb_xg") if c in s), None)
    known = bool(xgcol) and pd.to_numeric(s[xgcol], errors="coerce").notna().any()     # rodada 34: sem xG na fonte, só os chutes (antes "xG 0 × 0")
    s["xg_"] = pd.to_numeric(s[xgcol], errors="coerce").fillna(0) if known else np.nan
    tcol = "team_name" if "team_name" in s else "team"
    end = float(max(s["m"].max() if len(s) else 90, 90))
    nums, reading = [], []
    for t in teams:
        o = g.other(t)
        cuts = [0.0] + [_f(e.get("minute")) or 0 for e in goals] + [end + 1]
        st = {"na frente": [0, 0.0, 0, 0.0, 0.0], "empatando": [0, 0.0, 0, 0.0, 0.0], "atrás": [0, 0.0, 0, 0.0, 0.0]}
        mine = theirs = 0
        for i in range(len(cuts) - 1):
            a, b = cuts[i], cuts[i + 1]
            lab = "na frente" if mine > theirs else ("atrás" if mine < theirs else "empatando")
            w = s[(s["m"] >= a) & (s["m"] < b)]
            st[lab][0] += int((w[tcol] == t).sum())
            st[lab][1] += float(w.loc[w[tcol] == t, "xg_"].sum())
            st[lab][2] += int((w[tcol] == o).sum())
            st[lab][3] += float(w.loc[w[tcol] == o, "xg_"].sum())
            st[lab][4] += b - a
            if i < len(goals):
                if goals[i].get("team") == t:
                    mine += 1
                else:
                    theirs += 1
        parts = [f"{k} ~{fmt(v[4], 0)} min: chutes {v[0]} × {v[2]}{R.xgp(v[1], v[3]) if known else ''}" for k, v in st.items() if v[4] > 0]
        nums.append(f"**{g.pt(t)}** — " + " · ".join(parts))
        ahead = st["na frente"]
        i, txt = (1, lambda v: f"xG {fmt(v[1])} × {fmt(v[3])}") if known else (0, lambda v: f"{v[0]} × {v[2]} chutes")
        if ahead[4] >= 10 and ahead[i + 2] > ahead[i]:
            reading.append(f"Na frente, {g.pt(t)} cedeu mais chance do que criou ({txt(ahead)}): "
                           f"recuou demais — administrar vantagem não é abrir mão da bola; manter um contra-ataque "
                           f"ameaçando segura o rival.")
        behind = st["atrás"]
        if behind[4] >= 10 and behind[i] > behind[i + 2]:
            reading.append(f"Atrás no placar, {g.pt(t)} reagiu: criou mais do que cedeu ({txt(behind)}).")
    blocks = []
    if len(s):
        s["bloco"] = (s["m"] // 15).clip(upper=7)
        for t in teams:
            by = s[s[tcol] == t].groupby("bloco")["xg_"].agg("sum" if known else "size")
            if len(by):
                k = int(by.idxmax())
                blocks.append(f"período mais perigoso de {g.pt(t)}: {k * 15}'–{k * 15 + 15}' ({'xG ' + fmt(by.max()) if known else fmt(by.max(), 0) + ' chutes'})")
    return _block(f"o placar mudou o comportamento — abaixo, chutes{' e xG' if known else ''} de cada time em cada situação do placar.",
                  nums + blocks, reading, "situação do placar pelos minutos dos gols; "
                  + ("xG pelos chutes da fonte." if known else "esta fonte não mede o xG de cada chute."))


# ------------------------------------------------------------------------------------------------- comparar os times
_TEAM_METRIC_WORDS = [  # padrão na pergunta (sem acento), chave da fonte, rótulo
    (r"\bxg\b|gols esperados", "xg", "xG"),
    (r"posse", "possession_pct", "posse (%)"),
    (r"escanteio", "corners", "escanteios"),
    (r"\bfaltas?\b", "fouls", "faltas cometidas"),
    (r"amarel", "yellow_cards", "amarelos"),
    (r"chutes? no gol|no alvo", "shots_on_target", "chutes no gol"),
    (r"grandes? chances?", "big_chances", "grandes chances"),
]


def direct_team_metrics(g: Game, q: str) -> Optional[str]:
    """Linha direta com o número de equipe que a pergunta pediu (só o que a fonte mede; nada vira zero)."""
    text = _fold(q or "")
    if len(g.teams) < 2:
        return None
    a, b = g.teams[0], g.teams[1]
    parts = []
    for pat, key, lab in _TEAM_METRIC_WORDS:
        if re.search(pat, text) and g.has(key):
            parts.append(f"{lab}: **{g.pt(a)} {fmt(g.v(key, a))} × {fmt(g.v(key, b))} {g.pt(b)}**")
    return " · ".join(parts) if parts else None


def h_compare_teams(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import strengths, verdict

    sc = R.scenario(g)
    nums, reading = [], []
    # rodada 28q: "qual foi o xG de cada time?" — o número pedido vem primeiro, antes da comparação geral
    asked = direct_team_metrics(g, q)
    if asked:
        nums.append(asked)
    for t in g.teams:
        st = strengths(g, t)
        if st:
            nums.append(f"**{g.pt(t)}** foi melhor em: " + "; ".join(x[1] for x in st[:3]))
    if not nums and not sc:
        return None
    reading.append(verdict(g, g.winner or g.home).replace("**Veredito:** ", ""))
    return (f"**Leitura do cenário:** {sc}\n\n" if sc else "") + _block(
        "comparação dos dois times pelo que cada um fez melhor.", nums, reading,
        "comparação pelos números que a fonte mede para os dois lados.")


# ------------------------------------------------------------------------------------------------- escolha de jogadores
DIMENSIONS = [  # (padrão na pergunta, rótulo, colunas candidatas na tabela por jogador)
    (r"cria|oportunidad|chance|assist|servir|passe decisiv", "criação", ["key_passes", "chances_created", "expected_assists", "xa", "assists"]),
    (r"progress|conduc|levar a bola|quebr|linha", "progressão", ["progressive_passes", "carries_progressive", "passes_final_third", "accurate_passes"]),
    (r"defen|desarm|intercept|recuper|marca", "defesa", ["tackles", "interceptions", "recoveries", "ball_recoveries", "clearances"]),
    (r"finaliz|chut|gol|decisiv", "finalização", ["xg", "expected_goals", "shots", "goals"]),
    (r"duel|fisic|forca|intensidade", "duelos", ["duels_won", "aerials_won", "ground_duels_won"]),
    (r"perde|posse|seguranca|pressao", "segurança com a bola", ["accurate_passes", "pass_accuracy", "dispossessed"]),
]


def h_player_choice(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _players

    fq = _fold(q)
    teams = _focus(g, q, team)
    p = _players(g)
    if p.empty:
        return None
    p = p[p["team"].isin(teams)]
    p = p[p["minutes"].fillna(0) >= 20]
    dim = next(((lab, cols) for pat, lab, cols in DIMENSIONS if re.search(pat, fq)), ("desempenho geral", []))
    cols = [c for c in dim[1] if c in p and pd.to_numeric(p[c], errors="coerce").notna().any()]
    if cols:
        z = sum((pd.to_numeric(p[c], errors="coerce").fillna(0) /
                 max(pd.to_numeric(p[c], errors="coerce").abs().max(), 1e-9)) for c in cols)
        if "dispossessed" in cols:
            z = z - 2 * pd.to_numeric(p["dispossessed"], errors="coerce").fillna(0) / max(pd.to_numeric(p["dispossessed"], errors="coerce").max(), 1)
        p = p.assign(score_=z / len(cols) * 90 / p["minutes"].clip(lower=30))
        lab = f"{dim[0]} por 90 min ({', '.join(cols)})"
    else:
        p = p.assign(score_=p["rating"])
        lab = "nota da partida"
    p = p.dropna(subset=["score_"]).sort_values("score_", ascending=False)
    if p.empty:
        return None
    low = bool(re.search(r"menos|pouco|abaixo|nao esta|contribuindo pouco|sair", fq))
    lst = p.tail(3).iloc[::-1] if low else p.head(3)
    rows = [f"{r.player} ({g.pt(r.team)}) — {fmt(r.score_, 2) if cols else fmt(r.rating, 1)} · nota {fmt(r.rating, 1)} · "
            f"{fmt(r.minutes, 0)} min" for r in lst.itertuples()]
    top = lst.iloc[0]
    reading = [f"Para a pergunta, o critério foi {lab}. "
               + ("Quem aparece no fim da lista produziu pouco no que foi pedido — não quer dizer que jogou mal em "
                  "tudo; confira a função dele antes de tirar do time." if low else
                  f"{top['player']} é a escolha pelos números deste jogo; um jogo só é amostra pequena — confirme com a "
                  f"temporada (Scout/Comparar).")]
    return _block(f"pelo critério de {dim[0]}, {'quem menos rendeu' if low else 'o destaque'} foi **{top['player']}**.",
                  rows, reading, "um jogo só; por 90 min com mínimo de 20 min em campo.")


# ------------------------------------------------------------------------------------------------- alvo no rival
def h_target_player(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Qual jogador do RIVAL atacar: o time "dono" da pergunta é o que quer explorar; o alvo é o outro."""
    from src.intelligence.lab_ai.brain import _players, named_teams

    named = named_teams(g, q)
    fq = _fold(q)
    rival = named[0] if len(named) == 1 and re.search(r"\b(do|da|de)\s+\w*\s*" + re.escape(_fold(g.pt(named[0])).split()[0]), fq) \
        else (named[0] if len(named) == 1 else team)
    ev = _ev(g)
    rows = []
    if ev is not None:
        e = ev[ev["team_name"] == rival]
        if not re.search(r"perde (mais )?a (bola|posse)|sair jogando|saida de bola|construcao|falta|cartao", fq):
            pos = e["position_name"].astype(str)
            e = e[~(pos.str.contains("Forward|Wing", na=False) & ~pos.str.contains("Wing Back", na=False))]
        cnt = pd.DataFrame({
            "driblado": e[e["type_name"] == "Dribbled Past"]["player_name"].value_counts(),
            "perdas": e[e["type_name"].isin(["Dispossessed", "Miscontrol"])]["player_name"].value_counts(),
            "duelos_perdidos": e[(e["type_name"] == "Duel") & e["duel_outcome_name"].astype(str).str.contains("Lost", na=False)]["player_name"].value_counts(),
            "faltas": e[e["type_name"] == "Foul Committed"]["player_name"].value_counts(),
            "passes_errados": e[(e["type_name"] == "Pass") & e["pass_outcome_name"].notna()]["player_name"].value_counts(),
        }).fillna(0)
        if not cnt.empty:
            cnt["indice"] = 2 * cnt["driblado"] + 1.5 * cnt["duelos_perdidos"] + cnt["perdas"] + .5 * cnt["faltas"] + .25 * cnt["passes_errados"]
            cnt = cnt.sort_values("indice", ascending=False).head(3)
            for n, r in cnt.iterrows():
                why = [f"{lab} {int(r[k])}x" for k, lab in (("driblado", "foi driblado"), ("duelos_perdidos", "perdeu duelo"),
                                                           ("perdas", "perdeu a bola"), ("faltas", "fez falta"),
                                                           ("passes_errados", "errou passe")) if r[k] >= 1]
                rows.append(f"{n} — " + ", ".join(why))
    else:
        from src.intelligence.lab_ai.brain import _low_players

        rows = _low_players(g, rival, 3, 30)
    if not rows:
        return None
    first = rows[0].split(" — ")[0]
    reading = [f"Plano: levar a bola para o setor de {first} e criar o 1 contra 1 (ou 2 contra 1 com o lateral) — "
               f"é onde {g.pt(rival)} mostrou mais falha neste jogo.",
               "Se o alvo é zagueiro/lateral que perde duelos, o atacante deve recebê-lo de frente, em velocidade; se é "
               "volante que perde a bola, pressionar ele na saída de bola."]
    return _block(f"o jogador de {g.pt(rival)} mais vulnerável neste jogo foi **{first}**.", rows, reading,
                  "um jogo só; índice = driblado ×2 + duelos perdidos ×1,5 + perdas + faltas ×0,5 + passes errados ×0,25.")


# ------------------------------------------------------------------------------------------------- limites dos dados
def h_data_limits(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai import availability as AV

    box = {"team_stats": pd.DataFrame({"stat_key": list(g.T)}) if g.T else None,
           "player_stats": g.players if g.players is not None and not g.players.empty else None}
    try:
        dm = AV.data_map(g.meta, g.events, box)
    except Exception:                                       # noqa: BLE001
        dm = None
    have = [r["analise"] for r in (dm or {}).get("linhas", []) if r["disponivel"]]
    miss = [r["analise"] for r in (dm or {}).get("linhas", []) if not r["disponivel"]]
    fq = _fold(q)
    phys = bool(re.search(r"fisic|velocidade|distancia|correu|sprint|intensidade|desgaste", fq))
    direct = (f"este jogo tem {(dm or {}).get('rotulo', 'dados parciais')}. "
              + ("Velocidade, distância percorrida e desgaste físico NÃO são medidos por esta fonte — qualquer número "
                 "sobre isso seria invenção. " if phys or not (dm or {}).get("fisico") else ""))
    nums = []
    if have:
        nums.append("Dá para analisar com número: " + ", ".join(have[:12]))
    if miss:
        nums.append("Não dá (a fonte não traz): " + ", ".join(miss[:12]))
    deriv = ("calculado aqui a partir dos lances (xG por corredor, PPDA, recuperação → chute)" if g.has_events else
             "contas simples sobre os totais da fonte (xG por chute, xG por 100 passes, % de acerto) — sem lances, nada "
             "de corredor por ação, PPDA real ou recuperação → chute")
    reading = [f"FATO = número da fonte (placar, chutes, passes); DERIVADO = {deriv}; INTERPRETAÇÃO = leitura tática "
               "desses números; HIPÓTESE = o que exigiria vídeo ou tracking (altura exata da linha, distâncias entre "
               "setores, intenção do técnico)."]
    if not g.has_events:
        reading.append("Para confirmar no vídeo: de onde nasceu cada chance (transição × ataque posicional), quem saiu "
                       "da posição em cada gol sofrido, a altura do bloco e os gatilhos de pressão.")
    return _block(direct, nums, reading, None)


THEME_HANDLERS = {
    "criacao": h_creation, "posse_construcao": h_possession, "transicao": h_transition, "pressao": h_press,
    "meio_campo": h_midfield, "finalizacao": h_finishing, "goleiro": h_goalkeeper, "bola_parada": h_set_pieces,
    "gestao_placar": h_score_management, "comparar_times": h_compare_teams, "escolha_jogadores": h_player_choice,
    "alvo_jogador": h_target_player, "dados_limites": h_data_limits,
}
# temas vizinhos: quando a rede fica dividida entre dois destes, a resposta cobre os dois
COMBINABLE = set(THEME_HANDLERS) | {"defesa_fragil", "explorar", "erros_time", "ajuste_tatico", "intervalo", "estatistica", "formacao"}
