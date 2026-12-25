"""3ª conferência do PR #52, achado próprio: nas etapas de conferência do Raio-X, o veto era guardado pelo NOME. Barrar o
Danilo de 200 minutos barrava também o outro Danilo da lista, que não tinha problema nenhum."""

import pandas as pd

from src.intelligence.agents.provider import FrameProvider
from src.intelligence.agents.team import Coordenador


def _u():
    base = {"clube_liga": "Liga X", "papel": "CB", "nacionalidade": "Spain", "confianca_pct": 80., "valor_mercado_eur": 4e6}
    rows = [{"nome": "Danilo", "pid": "fm1", "clube": "Time A", "idade": 27., "qualidade": 80., "potencial": 80.,
             "minutos_12m": 200., **base},
            {"nome": "Danilo", "pid": "fm2", "clube": "Time B", "idade": 25., "qualidade": 79., "potencial": 80.,
             "minutos_12m": 2900., **base},
            {"nome": "Outro", "pid": "fm3", "clube": "Time C", "idade": 26., "qualidade": 78., "potencial": 79.,
             "minutos_12m": 2500., **base}]
    rows += [{"nome": f"Meu {i}", "pid": f"m{i}", "clube": "Cruzeiro", "idade": 27., "qualidade": 72. - i, "potencial": 73.,
              "minutos_12m": 2000., **base} for i in range(3)]
    return pd.DataFrame(rows)


def test_veto_e_da_pessoa_nao_do_nome(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    u = _u()
    prov = FrameProvider(u, {"Cruzeiro": u[u["clube"] == "Cruzeiro"].reset_index(drop=True)},
                         buyers={"Cruzeiro": {"orcamento_proxy_eur": 8e6}})
    res = Coordenador().run("Que zagueiro o Cruzeiro deveria contratar?", prov)
    assert [c["pid"] for c in res["recomendados"]] == ["fm2", "fm3"]
    assert list(res["vetos"]) == ["Danilo"] and "200 min" in res["vetos"]["Danilo"][0]      # o motivo continua contado
    assert "Time B" in res["texto"].split("Barrados")[0]
    assert "o do Time A" in res["vetos"]["Danilo"][0]          # com homônimo na lista, o motivo diz de quem é


def test_sem_homonimo_o_motivo_fica_como_era(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    u = _u().query("pid != 'fm2'")
    prov = FrameProvider(u, {"Cruzeiro": u[u["clube"] == "Cruzeiro"].reset_index(drop=True)},
                         buyers={"Cruzeiro": {"orcamento_proxy_eur": 8e6}})
    res = Coordenador().run("Que zagueiro o Cruzeiro deveria contratar?", prov)
    assert [c["pid"] for c in res["recomendados"]] == ["fm3"] and "(o do" not in res["vetos"]["Danilo"][0]
