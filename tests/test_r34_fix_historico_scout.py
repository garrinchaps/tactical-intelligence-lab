"""Rodada 34 — o histórico do Scout (`engine.load_player_history`, base da nota e dos 4 motores) tinha a mesma causa das 64.511 atuações
contadas em dobro nos Rankings (sondagem 51719040798): a partida e o clube eram reconhecidos pelo NOME.

- clube escrito de outro jeito ("AZ" na FotMob, "AZ Alkmaar" na ESPN): o atleta virava duas pessoas com o jogo inteiro em cada uma;
- nomes iguais: ficava a linha com mais números escritos, a da ESPN, e a nota da FotMob sumia;
- força do adversário: nome que não batia com o da partida era lido como MANDANTE, e quem jogava fora recebia a força do próprio time."""

import json
from pathlib import Path
from zlib import crc32

import pandas as pd
import pytest

from src.analytics import opponent_strength as OS
from src.data_lake.ids import player_core
from src.scout import engine as E
from tests.test_r34_fix_partida_repetida import ES, FM, base, match, squad

DAYS = ["2026-09-05", "2026-09-12", "2026-09-19"]


@pytest.fixture(autouse=True)
def _sem_elo_guardado(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)                                       # o Elo fica guardado em data/processed da pasta atual
    (tmp_path / "database").symlink_to(Path(__file__).resolve().parents[1] / "database")
    OS._CACHE.clear()


def scout(tmp_path, matches, ids=True):
    """O histórico do Scout sobre a base; a FotMob traz o id do atleta em cada atuação, a ESPN não."""
    db = base(tmp_path, matches)
    fot = {m["mid"] for m in matches if m["src"] == "fotmob"}
    with db.connect() as conn:
        for rowid, name, stats, mid in conn.execute("SELECT rowid, player_name, stats_json, match_id FROM match_player_stats").fetchall():
            if ids and mid in fot:
                s = {**json.loads(stats), "fotmob_id": crc32(name.encode())}
                conn.execute("UPDATE match_player_stats SET stats_json = ? WHERE rowid = ?", (json.dumps(s), rowid))
    return E.load_player_history(db, days=1825)


def both(names, **k):
    """Os 3 jogos nas duas fontes: FotMob com nota, ESPN com todos os números escritos."""
    fot = [match(1 + 2 * i, "fotmob", *FM, day=d, rating=7.1) for i, d in enumerate(DAYS)]
    return fot + [match(2 + 2 * i, "espn", *names, day=d, season="2026", rich=True, **k) for i, d in enumerate(DAYS)]


@pytest.mark.parametrize("names", [FM, ES], ids=["mesmos nomes", "outros nomes"])
def test_uma_pessoa_um_jogo_e_a_nota_da_fotmob(tmp_path, names):
    h = scout(tmp_path, both(names))
    assert len(h) == 22 and h["pid"].str.startswith("fm").all()
    assert (h["jogos"] == 3).all() and (h["minutos"] == 270).all() and (h["minutos_12m"] == 270).all()
    assert h["rating_12m"].notna().all() and h["rating_media"].notna().all()


def test_o_jogo_so_da_espn_continua_na_mesma_pessoa(tmp_path):
    """A FotMob fechou em dezembro de 2026: o jogo novo só vem da ESPN, com o outro nome do clube e a temporada "2026"."""
    h = scout(tmp_path, [*both(ES), match(9, "espn", *ES, day="2026-12-20", season="2026", rich=True, score=(0, 0))])
    assert len(h) == 22 and (h["jogos"] == 4).all() and (h["minutos"] == 360).all()
    assert set(h["ultimo_time"]) == set(ES)                            # um nome por clube: o mais usado (4 jogos da ESPN × 3 da FotMob)
    assert set(h["times_hist"]) == {"az|az alkmaar", "psv|psv eindhoven"}                     # o cadastro pode usar qualquer das grafias
    seasons = h["historico_temporadas"].map(lambda s: s if isinstance(s, list) else json.loads(s))
    assert all([t["temporada"] for t in s] == ["2026-2027"] for s in seasons)


def test_a_ordem_das_linhas_nao_muda_o_resultado(tmp_path):
    """A consulta não pede ordem ao banco: um índice novo ou uma coluna a mais mudava a ordem das pessoas e quem ganhava os empates."""
    ms = [*both(ES), match(9, "espn", *ES, day="2026-12-20", season="2026", rich=True, score=(0, 0))]
    with base(tmp_path, ms).connect() as conn:
        raw = pd.read_sql_query("SELECT p.match_id, p.team_name, p.player_name, p.position, p.minutes, p.rating, p.stats_json, m.match_date, "
                                "m.season_name, m.competition_name, m.home_team_name, m.away_team_name, m.home_score, m.away_score "
                                "FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id", conn)
    raw["_core"] = raw["player_name"].map(player_core)
    a, b = (E._one_match_once(r.reset_index(drop=True))[0] for r in (raw, raw.sample(frac=1, random_state=5)))
    pd.testing.assert_frame_equal(a, b)


