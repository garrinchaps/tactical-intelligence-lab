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


def render_neural(key: str = "nlm") -> None:
    """Rodada 27p — IA GENERATIVA NEURAL: rede que escreve palavra por palavra, treinável com controle total."""
    import time as _time

    from src.intelligence.lab_ai import neural_lm as N

    st.markdown("#### 🧠✍️ IA generativa neural (rede que escreve)")
    st.markdown(
        "**Em palavras simples:** uma **rede neural** lê as últimas palavras e o **tema** (posse, transição, bola parada…) "
        "e calcula a chance de cada próxima palavra — e assim **escreve frases novas**, uma palavra de cada vez. Ela aprende "
        "com o nosso corpus tático, as respostas com 👍 e as frases de análise que o laboratório escreve. **Números e nomes "
        "não são gerados** (proibidos na escrita): o que ela escreve é a leitura em palavras; os números continuam vindo só "
        "dos dados conferidos.")
    inf = N.info()
    c = st.columns(4)
    c[0].metric("Versão", f"v{inf.get('versao', 0):03d}" if inf else "—")
    c[1].metric("Perplexidade neural (validação)", f"{inf['ppl_validacao']:.1f}" if inf else "—",
                help="Surpresa da rede com frases que ela nunca viu (menor = escreve mais parecido com um analista).")
    c[2].metric("Kneser-Ney no mesmo corte", f"{inf['ppl_kn_validacao']:.1f}" if inf else "—",
                help="O modelo estatístico anterior medido nas MESMAS frases de prova.")
    c[3].metric("Em uso no redator", ("rede neural" if inf.get("melhor_que_kn") else "Kneser-Ney") if inf else "Kneser-Ney")
    stt = N.status()
    if stt.get("rodando"):
        st.info("⏳ Treinando em segundo plano (começou " + str(stt.get("inicio") or "") + "). A tela pode ser usada.")
        st.code("\n".join(stt.get("mensagens") or []))
        if st.button("⏹️ Parar", key=f"{key}_stop"):
            N.stop_background()
        if st.button("🔄 Atualizar andamento", key=f"{key}_ref"):
            st.rerun()
    elif stt.get("mensagens"):
        with st.expander("Último treino (registro)"):
            st.code("\n".join(stt.get("mensagens") or []))
    sug, why = N.suggest_next()
    st.markdown(f"**Sugestão para o próximo treino:** {why}")
    with st.form(f"{key}_form"):
        st.markdown("**Controle total do treino** (cada item tem o (i) com a explicação)")
        cols = st.columns(3)
        hp = {}
        spec = [("contexto", 2, 8, 1), ("dim_palavra", 16, 160, 8), ("dim_tema", 4, 32, 2), ("oculta", 32, 512, 16),
                ("epocas", 1, 80, 1), ("lote", 32, 1024, 32), ("paciencia", 1, 15, 1), ("min_contagem", 1, 5, 1),
                ("semente", 0, 9999, 1), ("max_posicoes", 20000, 1000000, 10000)]
        for i, (k, lo, hi, step) in enumerate(spec):
            hp[k] = cols[i % 3].number_input(k.replace("_", " ").capitalize(), lo, hi, int(sug.get(k, N.DEFAULTS[k])), step,
                                             key=f"{key}_{k}", help=N.HELP[k])
        fl = [("taxa", 1e-4, .05, "%.4f"), ("decaimento", .5, 1.0, "%.2f"), ("dropout", 0.0, .6, "%.2f"),
              ("l2", 0.0, 1e-2, "%.6f"), ("validacao", .05, .4, "%.2f")]
        cols2 = st.columns(3)
        for i, (k, lo, hi, fmt) in enumerate(fl):
            hp[k] = cols2[i % 3].number_input(k.replace("_", " ").capitalize(), float(lo), float(hi),
                                              float(sug.get(k, N.DEFAULTS[k])), format=fmt, key=f"{key}_{k}", help=N.HELP[k])
        go = st.form_submit_button("🧠 Treinar a rede (segundo plano)", type="primary")
    if go:
        if N.start_background(hp):
            st.success("Treino iniciado. Clique em 'Atualizar andamento' para acompanhar.")
            _time.sleep(.5)
            st.rerun()
        else:
            st.warning("Já existe um treino rodando.")
    if inf:
        cv = pd.DataFrame(inf.get("curva") or [])
        if not cv.empty:
            st.markdown("**Curva por época** — treino × validação (quando a validação para de cair, a rede começa a decorar)")
            st.line_chart(cv.set_index("epoca")[["ppl_treino", "ppl_validacao"]])
        h = pd.DataFrame(N.history())
        if not h.empty:
            with st.expander("🗂️ Histórico de treinos"):
                cols = [c for c in ("quando", "versao", "ppl_validacao", "ppl_kn_validacao", "melhor_que_kn", "vocabulario",
                                    "frases_treino", "segundos", "promovido") if c in h]
                st.dataframe(h[cols].iloc[::-1], hide_index=True, width="stretch")
    st.markdown("**Ver a rede escrevendo**")
    m = N.model()
    if m is None:
        st.caption("Ainda não há rede treinada neste PC — treine acima (leva segundos a poucos minutos).")
        return
    a, b, cc = st.columns([2, 1, 1])
    prompt = a.text_input("Comece a frase (opcional)", value="", key=f"{key}_prompt")
    topic = b.selectbox("Tema", N.TOPIC_LIST, key=f"{key}_topic")
    temp = cc.slider("Criatividade", .3, 1.5, .75, .05, key=f"{key}_temp",
                     help="Temperatura: baixa = frases seguras; alta = mais variadas (e mais erros).")
    if st.button("✍️ Gerar 3 frases", key=f"{key}_gen"):
        for i in range(3):
            st.markdown("- " + (N.generate_best(m, topic=topic, prompt=prompt, temperature=temp) or "_(sem frase boa nesta rodada)_"))
        st.caption("Cada frase: a rede gera 8 candidatas e fica com a que ela mesma acha mais natural (reranqueamento).")
