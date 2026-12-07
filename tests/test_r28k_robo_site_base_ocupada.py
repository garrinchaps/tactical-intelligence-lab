"""Rodada 28k: o robô diário do site caiu no último passo com "database is locked" (06/12/2026) porque uma conexão do
próprio processo continuava aberta na base em modo WAL. `finalize_db` fecha o pool e, se ainda houver alguém, compacta
por cópia — nunca perde o trabalho do dia."""
import sqlite3
from pathlib import Path

from src.data_hub import db as D
from src.tools import site_atualizar as SA


def _wal_db(path: Path, n: int = 50) -> None:
    c = sqlite3.connect(path)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE matches(id INTEGER PRIMARY KEY, nome TEXT)")
    c.executemany("INSERT INTO matches(nome) VALUES (?)", [(f"jogo {i}",) for i in range(n)])
    c.commit()
    c.close()


def _count(path: Path) -> int:
    c = sqlite3.connect(path)
    try:
        return c.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    finally:
        c.close()


def test_r28k_conexao_parada_no_pool_e_fechada(tmp_path):
    p = tmp_path / "nucleo.db"
    _wal_db(p)
    held = sqlite3.connect(p, check_same_thread=False)
    held.execute("SELECT COUNT(*) FROM matches").fetchone()
    key = str(p.resolve())
    with D._POOL_LOCK:
        D._POOL.setdefault(key, []).append(held)
    assert SA.finalize_db(p, tries=2, wait_s=0) == "normal"
    assert key not in D._POOL
    c = sqlite3.connect(p)
    assert c.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    c.close()
    assert _count(p) == 50


def test_r28k_conexao_de_fora_vira_copia_sem_perder_dado(tmp_path):
    p = tmp_path / "nucleo.db"
    _wal_db(p)
    other = sqlite3.connect(p)                     # alguém que não está no pool segura a base
    other.execute("INSERT INTO matches(nome) VALUES ('jogo de hoje')")
    other.commit()
    try:
        assert SA.finalize_db(p, tries=2, wait_s=0) == "copia"
    finally:
        other.close()
    assert _count(p) == 51                         # o jogo gravado no WAL entrou na cópia
    c = sqlite3.connect(p)
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert c.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    c.close()
    assert not Path(str(p) + "-wal").exists()      # diário antigo guardado à parte, nunca aplicado à cópia


def test_r28k_close_pool_so_do_arquivo_pedido(tmp_path):
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    _wal_db(a, 1)
    _wal_db(b, 1)
    ca, cb = sqlite3.connect(a, check_same_thread=False), sqlite3.connect(b, check_same_thread=False)
    with D._POOL_LOCK:
        D._POOL.setdefault(str(a.resolve()), []).append(ca)
        D._POOL.setdefault(str(b.resolve()), []).append(cb)
    assert D.close_pool(a) == 1
    assert str(b.resolve()) in D._POOL
    assert D.close_pool(b) == 1
