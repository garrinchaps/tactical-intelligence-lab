"""🏆 Tela da competição — temporadas, classificação (calculada dos resultados) e todos os jogos com dados."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.data_hub.comp_names import is_championship
from src.data_hub.registry import BADGES
from src.ui import nav
from src.ui.components import styled_dataframe, comparison_table, empty_state, result_card_html
from src.ui.names import pt

PAGE = 25


import re as _re

# rodada 28m (TIL-COMP-003): copas eliminatórias não têm tabela de pontos — mostram os confrontos
_KNOCKOUT = _re.compile(r"(copa do brasil|copa del rey|fa cup|efl cup|carabao|league cup|dfb.?pokal|coupe de france|"
                        r"coppa italia|taca de portugal|ta[cç]a da liga|supercopa|super cup|supercoppa|supercup|recopa|"
                        r"community shield|copa argentina|knvb|beker|copa de la liga|copa chile|copa colombia|"
                        r"us open cup|emperor|trof[eé]u)", _re.I)
_MIXED = _re.compile(r"(champions|libertadores|sudamericana|sul.?americana|europa league|conference league|"
                     r"club world|mundial de clubes|world cup|copa do mundo|euro|copa am[eé]rica|nations)", _re.I)


def comp_format(name: str) -> str:
    """'liga' (pontos corridos), 'mata' (só mata-mata) ou 'misto' (fase de liga/grupos + mata-mata)."""
    n = str(name or "")
    if _KNOCKOUT.search(n):
        return "mata"
    if _MIXED.search(n) and not is_championship(n):
        return "misto"
    return "liga"


def league_dedupe(m: pd.DataFrame) -> pd.DataFrame:
    """Rodada 28m (TIL-TABLE-001): em pontos corridos cada mandante × visitante acontece UMA vez por temporada. A mesma
    partida vinda de duas fontes com datas/nomes diferentes (open-matchday × ESPN) dava 39 jogos no Brasileirão.
    Fica a versão mais rica (lances > estatísticas > placar), depois a mais recente."""
    if m is None or m.empty:
        return m
    from src.ui.pages.search_all import LEVEL_ORDER, _team_canon

    canon = _team_canon()
    d = m.assign(_h=[canon(x) for x in m["home_team_name"]], _a=[canon(x) for x in m["away_team_name"]],
                 _lv=m["data_level"].map(LEVEL_ORDER).fillna(9))
    d = d.sort_values(["_lv", "match_date"], ascending=[True, False])
    return d.drop_duplicates(["_h", "_a"]).drop(columns=["_h", "_a", "_lv"])


def standings(m: pd.DataFrame) -> pd.DataFrame:
    """Tabela de pontos (3/1/0) a partir dos placares; uma linha por partida já deduplicada. O mesmo clube escrito de
    jeitos diferentes pelas fontes vira UMA linha (nome mais frequente)."""
    from src.ui.pages.search_all import _team_canon

    canon = _team_canon()
    names: dict = {}
    for x in list(m["home_team_name"]) + list(m["away_team_name"]):
        names.setdefault(canon(x), {}).setdefault(x, 0)
        names[canon(x)][x] += 1
    show = {k: max(v.items(), key=lambda kv: kv[1])[0] for k, v in names.items()}
    rows = []
    for r in m.dropna(subset=["home_score", "away_score"]).itertuples():
        hs, as_ = int(r.home_score), int(r.away_score)
        for team, gf, ga in ((show[canon(r.home_team_name)], hs, as_), (show[canon(r.away_team_name)], as_, hs)):
            rows.append({"time": team, "J": 1, "V": int(gf > ga), "E": int(gf == ga), "D": int(gf < ga), "GP": gf, "GC": ga})
    if not rows:
        return pd.DataFrame(columns=["time", "P", "J", "V", "E", "D", "GP", "GC", "SG"])
    t = pd.DataFrame(rows).groupby("time").sum().reset_index()
    t["SG"] = t["GP"] - t["GC"]
    t["P"] = 3 * t["V"] + t["E"]
    t = t.sort_values(["P", "SG", "GP"], ascending=False).reset_index(drop=True)
    t.insert(0, "#", range(1, len(t) + 1))
    return t[["#", "time", "P", "J", "V", "E", "D", "GP", "GC", "SG"]]


def _form(m: pd.DataFrame, team: str, n: int = 5) -> list:
    g = m[(m["home_team_name"] == team) | (m["away_team_name"] == team)].dropna(subset=["home_score", "away_score"])
    g = g.sort_values("match_date", ascending=False).head(n)
    out = []
    for r in g.itertuples():
        gf, ga = (r.home_score, r.away_score) if r.home_team_name == team else (r.away_score, r.home_score)
        out.append("V" if gf > ga else "E" if gf == ga else "D")
    return list(reversed(out))


def standings_html(tab: pd.DataFrame, m: pd.DataFrame) -> str:
    """Classificação desenhada (estilo app de futebol): escudo, faixas coloridas (topo/rebaixamento), forma recente."""
    from src.ui.crests import crest_img

    n = len(tab)
    chip = {"V": "#22C55E", "E": "#94A3B8", "D": "#EF4444"}
    head = ("<tr style='color:#94A3B8;font-size:.78rem;text-transform:uppercase;letter-spacing:.05em'>"
            "<th style='text-align:left;padding:8px 6px'>#</th><th style='text-align:left'>Time</th>"
            + "".join(f"<th style='padding:6px'>{c}</th>" for c in ("P", "J", "V", "E", "D", "GP", "GC", "SG"))
            + "<th>Últimos 5</th></tr>")
    rows = []
    for r in tab.itertuples():
        pos = int(r[1])
        band = "#22D3EE" if pos <= 4 else "#3B82F6" if pos <= 6 else "#EF4444" if n >= 12 and pos > n - 4 else "transparent"
        form = "".join(f"<span style='display:inline-block;width:18px;height:18px;line-height:18px;border-radius:5px;"
                       f"background:{chip[x]};color:#090D16;font-size:.7rem;font-weight:700;margin-right:2px;text-align:center'>{x}</span>"
                       for x in _form(m, r.time))
        sg = int(r.SG)
        rows.append(
            f"<tr style='border-top:1px solid #1E2A44'>"
            f"<td style='padding:7px 6px;border-left:4px solid {band};font-weight:700'>{pos}</td>"
            f"<td style='padding:7px 6px'><span style='display:inline-flex;align-items:center;gap:8px'>{crest_img(r.time, 'sm')}"
            f"<b>{pt(r.time)}</b></span></td>"
            f"<td style='text-align:center;font-weight:800;color:#F5F7FB'>{int(r.P)}</td>"
            + "".join(f"<td style='text-align:center;color:#CBD5E1'>{int(getattr(r, c))}</td>" for c in ("J", "V", "E", "D", "GP", "GC"))
            + f"<td style='text-align:center;color:{'#22C55E' if sg > 0 else '#EF4444' if sg < 0 else '#CBD5E1'}'>{sg:+d}</td>"
            f"<td style='text-align:center'>{form}</td></tr>")
    legend = ("<div style='color:#64748B;font-size:.75rem;margin-top:6px'><span style='color:#22D3EE'>■</span> 1º–4º "
              "<span style='color:#3B82F6;margin-left:8px'>■</span> 5º–6º "
              + ("<span style='color:#EF4444;margin-left:8px'>■</span> 4 últimos" if n >= 12 else "") +
              " · faixas só de referência visual (cada competição tem sua regra)</div>")
    return (f"<div style='background:#0F1626;border:1px solid #1E2A44;border-radius:16px;padding:8px 10px;overflow-x:auto'>"
            f"<table style='width:100%;border-collapse:collapse;font-size:.92rem'>{head}{''.join(rows)}</table></div>{legend}")


def knockout_ties(m: pd.DataFrame) -> list:
    """Confrontos do mata-mata: ida e volta somadas (mesmos dois times na mesma temporada). Sem pênaltis na fonte, o
    agregado empatado fica 'decidido nos pênaltis ou fora da base'."""
    from src.ui.pages.search_all import _team_canon

    canon = _team_canon()
    ties: dict = {}
    for r in m.dropna(subset=["home_score", "away_score"]).sort_values("match_date").itertuples():
        key = tuple(sorted((canon(r.home_team_name), canon(r.away_team_name))))
        t = ties.setdefault(key, {"times": [r.home_team_name, r.away_team_name], "jogos": [], "gols": {}, "fase": "",
                                  "data": str(r.match_date)[:10]})
        t["jogos"].append(f"{str(r.match_date)[:10]}: {r.home_team_name} {int(r.home_score)} x {int(r.away_score)} {r.away_team_name}")
        for tm, g in ((r.home_team_name, r.home_score), (r.away_team_name, r.away_score)):
            t["gols"][canon(tm)] = t["gols"].get(canon(tm), 0) + int(g)
        t["fase"] = str(getattr(r, "round_name", "") or t["fase"] or "")
    out = []
    for key, t in ties.items():
        a, b = t["times"]
        ga, gb = t["gols"].get(canon(a), 0), t["gols"].get(canon(b), 0)
        win = a if ga > gb else b if gb > ga else None
        out.append({**t, "agregado": f"{a} {ga} x {gb} {b}", "classificado": win})
    return sorted(out, key=lambda x: x["data"], reverse=True)


def knockout_view(m: pd.DataFrame) -> None:
    ties = knockout_ties(m)
    if not ties:
        empty_state("Sem placares dos confrontos", icon="🏁")
        return
    st.caption("Copa eliminatória: não existe tabela de pontos. Cada confronto soma ida e volta (quando houver). "
               "Empate no agregado = decidido nos pênaltis ou o placar dos pênaltis não está na base.")
    for t in ties:
        winner = (f"✅ classificado: **{t['classificado']}**" if t["classificado"]
                  else "⚖️ empate no agregado (pênaltis/fora da base)")
        st.markdown(f"**{t['fase'] or 'Confronto'}** · {t['agregado']} — {winner}  \n"
                    + "  \n".join(f"<small>{j}</small>" for j in t["jogos"]), unsafe_allow_html=True)


def _division_block(name: str, season: str) -> None:
    """Rodada 28o: Séries A/B/C/D do ano seguinte pela tabela desta temporada (estimativa, regra declarada)."""
    from src.analytics.divisions import SERIES, next_season
    from src.data_hub.comp_names import comp_key

    if comp_key(name) not in SERIES or not str(season).isdigit():
        return
    with st.expander(f"📅 Quem joga cada série em {int(season) + 1} (pela tabela de {season})"):
        from src.ui.context import cached_catalog

        plan = next_season(cached_catalog(include_score_only=True), str(season))
        st.caption("Estimativa pela classificação calculada dos placares da base: 4 sobem e 4 descem em cada série "
                   "(regulamento da CBF — confira o do ano). 🆕 = chega de outra série. Não é a lista oficial da CBF.")
        cols = st.columns(4)
        for c, k in zip(cols, SERIES):
            v = plan[k]
            c.markdown(f"**{v['serie']} {int(season) + 1}** · {len(v['times'])} times")
            if v["times"]:
                c.markdown("\n".join(f"- {pt(t)}{' 🆕' if t in v['chegam'] else ''}"
                                      for t in v["times"]))
            else:
                c.caption("sem dados na base")
            for a in v["avisos"]:
                c.caption("⚠️ " + a)


def render(_ctx=None) -> None:
    from src.ui.context import cached_catalog
    from src.ui.pages.search_all import one_per_game

    nav.back_button(key="comp_back")
    name = nav.param("name")
    if not name:
        empty_state("Nenhuma competição escolhida", "Use o 🔎 Buscar e clique na competição.", "🏆")
        return
    # rodada 28m (TIL-COMP-002): todos os nomes da mesma competição ("Champions League 2004/05" × "UEFA Champions League")
    from src.data_hub.comp_names import harmonize_seasons, same_competition

    try:
        cat = cached_catalog(include_score_only=True)
        names = same_competition(cat["competition_name"].dropna().unique(), name) or [name]
        allm = cat[cat["competition_name"].isin(names)].copy()
    except Exception:
        allm = cached_catalog("competition_name = ?", (name,), include_score_only=True)
    if allm.empty:
        empty_state("Competição sem jogos na base", icon="🏆")
        return
    allm["season_name"] = harmonize_seasons(allm)   # rodada 28n: "2026" (ESPN) = "2026/2027" (FotMob)
    seasons = sorted(allm["season_name"].dropna().astype(str).unique(), reverse=True)
    want = nav.param("season")
    st.markdown(f"## 🏆 {name}")
    sea = st.selectbox("Temporada", seasons, index=seasons.index(want) if want in seasons else 0, key=f"comp_season_{name}")
    allm = one_per_game(allm[allm["season_name"].astype(str) == sea])
    rich = allm[allm["data_level"].isin(["EVENTS", "BOXSCORE"])]
    k = st.columns(4)
    k[0].metric("Jogos na temporada", len(allm))
    k[1].metric("Com todos os lances (✅)", int((allm["data_level"] == "EVENTS").sum()))
    k[2].metric("Com estatísticas (📊)", int((allm["data_level"] == "BOXSCORE").sum()))
    k[3].metric("Times", len(set(allm["home_team_name"]) | set(allm["away_team_name"])))
    t1, t2 = st.tabs(["🗓️ Jogos com dados", "🏁 Confrontos" if comp_format(name) == "mata" else "📋 Classificação"])
    with t1:
        if rich.empty:
            empty_state("Nesta temporada só há placares", "Nenhuma fonte aberta traz estatísticas ou lances destes jogos.", "🗓️")
        else:
            pk = f"comp_page_{name}_{sea}"
            shown = int(st.session_state.get(pk, PAGE))
            rich = rich.sort_values("match_date", ascending=False)
            st.caption(f"{len(rich)} jogo(s) com dados · mostrando {min(shown, len(rich))}")
            for i, row in enumerate(rich.head(shown).to_dict("records")):
                a, b = st.columns([8, 1.3])
                a.markdown(result_card_html(row, BADGES.get(row["data_level"], row["data_level"])), unsafe_allow_html=True)
                b.write("")
                if b.button("Analisar →", key=f"comp_open_{row['match_id']}_{i}", width="stretch", type="primary"):
                    nav.open_view("jogo", match_id=int(row["match_id"]))
            if shown < len(rich) and st.button(f"Mostrar mais {min(PAGE, len(rich) - shown)}", key=f"more_{pk}",
                                               width="stretch"):
                st.session_state[pk] = shown + PAGE
                st.rerun()
    with t2:
        fmt = comp_format(name)
        if fmt == "mata":
            knockout_view(allm)
            return
        tab = standings(league_dedupe(allm) if fmt == "liga" else allm)
        if fmt == "misto":
            st.caption("Competição com fase de liga/grupos e mata-mata: a tabela abaixo soma TODOS os jogos da temporada; "
                       "os confrontos eliminatórios estão logo depois.")
        if tab.empty:
            empty_state("Sem placares para montar a tabela", icon="📋")
        else:
            st.caption("Calculada a partir dos placares da base (3 pontos por vitória). Em copas e fases de grupo, "
                       "é só um resumo de desempenho, não a tabela oficial.")
            st.markdown(standings_html(tab, allm), unsafe_allow_html=True)
            with st.expander("🔗 Força real pelo PageRank (quem você venceu importa)"):
                from src.analytics.pagerank import team_strength

                pr = team_strength(allm)
                if not pr.empty:
                    pr["diferença"] = pr["posicao_pontos"] - pr["posicao_pagerank"]
                    st.caption("Cada derrota é um \"voto\" do perdedor no vencedor (peso maior com saldo maior; empate = meio "
                               "voto). Vencer quem vence muita gente vale mais. Diferença positiva = o time é mais forte do que "
                               "a tabela mostra (venceu adversários fortes); negativa = somou pontos contra os fracos.")
                    styled_dataframe(pr.rename(columns={"time": "Time", "forca_pagerank": "Força (0–100)", "jogos": "Jogos",
                                                        "pontos": "Pontos", "posicao_pagerank": "Pos. PageRank",
                                                        "posicao_pontos": "Pos. pontos", "diferença": "Diferença"}),
                                     hide_index=True, width="stretch")
            _division_block(name, sea)
            pick = st.selectbox("Abrir o time", tab["time"].tolist(), format_func=pt, key=f"comp_team_{name}_{sea}")
            nav.link(f"🛡️ Ver {pt(pick)}", "time", key=f"comp_team_open_{name}", name=pick)
