"""Rodada 28t — fila TIL-001…024 da Mesa (o que foi reproduzido no código e corrigido)."""

import itertools
import os
import subprocess
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- TIL-011 / TIL-017 / TIL-019 — atualização
def test_til011_script_para_quando_o_pull_falha():
    s = (ROOT / "scripts" / "atualizar_tudo.ps1").read_text(encoding="utf-8-sig")
    assert "git pull --ff-only" in s and 'throw "CÓDIGO NÃO ATUALIZADO"' in s
    assert "SemCodigoNovo" in s                                    # seguir com o código antigo só se pedir
    # o "Tudo pronto" só aparece depois do resumo e quando nenhuma etapa falhou
    assert s.index("Resumo:") < s.rindex("Tudo pronto")
    assert "exit 1" in s[s.index("Resumo:"):s.rindex("Tudo pronto")]
    assert "terminou com aviso — sigo para a próxima etapa" not in s
    assert "git reset" not in s and "git clean" not in s and "stash push -m" in s   # nada local é descartado


def test_til011_arquivos_que_o_app_reescreve_nao_sao_versionados():
    tracked = subprocess.run(["git", "ls-files", "data/perf.jsonl"], cwd=ROOT, capture_output=True, text=True).stdout
    assert tracked.strip() == ""
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "data/perf.jsonl" in gi
    from src.data_hub import sync

    assert str(sync.LOCAL_COVERAGE).startswith("data")             # a sincronização não reescreve docs/COBERTURA.md


@pytest.mark.parametrize("res,state", [
    ({"status": "OK", "added": 3, "updated": 0}, "CONCLUÍDO COM DADOS"),
    ({"status": "OK", "added": 0, "updated": 0}, "SEM NOVIDADES"),
    ({"status": "OK", "dias": 7, "resultados": 0, "detalhes": 0}, "SEM NOVIDADES"),
    ({"status": "DESATIVADA"}, "DESATIVADO"),
    ({"status": "COTA"}, "BLOQUEADO"),
    ({"status": "OK", "jogos": 0, "recusado": True}, "BLOQUEADO"),
    ({"status": "OK", "detalhes": 0, "acesso_negado": 401}, "BLOQUEADO"),
    ({"status": "ERRO", "message": "x"}, "FALHOU"),
])
def test_til019_estado_honesto_de_cada_etapa(res, state):
    from src.data_hub.sync import step_state

    assert step_state(res) == state


def test_til019_codigo_de_saida():
    from src.data_hub.sync import exit_code

    assert exit_code({"a": {"status": "DESATIVADA"}, "b": {"status": "OK", "added": 0}}) == 3
    assert exit_code({"a": {"status": "OK", "added": 2}}) == 0
    assert exit_code({"a": {"status": "OK", "added": 2}, "b": {"status": "ERRO"}}) == 1


def test_til017_modulo_de_minutos_existe_e_roda_como_comando():
    import importlib

    m = importlib.import_module("src.data_hub.minutes")
    assert callable(getattr(m, "repair_all", None))
    src = (ROOT / "src" / "data_hub" / "minutes.py").read_text(encoding="utf-8")
    assert '__name__ == "__main__"' in src


# ---------------------------------------------------------------- TIL-012 — testes nunca abrem a base real
def test_til012_testes_usam_banco_temporario():
    p = os.environ.get("TACTICAL_DB_PATH", "")
    assert p and "til_testes_" in p
    from src.data_hub.db import DataHubDB

    assert "til_testes_" in str(DataHubDB(db_path=None).db_path)


# ---------------------------------------------------------------- TIL-009 — sujeitos do plano
def _team(poss, longs, ppda, crosses, crosses_conc, xg_conc, touches=20):
    return {"jogos": 10, "perfil": {"posse_pct": poss, "pct_bolas_longas": longs, "ppda_aprox": ppda,
                                    "cruzamentos": crosses, "cruzamentos_contra": crosses_conc, "xg_contra": xg_conc,
                                    "toques_area": touches}}


PROFILES = [_team(69, 6, 7, 14, 10, 1.2), _team(40, 18, 14, 22, 22, 1.6), _team(57, 9, 9, 18, 16, 1.0)]
REF = {"posse_pct": 50, "xg": 1.3, "pct_bolas_longas": 11, "ppda_aprox": 10, "cruzamentos": 16, "toques_area": 22}


@pytest.mark.parametrize("me,rival", [("Barcelona", "Real Sociedad"), ("Real Sociedad", "Barcelona"),
                                      ("Cruzeiro", "Villa Nova"), ("Villa Nova", "Cruzeiro")])
