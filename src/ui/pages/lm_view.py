"""Rodada 27m — painel do MODELO DE LINGUAGEM do laboratório (treino, perplexidade, curva, geração ao vivo)."""

from __future__ import annotations

import pandas as pd
import streamlit as st


def render(key: str = "lm") -> None:
    from src.intelligence.lab_ai import lm as LM

    st.markdown("#### ✍️ Modelo de linguagem do laboratório (a parte GERATIVA da nossa IA)")
    st.markdown(
        "**Em palavras simples:** a IA lê frases de análise tática (escritas por nós e as respostas que você aprovou com "
        "👍) e aprende **qual palavra costuma vir depois de outras duas**. Com isso ela consegue (1) dar uma nota de "
        "naturalidade para qualquer frase e escolher, entre várias redações da mesma resposta, a que soa mais como um "
        "analista; e (2) **escrever frases novas**, palavra por palavra. Números e nomes nunca passam por ela: a redação "
        "muda, os fatos não.")
    info = LM.load_info()
    c = st.columns(4)
    c[0].metric("Versão", f"v{(info or {}).get('versao', 0):03d}" if info else "—")
    c[1].metric("Perplexidade (validação)", f"{info['ppl_validacao']:.1f}" if info else "—",
                help="Quanto o modelo se 'surpreende' com frases que NÃO viu no treino. Menor = escreve mais parecido "
                     "com um analista. Medida em frases separadas antes do treino (prova).")
    c[2].metric("Frases no corpus", (info or {}).get("frases_treino", 0) + (info or {}).get("frases_validacao", 0) if info else "—")
    c[3].metric("Respostas aprovadas (👍)", (info or {}).get("respostas_aprovadas", 0) if info else "—")
    if st.button("🧠 Treinar o modelo de linguagem agora", key=f"{key}_train", type="primary"):
        logs = []
        with st.spinner("Treinando (segundos)…"):
            res = LM.train(progress=logs.append)
        st.success(("✅ Versão nova PROMOVIDA" if res["promovido"] else "Mantida a versão atual (a nova não foi melhor na "
                    "prova)") + f" · D = {res['D']} · perplexidade de validação {res['ppl_validacao']:.1f}")
        st.code("\n".join(logs))
        info = res
    if info:
        with st.expander("🔧 Parte técnica: como o treino escolhe e valida", expanded=False):
            st.markdown(
                "- **Modelo:** trigrama de palavras com **suavização Kneser-Ney interpolada** — P(w₃ | w₁ w₂) mistura a "
                "contagem do trigrama (com desconto D) com a probabilidade de **continuação** do bigrama e da palavra "
                "(quantos contextos diferentes a antecedem). Assim nenhuma frase nova recebe probabilidade zero.\n"
                "- **Dados:** corpus tático + respostas com 👍; números viram `<num>` (aprende estilo, não decora estatística); "
                "frases repetidas entram uma vez (sem vazamento entre treino e prova).\n"
                "- **Separação:** 80% treino, 20% validação (prova), sorteio fixo (semente 7).\n"
                "- **Hiperparâmetro:** o desconto **D** é escolhido numa grade pelo menor erro na validação.\n"
                "- **Promoção:** a versão nova só substitui a atual se a perplexidade de validação cair (ou se a prova mudou "
                "de tamanho com mais dados). Depois de escolher D, o campeão é re-treinado com todas as frases.")
            g = pd.DataFrame(info.get("grade") or [])
            if not g.empty:
                st.markdown("**Grade do desconto D** (treino × validação)")
                st.dataframe(g.rename(columns={"ppl_treino": "Perplexidade treino", "ppl_validacao": "Perplexidade validação"}),
                             hide_index=True, width="stretch")
            cv = pd.DataFrame(info.get("curva") or [])
            if not cv.empty:
                st.markdown("**Curva de aprendizado** — quanto mais frases, menor a surpresa na prova (é por isso que cada "
                            "👍 melhora a IA)")
                st.line_chart(cv.set_index("frases")[["ppl_treino", "ppl_validacao"]])
            h = pd.DataFrame(LM.history())
            if not h.empty:
                st.markdown("**Histórico de treinos**")
                cols = [c for c in ("quando", "versao", "D", "ppl_treino", "ppl_validacao", "frases_treino",
                                    "respostas_aprovadas", "promovido") if c in h]
                st.dataframe(h[cols].iloc[::-1], hide_index=True, width="stretch")
    st.markdown("**Ver a IA escrevendo** (geração livre, palavra por palavra — mostra o que o modelo aprendeu)")
    a, b = st.columns([3, 1])
    prompt = a.text_input("Comece a frase", value="O time precisa", key=f"{key}_prompt")
    temp = b.slider("Criatividade", .3, 1.5, .7, .1, key=f"{key}_temp",
                    help="Temperatura da amostragem: baixa = frases mais seguras e repetidas; alta = mais variadas.")
    if st.button("✍️ Gerar", key=f"{key}_gen"):
        m = LM.model()
        for i in range(3):
            st.markdown(f"- {m.generate(prompt, 28, temp, seed=None)}")
        st.caption("Geração livre (sem números do jogo) — no Assistente a IA NÃO inventa frases soltas: ela só escolhe a "
                   "redação de respostas cujos números já foram conferidos.")
