"""Rodada 27x — contratos do verificador de números combinados com o ChatGPT (PR #28):
texto FIXO de interface fica inteiro (nao_aplicavel); análise sem evidência nunca é 'conferido' (sem_evidencia);
saída do Gemini nunca recebe a dispensa."""
from src.guard.present import present
from src.intelligence.dynamic_analyst import LocalScopedWriter as W

HELP = W.FIXED_SCOPE_TEXTS["help"]


def _res(text, engine="LOCAL_SCOPE_GUARD", evidence=None, kind="fixed_scope_text"):
    r = {"engine_used": engine, "report_markdown": text, "evidence": evidence}
    if kind:
        r["response_kind"] = kind
    return r


def test_help_greeting_offtopic_local_stay_whole():
    for cat, text in W.FIXED_SCOPE_TEXTS.items():
        r = present(_res(text))
        assert r["report_markdown"] == text and r["guard_status"] == "nao_aplicavel", cat
    assert "entre 30 e 45" in present(_res(HELP))["report_markdown"]


def test_dynamic_analyst_marks_only_the_local_engine():
    from src.intelligence.dynamic_analyst import DynamicTacticalAnalyst

    r = DynamicTacticalAnalyst(api_key="").answer("o que você sabe fazer? ajuda", "A", {"home_team_name": "A",
                                                                                        "away_team_name": "B"})
    if r["engine_used"] == "LOCAL_SCOPE_GUARD":
        assert r.get("response_kind") == "fixed_scope_text"
        assert present(r)["guard_status"] == "nao_aplicavel"


def test_gemini_offtopic_never_exempt_even_if_marked():
    txt = "O Brasil ganhou 5 Copas e marcou 2,7 gols por jogo em 2002."
    for kind in (None, "fixed_scope_text"):                      # nem marcando a resposta à mão
        r = present(_res(txt, engine="GEMINI_API (gemini-2.5-flash)", kind=kind))
        assert r["guard_status"] == "sem_evidencia" and "2,7" not in r["report_markdown"]


def test_fixed_text_that_gets_interpolated_fails_closed():
    txt = HELP + " O Messi teve 3,4 de xG."                    # modelo alterado / texto que não é o modelo exato
    r = present(_res(txt))
    assert r["guard_status"] == "sem_evidencia" and "3,4" not in r["report_markdown"]


def test_analysis_without_evidence_is_never_conferido():
    for ev in (None, {}):
        r = present(_res("A Argentina teve 2,3 de xG e 61% de posse.", engine="LOCAL_SCOPED_ENGINE", evidence=ev,
                         kind=None))
        assert r["guard_status"] == "sem_evidencia" and "2,3" not in r["report_markdown"]


def test_analysis_with_evidence_is_conferido():
    ev = {"metadata": {"home_team_name": "Argentina"}, "xg": {"Argentina": 2.3}}
    r = present(_res("A Argentina teve 2,3 de xG.", engine="LOCAL_SCOPED_ENGINE", evidence=ev, kind=None))
    assert r["guard_status"] == "conferido" and "2,3" in r["report_markdown"]
