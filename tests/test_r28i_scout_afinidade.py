"""SCOUT-AFFINITY-001: fricção institucional por rivalidade, explicável e com incerteza escrita."""
from src.scout import affinity as A
from src.scout import engine as E


def test_exemplos_do_mandato():
    pc = A.friction("Corinthians", "Palmeiras")
    ps = A.friction("Santos", "Palmeiras")
    assert pc["nivel"] == "alta" and ps["friccao"] < pc["friccao"]
    assert A.friction("Corinthians", "Coritiba")["friccao"] == 0.0
    cap = A.friction("Corinthians", "Coritiba", ["athletico paranaense"])
    assert 0 < cap["friccao"] < pc["friccao"] and "Athletico" in " ".join(cap["fatores"])


def test_volta_ao_clube_reduz_e_desconhecido_nao_vira_zero():
    a = A.friction("Corinthians", "Palmeiras")["friccao"]
    b = A.friction("Corinthians", "Palmeiras", ["palmeiras"])["friccao"]
    assert b < a
    unk = A.friction("Corinthians", "Clube Qualquer FC")
    assert unk["friccao"] is None and unk["nivel"] == "sem dado"


def test_homonimos_nao_casam():
    assert A.resolve("Inter Miami") is None and A.resolve("Santos Laguna") is None
    assert A.resolve("Barcelona SC") is None and A.resolve("FC Barcelona") == "barcelona"
    assert A.resolve("Atlético Mineiro") == "atletico_mg" and A.resolve("Athletico-PR") == "athletico_pr"
    assert A.resolve("Atlético Madrid") == "atletico_madrid"


def test_incerteza_diz_que_nao_e_probabilidade():
    txt = A.friction("Grêmio", "Internacional")["incerteza"]
    assert "não probabilidade" in txt


def test_viabilidade_cai_com_rival_e_explica():
    cand = {"valor_mercado_eur": 3e6, "minutos_12m": 1500, "qualidade": 70, "nacionalidade": "Brazil",
            "clube": "Corinthians"}
    buyer = {"orcamento_proxy_eur": 2e7, "valor_elenco_eur": 1e8}
    base = E.transfer_realism(cand, dict(buyer), "Brazil")
    rival = E.transfer_realism(cand, dict(buyer, clube="Palmeiras"), "Brazil")
    other = E.transfer_realism(cand, dict(buyer, clube="Coritiba"), "Brazil")
    assert rival["score"] < base["score"] and other["score"] == base["score"]
    assert any("Rivalidade" in m for m in rival["motivos"])
    assert rival["friccao_rivalidade"]["nivel"] == "alta"
