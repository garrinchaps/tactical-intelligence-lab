"""Conexão SQLite que FECHA no fim do `with` (rodada 28).

`with sqlite3.connect(...) as c:` só faz commit/rollback — a conexão continua aberta até o coletor de lixo passar. No
Windows isso deixa o arquivo preso e o `os.replace`/`unlink` seguinte falha com WinError 32."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager


@contextmanager
def closing_connect(*args, **kwargs):
    c = sqlite3.connect(*args, **kwargs)
    try:
        with c:                      # mesmo comportamento de antes: commit no sucesso, rollback no erro
            yield c
    finally:
        c.close()
