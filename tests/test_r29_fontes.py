"""Rodada 29 — matriz de cobertura real, proveniência por registro, registro de fontes e conector SkillCorner."""
import json
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from src.data_hub import coverage_matrix as cm
from src.data_hub import license_policy as lic
from src.data_hub import provenance as pv
from src.data_hub import source_registry as sr
from src.data_hub.db import DataHubDB
from src.data_hub.registry import source_from_internal_id

FIX = Path(__file__).parent / "fixtures" / "skillcorner" / "data"


@pytest.fixture()
def db(tmp_path):
    return DataHubDB(tmp_path / "r29.db")


def _match(mid, comp="Liga X", season="2025", source="fdcouk", level="RESULT", score=(1, 0), country="BRA"):
    return {"match_id": mid, "competition_name": comp, "season_name": season, "match_date": "2025-05-01",
            "home_team_name": f"A{mid}", "away_team_name": f"B{mid}", "home_score": score[0], "away_score": score[1],
            "data_source": source, "data_level": level, "country_name": country}


# ------------------------------------------------------------------ matriz
def test_so_placar_nunca_vira_completo_em_outro_tipo(db):
    db.upsert_matches([_match(2_000_000_000 + i) for i in range(10)])
    with db.connect() as c:
        df = cm.compute(c, fonte="fdcouk")
    r = df.iloc[0]
    assert r["partidas"] == 10 and r["resultados"] == "completo"
    for k in ("escalacoes", "eventos", "individuais", "coletivas", "tracking", "fisico"):
        assert r[k] == "ausente", k
    assert bool(r["so_placar"]) is True


def test_nivel_boxscore_sem_estatistica_nao_conta_como_coletiva(db):
    # nível declarado não basta: sem linha em match_team_stats a célula é ausente
    db.upsert_matches([_match(2_000_000_100, level="BOXSCORE")])
    with db.connect() as c:
        r = cm.compute(c).iloc[0]
    assert r["coletivas"] == "ausente"


def test_percentual_parcial_correto(db):
    ids = [2_000_000_200 + i for i in range(20)]
    db.upsert_matches([_match(i) for i in ids])
    for i in ids[:5]:
        db.save_boxscore(i, {"team_stats": [{"team_name": f"A{i}", "stat_key": "shots_total", "value": 10}],
                             "lineups": [{"team_name": f"A{i}", "player_name": "Fulano"}]})
    for i in ids[5:19]:          # 19 de 20 com escalação = 95% → completo
        db.save_boxscore(i, {"lineups": [{"team_name": f"A{i}", "player_name": "Fulano"}]})
    # um placar vazio: resultados 19/20
    db.upsert_matches([{**_match(ids[-1]), "home_score": None, "away_score": None}])
    with db.connect() as c:
        r = cm.compute(c).iloc[0]
    assert r["n_coletivas"] == 5 and r["coletivas"] == "parcial" and r["coletivas_pct"] == 25.0
    assert r["n_escalacoes"] == 19 and r["escalacoes"] == "completo"
    assert r["n_resultados"] == 19 and r["resultados"] == "completo"
    assert cm.cell_text(5, 20) == "🟡 parcial 25% (5/20)"
    assert cm.cell_text(0, 20).endswith("ausente")
    assert cm.cell_state(17, 20) == "parcial" and cm.cell_state(18, 20) == "completo"
    assert cm.cell_state(3, 0) == "ausente"


def test_gol_sozinho_nao_e_estatistica_coletiva(db):
    db.upsert_matches([_match(2_000_000_300)])
    db.save_boxscore(2_000_000_300, {"team_stats": [{"team_name": "A", "stat_key": "goals", "value": 1}]})
    with db.connect() as c:
        assert cm.compute(c).iloc[0]["coletivas"] == "ausente"


def test_filtro_por_pais_e_resumo(db):
    db.upsert_matches([_match(2_000_000_400, country="BRA"), _match(2_000_000_401, comp="Liga Y", country="ARG")])
    with db.connect() as c:
        df = cm.compute(c, pais="ARG")
    assert list(df["competicao"]) == ["Liga Y"]
    s = cm.summary(df)
    assert int(s.iloc[0]["partidas"]) == 1 and s.iloc[0]["resultados"] == "completo"


def test_mercado_sem_lake_e_lacuna(tmp_path):
    assert cm.market_matrix(tmp_path / "nao_existe").empty


def test_mercado_e_contratos_do_lake(tmp_path):
    from src.data_lake.lake import Lake

    lake = Lake(tmp_path, sqlite_path=None)
    lake.write("tm_clubes", pd.DataFrame({"transfermarkt_id": ["1"], "liga": ["Série A"], "pais": ["Brazil"]}),
               mirror_sqlite=False)
    lake.write("tm_jogadores", pd.DataFrame({"transfermarkt_id": ["10", "11", "12", "13"], "clube_id": ["1"] * 4,
                                             "valor_mercado_eur": [1e6, None, 2e6, 0],
                                             "fim_contrato": ["2027-12-31", "", "nan", "2026-06-30"],
                                             "ultima_temporada": ["2025"] * 4}), mirror_sqlite=False)
    g = cm.market_matrix(tmp_path)
    r = g.iloc[0]
    assert r["jogadores"] == 4 and r["n_mercado"] == 2 and r["mercado"] == "parcial"   # 0 e vazio não são valor
    assert r["n_contratos"] == 2 and r["pais"] == "Brazil"


