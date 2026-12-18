"""Rodada 28q — auditoria crítica rodando o app: link direto sem "v", nome do time em português, painel de fontes,
número de equipe pedido vem primeiro no Assistente."""
from types import SimpleNamespace

import pandas as pd

from src.ui import nav


class _QP(dict):
    def from_dict(self, d):
        self.clear()
        self.update(d)


def _fake_st(monkeypatch, qp):
    fake = SimpleNamespace(query_params=_QP(qp), session_state={})
    monkeypatch.setattr(nav, "st", fake)
    return fake


def test_link_sem_v_abre_o_jogo(monkeypatch):
    fake = _fake_st(monkeypatch, {"match_id": "3869685"})
    page = SimpleNamespace(url_path="jogo")
    monkeypatch.setattr(nav, "_PAGES", {"jogo": page})
    nav.sync_url(page)
    assert fake.session_state[nav.VIEW] == {"kind": "jogo", "match_id": 3869685}
    assert fake.session_state["match_id"] == 3869685


def test_link_sem_parametros_nao_inventa_tela(monkeypatch):
    fake = _fake_st(monkeypatch, {})
    page = SimpleNamespace(url_path="jogo")
    monkeypatch.setattr(nav, "_PAGES", {"jogo": page})
    nav.sync_url(page)
    assert nav.VIEW not in fake.session_state


def test_page_header_usa_nome_em_portugues():
    import inspect

    from src.ui import components
    src = inspect.getsource(components.page_header)
    assert "_pt(" in src


def test_painel_de_fontes_nao_diz_nunca_com_partidas(tmp_path):
    from src.data_hub import health
    from src.data_hub.db import DataHubDB

    db = DataHubDB(str(tmp_path / "t.db"))
    with db.connect() as c:
        row = {"match_id": 1, "data_source": "statsbomb", "data_level": "EVENTS"}
        for _, name, typ, notnull, default, pk in c.execute("PRAGMA table_info(matches)"):
            if notnull and default is None and not pk and name not in row:
                row[name] = 0 if "INT" in (typ or "").upper() or "REAL" in (typ or "").upper() else "x"
        c.execute(f"INSERT INTO matches ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
    h = health.source_health(db)
    assert isinstance(h, pd.DataFrame)
    st = h.loc[h["fonte"] == "statsbomb", "status"].iloc[0]
    assert "nunca" not in st


def test_xg_de_cada_time_vem_primeiro():
    from src.intelligence.lab_ai import themes

    class G:
        teams = ["Argentina", "France"]
        T = {"xg": {"Argentina": 2.76, "France": 2.27}}

        def has(self, k):
            return k in self.T

        def v(self, k, t):
            return self.T[k][t]

        def pt(self, t):
            return {"France": "França"}.get(t, t)

    line = themes.direct_team_metrics(G(), "qual foi o xG de cada time?")
    assert "Argentina 2,76 × 2,27 França" in line
    assert themes.direct_team_metrics(G(), "quem foi o melhor?") is None
    assert themes.direct_team_metrics(G(), "e a posse?") is None  # a fonte não mede: nada inventado
