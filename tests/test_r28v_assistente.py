"""Rodada 28v — integridade da resposta do Assistente (Mesa §20.3: TIL-AI-091, TIL-AI-092, TIL-GUARD-093, TIL-AI-094).

O verificador tem de conferir o texto FINAL (o mesmo que a tela mostra), não a versão do analista que os motores do
laboratório depois trocam; falha do verificador não pode deixar número sem conferência na tela; família de métrica
vale também para %, xG/xT/xA/xGOT, nota × probabilidade e por 90; a API não diz "0 fatos lidos" quando não sabe.
"""
import inspect
import re

import pytest

from src.guard import final_check as FC
from src.guard.present import present
from src.reports.report_builder import NumericHallucinationGuard as G

EV = {"T": {"Inter": {"passes": 18, "total_shots": 9, "corners": 5},
            "Bragantino": {"passes": 300, "total_shots": 4, "corners": 2}},
      "score": [1, 0]}


def _cls(text, ev):
    return [(i["numero"], i["classe"]) for i in G.classify_numbers(text, ev)]


# ================================================================================================ TIL-AI-091
def test_engine_text_with_number_of_another_metric_is_degraded():
    # o analista escreveu certo e foi conferido; o cérebro trocou o texto por um número de OUTRA métrica
    res = present({"report_markdown": "O Inter deu 18 passes.", "evidence": EV, "engine_used": "LOCAL_SCOPED_ENGINE"})
    assert res["guard_status"] == "conferido"
    res["report_markdown"] = "O Inter dominou. O Inter deu 18 finalizações."
    res["engine_used"] = "IA DO LABORATÓRIO (cérebro: x)"
    FC.finalize(res, engine_text=True)
    assert res["guard_status"] == "degradado"
    assert "18 finalizações" not in res["report_markdown"] and "O Inter dominou." in res["report_markdown"]
    assert res["guard_final"]["conflito_metrica"] == 1 and res["report_pre_final"].endswith("18 finalizações.")


def test_engine_adds_count_that_is_not_in_the_evidence():
    res = FC.finalize({"report_markdown": "O Inter deu 27 passes. Venceu por 1 gol.", "evidence": EV},
                      engine_text=True)
    assert res["guard_status"] == "degradado"
    assert "27" not in res["report_markdown"] and "1 gol" in res["report_markdown"]


def test_engine_decimal_that_cannot_be_recomputed_is_never_conferido():
    # índice/razão do motor que o verificador não refaz fica no texto, mas com estado "parcial" (selo visível)
    res = FC.finalize({"report_markdown": "Índice de controle 0,37 para o Inter.", "evidence": EV}, engine_text=True)
    assert res["guard_status"] == "parcial" and "0,37" in res["report_markdown"]
    assert res["guard_status"] in FC.CAPTIONS                       # a tela mostra um aviso para esse estado
    # o mesmo texto vindo do analista clássico (política estrita) perde a frase
    strict = FC.finalize({"report_markdown": "Índice de controle 0,37 para o Inter.", "evidence": EV})
    assert "0,37" not in strict["report_markdown"]


def test_voice_keeps_digits_but_swaps_metric_is_rejected():
    assert FC.same_claims("O Inter deu **18** passes e 9 chutes.", "Pelo que se vê, o Inter deu **18** passes e 9 chutes.")
    assert not FC.same_claims("O Inter deu 18 passes e 9 chutes.", "O Inter deu 18 finalizações e 9 passes.")
    assert not FC.same_claims("70% de posse", "70% de acerto nos passes")
    assert not FC.same_claims("1,4 xG", "1,4 xT")


def test_judge_alternative_is_checked_again():
    res = present({"report_markdown": "O Inter teve 9 chutes.", "evidence": EV})
    assert res["guard_status"] == "conferido"
    res["report_markdown"] = "Na 2ª leitura: o Bragantino teve 2 chutes."        # 2 é escanteio, não chute
    FC.finalize(res, engine_text=True, reason="juiz trocou pela 2ª leitura")
    assert res["guard_status"] == "degradado" and "2 chutes" not in res["report_markdown"]
    assert res["guard_motivo"].startswith("juiz trocou pela 2ª leitura")


