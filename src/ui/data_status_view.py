"""Rodada 27y — Bastidores › Sistema: "🕒 Os dados estão em dia?" e "📜 Fontes e licenças"."""

from __future__ import annotations

import streamlit as st


@st.cache_data(ttl=600, show_spinner=False)
def _fresh_rows() -> list:
    from src.data_hub.db import DataHubDB
    from src.data_hub.freshness import report

    with DataHubDB().connect() as c:
        return report(c)


def render_freshness() -> None:
    import pandas as pd

    from src.data_hub.freshness import headline, site_versions

    try:
        rows = _fresh_rows()
    except Exception as exc:                          # banco ainda não preparado
        st.info(f"Ainda não dá para medir ({type(exc).__name__}).")
        return
    msg = headline(rows)
    (st.success if msg.startswith("Dados em dia") else st.warning)(msg)
    sv = site_versions()
    if sv:
        st.caption(f"Site · base de {str(sv.get('atualizado_em_base') or sv.get('criado_em') or '—')[:16]} · "
                   f"Scout de {str(sv.get('atualizado_em_scout') or '—')[:16]} · versão {sv.get('versao', '—')}")
    if rows:
        df = pd.DataFrame(rows).rename(columns={
            "fonte": "Fonte", "situacao": "Situação", "ultimo_jogo": "Último jogo", "dias_sem_jogo": "Dias sem jogo",
            "partidas": "Partidas", "ultima_gravacao": "Última gravação", "dias_sem_gravar": "Dias sem gravar"})
        st.dataframe(df, hide_index=True, width="stretch")
    st.caption("Em dia = jogo novo há até 3 dias · atrasada = 4–10 · parada = mais de 10. Bases históricas não "
               "recebem jogos novos.")


def render_licenses() -> None:
    import pandas as pd

    from src.data_hub import license_policy as lic

    prof = lic.site_profile()
    st.markdown("**Perfil deste app:** " + ("🌐 público — só fontes de licença aberta" if prof == "A"
                                             else "🔒 privado — uso pessoal do dono (todas as fontes)"))
    df = pd.DataFrame(lic.registry_rows(prof)).rename(columns={
        "nome": "Fonte", "licenca": "Licença", "uso": "Para que usamos", "nivel": "Pode publicar?",
        "no_site": "Neste app", "credito": "Crédito", "url": "Endereço"})
    df["Pode publicar?"] = df["Pode publicar?"].map({
        lic.ALLOW: "sim", lic.ATTRIB: "sim, com crédito", lic.HOLD: "aguardando conferir os termos",
        lic.EXCLUDE: "não (uso pessoal)"})
    st.dataframe(df.drop(columns=["fonte"]), hide_index=True, width="stretch")
    credits = [r["credito"] for r in lic.registry_rows(prof) if r["credito"] and r["no_site"] == "sim"]
    for c in credits:
        st.caption("Crédito: " + c)
    st.caption("Resumo: o app no PC e o site privado são de uso pessoal e não comercial. Um site aberto ao público "
               "leva só o que a licença permite (perfil A). Detalhes em docs/LICENCAS.md.")
