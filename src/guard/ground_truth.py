"""Módulo 7.2 — GroundTruthSet: conjunto fechado de métricas que compôs o contexto da geração."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


@dataclass(frozen=True)
class Fact:
    path: str        # caminho no JSON (ex.: blocos.defesa_no_recorte.duelos_no_setor)
    value: float
    note: str = ""   # número tirado de um TEXTO das evidências: as palavras logo depois dele ("5 passes em 10 s")

    @property
    def parent(self) -> str:
        return self.path.rsplit(".", 1)[0] if "." in self.path else ""

    @property
    def leaf(self) -> str:
        return re.sub(r"\[\d+\]", "", self.path.rsplit(".", 1)[-1])


class GroundTruthSet:
    def __init__(self, facts: List[Fact], labels: Optional[Dict[str, str]] = None):
        self.facts = facts
        self.values = np.array([f.value for f in facts], dtype=float) if facts else np.zeros(0)
        # textos curtos do MESMO objeto do número (ex.: {"name": "Total shots", "home": 18}) → dão nome à métrica
        self.labels: Dict[str, str] = labels or {}

    def context(self, fact: Fact) -> str:
        """Caminho do fato + rótulos de texto do objeto onde ele está (para saber DE QUE métrica é o número)."""
        return f"{fact.path} {fact.note} {self.labels.get(fact.parent, '')}"

    def subset(self, keep: List[bool]) -> "GroundTruthSet":
        return GroundTruthSet([f for f, k in zip(self.facts, keep) if k], self.labels)

    @classmethod
    def from_evidence(cls, evidence: Any, skip_keys: Tuple[str, ...] = ("user_query", "generated_at")) -> "GroundTruthSet":
        facts: List[Fact] = []
        labels: Dict[str, str] = {}

        def walk(obj: Any, path: str) -> None:
            if isinstance(obj, dict):
                words = [v for k, v in obj.items() if isinstance(v, str) and len(v) <= 80 and k not in skip_keys]
                if words:
                    labels[path] = " ".join(words)
                for k, v in obj.items():
                    if k in skip_keys:
                        continue
                    walk(v, f"{path}.{k}" if path else str(k))
            elif isinstance(obj, (list, tuple)):
                for i, v in enumerate(obj):
                    walk(v, f"{path}[{i}]")
            elif isinstance(obj, bool) or obj is None:
                return
            elif isinstance(obj, (int, float, np.integer, np.floating)):
                v = float(obj)
                if np.isfinite(v):
                    facts.append(Fact(path, v))
            elif isinstance(obj, str):
                # números citados em textos prontos das evidências (ex.: diagnósticos)
                for mt in re.finditer(r"(?<![\w.])(\d+(?:[.,]\d+)?)((?:\s+[^\W\d_]+){0,3})", obj):
                    try:
                        facts.append(Fact(f"{path}#texto", float(mt.group(1).replace(",", ".")), mt.group(2).strip()))
                    except ValueError:
                        pass

        walk(evidence, "")
        return cls(facts, labels)

    def __len__(self) -> int:
        return len(self.facts)
