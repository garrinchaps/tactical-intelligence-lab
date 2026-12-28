"""Rodada 34 · L1 — o Chat chama pelo nome certo o que existe: etapas de conferência em sequência, não agentes de IA.

Critério de aceite da Mesa: a troca de nome não muda a resposta, a ordem nem os vetos; cada etapa tem entrada,
saída, critério de reprovação e tempo medido; nenhum texto visível fala em "agentes" (exceto "agentes livres",
termo de mercado)."""

from __future__ import annotations

import re
from pathlib import Path

from src.intelligence.agents.team import AGENTS, STEPS, Coordenador
from tests.test_r30_elenco_agentes import _provider

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ["Qual lateral-direito o Cruzeiro deveria contratar?", "Quais zagueiros o Cruzeiro deveria contratar?",
             "Qual centroavante barato o Cruzeiro deveria contratar?"]


def _run(q, tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    return Coordenador().run(q, _provider())


def test_cada_etapa_tem_contrato_e_tempo(tmp_path, monkeypatch):
    res = _run(QUESTIONS[0], tmp_path, monkeypatch)
    steps = res["etapas"]
    assert [s["etapa"] for s in steps] == [a.name for a in Coordenador().team]      # ordem preservada
    assert set(STEPS) == set(AGENTS)                                                # todas as etapas têm contrato
    for s in steps:
        assert s["entrada"] and s["saida"] and s["reprova"]
        assert isinstance(s["ms"], float) and s["ms"] >= 0
        assert s["falhou"] is None
    assert res["trace"]["etapas"] == steps                                          # vai para o registro também
    assert sum(s["vetos"] for s in steps) == sum(len(v) for v in res["vetos"].values())


def test_resposta_e_deterministica_e_tempo_nao_entra_no_texto(tmp_path, monkeypatch):
    for q in QUESTIONS:
        a, b = _run(q, tmp_path, monkeypatch), _run(q, tmp_path, monkeypatch)
        assert a["texto"] == b["texto"]
        assert [c["nome"] for c in a["recomendados"]] == [c["nome"] for c in b["recomendados"]]
        assert a["vetos"] == b["vetos"]
        assert " ms" not in a["texto"]


def test_texto_da_resposta_nao_fala_em_agentes(tmp_path, monkeypatch):
    for q in QUESTIONS + ["Raio-X do Cruzeiro"]:
        txt = _run(q, tmp_path, monkeypatch)["texto"].lower().replace("agentes livres", "")
        assert "agente" not in txt, q


def test_etapa_que_falha_registra_so_o_tipo_do_erro(tmp_path, monkeypatch):
    from src.intelligence.agents import team as T

    def boom(self, b, provider):
        raise ValueError("segredo-do-dado-que-nao-pode-vazar")

    monkeypatch.setattr(T.Tatico, "run", boom)
    res = _run(QUESTIONS[0], tmp_path, monkeypatch)
    tat = next(s for s in res["etapas"] if s["etapa"] == "Tático")
    assert tat["falhou"] == "ValueError"
    dump = repr(res["trace"])
    assert "segredo-do-dado" not in dump
    assert res["recomendados"]                                       # as outras etapas continuam


def test_telas_nao_chamam_as_etapas_de_agentes():
    """Strings visíveis (entre aspas) das telas do Chat e do Raio-X não podem dizer "agentes"."""
    for rel in ("src/ui/pages/assistant.py", "src/ui/pages/squad_xray_view.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        for lit in re.findall(r'"([^"\n]*)"', src):
            low = lit.lower()
            if "agente" in low and "agentes livres" not in low and not low.startswith("agentes:") \
                    and low not in ("agentes", "agents", "agents_last"):
                raise AssertionError(f"{rel}: {lit!r}")


def test_nenhuma_etapa_falha_nos_pedidos_do_cenario(tmp_path, monkeypatch):
    """Regressão: o contrato por etapa revelou falhas caladas — Auditor (TypeError com ganho desconhecido, os vetos
    dele sumiam) e Scout no raio-X geral (AttributeError: mercado sem a coluna `potencial` → 0 nomes)."""
    for q in QUESTIONS + ["Raio-X do Cruzeiro"]:
        res = _run(q, tmp_path, monkeypatch)
        assert [s["etapa"] for s in res["etapas"] if s["falhou"]] == [], q
    assert _run("Raio-X do Cruzeiro", tmp_path, monkeypatch)["recomendados"]


def test_varredura_aceita_mercado_sem_colunas_opcionais():
    import pandas as pd

    from src.recruitment import opportunities as OP

    df = pd.DataFrame({"qualidade": [70.0, 80.0]})
    assert OP._num(df, "potencial").isna().all() and len(OP._num(df, "potencial")) == 2
    assert OP._num(df, "qualidade").tolist() == [70.0, 80.0]


def test_auditor_com_ganho_desconhecido_nao_quebra():
    from src.intelligence.agents import team as T
    from src.intelligence.agents.bus import Board

    b = Board({"clube": "Cruzeiro", "texto": "x"})
    b.facts.update({"financas": {"nivel": "normal", "teto_eur": 5e6},
                    "varredura": [{"chave": "RB", "situacao": "B",
                                   "faixas": {"pronto": [{"nome": "Fulano", "ganho": None, "idade": 25}]}}]})
    T.Auditor().run(b, provider=None)
    assert any("não pôde ser medido" in m.texto for m in b.messages)
