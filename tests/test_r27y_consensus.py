"""Rodada 27y — melhorias de consenso da Mesa: SCOUT-CAL-006 (auditoria das camadas da nota) e UX-PERF-004a
(tempo de importação de cada tela)."""
import pandas as pd


def test_layer_audit_counts_each_layer_without_changing_values():
    from src.scout import overall as O

    base = pd.Series([70.0, 60.0, None, 80.0])
    brazil = pd.Series([71.0, 60.0, None, 80.0])
    anchor = pd.Series([75.0, 60.0, 55.0, 78.0])
    audit = O.layer_audit([("modelo", base), ("ajuste_brasil", brazil), ("ancora_referencia", anchor)])
    c = {r["camada"]: r for r in audit["camadas"]}
    assert c["ajuste_brasil"]["mexeu"] == 1 and c["ajuste_brasil"]["subiu"] == 1
    assert c["ancora_referencia"]["mexeu"] == 2 and c["ancora_referencia"]["desceu"] == 1
    assert c["ancora_referencia"]["ganhou_nota"] == 1 and c["ancora_referencia"]["maior_salto"] == 4.0
    assert audit["_antes_ancora"].tolist()[0] == 71.0          # a série de entrada não foi alterada
    assert brazil.tolist()[0] == 71.0


def test_target_errors_before_and_after_anchor(monkeypatch):
    from src.scout import overall as O

    monkeypatch.setattr(O, "all_targets", lambda: {"Craque": 90, "Outro": 70})
    before, after = pd.Series([80.0, 70.0]), pd.Series([86.0, 70.0])
    e = O.target_errors(pd.DataFrame(), before, after, {"Craque": 0, "Outro": 1, "Sem alvo": 0})
    assert e == {"erro_antes_ancora": 5.0, "erro_depois_ancora": 2.0, "n_alvos_medidos": 2}


def test_parse_importtime_lines():
    from src.tools.medir_imports import parse_importtime

    err = ("import time: self [us] | cumulative | imported package\n"
           "import time:       120 |        120 |   json.decoder\n"
           "import time:      2500 |       9000 | src.ui.pages.scout\n")
    rows = parse_importtime(err)
    assert [r["modulo"] for r in rows] == ["json.decoder", "src.ui.pages.scout"]
    assert rows[1]["acumulado_ms"] == 9.0 and rows[0]["nivel"] == 1


def test_measure_reports_total_and_failures():
    from src.tools.medir_imports import measure, page_modules

    ok = measure("json")
    assert ok["ok"] and ok["total_ms"] is not None
    bad = measure("modulo_que_nao_existe_xyz")
    assert not bad["ok"] and "ModuleNotFoundError" in bad["erro"]
    assert "src.ui.pages.scout" in page_modules() and page_modules(["scout"]) == ["src.ui.pages.scout"]