def test_clean_only_formatting_keeps_conferido_and_identical_text():
    from src.intelligence.lab_ai.clean import clean
    from src.ui.pages.assistant import _chat_text

    raw = "**Resposta direta:** o Inter teve 9 chutes e 18 passes.\n\n_Fonte: FotMob; 1 x 0._"
    res = FC.finalize({"report_markdown": _chat_text(clean(raw, "quantos chutes?")), "evidence": EV},
                      engine_text=True)
    assert res["guard_status"] == "conferido"
    # o texto aprovado é idêntico ao exibido: a tela aplica _chat_text de novo e nada muda
    assert res["report_markdown"] == res["report_final"] == _chat_text(res["report_final"])
    assert res["report_final_sha"] == FC.sha(res["report_markdown"])


def test_assistant_finalizes_last_and_never_self_stamps():
    from src.ui.pages import assistant as A

    src = inspect.getsource(A._answer)
    assert '"motor"' not in src                                    # nenhum motor se dá selo sozinho
    lines = src.splitlines()
    fin = next(i for i, l in enumerate(lines) if "_finalize_answer(" in l)
    later = "\n".join(lines[fin + 1:])
    assert 'res["report_markdown"] =' not in later                 # nada troca o texto depois da conferência final
    assert fin > next(i for i, l in enumerate(lines) if "_clean(" in l)
    assert fin > next(i for i, l in enumerate(lines) if "VOICE.realize" in l)
    assert fin > next(i for i, l in enumerate(lines) if "J.dedupe" in l)
    assert "same_claims" in src                                    # a redação só entra com os mesmos pares número→métrica


def test_finalize_answer_uses_the_game_the_brain_read(monkeypatch):
    """Resposta do cérebro passa pelo _finalize_answer com os dados do jogo (mesmo objeto Game)."""
    from src.intelligence.lab_ai import benchmark as BM
    from src.intelligence.lab_ai import brain as B
    from src.intelligence.lab_ai.clean import clean
    from src.ui import context as CTX
    from src.ui.pages import assistant as A

    g = BM.atletico_boca()
    monkeypatch.setattr(B, "_game_memo", lambda *a, **k: g)
    monkeypatch.setattr(CTX, "get_service", lambda: type("S", (), {"db": None})())

    class Ctx:
        df = None
        bundle = type("Bd", (), {"boxscore": {}})()

    q = "Qual time finalizou mais?"
    md = clean(B.respond(q, g.meta, None, {}, _game=g)["markdown"], q)
    res = {"report_markdown": md, "engine_used": "IA DO LABORATÓRIO (cérebro: x)", "evidence": {}}
    A._finalize_answer(res, g.meta, Ctx(), "LOCAL_SCOPED_ENGINE")
    assert res["guard_status"] == "conferido" and res["report_markdown"] == md
    # o mesmo texto com um número trocado de métrica é bloqueado
    bad = md.replace("- Finalizações:", "- Escanteios:", 1)                # rótulo da linha trocado de métrica
    assert bad != md
    res = {"report_markdown": bad, "engine_used": "IA DO LABORATÓRIO (cérebro: x)", "evidence": {}}
    A._finalize_answer(res, g.meta, Ctx(), "LOCAL_SCOPED_ENGINE")
    assert res["guard_status"] == "degradado" and res["report_markdown"] != bad


def test_brain_answers_on_the_box_game_pass_the_final_check():
    """As respostas do cérebro na prova ampla passam pelo verificador final sem perder frases."""
    from src.intelligence.lab_ai import benchmark as BM
    from src.intelligence.lab_ai import brain as B
    from src.intelligence.lab_ai.clean import clean

    g = BM.atletico_boca()
    ev = FC.game_evidence(g)
    states, dropped = {}, 0
    for _, tpl in BM.BROAD:
        q = tpl.format(A=g.home, B=g.away)
        r = FC.finalize({"report_markdown": clean(B.respond(q, g.meta, None, {}, _game=g)["markdown"], q)}, ev,
                        engine_text=True)
        states[r["guard_status"]] = states.get(r["guard_status"], 0) + 1
        dropped += r["guard_final"]["ocultadas"]
    assert "motor" not in states and dropped == 0 and states.get("conferido", 0) >= 0.9 * sum(states.values())


def test_brain_never_prints_xg_zero_when_the_source_has_no_xg():
    # descoberta da rodada: o perfil do jogador escrevia "xG 0" e "0 toques" com a métrica ausente na fonte
    from src.intelligence.lab_ai import benchmark as BM
    from src.intelligence.lab_ai import brain as B

    g = BM.atletico_boca()
    md = B.respond("Como parar o melhor jogador do Boca Juniors?", g.meta, None, {}, _game=g)["markdown"]
    assert "xG 0)" not in md and "0 toques" not in md


