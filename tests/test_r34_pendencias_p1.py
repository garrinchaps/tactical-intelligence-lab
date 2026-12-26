"""Missão final — pendências P1: porte do clube, registro das sugestões e cópia de segurança conferida."""
import json
import sqlite3

import numpy as np
import pandas as pd
import pytest

from src.scout import engine as E


def _market(n=14, club="Rico FC", value=20e6, valued=14):
    return pd.DataFrame({"nome": [f"{club} {i}" for i in range(n)], "clube": club, "papel": "CM", "qualidade": 70.0,
                         "valor_mercado_eur": [value if i < valued else np.nan for i in range(n)]})


def test_porte_do_clube_e_a_soma_dos_valores_conhecidos_e_so_com_amostra():
    u = E.with_club_size(pd.concat([_market(), _market(club="Sem Dado", valued=5)], ignore_index=True))
    assert u.loc[u["clube"] == "Rico FC", "clube_valor_soma_eur"].eq(280e6).all()
    assert u.loc[u["clube"] == "Sem Dado", "clube_valor_soma_eur"].isna().all()      # 5 valores não medem um elenco


def test_as_regras_de_patamar_usam_a_soma_quando_o_cadastro_nao_traz_o_total():
    buyer = {"valor_elenco_eur": 40e6}
    star = {"idade": 25, "minutos_12m": 2800, "clube_valor_total_eur": np.nan, "clube_valor_soma_eur": 280e6}
    assert E.career_context(star, buyer)[0] == 12
    assert E.career_context({**star, "clube_valor_soma_eur": np.nan}, buyer)[0] == 60       # sem dado continua neutro
    assert E.career_context({**star, "clube_valor_total_eur": 45e6}, buyer)[0] != 12        # o total publicado manda


def test_joias_de_clube_muito_maior_ficam_fora():
    g = pd.DataFrame({"nome": ["Gigante Jovem", "Médio Jovem"], "clube": ["A", "B"], "idade": 19.0, "potencial": 85.0, "qualidade": 65.0,
                      "valor_mercado_eur": 1e6, "confianca_pct": 50.0, "clube_valor_soma_eur": [280e6, 30e6]})
    out = E.young_gems(g, {"valor_elenco_eur": 40e6}, 5e6)
    assert out["nome"].tolist() == ["Médio Jovem"]


def test_o_porte_somado_nao_entra_na_nota():
    u = pd.concat([_market(), _market(club="Outro")], ignore_index=True).assign(minutos_12m=2000.0, minutos=2000.0, idade=25.0, rating_12m=7.0)
    a, b = E.add_quality_scores(u), E.add_quality_scores(E.with_club_size(u))
    pd.testing.assert_series_equal(a["qualidade"], b["qualidade"])
    pd.testing.assert_series_equal(a["_lvl"], b["_lvl"])


def test_sugestoes_ficam_registradas_uma_vez_por_dia_e_na_ordem_da_tela(tmp_path):
    from src.scout import suggestion_log as L

    df = pd.DataFrame({"nome": ["Ana", "Bia"], "clube": ["X", "Y"], "pid": ["fm:1", None], "qualidade": [75.0, np.nan], "valor_mercado_eur": [1e6, 2e6]})
    f = tmp_path / "s.jsonl"
    assert L.record("joias", "Cruzeiro", df, posicao="LB", path=f) is True
    assert L.record("joias", "Cruzeiro", df, posicao="LB", path=f) is False              # a tela refaz a cada clique
    assert L.record("joias", "Cruzeiro", df.iloc[::-1], posicao="LB", path=f) is True      # outra ordem = outra lista
    assert L.record("joias", "Cruzeiro", df.iloc[0:0], path=f) is False
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2 and [n["nome"] for n in rows[0]["nomes"]] == ["Ana", "Bia"]
    from src.scout import note_method as M
    assert rows[0]["metodologia"] == M.VERSION and rows[0]["nomes"][1]["qualidade"] is None
    assert "valor" not in json.dumps(rows)                                                 # sem valor de mercado no registro


def test_falha_de_disco_no_registro_nao_derruba_a_tela(tmp_path):
    from src.scout import suggestion_log as L

    (tmp_path / "arquivo").write_text("x")
    assert L.record("joias", "X", pd.DataFrame({"nome": ["A"]}), path=tmp_path / "arquivo" / "s.jsonl") is False


