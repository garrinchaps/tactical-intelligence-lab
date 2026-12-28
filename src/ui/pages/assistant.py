"""
💬 Assistente — chat único do laboratório.

A pergunta pode trazer o jogo junto ("Na final da Copa de 2022, quem mais criou perigo?"): o localizador encontra a
partida no catálogo, abre e responde nela. Sem jogo citado, a resposta usa a partida aberta (faixa do topo).
Cada resposta passa pelo guard de números; o modelo de perigo campeão é usado quando a pergunta pede.
"""

from __future__ import annotations

import re
from typing import Optional, Any

import streamlit as st

from src.intelligence.dynamic_analyst import DynamicTacticalAnalyst
from src.ui.components import hero
from src.ui.context import chosen_levels

EXAMPLES = [
    "Na final da Copa de 2022 entre Argentina e França, quem fez os gols?",
    "Argentina x França 2022: qual tática a França deveria usar para evitar a derrota?",
    "Brasil x Inglaterra 1970: o que o Brasil fez para ganhar?",
    "Quem mais criou perigo nesta partida?",
    "Como anular o principal criador do adversário?",
    "Como foi a transição defensiva depois do minuto 60?",
    "Que lateral-direito o Cruzeiro deveria contratar?",
    "Três zagueiros para o Cruzeiro, até 24 anos, até 5 milhões de euros, melhores em duas características defensivas",
    "Raio-X do elenco do Corinthians: o que falta para a próxima janela?",
]


@st.cache_data(show_spinner=False, max_entries=4)
def _index(version: str, levels="EVENTS|BOXSCORE", only_real: bool = True):
    from src.intelligence.match_locator import build_index
    from src.ui.context import cached_catalog

    return build_index(cached_catalog() if isinstance(levels, str) else cached_catalog(include_score_only=not levels))


def _chat_text(value: Any) -> str:
    """Remove apenas marcação HTML de subscrito; o texto útil permanece legível."""
    return re.sub(r"</?sub\b[^>]*>", "", str(value or ""), flags=re.I)


def _hidden_toggle(label, value=False, key=None, **_kw):
    """Rodada 28f: opção de IA escondida — mantém o valor padrão sem mostrar o interruptor."""
    if key is not None:
        st.session_state.setdefault(key, value)
        return st.session_state[key]
    return value


