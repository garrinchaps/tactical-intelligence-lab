"""Rodada 27n — classificador de intenção (Naive Bayes do zero) e o cérebro do Assistente."""

import pandas as pd


def _box():
    rows = []
    stats = {"possession_pct": (58, 42), "xg": (1.9, .7), "shots_total": (16, 8), "shots_on_target": (6, 2),
             "shots_inside_box": (11, 3), "big_chances": (3, 1), "pass_accuracy_pct": (86, 78), "passes_opp_half": (240, 120),
             "duels_won": (55, 45), "aerials_won": (18, 12), "tackles_won": (10, 14), "interceptions": (6, 9),
             "corners": (7, 3), "fouls": (10, 16), "yellow_cards": (1, 4), "crosses_accurate": (7, 2)}
    for k, (a, b) in stats.items():
        rows += [{"team_name": "Palmeiras", "stat_key": k, "value": a, "display_value": str(a)},
                 {"team_name": "Estudiantes", "stat_key": k, "value": b, "display_value": str(b)}]
    tl = pd.DataFrame([
        {"minute": 23, "team_name": "Palmeiras", "player_name": "Vitor Roque", "related_player": "Estêvão", "event_type": "Goal"},
        {"minute": 61, "team_name": "Estudiantes", "player_name": "Carrillo", "related_player": "Mendez", "event_type": "Substitution"},
        {"minute": 70, "team_name": "Palmeiras", "player_name": "Flaco López", "related_player": "Vitor Roque", "event_type": "Substitution"},
    ])
    lu = []
    for t, coach, fm, names in (("Palmeiras", "Abel Ferreira", "4-2-3-1", ["Weverton", "Gómez", "Aníbal Moreno", "Vitor Roque",
                                                                         "Estêvão", "Flaco López"]),
                                ("Estudiantes", "Eduardo Domínguez", "4-4-2", ["Muslera", "Nuñez", "Aranda", "Mendez", "Carrillo"])):
        for i, n in enumerate(names):
            lu.append({"team_name": t, "player_name": n, "formation": fm, "coach": coach,
                       "is_starter": 0 if n in ("Flaco López", "Carrillo") else 1, "position": "GK" if i == 0 else "M"})
    ps = []
    for t, n, mins, rt, extra in (("Palmeiras", "Vitor Roque", 70, 7.8, {"totalGoals": 1, "totalShots": 4}),
                                  ("Palmeiras", "Estêvão", 90, 7.4, {"chances_created": 3}),
                                  ("Palmeiras", "Gómez", 90, 7.0, {}), ("Palmeiras", "Weverton", 90, 6.9, {}),
                                  ("Palmeiras", "Aníbal Moreno", 90, 6.4, {"dispossessed": 3}),
                                  ("Estudiantes", "Aranda", 90, 6.1, {"dispossessed": 4, "dribbled_past": 3}),
                                  ("Estudiantes", "Nuñez", 90, 6.3, {"dribbled_past": 2}),
                                  ("Estudiantes", "Mendez", 61, 6.5, {}), ("Estudiantes", "Muslera", 90, 7.1, {})):
        ps.append({"team_name": t, "player_name": n, "minutes": mins, "rating": rt, "stats": dict(extra, minutes=mins)})
    return {"team_stats": pd.DataFrame(rows), "timeline": tl, "lineups": pd.DataFrame(lu), "player_stats": pd.DataFrame(ps)}


META = {"match_id": 0, "home_team_name": "Palmeiras", "away_team_name": "Estudiantes", "home_score": 1, "away_score": 0,
        "data_source": "fotmob"}


