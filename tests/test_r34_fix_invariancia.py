"""Revisão do ChatGPT no PR #52, P1-3: prova PONTA A PONTA de que dados posteriores ao corte não mudam nada do que o
backtest diz saber antes dele. Passa pelo banco → load_games → state_at/club_minutes_at (cache) → _transfer_rows →
starter_rule, nos dois cortes (trimestre e data exata), e inclui partidas NA PRÓPRIA data de corte."""

import json

import pandas as pd
import pytest

from src.validation import backtest as B
from tests.test_r29_validacao import TEAMS, _make_db, _name

T_DATE = "2024-08-26"
MOVES = {0: (T_DATE, TEAMS[3]), 6: (T_DATE, TEAMS[4]), 13: (T_DATE, TEAMS[0]), 20: (T_DATE, TEAMS[5]),
         27: (T_DATE, TEAMS[1])}
PRIOR = ["core", "data", "para", "modelo", "nota_anterior", "minutos", "familia", "titular", "titular_modelo",
         "titular_minutos", "corte_usado"]


def _transfers():
    return pd.DataFrame({"nome": [_name(i) for i in MOVES], "data": [T_DATE] * len(MOVES),
                         "de_clube": [TEAMS[i % 6] for i in MOVES], "para_clube": [MOVES[i][1] for i in MOVES]})


def _prior(db, mode):
    g, m = B.load_games(db, "2023-01-01")
    D, excl = B._transfer_rows(g, m, B.config(), B.transfers_from_tm(_transfers()), None, {}, None, mode=mode)
    D = D.sort_values(["core", "data"]).reset_index(drop=True)
    rule = B.starter_rule(D.assign(sucesso=True, minutos_novo=0.0, nota_novo=float("nan")), n_boot=10)
    decisions = (D["modelo"] >= D["titular_modelo"]).tolist()
    return D[PRIOR], excl, decisions, rule["n"], rule.get("sem_titular_medido")


def _poison_future(db, cut):
    """Tudo a partir de `cut` (inclusive): notas e números absurdos, partidas novas NA data de corte e depois e
    atletas novos jogando 90 min pelos clubes de destino. (Não põe o MESMO atleta em dois clubes no mesmo dia: isso
    é o critério de homônimo, que exclui o alvo por não ser medível — ver o teste de seleção abaixo.)"""
    with db.connect() as conn:
        conn.execute("UPDATE match_player_stats SET rating = 1.0, minutes = 1, stats_json = ? WHERE match_id IN "
                     "(SELECT match_id FROM matches WHERE match_date >= ?)", (json.dumps({"totalGoals": 9}), cut))
        mid = 900000
        for k, day in enumerate([cut, cut, B._shift(cut, 1), B._shift(cut, 30), B._shift(cut, 200)]):
            h, a = TEAMS[k % 6], TEAMS[(k + 3) % 6]
            conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, "
                         "away_team_name, home_score, away_score, data_level, data_source) VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (mid, day, "Liga Sintética", day[:4], h, a, 9, 0, "BOXSCORE", "fotmob"))
            for team, people in ((h, ("Craque Do Futuro", f"Outro Craque {k}")), (a, (f"Reforço Futuro {k}",))):
                for who in people:
                    conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes,"
                                 " rating, stats_json) VALUES (?,?,?,?,?,?,?)",
                                 (mid, team, who, "ST", 90, 10.0, json.dumps({"totalGoals": 5, "xg": 4.0})))
            mid += 1


@pytest.mark.parametrize("mode", ["trimestre", "exato"])
def test_futuro_nao_muda_o_que_se_sabia_antes(tmp_path, mode):
    db, _ = _make_db(tmp_path, moves=MOVES, name=f"inv_{mode}.db")
    D1, ex1, dec1, n1, s1 = _prior(db, mode)
    assert len(D1) == len(MOVES) and D1["titular_modelo"].notna().any()
    _poison_future(db, T_DATE)                              # corte exato = T_DATE; trimestral = 2024-07-01 < T_DATE
    g2, _ = B.load_games(db, "2023-01-01")
    fut = g2[g2["day"] >= T_DATE]
    assert len(fut) and (fut["rating"].isin([1.0, 10.0])).all()    # o futuro mudou de verdade
    D2, ex2, dec2, n2, s2 = _prior(db, mode)
    pd.testing.assert_frame_equal(D1, D2)                   # nota, minutos, titular e corte: idênticos
    assert dec1 == dec2 and (n1, s1) == (n2, s2) and ex1 == ex2