@pytest.fixture
def root(tmp_path):
    (tmp_path / "database").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "contas.txt").write_text("ok", encoding="utf-8")
    c = sqlite3.connect(tmp_path / "database" / "til.db")
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE matches(id INTEGER)")
    c.executemany("INSERT INTO matches VALUES(?)", [(i,) for i in range(500)])
    c.commit()
    yield tmp_path
    c.close()


def test_copia_conferida_restaurada_e_usavel(root, tmp_path):
    from src.tools import backup_local as B

    d = B.backup(root, tmp_path / "copias")
    assert B.verify(d) == []
    out = B.restore(d, tmp_path / "restaurado")
    c = sqlite3.connect(out / "database" / "til.db")
    assert c.execute("SELECT count(*) FROM matches").fetchone()[0] == 500
    c.close()
    assert (out / "data" / "contas.txt").read_text(encoding="utf-8") == "ok"


def test_copia_estragada_e_acusada_e_nao_restaura(root, tmp_path):
    from src.tools import backup_local as B

    d = B.backup(root, tmp_path / "copias")
    p = d / "database" / "til.db"
    raw = bytearray(p.read_bytes())
    raw[5000:5100] = bytes(b ^ 0xFF for b in raw[5000:5100])      # muda sempre, qualquer que seja a versão do SQLite
    p.write_bytes(raw)
    (d / "data" / "contas.txt").unlink()
    probs = " ".join(B.verify(d))
    assert "til.db" in probs and "contas.txt" in probs
    with pytest.raises(RuntimeError):
        B.restore(d, tmp_path / "restaurado")


def test_restaurar_nunca_escreve_por_cima(root, tmp_path):
    from src.tools import backup_local as B

    d = B.backup(root, tmp_path / "copias")
    with pytest.raises(FileExistsError):
        B.restore(d, root)


def test_no_celular_o_topo_nao_fica_atras_da_barra_e_o_menu_nao_vira_pilha():
    from pathlib import Path

    from src.ui import theme

    css = Path(theme.__file__).read_text(encoding="utf-8").split("@media (max-width: 760px)")[1]
    assert "padding: 4rem" in css and ".st-key-til_menu" in css
    assert 'key="til_menu"' in (Path(theme.__file__).parents[2] / "app.py").read_text(encoding="utf-8")


def test_nota_media_na_linha_do_jogador_sai_com_duas_casas():
    from src.ui import player_fm

    line = player_fm.key_line({"rating_media": 6.523868862893813, "rating_12m": 6.523868862893813, "minutos_12m": 2131.0, "valor_mercado_eur": 5e5})
    assert "6.52" in line.replace(",", ".") and "6.5238" not in line


def test_o_medidor_dos_motores_le_o_mesmo_porte_do_clube_que_o_app():
    """A bateria dizia "0% conhecido" porque olhava a coluna do cadastro, que vem vazia."""
    from src.scout.engine import with_club_size
    from src.validation import engine_compare as C

    u = with_club_size(pd.DataFrame({"clube": ["Porte FC"] * 11, "valor_mercado_eur": [1e6] * 11, "clube_valor_total_eur": np.nan}))
    col = next(c for c, label in C.VARIABLES if label == "valor do elenco de origem")
    assert u[col].notna().all()


def test_a_fotografia_anterior_tambem_ganha_o_porte_do_clube(tmp_path, monkeypatch):
    """Enquanto a fotografia nova não fica pronta o app usa a anterior; por esse caminho o porte ficava vazio (0% na base real)."""
    from src.scout import snapshot as SN

    names = "Abel Brito Caio Davi Enzo Fausto Gildo Heitor Ivo Jonas Kleber Lauro".split()        # nomes parecidos seriam juntados
    u = pd.DataFrame({"nome": names, "clube": "Porte FC", "valor_mercado_eur": 1e6, "idade": 25.0,
                      "papel": "CB", "qualidade": 70.0, "potencial": 72.0, "minutos_12m": 2000.0})
    old = tmp_path / "velha.pkl"
    pd.to_pickle({"universe": u}, old)
    monkeypatch.setattr(SN, "SNAP_PATH", tmp_path / "nova.pkl")
    monkeypatch.setattr(SN, "_in_ui", lambda: True)
    monkeypatch.setattr(SN, "newest_old", lambda: old)
    got = SN.load()
    assert got["parcial"] and len(got["universe"]) == 12 and got["universe"]["clube_valor_soma_eur"].eq(12e6).all()
