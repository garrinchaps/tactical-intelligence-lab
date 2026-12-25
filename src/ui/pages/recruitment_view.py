"""Rodada 29 — aba "🎯 Recrutamento" do Scout: necessidade do clube → perfil → ranking contextual → dossiê.

Mostra as quatro dimensões lado a lado (nunca só uma nota), a confiança separada, as lacunas e o que é ESTIMATIVA.
Votos 👍/👎 aparecem como nota humana separada (origem: você) e não mudam nada do ranking.
"""

from __future__ import annotations

import html
from typing import Any, Callable, Dict, Optional

import pandas as pd
import streamlit as st

from src.recruitment import alternatives as Al
from src.recruitment import decide as Dc
from src.recruitment import needs as Nd
from src.recruitment.profile import DEALS, FORM_AGE, OBJECTIVES, RISKS, ROLES_IN_SQUAD, TRAITS, SearchProfile, from_need
from src.scout import roles as R
from src.scout.engine import ROLE_LABELS
from src.ui.components import comparison_table, empty_state


def _money(v) -> str:
    if v is None or pd.isna(v):
        return "indeterminado"
    return f"€ {float(v) / 1e6:.1f} mi"


def _fmt(v, nd=0) -> str:
    return "—" if v is None or pd.isna(v) else f"{float(v):.{nd}f}"


@st.cache_data(show_spinner=False, max_entries=8, ttl=6 * 3600)
def _diagnose(team: str, version: str, _roster: pd.DataFrame, _universe: pd.DataFrame, used: tuple) -> Dict[str, Any]:
    return Nd.diagnose(_roster, _universe, list(used))


def _need_label(n: Dict[str, Any]) -> str:
    f = f" · função {R.ROLES[n['funcao']]['nome']}" if n.get("funcao") in R.ROLES else ""
    return f"{ROLE_LABELS.get(n.get('papel'), n.get('papel'))}{f} — {Nd.TYPE_LABEL.get(n.get('tipo'), n.get('tipo'))}"


def _diagnosis_block(diag: Dict[str, Any], key: str) -> list:
    st.markdown("#### 1 · Diagnóstico do elenco (antes de qualquer nome)")
    pos = diag["posicoes"]
    if pos is None or pos.empty:
        st.info("Elenco sem posições identificadas: o diagnóstico não tem base.")
    else:
        comparison_table(pos[["posicao", "jogadores", "qualidade_media", "melhor", "idade_media", "profundidade",
                              "minutos_do_principal_pct", "principal"]].rename(columns={
            "posicao": "Posição", "jogadores": "Jogadores", "qualidade_media": "Qualidade média", "melhor": "Melhor",
            "idade_media": "Idade média", "profundidade": "Profundidade",
            "minutos_do_principal_pct": "% dos minutos do principal", "principal": "Principal"}),
            caption=f"Idade média do elenco: {_fmt(diag.get('idade_media'), 1)} anos · profundidade pela regra do Scout "
                    "(profundo/raso/carente).")
    with st.expander("Funções do elenco (catálogo de funções do Scout)"):
        for f in diag["funcoes"]:
            prin = ", ".join(f"{R.ROLES[k]['nome']} ×{n}" for k, n in f["principais"].items()) or "nenhuma medida"
            aus = ", ".join(R.ROLES[k]["nome"] for k in f["ausentes"]) or "nenhuma"
            st.markdown(f"**{f['familia_rotulo'].capitalize()}** — {f['medidos']} de {f['jogadores']} medidos · "
                        f"funções principais: {prin} · sem ninguém com encaixe ≥ {Nd.FUNCTION_FIT_MIN:.0f}: {aus}"
                        + (" · ⚠️ grupo homogêneo" if f["homogenea"] else ""))
            if f["nao_medidos"]:
                st.caption("Sem números para medir a função: " + ", ".join(map(str, f["nao_medidos"][:8])))
    needs = diag["necessidades"]
    st.markdown("**Necessidades detectadas** (edite a urgência, desligue ou acrescente)")
    if not needs:
        st.caption("Nenhuma carência pela regra. Acrescente uma necessidade abaixo, se quiser.")
    table = pd.DataFrame([{"id": n["id"], "ativo": True, "papel": n.get("papel"), "funcao": n.get("funcao") or "",
                           "urgencia": n.get("urgencia"), "tipo": Nd.TYPE_LABEL.get(n.get("tipo"), n.get("tipo")),
                           "motivo": n.get("motivo")} for n in needs] or
                         [{"id": "", "ativo": True, "papel": None, "funcao": "", "urgencia": 50.0, "tipo": "", "motivo": ""}])
    ed = st.data_editor(table, key=f"rec_needs_{key}", hide_index=True, num_rows="dynamic", width="stretch",
                        disabled=["id", "tipo", "motivo"],
                        column_config={"papel": st.column_config.SelectboxColumn("Posição", options=list(ROLE_LABELS)),
                                       "funcao": st.column_config.SelectboxColumn("Função", options=[""] + list(R.ROLES)),
                                       "urgencia": st.column_config.NumberColumn("Urgência", min_value=0, max_value=100),
                                       "ativo": st.column_config.CheckboxColumn("Ativa")})
    edits = []
    for e in ed.to_dict("records"):
        f = e.get("funcao") or None
        edits.append({"id": e.get("id") or None, "ativo": bool(e.get("ativo", True)), "papel": e.get("papel"),
                      "funcao": f, "urgencia": e.get("urgencia")})
    return Nd.apply_edits(needs, edits)


