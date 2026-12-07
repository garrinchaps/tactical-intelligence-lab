"""ASSIST-COVERAGE-AND-INFERENCE-001 (rodada 28i) — "quem criou mais perigo?" em várias dimensões.

A auditoria da Mesa mostrou o Assistente respondendo "quem mais criou perigo" só pelos passes para finalização (Di María,
4) com "confiança 100% · cobre 65%". Perigo tem várias faces e nenhuma sozinha responde à pergunta:

* **finalizou** — chutes e xG (qualidade das chances que ele mesmo teve);
* **criou** — passes que viraram chute e xA (xG dos chutes que nasceram do passe dele);
* **chegou** — ações dentro da área rival e conduções que entraram na área (só com lances).

A resposta mostra a tabela com todas as dimensões que a fonte mede, diz QUAL critério ordena ("pelo critério de xG + xA")
e aponta quando outro critério daria outro líder. Dimensão que a fonte não mede fica de fora (nunca vira zero).
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.intelligence.lab_ai.reasoning import Game, _fold, fmt

DANGER = re.compile(r"(quem|qual jogador|que jogador|quais jogadores)\b.*\b(mais )?(criou|crio|gerou|levou|causou)\w* "
                    r"(mais )?(perigo|amea[cs]a)|(quem|qual jogador|que jogador)\b.*\bmais (perigos[oa]|amea[cs]ador)|"
                    r"\bjogador mais perigoso\b|quem (mais )?(assustou|amea[cs]ou)")

BOX_X, BOX_Y0, BOX_Y1 = 102.0, 18.0, 62.0
DIMS = [("chutes", "Chutes"), ("xg", "xG"), ("passes_chute", "Passes p/ chute"), ("xa", "xA"),
        ("acoes_area", "Ações na área"), ("conducoes_area", "Conduções p/ área")]


def _in_box(x, y) -> pd.Series:
    x = pd.to_numeric(x, errors="coerce")
    y = pd.to_numeric(y, errors="coerce")
    return (x >= BOX_X) & (y >= BOX_Y0) & (y <= BOX_Y1)


def from_events(ev: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por jogador com as seis dimensões, pelos lances (período 5 = disputa de pênaltis fica fora)."""
    e = ev.copy()
    per = pd.to_numeric(e.get("period"), errors="coerce").fillna(1)
    e = e[per <= 4].reset_index(drop=True)
    if e.empty or "player_name" not in e:
        return pd.DataFrame()
    typ = e["type_name"].astype(str)
    xg = pd.to_numeric(e.get("shot_statsbomb_xg"), errors="coerce")
    rows: Dict[tuple, Dict[str, float]] = {}

    def add(player, team, key, val=1.0):
        if not isinstance(player, str) or not player:
            return
        r = rows.setdefault((player, team), {**{k: 0.0 for k, _ in DIMS}, "xg_pen": 0.0})
        r[key] += float(val)

    shot_idx = list(e.index[typ == "Shot"])
    for i in shot_idx:
        r = e.loc[i]
        v = 0.0 if pd.isna(xg.get(i)) else float(xg[i])
        add(r["player_name"], r.get("team_name"), "chutes")
        add(r["player_name"], r.get("team_name"), "xg", v)
        if str(r.get("shot_type_name") or "") == "Penalty":
            add(r["player_name"], r.get("team_name"), "xg_pen", v)
        # passe que gerou o chute: o último passe do MESMO time antes do chute, na mesma posse, para o finalizador
        j = i - 1
        while j >= 0 and i - j <= 6:
            pj = e.loc[j]
            if pj.get("team_name") == r.get("team_name") and str(pj.get("type_name")) == "Pass":
                same_poss = ("possession" not in e) or pj.get("possession") == r.get("possession")
                ok = pd.isna(pj.get("pass_outcome_name")) and same_poss and \
                    str(pj.get("pass_recipient_name") or "") == str(r["player_name"])
                if ok:
                    add(pj["player_name"], pj.get("team_name"), "passes_chute")
                    add(pj["player_name"], pj.get("team_name"), "xa", v)
                break
            j -= 1
    box = _in_box(e.get("x"), e.get("y"))
    for i in e.index[box & typ.isin(["Pass", "Carry", "Shot", "Dribble", "Ball Receipt*", "Ball Recovery"])]:
        add(e.at[i, "player_name"], e.at[i, "team_name"], "acoes_area")
    if "end_x" in e:
        enter = (typ == "Carry") & _in_box(e["end_x"], e.get("end_y")) & ~box
        for i in e.index[enter]:
            add(e.at[i, "player_name"], e.at[i, "team_name"], "conducoes_area")
    out = pd.DataFrame([{"player": p, "team": t, **v} for (p, t), v in rows.items()])
    out.attrs["xa_estimado"] = True       # rodada 28j: xA dos lances é ESTIMATIVA do laboratório, não o xA oficial
    return out


BOX_KEYS = {"chutes": ("totalShots", "shots_total", "total_shots"), "xg": ("xg", "expected_goals"),
            "passes_chute": ("chances_created", "key_passes"), "xa": ("xa", "expected_assists"),
            "acoes_area": ("touches_opp_box",)}