@st.fragment
def _intent_box(i: int, brain: dict, question: str) -> None:
    """Rodada 27n: mostra como a IA entendeu a pergunta e deixa CORRIGIR (vira exemplo de treino do classificador)."""
    from src.intelligence.lab_ai import intent as INTENT
    from src.intelligence.lab_ai.scenarios import SCENARIO_LABELS

    y = brain.get("intent")
    labels = dict(INTENT.INTENTS)                       # rodada 27t: + todas as leituras de cenário (por nome legível)
    labels.update({"cenario:" + k: "🔎 " + v for k, v in SCENARIO_LABELS.items()})
    labels.update({"continuacao": "🧠 Continuação da conversa (memória)", "composta": "🧩 Pergunta com vários pedidos"})
    if str(y).startswith("tema:"):
        labels[y] = "🎯 Leitura direta do tema da pergunta"
    fid = brain.get("fidelidade")
    # r28i (ASSIST-COVERAGE-AND-INFERENCE-001): certeza sobre o TIPO de pergunta ≠ quanto a resposta cobre dela
    with st.expander(f"🧭 Entendi como: {labels.get(y, y)} · certeza sobre o tipo de pergunta "
                     f"{100 * float(brain.get('confianca') or 0):.0f}%"
                     + (f" · a resposta cobre ~{100 * float(fid):.0f}% do que foi pedido" if fid is not None else ""),
                     expanded=False):
        flag = f"_as_intent_fixed_{i}"
        if st.session_state.get(flag):
            st.success("Obrigado! A pergunta virou exemplo de treino — treine em Bastidores › 🎓 Treinar a IA › Entender a pergunta.")
            return
        # rodada 27r: todas as leituras possíveis, da mais provável para a menos provável; a IA responde na hora com a
        # escolhida — e você pode dizer com suas palavras o que queria saber
        probs = brain.get("probs") or {}
        alts = ["cenario:" + a.replace("cenario:", "") if not str(a).startswith("cenario:") else a
                for a in (brain.get("alternativas") or [])]
        opts = list(dict.fromkeys([y] + alts + sorted(INTENT.INTENTS, key=lambda k: (-(probs.get(k) or 0), INTENT.INTENTS[k]))
                                  + sorted(k for k in labels if k.startswith("cenario:"))))
        opts = [k for k in opts if k in labels]
        new = st.selectbox("Era outra coisa? Escolha o que você quis perguntar (leituras do cérebro + 🔎 leituras de cenário)",
                           opts, index=opts.index(y) if y in opts else 0,
                           format_func=lambda k: labels[k] + (f"  ({100 * probs[k]:.0f}%)" if probs.get(k) else ""),
                           key=f"as_intent_sel_{i}")
        free = st.text_input("…ou diga com suas palavras o que queria saber", key=f"as_intent_txt_{i}",
                             placeholder="ex.: queria saber por onde o gol saiu e quem falhou na marcação")
        b1, b2 = st.columns(2)
        ans = None
        if b1.button("Responder com essa leitura", key=f"as_intent_ans_{i}"):
            try:
                from src.intelligence.lab_ai import brain as BRAIN
                from src.ui.names import pt as _ptb

                mid = (st.session_state.get("brain_mem") or {}).get("match_id")
                ans = BRAIN.respond_cached(free or question, mid, force_intent=None if free else new, pt=_ptb)
            except Exception:
                ans = None
            if ans:
                # TIL-AI-091: esta resposta também vai para a tela — passa pelo mesmo verificador final
                from src.guard.final_check import CAPTIONS as _GCAP, finalize, game_evidence

                g_mem = next((v for k, v in reversed(list(BRAIN._GAMES.items())) if k[0] == mid), None)
                try:
                    from src.intelligence.lab_ai.clean import clean as _cl

                    from src.data_hub.xg import label as _xg_label

                    shown = _xg_label(_chat_text(_cl(ans["markdown"], free or question)), getattr(g_mem, "meta", None))
                except Exception:                       # noqa: BLE001
                    shown = _chat_text(ans["markdown"])
                chk = finalize({"report_markdown": shown}, game_evidence(g_mem) if g_mem is not None else None,
                               engine_text=True)
                st.markdown(chk["report_markdown"])
                if chk["guard_status"] in _GCAP:
                    st.caption(_GCAP[chk["guard_status"]])
                st.caption(f"🧭 Respondido como: {labels.get(ans['intent'], ans['intent'])}")
            else:
                st.caption("Não consegui responder essa leitura com os números deste jogo.")
        if b2.button("Ensinar a IA", key=f"as_intent_btn_{i}"):
            if new in INTENT.INTENTS:                     # leitura de cenário não é classe do classificador
                INTENT.add_example(question, new)
            st.session_state[flag] = True
            st.rerun(scope="fragment")


@st.fragment
def _feedback_box(learning_id: str, kind: str, question: str) -> None:
    """Rodada 21: o 👍/👎 refaz só este pedaço (antes recarregava a conversa inteira)."""
    from src.intelligence.learning_hub import record_feedback

    flag = f"_as_voted_{learning_id}"
    if st.session_state.get(flag):
        return
    vote = st.feedback("thumbs", key=f"as_feedback_{learning_id}")
    if vote is not None:
        record_feedback(learning_id, vote)
        st.session_state[flag] = True
        try:                                           # rodada 13: o mesmo voto treina o cérebro único do laboratório
            from src.intelligence import lab_brain as LB

            LB.feedback("assistente", kind, bool(vote), {"pergunta": question})
        except Exception:
            pass
        st.rerun(scope="fragment")