def _profile_form(needs: list, team: str, budget: Optional[float], key: str) -> Optional[SearchProfile]:
    st.markdown("#### 2 · Perfil de busca")
    if not needs:
        st.info("Sem necessidade ativa: acrescente uma na tabela acima.")
        return None
    pick = st.selectbox("Partir da necessidade", range(len(needs)), format_func=lambda i: _need_label(needs[i]),
                        key=f"rec_need_pick_{key}")
    base = from_need(needs[pick], team, budget)
    roles = list(ROLE_LABELS)
    with st.form(f"rec_profile_{key}_{pick}", border=False):
        a, b, c = st.columns(3)
        pos = a.selectbox("Posição", roles, index=roles.index(base.posicao) if base.posicao in roles else 0,
                          format_func=lambda r: ROLE_LABELS[r])
        fam = R.family(pos)
        funcs = [""] + R.roles_of(fam)
        fn = b.selectbox("Função", funcs, index=funcs.index(base.funcao) if base.funcao in funcs else 0,
                         format_func=lambda r: "qualquer função" if not r else f"{R.ROLES[r]['nome']} ({R.ROLES[r]['fm']})")
        role_sq = c.selectbox("Para ser", list(ROLES_IN_SQUAD), index=list(ROLES_IN_SQUAD).index(base.papel_no_elenco),
                              format_func=ROLES_IN_SQUAD.get)
        d, e, f = st.columns(3)
        amin = d.number_input("Idade mínima", 15, 45, int(base.idade_min or FORM_AGE[0]))
        amax = e.number_input("Idade máxima", 15, 45, int(base.idade_max or FORM_AGE[1]))
        verba = f.number_input("Verba de transferência (€ mi, 0 = desconhecida)", 0.0, 500.0,
                               float((base.orcamento_eur or 0) / 1e6), step=.5)
        g, h, i = st.columns(3)
        deal = g.selectbox("Negociação", list(DEALS), format_func=DEALS.get)
        obj = h.selectbox("Objetivo", list(OBJECTIVES), index=list(OBJECTIVES).index(base.objetivo), format_func=OBJECTIVES.get)
        risk = i.selectbox("Risco aceitável", list(RISKS), index=list(RISKS).index(base.risco), format_func=RISKS.get)
        j, k = st.columns(2)
        want = j.multiselect("Características obrigatórias", list(TRAITS))
        forbid = k.multiselect("Características proibidas", list(TRAITS))
        s1, s2 = st.columns(2)
        smin = s1.number_input("Salário mínimo (€ mil/mês, opcional)", 0.0, 10000.0, 0.0)
        smax = s2.number_input("Salário máximo (€ mil/mês, opcional)", 0.0, 10000.0, 0.0)
        go = st.form_submit_button("🎯 Buscar candidatos para este perfil", width="stretch")
    st.caption(f"Pré-preenchido pela necessidade: {base.motivo}")
    if not go and not st.session_state.get(f"rec_ran_{key}"):
        return None
    if go:
        prof = SearchProfile(clube=team, posicao=pos, funcao=fn or None, papel_no_elenco=role_sq,
                             idade_min=float(amin), idade_max=float(amax), orcamento_eur=verba * 1e6 or None,
                             salario_min_eur=smin * 1e3 or None, salario_max_eur=smax * 1e3 or None, negociacao=deal,
                             obrigatorias=want, proibidas=forbid, risco=risk, objetivo=obj, motivo=base.motivo)
        st.session_state[f"rec_ran_{key}"] = prof.to_dict()
    return SearchProfile(**st.session_state[f"rec_ran_{key}"])