def from_players(p: pd.DataFrame) -> pd.DataFrame:
    """Jogo só com estatísticas (FotMob/ESPN): as dimensões que a fonte publica; as outras ficam de fora."""
    if p is None or p.empty or "player" not in p:
        return pd.DataFrame()
    out = pd.DataFrame({"player": p["player"], "team": p.get("team")})
    for k, cands in BOX_KEYS.items():
        for c in cands:
            if c in p and pd.to_numeric(p[c], errors="coerce").notna().any():
                out[k] = pd.to_numeric(p[c], errors="coerce")
                break
    return out


def table(g: Game) -> pd.DataFrame:
    if g.events is not None and not g.events.empty and "type_name" in g.events:
        t = from_events(g.events)
    else:
        t = from_players(g.players)
    if t.empty:
        return t
    est = bool(t.attrs.get("xa_estimado"))
    if g.players is not None and not g.players.empty and "minutes" in g.players:
        mins = dict(zip(g.players["player"], pd.to_numeric(g.players["minutes"], errors="coerce")))
        t["minutos"] = t["player"].map(mins)
    have = [k for k, _ in DIMS if k in t]
    if "xg" in t and "xa" in t:
        t["perigo"] = t["xg"].fillna(0) + t["xa"].fillna(0)
        crit = ("xG + xA estimado (qualidade das chances que ele finalizou + xG dos chutes que nasceram do passe dele)"
                if est else "xG + xA (qualidade das chances que ele finalizou + das que ele criou)")
    elif "xg" in t:
        t["perigo"] = t["xg"].fillna(0) + .1 * t.get("passes_chute", pd.Series(0, index=t.index)).fillna(0)
        crit = "xG (chances finalizadas), com desempate pelos passes para chute"
    else:
        t["perigo"] = t[have].fillna(0).rank(pct=True).mean(axis=1) if have else np.nan
        crit = "média das colocações em " + ", ".join(lab.lower() for k, lab in DIMS if k in have)
    t.attrs["criterio"] = crit
    t.attrs["dims"] = have
    t.attrs["xa_estimado"] = est
    return t.sort_values("perigo", ascending=False)


def h_danger(g: Game, q: str, team: str, memory) -> Optional[str]:
    t = table(g)
    if t.empty or len(t) < 2:
        return None
    try:
        from src.intelligence.lab_ai.brain import named_teams

        named = list(named_teams(g, q))
    except Exception:
        fq = _fold(q)
        named = [x for x in g.teams if _fold(x) in fq or _fold(g.pt(x)) in fq]
    if len(named) == 1:
        t = t[t["team"] == named[0]]
        if t.empty:
            return None
    crit, dims = t.attrs.get("criterio", ""), t.attrs.get("dims", [])
    top = t.iloc[0]
    lab = dict(DIMS)
    est = bool(t.attrs.get("xa_estimado"))
    if est:
        lab["xa"] = "xA estimado"

    def cells(r):
        bits = []
        for k in dims:
            v = r.get(k)
            if v is None or (isinstance(v, float) and np.isnan(v)):
                continue
            txt = f"{lab[k]} {fmt(v, 2 if k in ('xg', 'xa') else 0)}"
            pen = r.get("xg_pen")
            if k == "xg" and pen is not None and not (isinstance(pen, float) and np.isnan(pen)) and pen > 0:
                txt += f" (dos quais {fmt(pen, 2)} de pênalti)"
            bits.append(txt)
        m = r.get("minutos")
        if m is not None and not (isinstance(m, float) and np.isnan(m)):
            bits.append(f"{fmt(m, 0)} min")
        return " · ".join(bits)

    lines = [f"**{r['player']}** ({g.pt(str(r['team']))}) — {cells(r)}" for _, r in t.head(6).iterrows()]
    others = []
    if "xg_pen" in t and t["xg_pen"].fillna(0).gt(0).any():
        np_rank = (t["perigo"] - t["xg_pen"].fillna(0)).sort_values(ascending=False)
        lead_np = t.loc[np_rank.index[0]]
        if lead_np["player"] != top["player"]:
            others.append(f"sem contar pênaltis, quem lidera é {lead_np['player']} "
                          f"({fmt(np_rank.iloc[0], 2)} de xG + {lab['xa']})")
    for k in ("chutes", "passes_chute", "acoes_area"):
        if k in t and t[k].notna().any() and t[k].max() > 0:
            lead = t.loc[t[k].idxmax()]
            if lead["player"] != top["player"]:
                others.append(f"por {lab[k].lower()}, quem lidera é {lead['player']} ({fmt(lead[k], 0)})")
    direct = (f"pelo critério de {crit}, quem mais criou perigo foi **{top['player']}** ({g.pt(str(top['team']))}): "
              f"{cells(top)}.")
    out = [f"**Resposta direta:** {direct}", "**Os números (cada dimensão do perigo):**\n" + "\n".join(f"- {x}" for x in lines)]
    if others:
        out.append("**Outro critério, outro líder:** " + "; ".join(others) + ".")
    if est and "xa" in dims:
        out.append("_xA estimado: é o xG do chute que veio logo depois do passe certo para o finalizador (mesma posse). "
                   "Conta feita pelo laboratório a partir dos lances — não é o xA oficial de um provedor._")
    missing = [lab[k] for k, _ in DIMS if k not in dims]
    if missing:
        out.append(f"_Não medido nesta fonte: {', '.join(missing).lower()} — fica de fora, não vira zero._")
    return "\n\n".join(out)