# ------------------------------------------------------------------ proveniência
def test_classes_de_proveniencia():
    assert pv.classify("qualquer", data_level="SIMULATED").classe == "simulado"
    assert pv.classify("espn", value_present=False).classe == "ausente"
    assert pv.classify("espn_narracao").classe == "estimado"
    assert pv.classify("espn", method="passe_deduzido").classe == "inferido"
    assert pv.classify("espn", days_since_game=30).classe == "desatualizado"
    assert pv.classify("espn", days_since_game=1).classe == "público"
    assert pv.classify("openfootball").classe == "licenciado"
    assert pv.classify("skillcorner").classe == "licenciado"
    assert pv.classify("skillcorner", method="tracking_fisico").classe == "estimado"
    assert pv.classify("cbf").classe == "oficial"
    assert pv.classify("fotmob").classe == "público"
    assert pv.classify("statsbomb").classe == "oficial"          # HOLD: do produtor, sem licença aberta conferida
    assert "Proveniência:" in pv.caption("espn_narracao") and "aproximada" in pv.caption("espn_narracao")
    assert set(pv.CLASSES) == set(pv.ICONS) == set(pv.DESCRIPTIONS)


def test_fisico_do_tracking_e_detectado():
    ps = pd.DataFrame({"stats": [{"distance_m": 10, "metodo_fisico": "tracking_fisico"}, {}]})
    assert pv.has_tracking_physical(ps)
    assert not pv.has_tracking_physical(pd.DataFrame({"stats": [{"distance_m": 10}]}))


# ------------------------------------------------------------------ registro de fontes
def test_registro_completo_e_coerente_com_a_politica():
    recs = sr.records()
    names = {r["fonte"] for r in recs}
    assert {"skillcorner", "metrica", "openligadb", "statsbomb_360", "kloppy", "football_data"} <= names
    assert set(lic.POLICY) <= names
    assert sr.missing_fields() == {}
    assert sr.get("skillcorner")["nivel"] == lic.ATTRIB and "MIT" in sr.get("skillcorner")["licenca"]
    assert sr.get("metrica")["nivel"] == lic.HOLD                 # sem licença declarada = falha fechada
    assert sr.get("openligadb")["nivel"] == lic.HOLD              # não integrada
    assert sr.get("fotmob")["status"] == "fechada"
    assert sr.get("kloppy")["status"] == "biblioteca"
    assert "SkillCorner" in lic.ATTRIBUTION["skillcorner"]


def test_documento_do_registro_cita_todas_as_fontes():
    doc = (Path(__file__).parents[1] / "docs" / "TIL_DATA_SOURCE_REGISTRY.md").read_text(encoding="utf-8")
    for r in sr.records():
        assert r["nome"].split(" (")[0] in doc, r["fonte"]


# ------------------------------------------------------------------ conector SkillCorner (fixture, sem rede)
def test_faixa_de_id_skillcorner():
    from src.data_hub.sources.skillcorner import internal_id

    assert internal_id(2017461) == 13_002_017_461
    assert source_from_internal_id(13_002_017_461) == "skillcorner"
    assert source_from_internal_id(12_000_000_001) == "fotmob"


def test_conector_skillcorner_com_fixture(db):
    from src.data_hub.sources.skillcorner import SkillCornerProvider, internal_id

    prov = SkillCornerProvider(db, root=FIX)
    res = prov.sync()
    assert res == {"added": 1, "updated": 0, "erros": 0, "ja_tinha": 0}
    assert prov.sync()["ja_tinha"] == 1                            # não reprocessa
    mid = internal_id(2017461)
    m = db.get_match(mid)
    assert m["data_source"] == "skillcorner" and m["data_level"] == "BOXSCORE"
    assert (m["home_score"], m["away_score"]) == (0, 1) and m["competition_name"] == "A-League"
    box = db.load_boxscore(mid)
    ps = {r.player_name: r.stats for r in box["player_stats"].itertuples()}
    assert "Luka Didulica" not in ps                               # reserva sem minutos: sem linha (não zero)
    a = ps["Nishan Velupillay"]                                    # 8 m/s por 3 s, depois 2 m/s por 2 s
    assert a["distance_m"] == 28.0 and a["hi_distance_m"] == 24.0 and a["sprints"] == 1
    assert a["top_speed_kmh"] == 28.8 and a["metodo_fisico"] == "tracking_fisico"
    c = ps["Luis Felipe Gallegos Leiva"]                           # 6 m/s: alta intensidade, sem sprint
    assert c["hi_distance_m"] == 30.0 and c["sprints"] == 0
    assert ps["Francis De Vries"]["distance_m"] == 0.0             # salto de 50 m em 1 s descartado como ruído
    ts = {(r.team_name, r.stat_key): r.value for r in box["team_stats"].itertuples()}
    assert ts[("Melbourne Victory Football Club", "possession_pct")] == pytest.approx(66.7)
    with db.connect() as conn:
        tr = conn.execute("SELECT frames_used, players_tracked, step FROM match_tracking WHERE match_id=?",
                          (mid,)).fetchone()
        nfr = conn.execute("SELECT COUNT(*) FROM match_tracking_frames WHERE match_id=?", (mid,)).fetchone()[0]
        mat = cm.compute(conn, fonte="skillcorner").iloc[0]
    assert tuple(tr) == (7, 4, 10) and nfr == 7                    # quadros fora da amostra (frame % 10) ignorados
    assert mat["tracking"] == "completo" and mat["fisico"] == "completo" and mat["eventos"] == "ausente"
    assert lic.level("skillcorner") == lic.ATTRIB


def test_parse_match_sem_rede():
    from src.data_hub.sources.skillcorner import parse_match

    meta = json.loads((FIX / "matches" / "2017461" / "2017461_match.json").read_text(encoding="utf-8"))
    rec, lineups, players = parse_match(meta)
    assert rec["country_name"] == "AUS" and rec["season_name"] == "2024/2025"
    starters = [l for l in lineups if l["is_starter"]]
    assert len(starters) == 4 and len(lineups) == 5