def _iso(tmp_path, monkeypatch):
    from src.intelligence.lab_ai import intent as I

    monkeypatch.setattr(I, "MODEL_PATH", tmp_path / "m.json")
    monkeypatch.setattr(I, "HISTORY_PATH", tmp_path / "h.jsonl")
    monkeypatch.setattr(I, "EXAMPLES_PATH", tmp_path / "e.jsonl")
    I._MEMO.clear()
    from src.intelligence.lab_ai import intent_nn as NN

    for k, v in (("DIR", tmp_path / "nn"), ("HIST", tmp_path / "nn" / "h.jsonl"), ("CHAMP", tmp_path / "nn" / "c.npz"),
                 ("CHAMP_META", tmp_path / "nn" / "c.json"), ("STATUS", tmp_path / "nn" / "s.json")):
        monkeypatch.setattr(NN, k, v)
    NN._MEMO.clear()
    return I


def test_intent_classifier_understands_user_questions(tmp_path, monkeypatch):
    I = _iso(tmp_path, monkeypatch)
    res = I.train()
    assert res["acerto_validacao"] >= .8 and res["exemplos"] >= 3000 and res["acerto_real"] >= .85
    cases = {"quem fez o gol e em que minuto da partida": "gols",
             "onde o esztudiantes deveria ter ido melhor?": "erros_time",
             "onde o palmeiras marcava pior?": "defesa_fragil",
             "o que o abel ferreira fez de diverente?": "tecnico",
             "o abel ferreira poderia ter suubstituido alguem e nao o fez?": "sub_faltou",
             "detalhe isso em palavrass então, de um veredito": "veredito",
             "no proximo jogo, o que voce mudaria para o palmeiras criar mais?": "proximo_plano"}
    for q, y in cases.items():
        assert I.classify(q)[0] == y, q
    I.add_example("e a bola parada, como foi?", "estatistica")
    assert ("e a bola parada, como foi?", "estatistica") in I.dataset()


def test_brain_answers_specific_questions(tmp_path, monkeypatch):
    _iso(tmp_path, monkeypatch)
    from src.intelligence.lab_ai import brain as B

    box = _box()
    r = B.respond("quem fez o gol e em que minuto da partida?", META, None, box)
    assert r["intent"] == "gols" and "23'" in r["markdown"] and "Vitor Roque" in r["markdown"] and "Estêvão" in r["markdown"]
    r = B.respond("como jogou aranda?", META, None, box)
    assert r["intent"] == "jogador" and "Aranda" in r["markdown"]
    r = B.respond("como jogou o messi?", META, None, box)
    assert "não encontrei" in r["markdown"]
    r = B.respond("onde o esztudiantes deveria ter ido melhor?", META, None, box)
    assert r["team"] == "Estudiantes" and "xG" in r["markdown"]
    r = B.respond("o que o abel ferreira errou?", META, None, box)
    assert r["intent"] == "tecnico" and r["team"] == "Palmeiras" and "Abel Ferreira" in r["markdown"]
    r = B.respond("o abel ferreira poderia ter substituido alguem e nao o fez?", META, None, box)
    assert r["intent"] == "sub_faltou" and "Aníbal Moreno" in r["markdown"]
    r = B.respond("onde o estudiantes deveria prestar atenção no intervalo?", META, None, box)
    assert r["intent"] == "intervalo" and "1º tempo" in r["markdown"]
    r = B.respond("no proximo jogo o que voce mudaria para o estudiantes criar mais?", META, None, box)
    assert r["intent"] == "proximo_plano" and r["team"] == "Estudiantes"
    mem = {"intent": "erros_time", "team": "Estudiantes"}
    r = B.respond("detalhe isso em palavras, de um veredito", META, None, box, memory=mem)
    assert "Veredito" in r["markdown"] and "Estudiantes" in r["markdown"]
    r = B.respond("e o outro time?", META, None, box, memory=mem)
    assert r is not None and "Palmeiras" in r["markdown"]


def test_brain_is_honest_without_shot_map(tmp_path, monkeypatch):
    _iso(tmp_path, monkeypatch)
    from src.intelligence.lab_ai import brain as B

    r = B.respond("onde o palmeiras marcava pior?", META, None, _box())
    assert r["intent"] == "defesa_fragil"
    assert "Limite" in r["markdown"] or "não traz" in r["markdown"]
