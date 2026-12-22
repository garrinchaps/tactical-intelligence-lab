"""📋 Pós-jogo (rodada 29) — página do jogo. Monta o pós-jogo de `src/analytics/postmatch.py` para o time em foco."""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd
import streamlit as st

TAG = {"FATO": "🟦 FATO", "PADRÃO": "🟨 PADRÃO", "INTERPRETAÇÃO": "🟪 INTERPRETAÇÃO"}


def _n(v: Any) -> Optional[int]:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


@st.cache_data(show_spinner=False, max_entries=32)
def _box_part(match_id: int, team: str, rival: str, match_date: str, version: str = "r29") -> Dict[str, Any]:
    from src.analytics import postmatch as PM
    from src.ui.context import get_service
    from src.ui.pages.clubs import same_team_names

    db = get_service().db
    names, rnames = same_team_names(team), same_team_names(rival) if rival else [rival]
    out = {"this": PM.box_vector(db, match_id, names),
           "hist": PM.history_for(db, names, match_id, match_date, rnames),
           "plan": PM.find_plan(names, rnames, match_date), "ratings": pd.DataFrame(), "fonte_nota": ""}
    try:
        from src.analytics.rating_box import match_ratings

        out["ratings"] = match_ratings(db, int(match_id))
        out["fonte_nota"] = "nota do laboratório por estatísticas"
    except Exception:                                  # noqa: BLE001
        pass
    return out


def _bullets(items) -> None:
    for x in items or []:
        st.markdown(f"- **{TAG.get(x['rotulo'], x['rotulo'])}** — {x['texto']}")


def render(ctx, team: str) -> None:
    from src.analytics import postmatch as PM

    meta = ctx.bundle.meta or {}
    h, a = meta.get("home_team_name", ""), meta.get("away_team_name", "")
    rival = a if team == h else h
    mdate = str(meta.get("match_date") or "")[:10]
    gh, ga = _n(meta.get("home_score")), _n(meta.get("away_score"))
    gf, gc = (gh, ga) if team == h else (ga, gh)
    level = "EVENTS" if ctx.has_events else "BOXSCORE"
    try:
        part = _box_part(int(ctx.match_id), team, rival, mdate)
    except Exception as exc:                           # noqa: BLE001
        st.caption(f"Pós-jogo indisponível ({type(exc).__name__}).")
        return
    this, ratings, src = part["this"], part["ratings"], part["fonte_nota"]
    if ctx.has_events:
        this = {**this, **{k: v for k, v in PM.events_vector(ctx.df, team).items() if v is not None}}
        try:
            from src.ui.context import match_ratings

            ratings = match_ratings(int(ctx.match_id), team, ctx.df).assign(equipe=team)
            src = "nota do laboratório pelos lances"
        except Exception:                              # noqa: BLE001
            pass
    pm = PM.build(this, part["hist"], team, level, gf, gc, ratings, part["plan"],
                  ctx.df if ctx.has_events else None, src)
    st.markdown(f"#### 📋 Pós-jogo — {team}" + (f" {gf} x {gc} {rival}" if gf is not None and gc is not None else ""))
    st.caption("🟦 FATO = número deste jogo · 🟨 PADRÃO = média dos jogos ANTERIORES do time · 🟪 INTERPRETAÇÃO = "
               "leitura nossa (associação, não causa).")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**✅ O que funcionou**")
        _bullets(pm["funcionou"])
    with c2:
        st.markdown("**❌ O que falhou**")
        _bullets(pm["falhou"])
    st.markdown("**🗺️ Plano × execução**")
    _bullets(pm["plano"]["itens"])
    st.markdown(f"**📈 Comparação com os últimos {PM.LAST_N} jogos**")
    _bullets(pm["ultimos"]["itens"])
    if pm["ultimos"]["linhas"]:
        st.dataframe(pd.DataFrame(pm["ultimos"]["linhas"]), hide_index=True, width="stretch")
    if pm["reacao"]:
        st.markdown("**⏱️ Como reagiu ao placar (lances)**")
        _bullets(pm["reacao"])
    st.markdown("**👤 Desempenho individual**")
    _bullets(pm["individual"])
    st.markdown("**🔧 Ajustes sugeridos (ligados à evidência)**")
    _bullets(pm["ajustes"])
    for t in pm["limites"]:
        st.caption("ℹ️ " + t)