def _answer(question: str, current_context, use_llm: bool):
    from src.intelligence.match_locator import locate
    from src.ui.context import analyzable_only, cached_catalog, get_service

    loc = None
    try:
        from src.ui.context import only_real

        loc = locate(question, cached_catalog(), _index(get_service().db.stable_version(), "|".join(chosen_levels()), only_real()))
    except Exception:
        loc = None
    previous = int(st.session_state.get("match_id") or 0)
    # rodada 27e: o chat fica TRAVADO no jogo aberto; só troca quando a pergunta identifica outro jogo de forma explícita
    from src.intelligence.match_locator import should_switch

    current = None
    if previous:
        try:
            cat = cached_catalog()
            row = cat[cat["match_id"] == previous]
            current = row.iloc[0].to_dict() if not row.empty else {"match_id": previous}
        except Exception:
            current = {"match_id": previous}
    switched = should_switch(question, loc, current, locked=bool(st.session_state.get("as_lock_match", True)))
    if loc is not None and not switched and previous and loc.match_id != previous:
        loc = None                                       # citou times/minuto, mas continua no mesmo jogo
    if switched:
        from src.ui.context import load_bundle

        opened = None
        import time as _time

        t0 = _time.time()
        others = [int(x) for x in loc.candidates["match_id"].tolist() if int(x) != loc.match_id][:2]
        for mid in [loc.match_id] + others:              # no máx. 3 tentativas e ~40 s no total
            if _time.time() - t0 > 40:
                break
            try:                                         # outra fonte do mesmo jogo, se a primeira não abrir
                load_bundle(int(mid))
                opened = int(mid)
                break
            except Exception:
                continue
        if opened is None:
            loc.label += " — não foi possível abrir agora (sem internet?); respondendo na partida aberta"
            switched = False
        else:
            loc.match_id = opened
            st.session_state["match_id"] = opened
            st.session_state["team_focus"] = None
    ctx = current_context()
    if ctx is None:
        return None, loc, switched
    meta = {**(ctx.bundle.meta or {}), "match_id": ctx.match_id, "data_level": ctx.bundle.level, "data_source": ctx.bundle.source}
    hist = [h for h in st.session_state.get("chat_history", []) if h.get("match_id") == ctx.match_id]
    res = DynamicTacticalAnalyst().answer(question, ctx.target_team, meta, df_events=ctx.df, df_chains=ctx.chains,
                                          boxscore=ctx.bundle.boxscore, prefer_llm=use_llm, history=hist)
    from src.guard.present import present

    present(res)                                        # confere os números; trechos sem origem saem do texto
    # TIL-AI-091: a partir daqui qualquer motor pode trocar o texto; a conferência que vale é a do texto FINAL
    # (src/guard/final_check.finalize, último passo antes da tela). Guarda quem escreveu o texto conferido acima.
    engine_presented = res.get("engine_used")
    from src.intelligence import player_line as PL

    intro_teams = [meta.get("home_team_name") or "", meta.get("away_team_name") or ""]
    match_only = PL.is_match_intro(question, intro_teams)
    if match_only:
        # A frase só seleciona o contexto. Não antecipa estatísticas, gols ou sugestões.
        res["report_markdown"] = PL.match_intro({}, meta, [])
        res["engine_used"] = "confirmação da partida"
    brained = None
    if not match_only and st.session_state.get("lab_ai_on", True):         # rodada 27n: o cérebro entende a intenção primeiro
        try:
            from src.intelligence.lab_ai import brain as BRAIN
            from src.ui.names import pt as _ptb

            mem = st.session_state.get("brain_mem") or {}
            mem = mem if mem.get("match_id") == ctx.match_id else {}
            brained = BRAIN.respond(question, meta, ctx.df, ctx.bundle.boxscore, ctx.target_team, db=get_service().db,
                                    pt=_ptb, memory=mem)
        except Exception as exc:
            brained = None
            res["lab_ai_error"] = f"{type(exc).__name__}: {exc}"
        if brained is not None:
            res["report_markdown"] = brained["markdown"]
            res["engine_used"] = f"IA DO LABORATÓRIO (cérebro: {brained['intent']})"
            res["lab_ai"] = {"direct": brained["intent"], "n_facts": 0}
            res["brain"] = {k: brained.get(k) for k in ("intent", "confianca", "probs", "team", "fidelidade", "alternativas")}
            st.session_state["brain_mem"] = {"intent": brained["intent"] if brained["intent"] != "veredito"
                                             else (mem.get("intent") or "veredito"),
                                             "team": brained["team"], "match_id": ctx.match_id,
                                             # rodada 27v: protagonista e número da resposta → "como isso influenciou…?"
                                             "foco_jogador": brained.get("foco_jogador"), "estat": brained.get("estat")}
    if not match_only and brained is None and st.session_state.get("lab_ai_on", True):  # rodada 11: a NOSSA IA responde direto ou não acrescenta nada
        try:
            from src.intelligence.lab_ai import direct as DIRECT
            from src.intelligence.lab_ai import engine as LAB
            from src.ui.names import pt as _pt

            from src.intelligence.lab_ai import reasoning as REASON

            engine = str(res.get("engine_used", ""))
            off_topic = engine.startswith("LOCAL_SCOPE_GUARD")       # o motor normal é LOCAL_SCOPED_ENGINE
            ask = (res.get("scope") or {}).get("ask")
            generic = (not ask) or ask in ("overview", "panorama")

            # rodada 12: a NOSSA IA decide primeiro (roteador de intenções). O analista clássico só fica com o que ele faz
            # melhor (presença, autores dos gols, linha do tempo) ou quando a nossa IA não reconhece a pergunta.
            from src.intelligence.lab_ai import router as ROUTER

            keep_classic = ask in ("presence", "goals", "lineup_role", "errors", "unavailable", "result", "profile")
            # rodada 27e: perguntas de INTERPRETAÇÃO (posse × controle, qualidade das finalizações, faltas, merecimento,
            # correlação × causa…) vão primeiro para o raciocínio que cruza os números do jogo
            reasoned = None
            _topics = REASON.detect(question)
            if ask not in ("presence", "goals", "lineup_role", "unavailable", "profile") or \
                    {"historia", "conselho"} & set(_topics):    # rodada 27i: "por que virou" não é lista de gols
                reasoned = REASON.answer(question, meta, ctx.df, ctx.bundle.boxscore, ctx.target_team,
                                         db=get_service().db, pt=_pt)
            if reasoned is not None:
                res["report_markdown"] = reasoned["markdown"]
                res["engine_used"] = f"IA DO LABORATÓRIO ({reasoned['intent']})"
                res["lab_ai"] = {"direct": reasoned["intent"], "n_facts": 0}
                off_topic, keep_classic = True, True      # já respondido: o roteador não substitui
            routed = None if (off_topic or keep_classic) else ROUTER.route(question, meta, ctx.df, ctx.bundle.boxscore,
                                                                            ctx.target_team, get_service().db, pt=_pt)
            if routed is not None:
                res["report_markdown"] = routed["markdown"]
                res["engine_used"] = f"IA DO LABORATÓRIO ({routed['intent']})"
                res["lab_ai"] = {"direct": routed["intent"], "n_facts": 0}
            elif off_topic or keep_classic:
                pass
            else:
                who = LAB.asked_player(question, ctx.df)
                if who:
                    lab = LAB.answer(question, meta, ctx.df, ctx.bundle.boxscore, ctx.target_team,
                                     db=get_service().db, interaction_id=res.get("interaction_id"))
                    res["report_markdown"] = lab["markdown"]
                    res["engine_used"] = lab["engine"]
                    res["lab_ai"] = {k: lab[k] for k in ("facts", "templates", "version", "n_facts")}
                # sem número reconhecido, sem jogador e sem plano: fica a resposta do analista, sem bloco extra
        except Exception as exc:
            res["lab_ai_error"] = f"{type(exc).__name__}: {exc}"
            try:                                          # registro para diagnóstico (sem dados pessoais)
                import traceback
                from pathlib import Path

                Path("data/learning").mkdir(parents=True, exist_ok=True)
                with open("data/learning/lab_ai_erros.log", "a", encoding="utf-8") as fh:
                    fh.write(traceback.format_exc()[-2000:] + "\n")
            except Exception:
                pass
    # rodada 27t: o JUIZ confere se a resposta final cobre o que foi perguntado; se cobre mal, o cérebro tenta de novo
    # sem limite de confiança (várias leituras) e fica a mais fiel
    if not match_only and st.session_state.get("lab_ai_on", True):
        try:
            from src.intelligence.lab_ai import answer_judge as J
            from src.intelligence.lab_ai import brain as BRAIN
            from src.ui.names import pt as _ptj

            fid0 = J.score(question, res.get("report_markdown") or "")
            res["fidelidade"] = round(fid0, 2)
            if fid0 < .5 and brained is None:
                alt = BRAIN.respond(question, meta, ctx.df, ctx.bundle.boxscore, ctx.target_team, db=get_service().db,
                                    pt=_ptj, min_conf=0.0)
                if alt is not None and (alt.get("fidelidade") or 0) > fid0 + .15:
                    res["report_markdown"] = alt["markdown"]
                    res["engine_used"] = f"IA DO LABORATÓRIO (cérebro, 2ª leitura: {alt['intent']})"
                    res["brain"] = {k: alt.get(k) for k in ("intent", "confianca", "probs", "team", "fidelidade", "alternativas")}
                    res["fidelidade"] = alt.get("fidelidade")
            prev = [h.get("a") or "" for h in hist[-6:]]
            res["report_markdown"] = J.dedupe(res.get("report_markdown") or "", prev)   # sem blocos repetidos
        except Exception as exc:                           # noqa: BLE001
            res["lab_ai_error"] = f"{type(exc).__name__}: {exc}"
    # TIL-AI-091: nenhum motor se dá selo sozinho — o estado da conferência sai de finalize(), no fim.
    # Tags HTML de subscrito não fazem parte do texto conversacional do assistente.
    res["report_markdown"] = _chat_text(res.get("report_markdown"))
    # rodada 27m: redação escolhida pelo NOSSO modelo de linguagem (mesmos números; varia cabeçalhos/conectores)
    if "IA DO LABORATÓRIO" in str(res.get("engine_used", "")) and st.session_state.get("lab_voice_on", True):
        try:
            from src.intelligence.lab_ai import voice as VOICE

            v = VOICE.realize(res["report_markdown"])
            import re as _re

            from src.guard.final_check import same_claims

            # a redação nova só entra com os MESMOS números E cada número ligado à MESMA métrica (TIL-AI-091:
            # trocar "18 passes" por "18 finalizações" mantém os algarismos, mas muda o fato)
            if sorted(_re.findall(r"\d+(?:[.,]\d+)?", v["texto"])) == sorted(_re.findall(r"\d+(?:[.,]\d+)?",
                                                                                         res["report_markdown"])) \
                    and same_claims(res["report_markdown"], v["texto"]):
                res["report_markdown"] = v["texto"]
            res["voz"] = {"trocas": v["trocas"], "nota_original": v["nota_original"], "nota_escolhida": v["nota_escolhida"]}
        except Exception:
            pass
    try:                                                 # rodada 27v: só a resposta (sem rodapés técnicos)
        from src.intelligence.lab_ai.clean import clean as _clean

        from src.data_hub.xg import label as _xg_label

        res["report_markdown"] = _xg_label(_clean(res.get("report_markdown") or "", question), meta if ctx is not None else None)
        if brained is None and ctx is not None:          # memória também quando outro motor respondeu
            roster = ((res.get("evidence") or {}).get("metadata") or {}).get("match_player_roster") or []
            head = (res["report_markdown"] or "").split("\n\n")[0]
            foco = next((b for b in re.findall(r"\*\*([^*]+)\*\*", head) if b in roster), None)
            m0 = st.session_state.get("brain_mem") or {}
            if foco and m0.get("match_id") == ctx.match_id:
                m0.update(foco_jogador=foco)
                st.session_state["brain_mem"] = m0
    except Exception:
        pass
    _finalize_answer(res, meta, ctx, engine_presented)   # TIL-AI-091: ÚLTIMO passo que mexe no texto exibido
    try:                                                 # rodada 27p: comentário livre da IA generativa NEURAL
        from src.intelligence.lab_ai import neural_lm as NLM

        res["comentario_gerado"] = NLM.free_comment(res.get("report_markdown") or "")
    except Exception:
        res["comentario_gerado"] = None
    return res, loc, switched


