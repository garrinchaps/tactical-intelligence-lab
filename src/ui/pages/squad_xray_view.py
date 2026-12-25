"""Rodada 30 — aba "🩻 Raio-X e reforços" do Scout e aba "📰 Mercado e contratos".

Raio-X: cada posição num cartão com a situação (A estrutural · B melhoria · C só oportunidade · D sem necessidade),
quem é titular/reserva/jovem/pode sair, contrato (com o status de onde veio), jogos grandes e o que o reforço precisa
ser. Embaixo, os reforços por faixa (sem custo · barato · jovem · pronto · alto nível), já conferidos pela equipe de
etapas de conferência (Fiscalizador e Auditor podem barrar). Mercado: registro de notas com status (oficial/confirmado/reportado/
rumor/informado), histórico e contratos que vencem.
"""

from __future__ import annotations

import html
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st

from src.recruitment import market_intel as MI
from src.recruitment import opportunities as OP
from src.recruitment import squad_intel as SI
from src.scout import suggestion_log


def _money(v) -> str:
    return "—" if v is None or pd.isna(v) else f"€ {float(v) / 1e6:.1f} mi"


def _q(v) -> str:
    return "s/ nota" if v is None else f"{v:.0f}"


class _ScoutProvider:
    """Provedor das etapas de conferência com o elenco e a verba JÁ calculados pela tela do Scout (nada recalculado)."""

    def __init__(self, team, universe, roster, aliases, used, buyer, notes, evaluations):
        self._t, self._u, self._r, self._a, self._used = team, universe, roster, aliases, used
        self._b, self._n, self._e = buyer, notes, evaluations

    def clubs(self):
        return [self._t]

    def universe(self):
        return self._u

    def roster(self, club):
        return self._r, self._a, self._used

    def not_ours(self, club):
        from src.scout import snapshot as S
        from src.ui.pages.scout import _not_ours

        return lambda d: _not_ours(d, club, S.version(), self._r)

    def buyer(self, club, roster):
        return self._b

    def notes(self):
        return self._n

    def evaluations(self):
        return self._e


def _evaluations():
    from src.intelligence.agents.provider import AppProvider

    return AppProvider().evaluations()


def _notes(db) -> List[Dict[str, Any]]:
    try:
        MI.seed(db)
    except Exception:
        pass
    return MI.notes(db)


def _player_line(p: Dict[str, Any]) -> str:
    tags = " ".join(f'<span style="background:#1E2A44;border-radius:6px;padding:0 .35rem;font-size:.72rem">'
                    f'{html.escape(t)}</span>' for t in p["marcas"])
    c = p["contrato"]
    ctr = "" if c["situacao"] == "sem_informacao" else f' · {html.escape(c["texto"])}'
    bg = p.get("jogos_grandes") or {}
    big = f' · {html.escape(bg["texto"])}' if bg.get("medido") else ""
    age = "" if p["idade"] is None else f'{p["idade"]:.0f} a · '
    pot = "" if p["potencial"] is None else f' · pot. {p["potencial"]:.0f}'
    return (f'<div style="padding:.18rem 0;border-bottom:1px solid #131c2e"><b>{html.escape(str(p["nome"]))}</b> '
            f'<span style="color:#94A3B8">— {html.escape(p["papel_no_elenco"])} · {age}qualidade {_q(p["qualidade"])}'
            f'{pot}{ctr}{big}</span> {tags}</div>')


def _group_card(g: Dict[str, Any]) -> None:
    body = "".join(_player_line(p) for p in g["jogadores"]) or '<div style="color:#94A3B8">ninguém na posição</div>'
    if g["improvisados"]:
        body += '<div style="color:#94A3B8;font-size:.82rem">improvisos: ' + ", ".join(
            html.escape(str(i["nome"])) for i in g["improvisados"]) + "</div>"
    why = "".join(f"<li>{html.escape(w)}</li>" for w in g["porques"][:4])
    hz = g.get("horizonte") or {}
    for a in hz.get("alertas") or []:                       # rodada 34: alerta por idade (critério editorial)
        why += f'<li style="color:#A78BFA">⏳ {html.escape(a["texto"])}</li>'
    if hz.get("alertas"):
        why += f'<li style="color:#94A3B8;font-size:.8rem">critério: {html.escape(hz.get("regra") or "")}</li>'
    for e in g.get("excesso") or []:                       # rodada 34: possível excedente (critério editorial)
        why += f'<li style="color:#F59E0B">♻️ {html.escape(str(e["nome"]))}: {html.escape(e["motivo"])}</li>'
    st.markdown(
        f'<div class="fm-card" style="border-left:5px solid {g["cor"]};border-radius:12px;padding:.6rem .9rem;'
        f'margin-bottom:.6rem"><div style="display:flex;justify-content:space-between"><b style="font-size:1.02rem">'
        f'{html.escape(g["rotulo"])}</b><span style="color:{g["cor"]};font-weight:700">{html.escape(g["situacao_rotulo"])}'
        f'</span></div>{body}<ul style="margin:.35rem 0 .2rem 1rem;color:#CBD5E1;font-size:.86rem">{why}</ul>'
        f'<div style="font-size:.86rem"><b>O reforço precisa ser:</b> {html.escape(g["alvo"].get("texto") or "—")}</div>'
        f'</div>', unsafe_allow_html=True)