# ================================================================================================ TIL-AI-092
def _boom(*a, **k):
    raise RuntimeError("classificador quebrou")


def test_guard_failure_hides_numbers_in_present(monkeypatch):
    monkeypatch.setattr(G, "classify_numbers", classmethod(lambda cls, *a, **k: _boom()))
    res = present({"report_markdown": "O Inter deu 18 passes. Jogo truncado.", "evidence": EV})
    assert res["guard_status"] == "falhou"
    assert not re.search(r"\d", res["report_markdown"].replace(FC.FAIL_NOTICE, ""))
    assert "Jogo truncado." in res["report_markdown"] and FC.FAIL_NOTICE in res["report_markdown"]
    assert res["report_raw"] == "O Inter deu 18 passes. Jogo truncado."


def test_guard_failure_hides_numbers_in_final_check(monkeypatch):
    monkeypatch.setattr(G, "classify_numbers", classmethod(lambda cls, *a, **k: _boom()))
    res = FC.finalize({"report_markdown": "| Time | Chutes |\n|---|---|\n| Inter | 9 |\n\nO Inter atacou mais.",
                       "evidence": EV}, engine_text=True)
    assert res["guard_status"] == "falhou" and "9" not in res["report_markdown"]
    assert "O Inter atacou mais." in res["report_markdown"] and res["guard_status"] in FC.CAPTIONS


def test_states_are_explicit_and_have_visible_captions():
    assert set(FC.STATES) == {"nao_aplicavel", "sem_evidencia", "conferido", "parcial", "degradado", "falhou"}
    for s in ("sem_evidencia", "parcial", "degradado", "falhou"):
        assert FC.CAPTIONS[s]
    for page in ("src/ui/pages/assistant.py", "src/ui/pages/ai_analyst.py"):
        assert "CAPTIONS" in open(page, encoding="utf-8").read()


def test_fixed_scope_contract_is_preserved_in_final_check():
    from src.intelligence.dynamic_analyst import LocalScopedWriter as W

    help_text = W.FIXED_SCOPE_TEXTS["help"]
    res = FC.finalize({"report_markdown": help_text, "engine_used": "LOCAL_SCOPE_GUARD",
                       "response_kind": "fixed_scope_text"})
    assert res["guard_status"] == "nao_aplicavel" and res["report_markdown"] == help_text
    res = FC.finalize({"report_markdown": "A Argentina teve 2,3 de xG.", "engine_used": "GEMINI_API"})
    assert res["guard_status"] == "sem_evidencia" and "2,3" not in res["report_markdown"]


# ============================================================================================= TIL-GUARD-093
def test_percent_of_pass_never_validates_possession():
    ev = {"pct": {"pass_accuracy_pct": {"A": 70}}, "T": {"possession_pct": {"A": 55, "B": 45}}}
    assert _cls("O A teve 70% de posse.", ev) == [("70", "NÃO RASTREÁVEL")]
    assert _cls("O A teve 70% de acerto nos passes.", ev) == [("70", "EXATO")]
    assert _cls("O A teve 55% de posse.", ev) == [("55", "EXATO")]
    assert _cls("Posse de bola: 55%.", ev) == [("55", "EXATO")]
    ev2 = {"T": {"possession_pct": {"A": 88}, "pass_accuracy_pct": {"A": 70}}}     # mesmo valor em campos distintos
    assert _cls("88% de acerto de passe", ev2) == [("88", "NÃO RASTREÁVEL")]


def test_share_of_passes_is_not_pass_accuracy():
    # "56% dos passes" é fatia (169 de 300), não acerto: segue a conferência por valor/derivação
    ev = {"times": {"A": {"passes_opp_half": 169, "passes_total": 300}}}
    assert _cls("169 passes no campo de ataque (56% dos passes)", ev) == [("169", "EXATO"), ("56", "DERIVADO")]


def test_expected_metrics_do_not_validate_each_other():
    ev_xt = {"T": {"xt": {"A": 1.4}}}
    ev_xg = {"T": {"xg": {"A": 1.4}}}
    for txt in ("O A teve 1,4 xG.", "xG de 1.4 para o A.", "O A somou 1,40 de xG."):
        assert _cls(txt, ev_xt) == [(re.search(r"1[.,]40?", txt).group(0), "NÃO RASTREÁVEL")], txt
        assert _cls(txt, ev_xg)[0][1] == "EXATO", txt
    assert _cls("1,4 xT", ev_xt) == [("1,4", "EXATO")]
    assert _cls("0,9 xGOT", {"T": {"xg": {"A": 0.9}}}) == [("0,9", "NÃO RASTREÁVEL")]
    assert _cls("0,9 xGOT", {"T": {"xgot": {"A": 0.9}}}) == [("0,9", "EXATO")]
    assert _cls("0,3 xA", {"p": {"xt_added": 0.3}}) == [("0,3", "NÃO RASTREÁVEL")]
    assert _cls("0,3 xA", {"p": {"expected_assists": 0.3}}) == [("0,3", "EXATO")]


