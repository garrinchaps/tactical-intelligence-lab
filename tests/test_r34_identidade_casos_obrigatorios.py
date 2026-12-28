"""Rodada 34 (missão forense, §4, §5 e §14) — os casos obrigatórios de identidade, clube e empréstimo, num lugar só.

A regra de fundo: na dúvida, duas pessoas separadas. Nome e nacionalidade iguais nunca bastam para juntar quando há contradição."""

import json

import numpy as np
import pandas as pd
import pytest

from src.data_lake.ids import player_core, team_core
from src.scout import engine as E
from tests.test_r34_fix_cadastro_e_jogos import IVAN, LIMA, WHO, match, person

LETTERS = {"ı": "i", "ł": "l", "ø": "o", "ß": "ss", "ç": "c", "ñ": "n", "ğ": "g", "ş": "s", "ć": "c", "č": "c", "š": "s", "ž": "z", "ą": "a", "ę": "e", "ü": "u",
           "ö": "o", "ä": "a"}
WEEKS = ("2026-10-03", "2026-10-10", "2026-10-17", "2026-10-24", "2026-10-31")


# ------------------------------------------------------------------ §4.1: letras de outras línguas
@pytest.mark.parametrize("a,b", LETTERS.items(), ids=list(LETTERS.values()))
def test_a_letra_da_lingua_e_a_do_alfabeto_comum_sao_o_mesmo_nome(a, b):
    for name in (f"Marko Be{a}ano", f"{a.upper()}arko Belano"):
        plain = name.replace(a, b).replace(a.upper(), b.upper())
        assert player_core(name) == player_core(plain) and team_core(f"{name} FK") == team_core(f"{plain} FK"), name
        for tm, fot in ((name, plain), (plain, name)):
            assert match([{"nome": tm, "clube": "Molde"}], [person("fm1", fot, "Molde")]) == ["fm1"]


def test_a_letra_diferente_de_verdade_continua_sendo_outro_nome():
    assert player_core("Marko Belano") != player_core("Marko Berano") != player_core("Marko Beano")


# ------------------------------------------------------------------ §4: ligação do cadastro com os jogos
def test_ivan_lima_do_piast_nao_se_mistura_com_o_lima_ex_benfica():
    """O caso real: "Lima" (1983) saiu do Benfica em 2014; Ivan Lima (2005) passou pelo Benfica depois e hoje joga no Piast. Mesmo sem o Ivan Lima no
    cadastro e sem a data de nascimento dele nos jogos, apelido + clube antigo não faz do Ivan o Lima."""
    lima = {**LIMA, "ultima_temporada": 2014}
    assert match([lima, IVAN], [WHO]) == [None, "fm1"] and match([lima], [WHO]) == [None] and match([{**lima, "nascimento": None}], [WHO]) == [None]
    assert match([lima], [{**WHO, "nascimento_fm": "2005-01-05"}]) == [None]
    kaiki = {"nome": "Kaiki", "clube": "Cruzeiro", "ultima_temporada": 2025}                       # o mesmo tipo de prova, com o cadastro em dia: é ele
    assert match([kaiki], [person("fm2", "Kaiki Bruno", "Como", past=["Cruzeiro"], also=["Kaiki"])]) == ["fm2"]


@pytest.mark.parametrize("tm,games,club", [("Vinicius José Paixão de Oliveira Júnior", "Vinícius Júnior", "Real Madrid"), ("Raphael Dias Belloli", "Raphael Belloli", "Barcelona")])
def test_nome_completo_e_nome_curto_so_com_o_clube_conferindo(tm, games, club):
    assert match([{"nome": tm, "clube": club}], [person("fm1", games, club)]) == ["fm1"]
    assert match([{"nome": tm, "clube": "Santos"}], [person("fm1", games, club)]) == [None]


def test_quem_mudou_de_clube_continua_o_mesmo_pelo_nome_exato():
    assert match([{"nome": "Kaiki Bruno", "clube": "Cruzeiro"}], [person("fm1", "Kaiki Bruno", "Como", past=["Cruzeiro"])]) == ["fm1"]