def _finance_block(team: str, fin: Dict[str, Any], db, key: str) -> None:
    color = {"restrita": "#EF4444", "forte": "#22C55E"}.get(fin["nivel"], "#3B82F6")
    mot = "".join(f"<li>{html.escape(m)}</li>" for m in fin["motivos"])
    st.markdown(
        f'<div class="fm-card" style="border-left:5px solid {color};border-radius:12px;padding:.6rem .9rem">'
        f'<b>💰 Janela do {html.escape(team)}</b> — finanças <b style="color:{color}">{html.escape(fin["rotulo"])}</b> · '
        f'teto por contratação {_money(fin.get("teto_eur"))} · típica {_money(fin.get("tipica_eur"))}'
        f'<div style="color:#94A3B8;font-size:.84rem">{html.escape(fin["explica"])} — {html.escape(fin["fonte_verba"])}'
        f'</div><ul style="margin:.3rem 0 0 1rem;font-size:.86rem">{mot}</ul></div>', unsafe_allow_html=True)
    with st.expander("✏️ Informar a situação financeira do clube (fica registrada com status e data)"):
        with st.form(f"xr_fin_{key}", border=False):
            a, b, c = st.columns(3)
            kind = a.selectbox("Situação", list(MI.CLUB_KINDS), format_func=MI.CLUB_KINDS.get)
            status = b.selectbox("Status", [s for s in MI.STATUS if s not in ("cadastro", "observado")],
                                 index=list(s for s in MI.STATUS if s not in ("cadastro", "observado")).index("informado"),
                                 format_func=lambda s: MI.STATUS[s][0])
            val = c.number_input("Valor (€ mi, opcional)", 0.0, 500.0, 0.0, .5)
            txt = st.text_input("O que se sabe (e de onde)")
            src = st.text_input("Fonte (link ou nome do veículo)", value="")
            if st.form_submit_button("Registrar"):
                try:
                    MI.add_note(db, {"alvo": "clube", "clube": team, "tipo": kind, "status": status, "texto": txt,
                                     "valor_eur": val * 1e6 or None, "fonte": src or "informado na tela"})
                    st.success("Registrado. A próxima leitura já usa.")
                    _forget()
                except ValueError as exc:
                    st.warning(str(exc))


def _cand_row(c: Dict[str, Any]) -> Dict[str, Any]:
    return {"Jogador": c["nome"], "Clube": c.get("clube"), "Idade": c.get("idade"), "Qualidade": c.get("qualidade"),
            "Potencial": c.get("potencial"), "Ganho sobre o titular": c.get("ganho"),
            "Custo": c.get("preco"), "Por quê": "; ".join(c.get("porque") or []),
            "Alertas": "; ".join(dict.fromkeys(c.get("alertas") or []))}


