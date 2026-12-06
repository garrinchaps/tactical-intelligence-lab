"""
Rodada 27v — MEMÓRIA da conversa: "quem mais deu desarmes?" → "como isso influenciou o jogo do Y?".

A resposta anterior deixa na memória quem foi o protagonista (`foco_jogador`) e o número perguntado (`estat`). A pergunta
seguinte que fala de "isso/esse/essa" + influência/efeito + um jogador do jogo é ligada a essa memória e respondida pelos
LANCES: quantas bolas o Y perdeu para o X, em que lugar do campo, se o ataque do Y estava perto da área (chance que
deixou de nascer) e se o time do X finalizou logo depois. Sem lances, ou sem memória, diz o que não dá para ligar — nunca
inventa a relação.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import pandas as pd

from src.intelligence.lab_ai.reasoning import Game, _fold, minute

FOLLOW = re.compile(r"\b(isso|isto|esse|essa|esses|essas|ele|dele|disso|desses)\b.{0,60}"
                    r"(influenci|afet|impact|atrapalh|ajud|prejudic|mud|interfer|pesou|refletiu)|"
                    r"(influenci|afet|impact|atrapalh|prejudic|interfer)\w*.{0,40}\b(isso|isto|esse|essa|ele)\b")
DEF_TYPES = {"Interception", "Ball Recovery", "Block", "Clearance", "Foul Committed"}


def is_followup(question: str) -> bool:
    return bool(FOLLOW.search(_fold(question or "")))


def _won_tackle(r) -> bool:
    return r.type_name == "Duel" and "tackle" in str(getattr(r, "duel_type_name", "") or "").lower() and \
        str(getattr(r, "duel_outcome_name", "") or "") in ("Won", "Success", "Success In Play", "Success Out")


def interactions(g: Game, leader: str, target: str, stat_lab: str = "") -> Optional[Dict[str, Any]]:
    """Ações defensivas do `leader` que tiraram a bola do `target` (lances). None = sem lances."""
    ev = g.events
    if not g.has_events or ev is None or ev.empty:
        return None
    d = ev[ev["period"].fillna(1) <= 4].sort_values(["period", "index_num"]).reset_index(drop=True)
    want_tackle = bool(re.search(r"desarm", _fold(stat_lab)))
    hits: List[Dict[str, Any]] = []
    lead_rows = d.index[d["player_name"] == leader]
    for i in lead_rows:
        r = d.loc[i]
        if want_tackle:
            if not _won_tackle(r):
                continue
        elif not (_won_tackle(r) or r.type_name in DEF_TYPES):
            continue
        prev = d.loc[max(0, i - 4):i - 1]
        if not (prev["player_name"] == target).any():
            continue
        p = prev[prev["player_name"] == target].iloc[-1]
        x = float(p["x"]) if pd.notna(p.get("x")) else None
        t0 = float(r["minute"]) * 60 + float(r["second"] or 0)
        after = d[(d.index > i) & (d["period"] == r["period"])]
        after = after[(after["minute"].astype(float) * 60 + after["second"].astype(float)) <= t0 + 15]
        shot = after[(after["type_name"] == "Shot") & (after["team_name"] == r["team_name"])]
        hits.append({"minuto": minute(r["minute"]), "x": x, "terco_final": x is not None and x >= 80,
                     "tipo": "desarme" if _won_tackle(r) else str(r.type_name),
                     "chute_depois": not shot.empty,
                     "xg_depois": float(pd.to_numeric(shot.get("shot_statsbomb_xg"), errors="coerce").sum()) if not shot.empty else 0.0})
    return {"hits": hits}


def answer(g: Game, question: str, memory: Optional[Dict[str, Any]]) -> Optional[str]:
    """Resposta para a pergunta de continuação, ou None quando não é continuação."""
    if not is_followup(question):
        return None
    from src.intelligence.lab_ai.brain import players_in

    mem = memory or {}
    leader = mem.get("foco_jogador")
    stat = mem.get("estat") or ""
    who = [p for p in players_in(g, question) if p != leader]
    if not leader:
        return ("Não consegui ligar o “isso” a uma resposta anterior desta conversa — diga de quem ou de qual número está "
                "falando (ex.: “os desarmes do Fulano atrapalharam o Beltrano?”).")
    if not who:
        return (f"Entendi que você fala de **{leader}**" + (f" ({stat})" if stat else "") +
                ", mas não achei neste jogo o jogador da pergunta. Escreva o nome como aparece na escalação.")
    target = who[0]
    inter = interactions(g, leader, target, stat)
    if inter is None:
        return (f"Esta fonte só traz os TOTAIS de cada jogador — não registra em quem foi cada desarme. Então não dá para "
                f"dizer se as ações de **{leader}** tiraram bolas de **{target}**; afirmar isso seria inventar.")
    h = inter["hits"]
    if not h:
        return (f"Não influenciou diretamente: em nenhum lance **{leader}** tirou a bola de **{target}**"
                + (f" ({stat})" if stat else "") + ". Se houve efeito, foi indireto (marcação de zona, cobertura), "
                "e isso os lances não mostram.")
    final = [x for x in h if x["terco_final"]]
    shots = [x for x in h if x["chute_depois"]]
    mins = ", ".join(x["minuto"] for x in h)
    txt = f"**{leader}** tirou a bola de **{target}** {len(h)} vez(es) ({mins})."
    if final:
        txt += (f" {len(final)} delas com {target} já no terço final — ataque cortado perto da área, possível chance "
                "que deixou de nascer.")
    else:
        txt += f" Nenhuma perto da área: cortou a saída/construção de {target}, não uma chance."
    if shots:
        xg = sum(x["xg_depois"] for x in shots)
        txt += f" Em {len(shots)} o time de {leader} finalizou em até 15 s depois (xG {xg:.2f})."
    return txt