def _finalize_answer(res, meta, ctx, engine_presented) -> None:
    """Confere o texto exatamente como vai para a tela. Se um motor do laboratório trocou o texto do analista, a
    evidência inclui os dados do jogo que esse motor leu (mesmo objeto `Game` do cérebro)."""
    from src.guard.final_check import finalize, game_evidence

    engine_text = res.get("engine_used") != engine_presented
    extra = None
    if engine_text:
        try:
            from src.intelligence.lab_ai import brain as BRAIN
            from src.ui.context import get_service
            from src.ui.names import pt as _ptf

            extra = game_evidence(BRAIN._game_memo(meta, ctx.df, ctx.bundle.boxscore, get_service().db, _ptf))
        except Exception as exc:                          # noqa: BLE001 — sem os dados do jogo, confere só o que há
            res["guard_extra_erro"] = f"{type(exc).__name__}: {exc}"[:200]
    res["report_markdown"] = _chat_text(res.get("report_markdown"))   # a mesma limpeza da tela, ANTES de conferir
    finalize(res, extra, engine_text=engine_text,
             reason=f"texto final de {res.get('engine_used') or 'analista'}" if engine_text else "")


def _mentioned(res) -> dict:
    """Jogadores e times citados na resposta → botões que abrem as páginas deles (v36)."""
    ev = res.get("evidence") or {}
    meta = ev.get("metadata") or {}
    text = res.get("report_markdown") or ""
    roster = meta.get("match_player_roster") or []
    players = [p for p in roster if isinstance(p, str) and p and p in text][:6]
    teams = [t for t in (meta.get("target_team"), meta.get("opponent_team")) if isinstance(t, str) and t and t in text]
    return {"chips_p": players, "chips_t": teams}


