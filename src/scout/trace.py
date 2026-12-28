"""Rodada 34 (3ª conferência do PR #52) — REGISTRO opcional dos motores do Scout: quem saiu, em que etapa e por quê.

A comparação dos motores explicava as ausências com uma CÓPIA das regras, e cópia envelhece (a das Joias já era outra).
Aqui cada motor preenche o próprio registro enquanto trabalha. Sem registro (`trace=None`, o app) nada muda: nem o
resultado, nem o caminho. Os testes comparam a saída com e sem ele.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd


class Trace:
    """`fora`: linha do mercado → (etapa, detalhe), a PRIMEIRA que a tirou. `ordem`: linhas na ordem final do motor.
    `etapas`: [(etapa, quantas saíram)] na ordem em que aconteceram, a partir de `entrada` linhas."""

    def __init__(self) -> None:
        self.fora: Dict[Any, Tuple[str, str]] = {}
        self.ordem: List[Any] = []
        self.etapas: List[Tuple[str, int]] = []
        self.entrada: Optional[int] = None

    def start(self, index: Iterable[Any]) -> None:
        if self.entrada is None:
            self.entrada = len(list(index))

    def out(self, stage: str, rows: Iterable[Any], why: str = "") -> None:
        n = 0
        for i in rows:
            if i not in self.fora:
                self.fora[i] = (stage, why)
                n += 1
        self._count(stage, n)

    def drop(self, stage: str, before: pd.Index, after: pd.Index, why: str = "") -> None:
        """Quem estava em `before` e não está em `after` saiu nesta etapa."""
        self.out(stage, before[~before.isin(after)], why)

    def _count(self, stage: str, n: int) -> None:
        for k, (s, m) in enumerate(self.etapas):
            if s == stage:
                self.etapas[k] = (s, m + n)
                return
        self.etapas.append((stage, n))

    def balance(self) -> Dict[str, Any]:
        """A conta tem de fechar: entrada = saídas + ordem."""
        gone = len(self.fora)
        return {"entrada": self.entrada, "fora": gone, "ordem": len(self.ordem),
                "fecha": self.entrada == gone + len(self.ordem)}