def render(team: str, universe: pd.DataFrame, roster: pd.DataFrame, aliases: List[str], used: Optional[set],
           buyer: Dict[str, Any], db) -> None:
    from src.intelligence.agents.team import Coordenador
    from src.ui.components import comparison_table

    key = "".join(ch for ch in str(team).lower() if ch.isalnum())[:40]
    notes = _notes(db)
    ev = _evaluations()
    prov = _ScoutProvider(team, universe, roster, aliases, used, buyer, notes, ev)
    fin = MI.club_finance(team, buyer, notes)
    _finance_block(team, fin, db, key)
    if roster is None or roster.empty:
        st.info("Sem elenco identificado do clube: o raio-X precisa das escalações ou do elenco inscrito.")
        return
    with st.spinner("Raio-X do elenco: quem fica, quem sai, contratos, jogos grandes e o que falta..."):
        x = SI.xray(roster, universe, notes, ev, club=team, club_aliases=aliases, used_roles=used)
    counts = {k: sum(1 for g in x["grupos"] if g["situacao"] == k) for k in "ABCD"}
    cols = st.columns(4)
    for col, k in zip(cols, "ABCD"):
        col.metric(SI.SITUATION[k][0], counts[k])
    st.caption("Regras declaradas (editoriais): " + ", ".join(f"{k} = {v}" for k, v in x["regras"].items())
               + (f" · titular típico do elenco: {x['referencia']:.0f}" if x.get("referencia") is not None else "")
               + ". Contrato: cadastro do Transfermarkt (não é tempo real) ou o registro de mercado (status ao lado).")
    left, right = st.columns(2)
    for i, g in enumerate(x["grupos"]):
        with (left if i % 2 == 0 else right):
            _group_card(g)
    st.markdown("#### 🎯 Reforços que melhoram o elenco (passaram por todas as etapas de conferência)")
    st.caption("Só entra quem é MELHOR que a opção que vai disputar (ou jovem com potencial acima do que o clube tem), "
               "dentro da verba. Rival direto e ídolo de rival ficam de fora, com o motivo.")
    needy = [g for g in x["grupos"] if g["situacao"] in ("A", "B", "C")]
    if not needy:
        st.success("Nenhuma posição precisa de reforço pela regra. Contratar só por oportunidade rara.")
    for g in needy[:6]:
        pedido = {"clube": team, "posicao": g["chave"], "quantidade": 6, "texto": f"raio-x {g['chave']}"}
        res = _run_agents(Coordenador(), pedido, prov, key, g["chave"])
        recs = res.get("recomendados") or []
        suggestion_log.record("raio_x", team, pd.DataFrame(recs), posicao=g["chave"])
        with st.expander(f"{g['situacao_rotulo'][:1]} · {g['rotulo']} — {len(recs)} nome(s)", expanded=g["situacao"] == "A"):
            if recs:
                comparison_table(pd.DataFrame([{**_cand_row(c), "Faixa": OP.band_label(c)}
                                               for c in recs]))
            else:
                st.caption("Nenhum nome passou por todas as etapas de conferência com a verba e as regras atuais.")
            b = res.get("board")
            if b is not None and (b.vetos or any(m.tipo == "divergencia" for m in b.messages)):
                st.caption("⛔ Barrados: " + "; ".join(f"{k} ({v[0]})" for k, v in list(b.vetos.items())[:5]))
            fora = [o for r in (b.facts.get("varredura") if b is not None else []) for o in r.get("fora", [])]
            if fora:
                st.caption("Não sugeridos: " + "; ".join(f"{o['nome']} — {o['motivo']}" for o in fora[:4]))
    st.markdown("#### 💬 Pergunte sobre reforços")
    with st.form(f"xr_ask_{key}", border=False):
        q = st.text_input("Pedido", placeholder=f"Ex.: três zagueiros para o {team}, até 24 anos, até 5 milhões de euros, "
                                                  "melhores em duas características defensivas")
        go = st.form_submit_button("Perguntar")
    if go and q.strip():
        from src.intelligence.agents import query as Q

        p = Q.parse(q, [team])
        p["clube"] = team
        res = Coordenador().run(q, prov, pedido=p)
        st.session_state["agents_last"] = {k: v for k, v in res.items() if k != "board"}
        st.markdown(res["texto"])
        trace_view(res)


def _forget() -> None:
    """Notas mudaram: as respostas guardadas das etapas são refeitas na próxima leitura."""
    for k in [k for k in st.session_state if str(k).startswith("xr_res_")]:
        del st.session_state[k]


def _run_agents(coord, pedido, prov, key, pos):
    ck = f"xr_res_{key}_{pos}_{len(prov.notes())}_{len(prov.universe())}"
    if ck not in st.session_state:
        st.session_state[ck] = coord.run(pedido["texto"], prov, pedido=pedido)
    return st.session_state[ck]


def trace_view(res: Dict[str, Any]) -> None:
    """Mostra as etapas de conferência: contrato, tempo, vetos e o registro de cada uma, mais a impressão digital."""
    from src.intelligence.agents.bus import Message

    with st.expander("🧾 Como esta resposta foi conferida (etapas)"):
        st.caption("São 8 etapas de regras fixas em Python, executadas uma depois da outra no mesmo processo — não são "
                   "IAs independentes conversando. Cada etapa pode barrar um nome; o motivo aparece abaixo.")
        steps = (res.get("trace") or {}).get("etapas") or res.get("etapas") or []
        if steps:
            st.dataframe(pd.DataFrame([{"Etapa": s.get("etapa"), "Lê": s.get("entrada"), "Entrega": s.get("saida"),
                                        "Barra quando": s.get("reprova"), "Tempo (ms)": s.get("ms"),
                                        "Barrou": s.get("vetos"), "Erro": s.get("falhou") or ""} for s in steps]),
                         hide_index=True, width="stretch")
        for m in (res.get("trace") or {}).get("mensagens", []):
            st.markdown(Message(**m).line())
        if res.get("impressao"):
            st.caption(f"Registro do pedido: {res['impressao']} (data/learning/agent_traces.jsonl) — mesmo pedido e "
                       "mesma base dão a mesma resposta.")