WELCOME = [
    ("🎯", "Cite o jogo na pergunta", "“Flamengo x Palmeiras 2025: quem finalizou mais?” — o jogo é localizado sozinho."),
    ("📊", "Só números conferidos", "Cada número é checado contra os dados do jogo; frase com número sem origem é cortada."),
    ("🧠", "Leitura tática", "Escolhe os números que importam para a pergunta e escreve a análise em linguagem de futebol."),
    ("🧾", "Etapas de conferência", "Pedidos de contratação passam por 8 etapas de regras fixas, uma depois da outra "
                                   "(elenco, mercado, scout, tático, desempenho, fiscalizador, auditor e coordenador) — "
                                   "dá para ver o que cada uma conferiu, quanto tempo levou e quem ela barrou."),
]


@st.cache_data(show_spinner=False, max_entries=2)
def _level_counts(version: str):
    from src.ui.context import get_service

    return get_service().db.level_counts()


def _db_status() -> None:
    """Faixa com o tamanho real da base (cacheada pelo catálogo)."""
    try:
        from src.ui.context import get_service

        lv = _level_counts(get_service().db.stable_version())
        ev, bx = int(lv.get("EVENTS", 0)), int(lv.get("BOXSCORE", 0))
    except Exception:
        return
    fmt = lambda n: f"{n / 1000:.0f} mil" if n >= 10_000 else f"{n:,}".replace(",", ".")
    kpis = [(fmt(ev + bx), "jogos analisáveis"), (fmt(ev), "com todos os lances e coordenadas"),
            (fmt(bx), "com estatísticas da partida"), ("3 h", "atualização automática")]
    cells = "".join(f'<div style="flex:1;min-width:140px"><div style="font-family:Space Grotesk,sans-serif;font-size:1.5rem;'
                    f'font-weight:700;color:#22D3EE">{v}</div><div style="color:#94A3B8;font-size:.8rem">{l}</div></div>'
                    for v, l in kpis)
    st.markdown(f'<div class="fm-card fm-card-blue" style="display:flex;gap:1rem;flex-wrap:wrap">{cells}</div>',
                unsafe_allow_html=True)


