"""Rodada 29 — Bastidores › Sistema › "🩺 Saúde do laboratório" (só dono). Lê `src/ops/health_panel.collect`
com cache curto (60 s); botões só para as ações reversíveis (fechar disjuntor, liberar quarentena, restaurar selo)."""

from __future__ import annotations

import streamlit as st


@st.cache_data(ttl=60, show_spinner=False)
def _health() -> dict:
    from src.ops.health_panel import collect

    return collect()


def render() -> None:
    import pandas as pd

    from src.ops import actuators as OPS
    from src.ops import health_panel as H

    try:
        h = _health()
    except Exception as exc:                                   # noqa: BLE001 — banco ainda não preparado
        st.info(f"Ainda não dá para montar o painel ({type(exc).__name__}).")
        return
    warn = H.headline(h)
    if warn:
        st.warning("Precisa de atenção: " + " · ".join(warn))
    else:
        st.success("Tudo em ordem nas verificações automáticas.")
    st.caption(f"Painel montado em {h.get('montado_em_s')} s (cache de 1 min). Autonomia: o programa só alerta (nível 1), "
               "diagnostica (2) e faz correções reversíveis registradas (3). Nada de dado é apagado sozinho.")

    b, p, a = h.get("banco") or {}, h.get("processo") or {}, h.get("armazenamento") or {}
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Banco", f"{b.get('tamanho_mb') or '—'} MB", f"WAL {b.get('wal_mb', '—')} MB", delta_color="off")
    c2.metric("Memória do app", f"{p.get('memoria_mb', '—')} MB", f"pico {p.get('pico_mb', '—')} MB", delta_color="off")
    c3.metric("Disco livre", f"{a.get('disco_livre_gb', '—')} GB")
    c4.metric("Fila de revisão", (h.get("filas") or {}).get("duplicadas_a_revisar", 0))

    integ = b.get("integridade") or {}
    st.caption("Integridade rápida: " + (f"{integ.get('resultado')} em {integ.get('s')} s ({integ.get('em')})"
                                         if integ else "ainda não rodada"))
    if st.button("Rodar integridade rápida (só leitura; pode levar minutos na base grande)", key="ops_qc"):
        with st.spinner("conferindo…"):
            r = H._safe(H.run_quick_check, b.get("arquivo"))
        st.write(r)
        _health.clear()

    st.markdown("##### Fontes")
    if isinstance(h.get("fontes"), list) and h["fontes"]:
        st.dataframe(pd.DataFrame(h["fontes"]), hide_index=True, width="stretch")
    br = {k: v for k, v in OPS.breakers().items() if v.get("aberto_ate")}
    for src, v in br.items():
        if st.button(f"Fechar disjuntor de {src} (aberto até {v['aberto_ate']})", key=f"ops_br_{src}"):
            OPS.close_breaker(src)
            _health.clear()
            st.rerun()
    for src in OPS.quarantined():
        if st.button(f"Liberar {src} da quarentena", key=f"ops_q_{src}"):
            OPS.release(src)
            _health.clear()
            st.rerun()
    if not OPS.seal_ok():
        s = OPS.seals().get(OPS.SEAL) or {}
        st.info("Selo 'calibrado' do Scout suspenso: " + "; ".join(s.get("motivos") or []))
        if st.button("Conferi as notas: restaurar o selo", key="ops_seal"):
            OPS.restore_seal()
            _health.clear()
            st.rerun()

    # dentro do expander de Bastidores: abas (o Streamlit não aceita expander dentro de expander)
    t1, t2, t3, t4, t5 = st.tabs(["Tempos de tela", "Erros recentes", "Deploy e armazenamento", "Custos", "Atuações"])
    with t1:
        t = h.get("tempos")
        st.dataframe(pd.DataFrame(t), hide_index=True, width="stretch") if isinstance(t, list) and t else st.caption("sem medições")
    with t2:
        e = h.get("erros")
        st.dataframe(pd.DataFrame(e), hide_index=True, width="stretch") if isinstance(e, list) and e else st.caption("nenhum")
    with t3:
        st.json({"deploy": h.get("deploy"), "armazenamento": a, "processo": p, "filas": h.get("filas")})
    with t4:
        st.dataframe(pd.DataFrame(h.get("custos") or []), hide_index=True, width="stretch")
        st.caption("Limites consultados em 22/12/2026 nas páginas oficiais; cenários em docs/TIL_AUTONOMY_AND_MONITORING.md.")
    with t5:
        rows = h.get("atuacoes") or []
        if rows:
            st.dataframe(pd.DataFrame(rows)[["em", "nivel_nome", "tipo", "alvo", "acao", "como_desfazer"]],
                         hide_index=True, width="stretch")
        else:
            st.caption("nenhuma atuação registrada")
