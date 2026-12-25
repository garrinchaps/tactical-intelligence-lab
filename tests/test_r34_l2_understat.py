"""Rodada 34 · L2 — aba do Understat só com dado guardado; nada do histórico é apagado; match_picker removido."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.ui import understat_tabs as UT

ROOT = Path(__file__).resolve().parents[1]


class _FakeLake:
    def __init__(self, tables):
        self.tables = tables

    def exists(self, name):
        return name in self.tables

    def read(self, name):
        return self.tables[name].copy()


def test_aba_some_sem_dado_e_fica_com_dado():
    labels = ["A", "B", "📈 Temporada (Understat)"]
    assert UT.tabs_with_optional(labels, "📈 Temporada (Understat)", False) == ["A", "B"]
    assert UT.tabs_with_optional(labels, "📈 Temporada (Understat)", True) == labels


def test_partidas_do_clube_so_do_proprio_clube():
    u = pd.DataFrame({"mandante": ["Arsenal", "Chelsea", "Lyon"], "visitante": ["Chelsea", "Arsenal", "Nice"],
                      "xg_mandante": [1.0, 2.0, 0.5], "xg_visitante": [0.3, 1.1, 0.2], "temporada": ["2024"] * 3,
                      "data": ["2024-08-01", "2024-09-01", "2024-09-02"]})
    lake = _FakeLake({"us_partidas": u})
    assert len(UT.club_matches(["Arsenal"], lake=lake)) == 2
    assert UT.club_matches(["Real Madrid"], lake=lake).empty                     # sem partidas → aba escondida
    assert UT.club_matches([], lake=lake).empty
    assert UT.club_matches(["Arsenal"], lake=_FakeLake({})).empty                 # lake sem a tabela → escondida
    assert len(lake.read("us_partidas")) == 3                                    # nada foi apagado


def test_jogador_sem_resolver_ou_sem_tabela_nao_mostra_aba():
    assert UT.player_rows(["X"], "Arsenal", resolver=None, frame=pd.DataFrame({"nome": ["X"]})).empty
    assert UT.player_rows(["X"], "Arsenal", resolver=lambda *a, **k: 1 / 0, frame=pd.DataFrame({"nome": ["X"]})).empty
    hit = UT.player_rows(["X"], "Arsenal", resolver=lambda f, n, c, expected_age=None: f,
                         frame=pd.DataFrame({"nome": ["X"], "temporada": ["2024"]}))
    assert len(hit) == 1


def test_aviso_diz_que_a_fonte_esta_fora_e_que_sao_dados_guardados():
    assert "fora do ar" in UT.NOTE and "guardados" in UT.NOTE


def test_telas_usam_a_aba_condicional():
    for rel, label in (("src/ui/pages/players_search.py", "📈 Temporada (Understat)"),
                       ("src/ui/pages/clubs.py", "📈 Temporada (xG)")):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "tabs_with_optional" in src and f'"{label}", not ' in src, rel
        assert "Sem dados do Understat" not in src and "Sem partidas no Understat" not in src, rel


def test_match_picker_removido_sem_referencias():
    assert not (ROOT / "src/ui/match_picker.py").exists()
    for base in ("src", "apps", "scripts", "tests"):
        for f in (ROOT / base).rglob("*.py"):
            if f.name == Path(__file__).name:
                continue
            assert "match_picker" not in f.read_text(encoding="utf-8", errors="ignore"), f
    assert "match_picker" not in (ROOT / "app.py").read_text(encoding="utf-8")


def test_xg_da_base_substitui_o_understat(tmp_path):
    """Rodada 34: com o Understat fora do ar, a aba de xG usa o xG das fontes da base (ESPN/Opta, FotMob guardada)."""
    from src.data_hub.db import DataHubDB
    from src.ui import understat_tabs as UT

    db = DataHubDB(db_path=tmp_path / "x.db", schema_path="database/schema.sql")
    rows = [(1, "2025-08-10", "Brasileirão", "2025", "Cruzeiro", "Bahia", "espn"),
            (2, "2025-08-11", "Brasileirão", "2025", "Cruzeiro", "Bahia", "fotmob"),      # mesma partida, outra fonte
            (3, "2025-08-17", "Brasileirão", "2025", "Grêmio", "Cruzeiro", "espn"),
            (4, "2025-08-24", "Brasileirão", "2025", "Cruzeiro", "Vasco", "espn"),        # sem xG: fica fora
            (5, "2025-08-24", "Brasileirão Feminino", "2025", "Cruzeiro", "Bahia", "espn")]
    xg = {(1, "Cruzeiro"): 1.8, (1, "Bahia"): 0.6, (2, "Cruzeiro"): 1.7, (2, "Bahia"): 0.7,
          (3, "Grêmio"): 1.1, (3, "Cruzeiro"): 0.9, (5, "Cruzeiro"): 2.0, (5, "Bahia"): 0.1}
    with db.connect() as conn:
        for mid, d, comp, season, h, a, src in rows:
            conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, "
                         "away_team_name, home_score, away_score, data_level, data_source) VALUES (?,?,?,?,?,?,1,0,"
                         "'BOXSCORE',?)", (mid, d, comp, season, h, a, src))
        for (mid, team), v in xg.items():
            conn.execute("INSERT INTO match_team_stats (match_id, team_name, stat_key, value) VALUES (?,?,'xg',?)",
                         (mid, team, v))
    out = UT.club_xg_base(db, ["Cruzeiro"])
    assert len(out) == 2                                        # mesma partida 1×, sem xG fora, feminino fora
    g = out[out["adversario"] == "Grêmio"].iloc[0]
    assert (g["xg_pro"], g["xg_contra"]) == (0.9, 1.1)          # visitante: lados trocados certo
    assert UT.club_xg_base(db, []).empty and UT.club_xg_base(None, ["Cruzeiro"]).empty
    assert "ESPN" in UT.BASE_NOTE and "fora do ar" in UT.BASE_NOTE
