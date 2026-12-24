"""Rodada 34 · L2 — abas do Understat só aparecem quando há dado guardado para aquele jogador/clube.

O Understat está fora do ar desde 16/11/2026 (conferido de novo em 24/12/2026: a página diz "We will come back soon").
Os números baixados ANTES disso continuam no lake (`us_jogadores`, `us_partidas`) e nada é apagado: quando existem
para o jogador ou o clube, a aba aparece com o aviso de que são dados guardados; quando não existem, a aba some (antes
abria sempre vazia, "Sem dados do Understat").

Alternativa legítima já na base para xG da temporada: ESPN (dados Opta, rodada 28h) — usada na página do jogo e no
Scout; ainda não alimenta esta aba (fica registrado como pendência, não como feito)."""

from __future__ import annotations

from typing import Callable, Iterable, Optional

import pandas as pd

OFFLINE_SINCE = "16/11/2026"
NOTE = (f"Fonte: Understat — fora do ar desde {OFFLINE_SINCE}. Estes são os números guardados antes disso; "
        "não há atualização até a fonte voltar.")


def _lake():
    try:
        from src.data_lake.lake import Lake

        return Lake(sqlite_path=None)
    except Exception:                                   # noqa: BLE001 — sem lake = sem aba
        return None


def _read(table: str, lake=None) -> pd.DataFrame:
    lake = lake if lake is not None else _lake()
    try:
        if lake is None or not lake.exists(table):
            return pd.DataFrame()
        return lake.read(table)
    except Exception:                                   # noqa: BLE001
        return pd.DataFrame()


def player_rows(source_names: Iterable[str], club: str, expected_age=None,
                resolver: Optional[Callable] = None, frame: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """Linhas do Understat do jogador NESTE clube (mesma resolução de identidade de antes). Vazio = esconder a aba."""
    us = frame if frame is not None else _read("us_jogadores")
    if us is None or us.empty or resolver is None:
        return pd.DataFrame()
    try:
        return resolver(us, source_names, club, expected_age=expected_age)
    except Exception:                                   # noqa: BLE001
        return pd.DataFrame()


def club_matches(us_names: Iterable[str], frame: Optional[pd.DataFrame] = None, lake=None) -> pd.DataFrame:
    """Partidas do Understat do clube. Vazio = esconder a aba."""
    names = [n for n in (us_names or []) if n]
    if not names:
        return pd.DataFrame()
    u = frame if frame is not None else _read("us_partidas", lake)
    if u is None or u.empty or not {"mandante", "visitante"} <= set(u.columns):
        return pd.DataFrame()
    return u[u["mandante"].isin(names) | u["visitante"].isin(names)].copy()


def tabs_with_optional(labels: list, optional_label: str, show: bool) -> list:
    """Lista de rótulos sem a aba opcional quando `show` é falso (a ordem das outras não muda)."""
    return [lab for lab in labels if show or lab != optional_label]