def test_index_is_not_probability_and_vice_versa():
    rating = {"jogador": {"rating": 80}}
    prob = {"previsao": {"win_prob": 0.8}}
    assert _cls("80% de chance de vitória", rating) == [("80", "NÃO RASTREÁVEL")]
    assert _cls("80% de chance de vitória", prob) == [("80", "DERIVADO")]
    assert _cls("nota 80", prob) == [("80", "NÃO RASTREÁVEL")]
    assert _cls("nota 80", rating) == [("80", "EXATO")]
    # o xG de um chute é a chance de gol dele
    assert _cls("chance de 78% (xG 0,78)", {"shots": [{"xg": 0.7835}]}) == [("78", "DERIVADO"), ("0,78", "EXATO")]


def test_per_90_is_count_times_90_over_minutes():
    ev = {"players": [{"player": "Merentiel", "minutes": 64, "totalShots": 4}]}
    assert _cls("4 finalizações (5,6 por 90 min)", ev)[1] == ("5,6", "DERIVADO")
    assert _cls("4 finalizações (7,1 por 90 min)", ev)[1] == ("7,1", "NÃO RASTREÁVEL")
    assert _cls("2,5 p90", {"p": {"shots_p90": 2.5}}) == [("2,5", "EXATO")]


def test_percentage_points_versus_percent():
    ev = {"T": {"pass_accuracy_pct": {"A": 80, "B": 73}}}
    assert _cls("diferença de 7 pp", ev) == [("7", "DERIVADO")]
    assert _cls("7% de acerto nos passes", ev) == [("7", "NÃO RASTREÁVEL")]


def test_rate_denominator_is_not_a_game_count():
    # "xG por 100 passes" / "xG por 10% de posse": denominador de taxa, não número do jogo
    assert _cls("xG por 100 passes", {}) == [("100", "CONSTANTE")]
    assert _cls("xG por 10% de posse", {}) == [("10", "CONSTANTE")]
    assert _cls("O Inter teve 100 passes.", EV) == [("100", "NÃO RASTREÁVEL")]


def test_equal_values_on_both_sides_add_up():
    assert _cls("6 gol(s) em Argentina 3 x 3 França", {"times": {"Argentina": {"goals": 3}, "France": {"goals": 3}}})[0] \
        == ("6", "DERIVADO")


def test_missing_value_never_validates_zero():
    ev = {"T": {"xg": {"A": None}, "shots": {"A": 4}}}
    assert ("0", "NÃO RASTREÁVEL") in _cls("4 finalizações (xG 0)", ev)


def test_brazilian_and_american_decimals():
    ev = {"T": {"xg": {"A": 1.23}}}
    assert _cls("1,23 xG", ev) == [("1,23", "EXATO")]
    assert _cls("1.23 xG", ev) == [("1.23", "EXATO")]
    assert _cls("1,2 xG", ev) == [("1,2", "EXATO")]                        # arredondado: meia unidade da casa
    assert _cls("1,3 xG", ev) == [("1,3", "NÃO RASTREÁVEL")]


def test_metric_006_behaviour_is_untouched():
    assert _cls("O Inter deu 18 finalizações.", EV) == [("18", "NÃO RASTREÁVEL")]
    assert _cls("O Inter deu 18 passes.", EV) == [("18", "EXATO")]
    assert _cls("Os dois somaram 13 finalizações.", EV) == [("13", "DERIVADO")]


# ================================================================================================ TIL-AI-094
@pytest.fixture()
def api_db(tmp_path):
    import sqlite3

    db = tmp_path / "api.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE matches (match_id INTEGER, home_team_name TEXT, away_team_name TEXT, data_level TEXT, "
              "data_source TEXT, competition_name TEXT, match_date TEXT)")
    c.execute("INSERT INTO matches VALUES (1, 'A', 'B', 'BOXSCORE', 'openfootball', 'Liga', '2026-11-21')")
    c.execute("CREATE TABLE match_team_stats (match_id INTEGER, team_name TEXT, stats_json TEXT)")
    c.execute("CREATE TABLE match_player_stats (match_id INTEGER, team_name TEXT, player_name TEXT, stats_json TEXT)")
    c.commit()
    c.close()
    return db