SAME = {"nome": "Gabriel Silva", "clube": "Santos", "nacionalidade": "Brazil"}


@pytest.mark.parametrize("who", [person("fm1", "Gabriel Silva", "Porto", nacionalidade_fm="Portugal"),                                         # país e clube diferentes
                                 person("fm1", "Gabriel Silva", "Porto", nacionalidade_fm="Brazil", born="1991-01-01"),                      # mesma nacionalidade, outra data
                                 person("fm1", "Gabriel Silva", "Porto", nacionalidade_fm="Brazil", posicao_fm="GK", posicao_observada="GK"),      # goleiro × linha
                                 person("fm1", "Gabriel Silva", "Santos", nacionalidade_fm="Brazil", born="1991-01-01")],                    # até no mesmo clube
                         ids=["país", "nascimento", "posição", "nascimento no mesmo clube"])
def test_contradicao_forte_impede_a_juncao_mesmo_com_o_nome_igual(who):
    assert match([{**SAME, "nascimento": "2004-03-02"}], [who]) == [None]


def test_dois_homonimos_da_mesma_nacionalidade_sem_outra_prova_ficam_separados():
    two = [person("fm1", "Gabriel Silva", "Porto", nacionalidade_fm="Brazil"), person("fm2", "Gabriel Silva", "Sporting", nacionalidade_fm="Brazil")]
    assert match([SAME], two) == [None] and match([SAME], two[::-1]) == [None]
    assert match([{**SAME, "clube": "Sporting"}], two) == ["fm2"]


# ------------------------------------------------------------------ §4: linhas do mercado (as quatro junções, na ordem da montagem)
def games(team, days=WEEKS):
    return json.dumps([{"match_date": d, "team_name": team} for d in days])


def line(nome, clube, **k):
    return {"nome": nome, "_core": player_core(nome), "clube": clube, "clube_tm": None, "clube_observado": True, "papel": "CM", "idade": np.nan, "nascimento": None, "nacionalidade": None,
            "minutos_12m": 900.0, "fotmob_id": np.nan, "transfermarkt_id": None, "pid": None, "ultimos_jogos": games(clube), "ultimo_jogo": WEEKS[-1], "times_hist": team_core(clube),
            "valor_mercado_eur": np.nan, "qualidade": 70.0, **k}


REG = {"minutos_12m": np.nan, "ultimos_jogos": None, "ultimo_jogo": None, "clube_observado": False, "times_hist": ""}


def merged(*rows):
    out = pd.DataFrame(list(rows))
    for f in (E.merge_club_aliases, E.merge_cross_source_duplicates, E.merge_verified_player_duplicates, E.merge_identity_gaps):
        a = f(out)
        assert len(f(a)) == len(a), f.__name__                               # repetir a etapa não junta mais ninguém
        out = a
    return out


def test_uma_pessoa_vista_por_duas_fontes_e_pelo_cadastro_vira_uma_linha():
    out = merged(line("Kaio Mendes", "Molde", fotmob_id=11.0, pid="fm11", idade=24.0), line("Kaio Mendes", "Molde", pid="kaio mendes|molde"),
                 line("Kaio Mendes", "Molde", transfermarkt_id="77", pid="tm:77", idade=24.1, valor_mercado_eur=1e6, **REG))
    assert len(out) == 1 and out["fotmob_id"].item() == 11 and out["valor_mercado_eur"].item() == 1e6


@pytest.mark.parametrize("other", [dict(clube="Porto", fotmob_id=22.0, pid="fm22", nacionalidade="Brazil", idade=30.0),                        # idades incompatíveis
                                   dict(clube="Molde", fotmob_id=22.0, pid="fm22", nacionalidade="Brazil", idade=24.0),                        # dois ids da FotMob
                                   dict(clube="Molde", papel="GK", nacionalidade="Brazil"),                                                   # goleiro × linha
                                   dict(clube="Porto", nacionalidade="Brazil", idade=24.0)],                                                  # só nome, país e idade
                         ids=["idade", "ids", "posição", "outro clube sem jogos em comum"])