@pytest.mark.parametrize("pm,pr", list(itertools.product(range(3), repeat=2)))
def test_til009_protecao_nunca_manda_pressionar_o_proprio_time(me, rival, pm, pr):
    from src.squad.patterns import mechanisms

    for x in mechanisms(me, rival, PROFILES[pm], PROFILES[pr], REF, attack=False):
        acao = x["acao"]
        assert acao.startswith("PROTEGER:")
        assert f"construção de {me}" not in acao
        assert f"mover o bloco de {me}" not in acao
        assert f"{me} deixa cruzar" not in acao
        assert not acao.startswith(f"PROTEGER: recuperar e acelerar — {me}")
    for x in mechanisms(me, rival, PROFILES[pm], PROFILES[pr], REF, attack=True):
        assert f"construção de {me}" not in x["acao"]               # no ataque o alvo é sempre o rival


# ---------------------------------------------------------------- TIL-022 — placeholders e pé desconhecido
def test_til022_bloco_coletivo_nao_vira_jogador_e_pe_desconhecido_nao_gera_instrucao():
    from src.squad.game_plan import is_person, plan_text

    assert not is_person("nosso bloco") and not is_person("nossos zagueiros/volantes") and is_person("Raphinha")
    mu = {"forcar": [{"atacante": "nosso bloco", "defensor": "Sergio Gómez", "titulo": "Deixar cruzar quem erra",
                      "acao": "FORÇAR: fechar o meio e empurrar o jogo para o lado de Sergio Gómez", "nivel": "claro"},
                     {"atacante": "Raphinha", "defensor": "Aramburu", "papel_atacante": "LW", "dimensao": "drible",
                      "acao": "FORÇAR: 1 contra 1", "nivel": "claro"}]}
    txt = plan_text("Barcelona", "Real Sociedad", mu, foot_of=lambda n: None)
    assert "**nosso bloco**" not in txt and "pé preferido de nosso bloco" not in txt
    assert "Raphinha" in txt and "sem instrução de domínio" in txt
    assert "dominar com o pé mais longe" not in txt


def test_til022_cartao_coletivo_mostra_o_alvo():
    from src.ui.matchday_view import finding_card

    h = finding_card(1, {"atacante": "nosso bloco", "defensor": "Sergio Gómez", "titulo": "Deixar cruzar",
                         "evidencia": "e", "acao": "a", "nivel": "claro"})
    assert "nosso bloco" not in h and "Alvo (ação coletiva)" in h and "Sergio Gómez" in h


# ---------------------------------------------------------------- TIL-024 — nota estimada nunca parece nota real
def test_til024_sem_overall_no_scout_fica_sem_avaliacao(monkeypatch):
    from src.scout import snapshot as S
    from src.ui import matchday_view as MV

    monkeypatch.setattr(S, "find_player", lambda *a, **k: None)
    out = MV.unified_quality([{"jogador": "Fulano", "nota": 4.0, "x": 1, "y": 1}], "Time")
    assert out[0]["qualidade"] is None and not out[0].get("qualidade_estimada")
    assert "—" in MV._dot(out[0], 50, 50, "#000") and "40" not in MV._dot(out[0], 50, 50, "#000")


# ---------------------------------------------------------------- TIL-008 — lesões vencidas
@pytest.mark.parametrize("text,checked,state", [
    ("Mid December 2026", "2026-12-10", "vencida"),       # relatório de 18/12/2026
    ("Early January 2027", "2026-12-15", "ativa"),
    ("Late February 2027", "2026-11-01", "desatualizada"),
    ("Knee injury", "2026-12-17", "ativa"),
    ("Knee injury", None, "desatualizada"),
    ("", "2026-12-17", ""),
])
def test_til008_validade_da_lesao(text, checked, state):
    from src.squad.injury_status import classify

    assert classify(text, checked, today=date(2026, 12, 18))[0] == state


def test_til008_vencida_sai_dos_desfalques_ativos():
    from src.squad.injury_status import annotate

    r = pd.DataFrame({"name": ["A", "B"], "lesao": ["Mid December 2026", "Early January 2027"],
                      "fetched_at": ["2026-12-10", "2026-12-16"]})
    out = annotate(r, "fetched_at", today=date(2026, 12, 18))
    assert out.loc[0, "lesao"] == "" and out.loc[0, "lesao_estado"] == "vencida"
    assert "previsão de volta" in out.loc[0, "lesao_nota"] and out.loc[0, "lesao_fonte"] == "Mid December 2026"
    assert out.loc[1, "lesao"] == "Early January 2027"


def test_til008_meados_de_dezembro_vence_no_dia_15():
    from src.squad.injury_status import expected_return

    assert expected_return("Mid December 2026") == date(2026, 12, 15)
    assert expected_return("Late February 2027") == date(2027, 2, 28)
    assert expected_return("lesionado") is None