def test_partida_na_data_de_corte_nao_entra(tmp_path):
    """Os jogos da PRÓPRIA data t mudam (notas, minutos, números): o estado exato em t não pode enxergá-los.
    (Uma partida nova inserida na data seria juntada à existente pelo carregamento — não provaria nada.)"""
    db, _ = _make_db(tmp_path, moves=MOVES, name="dia.db")
    g, m = B.load_games(db, "2023-01-01")
    s1 = B.state_at(g, m, T_DATE).set_index("core").sort_index()
    c1 = B.club_minutes_at(g, T_DATE).sort_values(["core", "team_name", "family"]).reset_index(drop=True)
    with db.connect() as conn:
        n = conn.execute("UPDATE match_player_stats SET rating = 10.0, minutes = 120, stats_json = ? WHERE match_id IN "
                         "(SELECT match_id FROM matches WHERE match_date = ?)",
                         (json.dumps({"totalGoals": 7, "xg": 5.0}), T_DATE)).rowcount
    assert n > 0
    g2, m2 = B.load_games(db, "2023-01-01")
    assert (g2.loc[g2["day"] == T_DATE, "rating"] == 10.0).all() and (g2["day"] == T_DATE).any()
    pd.testing.assert_frame_equal(s1, B.state_at(g2, m2, T_DATE).set_index("core").sort_index())
    c2 = B.club_minutes_at(g2, T_DATE).sort_values(["core", "team_name", "family"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(c1, c2)


def test_selecao_da_amostra_so_por_medir_o_resultado(tmp_path):
    """O que o futuro PODE mudar é só a amostra, e só pelos motivos de 'não dá para medir o resultado' (alvo com
    homônimo depois, clube novo sem jogos). Quem fica tem os números de antes idênticos."""
    db, _ = _make_db(tmp_path, moves=MOVES, name="sel.db")
    D1, ex1, *_ = _prior(db, "exato")
    with db.connect() as conn:                              # o atleta 0 aparece por dois clubes no mesmo dia, depois
        mid = conn.execute("SELECT match_id, home_team_name FROM matches WHERE match_date > ? AND (home_team_name = ? "
                           "OR away_team_name = ?) LIMIT 1", (T_DATE, TEAMS[1], TEAMS[1])).fetchone()
        conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, rating, "
                     "stats_json) VALUES (?, ?, ?, 'ST', 90, 7.0, '{}')", (mid[0], TEAMS[1], _name(0)))
    D2, ex2, *_ = _prior(db, "exato")
    changed = {k for k in ex1 if ex1[k] != ex2[k]}
    assert changed <= {"alvo_ambiguo_depois", "sem_cobertura"} and len(D2) < len(D1)
    keep = D1[D1["core"].isin(D2["core"])].reset_index(drop=True)
    pd.testing.assert_frame_equal(keep, D2.reset_index(drop=True))


# ------------------------------------------------------------------------ duas fontes: o nome do clube é decidido com a base inteira
def _second_source(db, future: bool):
    """A Clube Aurora aparece na ESPN com outro nome ("Aurora do Vale"). Antes do corte, só 6 jogos vêm da ESPN, e nenhum deles está também na
    FotMob: nada liga os dois nomes. `future`: depois do corte os jogos vêm das duas fontes, e aí se descobre que é o mesmo clube."""
    with db.connect() as conn:
        rows = conn.execute("SELECT match_id, match_date FROM matches WHERE home_team_name = ? OR away_team_name = ? ORDER BY match_date",
                            (TEAMS[0], TEAMS[0])).fetchall()
        before = [m for m, d in rows if d < T_DATE][-6:]
        ren = lambda ids: [conn.execute(f"UPDATE {t} SET {c} = 'Aurora do Vale' WHERE {c} = ? AND match_id IN ({','.join('?' * len(ids))})", (TEAMS[0], *ids))
                           for t, c in (("matches", "home_team_name"), ("matches", "away_team_name"), ("match_player_stats", "team_name"))]
        conn.execute(f"UPDATE matches SET data_source = 'espn' WHERE match_id IN ({','.join('?' * len(before))})", before)
        ren(before)
        if future:
            twin = [m for m, d in rows if d >= T_DATE][:8]
            for m in twin:
                conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score, "
                             "data_level, data_source) SELECT match_id + 500000000, match_date, competition_name, season_name, home_team_name, away_team_name, "
                             "home_score, away_score, data_level, 'espn' FROM matches WHERE match_id = ?", (m,))
                conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, rating, stats_json) SELECT "
                             "match_id + 500000000, team_name, player_name, position, minutes, rating, stats_json FROM match_player_stats WHERE match_id = ?", (m,))
            ren([m + 500_000_000 for m in twin])


