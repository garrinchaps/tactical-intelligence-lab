"""Rodada 34 — o cadastro escreve o nome oficial do clube ("Società Sportiva Lazio S.p.A."), os jogos "Lazio".

Desde 91a42d9 o código do clube só vale para quem continua nele, e a prova era o nome: 1.961 atletas que nunca saíram ficaram sem liga, país e contrato
do próprio clube. O nome dos jogos passa a ser aprendido com os inscritos. Na base real (execução 51824896085): 142 clubes que o nome não reconhece,
pares conferidos um a um; "Santos Laguna" × "Santos" e "Ajax" × "Jong Ajax" ficam de fora."""
import pandas as pd
import pytest

from src.scout import engine as E
from tests.test_r34_fix_transferencia_nao_e_homonimo import DAY, cadastro, jogos, scout


def lazio(n=5, prefix="Titular"):
    names = [f"{prefix} {w}" for w in ("Alfa", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf")[:n]]
    return [cadastro(x, "398") for x in names], [jogos(x, "Lazio") for x in names]


def test_nome_oficial_do_clube_e_aprendido_com_os_atletas():
    p, h = lazio()
    r = scout(p, h)
    assert len(r) == 5 and set(r["clube"]) == {"Lazio"}
    assert set(r["clube_liga"]) == {"Serie A"} and set(r["clube_pais"]) == {"Italy"} and set(r["clube_valor_total_eur"]) == {2.5e8}
    assert r["fim_contrato"].notna().all() and r["contrato_obs"].eq("").all()            # continua no clube do cadastro: o contrato é este


def test_quem_saiu_do_clube_de_nome_oficial_e_transferencia():
    """Ele jogou pela "Lazio" na base e hoje está na Alemanha: o clube do cadastro aparece nos jogos dele, com outro nome."""
    p, h = lazio()
    r = scout(p + [cadastro("Quem Saiu", "398")], h + [jogos("Quem Saiu", "Augsburg", antes=["Lazio"], nacionalidade_fm="Angola")])
    x = r[r["nome"].eq("Quem Saiu")]
    assert len(x) == 1 and x.iloc[0]["clube"] == "Augsburg" and x.iloc[0]["clube_liga"] == "Bundesliga" and pd.isna(x.iloc[0]["fim_contrato"])


def test_quem_nao_joga_ha_tempo_fica_no_mesmo_clube_dos_outros():
    """Sem jogo recente ele ficava em "Società Sportiva Lazio S.p.A." e os colegas em "Lazio": dois clubes no filtro."""
    p, h = lazio()
    r = scout(p + [cadastro("Machucado Longo", "398")], h)
    assert set(r["clube"]) == {"Lazio"}


@pytest.mark.parametrize("players, games", [
    # dois atletas só: pode ser coincidência de transferências
    ([cadastro("Caio Umbral", "398"), cadastro("Davi Doisneau", "398")], [jogos("Caio Umbral", "Augsburg"), jogos("Davi Doisneau", "Augsburg")]),
    # o clube vendeu muita gente para o mesmo lugar, mas a maioria joga em outros
    ([cadastro(f"Jogador {w}", "398") for w in ("Aa", "Bb", "Cc", "Dd", "Ee", "Ff", "Gg", "Hh")],
     [jogos(f"Jogador {w}", t) for w, t in zip(("Aa", "Bb", "Cc", "Dd", "Ee", "Ff", "Gg", "Hh"), ["Augsburg"] * 3 + ["Porto", "Braga", "Lens", "Metz", "Nice"])]),
])
def test_transferencias_em_grupo_nao_viram_o_mesmo_clube(players, games):
    r = scout(players, games)
    assert "Società Sportiva Lazio S.p.A." in set(r["clube_tm"]) and not r["clube_liga"].eq("Serie A").any()


def test_o_clube_de_destino_que_ja_tem_dono_nao_e_tomado():
    """Seis inscritos na Lazio jogam no Augsburg (que tem o próprio elenco inscrito): são emprestados ou vendidos, não o mesmo clube."""
    own = [f"Da Casa {w}" for w in ("Aa", "Bb", "Cc", "Dd", "Ee", "Ff", "Gg", "Hh")]
    out = [f"De Fora {w}" for w in ("Aa", "Bb", "Cc", "Dd", "Ee", "Ff")]
    r = scout([cadastro(x, "167") for x in own] + [cadastro(x, "398") for x in out], [jogos(x, "Augsburg") for x in own + out])
    assert set(r["clube_liga"]) == {"Bundesliga"} and set(r.loc[r["nome"].isin(out), "clube_tm"]) == {"Società Sportiva Lazio S.p.A."}


def names_of(rows):
    """[(clube do cadastro, código, time nos jogos, quantos)] → o que `played_club_names` aprende."""
    p, h = [], []
    for k, (club, code, team, n) in enumerate(rows):
        for i in range(n):
            who = f"Atleta {chr(97 + k)}{chr(97 + i // 26)}{chr(97 + i % 26)}x"
            p.append({"nome": who, "clube": club, "clube_id": code})
            h.append({"core": who, "ultimo_time": team, "ultimo_jogo": DAY})
    p = pd.DataFrame(p)
    return E.played_club_names(p, pd.DataFrame(h), p["nome"])


def test_os_pares_da_base_real():
    """Contagens da execução 51824896085: certos e armadilhas."""
    real = [("Società Sportiva Lazio S.p.A.", "398", "Lazio", 19), ("Società Sportiva Lazio S.p.A.", "398", "Pisa", 3), ("Red Star Belgrade", "159", "Crvena Zvezda", 23),
            ("Red Star Belgrade", "159", "Kasimpasa S.K.", 4), ("Stade Reims", "1421", "Reims", 7), ("Stade Reims", "1421", "Metz", 3), ("Metz", "347", "Reims", 6),
            ("Santos Laguna", "2036", "Santos", 21), ("Santos FC", "221", "Santos", 38),
            ("Ajax Amsterdam", "610", "Ajax", 15), ("Ajax Amsterdam", "610", "Jong Ajax", 12), ("Real Sociedad", "681", "Real Sociedad", 14),
            ("Real Sociedad", "681", "Real Sociedad II", 11), ("Clube Pequeno", "9", "Outro Time", 4)]
    assert names_of(real) == {"398": "Lazio", "159": "Crvena Zvezda", "1421": "Reims", "610": "Ajax"}


def test_empate_no_topo_ou_selecao_nao_ensina_nome():
    assert names_of([("Clube Oficial Extenso", "1", "Alfa", 6), ("Clube Oficial Extenso", "1", "Beta", 6)]) == {}
    assert names_of([("Al Sadd Sports Club Doha", "2", "Qatar", 9)]) == {}


def test_quem_chega_ao_clube_de_nome_oficial_recebe_a_liga_dele():
    p, h = lazio()
    r = scout(p + [cadastro("Quem Chegou", "167")], h + [jogos("Quem Chegou", "Lazio", antes=["Augsburg"])])
    x = r[r["nome"].eq("Quem Chegou")].iloc[0]
    assert (x["clube"], x["clube_liga"], x["clube_pais"]) == ("Lazio", "Serie A", "Italy")