# ---------------------------------------------------------------- TIL-006 / TIL-007 — janelas e disponibilidade
def test_til006_007_textos_dizem_a_janela_e_explicam_a_chance():
    from src.squad.matchday import availability, reasons

    row = {"nome": "Gabriel Jesus", "titular_temporada": 4, "jogos_temporada": 40, "titular_ult5": 2,
           "comecou_ultimo": True, "janela": "últimos 40 jogos com escalação na base (01/01/2026 a 15/12/2026)",
           "prob_titular": 19, "prob_explica": "4/40 na janela × 50% + 2/5 nos últimos 5 × 35% + começou o último × 15%",
           "posicoes": {}, "gols": 3, "assistencias": 1}
    txt = " | ".join(reasons(row, "ST", pd.DataFrame(), 40))
    assert "da temporada" not in txt and "não é a temporada oficial" in txt
    assert "NÃO é o titular provável" in txt and "chance de começar 19%" in txt
    assert "fase recente pesa a favor" not in txt or "40" in txt
    assert availability({"indisponivel": "Lesão"}) == "confirmado fora"
    assert availability({"duvida": "fora dos 3 últimos"}) == "dúvida"
    assert availability({"no_elenco_atual": None}).startswith("sem informação atual")
    assert availability({"no_elenco_atual": True, "prob_titular": 70}) == "provável titular"


# ---------------------------------------------------------------- TIL-014 — validade do cache em disco
def test_til014_janela_de_validade_muda_a_chave():
    from src.ui.team_report_view import ROSTER_TTL_S, ttl_bucket

    assert ttl_bucket(now=0) == ttl_bucket(now=ROSTER_TTL_S - 1)
    assert ttl_bucket(now=ROSTER_TTL_S) == ttl_bucket(now=0) + 1
    src = (ROOT / "src" / "ui" / "team_report_view.py").read_text(encoding="utf-8")
    assert 'ttl=6 * 3600, max_entries=32, persist="disk"' not in src


def test_til014_nenhum_cache_em_disco_promete_ttl():
    import re

    for p in (ROOT / "src").rglob("*.py"):
        for dec in re.findall(r"@st\.cache_data\(([^)]*)\)", p.read_text(encoding="utf-8")):
            assert not ("persist" in dec and "ttl" in dec), (p, dec)


# ---------------------------------------------------------------- TIL-013 — moda vetorizada = Series.mode
def test_til013_moda_vetorizada_igual_a_mode():
    from src.scout.evaluation import _group_mode

    rng = np.random.default_rng(1)
    df = pd.DataFrame({"k": rng.integers(0, 50, 2000), "v": rng.choice(list("ABCDE"), 2000)})
    fast = _group_mode(df, ["k"], "v")
    slow = df.groupby("k")["v"].agg(lambda x: x.mode().iat[0])
    assert fast.sort_index().tolist() == slow.sort_index().tolist()


# ---------------------------------------------------------------- TIL-020 — estabilidade explicada e contagem certa
def test_til020_reservas_pela_regra_de_35_e_estabilidade_explicada():
    from src.scout.evaluation import validate

    rng = np.random.default_rng(3)
    rows = []
    for p in range(40):
        skill = rng.normal(6.8, .5)
        for i in range(14):
            rows.append({"core": f"p{p}", "comp": "L", "day": f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", "minutes": 90,
                         "rating": skill + rng.normal(0, .3), "role": "ST" if p % 2 else "CB"})
    ev = pd.DataFrame({"minutes": [900, 1000, 1200], "temporada": [70, 71, 72], "min_share": [.30, .37, .8],
                       "n_metrics": [10, 10, 10], "desempenho_90": [60, 61, 62]})
    v = validate(pd.DataFrame(rows), ev)
    assert v["reservas_no_ranking_temporada"] == 1 and v["limitrofes_35_40_no_ranking"] == 1
    assert v["estabilidade_leitura"] in ("alta", "moderada", "baixa")
    assert v["estabilidade_temporada_inteira"] >= v["estabilidade_turnos"]
    assert set(v["estabilidade_por_familia"]) == {"ST", "CB"}


def test_til018_metricas_do_classificador_explicadas():
    from src.intelligence.lab_ai.intent_nn import METRICS_GLOSSARY

    assert "não é generalização" in METRICS_GLOSSARY["acerto_validacao"]
    assert "generalização" in METRICS_GLOSSARY["acerto_banco"]
    assert "campeã antiga continua em uso" in METRICS_GLOSSARY["promovida"]
    src = (ROOT / "src" / "ui" / "pages" / "intent_view.py").read_text(encoding="utf-8")
    assert "só entra em uso se acertar mais a prova real" not in src


