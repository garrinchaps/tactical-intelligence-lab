"""Rodada 34 — quem já é do clube nunca vira sugestão, e o homônimo de outro clube não some por causa dele.

Execução 51714312329 na base real (64 buscas, 8 clubes): as Joias ofereciam ao Cruzeiro o próprio goleiro (o elenco diz "Otávio", o
mercado diz "Otavio Costa") e ao Palmeiras dois jogadores do Palmeiras; Raio-X e Recrutamento não olhavam o elenco nem os
emprestados (Luis Milla, do elenco do Getafe, sugerido ao Getafe). No sentido contrário, a regra só pelo nome escondia do Flamengo o
Danilo volante do Botafogo por causa do Danilo zagueiro que já está lá."""

import pandas as pd
import pytest

from src.scout import ownership as OWN

ROSTER = pd.DataFrame({"nome": ["Otávio", "Danilo", "Luis Milla", "Reserva Sem Idade"], "_core": ["otavio costa", "danilo", "luis milla", "reserva sem idade"],
                       "papel": ["GK", "CB", "CM", "CM"], "idade": [20.1, 35.4, 27.4, None], "qualidade": [70., 74., 72., 60.],
                       "potencial": [84., 74., 72., 62.], "minutos_12m": [3000., 2500., 2600., 300.], "clube": "Meu", "pid": ["fm1", "fm2", None, None]})
LOANS = [{"name": "João Pedro", "direction": "out", "other_club": "Avaí"}, {"name": "Breno", "direction": "in", "other_club": "Bahia"},
         {"name": "Marcos Antônio", "direction": "out", "other_club": None}]
ROWS = [  # nome, clube, papel, idade, pid, é nosso?, por quê
    ("Otavio Costa", "Meu", "GK", 20.3, "fm1", True, "joga no clube, com o nome longo"),
    ("Luis Milla", "Como", "CM", 27.6, None, True, "mesmo nome e idade, clube antigo ou novo no mercado"),
    ("Danilo", "Botafogo", "CM", 25.0, "fm77", False, "homônimo: 10 anos mais novo"),
    ("Otávio", "Paris FC", "CB", 27.0, None, False, "homônimo: zagueiro, não goleiro"),
    ("Danilo", "Bahia", "CB", None, None, True, "sem idade não dá para desmentir: na dúvida não se oferece o próprio jogador"),
    ("Danilo Luiz", "Outro", "CB", 35.0, "fm2", True, "mesmo id, nome diferente"),
    ("João Pedro", "Avaí", "ST", 22.0, None, True, "emprestado pelo clube"),
    ("João Pedro", "Chelsea", "ST", 25.0, None, False, "homônimo do emprestado, em outro clube"),
    ("Breno", "Bahia", "CM", 21.0, None, False, "veio emprestado de lá: é outro Breno que está no Bahia"),
    ("Marcos Antônio", "Lazio", "CM", 26.0, None, True, "emprestado sem destino informado"),
    ("Reserva Sem Idade", "Qualquer", "CM", 24.0, None, True, "elenco sem idade: na dúvida não se oferece"),
    ("Fulano de Tal", "Qualquer", "CM", 24.0, None, False, "ninguém com esse nome no clube"),
]
MARKET = pd.DataFrame([r[:5] for r in ROWS], columns=["nome", "clube", "papel", "idade", "pid"])
MARKET["_core"] = ["otavio costa", "luis milla", "danilo", "otavio", "danilo", "danilo luiz", "joao pedro", "joao pedro", "breno", "marcos antonio",
                   "reserva sem idade", "fulano de tal"]
OURS = [r[5] for r in ROWS]


@pytest.mark.parametrize("i", range(len(ROWS)), ids=[f"{r[0]} ({r[1]})" for r in ROWS])
def test_quem_e_do_clube(i):
    got = OWN.mine(MARKET, ["Meu"], ROSTER, LOANS)
    assert bool(got.iloc[i]) is OURS[i], ROWS[i][6]


def test_sem_elenco_nem_emprestados_vale_so_o_clube():
    assert OWN.mine(MARKET, ["Meu"]).tolist() == [c == "Meu" for c in MARKET["clube"]]
    assert OWN.mine(MARKET.iloc[0:0], ["Meu"], ROSTER, LOANS).empty and not OWN.mine(MARKET, []).any()


def _full():
    """O mesmo mercado com os campos que os quatro motores leem, todos bons o bastante para serem sugeridos."""
    m = MARKET.assign(qualidade=80.0, potencial=90.0, potencial_teto=90.0, valor_mercado_eur=2e6, minutos_12m=2500.0, rating_12m=7.2, confianca_pct=90.0,
                      clube_liga="Liga X", clube_pais="Brazil", nacionalidade="Brazil", historico_ambiguo=False, fim_contrato=None)
    m["idade"] = m["idade"].fillna(22.0)                             # agora todos têm idade: o Danilo do Bahia (22) vira homônimo
    return m


