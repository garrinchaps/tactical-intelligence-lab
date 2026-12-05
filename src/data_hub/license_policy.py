"""Política de licença por fonte para tudo que SAI pela API (matriz rota → acesso → fonte combinada na Mesa).

ALLOW                   pode ser publicado.
ALLOW_WITH_ATTRIBUTION  pode, com o crédito em `ATTRIBUTION`.
HOLD                    não sai até alguém conferir os termos (fonte boa, mas a licença de redistribuição não foi
                        verificada para uso público).
EXCLUDE                 não sai nunca pela API (sem contrato, uso pessoal, termos que proíbem redistribuição).

Fonte que não está na tabela (nova, desconhecida, vazia, simulada ou upload) é HOLD: falha fechada.
O app no PC do dono continua lendo tudo; isto só vale para a API (e para o site que lê dela).
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional

ALLOW, ATTRIB, HOLD, EXCLUDE = "ALLOW", "ALLOW_WITH_ATTRIBUTION", "HOLD", "EXCLUDE"

POLICY: Dict[str, str] = {
    "openfootball": ALLOW,          # CC0
    "intl": ALLOW,                  # CC0 (martj42/international_results) — fora da matriz original; CC0 como o openfootball
    "wyscout": ATTRIB,              # CC BY 4.0
    "statsbomb": HOLD,              # uso livre com crédito + Media Pack: conferir antes de publicar
    "api_football": HOLD,
    "football_data": HOLD,
    "cbf": HOLD,
    "fotmob": EXCLUDE,
    "espn": EXCLUDE,
    "transfermarkt": EXCLUDE,
    "understat": EXCLUDE,
    "fdcouk": EXCLUDE,
    "open_matchday": EXCLUDE,
}

ATTRIBUTION: Dict[str, str] = {
    "wyscout": "Wyscout Public Dataset — Pappalardo et al., Scientific Data 6:236 (2019), CC BY 4.0.",
}

PUBLIC = (ALLOW, ATTRIB)


def level(source: Optional[str]) -> str:
    return POLICY.get(str(source or "").strip().lower(), HOLD)


def mode() -> str:
    """`TIL_API_FONTES=todas` libera tudo (API privada do dono); qualquer outro valor = só fontes públicas."""
    return "todas" if os.getenv("TIL_API_FONTES", "publicas").strip().lower() == "todas" else "publicas"


def allowed_sources() -> Optional[List[str]]:
    """Lista das fontes que podem sair, ou None quando o modo é `todas` (sem filtro)."""
    if mode() == "todas":
        return None
    return sorted(k for k, v in POLICY.items() if v in PUBLIC)


def sql_filter(column: str = "data_source") -> tuple[str, tuple]:
    """Trecho SQL para entrar no WHERE ANTES de COUNT/ORDER/LIMIT/OFFSET (a fonte barrada nunca ocupa vaga de página)."""
    allowed = allowed_sources()
    if allowed is None:
        return "", ()
    marks = ",".join("?" * len(allowed))
    return f"LOWER({column}) IN ({marks})", tuple(allowed)


def is_public(source: Optional[str]) -> bool:
    return allowed_sources() is None or level(source) in PUBLIC
