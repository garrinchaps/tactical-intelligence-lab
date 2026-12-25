"""Rodada 34 — P0 da auditoria: 568 atletas partidos em dois e 659 sem nota, na base real, a partir de 91a42d9.

91a42d9 deu ao atleta o país do clube de HOJE (certo). A conferência da ficha (`identity_sanity`) lia "clube de outro país" como "outra pessoa", e toda
transferência internacional virou duas linhas: uma com os jogos e sem cadastro, outra com o cadastro e sem jogos. Antes, o país errado escondia o defeito.

Base real (execução 51824710075): das 691 separações, 541 tinham a mesma data de nascimento nas duas fontes e nenhuma data diferente."""
import pandas as pd
import pytest

from src.scout import engine as E, snapshot as S

CLUBS = pd.DataFrame([
    dict(transfermarkt_id="398", nome="Società Sportiva Lazio S.p.A.", pais="Italy", liga="Serie A", valor_total_eur=2.5e8),
    dict(transfermarkt_id="273", nome="Stade Rennais FC", pais="France", liga="Ligue 1", valor_total_eur=2e8),
    dict(transfermarkt_id="167", nome="FC Augsburg", pais="Germany", liga="Bundesliga", valor_total_eur=1.5e8),
])
TODAY = pd.Timestamp.today().normalize()
DAY = (TODAY - pd.Timedelta(days=9)).strftime("%Y-%m-%d")


def cadastro(nome, club_id, **kw):
    club = CLUBS.set_index("transfermarkt_id").loc[club_id, "nome"]
    return dict({"nome": nome, "clube": club, "clube_id": club_id, "posicao": "Midfield", "funcao": "Central Midfield", "nascimento": "1999-03-02",
                 "nacionalidade": "Portugal", "transfermarkt_id": f"tm-{nome}", "valor_mercado_eur": 4e6, "ultima_temporada": TODAY.year - 1,
                 "fim_contrato": f"{TODAY.year + 2}-06-30"}, **kw)


def jogos(nome, time, antes=(), **kw):
    past = "|".join(E.team_core(t) for t in (time, *antes))
    return dict({"core": E.player_core(nome), "core_nome": E.player_core(nome), "pid": f"fm-{nome}", "nome_observado": nome, "grafias": "", "ultimo_time": time,
                 "ultimo_jogo": DAY, "minutos_12m": 1800, "jogos_12m": 22, "times_hist": past, "posicao_observada": "CM", "nascimento_fm": None,
                 "nacionalidade_fm": None, "historico_temporadas": [], "ultimos_jogos": [{"match_date": DAY, "team_name": time}]}, **kw)


def scout(players, games):
    """A parte da montagem que dá clube, liga e identidade a cada linha, na ordem de `snapshot.build_universe`."""
    u = E.build_market_universe(pd.DataFrame(players), pd.DataFrame(games))
    return E.own_contract(E.identity_sanity(S.attach_club_metadata(u, CLUBS), CLUBS))


# ------------------------------------------------------------------ transferência internacional não é homônimo

@pytest.mark.parametrize("nat_fm, born_fm", [("Portugal", None), (None, "1999-03-02"), ("Portugal", "1999-03-02"), ("Angola", "1999-03-02")])
def test_quem_trocou_de_pais_continua_uma_pessoa_so(nat_fm, born_fm):
    """França → Alemanha, sem nenhum jogo pelo clube antigo na base. A nacionalidade ou a data de nascimento dizem que é ele."""
    r = scout([cadastro("Martim Neto Sá", "273")], [jogos("Martim Neto Sá", "Augsburg", nacionalidade_fm=nat_fm, nascimento_fm=born_fm)])
    assert len(r) == 1 and r.iloc[0]["transfermarkt_id"] == "tm-Martim Neto Sá" and r.iloc[0]["valor_mercado_eur"] == 4e6
    assert (r.iloc[0]["clube"], r.iloc[0]["clube_pais"], r.iloc[0]["clube_liga"]) == ("Augsburg", "Germany", "Bundesliga")


def test_o_homonimo_de_verdade_continua_separado():
    """Clube de outro país E nacionalidade diferente, sem data que confirme: o Emerson do América-MG não é o Emerson Palmieri."""
    r = scout([cadastro("Emerson", "273", nacionalidade="Italy")], [jogos("Emerson", "América-MG", nacionalidade_fm="Brazil")])
    assert len(r) == 2 and sorted(r["minutos_12m"].fillna(0)) == [0, 1800]
    assert pd.isna(r.loc[r["minutos_12m"].eq(1800), "valor_mercado_eur"]).all()


def test_sem_data_nem_nacionalidade_o_nome_decide():
    """Outro país e nada para conferir: nome próprio fica ligado e marcado; nome fraco fica separado (na dúvida, duas pessoas)."""
    crowd = [cadastro(f"{a} {b}", "398") for a in ("Pedro", "Zyx") for b in (f"Sobrenome{i}" for i in range(30))]
    crowd += [cadastro(f"Nome{i} Oliveira", "398") for i in range(30)]
    for name, one in (("Khvicha Raro", True), ("Pedro Oliveira", False), ("Pedro", False)):
        r = scout(crowd + [cadastro(name, "273")], [jogos(name, "Augsburg")])
        x = r[r["nome"].eq(name)]
        assert (len(x) == 1) is one, name
        assert not one or bool(x.iloc[0]["identidade_a_confirmar"])
    r = scout(crowd + [cadastro("Pedro Oliveira", "273")], [jogos("Pedro Oliveira", "Augsburg", nacionalidade_fm="Portugal")])
    assert r["nome"].eq("Pedro Oliveira").sum() == 1                                      # a nacionalidade confere