def _names(df):
    return {(n, c) for n, c in zip(df["nome"], df["clube"])}


OTHERS = {("Danilo", "Botafogo"), ("Danilo", "Bahia"), ("João Pedro", "Chelsea"), ("Breno", "Bahia"), ("Fulano de Tal", "Qualquer")}


def test_a_aba_top5_e_joias_usam_a_mesma_regra(monkeypatch):
    from src.scout import engine as E
    from src.ui.pages import scout as SP

    monkeypatch.setattr(SP, "_loans", lambda team, version: LOANS)
    monkeypatch.setattr(SP, "_aliases", lambda team: ["Meu"])
    kept = SP._not_ours(_full(), "Meu", "v", ROSTER)
    assert _names(kept) == OTHERS | {("Otávio", "Paris FC")}
    gems = E.young_gems(kept, {"orcamento_proxy_eur": 20e6, "nat_market": {"Brazil": (90, "")}}, 10e6)
    assert ("Otavio Costa", "Meu") not in _names(gems) and ("Danilo", "Bahia") in _names(gems)


@pytest.mark.parametrize("chave,papel", [("CM", "CM")])
def test_raio_x_e_recrutamento_nao_oferecem_o_proprio_jogador(chave, papel):
    from src.recruitment import decide as Dc
    from src.recruitment import opportunities as OP
    from src.recruitment import profile as PR
    from src.recruitment import squad_intel as SI

    u = _full()
    ours = lambda d: d[~OWN.mine(d, ["Meu"], ROSTER, LOANS)]
    g = SI.classify(chave, SI.GROUP_LABEL.get(chave, chave), [], [], None, [])
    fin = {"teto_eur": 9e6, "tipica_eur": 6e6, "nivel": "normal"}
    r = OP.scan(u, g, "Meu", fin, [], club_aliases=["Meu"], nossos=ours, per_band=10)
    shown = {(c["nome"], c["clube"]) for band in r["faixas"].values() for c in band}
    assert shown and shown <= OTHERS, shown
    prof = PR.from_need({"papel": papel}, "Meu", 20e6)
    ev = Dc.evaluate(u, prof, buyer={"club_aliases": ["Meu"]}, buyer_country="Brazil", nossos=ours)
    ranked = {(n, c) for part in ("ranking", "fora_do_perfil", "sem_base") if len(ev[part]) for n, c in zip(ev[part]["nome"], ev[part]["clube"])}
    assert ranked and ranked <= OTHERS, ranked


def test_o_chat_tambem_nao_oferece(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    from src.intelligence.agents.provider import FrameProvider
    from src.intelligence.agents.team import Coordenador

    u = _full()
    res = Coordenador().run("Qual meia central o Meu deveria contratar?", FrameProvider(u, {"Meu": ROSTER}, buyers={"Meu": {"orcamento_proxy_eur": 20e6}}))
    got = {(c["nome"], c["clube"]) for c in res["recomendados"]}
    assert got and ("Luis Milla", "Como") not in got and ("Reserva Sem Idade", "Qualquer") not in got


def test_as_duas_portas_do_app_passam_a_regra():
    """O Raio-X (pelo provedor) e o Recrutamento (pela aba) recebem o filtro com elenco e emprestados."""
    from pathlib import Path

    src = Path("src/ui/pages/scout.py").read_text(encoding="utf-8")
    call = src[src.index("RV.render("):][:420]
    assert "nossos=" in call and "_not_ours" in call
    assert "nossos=nossos" in Path("src/ui/pages/recruitment_view.py").read_text(encoding="utf-8")
    assert "nossos=provider.not_ours(" in Path("src/intelligence/agents/team.py").read_text(encoding="utf-8")


def test_sugestoes_por_perfil_usam_a_regra_e_nao_perdem_o_homonimo():
    from pathlib import Path

    from src.ui.pages import scout as SP

    m = _full()
    ranked = m[(m["nome"] == "Danilo") & (m["clube"] == "Botafogo")].assign(papel_alvo="CM", score_scout=70.0).reset_index(drop=True)
    pool = pd.concat([m[m["nome"] == "Danilo"], m[m["nome"] == "Fulano de Tal"]]).assign(papel="CM")
    got = [(n, c) for _, _, d in SP._profile_groups(ranked, ROSTER, 20e6, pool=pool) for n, c in zip(d["nome"], d["clube"])]
    assert sorted(got) == [("Danilo", "Bahia"), ("Danilo", "Botafogo"), ("Fulano de Tal", "Qualquer")]      # cada pessoa uma vez
    src = Path("src/ui/pages/scout.py").read_text(encoding="utf-8")
    assert "_pool5 = _not_ours(" in src