def test_homonimos_do_mercado_ficam_em_duas_linhas(other):
    assert len(merged(line("Gabriel Silva", "Molde", fotmob_id=11.0, pid="fm11", nacionalidade="Brazil", idade=24.0), line("Gabriel Silva", **other))) == 2


# ------------------------------------------------------------------ §5: clube de hoje, clube antigo, dono do empréstimo
CLUBS = pd.DataFrame([{"transfermarkt_id": "1", "nome": "Clube Velho", "liga": "serie-a", "pais": "Italy", "valor_total_eur": 1e8},
                      {"transfermarkt_id": "2", "nome": "Clube Novo", "liga": "premier-league", "pais": "England", "valor_total_eur": 3e8}])
LOANS = pd.DataFrame([{"name": "Fulano", "clube": "Clube Novo", "dono": "Clube Velho"}])


def today(club, registry, loans=None, end="2028-06-30", last="2026-12-14", cid="1", nome="Fulano"):
    from src.scout.snapshot import attach_club_metadata

    u = pd.DataFrame([{"nome": nome, "clube": club, "clube_tm": registry, "clube_id": cid, "clube_observado": registry is not None and club != registry,
                       "fim_contrato": pd.Timestamp(end) if end else pd.NaT, "ultimo_jogo": last}])
    return E.own_contract(attach_club_metadata(u, CLUBS), loans).iloc[0]


def test_transferencia_o_clube_antigo_nao_decide_liga_pais_nem_contrato():
    r = today("Clube Novo", "Clube Velho")
    assert (r["clube_liga"], r["clube_pais"]) == ("premier-league", "England") and pd.isna(r["fim_contrato"]) and r["contrato_anterior"] == pd.Timestamp("2028-06-30")


def test_emprestimo_liga_do_clube_onde_joga_e_contrato_com_o_dono():
    r = today("Clube Novo", "Clube Velho", LOANS)
    assert (r["clube_liga"], r["clube_pais"], r["clube_proprietario"]) == ("premier-league", "England", "Clube Velho")
    assert r["fim_contrato"] == pd.Timestamp("2028-06-30") and "emprestado" in r["contrato_obs"]


def test_volta_do_emprestimo_devolve_o_clube_e_a_data_sem_dono_a_parte():
    """De volta ao dono (o último jogo é por ele): o vínculo é um só, com ou sem o empréstimo antigo ainda na lista."""
    for loans in (None, LOANS):
        r = today("Clube Velho", "Clube Velho", loans)
        assert (r["clube_liga"], r["clube_proprietario"], r["contrato_obs"]) == ("serie-a", "", "") and r["fim_contrato"] == pd.Timestamp("2028-06-30")


def test_varios_vinculos_o_emprestimo_que_vale_e_o_do_clube_de_hoje():
    """Dois empréstimos conhecidos (o anterior ainda na lista): só o do clube onde ele joga hoje fala do contrato; o do homônimo, nunca."""
    more = pd.DataFrame([{"name": "Fulano", "clube": "Terceiro Clube", "dono": "Clube Velho"}, *LOANS.to_dict("records"), {"name": "Beltrano", "clube": "Clube Novo", "dono": "Outro"}])
    for loans in (more, more[::-1]):
        r = today("Clube Novo", "Clube Velho", loans)
        assert r["clube_proprietario"] == "Clube Velho" and "emprestado" in r["contrato_obs"]
    sold = today("Clube Novo", "Outro Clube", LOANS)                          # o dono de hoje não é o clube do cadastro: a data é de um vínculo mais antigo
    assert pd.isna(sold["fim_contrato"]) and sold["clube_proprietario"] == "Clube Velho"


def test_dados_incompletos_viram_lacuna_e_nao_o_dado_do_clube_antigo():
    r = today("Clube Que Ninguém Cadastrou", "Clube Velho")
    assert pd.isna(r["clube_liga"]) and pd.isna(r["clube_pais"]) and pd.isna(r["fim_contrato"])
    r = today("Clube Velho", None, end=None, last=None)
    assert r["clube_liga"] == "serie-a" and pd.isna(r["fim_contrato"]) and not r["contrato_obs"]