def _ranking_block(res: Dict[str, Any], key: str) -> Optional[Dict[str, Any]]:
    st.markdown("#### 3 · Ranking contextual")
    rk = res["ranking"]
    w = res["pesos"]
    st.caption("Pesos (editoriais, ainda sem calibração histórica): "
               + " · ".join(f"{Dc.DIM_LABEL[k]} {100 * v:.0f}%" for k, v in w.items())
               + ". " + (res["sensibilidade"].get("texto") or ""))
    if rk.empty:
        empty_state("Nenhum candidato no perfil", "Afrouxe idade, verba ou características.", "🎯")
        return None
    view = pd.DataFrame({
        "#": rk["posicao_ranking"], "Jogador": rk["nome"], "Clube": rk["clube"], "Idade": rk["idade"],
        "Qualidade": rk["dim_A"], "Tática": rk["dim_B"], "Potencial": rk["dim_C"], "Viabilidade": rk["dim_D"],
        "Índice": rk["indice"], "Confiança": (100 * rk["confianca"]).round(0),
        "Lacuna": ["⚠️ " + ", ".join(list(x) + list(a or [])) if (x or a) else ""
                   for x, a in zip(rk["lacunas"], rk["avisos"])],
        "Faixa": rk["faixa"].map(Dc.TIER_LABEL),
        "Preço estimado": [_money((p or {}).get("preco_base_eur")) for p in rk["preco"]],
        "Nota humana": rk["nota_humana"]}).head(40)
    comparison_table(view, caption="Dimensão vazia = sem base (fora da conta, não zero). Confiança separada do índice.")
    f = res["filtros"]
    st.caption(f"Universo {f.get('universo', 0)} · fora pela posição {f.get('posicao', 0)} · do próprio clube "
               f"{f.get('proprio_clube', 0)} · idade {f.get('idade', 0)} · verba {f.get('verba_grosseira', 0)} · "
               f"duplicados juntados {f.get('duplicados', 0)} · fora da pré-seleção por overall/potencial (antes do "
               f"encaixe na função) {f.get('fora_pre_selecao', 0)}.")
    for name, df, col in (("Fora do perfil", res["fora_do_perfil"], "motivo_fora"),
                          ("Sem base para recomendar", res["sem_base"], "motivo_sem_base")):
        if df is not None and not df.empty:
            with st.expander(f"{name} ({len(df)})"):
                comparison_table(df[["nome", "clube", col]].rename(columns={"nome": "Jogador", "clube": "Clube",
                                                                             col: "Motivo"}).head(60))
    opts = list(range(min(40, len(rk))))
    i = st.selectbox("Abrir dossiê", opts, format_func=lambda j: f"{j + 1}º · {rk.iloc[j]['nome']}",
                     key=f"rec_pick_{key}")
    return rk.iloc[i].to_dict()


