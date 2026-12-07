"""SCOUT-SNAPSHOT-COMPLETENESS-001: fotografia parcial nunca vira conclusão sobre o universo inteiro."""
import json

import pandas as pd

from src.scout import completeness as C
from src.scout import overall as O
from src.scout import snapshot as S


def _base():
    return {"Brasileirão Série B": {f"jogador{i}" for i in range(40)},
            "Premier League": {f"craque{i}" for i in range(30)},
            "Liga pequena": {f"x{i}" for i in range(5)}}


def test_cobertura_marca_competicao_faltando_com_denominador():
    u = pd.DataFrame({"nome": [f"craque{i}" for i in range(30)] + ["jogador1", "jogador2"]})
    rows = C.coverage(_base(), u)
    by = {r["competicao"]: r for r in rows}
    assert "Liga pequena" not in by                       # amostra pequena fica fora da conta
    assert by["Brasileirão Série B"]["faltando"] and by["Brasileirão Série B"]["na_base"] == 40
    assert by["Brasileirão Série B"]["no_scout"] == 2
    assert not by["Premier League"]["faltando"]
    assert rows[0]["competicao"] == "Brasileirão Série B"   # as que faltam vêm primeiro


def test_fotografia_parcial_nunca_e_completa_mesmo_com_cobertura_boa():
    st = C.assess({"parcial": True, "cobertura": []}, {"parcial": True, "fotografia_antiga": "v32.pkl"})
    assert not st["completo"]
    assert any("antiga" in m for m in st["motivos"])
    assert "incompleto" in C.summary_line(st)


def test_sem_medicao_nao_e_completo_e_cobertura_ok_e_completo():
    assert not C.assess({"parcial": False}, {})["completo"]
    st = C.assess({"parcial": False, "cobertura": [{"competicao": "A", "na_base": 30, "no_scout": 30,
                                                     "pct": 100.0, "faltando": False}]}, {})
    assert st["completo"] and not st["faltando"]


def test_lista_competicoes_faltando_na_tela():
    cover = {"linhas": C.coverage(_base(), pd.DataFrame({"nome": ["craque1"]}))}
    st = C.assess({"parcial": True}, {"parcial": True}, cover)
    txt = C.names(st["faltando"])
    assert "Brasileirão Série B (0/40)" in txt and "Premier League (1/30)" in txt


def test_resumo_sem_craques_nao_diz_0_de_0_nem_conclui_tetos():
    u = pd.DataFrame({"nome": ["Fulano"], "papel": ["ST"], "qualidade": [60.0], "minutos_12m": [900]})
    txt = O._report_summary([], 0, {"90+": 0}, [], [], len(u))
    assert "0 de 0" not in txt and "nenhum teto estourado" not in txt
    assert "universo incompleto" in txt


def test_candidata_menor_que_metade_nao_substitui_a_completa(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "SNAP_PATH", tmp_path / "snap.pkl")
    monkeypatch.setattr(S, "META_PATH", tmp_path / "meta.json")
    big = pd.DataFrame({"nome": [f"j{i}" for i in range(2000)], "qualidade": 60.0})
    S.save({"universe": big, "clubs": pd.DataFrame()})
    first = json.loads((tmp_path / "meta.json").read_text())
    assert first["jogadores"] == 2000
    small = pd.DataFrame({"nome": [f"j{i}" for i in range(300)], "qualidade": 60.0})
    doc = S.save({"universe": small, "clubs": pd.DataFrame()})
    assert doc["ultima_rejeicao"]["jogadores"] == 300
    kept = pd.read_pickle(tmp_path / "snap.pkl")
    assert len(kept["universe"]) == 2000                   # a em uso continua
    assert S.rejected_recently() and not S.should_rebuild()
    assert not list(tmp_path.glob("*.tmp"))                # troca atômica: nada pela metade no disco


def test_validacao_recusa_vazia_e_sem_colunas():
    assert S.validate_candidate({"universe": pd.DataFrame()}) == "universo vazio"
    assert "nome" in S.validate_candidate({"universe": pd.DataFrame({"x": ["a"]})})
    big = pd.DataFrame({"nome": [f"j{i}" for i in range(1500)]})
    assert "nota" in S.validate_candidate({"universe": big})
    assert S.validate_candidate({"universe": pd.DataFrame({"nome": ["a"], "qualidade": [50]})}) is None


def test_base_players_le_so_competicoes_masculinas_adultas(tmp_path):
    from src.data_hub.db import DataHubDB

    db = DataHubDB(tmp_path / "t.db")
    with db.connect() as conn:
        info = list(conn.execute("PRAGMA table_info(matches)"))
        cols = [r[1] for r in info]
        notnull = {r[1]: (0 if "INT" in str(r[2]).upper() or "REAL" in str(r[2]).upper() else "x")
                   for r in info if r[3]}
        rows = [(1, "Brasileirão Série B", "2026-11-01"), (2, "Brasileirão Feminino", "2026-11-01"),
                (3, "Copa do Mundo Sub-20", "2026-11-01"), (4, "Brasileirão Série B", "2020-01-01")]
        for mid, comp, d in rows:
            vals = {c: None for c in cols}
            vals.update(match_id=mid, competition_name=comp, match_date=d)
            for c, v in notnull.items():
                if vals[c] is None:
                    vals[c] = v
            conn.execute(f"INSERT INTO matches ({','.join(vals)}) VALUES ({','.join('?' * len(vals))})",
                         list(vals.values()))
            conn.execute("INSERT INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                         (mid, "Time", f"Jogador {mid}", "M", 90, None, "{}"))
    import datetime as dt

    base = C.base_players(db, today=dt.date(2026, 12, 1))
    assert list(base) == ["Brasileirão Série B"]           # feminino, base e jogo velho ficam fora