def _known_clubs() -> list:
    try:
        from src.intelligence.agents.provider import AppProvider

        return AppProvider().clubs()
    except Exception:                                     # noqa: BLE001
        return []


def _formation_followup(question: str, club: str, formation: str, history: list) -> bool:
    """Rodada 34: "e se eu mudar para 4-2-3-1?" — raio-X do mesmo elenco no desenho atual × no novo."""
    from src.intelligence.agents.provider import AppProvider
    from src.intelligence.agents.team import formation_answer

    with st.spinner(f"Refazendo o raio-X do {club} no {formation}..."):
        res = formation_answer(club, formation, AppProvider())
    history.append({"q": question, "a": res["texto"], "match_id": int(st.session_state.get("match_id") or 0),
                    "engine": "agentes:formacao"})
    return True


def _refined_answer(question: str, pedido: dict, history: list) -> bool:
    """Rodada 34: o mesmo pedido com o filtro trocado (clube e demais filtros mantidos), dito na 1ª linha."""
    from src.intelligence.agents.provider import AppProvider
    from src.intelligence.agents.team import Coordenador, refine_note

    with st.spinner("Refazendo o pedido anterior com o novo filtro..."):
        res = Coordenador().run(question, AppProvider(), pedido=pedido)
    if not res["pedido"].get("clube"):
        return False
    st.session_state["agents_last"] = {k: v for k, v in res.items() if k != "board"}
    history.append({"q": question, "a": refine_note(pedido) + res["texto"],
                    "match_id": int(st.session_state.get("match_id") or 0), "engine": "agentes:refinado",
                    "agents": {"trace": res.get("trace"), "impressao": res.get("impressao")}})
    return True


