"""Rodada 28u — TIL-FUT-047: campo neutro, ida pela competição canônica, massa fora da matriz, premissa dos pênaltis."""
import sqlite3

from src.analytics import score_probs as SP


class _DB:
    def __init__(self, path):
        self.path = path

    def connect(self):
        return sqlite3.connect(self.path)


def _db(tmp_path, comp):
    p = tmp_path / "m.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE matches (match_date TEXT, home_team_name TEXT, away_team_name TEXT, home_score INT, "
              "away_score INT, competition_name TEXT)")
    c.execute("INSERT INTO matches VALUES ('2026-04-08','Real Madrid','Manchester City',3,1,?)", (comp,))
    c.commit()
    c.close()
    return _DB(p)


def test_ida_achada_com_outro_nome_da_mesma_competicao(tmp_path):
    db = _db(tmp_path, "Champions League")
    leg = SP.first_leg(db, ["Manchester City"], ["Real Madrid"], "UEFA Champions League", "2026-04-15")
    assert leg and leg["gols_mandante_hoje"] == 1 and leg["gols_visitante_hoje"] == 3


def test_ida_de_outra_competicao_nao_conta(tmp_path):
    db = _db(tmp_path, "Mundial de Clubes")
    assert SP.first_leg(db, ["Manchester City"], ["Real Madrid"], "UEFA Champions League", "2026-04-15") is None


def test_campo_neutro_tira_a_vantagem_de_mando():
    t = {"jogos": 30, "ataque": 1.5, "defesa": 1.2, "competicoes": ["X"]}
    casa = SP.expected_goals(t, dict(t), neutral=False)
    neutro = SP.expected_goals(t, dict(t), neutral=True)
    assert casa["mandante"] > casa["visitante"]
    assert neutro["mandante"] == neutro["visitante"]


def test_massa_fora_da_matriz_e_medida():
    assert SP.omitted_mass(1.3, 1.1) < .001
    assert SP.omitted_mass(4.5, 1.0) > .05          # jogo de muitos gols: a matriz 0–7 perde massa e isso é dito


def test_penaltis_sao_premissa_declarada():
    assert SP.PENALTY_PREMISE == .5 and "r28u" in SP.MODEL_VERSION
    m = SP.score_matrix(1.2, 1.2)
    a = SP.advance(m, 1.2, 1.2)
    assert abs(a["mandante"] - a["visitante"]) < 1e-9 and abs(a["mandante"] + a["visitante"] - 1) < 1e-9


# ---------------------------------------------------------------- TIL-FUT-049 / SQUAD-062: carga na tela
import pandas as pd

from src.squad import load as L


def test_carga_ordenada_e_limitada_ao_xi():
    df = pd.DataFrame({"nome": ["A", "B", "C", "D"], "carga": ["normal", "alta", "sem dado", "média"],
                       "carga_porque": ["x", "y", "z", "w"]})
    t = L.load_rows(df, ["A", "B", "D"])
    assert list(t["Jogador"]) == ["B", "D", "A"]
    assert t["Carga"].iloc[0].startswith("🔴")
    assert "não é diagnóstico médico" in L.LIMITS


def test_minutos_faltando_nao_viram_descanso():
    g = pd.DataFrame({"data": ["2026-12-15", "2026-12-12"], "minutos": [90, None]})
    r = L.player_load(g, "2026-12-18")
    assert r["jogos_sem_minutos"] == 1 and "sem minutos na fonte" in r["porque"]


def test_painel_de_carga_esta_ligado_na_tela():
    from pathlib import Path

    src = Path("src/ui/pages/squad.py").read_text(encoding="utf-8")
    assert "_load_panel(a[\"jogadores\"], b[\"jogadores\"]" in src


def test_til050_calendario_do_clube_em_brasilia():
    from src.ui.pages.clubs import fixtures_brt

    fx = pd.DataFrame({"kickoff": ["2026-12-27 00:30", "2026-12-28"], "home": ["A", "C"], "away": ["B", "D"],
                       "competition": ["X", "Y"]})
    t = fixtures_brt(fx)
    assert t.iloc[0, 0] == "26/12/2026 21:30 (Brasília)"          # vira o dia anterior em Brasília
    assert "não confirmado" in t.iloc[1, 0]
    from pathlib import Path
    assert "CET-1" not in Path("src/ui/pages/clubs.py").read_text(encoding="utf-8")
