"""Rodada 28h (Mesa: ASSIST-ENTITY-IDENTITY-001) — o goleiro da final de 2022 é Emiliano Martínez (súmula da FIFA).
O encurtador "primeiro + último nome" transformava o registro "Damián Emiliano Martínez" em "Damián Martínez"."""
import pandas as pd

from src.preprocessing.event_cleaner import EventPreprocessor


def _df(names, mid):
    return pd.DataFrame({"match_id": mid, "period": 1, "index_num": range(len(names)), "type_name": "Pass",
                         "team_name": "Argentina", "minute": 1, "second": 0, "player_name": names, "pass_recipient_name": names[::-1],
                         "x": 50.0, "y": 40.0})


def test_final_2022_uses_the_name_players_are_known_by():
    out = EventPreprocessor.process_match_events(
        _df(["Damián Emiliano Martínez", "Lautaro Javier Martínez", "Lisandro Martínez", "Enzo Jeremías Fernández"],
            3869685))
    names = set(out["player_name"])
    assert "Emiliano Martínez" in names and "Damián Martínez" not in names
    assert {"Lautaro Martínez", "Lisandro Martínez", "Enzo Fernández"} <= names       # homônimos continuam separados
    assert "Emiliano Martínez" in set(out["pass_recipient_name"])


def test_without_lineup_keeps_old_rule_and_other_sources_untouched(monkeypatch):
    from src.data_hub.sources import statsbomb as S

    monkeypatch.setattr(S, "nicknames", lambda mid: {})
    out = EventPreprocessor.process_match_events(_df(["Fulano Beltrano Ciclano"], 1234))
    assert out["player_name"].iloc[0] == "Fulano Ciclano"
    called = []
    monkeypatch.setattr(S, "nicknames", lambda mid: called.append(mid) or {"Fulano Beltrano Ciclano": "X"})
    EventPreprocessor.process_match_events(_df(["Fulano Beltrano Ciclano"], 11_000_000_005))   # OpenPlay: não consulta
    assert called == []