def _agents_answer(question: str, followup: Optional[str], history: list) -> bool:
    """Rodada 30: pedidos de mercado/elenco e os seguimentos ("por que recomendou?", "mais barato?") são respondidos
    pelas etapas de conferência (src/intelligence/agents) com os dados do Scout. Devolve False se não entendeu o clube."""
    from src.intelligence.agents.provider import AppProvider
    from src.intelligence.agents.team import Coordenador, followup as _follow

    last = st.session_state.get("agents_last")
    if followup == "reverso":
        from src.intelligence.agents.team import reverse_answer

        txt = reverse_answer(question)
        if txt:
            history.append({"q": question, "a": txt, "match_id": int(st.session_state.get("match_id") or 0),
                            "engine": "agentes:scout_reverso"})
            return True
        return False
    if followup and last:
        txt = _follow(followup, question, last)
        if txt:
            history.append({"q": question, "a": txt, "match_id": int(st.session_state.get("match_id") or 0),
                            "engine": "agentes:seguimento"})
            return True
    with st.spinner("Conferindo o pedido em etapas (elenco → mercado → scout → tático → desempenho → "
                    "fiscalizador → auditor)..."):
        res = Coordenador().run(question, AppProvider())
    if not res["pedido"].get("clube"):
        return False
    st.session_state["agents_last"] = {k: v for k, v in res.items() if k != "board"}
    history.append({"q": question, "a": res["texto"], "match_id": int(st.session_state.get("match_id") or 0),
                    "engine": "agentes", "agents": {"trace": res.get("trace"), "impressao": res.get("impressao")}})
    return True


