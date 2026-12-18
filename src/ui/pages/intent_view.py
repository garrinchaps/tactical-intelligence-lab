"""Rodada 27n/27o — "🧭 Entender a pergunta": a rede neural do Assistente com CONTROLE TOTAL (o jeito de criar uma IA
da matéria): dados → arquitetura → hiperparâmetros → treino → curvas → avaliação → próximo experimento → AG."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st


def _pct(v) -> str:
    return f"{100 * float(v):.1f}%" if v is not None else "—"


def render(key: str = "intent") -> None:
    from src.intelligence.lab_ai import intent as I
    from src.intelligence.lab_ai import intent_data as D
    from src.intelligence.lab_ai import intent_nn as NN

    st.markdown("#### 🧭 Entender a pergunta — a rede neural que descobre O QUE você quer saber")
    st.markdown(
        "**Em palavras simples:** antes de responder, o Assistente precisa saber o que você perguntou: \"como anular o "
        "Messi?\" é um pedido de **marcação**, \"quem ganhou nos pênaltis?\" é **resultado**, \"detalhe isso\" continua o "
        "assunto. Uma **rede neural feita por nós** (só NumPy, sem bibliotecas de IA) aprende isso com **milhares de "
        "perguntas de exemplo**. Os nomes do jogo (times, jogadores, técnicos) viram marcadores — ela aprende a "
        "**forma** da pergunta, não decora nomes. Aqui você controla tudo: arquitetura, taxa de aprendizado, épocas, "
        "lote, regularização, e vê as curvas como na aula.")
    champ = NN.champion_meta()
    nb = I.info() or {}
    hist = NN.history()
    data_n = len(I.dataset())
    c = st.columns(6)
    c[0].metric("Exemplos de treino", f"{data_n:,}".replace(",", "."),
                help="Perguntas geradas pela nossa gramática (com erros de digitação e sem acento) + 3/4 do seu banco de "
                     "perguntas + as que você ensinou.")
    c[1].metric("Intenções", len(I.INTENTS))
    c[2].metric("Modelo em uso", "Rede neural" if I.in_use() == "rede" else "Naive Bayes",
                help="Fica em uso quem vai melhor na VALIDAÇÃO (metade perguntas geradas separadas, metade banco das suas "
                     "perguntas). A prova real não entra na escolha — por isso ela continua sendo um teste honesto.")
    c[3].metric("Acerto na prova real", _pct((champ or {}).get("acerto_real") if I.in_use() == "rede"
                                             else nb.get("acerto_real")),
                help=f"{len(D.REAL_TEST)} perguntas reais separadas (das suas conversas). TESTE FINAL INTOCADO: nenhuma escolha "
                     "(promoção, algoritmo genético, rede × Naive Bayes) olha esse número. Cuidado: são poucas perguntas e "
                     "a gramática foi escrita conhecendo esse estilo — 100% aqui não quer dizer 100% em qualquer pergunta.")
    c[4].metric("Experimentos feitos", len(hist))
    # rodada 28t (TIL-018): o que cada número mede — o "97%" não é generalização
    st.info("**Como ler os acertos.** *Validação* = perguntas geradas pela mesma gramática do treino (mede se aprendeu "
            "a gramática, não o mundo). *Prova real* = só "
            f"{len(D.REAL_TEST)} perguntas, e a gramática foi escrita conhecendo esse estilo. *Banco* = suas perguntas fora "
            "do treino com rótulo aproximado — é o número mais perto de **generalização**. Para dizer quanto a IA acerta "
            "em perguntas novas, use o banco (top-1 e top-2), não os 95–97%.")
    _m = champ if I.in_use() == "rede" else nb
    c[5].metric("Validação do banco", f"{_pct((_m or {}).get('acerto_banco'))} · top-2 {_pct((_m or {}).get('acerto_banco_top2'))}",
                help="1 de cada 4 perguntas do seu banco (≈ 160), fora do treino, com rótulo APROXIMADO (dado pela seção do "
                     "documento + regras). 1º número: acertou o rótulo exato; top-2: o certo está entre as 2 leituras mais "
                     "prováveis — o cérebro testa as duas e o juiz fica com a que responde. Os erros são quase sempre temas "
                     "vizinhos (criação × construção). Entra na escolha do modelo como validação.")

    tabs = st.tabs(["🧪 Testar", "🏋️ Treinar (controle total)", "📈 Resultado do treino", "🧬 Algoritmo genético",
                    "🗂️ Histórico", "✍️ Ensinar perguntas", "📖 Como funciona"])
    # ------------------------------------------------------------------ testar
    with tabs[0]:
        q = st.text_input("Escreva como você perguntaria no Assistente", value="o que a frança deveria ter feito para "
                          "anular o messi?", key=f"{key}_q")
        names = NN._REAL_NAMES
        if q:
            masked = D.mask(q, names["teams"], names["players"], names["coaches"])
            y, p, probs = I.classify(q, names["teams"], names["players"], names["coaches"])
            st.markdown(f"**Entendi como:** {I.INTENTS.get(y, y)} — confiança **{100 * p:.0f}%**")
            st.caption(f"O que a rede lê (nomes viram marcadores): `{masked}`")
            top = sorted(probs.items(), key=lambda kv: -kv[1])[:5]
            st.bar_chart(pd.DataFrame({"intenção": [I.INTENTS[k][:40] for k, _ in top],
                                       "probabilidade": [v for _, v in top]}).set_index("intenção"))
            st.caption("Abaixo de 55% de confiança o Assistente não arrisca: usa o caminho antigo.")
    # ------------------------------------------------------------------ treinar
    with tabs[1]:
        sug = NN.suggest_next(hist)
        st.markdown("##### Sugestão da própria IA para o próximo experimento")
        for w in sug["porques"]:
            st.markdown(f"- {w}")
        if st.button("↺ Preencher com a sugestão", key=f"{key}_fill"):
            st.session_state[f"{key}_params"] = sug["params"]
            st.rerun()
        base = st.session_state.get(f"{key}_params") or sug["params"]
        H = NN.HELP
        with st.form(f"{key}_form"):
            st.markdown("**Arquitetura**")
            a, b, c2 = st.columns(3)
            camadas = a.text_input("Neurônios por camada oculta", ", ".join(str(x) for x in base["camadas"]), help=H["camadas"])
            ativ = b.selectbox("Ativação", ["relu", "tanh", "sigmoide"], ["relu", "tanh", "sigmoide"].index(base["ativacao"]),
                               help=H["ativacao"])
            init = c2.selectbox("Inicialização", ["he", "xavier"], 0 if base["inicializacao"] == "he" else 1,
                                help=H["inicializacao"])
            st.markdown("**Treino**")
            a, b, c2, d = st.columns(4)
            taxa = a.number_input("Taxa de aprendizado (η)", 0.0001, 1.0, float(base["taxa"]), format="%.4f",
                                  help=H["taxa"])
            decai = b.number_input("Decaimento da taxa", 0.0, 1.0, float(base["decaimento"]), 0.01, help=H["decaimento"])
            otim = c2.selectbox("Otimizador", ["adam", "momentum", "sgd"], ["adam", "momentum", "sgd"].index(base["otimizador"]),
                                help=H["otimizador"])
            lote = d.select_slider("Tamanho do lote", [8, 16, 32, 64, 128, 256, 512], int(base["lote"]), help=H["lote"])
            a, b, c2, d = st.columns(4)
            ep = a.number_input("Épocas (máximo)", 1, 500, int(base["epocas"]), help=H["epocas"])
            pac = b.number_input("Paciência (parada antecipada)", 1, 100, int(base["paciencia"]), help=H["paciencia"])
            val = c2.slider("Validação (%)", 5, 40, int(100 * float(base["validacao"])), help=H["validacao"])
            sem = d.number_input("Semente", 0, 9999, int(base["semente"]), help=H["semente"])
            st.markdown("**Regularização e dados**")
            a, b, c2, d = st.columns(4)
            l2 = a.number_input("L2 (λ)", 0.0, 1.0, float(base["l2"]), format="%.5f", help=H["l2"])
            drop = b.slider("Dropout", 0.0, 0.8, float(base["dropout"]), 0.05, help=H["dropout"])
            smooth = c2.slider("Suavização de rótulos", 0.0, 0.3, float(base["suavizacao"]), 0.01, help=H["suavizacao"])
            dim = d.select_slider("Dimensão da entrada", [512, 1024, 2048, 4096, 8192], int(base["dim"]), help=H["dim"])
            a, b = st.columns(2)
            pistas = a.selectbox("Pistas", ["palavras", "palavras+pares", "palavras+pares+letras"],
                                 ["palavras", "palavras+pares", "palavras+pares+letras"].index(base["pistas"]), help=H["pistas"])
            pesos = b.checkbox("Pesos por classe", bool(base["pesos_classe"]), help=H["pesos_classe"])
            go = st.form_submit_button("🏋️ Treinar esta rede", type="primary")
        if go:
            try:
                layers = [int(x) for x in camadas.replace(";", ",").split(",") if x.strip()]
            except ValueError:
                layers = []
                st.warning("Neurônios inválidos — usei sem camada oculta.")
            params = {"camadas": layers, "ativacao": ativ, "inicializacao": init, "taxa": taxa, "decaimento": decai,
                      "otimizador": otim, "lote": lote, "epocas": int(ep), "paciencia": int(pac), "validacao": val / 100,
                      "semente": int(sem), "l2": l2, "dropout": drop, "suavizacao": smooth, "dim": int(dim),
                      "pistas": pistas, "pesos_classe": pesos}
            st.session_state[f"{key}_params"] = params
            if not NN.start("treino", params=params):
                st.info("Já há um treino rodando — acompanhe abaixo.")
        _live(key)
    # ------------------------------------------------------------------ resultado
    with tabs[2]:
        stt = NN.status() or {}
        r = stt.get("resultado") if stt.get("tipo") == "treino" else None
        r = r or (hist[-1] if hist else None)
        if not r:
            st.info("Treine uma rede na aba ao lado para ver as curvas.")
        else:
            _result(r, I)
    # ------------------------------------------------------------------ AG
    with tabs[3]:
        st.markdown("**Algoritmo genético nos hiperparâmetros** — cada *indivíduo* é uma configuração de rede (camadas, "
                    "ativação, taxa, lote, dropout, L2, otimizador). A *aptidão* é 50% validação + 50% validação do banco "
                    "(top-2) — a prova real fica de fora para continuar sendo teste honesto. A cada "
                    "geração: os 2 melhores passam direto (**elitismo**), os pais são escolhidos por **torneio** de 3, os "
                    "filhos misturam os genes dos pais (**cruzamento uniforme**) e cada gene pode trocar ao acaso "
                    "(**mutação**). No fim, o campeão é treinado de verdade e entra se for melhor.")
        with st.form(f"{key}_ga"):
            a, b, c2, d = st.columns(4)
            pop = a.number_input("População", 4, 30, 8)
            gens = b.number_input("Gerações", 1, 20, 4)
            mut = c2.slider("Taxa de mutação", 0.0, 1.0, 0.25, 0.05,
                            help="Chance de cada gene (hiperparâmetro) do filho ser sorteado de novo. Alta = explora mais; "
                                 "baixa = refina o que já é bom.")
            epg = d.number_input("Épocas por indivíduo", 3, 60, 15)
            gseed = st.number_input("Semente do AG", 0, 9999, 7)
            run = st.form_submit_button("🧬 Rodar o algoritmo genético", type="primary")
        st.caption(f"Custo: {int(pop) * int(gens)} redes treinadas (cada uma leva poucos segundos aqui).")
        if run and not NN.start("genetico", population=int(pop), generations=int(gens), mutation=float(mut),
                                epochs=int(epg), seed=int(gseed)):
            st.info("Já há um treino rodando.")
        _live(key, ga=True)
    # ------------------------------------------------------------------ histórico
    with tabs[4]:
        if not hist:
            st.info("Nenhum experimento ainda.")
        else:
            rows = []
            for h in hist[::-1]:
                p = h.get("params", {})
                rows.append({"Nº": h.get("id"), "Quando": h.get("quando"),
                             "Camadas": ", ".join(str(x) for x in p.get("camadas", [])) or "nenhuma",
                             "Ativação": p.get("ativacao"), "η": p.get("taxa"), "Lote": p.get("lote"),
                             "Dropout": p.get("dropout"), "L2": p.get("l2"), "Otimizador": p.get("otimizador"),
                             "Épocas rodadas": h.get("epocas_rodadas"), "Acerto treino": _pct(h.get("acerto_treino")),
                             "Acerto validação": _pct(h.get("acerto_validacao")), "Acerto prova real": _pct(h.get("acerto_real")),
                             "Validação do banco": _pct(h.get("acerto_banco")),
                             "Resultado": "✅ entrou em uso" if h.get("promovida") else "mantida a anterior",
                             "Leitura": (h.get("diagnostico") or [""])[0]})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            st.caption("'Entrou em uso' = nota de escolha maior que a da campeã (50% validação + 50% banco top-2). A prova "
                       "real NÃO decide. 'Mantida a anterior' = a campeã antiga continua em uso — por isso pode aparecer "
                       "'promovida: não' e 'em uso: rede' ao mesmo tempo.")
            h = pd.DataFrame([{"Nº": x.get("id"), "validação": x.get("acerto_validacao"), "prova real": x.get("acerto_real")}
                              for x in hist]).set_index("Nº")
            st.line_chart(h)
    # ------------------------------------------------------------------ ensinar
    with tabs[5]:
        st.markdown("Escreva uma pergunta e diga o que ela pede. Use os nomes normalmente — na hora do treino o laboratório "
                    "não sabe quais são nomes, então prefira perguntas **sem** nomes próprios ou com o nome genérico (o time, o "
                    "jogador).")
        with st.form(f"{key}_teach", clear_on_submit=True):
            a, b = st.columns([3, 2])
            nq = a.text_input("Pergunta")
            ny = b.selectbox("O que ela pede", list(I.INTENTS), format_func=lambda k: I.INTENTS[k])
            if st.form_submit_button("➕ Adicionar exemplo") and nq.strip():
                I.add_example(nq, ny)
                st.success("Exemplo guardado. Treine de novo para a rede aprender.")
        mine = I.user_examples()
        if mine:
            st.dataframe(pd.DataFrame([{"Pergunta": q_, "Intenção": I.INTENTS.get(y_, y_)} for q_, y_ in mine[::-1]]),
                         hide_index=True, width="stretch")
        with st.expander(f"Exemplos gerados pela gramática (amostra de {data_n:,} no total)".replace(",", ".")):
            sample = D.generate()[::40][:120]
            st.dataframe(pd.DataFrame([{"Pergunta": q_, "Intenção": y_} for q_, y_ in sample]), hide_index=True,
                         width="stretch")
        with st.expander(f"Prova real ({len(D.REAL_TEST)} perguntas que NUNCA entram no treino)"):
            st.dataframe(pd.DataFrame([{"Pergunta": q_, "Intenção certa": y_} for q_, y_ in D.REAL_TEST]),
                         hide_index=True, width="stretch")
        if st.button("Treinar também o Naive Bayes (modelo de comparação)", key=f"{key}_nb"):
            with st.spinner("Treinando…"):
                r = I.train()
            st.success(f"Naive Bayes: validação {_pct(r['acerto_validacao'])} · prova real {_pct(r['acerto_real'])}.")
    # ------------------------------------------------------------------ teoria
    with tabs[6]:
        st.markdown(
            "1. **Dados:** a gramática de `intent_data.py` gera ~4.500 perguntas (ex.: `{como|de que forma} {anular|parar} "
            "o xjogadorx`), com 25% recebendo um erro de digitação. A prova real são perguntas escritas por você.\n"
            "2. **Entrada (x):** cada pergunta vira um vetor de tamanho *D* — cada palavra, par de palavras e pedaço de 4 "
            "letras cai numa posição pelo *hashing*; valor = log(1 + contagem), normalizado.\n"
            "3. **Forward:** h = ativação(x·W₁ + b₁) → … → ŷ = softmax(h·Wₙ + bₙ) — uma probabilidade por intenção.\n"
            "4. **Perda:** entropia cruzada L = −Σ y·log ŷ (+ λ·Σw² do L2), com pesos por classe e suavização de rótulos.\n"
            "5. **Backpropagation:** δ = ŷ − y na saída; volta camada a camada multiplicando por Wᵀ e pela derivada da "
            "ativação (ReLU: 1 se z > 0).\n"
            "6. **Atualização:** SGD w ← w − η·∇; Momentum v ← 0,9v − η∇; Adam com médias m e v corrigidas.\n"
            "7. **Parada antecipada:** guarda os pesos da época com menor perda de validação; para após *paciência* épocas "
            "sem melhora.\n"
            "8. **Promoção:** a rede nova só entra em uso se a nota de escolha (50% validação + 50% banco top-2) "
            "passar a da campeã — a prova real fica de fora para continuar sendo teste.\n"
            "9. **Sugestão do próximo treino:** lê o diagnóstico (subajuste, sobreajuste, instável, ainda melhorando, "
            "distante da realidade) e muda os hiperparâmetros na direção certa.\n"
            "10. **Algoritmo genético:** busca a melhor combinação de hiperparâmetros por seleção, cruzamento e mutação.")


@st.fragment(run_every=2)
def _live(key: str, ga: bool = False) -> None:
    from src.intelligence.lab_ai import intent_nn as NN

    stt = NN.status()
    if not stt or (stt.get("tipo") == "genetico") != ga:
        return
    a = stt.get("andamento") or {}
    if stt.get("estado") == "rodando":
        if ga:
            st.info(f"🧬 Geração {a.get('geracao', '?')}/{a.get('de', '?')} · indivíduo {a.get('individuo', '?')}/"
                    f"{a.get('populacao', '?')} · aptidão {a.get('aptidao', '—')} · {stt.get('segundos', 0):.0f} s")
        else:
            st.info(f"⏳ Época {a.get('epoca', '?')}/{a.get('de', '?')} · acerto validação "
                    f"{_pct(a.get('acerto_validacao'))} · perda {a.get('perda_validacao', '—')} · {stt.get('segundos', 0):.0f} s")
            cv = pd.DataFrame(stt.get("curva") or [])
            if not cv.empty:
                st.line_chart(cv.set_index("epoca")[["perda_treino", "perda_validacao"]])
    elif stt.get("estado") == "erro":
        st.error(f"O treino parou com erro: {stt.get('erro')}")
    elif stt.get("estado") == "pronto":
        r = stt.get("resultado") or {}
        if ga:
            g = pd.DataFrame(r.get("geracoes") or [])
            if not g.empty:
                st.markdown("**Evolução do AG** (aptidão do melhor e média da população por geração)")
                st.line_chart(g.set_index("geracao")[["melhor", "media"]])
                st.markdown("**Melhor configuração encontrada:** `" + json.dumps(r.get("melhor_params"), ensure_ascii=False)
                            + "`")
            fin = r.get("final") or {}
            st.success(f"Campeão do AG treinado: prova real {_pct(fin.get('acerto_real'))} · validação "
                       f"{_pct(fin.get('acerto_validacao'))} · " + ("✅ entrou em uso" if fin.get("promovida") else
                                                                    "não superou a rede em uso"))
        else:
            st.success(f"Treino concluído em {stt.get('segundos', 0):.0f} s · prova real {_pct(r.get('acerto_real'))} · "
                       f"validação {_pct(r.get('acerto_validacao'))} · " + ("✅ entrou em uso" if r.get("promovida") else
                                                                            "a rede em uso continua (era melhor)")
                       + " — veja a aba 📈 Resultado do treino.")


def _result(r, I) -> None:
    c = st.columns(5)
    c[0].metric("Acerto treino", _pct(r.get("acerto_treino")))
    c[1].metric("Acerto validação", _pct(r.get("acerto_validacao")))
    c[2].metric("Acerto prova real", _pct(r.get("acerto_real")))
    c[3].metric("Melhor época", f"{r.get('melhor_epoca')} de {r.get('epocas_rodadas')}",
                help=f"Validação do banco: {_pct(r.get('acerto_banco'))} (top-2 {_pct(r.get('acerto_banco_top2'))})")
    c[4].metric("Pesos da rede", f"{r.get('parametros_rede', 0):,}".replace(",", "."))
    st.markdown("**Leitura da curva (o que fazer a seguir):**")
    for d in r.get("diagnostico") or []:
        st.markdown(f"- {d}")
    cv = pd.DataFrame(r.get("curva") or [])
    if not cv.empty:
        a, b = st.columns(2)
        with a:
            st.markdown("**Perda** (treino × validação) — tem que cair e ficar perto")
            st.line_chart(cv.set_index("epoca")[["perda_treino", "perda_validacao"]])
        with b:
            st.markdown("**Acerto** (treino × validação) — tem que subir junto")
            st.line_chart(cv.set_index("epoca")[["acerto_treino", "acerto_validacao"]])
    per = r.get("por_intencao_real") or {}
    if per:
        st.markdown("**Acerto por intenção na prova real**")
        st.dataframe(pd.DataFrame([{"Intenção": I.INTENTS.get(k, k), "Acerto": f"{100 * v:.0f}%"} for k, v in
                                   sorted(per.items(), key=lambda kv: kv[1])]), hide_index=True, width="stretch")
    err = r.get("erros_real") or []
    if err:
        st.markdown(f"**Perguntas reais que ela errou ({len(err)})** — ensine perguntas parecidas na aba ✍️")
        st.dataframe(pd.DataFrame(err).assign(certo=lambda d: d["certo"].map(I.INTENTS),
                                              previsto=lambda d: d["previsto"].map(I.INTENTS))
                     .rename(columns={"pergunta": "Pergunta", "certo": "Certo", "previsto": "A IA disse"}),
                     hide_index=True, width="stretch")
    conf = r.get("confusao") or {}
    if conf:
        labs = sorted(set(conf) | {k for v in conf.values() for k in v})
        m = pd.DataFrame([[conf.get(a, {}).get(b, 0) for b in labs] for a in labs], index=labs, columns=labs)
        st.markdown("**Matriz de confusão (validação)** — linha = intenção certa, coluna = o que a rede disse")
        st.dataframe(m.style.background_gradient(cmap="Blues"), width="stretch")
