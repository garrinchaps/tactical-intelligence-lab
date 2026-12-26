"""Rodada 34 — a função do jogador nas notas é lida com o MESMO leitor da Escalação (`src/squad/positions.py`).

Sondagem 51716064241 na base real: 34 mil titulares da ESPN (1 em cada 4) sem função nas notas. O cálculo lia as posições com
`formations.natural_role`, que não conhece os códigos da ESPN: "F" (a vaga 9), "CM-L", "CD", "CF-R" ficavam sem função, e o
volante do 4-2-3-1 ("LM"/"RM") virava ponta. (É só 4% das 779 mil atuações sem função; o resto é banco e escalação ausente.)"""

import pandas as pd
import pytest

from src.scout import evaluation as EV
from src.squad import positions as PS

LINEUPS = {   # desenho → código da ESPN → função de verdade
    "4-2-3-1": {"G": "GK", "RB": "RB", "CD-R": "CB", "CD-L": "CB", "LB": "LB", "RM": "DM", "LM": "DM", "AM-R": "RW", "AM": "AM",
                "AM-L": "LW", "F": "ST"},
    "4-3-3": {"G": "GK", "RB": "RB", "CD-R": "CB", "CD-L": "CB", "LB": "LB", "RM": "CM", "CM": "CM", "LM": "CM", "RF": "RW",
              "F": "ST", "LF": "LW"},
    "4-4-2": {"G": "GK", "RB": "RB", "CD-R": "CB", "CD-L": "CB", "LB": "LB", "RM": "RM", "CM-R": "CM", "CM-L": "CM", "LM": "LM",
              "CF-R": "ST", "CF-L": "ST"},
    "3-4-1-2": {"G": "GK", "CD-R": "CB", "CD": "CB", "CD-L": "CB", "RM": "RWB", "CM-R": "CM", "CM-L": "CM", "LM": "LWB",
                "AM": "AM", "CF-R": "ST", "CF-L": "ST"},
}
NAMES = ["Abelardo", "Benicio", "Caetano", "Damiao", "Eliseu", "Fausto", "Genaro", "Horacio", "Inacio", "Justino", "Leonel"]


def _xi(form, first="Joao"):
    """{nome: código} com nomes diferentes de verdade (o núcleo do nome descarta letra solta)."""
    return {f"{first} {n}": c for n, c in zip(NAMES, LINEUPS[form])}


def _want(form, first="Joao"):
    return {n: LINEUPS[form][c] for n, c in _xi(form, first).items()}


def _db(tmp_path, games):
    """`games`: [(id, fonte, mandante, visitante, {time: (desenho, {jogador: posição})})] — todos com 90 minutos."""
    from src.data_hub.db import DataHubDB

    db = DataHubDB(db_path=tmp_path / "p.db", schema_path="database/schema.sql")
    with db.connect() as conn:
        for i, (mid, src, home, away, sides) in enumerate(games):
            conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name,"
                         " home_score, away_score, data_level, data_source) VALUES (?,?,'Liga','2026',?,?,1,0,'BOXSCORE',?)",
                         (mid, f"2026-03-{i + 1:02d}", home, away, src))
            for team, (form, xi) in sides.items():
                for name, pos in xi.items():
                    conn.execute("INSERT INTO match_lineups (match_id, team_name, player_name, position, is_starter, formation) "
                                 "VALUES (?,?,?,?,?,?)", (mid, team, name, pos, int(pos != "SUB"), form))
                    conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, stats_json) "
                                 "VALUES (?,?,?,?,90,'{\"totalGoals\": 0}')", (mid, team, name, ""))
    return db


@pytest.mark.parametrize("form", sorted(LINEUPS))
def test_codigo_da_espn_vira_a_funcao_do_desenho(tmp_path, form):
    rival = "4-4-2" if form != "4-4-2" else "4-2-3-1"     # o desenho do rival não pode mudar a leitura deste time
    db = _db(tmp_path, [(500_000_001, "espn", "Aurora", "Boreal", {"Aurora": (form, _xi(form)),
                                                                 "Boreal": (rival, _xi(rival, "Pedro"))})])
    g = EV.player_games(db, since="2026-01-01").set_index("player_name")["role"].to_dict()
    assert g == {**_want(form), **_want(rival, "Pedro")}


def test_leitura_das_notas_igual_a_da_escalacao(tmp_path):
    first = ["Joao", "Pedro", "Mateus", "Tiago"]
    games = [(500_000_010 + i, "espn", "Aurora", "Boreal", {"Aurora": (f, _xi(f, first[i]))}) for i, f in enumerate(LINEUPS)]
    g = EV.player_games(_db(tmp_path, games), since="2026-01-01").set_index("player_name")["role"].to_dict()
    lu = pd.DataFrame([{"match_id": mid, "data": f"2026-03-{i + 1:02d}", "jogador": n, "pos": p, "formation": form, "titular": 1}
                       for i, (mid, _s, _h, _a, sides) in enumerate(games) for form, xi in sides.values() for n, p in xi.items()])
    assert len(g) == 44 and g == PS.resolve_lineups(lu).set_index("jogador")["papel"].to_dict()


