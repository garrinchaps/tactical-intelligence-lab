"""Revisão do ChatGPT no PR #52, P2-5: a deduplicação do xG juntava por adversário + 1 dia só. Duas partidas
DIFERENTES contra o mesmo adversário em dias seguidos (ida e volta, outra competição) podiam virar uma; e a fonte que
ficava era a primeira da ordenação. A chave agora é a partida: adversário + mando + placar + data ±1 dia, fonte por
prioridade explícita e a lista das fontes juntadas preservada."""

from src.data_hub.db import DataHubDB
from src.ui import understat_tabs as UT


def _db(tmp_path, rows, xg):
    db = DataHubDB(db_path=tmp_path / "x.db", schema_path="database/schema.sql")
    with db.connect() as conn:
        for mid, d, comp, h, a, hs, as_, src in rows:
            conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, "
                         "away_team_name, home_score, away_score, data_level, data_source) VALUES (?,?,?,'2025',?,?,?,?,"
                         "'BOXSCORE',?)", (mid, d, comp, h, a, hs, as_, src))
        for (mid, team), v in xg.items():
            conn.execute("INSERT INTO match_team_stats (match_id, team_name, stat_key, value) VALUES (?,?,'xg',?)",
                         (mid, team, v))
    return db


def _both(mid, a, b, x=1.0, y=0.5):
    return {(mid, a): x, (mid, b): y}


def test_duas_partidas_contra_o_mesmo_adversario_em_dias_seguidos(tmp_path):
    rows = [(1, "2025-08-10", "Copa", "Cruzeiro", "Bahia", 1, 0, "espn"),
            (2, "2025-08-11", "Brasileirão", "Bahia", "Cruzeiro", 2, 2, "espn")]       # outra partida (mando trocado)
    db = _db(tmp_path, rows, {**_both(1, "Cruzeiro", "Bahia"), **_both(2, "Bahia", "Cruzeiro")})
    assert len(UT.club_xg_base(db, ["Cruzeiro"])) == 2


def test_mesmo_mando_mas_placar_diferente_sao_duas(tmp_path):
    rows = [(1, "2025-08-10", "Copa", "Cruzeiro", "Bahia", 1, 0, "espn"),
            (2, "2025-08-11", "Brasileirão", "Cruzeiro", "Bahia", 3, 1, "fotmob")]
    db = _db(tmp_path, rows, {**_both(1, "Cruzeiro", "Bahia"), **_both(2, "Cruzeiro", "Bahia")})
    assert len(UT.club_xg_base(db, ["Cruzeiro"])) == 2


def test_mesma_partida_de_duas_fontes_fica_uma_com_prioridade_e_procedencia(tmp_path):
    rows = [(1, "2025-08-10", "Brazil Serie A", "Cruzeiro", "Bahia", 1, 0, "fotmob"),
            (2, "2025-08-11", "Brasileirão", "Cruzeiro", "Bahia", 1, 0, "espn")]          # fuso: dia seguinte
    db = _db(tmp_path, rows, {**_both(1, "Cruzeiro", "Bahia", 1.7, 0.7), **_both(2, "Cruzeiro", "Bahia", 1.8, 0.6)})
    out = UT.club_xg_base(db, ["Cruzeiro"])
    assert len(out) == 1
    r = out.iloc[0]
    assert r["fonte"] == "espn" and (r["xg_pro"], r["xg_contra"]) == (1.8, 0.6)     # ESPN/Opta antes da FotMob
    assert r["fontes"] == "espn + fotmob"


def test_tres_jogos_em_dias_seguidos_nao_encadeiam(tmp_path):
    """d, d+1, d+2 contra o mesmo adversário, mesmo mando e placar: d e d+1 podem ser a mesma partida; d+2 está a 2
    dias da 1ª e não pode ser engolida por "encadear" a diferença de 1 dia."""
    rows = [(1, "2025-08-10", "A", "Cruzeiro", "Bahia", 1, 0, "espn"),
            (2, "2025-08-11", "A", "Cruzeiro", "Bahia", 1, 0, "fotmob"),
            (3, "2025-08-12", "B", "Cruzeiro", "Bahia", 1, 0, "openplay")]
    xg = {**_both(1, "Cruzeiro", "Bahia"), **_both(2, "Cruzeiro", "Bahia"), **_both(3, "Cruzeiro", "Bahia")}
    assert len(UT.club_xg_base(_db(tmp_path, rows, xg), ["Cruzeiro"])) == 2


# 2ª conferência do ChatGPT: partidas DIFERENTES, mesma data, adversário, mando e placar, competições diferentes.
def test_mesmo_dia_mando_placar_mas_competicoes_diferentes_sao_duas(tmp_path):
    rows = [(1, "2025-08-10", "Copa do Brasil", "Cruzeiro", "Bahia", 1, 0, "espn"),
            (2, "2025-08-10", "Brasileirão", "Cruzeiro", "Bahia", 1, 0, "fotmob")]
    db = _db(tmp_path, rows, {**_both(1, "Cruzeiro", "Bahia"), **_both(2, "Cruzeiro", "Bahia")})
    assert len(UT.club_xg_base(db, ["Cruzeiro"])) == 2


def test_mesma_fonte_com_competicoes_diferentes_sao_duas(tmp_path):
    """Uma fonte não duplica a própria partida: mesma fonte + competição diferente = partidas diferentes, mesmo com
    grafia fora da tabela canônica."""
    rows = [(1, "2025-08-10", "Torneio Regional X", "Cruzeiro", "Bahia", 1, 0, "espn"),
            (2, "2025-08-11", "Copa Amistosa Y", "Cruzeiro", "Bahia", 1, 0, "espn")]
    db = _db(tmp_path, rows, {**_both(1, "Cruzeiro", "Bahia"), **_both(2, "Cruzeiro", "Bahia")})
    assert len(UT.club_xg_base(db, ["Cruzeiro"])) == 2


def test_grafias_diferentes_da_mesma_competicao_continuam_juntando(tmp_path):
    rows = [(1, "2025-08-10", "Brazil Serie A", "Cruzeiro", "Bahia", 1, 0, "fotmob"),
            (2, "2025-08-10", "Campeonato Brasileiro Série A", "Cruzeiro", "Bahia", 1, 0, "espn")]
    db = _db(tmp_path, rows, {**_both(1, "Cruzeiro", "Bahia"), **_both(2, "Cruzeiro", "Bahia")})
    out = UT.club_xg_base(db, ["Cruzeiro"])
    assert len(out) == 1 and out.iloc[0]["fontes"] == "espn + fotmob"
