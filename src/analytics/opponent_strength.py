"""Força pré-jogo do adversário por Elo histórico, deduplicando versões da mesma partida."""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, Tuple

import pandas as pd

from src.data_lake.ids import team_core

_CACHE: Dict[str, Dict[str, Any]] = {}


def _revision(db) -> str:
    raw = getattr(db, "db_path", None)
    if raw is None:
        return f"memory:{id(db)}"
    path = Path(raw).expanduser().resolve()
    stamps = []
    for suffix in ("", "-wal", "-journal"):
        try:
            st = Path(f"{path}{suffix}").stat()
            stamps.append((suffix, st.st_size, st.st_mtime_ns))
        except OSError:
            stamps.append((suffix, None, None))
    return repr((str(path), stamps))


def _history(db) -> Dict[str, Any]:
    # rodada 23: a chave usa a REVISÃO DO CATÁLOGO (muda só quando partidas entram/mudam). A antiga usava tamanho e data
    # do arquivo do banco/WAL, que mudam a cada gravação qualquer (notas guardadas, logs) — o Elo de 8 anos de jogos era
    # refeito a cada jogo avaliado (8–18 s na forma de um jogador na base grande).
    try:
        key = f"{getattr(db, 'db_path', '')}|{db.catalog_version()}"
    except Exception:
        key = _revision(db)
    if key in _CACHE:
        return _CACHE[key]
    # rodada 27r: o Elo de 8 anos (dezenas de milhares de jogos) também fica em disco — cada processo novo do app
    # refazia tudo na primeira tela que avaliava um jogador (consulta lenta no painel de velocidade)
    import hashlib
    import pickle
    from pathlib import Path

    disk = Path("data/processed") / f"elo_{hashlib.md5(key.encode()).hexdigest()[:12]}.pkl"
    try:
        with disk.open("rb") as fh:
            result = pickle.load(fh)
        _CACHE.clear()
        _CACHE[key] = result
        return result
    except Exception:                                       # noqa: BLE001
        pass

    with db.connect() as conn:
        rows = pd.read_sql_query(
            """
            SELECT match_id, match_date, home_team_name, away_team_name,
                   home_score, away_score
            FROM matches
            WHERE match_date >= date('now', '-8 years')
              AND home_score IS NOT NULL AND away_score IS NOT NULL
              AND COALESCE(data_source, '') NOT IN ('simulated', 'upload')
            ORDER BY match_date, match_id
            """, conn,
        )

    elo = defaultdict(lambda: 1500.0)
    games = defaultdict(int)
    snapshots: Dict[tuple, Dict[str, Any]] = {}
    core = {n: team_core(n) for n in pd.unique(pd.concat([rows["home_team_name"], rows["away_team_name"]]).dropna())}
    rows = rows.assign(core_h=rows["home_team_name"].map(core), core_a=rows["away_team_name"].map(core))
    for row in rows.itertuples(index=False):
        home, away = row.core_h, row.core_a
        if not home or not away or home == away:
            continue
        game_key = (str(row.match_date)[:10], home, away)
        if game_key in snapshots:
            continue
        home_elo, away_elo = elo[home], elo[away]
        snapshots[game_key] = {
            "home_elo": home_elo, "away_elo": away_elo,
            "home_games": games[home], "away_games": games[away],
        }
        hs, aws = int(row.home_score), int(row.away_score)
        actual = 1.0 if hs > aws else 0.5 if hs == aws else 0.0
        expected = 1.0 / (1.0 + 10.0 ** ((away_elo - home_elo) / 400.0))
        margin = max(1, abs(hs - aws))
        multiplier = min(1.5, 1.0 + 0.15 * math.log1p(margin - 1))
        change = 20.0 * multiplier * (actual - expected)
        elo[home] += change
        elo[away] -= change
        games[home] += 1
        games[away] += 1

    result = {"snapshots": snapshots}
    _CACHE.clear()
    _CACHE[key] = result
    try:
        disk.parent.mkdir(parents=True, exist_ok=True)
        for old in disk.parent.glob("elo_*.pkl"):          # só a versão atual fica no disco
            if old != disk:
                old.unlink(missing_ok=True)
        tmp = disk.with_suffix(".tmp")
        with tmp.open("wb") as fh:
            pickle.dump(result, fh, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(disk)
    except Exception:                                       # noqa: BLE001
        pass
    return result


NO_OPPONENT = {"elo": None, "jogos_historicos": 0, "nivel": None, "ajuste": 0.0, "confianca": "sem dados", "adversario": None}


def _from_snapshot(snap: Dict[str, Any] | None, home_name: str, away_name: str, side: str) -> Dict[str, Any]:
    """`side`: o lado do time em campo ("h"/"a", `match_sides`). Sem o lado não há adversário: antes, o nome escrito de outro jeito era
    lido como mandante, e quem jogava fora recebia a força do próprio time."""
    if side not in ("h", "a"):
        return dict(NO_OPPONENT)
    if not snap:
        return {"elo": 1500.0, "jogos_historicos": 0, "nivel": 50.0, "ajuste": 0.0,
                "confianca": "baixa", "adversario": home_name if side == "a" else away_name}
    if side == "a":
        rating, sample, opponent = float(snap["home_elo"]), int(snap["home_games"]), home_name
    else:
        rating, sample, opponent = float(snap["away_elo"]), int(snap["away_games"]), away_name
    reliability = min(1.0, sample / 8.0)
    effective = 1500.0 + (rating - 1500.0) * reliability
    level = 100.0 / (1.0 + 10.0 ** ((1500.0 - effective) / 400.0))
    adjustment = max(-0.4, min(0.4, (effective - 1500.0) / 400.0 * 0.30)) if sample >= 4 else 0.0
    return {
        "elo": round(effective, 1), "elo_bruto": round(rating, 1),
        "jogos_historicos": sample, "nivel": round(level, 1),
        "ajuste": round(adjustment, 2),
        "confianca": "alta" if sample >= 12 else "média" if sample >= 4 else "baixa",
        "adversario": opponent,
    }


def opponent_strength_for_matches(db, match_teams: Iterable[Tuple[int, str]]) -> Dict[Tuple[int, str], Dict[str, Any]]:
    """Calcula em lote a força pré-jogo por (match_id, equipe), evitando consultas por atleta."""
    pairs = list(dict.fromkeys((int(mid), str(team or "")) for mid, team in match_teams))
    if not pairs:
        return {}
    ids = sorted({mid for mid, _ in pairs})
    with db.connect() as conn:
        conn.execute("CREATE TEMP TABLE IF NOT EXISTS opponent_target_ids (match_id INTEGER PRIMARY KEY)")
        conn.execute("DELETE FROM opponent_target_ids")
        conn.executemany("INSERT OR IGNORE INTO opponent_target_ids(match_id) VALUES (?)", [(mid,) for mid in ids])
        targets = pd.read_sql_query(
            """
            SELECT m.match_id, m.match_date, m.home_team_name, m.away_team_name
            FROM matches m JOIN opponent_target_ids t ON t.match_id = m.match_id
            """, conn,
        )
    snapshots = _history(db)["snapshots"]
    target_map = {}
    for row in targets.itertuples(index=False):
        key = (str(row.match_date)[:10], team_core(row.home_team_name), team_core(row.away_team_name))
        target_map[int(row.match_id)] = (row.home_team_name, row.away_team_name, snapshots.get(key))
    from src.data_hub.match_sides import match_sides

    d = pd.DataFrame(pairs, columns=["mid", "team"])
    sides = match_sides(d["mid"], d["team"], *(d["mid"].map({m: t[k] for m, t in target_map.items()}) for k in (0, 1)))
    out = {}
    for (mid, team), side in zip(pairs, sides):
        target = target_map.get(mid)
        out[(mid, team)] = dict(NO_OPPONENT) if target is None else _from_snapshot(target[2], target[0], target[1], side)
    return out


def opponent_strength_for_match(db, match_id: int, team_name: str = "") -> Dict[str, Any]:
    """Força do adversário ANTES da partida; sem usar o placar do próprio jogo."""
    return opponent_strength_for_matches(db, [(int(match_id), team_name)]).get(
        (int(match_id), str(team_name or "")), dict(NO_OPPONENT))
