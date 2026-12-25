"""Rodada 34 — a hora em que o relatório foi gerado não é dado da partida.

`metadata.generated_at` ("2026-12-25 15:29:17") entrava no conjunto de fatos do verificador, e 17/29 = 58,62%: um percentual inventado passava como
DERIVADO. Dependia do relógio (4 segundos de cada hora só para esse número), e por isso `test_day10_reports_and_guardrails` falhava de vez em quando."""

import pytest

from src.guard.ground_truth import GroundTruthSet
from src.reports.report_builder import NumericHallucinationGuard as G

TEXT = "Em 58,62% das situações observadas houve falha."


@pytest.mark.parametrize("clock", ["15:17:29", "15:29:17", "15:34:58", "15:58:34"])
def test_percentual_inventado_nao_passa_por_causa_da_hora(clock):
    a = G.audit_text_numbers(TEXT, {"metadata": {"match_id": 1010, "generated_at": f"2026-12-25 {clock}"}})
    assert a["unverified_decimals"] == ["58,62"] and a["is_grounded"] is False


def test_os_numeros_da_partida_continuam_valendo():
    ev = {"metadata": {"generated_at": "2026-12-25 15:29:17"}, "passes": {"certos": 17, "total": 29}}
    assert G.audit_text_numbers(TEXT, ev)["is_grounded"] is True
    assert [f.path for f in GroundTruthSet.from_evidence(ev).facts] == ["passes.certos", "passes.total"]