def test_ponta_que_ficou_na_outra_fonte_ainda_define_o_desenho(tmp_path):
    """O mesmo jogo na FotMob e na ESPN: de cada atleta fica a linha com mais números. Se os pontas ficarem na FotMob, os
    volantes que só existem na ESPN continuam volantes — quem diz o desenho é a escalação inteira, não a linha que sobrou."""
    db = _db(tmp_path, [(500_000_001, "espn", "Aurora", "Boreal", {"Aurora": ("4-2-3-1", _xi("4-2-3-1"))}),
                        (12_000_000_001, "fotmob", "Aurora", "Boreal", {"Aurora": ("4-2-3-1", {"Joao Horacio": "RW", "Joao Justino": "LW"})})])
    with db.connect() as conn:
        conn.execute("UPDATE matches SET match_date = '2026-03-01'")
        conn.execute("UPDATE match_player_stats SET stats_json = '{\"totalGoals\": 0, \"xg\": 0.1, \"xa\": 0.1}' WHERE match_id > 12000000000")
    g = EV.player_games(db, since="2026-01-01").set_index("player_name")
    assert g.loc["Joao Horacio", "src"] == g.loc["Joao Justino", "src"] == "fotmob" and len(g) == 11
    assert g["role"].to_dict() == _want("4-2-3-1")


def test_posicao_so_do_setor_continua_sem_funcao(tmp_path):
    """"F", "M" e "D" genéricos (outras fontes) dizem só o setor: não viram centroavante, meia nem zagueiro. Banco também não.
    E "LM" de outra fonte é o meia aberto, não o volante do desenho da ESPN."""
    xi = {"Joao Abelardo": "F", "Joao Benicio": "M", "Joao Caetano": "D", "Joao Damiao": "SUB", "Joao Eliseu": "G", "Joao Fausto": "LM",
          "Joao Genaro": "AM-R"}
    db = _db(tmp_path, [(100_000_001, "api_football", "Aurora", "Boreal", {"Aurora": ("4-2-3-1", xi)})])
    g = EV.player_games(db, since="2026-01-01").set_index("player_name")["role"].to_dict()
    assert g == {"Joao Abelardo": "", "Joao Benicio": "", "Joao Caetano": "", "Joao Damiao": "", "Joao Eliseu": "GK",
                 "Joao Fausto": "LM", "Joao Genaro": "RW"}


def test_o_leitor_novo_nunca_sabe_menos_que_o_antigo():
    from src.squad.formations import SUBPOS_ROLE

    exact = {k: r for k, r in SUBPOS_ROLE.items() if not r.endswith("?")}
    for src in ("", "fotmob", "statsbomb"):
        got = {k: PS.classify(k, src) for k in exact}
        assert {k: r for k, (r, ok) in got.items() if ok} == exact


# ------------------------------------------------------------------------------------ o histórico do Scout, com o mesmo leitor
@pytest.fixture()
def na_pasta(tmp_path, monkeypatch):
    from pathlib import Path

    from src.analytics import opponent_strength as OS

    monkeypatch.chdir(tmp_path)                                       # o Elo fica guardado em data/processed da pasta atual
    (tmp_path / "database").symlink_to(Path(__file__).resolve().parents[1] / "database")
    OS._CACHE.clear()
    return tmp_path


def _seen(db, days=1825):
    """{jogador: posição observada} do histórico do Scout, com o código da ESPN também nos números (como a fonte grava)."""
    from src.scout import engine as E

    with db.connect() as conn:
        conn.execute("UPDATE match_player_stats SET position = (SELECT position FROM match_lineups l WHERE l.match_id = match_player_stats.match_id "
                     "AND l.player_name = match_player_stats.player_name)")
    h = E.load_player_history(db, days=days)
    return h.set_index("nome_observado")["posicao_observada"].to_dict()


@pytest.mark.parametrize("form", sorted(LINEUPS))
def test_o_scout_le_o_codigo_da_espn_pelo_desenho_como_os_rankings(na_pasta, form):
    """O volante do 4-2-3-1 ("LM"/"RM") entrava no mercado como meia aberto; com 3 zagueiros, o ala também."""
    rival = "4-4-2" if form != "4-4-2" else "4-2-3-1"
    db = _db(na_pasta, [(500_000_001, "espn", "Aurora", "Boreal", {"Aurora": (form, _xi(form)), "Boreal": (rival, _xi(rival, "Pedro"))})])
    assert _seen(db) == {**_want(form), **_want(rival, "Pedro")}


def test_posicao_que_veio_da_outra_fonte_nao_perde_o_desenho(na_pasta):
    """A FotMob não diz a posição de quem entrou do banco; quando a ESPN completa, "LM" continua sendo o volante do 4-2-3-1 dela."""
    names = _xi("4-2-3-1")
    fot = {n: "" for n in names}
    db = _db(na_pasta, [(500_000_001, "espn", "Aurora", "Boreal", {"Aurora": ("4-2-3-1", names)}),
                        (12_000_000_001, "fotmob", "Aurora", "Boreal", {"Aurora": ("4-2-3-1", fot)})])
    with db.connect() as conn:
        conn.execute("UPDATE matches SET match_date = '2026-03-01'")
        conn.execute("UPDATE match_player_stats SET stats_json = '{\"xg\": 0.1, \"xa\": 0.1, \"accurate_passes\": 9}' WHERE match_id > 12000000000")
    assert _seen(db) == _want("4-2-3-1")


@pytest.mark.parametrize("code, role", [("SW", "CB"), ("RCF", "ST"), ("LCF", "ST"), ("RCM", "CM"), ("LCM", "CM")])
def test_codigos_raros_da_espn(code, role):
    """67 atuações da base real (sondagem 51721386870) com "SW", "RCF" ou "RCM" ficavam sem função."""
    assert PS.classify(code, "espn") == (role, True)