def _past_only(db):
    g, m = B.load_games(db, "2023-01-01")
    cfg = B.config()
    S = B.state_at(g, m, T_DATE)
    return B.past_only(db, "2023-01-01", T_DATE, cfg, S, B.cutoff_rows(g, m, T_DATE, cfg, state=S)["linhas"])


def test_uma_fonte_so_o_estado_lendo_apenas_o_passado_e_identico(tmp_path):
    db, _ = _make_db(tmp_path, moves=MOVES, name="um.db")
    r = _past_only(db)
    assert r["jogadores"] == 60 and r["so_num_dos_dois"] == 0
    assert r["iguais"] == {"modelo": 60, "nota_anterior": 60, "minutos": 60} and r["maior_diferenca"] == 0
    assert r["rho_nota"]["base_inteira"] == r["rho_nota"]["so_o_passado"] is not None and r["rho_nota"]["n"] > 30
    assert r["diferenca"] == {"nenhuma": r["com_nota"], "ate_1": 0, "de_1_a_5": 0, "acima_de_5": 0} and r["com_nota"] > 30


def test_o_nome_aprendido_depois_do_corte_e_contado(tmp_path):
    """Com o futuro à vista, "Aurora do Vale" e "Clube Aurora" são o mesmo clube; só com o passado, são dois. O que muda é a identidade, e tem de
    aparecer na conta: minutos somados e nota média iguais, avaliação diferente em quem jogou pelos dois nomes."""
    db, _ = _make_db(tmp_path, moves=MOVES, name="dois.db")
    _second_source(db, future=True)
    r = _past_only(db)
    assert r["jogadores"] == 60 and r["iguais"]["minutos"] == 60 and r["iguais"]["nota_anterior"] == 60
    assert r["iguais"]["modelo"] < 60 and r["maior_diferenca"] > 0
    text = "\n".join(B._past_md(r))
    assert "só com o que existia antes" in text and str(r["rho_nota"]["so_o_passado"]) in text and "do clube, do atleta e da temporada" in text
    d = r["diferenca"]                                                                       # o tamanho da mudança, não só o pior caso
    assert sum(d.values()) == r["com_nota"] <= 60 and d["nenhuma"] < r["com_nota"]
    assert f"igual em {d['nenhuma']} de {r['com_nota']} jogadores com nota" in text
    assert f"até 1 ponto em {d['ate_1']}, de 1 a 5 em {d['de_1_a_5']}, mais de 5 em {d['acima_de_5']}" in text


def test_sem_jogos_dos_dois_lados_nao_ha_o_que_descobrir(tmp_path):
    db, _ = _make_db(tmp_path, moves=MOVES, name="sem.db")
    _second_source(db, future=False)
    r = _past_only(db)
    assert r["iguais"] == {"modelo": 60, "nota_anterior": 60, "minutos": 60}
