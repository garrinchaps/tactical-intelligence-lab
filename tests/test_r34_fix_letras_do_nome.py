"""Rodada 34 — "Anıl Yiğit Çınar" (cadastro) e "Anil Yigit Cinar" (FotMob) são o mesmo nome.

Comparação das notas antes × depois na base real (execução 51801964341, "Quem perdeu os minutos do ano"): Çınar tinha 1.104 minutos no Fatih
Karagümrük e ficou sem nenhum; outra linha do mesmo clube, com o nome sem as letras turcas, levou os 1.104. O NFKD separa o acento da letra
(ğ = g + acento), mas ı, ł, ø, đ, ð, ß, æ, œ, þ e ə são letras inteiras: a normalização as trocava por ESPAÇO ("an yigit nar", "y lmaz",
"degaard", "stanis aw"), e as grafias com e sem elas viravam pessoas (e clubes) diferentes."""

import pandas as pd
import pytest

from src.data_lake.ids import norm, player_core, team_core
from src.scout import engine as E
from tests.test_r34_fix_atleta_duas_grafias import registry, season, store  # noqa: F401
from tests.test_r34_fix_historico_scout import _sem_elo_guardado  # noqa: F401

NAMES = [("Anıl Yiğit Çınar", "Anil Yigit Cinar"), ("Martin Ødegaard", "Martin Odegaard"), ("Stanisław Lewandowski", "Stanislaw Lewandowski"),
         ("Đorđe Petrović", "Dorde Petrovic"), ("Gylfi Sigurðsson", "Gylfi Sigurdsson"), ("Pascal Groß", "Pascal Gross"),
         ("Þórir Helgason", "Thorir Helgason"), ("Kasper Læsø", "Kasper Laeso"), ("İlkay Gündoğan", "Ilkay Gundogan"), ("ŁUKASZ FABIAŃSKI", "Lukasz Fabianski"),
         ("Ramil Şeydayev Əliyev", "Ramil Seydayev Aliyev")]
CLUBS = [("Kasımpaşa", "Kasimpasa"), ("Brøndby IF", "Brondby"), ("Śląsk Wrocław", "Slask Wroclaw"), ("Bodø/Glimt", "Bodo/Glimt"), ("Widzew Łódź", "Widzew Lodz"),
         ("Lillestrøm SK", "Lillestrom"), ("FC København", "FC Kobenhavn")]


@pytest.mark.parametrize("a,b", NAMES)
def test_o_mesmo_atleta_com_e_sem_as_letras_da_lingua(a, b):
    assert player_core(a) == player_core(b) == b.lower()


@pytest.mark.parametrize("a,b", CLUBS)
def test_o_mesmo_clube_com_e_sem_as_letras_da_lingua(a, b):
    assert team_core(a) == team_core(b)


@pytest.mark.parametrize("name", ["São Paulo FC", "Köln", "N'Golo Kanté", "Atlético-MG", "Saint-Étienne", "Jr. Mwepu", "Ñúñez", "Al–Nassr", "O’Brien", "2ª Divisão"])
def test_os_outros_nomes_nao_mudam(name):
    before = {"São Paulo FC": "sao paulo fc", "Köln": "koln", "N'Golo Kanté": "n'golo kante", "Atlético-MG": "atletico-mg", "Saint-Étienne": "saint-etienne",
              "Jr. Mwepu": "jr mwepu", "Ñúñez": "nunez", "Al–Nassr": "al nassr", "O’Brien": "o brien", "2ª Divisão": "2a divisao"}
    assert norm(name) == before[name]


def _folds():
    from src.data_hub import search
    from src.data_hub.sources import espn_commentary as C
    from src.intelligence import query_understanding as Q
    from src.intelligence.agents import query
    from src.recruitment import market_intel as M
    from src.squad import matchday

    return {"busca": search.norm, "escalação": matchday._fold, "narração (atleta)": C._fold, "narração (clube)": lambda x: " ".join(sorted(C._tokens(x))),
            "pergunta": Q.norm, "pedido de reforço": query.fold, "registro de mercado": M._fold}


@pytest.mark.parametrize("where", list(_folds()))
def test_quem_compara_nomes_noutras_partes_do_app_usa_a_mesma_regra(where):
    fold = _folds()[where]
    for a, b in NAMES:
        assert fold(a) == fold(b), f"{where}: {a}"


def test_a_busca_acha_o_nome_escrito_sem_a_letra():
    from src.recruitment.opportunities import find_named

    u = pd.DataFrame({"nome": ["Martin Ødegaard", "Outro Atleta"], "clube": ["Arsenal", "Outro"], "papel": ["AM", "ST"], "minutos_12m": [2000, 1000]})
    assert find_named(u, "odegaard") == 0


@pytest.mark.parametrize("fot,tm", [("Anil Yigit Cinar", "Anıl Yiğit Çınar"), ("Anıl Yiğit Çınar", "Anil Yigit Cinar")])
def test_o_atleta_do_cadastro_recebe_os_proprios_jogos(tmp_path, registry, fot, tm):  # noqa: F811
    registry.append(tm)
    tmk = pd.DataFrame([{"nome": tm, "clube": "AZ Alkmaar", "posicao": "Goalkeeper", "funcao": "Goalkeeper", "nascimento": "1999-03-11", "nacionalidade": "Turkey",
                         "transfermarkt_id": "77", "valor_mercado_eur": 1e6}])
    u = E.build_market_universe(tmk, E.load_player_history(store(tmp_path, season(fot, fot)), days=1825))
    me = u[u["nome"].isin([fot, tm])]
    assert len(me) == 1 and me["minutos"].item() == 540 and me["transfermarkt_id"].item() == "77"


@pytest.mark.parametrize("current", [True, False])
def test_a_fotografia_guardada_com_o_nome_antigo_continua_achando_o_atleta(tmp_path, monkeypatch, current):
    """A fotografia do Scout guarda o nome já normalizado; até ela ser refeita, quem tem essas letras não pode sumir da busca."""
    from src.scout import snapshot as S

    files = [tmp_path / "scout_universe_v33.pkl", tmp_path / "scout_universe_v32.pkl"]
    u = pd.DataFrame({"nome": ["Anıl Yiğit Çınar", "Kaio Jorge"], "_core": ["an yigit nar", "kaio jorge"], "clube": ["Fatih Karagümrük", "Cruzeiro"], "papel": ["ST", "ST"],
                      "pid": ["fm1", "fm2"], "minutos_12m": [1104, 2000]})
    pd.to_pickle({"universe": u, "clubs": None, "identidade": S.IDENTITY_VERSION}, files[0 if current else 1])
    monkeypatch.setattr(S, "SNAP_PATH", files[0])
    monkeypatch.setattr(S, "newest_old", lambda: files[1])
    monkeypatch.setattr(S, "_in_ui", lambda: True)
    got = S.load()["universe"]
    assert got["_core"].tolist() == ["anil yigit cinar", "kaio jorge"]
