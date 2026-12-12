"""Interruptores de fonte que FALHAM FECHADOS (rodada 28n, achado ALTO da Issue #33 / Mesa).

A FotMob fechou a API pública (HTTP 401 desde 12/2026). Nenhum caminho do app — tela, processo de fundo, CLI ou
construtor sem argumento — liga a FotMob sozinho: só `ENABLE_FOTMOB=true` (ou `enabled=True` explícito no código)
liga. Variável ausente, vazia, "false" ou qualquer valor estranho = desligada. O histórico já gravado não é tocado.
"""
from __future__ import annotations

import os
from typing import Optional

_TRUE = ("1", "true", "sim", "yes", "on")


def flag_on(name: str, explicit: Optional[bool] = None) -> bool:
    """True só com opt-in explícito (argumento True ou variável com valor verdadeiro)."""
    if explicit is not None:
        return bool(explicit)
    return str(os.getenv(name, "") or "").strip().lower() in _TRUE


def fotmob_enabled(explicit: Optional[bool] = None) -> bool:
    return flag_on("ENABLE_FOTMOB", explicit)
