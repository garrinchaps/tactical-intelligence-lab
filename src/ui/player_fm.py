"""Rodada 23 — "Visão geral (olheiro)" do jogador, inspirada no Football Manager, com números MEDIDOS:
cabeçalho (posição, clube, idade, nacionalidade, altura, pé, valor, contrato), capacidade e potencial em estrelas pelo nível
da liga, atributos 1–100, radar "Análise de atributos", forma dos últimos jogos, prós/contras e (no Scout) o veredito do
olheiro com a comparação do elenco na posição."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd
import streamlit as st

from src.ui import fm



def _txt(v) -> str:
    """Rodada 28m: NaN/None/"nan" viram vazio (o dossiê mostrava "nan" na nacionalidade do Carrizo)."""
    if v is None:
        return ""
    try:
        if isinstance(v, float) and v != v:
            return ""
    except Exception:
        pass
    t = str(v).strip()
    return "" if t.lower() in ("nan", "none", "nat", "<na>") else t

def _num(x: Any) -> Optional[float]:
    try:
        v = float(x)
        return None if np.isnan(v) else v
    except (TypeError, ValueError):
        return None


def _money(v: Any) -> str:
    v = _num(v)
    if not v:
        return "—"
    return f"€ {v / 1e6:.1f} mi" if v >= 1e6 else f"€ {v / 1e3:.0f} mil"


def _date(v: Any) -> str:
    d = pd.to_datetime(v, errors="coerce")
    return "n/d" if pd.isna(d) else d.strftime("%d/%m/%Y")


def key_line(row: Dict[str, Any]) -> str:
    """Valor, contrato, minutos e nota média; o que não se sabe aparece como lacuna, nunca como zero."""
    import html

    rating = _num(row.get("rating_12m"))
    mins, note = _num(row.get("minutos_12m")), html.escape(_txt(row.get("contrato_obs")) or "")
    return (f'Valor {_money(row.get("valor_mercado_eur"))} · contrato até {_date(row.get("fim_contrato"))}{f" ({note})" if note else ""} · minutos no ano '
            f'{"sem dado" if mins is None else int(mins)} · nota média {f"{rating:.2f}".replace(".", ",") if rating else "—"}')


def header(row: Dict[str, Any]) -> None:
    from src.scout import attributes as AT
    from src.scout import snapshot as S

    u = S.cached_universe()
    refs = AT.league_reference(u) if u is not None else {}
    liga = str(row.get("clube_liga") or row.get("ultima_competicao") or "")
    ref = refs.get(liga)
    if ref is None and u is not None and "qualidade" in u:      # liga com poucos jogadores na base: régua do universo
        q = pd.to_numeric(u["qualidade"], errors="coerce").dropna()
        ref = float(q.quantile(.75)) if len(q) >= 30 else None
        liga = liga or "base"
    ovr, pot = row.get("qualidade"), row.get("potencial", row.get("potencial_teto"))
    age = _num(row.get("idade"))
    try:
        from src.scout.engine import ROLE_LABELS
    except Exception:
        ROLE_LABELS = {}
    role = _txt(row.get("papel_alvo_label")) or ROLE_LABELS.get(_txt(row.get("papel")), _txt(row.get("papel")))
    bits = [role, _txt(row.get("clube")),
            f"{int(age)} anos" if age else "idade n/d", _txt(row.get("nacionalidade")) or "nacionalidade n/d"]
    h = _num(row.get("altura_cm"))
    if h:
        bits.append(f"{h:.0f} cm")
    pe = _txt(row.get("pe"))
    if pe:
        bits.append({"right": "pé direito", "left": "pé esquerdo", "both": "ambidestro"}.get(pe.lower(), pe))
    c1, c2, c3 = st.columns([2.2, 1.4, 1.4])
    with c1:
        fm.panel("Informação-chave", fm.CYAN)
        st.markdown(f'<div class="fm-stars"><div class="lb">{" · ".join(b for b in bits if b)}</div>'
                    f'<div class="tx">{key_line(row)}</div></div>',
                    unsafe_allow_html=True)
    with c2:
        fm.stars_line("Capacidade atual", AT.stars(ovr, ref), AT.level_label(ovr, ref, liga or "liga"),
                      int(ovr) if _num(ovr) is not None else None)
    with c3:
        fm.stars_line("Capacidade potencial", AT.stars(pot, ref),
                      str(row.get("potencial_porque") or "")[:90], int(pot) if _num(pot) is not None else None)


def note_panel(row: Dict[str, Any]) -> None:
    """A nota por dentro: o que foi medido em campo e o que é mercado, separados; o peso de cada parte para este atleta e os avisos."""
    from src.scout import note_method as M

    e = M.explain(row)
    if e["nota"] is None:
        st.info(f"Sem nota: {e['sem_nota']}.")
        return
    fm.panel("A nota por dentro", fm.CYAN, "a nota geral mistura campo e mercado; aqui os dois aparecem separados")
    dash = lambda v: "sem dado" if v is None else f"{v:.0f}"          # noqa: E731
    a, b, c = st.columns(3)
    a.metric("Nota geral", dash(e["nota"]))
    b.metric("Qualidade esportiva medida", dash(e["qualidade_esportiva"]),
             help="Só os números por 90 e percentuais da função, puxados para 50 quando há poucos minutos. Sem valor de mercado e sem nível da liga.")
    c.metric("Índice de mercado", dash(e["indice_mercado"]), help="Colocação do valor de mercado dele (ajustado pela idade) entre os jogadores da mesma posição.")
    if any(p["peso"] is not None for p in e["partes"]):
        st.caption("Peso de cada parte nesta nota: " + " · ".join(f"{p['parte']} {p['peso']:.0f}%" if p["peso"] else f"{p['parte']} fora (sem dado)" for p in e["partes"])
                   + f". Metodologia {e['versao']}.")
    for w in e["avisos"]:
        st.caption(f"⚠️ {w}")


def overall_breakdown(row: Dict[str, Any]) -> None:
    """Rodada 25: os 9 atributos medidos da posição e o estilo (leitura dos números; a nota segue o modelo do Scout)."""
    from src.scout import rating_engine as RE

    keys = RE.ATTR_KEYS + ["GKS", "GKD", "GKE"]
    vals = {k: _num(row.get(f"atr2_{k}")) for k in keys}
    vals = {k: v for k, v in vals.items() if v is not None}
    if not vals:
        return
    fam = RE.FAMILY_OF.get(str(row.get("papel") or "").upper(), "")
    w = RE.POS_WEIGHTS.get(fam, {})
    fm.panel("Atributos da posição (medidos)", fm.CYAN,
             "leitura dos números por 90 contra a mesma posição — entre parênteses, o peso de cada um para a função")
    cells = "".join(
        f'<div class="fm-attr"><span>{RE.ATTR_PT.get(k, k)} <small style="color:#64748B">({100 * w.get(k, 0):.0f}%)</small>'
        f'</span><b style="color:{fm.attr_color(v)}">{int(v)}</b></div>'
        for k, v in sorted(vals.items(), key=lambda kv: -w.get(kv[0], 0)))
    st.markdown(f'<div class="fm-attrs"><div class="fm-attr-col">{cells}</div></div>', unsafe_allow_html=True)
    if row.get("estilo"):
        st.markdown(f"**Estilo medido:** {row['estilo']}")


def roles_panel(row: Dict[str, Any]) -> None:
    """Rodada 27r — as funções táticas (estilo FM) em que ele mais rende, inclusive em posições vizinhas."""
    try:
        from src.scout import roles as RL
        from src.scout import snapshot as S

        u = S.cached_universe()
        if u is None or u.empty:
            return
        fam = RL.family(row.get("papel"))
        if not fam:
            return
        refs = RL.reference(u)
        best = RL.best_roles(RL.metrics_from_row(row), fam, refs, float(_num(row.get("minutos_12m")) or 0),
                             _num(row.get("qualidade")), k=4)
    except Exception:                                       # noqa: BLE001
        return
    if not best:
        return
    fm.panel("Funções em que ele mais rende (estilo FM)", fm.CYAN,
             "encaixe do perfil medido com cada função (0–100) · rendimento estimado = a nota ± até 5 pelo encaixe")
    for r in best:
        st.markdown(RL.explain(r, row.get("nome") or "Ele"))
    st.caption(RL.NOT_MEASURED.capitalize() + ". Compare dois jogadores numa função em 🆚 Comparar › 🎭 Funções.")


def overview(row: Dict[str, Any], key: str, form: Optional[pd.DataFrame] = None) -> None:
    """A visão geral completa (cabeçalho + atributos + radar + forma + prós/contras)."""
    from src.scout import attributes as AT

    header(row)
    note_panel(row)
    overall_breakdown(row)
    roles_panel(row)
    scout_report_panel(row)
    reverse_panel(row)
    fam = str(row.get("_fam") or "")
    a, b = st.columns([1.6, 1])
    with a:
        fm.panel("Atributos (medidos)", fm.BLUE)
        fm.attr_table(row, gk=fam == "GK")
    with b:
        fm.radar(AT.groups(row), key=f"{key}_radar")
    c, d = st.columns(2)
    pros, cons = AT.pros_cons(row, "da posição")
    with c:
        fm.icon_list(pros, "pro", "Prós")
    with d:
        fm.icon_list(cons, "con", "Contras")
    if form is not None and not form.empty:
        _form_chart(form, key)


def _form_chart(f: pd.DataFrame, key: str) -> None:
    import plotly.graph_objects as go

    col = "nota" if "nota" in f and f["nota"].notna().any() else ("rating" if "rating" in f else None)
    if not col:
        return
    d = f.dropna(subset=[col]).head(10).iloc[::-1]
    if len(d) < 2:
        return
    fig = go.Figure(go.Scatter(x=list(range(1, len(d) + 1)), y=pd.to_numeric(d[col], errors="coerce"), mode="lines+markers",
                               line=dict(color=fm.CYAN, width=3), marker=dict(size=8, color="#E2E8F0"),
                               text=[f"{j} ({dt})" for j, dt in zip(d.get("jogo", [""] * len(d)), d.get("data", [""] * len(d)))],
                               hoverinfo="text+y"))
    fig.update_layout(title=dict(text="Forma (últimos jogos)", font=dict(size=13, color="#CBD5E1")), height=220,
                      margin=dict(l=30, r=10, t=36, b=20), paper_bgcolor="#090D16", plot_bgcolor="#0F1626",
                      xaxis=dict(visible=False), yaxis=dict(gridcolor="#1E2A44", color="#94A3B8"))
    st.plotly_chart(fig, width="stretch", key=f"{key}_form")


def squad_compare(row: Dict[str, Any], roster: pd.DataFrame, key: str) -> None:
    """FM 'Comparação da equipa': quem o clube já tem na posição, com capacidade e potencial em estrelas."""
    from src.scout import attributes as AT

    if roster is None or roster.empty or "papel" not in roster:
        return
    role = row.get("papel_alvo") or row.get("papel")
    same = roster[roster["papel"] == role].copy()
    cand = pd.DataFrame([{"nome": row.get("nome"), "qualidade": row.get("qualidade"),
                          "potencial": row.get("potencial", row.get("potencial_teto")), "cand": True}])
    try:                                  # rodada 27o-b: o próprio atleta não aparece duas vezes ("Otávio" × "Otávio Costa")
        from src.scout.engine import name_match

        al = set(str(row.get("apelidos_core") or "").split("|"))
        same = same[~same["nome"].map(lambda n: name_match(n, row.get("nome")) or
                                      __import__("src.data_lake.ids", fromlist=["player_core"]).player_core(str(n)) in al)]
    except Exception:
        pass
    same = same.drop_duplicates("nome")
    same = same.assign(cand=False, potencial=same.get("potencial", same.get("potencial_teto")))
    t = pd.concat([same[["nome", "qualidade", "potencial", "cand"]], cand], ignore_index=True)
    t["q"] = pd.to_numeric(t["qualidade"], errors="coerce")
    t = t.sort_values("q", ascending=False).head(6)
    ref = _num(pd.to_numeric(roster.get("qualidade"), errors="coerce").quantile(.75)) if "qualidade" in roster else None
    rows = "".join(
        f'<tr style="{"background:#0E3B2E" if r.cand else ""}"><td>{i}</td><td>{fm._e(r.nome)}</td>'
        f'<td>{AT.star_html(AT.stars(r.qualidade, ref))}</td><td>{AT.star_html(AT.stars(r.potencial, ref), "#3B82F6")}</td></tr>'
        for i, r in enumerate(t.itertuples(), 1))
    fm.panel(f"Comparação do elenco · {row.get('papel_alvo_label') or role}", fm.CYAN, "estrelas contra o titular típico do elenco")
    st.markdown(f'<table class="fm-facts"><thead><tr><th>#</th><th>Jogador</th><th>Capacidade</th><th>Potencial</th></tr></thead>'
                f'<tbody>{rows}</tbody></table>', unsafe_allow_html=True)


def reverse_panel(row: Dict[str, Any]) -> None:
    """Rodada 31 — scout reverso: em quais clubes do mercado ele seria reforço (abre só quando pedido)."""
    if not row.get("nome"):
        return
    with st.expander("🧭 Onde ele seria reforço — clubes em que melhora a posição", expanded=False):
        if not st.toggle("Calcular agora", key=f"rv_{row.get('pid') or row.get('nome')}"):
            st.caption("Compara a qualidade dele com o melhor da posição em cada clube do mercado, o patamar do "
                       "elenco, a rivalidade e o fluxo real do mercado.")
            return
        try:
            from src.recruitment import reverse as RV
            from src.scout import snapshot as S

            st.markdown(RV.to_text(RV.fits(S.cached_universe(), str(row.get("nome")), pid=row.get("pid"))))
        except Exception as exc:                         # noqa: BLE001 — painel opcional
            st.caption(f"Não deu para calcular agora ({type(exc).__name__}).")


def scout_report_panel(row: Dict[str, Any]) -> None:
    """Rodada 30 — relatório do olheiro: liga, nacionalidade+idade, mundo e a própria evolução; rótulo só com prova."""
    try:
        from src.scout import player_report as PR
        from src.scout import snapshot as S

        u = S.cached_universe()
        if u is None or u.empty:
            return
        rep = PR.report(row, u)
    except Exception:                                    # noqa: BLE001 — painel opcional
        return
    if not rep.get("ok"):
        return
    with st.expander("🔎 Relatório do olheiro — comparado com a liga, o país/idade e o mundo", expanded=False):
        top = [f"**Nível hoje:** {rep['qualidade']:.0f}" if rep.get("qualidade") is not None else "**Nível hoje:** sem nota"]
        if rep.get("projecao"):
            top.append(f"**Projeção:** {rep['projecao']}")
        ev = rep.get("evolucao") or {}
        top.append(f"**Evolução:** {ev.get('texto')}")
        st.markdown(" · ".join(top))
        if rep["rotulos"]:
            st.markdown("**O que os números provam**")
            for c in rep["rotulos"][:8]:
                st.markdown(f"- {c['texto']}")
        else:
            st.caption("Nenhuma característica chega aos cortes declarados (P90 na liga/país, P75 no mundo) — "
                       "nenhum rótulo é dado sem prova.")
        c1, c2 = st.columns(2)
        with c1:
            fm.icon_list([("▲", f"{f['rotulo']} — P{f['pct']:.0f} no mundo") for f in rep["fortes"][:5]], "pro",
                         "Pontos fortes (≥ P80)")
        with c2:
            fm.icon_list([("▼", f"{f['rotulo']} — P{f['pct']:.0f} no mundo") for f in rep["fracos"][:5]], "con",
                         "Pontos fracos (≤ P25)")
        if rep["funcoes"]:
            st.markdown("**Identidade (funções em que mais rende):** " + " · ".join(
                f"{f['nome']} ({f['encaixe']:.0f})" + ("" if f["natural"] else " — fora da posição de origem")
                for f in rep["funcoes"] if f.get("encaixe") is not None))
        u = rep["universos"]
        st.caption(f"Comparáveis: mundo {u['mundo']['n']} · liga ({u['liga']['nome'] or '—'}) {u['liga']['n']} · "
                   f"{u['nacional']['nome'] or 'nacionalidade —'} da mesma idade {u['nacional']['n']}.")
        for g in rep["lacunas"] + rep["riscos"]:
            st.caption(f"⚠️ {g}")
        st.caption(f"Não observável com dados abertos: {rep['nao_observavel']}.")
