"""Rodada 28n — desenho com e sem a bola pelo perfil dos titulares + escolas táticas."""
from src.analytics.phase_structures import (defensive_shape, player_traits, possession_variants, school_match)

XI = [("Cássio", "GK"), ("William", "RB"), ("Fabrício Bruno", "CB"), ("Jonathan Jesus", "CB"), ("Villalba", "LB"),
      ("Lucas Romero", "DM"), ("Lucas Silva", "CM"), ("Matheus Pereira", "AM"), ("Wanderson", "RW"),
      ("Christian", "LW"), ("Kaio Jorge", "ST")]
D = {
    "William": {"cruzamento": 85, "drible": 70, "criacao": 75, "presenca": 60, "desarme": 45, "leitura": 45,
                "protecao": 35, "contencao": 40},
    "Villalba": {"cruzamento": 30, "drible": 25, "criacao": 30, "presenca": 20, "desarme": 75, "leitura": 70,
                 "protecao": 80, "contencao": 70},
    "Lucas Romero": {"distribuicao": 70, "progressao": 60, "seguranca": 80, "presenca": 20, "volume": 85, "leitura": 80},
    "Lucas Silva": {"distribuicao": 60, "progressao": 55, "seguranca": 60, "presenca": 40, "volume": 60},
    "Matheus Pereira": {"criacao": 95, "progressao": 92, "presenca": 80, "finalizacao": 70, "distribuicao": 80,
                        "volume": 55},
    "Wanderson": {"cruzamento": 40, "drible": 50, "criacao": 70, "progressao": 70, "presenca": 75, "finalizacao": 70,
                  "volume": 40},
    "Christian": {"cruzamento": 70, "drible": 80, "criacao": 50, "presenca": 40, "volume": 70, "desarme": 60},
    "Kaio Jorge": {"presenca": 95, "finalizacao": 90},
}


def test_lateral_fixo_e_o_mais_defensivo():
    v = possession_variants(XI, D, {"posse_rel": .1})
    lat = next(x for x in v if x["id"] == "3241_lateral_fixo")
    assert "Villalba" in lat["papeis"][0] and "linha de 3" in lat["papeis"][0]     # zagueiro/lateral compõe a linha de 3
    assert "William" in lat["papeis"][1]                                             # lateral ofensivo vira ala
    assert lat["com_bola"] == "3-2-4-1" and lat["forca"] in ("forte", "média")
    assert v[0]["id"] != "base"                                                      # alguma rotação vence a referência


def test_pontas_fecham_ou_abrem_pelo_perfil():
    v = possession_variants(XI, D)
    txt = " ".join(" ".join(x["papeis"]) for x in v)
    assert "Wanderson fecha por dentro" in txt or "Wanderson pisa na área" in txt
    assert "Christian fica aberto" in txt


def test_sem_bola_e_bloco():
    d = defensive_shape(XI, D, {"ppda_rel": .3, "posse_rel": -.2})
    assert d["bloco"].startswith("baixo")
    assert any("Christian recompõe" in p for p in d["papeis"])
    assert "não é medida" in d["aviso"]


def test_escola_reativa_e_posicional():
    reativo = school_match({"posse_rel": -.18, "ppda_rel": .3, "bolas_longas_rel": .2, "cruzamentos_rel": 0})
    assert reativo[0]["id"] == "reativo"
    pos = school_match({"posse_rel": .2, "ppda_rel": -.2, "bolas_longas_rel": -.3, "cruzamentos_rel": -.1})
    assert pos[0]["id"] in ("posicional", "build_bait")
    assert school_match({"posse_rel": .1}) == []                                     # 1 número só: não classifica


def test_sem_numeros_nao_inventa():
    t = player_traits({})
    assert all(v is None for v in t.values())
    v = possession_variants(XI, {})
    assert all("fraca" in x["forca"] or x["forca"] == "referência" for x in v)


def test_assistente_responde_estrutura_com_e_sem_bola(monkeypatch):
    import pandas as pd
    from src.intelligence.lab_ai import scenarios as SC
    from src.intelligence.lab_ai.reasoning import Game
    from src.analytics import phase_structures as PS

    xi = [("Cássio", "GK"), ("William", "RB"), ("Villalba", "RCB"), ("Fabrício Bruno", "LCB"), ("Kaiki", "LB"),
          ("Lucas Romero", "CDM"), ("Christian", "RCM"), ("Matheus Pereira", "CAM"), ("Wanderson", "RW"),
          ("Gabriel Veron", "LW"), ("Kaio Jorge", "ST")]
    lu = pd.DataFrame([{"team_name": "Cruzeiro", "player_name": n, "position": p, "is_starter": 1} for n, p in xi])
    g = Game(home="Cruzeiro", away="Bahia", hs=1, as_=0, meta={}, lineups=lu)
    monkeypatch.setattr(PS, "_player_dims", lambda names, club: {
        "William": {"cruzamento": 85, "progressao": 80, "defesa": 40}, "Kaiki": {"cruzamento": 30, "defesa": 75}})
    assert any(n == "h_phase_shapes" for n, _ in SC.routes("como o Cruzeiro se organiza com a bola e sem a bola?"))
    md = SC.h_phase_shapes(g, "com bola", "Cruzeiro", None)
    assert md and "Sem a bola" in md and "hipóteses" in md