def test_quem_so_a_outra_fonte_lista_nao_se_perde(tmp_path):
    full = squad("Alkmaar")
    fot = [match(1 + 2 * i, "fotmob", *FM, day=d, rating=7.1, hx=full[:10]) for i, d in enumerate(DAYS)]
    h = scout(tmp_path, fot + [match(2 + 2 * i, "espn", *ES, day=d, season="2026", rich=None) for i, d in enumerate(DAYS)])
    assert len(h) == 22 and (h["minutos"] == 270).all()


def test_mesmo_nome_em_clubes_diferentes_no_mesmo_dia_sao_duas_pessoas(tmp_path):
    ms = [match(1, "fotmob", *FM, rating=7.0), match(2, "fotmob", "Santos", "Bahia", comp="Brasileirão Série A", season="2026", rating=6.0,
                                                    hx=[squad("Alkmaar")[0], *squad("Santista")[1:]], ax=squad("Baiano"))]
    h = scout(tmp_path, ms, ids=False)
    same = h[h["nome_observado"] == squad("Alkmaar")[0]]
    assert int(same["jogos"].sum()) == 2


# ------------------------------------------------------------------ força do adversário
def _league(tmp_path):
    """O Forte ganha 6 jogos, o Fraco perde 6; depois Fraco (casa) × Forte (fora)."""
    rows = [match(10 + i, "fotmob", "Forte", f"Time {i}", day=f"2026-08-{10 + i}", score=(3, 0), hx=squad("Forte"), ax=squad(f"T{chr(97 + i)}x"))
            for i in range(6)]
    rows += [match(20 + i, "fotmob", "Fraco", f"Rival {i}", day=f"2026-08-{10 + i}", score=(0, 3), hx=squad("Fraco"), ax=squad(f"R{chr(97 + i)}x"))
             for i in range(6)]
    return base(tmp_path, [*rows, match(99, "fotmob", "Fraco", "Forte", day="2026-09-05", hx=squad("Fraco"), ax=squad("Forte"))])


@pytest.fixture
def league(tmp_path):
    return _league(tmp_path)


def test_quem_joga_fora_com_outro_nome_recebe_a_forca_do_rival(league):
    ok = OS.opponent_strength_for_matches(league, [(99, "Fraco"), (99, "Forte")])
    alias = OS.opponent_strength_for_matches(league, [(99, "Fraco"), (99, "Potencia Atletica")])        # o nome que a fonte usa nos atletas
    assert ok[(99, "Forte")]["ajuste"] < 0 < ok[(99, "Fraco")]["ajuste"]
    assert alias[(99, "Potencia Atletica")] == ok[(99, "Forte")] and alias[(99, "Fraco")] == ok[(99, "Fraco")]


def test_nome_que_nao_da_para_situar_fica_sem_adversario(league):
    out = OS.opponent_strength_for_match(league, 99, "Outro Clube")
    assert out["adversario"] is None and out["ajuste"] == 0.0 and out["nivel"] is None


def test_o_scout_ajusta_a_nota_pelo_rival_certo(tmp_path):
    """Os atletas do Forte estão gravados com outro nome do clube: a nota deles contra o Fraco cai, não sobe."""
    db = _league(tmp_path)
    with db.connect() as conn:
        conn.execute("UPDATE match_player_stats SET rating = 7.0")
        conn.execute("UPDATE match_player_stats SET team_name = 'Potencia Atletica' WHERE match_id = 99 AND team_name = 'Forte'")
    h = E.load_player_history(db, days=1825)
    games = h.loc[h["nome_observado"] == squad("Forte")[0], "ultimos_jogos"]
    last = [g for s in games for g in (s if isinstance(s, list) else json.loads(s)) if g["match_date"][:10] == "2026-09-05"]
    assert len(last) == 1 and last[0]["rating_ajustada"] < 7.0


def test_a_nota_do_jogo_pergunta_a_forca_dos_dois_times_juntos():
    """Com um time só, o nome de outra grafia não tem como ser situado; com os dois, o que sobra é o outro lado."""
    src = (Path(__file__).resolve().parents[1] / "src/analytics/rating_box.py").read_text(encoding="utf-8")
    assert "opponent_strength_for_matches(db, [(int(match_id), " in src