def _dossier(row: Dict[str, Any], rk: pd.DataFrame) -> None:
    st.markdown(f"#### 4 · Dossiê — {html.escape(str(row['nome']))}")
    st.caption(row.get("por_que", ""))
    cols = st.columns(4)
    for c, k in zip(cols, Dc.DIMS):
        d = row["dimensoes"][k]
        c.metric(Dc.DIM_LABEL[k], _fmt(d["valor"]), help=d["evidencia"])
        c.caption(f"confiança {100 * d['confianca']:.0f}% · {d['status']} · {row['pontos'].get(k, 0):.1f} pts")
    for k in Dc.DIMS:
        st.markdown(f"- **{Dc.DIM_LABEL[k]}:** {row['dimensoes'][k]['evidencia']}")
    p = row["preco"] or {}
    st.markdown("**Preço e custo**")
    st.markdown(f"- {p.get('valor_mercado_rotulo')}: {_money(p.get('valor_mercado_eur'))}\n"
                f"- {p.get('preco_rotulo')}: otimista {_money(p.get('preco_otimista_eur'))} · base "
                f"{_money(p.get('preco_base_eur'))} · pessimista {_money(p.get('preco_pessimista_eur'))}\n"
                f"  - regra: {p.get('regra_preco')}\n- {p.get('salario_rotulo')}\n- Custo total: {p.get('custo_total')}")
    a = row["aceitacao"]
    st.markdown(f"**Aceitação do jogador:** {a['estado']} — " +
                ("; ".join(a["indicios_favoraveis"] + a["indicios_contrarios"]) or "sem indício na base") +
                f". _{a['nota']}_")
    st.markdown(f"**Disponibilidade física (só o observado):** {row['disponibilidade']['texto']}")
    st.markdown(f"**Risco:** {row['risco']:.2f} (falta de evidência + viabilidade baixa)"
                + ("".join(f"\n- {x}" for x in row.get("avisos") or [])))
    if row.get("nota_humana"):
        st.caption(row["nota_humana"])
    alt = Al.alternatives(rk, row["pessoa"])
    st.markdown("**Se não der para contratar — alternativas**")
    if alt["alternativas"]:
        comparison_table(pd.DataFrame([{"Jogador": x["nome"], "Clube": x["clube"], "Índice": x["indice"],
                                        "Confiança": x["confianca"], "Risco": x["risco"],
                                        "Oportunidade (benefício/custo)": x["oportunidade"], "Por quê": x["porque"]}
                                       for x in alt["alternativas"]]))
    if alt["mais_barato"]:
        st.success("💡 Mais barato com quase o mesmo benefício: **" + str(alt["mais_barato"]["nome"]) + "** — "
                   + alt["mais_barato"]["porque"])


def render(team: str, version: str, universe: pd.DataFrame, roster: pd.DataFrame, buyer: Dict[str, Any],
           country: str, competition: str = "", votes: Optional[Dict[str, Any]] = None,
           used_roles: Optional[set] = None, nossos: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> None:
    key = "".join(ch for ch in str(team).lower() if ch.isalnum())[:40]
    if roster is None or roster.empty:
        st.info("Sem elenco identificado do clube: o diagnóstico precisa do elenco (escalações/elenco inscrito).")
    with st.spinner("Lendo o elenco por posição e por função..."):
        diag = _diagnose(team, version, roster if roster is not None else pd.DataFrame(), universe,
                         tuple(sorted(used_roles or ())))
    needs = _diagnosis_block(diag, key)
    budget = buyer.get("orcamento_proxy_eur") if isinstance(buyer, dict) else None
    prof = _profile_form(needs, team, budget, key)
    if prof is None:
        return
    with st.spinner("Medindo qualidade, encaixe na função, potencial e viabilidade..."):
        res = Dc.evaluate(universe, prof, buyer=buyer, buyer_country=country, roster=roster, votes=votes,
                          competition=competition, buyer_league=str((buyer or {}).get("liga") or competition), nossos=nossos)
    if res["erros"]:
        st.warning("Perfil incompleto: " + "; ".join(res["erros"]))
        return
    from src.scout import suggestion_log

    suggestion_log.record("recrutamento", team, res["ranking"], posicao=str(getattr(prof, "posicao", "") or ""))
    row = _ranking_block(res, key)
    if row:
        _dossier(row, res["ranking"])