def render(current_context, match_bar) -> None:
    hero("Assistente tático", "Pergunte qualquer coisa sobre futebol",
         "Cite o jogo na própria pergunta (times e ano) ou abra o jogo pelo 🔎 Buscar. Cada número da resposta é "
         "conferido contra os dados antes de aparecer.")
    match_bar()
    analyst = DynamicTacticalAnalyst()
    def _go_train():
        st.session_state["bastidores_view2"] = "🎓 Treinar a IA"
        st.session_state["bastidores_train_part"] = "💬 Respostas (guiado)"
        from src.ui import nav as _nav

        _nav.open_view("treino")

    from src.ui.ai_visibility import show_ai          # rodada 28f: partes de IA só com TIL_MOSTRAR_IA=1

    _ai = show_ai()
    if _ai and st.button("🎓 Ajudar a treinar a IA (avaliar respostas, dizer o que faltou)", key="as_go_train"):
        _go_train()
    with st.expander("Opções do assistente"):
        (st.toggle if _ai else _hidden_toggle)("🧠 IA do laboratório (nossa, aprende com o seu 👍/👎)", value=True, key="lab_ai_on",
                  help="Escolhe os números que importam para a pergunta com uma rede treinada pelas suas avaliações e "
                       "escreve a análise. Desligada, responde só o analista clássico.")
        st.toggle("🔒 Manter o jogo da conversa (só troca se eu citar outro jogo com “x”, placar ou ano)", value=True,
                  key="as_lock_match", help="Evita que uma pergunta como “no último minuto o Atlético…” leve para outro "
                                            "jogo do Atlético. Para trocar: cite os dois times com x/contra e o ano, "
                                            "diga “trocar de jogo”, ou use o botão abaixo.")
        if _ai:
            st.toggle("✍️ Mostrar o texto livre da IA generativa (não conferido)", value=False, key="as_show_generated")
            use_llm = st.toggle("Redigir com Gemini (precisa de GEMINI_API_KEY no .env)", value=False)
        else:
            st.session_state["as_show_generated"] = False
            use_llm = False
        if st.button("Limpar conversa"):
            st.session_state["chat_history"] = []
        if st.button("🔄 Trocar de jogo (limpa a conversa e solta o jogo)"):
            st.session_state["chat_history"] = []
            st.session_state["match_id"] = None
            st.rerun()
    history = st.session_state.setdefault("chat_history", [])
    from src.intelligence.learning_hub import feedback_ids, record_feedback

    reviewed = feedback_ids()
    clicked = None
    if not history:
        w = st.columns(len(WELCOME))
        for col, (ic, t, d) in zip(w, WELCOME):
            col.markdown(f'<div class="til-card fm-card"><div class="h">{ic} {t}</div><div style="color:#94A3B8;font-size:.88rem">{d}</div></div>',
                         unsafe_allow_html=True)
        st.markdown("##### Experimente")
        cols = st.columns(3)
        for i, e in enumerate(EXAMPLES):
            if cols[i % 3].button(e, key=f"as_ex_{i}", width="stretch"):
                clicked = e
    st.markdown("""<style>
    [data-testid="stChatMessage"]{background:#0F1626;border:1px solid #1E2A44;border-radius:14px;padding:.6rem .9rem;
      margin-bottom:.6rem}
    [data-testid="stChatMessage"] li{margin-bottom:.25rem;line-height:1.5}
    [data-testid="stChatMessage"] p{line-height:1.6}
    [data-testid="stChatMessage"] strong{color:#E2E8F0}
    </style>""", unsafe_allow_html=True)
    for hi, h in enumerate(history):
        if not isinstance(h, dict):
            continue
        with st.chat_message("user", avatar="🧑‍💼"):
            st.markdown(h.get("q") or h.get("question") or "")
        with st.chat_message("assistant", avatar="⚽"):
            st.markdown(_chat_text(h.get("a")))
            gs = h.get("guard")
            from src.guard.final_check import CAPTIONS as _GCAP

            if gs in _GCAP:                             # o selo só aparece quando é preciso desconfiar (TIL-AI-092)
                st.caption(_GCAP[gs])
            if h.get("gerado") and st.session_state.get("as_show_generated", False):
                with st.expander("✍️ Texto livre escrito pela IA generativa (rede neural do laboratório)"):
                    st.markdown(h["gerado"])
                    st.caption("Escrito palavra por palavra pela nossa rede, sobre os temas desta resposta. Ela não gera "
                               "números nem nomes e NÃO é análise conferida: os fatos são os da resposta acima.")
            if h.get("agents"):
                from src.ui.pages.squad_xray_view import trace_view

                trace_view(h["agents"])
            learning_id = h.get("learning_id")
            if h.get("brain") and _ai:
                _intent_box(hi, h["brain"], str(h.get("q") or h.get("question") or ""))
            if learning_id and learning_id not in reviewed:
                _feedback_box(learning_id, str(h.get("engine") or h.get("intent") or "resposta")[:60],
                              str(h.get("question") or h.get("q") or "")[:200])
    question = st.chat_input("Pergunte sobre um jogo, um jogador ou uma tática — ex.: “Real Madrid x Barcelona 2018: "
                             "quem mais criou perigo?”") or clicked or st.session_state.pop("_ask_from_trainer", None)
    if not question:
        return
    try:                                                 # rodada 30: contratação/elenco → etapas de conferência
        from src.intelligence.agents import query as _AQ

        _last = st.session_state.get("agents_last") or {}
        _form = _AQ.formation_of(question) if _last and (_last.get("pedido") or {}).get("clube") else None
        if _form and not _AQ.find_club(question, [c for c in _known_clubs() if c != _last["pedido"]["clube"]]):
            if _formation_followup(question, _last["pedido"]["clube"], _form, history):   # rodada 34
                st.rerun()
                return
        _ref = _AQ.refine(question, _last.get("pedido"), _known_clubs()) if _last else None
        if _ref:                                            # rodada 34: "e para a lateral esquerda?" mantém o clube
            if _refined_answer(question, _ref, history):
                st.rerun()
                return
        _fk = _AQ.followup_kind(question) if st.session_state.get("agents_last") else None
        if not _fk and _AQ.is_reverse(question) and _AQ.named_player(question):
            _fk = "reverso"                                 # rodada 31: "onde o X encaixaria?"
        if _fk or _AQ.is_recruitment(question):
            if _agents_answer(question, _fk, history):
                st.rerun()
                return
    except Exception as exc:  # noqa: BLE001 — se a equipe falhar, segue o assistente de jogo
        st.caption(f"Etapas de conferência indisponíveis agora ({type(exc).__name__}); respondendo pelo assistente de jogo.")
    with st.spinner("Encontrando o jogo, recortando os dados e redigindo..."):
        try:
            res, loc, switched = _answer(question, current_context, use_llm)
        except Exception as exc:
            res, loc, switched = None, None, False
            st.error(f"Não consegui responder: {exc}")
    if res is None:
        if not st.session_state.get("match_id"):
            st.info("Não identifiquei o jogo na pergunta. Cite os dois times (e o ano), por exemplo: "
                    "“Flamengo x Palmeiras 2025: quem mais criou perigo?”, ou abra o jogo pelo 🔎 Buscar.")
        return
    try:                                                 # rodada 20: guarda a resposta para o treino guiado
        from src.intelligence.learning_hub import record_answer

        record_answer(res.get("interaction_id"), question, res.get("report_markdown"), loc.label if loc else "",
                      str(res.get("engine_used") or ""), (res.get("scope") or {}).get("ask"))
    except Exception:
        pass
    history.append({"q": question, "a": res["report_markdown"],
                    "match_id": int(st.session_state.get("match_id") or 0),
                    "learning_id": res.get("interaction_id"), "engine": res.get("engine_used"),
                    "intent": (res.get("scope") or {}).get("ask"), "brain": res.get("brain"),
                    "guard": res.get("guard_status"), "guard_sha": res.get("report_final_sha"),
                    "guard_motivo": res.get("guard_motivo"), "gerado": res.get("comentario_gerado")})
    st.rerun()