def market_tab(team: str, roster: pd.DataFrame, db, transfers: Optional[pd.DataFrame] = None) -> None:
    """Aba "📰 Mercado e contratos": notas com status, contratos que vencem, transferências registradas."""
    from src.ui.components import comparison_table

    st.caption("Sem fonte aberta de transferências em tempo real: aqui ficam o CADASTRO (Transfermarkt, ~semanal), o "
               "que os jogos mostram e o que você registrar — cada linha com status e data. Rumor nunca vira fato.")
    notes = _notes(db)
    mine = [n for n in notes if MI._club_match(n.get("clube"), team) or MI._club_match(n.get("outro_clube"), team)]
    st.markdown("##### 🗒️ Registro de mercado do clube")
    if mine:
        comparison_table(pd.DataFrame([{"Quem": n.get("nome") or team, "O quê": (MI.PLAYER_KINDS.get(n["tipo"]) or
                                                                               MI.CLUB_KINDS.get(n["tipo"])),
                                        "Status": n["status_rotulo"], "Detalhe": n.get("texto"),
                                        "Até": n.get("ate"), "Fonte": n.get("fonte"),
                                        "Registrado em": str(n.get("registrado_em") or "")[:16], "id": n.get("id")}
                                       for n in mine]))
    else:
        st.caption("Nenhuma nota para este clube.")
    with st.form(f"mk_add_{team}", border=False):
        a, b, c = st.columns(3)
        name = a.text_input("Jogador")
        kind = b.selectbox("O quê", list(MI.PLAYER_KINDS), format_func=MI.PLAYER_KINDS.get)
        status = c.selectbox("Status", [s for s in MI.STATUS if s not in ("cadastro", "observado")],
                             format_func=lambda s: MI.STATUS[s][0])
        d, e, f = st.columns(3)
        club = d.text_input("Clube do jogador", value=team)
        until = e.text_input("Até (AAAA-MM-DD, opcional)")
        other = f.text_input("Outro clube (opcional)")
        txt = st.text_input("Detalhe")
        src = st.text_input("Fonte (link ou veículo)")
        if st.form_submit_button("Registrar nota"):
            try:
                MI.add_note(db, {"alvo": "jogador", "nome": name, "clube": club, "tipo": kind, "status": status,
                                 "texto": txt, "ate": until or None, "outro_clube": other or None,
                                 "fonte": src or "informado na tela"})
                st.success("Nota registrada (a anterior sobre o mesmo assunto fica no histórico).")
                _forget()
            except ValueError as exc:
                st.warning(str(exc))
    with st.expander("Retirar uma nota (fica no histórico)"):
        ids = [n["id"] for n in mine if n.get("id") is not None]
        if ids:
            pick = st.selectbox("Nota", ids, format_func=lambda i: next(
                f"#{i} {n.get('nome') or team} — {n.get('texto') or ''}"[:90] for n in mine if n["id"] == i))
            if st.button("Retirar", key=f"mk_rm_{team}"):
                MI.remove_note(db, pick)
                _forget()
                st.success("Retirada.")
    st.markdown("##### 📅 Contratos do elenco")
    if roster is not None and not roster.empty:
        rows = []
        for r in roster.to_dict("records"):
            c = MI.contract_status(r, notes, team)
            rows.append({"Jogador": r.get("nome"), "Posição": r.get("papel"), "Idade": r.get("idade"),
                         "Situação": c["situacao"], "Contrato": c["texto"], "Meses": c.get("meses")})
        df = pd.DataFrame(rows)
        df["_o"] = pd.to_numeric(df["Meses"], errors="coerce").fillna(999)
        comparison_table(df.sort_values("_o").drop(columns="_o"))
    st.markdown("##### 🔁 Transferências registradas (cadastro)")
    tr = MI.recent_transfers(transfers)
    if tr is None or tr.empty:
        st.caption("Nenhuma transferência deste clube no cadastro do último ano (ou a base não tem o vínculo do clube).")
    else:
        comparison_table(tr[[c for c in ("data", "nome", "de_clube", "para_clube", "taxa_eur", "status")
                             if c in tr]].head(40))
