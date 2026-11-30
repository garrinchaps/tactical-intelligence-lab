"""Rodada 27n — painel "🧭 Entender a pergunta": o classificador de intenção (Naive Bayes feito do zero)."""

from __future__ import annotations

import pandas as pd
import streamlit as st


def render(key: str = "intent") -> None:
    from src.intelligence.lab_ai import intent as I

    st.markdown("#### 🧭 Entender a pergunta — a IA que descobre O QUE você quer saber")
    st.markdown(
        "**Em palavras simples:** antes de responder, a IA precisa entender a pergunta. \"Onde o Palmeiras marcava pior?\" "
        "pede a **defesa**; \"o que o Abel fez de diferente?\" pede o **técnico**; \"detalhe isso\" continua o assunto. Ela "
        "aprende isso com **exemplos de perguntas** (escritos por nós + os que você ensinar) e, para tolerar erro de "
        "digitação, também olha **pedaços de 4 letras** de cada palavra — \"esztudiantes\" ainda se parece com "
        "\"estudiantes\".")
    info = I.info()
    c = st.columns(4)
    c[0].metric("Intenções que conhece", len(I.INTENTS))
    c[1].metric("Exemplos de treino", (info or {}).get("exemplos", len(I.dataset())))
    c[2].metric("Ensinados por você", len(I.user_examples()))
    c[3].metric("Acerto na prova", f"{100 * info['acerto_validacao']:.0f}%" if info else "—",
                help="Perguntas separadas ANTES do treino (a IA não as viu). É a nota honesta do modelo.")

    st.markdown("##### 1. Teste uma pergunta")
    q = st.text_input("Escreva como você perguntaria no Assistente", value="onde o estudiantes deveria ter ido melhor?",
                      key=f"{key}_q")
    if q:
        y, p, probs = I.classify(q)
        top = sorted(probs.items(), key=lambda kv: -kv[1])[:4]
        st.markdown(f"**Entendi como:** {I.INTENTS.get(y, y)} — confiança **{100 * p:.0f}%**")
        st.bar_chart(pd.DataFrame({"intenção": [I.INTENTS[k] for k, _ in top], "probabilidade": [v for _, v in top]})
                     .set_index("intenção"))
        st.caption("Abaixo de 55% de confiança o Assistente não arrisca: usa o caminho antigo (ranking/analista clássico).")

    st.markdown("##### 2. Ensine")
    with st.form(f"{key}_teach", clear_on_submit=True):
        a, b = st.columns([3, 2])
        nq = a.text_input("Pergunta")
        ny = b.selectbox("O que ela pede", list(I.INTENTS), format_func=lambda k: I.INTENTS[k])
        if st.form_submit_button("➕ Adicionar exemplo") and nq.strip():
            I.add_example(nq, ny)
            st.success("Exemplo guardado. Treine (passo 3) para a IA aprender.")
    mine = I.user_examples()
    if mine:
        with st.expander(f"Seus exemplos ({len(mine)})"):
            st.dataframe(pd.DataFrame([{"Pergunta": q_, "Intenção": I.INTENTS.get(y_, y_)} for q_, y_ in mine[::-1]]),
                         hide_index=True, width="stretch")

    st.markdown("##### 3. Treine")
    if st.button("🧭 Treinar o entendimento das perguntas", type="primary", key=f"{key}_train"):
        with st.spinner("Treinando (segundos)…"):
            info = I.train()
        st.success(("✅ Versão nova em uso" if info["promovido"] else "Mantida a versão anterior (a nova errou mais na prova)")
                   + f" · acerto na prova {100 * info['acerto_validacao']:.0f}% · α = {info['alpha']}")

    if info:
        st.markdown("##### 4. Como ela está indo")
        g = pd.DataFrame(info.get("grade") or [])
        if not g.empty:
            st.markdown("**Grade da suavização α** — treino × prova (escolhe a de maior acerto na prova)")
            st.dataframe(g.rename(columns={"alpha": "α", "acerto_treino": "Acerto treino", "acerto_validacao": "Acerto prova"}),
                         hide_index=True, width="stretch")
        conf = info.get("confusao") or {}
        if conf:
            labs = sorted(conf)
            m = pd.DataFrame([[conf.get(r, {}).get(c, 0) for c in labs] for r in labs], index=labs, columns=labs)
            m = m.loc[m.sum(axis=1) > 0, :]
            st.markdown("**Matriz de confusão na prova** — linha = intenção certa, coluna = o que a IA disse. A diagonal são "
                        "os acertos; fora dela, as confusões (são elas que você corrige ensinando exemplos).")
            st.dataframe(m.style.background_gradient(cmap="Blues"), width="stretch")
        err = info.get("erros_validacao") or []
        if err:
            with st.expander(f"Perguntas da prova que ela errou ({len(err)})"):
                st.dataframe(pd.DataFrame(err).assign(certo=lambda d: d["certo"].map(I.INTENTS),
                                                      previsto=lambda d: d["previsto"].map(I.INTENTS))
                             .rename(columns={"pergunta": "Pergunta", "certo": "Certo", "previsto": "A IA disse"}),
                             hide_index=True, width="stretch")
        pistas = info.get("pistas") or {}
        if pistas:
            with st.expander("As pistas que mais pesam em cada intenção (o que a IA 'aprendeu')"):
                st.dataframe(pd.DataFrame([{"Intenção": I.INTENTS.get(k, k), "Pistas": ", ".join(v)} for k, v in pistas.items()]),
                             hide_index=True, width="stretch")
        h = pd.DataFrame(I.history())
        if len(h) >= 2:
            st.markdown("**Evolução do acerto na prova a cada treino**")
            st.line_chart(h.set_index("quando")[["acerto_treino", "acerto_validacao"]])
    with st.expander("🔧 Parte técnica: Naive Bayes multinomial"):
        st.markdown(
            "- **Regra de Bayes:** P(intenção | pergunta) ∝ P(intenção) · Π P(pista | intenção). 'Ingênuo' porque supõe as "
            "pistas independentes — falso na linguagem, mas funciona muito bem com poucos exemplos.\n"
            "- **Pistas (features):** palavras, pares de palavras (\"marcava pior\") e pedaços de 4 letras com bordas "
            "(`<est`, `estu`, `tuda`…), o que dá tolerância a erro de digitação.\n"
            "- **Suavização de Laplace α:** pista nunca vista numa intenção recebe (0 + α)/(total + α·V), nunca zero.\n"
            "- **Separação:** 20% dos exemplos de CADA intenção vão para a prova (estratificado, semente fixa).\n"
            "- **Escolha de α** pela prova; depois o campeão é re-treinado com todos os exemplos.\n"
            "- **Promoção:** a versão nova só entra se não acertar menos na prova (ou se ganhou exemplos novos).\n"
            "- **Confiança:** softmax dos log-escores; abaixo de 55% o Assistente usa o caminho antigo.")
