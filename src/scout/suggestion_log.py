"""Registro do que o Scout sugeriu (data/learning/scout_sugestoes.jsonl, só neste computador). Sem ele não há como conferir, daqui a um ano, se as
listas acertaram: a fotografia é trocada a cada atualização. Guarda data, lista, clube, posição, nomes na ORDEM da tela, nota e versões — nunca
valor de mercado. A mesma lista é gravada uma vez por dia."""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import pandas as pd

PATH = Path("data/learning/scout_sugestoes.jsonl")
_SEEN: set = set()
_LOCK = threading.Lock()


def _clean(v: Any) -> Any:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    return v if isinstance(v, str) else round(float(v), 1)


def record(lista: str, clube: str, nomes: pd.DataFrame, posicao: str = "", path: Optional[Path] = None) -> bool:
    """True se gravou. Falha de disco ou lista vazia devolve False e não derruba a tela."""
    if nomes is None or nomes.empty or "nome" not in nomes:
        return False
    from src.scout import note_method

    try:
        from src.ui.perf import app_version

        version = app_version()
    except Exception:                              # noqa: BLE001 — sem git ao lado, o registro sai sem a versão do código
        version = None
    target = Path(path or PATH)
    now = datetime.now(timezone.utc)
    cols = [c for c in ("nome", "clube", "pid", "papel", "qualidade", "potencial") if c in nomes]
    rows = [{c: _clean(r[c]) for c in cols} for r in nomes[cols].head(60).to_dict("records")]
    body = {"lista": lista, "clube": str(clube), "posicao": str(posicao or ""), "metodologia": note_method.VERSION, "versao": version, "nomes": rows}
    key = (str(target), now.date().isoformat(), hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest())
    with _LOCK:
        if key in _SEEN:
            return False
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "a", encoding="utf-8") as f:
                f.write(json.dumps({"quando": now.isoformat(timespec="seconds"), **body}, ensure_ascii=False) + "\n")
        except OSError:
            return False
        _SEEN.add(key)
    return True
