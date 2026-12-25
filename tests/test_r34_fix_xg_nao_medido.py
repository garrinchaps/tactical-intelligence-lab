"""Rodada 34 — "16 finalizações (xG 0)": xG que a fonte não mede não vira zero.

O resumo da ESPN traz os chutes pela narração: minuto, autor e zona, sem xG. O Assistente somava as lacunas e escrevia "xG 0" em 27 frases diferentes nas
165 perguntas da prova, e concluía: "a pior relação passe → criação foi do Atlético-MG: xG 0 × 0". Agora diz os chutes, compara por eles e avisa."""
import importlib.util
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from src.intelligence import box_analyst as BA
from src.intelligence.lab_ai import benchmark as BM, brain as B, reasoning as R
from src.intelligence.lab_ai.clean import clean

ROOT = Path(__file__).resolve().parents[1]
ZERO = re.compile(r"[^\n]*xG[^\n]{0,40}?(?<![\d,.])0(?:[,.]0+)?(?![\d,.%'])[^\n]*", re.I)
SHOTS = [("Atlético-MG", "Meia ATL", 12, "Miss", 98, 30), ("Atlético-MG", "Kevin Castaño", 30, "Miss", 94, 40), ("Atlético-MG", "Volante ATL 2", 40, "AttemptSaved", 96, 42),
         ("Atlético-MG", "Ponta ATL E", 50, "Blocked", 105, 20), ("Atlético-MG", "Centroavante ATL", 55, "AttemptSaved", 110, 38), ("Atlético-MG", "Centroavante ATL", 80, "Miss", 109, 41),
         ("Boca Juniors", "Miguel Merentiel", 16, "Goal", 112, 40), ("Boca Juniors", "Miguel Merentiel", 20, "Miss", 108, 36), ("Boca Juniors", "Sebastián Villa", 24, "AttemptSaved", 106, 50),
         ("Boca Juniors", "Sebastián Villa", 27, "AttemptSaved", 107, 52), ("Boca Juniors", "Tomás Aranda", 44, "AttemptSaved", 100, 40), ("Boca Juniors", "Tomás Aranda", 47, "Miss", 99, 44),
         ("Boca Juniors", "Atacante BOC 2", 58, "Miss", 107, 38), ("Boca Juniors", "Lautaro Blanco", 62, "AttemptSaved", 103, 20), ("Boca Juniors", "Sebastián Villa", 70, "Goal", 109, 44)]


def game(xg=None):
    g = BM.atletico_boca()
    g.shots = pd.DataFrame([dict(match_id=1, team_name=t, player_name=p, minute=m, outcome=o, x=x, y=y, xg=xg, xgot=None, situation="RegularPlay", shot_type="RightFoot",
                                 source="espn_narracao" if xg is None else "espn_opta", own_goal=0) for t, p, m, o, x, y in SHOTS])
    return g


def questions(g):
    spec = importlib.util.spec_from_file_location("bateria", ROOT / "scripts/seminario/8_bateria_box.py")
    bat = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bat)
    names = dict(A=g.home, B=g.away, pa="Meia ATL", pb="Miguel Merentiel")
    qs = [t for _, t in BM.BROAD] + [q for q, _ in BM.CASES] + list(bat.QUESTIONS)
    long = json.loads((ROOT / "scripts/seminario/perguntas_compostas.json").read_text(encoding="utf-8"))
    for q in long if isinstance(long, list) else next(v for v in long.values() if isinstance(v, list)):
        qs.append(q if isinstance(q, str) else q.get("pergunta") or q.get("q") or "")
    for q in qs + ["Em qual tempo o {B} jogou melhor?", "Como o {A} administrou o placar?", "o que mudou depois do primeiro gol?"]:
        yield re.sub(r"\{(A|B|pa|pb)\}", lambda m: names[m.group(1)], q)


def ask(g, q):
    return clean((B.respond(q, g.meta, None, {}, _game=g) or {}).get("markdown", ""), q)


def test_nenhuma_resposta_inventa_xg_zero():
    g = game()
    wrong = {m.group(0).strip()[:160]: q[:70] for q in questions(g) for m in ZERO.finditer(ask(g, q))}
    assert not wrong


@pytest.mark.parametrize("q, want, never", [
    ("o Boca Juniors jogou melhor no primeiro ou no segundo tempo?", "esta fonte não mede o xG", "xG a favor"),
    ("Quem teve a pior relação entre quantidade de passes e criação de oportunidades?", "chutes por 100 passes", "xG"),
    ("Quem entrou e conseguiu alterar o ritmo da partida?", "nos 15 min antes", "(xG")])
def test_sem_xg_a_conta_e_por_chutes_e_a_resposta_diz(q, want, never):
    a = ask(game(), q)
    assert want in a and never not in a, a


def test_sem_o_minuto_dos_chutes_nao_ha_antes_e_depois_da_troca():
    a = ask(BM.atletico_boca(), "Quem entrou e conseguiu alterar o ritmo da partida?")          # 9 finalizações no jogo, sem mapa de chutes
    assert "0 chutes" not in a and "— — min" not in a and "dá para medir a mudança de ritmo" in a and "Reserva ATL entrou" in a


def test_com_xg_medido_nada_muda():
    g = game(.12)
    a = ask(g, "o Boca Juniors jogou melhor no primeiro ou no segundo tempo?")
    assert "xG a favor" in a and "(xG 0,60)" in a
    assert R._window_stats(g, 0, 45)["Boca Juniors"] == {"chutes": 5.0, "xg": pytest.approx(.6)}
    assert R._window_stats(game(), 0, 45)["Boca Juniors"] == {"chutes": 5.0}
    assert R._window_stats(g, 0, 10)["Boca Juniors"]["xg"] == 0                              # medido e sem chute no trecho: aí é zero


def test_o_motor_de_estatisticas_tambem():
    b = {"como_sofreu": {"defensor": "A", "atacante": "B", "chutes": 16, "xg": None, "dentro_da_area": 11, "fora_da_area": 5,
                         "por_situacao": [{"situacao": "bola parada", "chutes": 9, "xg": None, "gols": 0}], "por_lado": {}, "corredores_do_atacante_pct": {}, "quem_finalizou": {}}}
    assert "xG" not in BA.write(b) and "16 finalizações a B" in BA.write(b)
    b = {"historia_box": {"times": ["A", "B"], "finalizacoes": {"A": {"chutes": 4, "xg": None, "chutes_dentro_da_area": 2}, "B": {"chutes": 9, "xg": 1.3, "chutes_dentro_da_area": 6}}}}
    assert "A 4 chutes" in BA.write(b) and "xG 1.3 em 9" in BA.write(b)
    assert BA._xg_total(game().shots) is None and BA._xg_total(game(.1).shots) == pytest.approx(1.5) and BA._xg_total(game().shots.iloc[:0]) == 0


def test_a_pagina_do_jogador_mostra_lacuna():
    from src.ui.pages.players_search import _known_total

    assert _known_total(pd.Series([None, None])) == "—" and _known_total(pd.Series([None, None]), 2) == "—"
    assert _known_total(pd.Series([0, None])) == "0" and _known_total(pd.Series([.31, .4, None]), 2) == "0,71"