# ---------------------------------------------------------------- fadiga: carga e recuperação (camada separada)
@pytest.mark.parametrize("dates,mins,role,level", [
    (["2026-12-16", "2026-12-14", "2026-12-11"], [90, 90, 90], "CM", "alta"),          # 270 min em 7 dias
    (["2026-12-16", "2026-12-14"], [90, 25], "ST", "alta"),                            # 2 jogos em 7 dias, 2 de descanso
    (["2026-12-14", "2026-12-07"], [90, 90], "CB", "normal"),
    (["2026-12-16"], [90], "LB", "média"),                                             # 90 min e 2 dias de descanso
    (["2026-12-15", "2026-12-12"], [None, None], "CM", "sem dado de minutos"),         # fonte sem minutos ≠ zero
])
def test_carga_por_minutos_e_descanso(dates, mins, role, level):
    from src.squad.load import player_load

    g = pd.DataFrame({"data": dates, "minutos": mins})
    r = player_load(g, "2026-12-18", role)
    assert r["nivel"] == level, r


def test_carga_nao_muda_a_qualidade_e_explica():
    from src.squad.load import player_load
    from src.squad.matchday import reasons

    r = player_load(pd.DataFrame({"data": ["2026-12-16", "2026-12-14", "2026-12-11"], "minutos": [90, 90, 90]}),
                    "2026-12-18", "CM")
    assert "270 min em 7 dias" in r["porque"] and "não mede distância" in r["premissa"]
    row = {"nome": "X", "carga": r["nivel"], "carga_porque": r["porque"], "posicoes": {}}
    txt = " ".join(reasons(row, "CM", pd.DataFrame(), 10))
    assert "carga alta" in txt and "não mede lesão" in txt


# ---------------------------------------------------------------- TIL-001 (tabela do painel do clube com 32–34 jogos)
def _league_catalog(n_sources=5):
    teams = [f"Clube {chr(65 + i)}" for i in range(20)]
    rows, mid = [], 1
    day0 = pd.Timestamp("2026-01-28")
    rot = teams[1:]
    rounds = []
    for r in range(19):  # método do círculo: cada time joga 1 vez por rodada
        cur = [teams[0]] + rot
        rounds.append([(cur[i], cur[19 - i]) for i in range(10)])
        rot = rot[-1:] + rot[:-1]
    rounds += [[(a, h) for h, a in rd] for rd in rounds]  # returno
    for k, rd in enumerate(rounds):
        date = (day0 + pd.Timedelta(days=7 * k)).date().isoformat()
        for j, (h, a) in enumerate(rd):
            for s in range(n_sources):
                rows.append({"match_id": mid, "home_team_name": h, "away_team_name": a, "home_score": (k + j) % 4,
                             "away_score": (k * 3 + j) % 3, "match_date": date,
                             "competition_name": "Brasileirão Série A", "season_name": "2026",
                             "data_level": "RESULT", "source": f"fonte{s}"})
                mid += 1
    return pd.DataFrame(rows), teams


def test_til001_tabela_do_clube_tem_38_jogos_com_varias_fontes(monkeypatch):
    from src.analytics import team_report as TR

    cat, teams = _league_catalog()
    assert len(cat) == 1900

    class DB:
        def stable_version(self):
            return 1

        def catalog_memo(self, v):
            return cat
    r = TR.team_ranks(DB(), [teams[0]])
    t = r["tabela"]
    assert len(t) == 20
    assert set(t["J"]) == {38}, t[["time", "J"]].to_string()
    assert r["jogos"] == 38


# ---------------------------------------------------------------- TIL-010 (gols esperados inflados entre níveis)
def test_til010_forca_entre_niveis_diferentes_e_puxada_para_a_media():
    from src.analytics import score_probs as SP

    forte = {"jogos": 40, "jogos_efetivos": 15, "ataque": 2.5, "defesa": .9, "competicoes": ["Brasileirão Série A"]}
    fraco = {"jogos": 40, "jogos_efetivos": 15, "ataque": .9, "defesa": 2.4, "competicoes": ["Mineiro Módulo II"]}
    mesmo = dict(fraco, competicoes=["Brasileirão Série A"])
    sem = SP.expected_goals(forte, mesmo)
    entre = SP.expected_goals(forte, fraco)
    assert sem["entre_niveis"] is False and entre["entre_niveis"] is True
    assert sem["mandante"] > 4          # o caso do 4,48: mesma conta, níveis tratados como iguais
    assert entre["mandante"] < 3.2       # metade do desvio de cada força
    assert entre["mandante"] > entre["visitante"]   # o favorito continua favorito
    p = SP.outcome(SP.score_matrix(entre["mandante"], entre["visitante"]))
    assert max(p.values()) < .8


def test_til010_backtest_documentado_e_melhor_que_o_ingenuo():
    from src.analytics import score_probs as SP

    b = SP.BACKTEST
    assert b["brier_1x2"] < b["brier_ingenuo"] and b["logloss"] < b["logloss_ingenuo"]