def test_api_brain_answer_says_facts_not_instrumented(api_db, monkeypatch):
    from fastapi.testclient import TestClient

    from apps.api.main import create_app
    from src.intelligence.lab_ai import brain

    monkeypatch.setattr(brain, "respond", lambda *a, **k: {"markdown": "**Resposta direta:** A venceu.",
                                                           "intent": "resultado", "confianca": 1.0})
    # fonte pública (ALLOW): com "todas" a API exige login desde o TIL-SEC-089
    monkeypatch.delenv("TIL_API_FONTES", raising=False)
    body = TestClient(create_app(api_db)).post("/api/v1/ai/lab/ask",
                                               json={"match_id": 1, "question": "quem venceu?"}).json()
    assert body["n_facts"] is None and body["facts"] is None and body["facts_status"] == "nao_instrumentado"
    assert body["engine"] == "lab_brain:resultado" and body["guard_status"] in FC.STATES


def test_api_applies_the_same_fail_closed_policy(api_db, monkeypatch):
    from fastapi.testclient import TestClient

    from apps.api.main import create_app
    from src.intelligence.lab_ai import brain

    monkeypatch.setattr(brain, "respond", lambda *a, **k: {"markdown": "A venceu com 27 finalizações.",
                                                           "intent": "resultado"})
    monkeypatch.setattr(G, "classify_numbers", classmethod(lambda cls, *a, **k: _boom()))
    # fonte pública (ALLOW): com "todas" a API exige login desde o TIL-SEC-089
    monkeypatch.delenv("TIL_API_FONTES", raising=False)
    body = TestClient(create_app(api_db)).post("/api/v1/ai/lab/ask",
                                               json={"match_id": 1, "question": "quem venceu?"}).json()
    assert body["guard_status"] == "falhou" and "27" not in body["markdown"]


def test_web_type_accepts_null_fact_count():
    ts = open("apps/web/src/api.ts", encoding="utf-8").read()
    assert "n_facts: number | null" in ts
    # a tela mostra "fatos lidos: não informado" (factsLabel), nunca "0 fatos"
    assert "não informado" in ts and "factsLabel(answer.n_facts)" in open("apps/web/src/LabPanels.tsx", encoding="utf-8").read()


def test_other_reading_answer_is_also_checked():
    # "Era outra coisa? → Responder com essa leitura" mostra outra resposta do cérebro: também passa pelo verificador
    from src.ui.pages import assistant as A

    src = inspect.getsource(A._intent_box)
    i_ans, i_show = src.index("respond_cached"), src.index('st.markdown(chk["report_markdown"])')
    assert i_ans < src.index("finalize(", i_ans) < i_show and 'st.markdown(ans["markdown"])' not in src


def test_zona_14_nao_vira_por90():
    """'Zona 14' é lugar do campo: o 14 antes de '/90' não pode ganhar a família 'por 90'."""
    from src.guard import families as FAM
    t = "- **Bolas na Zona 14 /90: 1.03** — bem abaixo"
    i = t.index("14")
    assert FAM.detect(t, i, i + 2) is None
    assert FAM.detect("Finalizações 2,4 /90", 13, 16) == "por90"


def test_ranking_pronto_por_90_vale_so_quando_a_lista_e_por_90():
    """Ranking já calculado por 90 ('metrica': '... por 90 min') explica o '12,96 por 90'; lista de outra métrica não."""
    from src.reports.report_builder import NumericHallucinationGuard as G
    txt = "Quem menos contribuiu foi Mbappé, com 12,96 por 90 minutos."
    ok = {"ranking": {"metrica": "Ações defensivas por 90 min", "lideres": [{"jogador": "Mbappé", "valor": 12.96}]}}
    no = {"ranking": {"metrica": "Passes certos no jogo", "lideres": [{"jogador": "Mbappé", "valor": 12.96}]}}
    c_ok = [x for x in G.classify_numbers(txt, ok) if x["numero"] == "12,96"][0]
    c_no = [x for x in G.classify_numbers(txt, no) if x["numero"] == "12,96"][0]
    assert c_ok["classe"] == "DERIVADO"
    assert c_no["classe"] == "NÃO RASTREÁVEL"
