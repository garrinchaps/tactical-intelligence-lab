"""Rodada 28g — números por jogador tirados da NARRAÇÃO da ESPN (lance a lance, em inglês, formato Opta).

A FotMob fechou a API (12/2026). A ESPN não publica desarmes/passes por jogador, mas a narração de cada jogo traz:
cada finalização (quem, de pé direito/esquerdo ou cabeça, de que ZONA do campo, se foi defendida, para fora, bloqueada,
na trave ou gol, e quem deu o passe — "Assisted by X with a cross"), cada falta (quem fez e quem sofreu), impedimentos,
escanteios cedidos, pênaltis sofridos/cometidos.

Daqui saem, por jogador: chances criadas (passe para finalização), finalizações dentro/fora da área, de cabeça,
bloqueadas, na trave, faltas sofridas, impedimentos, pênaltis sofridos/cometidos, cruzamentos e enfiadas que viraram
chute. E o mapa de chutes com a posição APROXIMADA (centro da zona narrada — marcado na fonte `espn_narracao`).

Honestidade: nada de xG aqui (a narração não tem a posição exata) — a coluna xg fica vazia. Números oficiais da ESPN
(gols, finalizações, faltas cometidas, cartões, defesas) nunca são sobrescritos; os da narração só completam.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from src.data_lake.ids import letters

SOURCE = "espn_narracao"

# centro aproximado de cada zona narrada (StatsBomb 120×80, ataque para a direita; y pequeno = esquerda do atacante)
ZONES: List[Tuple[str, Tuple[float, float], bool]] = [
    ("left side of the six yard box", (115.0, 34.0), True),
    ("right side of the six yard box", (115.0, 46.0), True),
    ("very close range", (117.0, 40.0), True),
    ("six yard box", (114.0, 40.0), True),
    ("centre of the box", (108.0, 40.0), True),
    ("left side of the box", (106.0, 28.0), True),
    ("right side of the box", (106.0, 52.0), True),
    ("difficult angle on the left", (112.0, 18.0), True),
    ("difficult angle on the right", (112.0, 62.0), True),
    ("more than 35 yards", (82.0, 40.0), False),
    ("long range on the left", (88.0, 24.0), False),
    ("long range on the right", (88.0, 56.0), False),
    ("outside the box", (96.0, 40.0), False),
]

_PERSON = r"(?P<name>[^()]+?) \((?P<team>[^()]+)\)"
_SHOT_START = re.compile(r"^(?:Goal!.*?\d+\.\s*|Attempt (?:missed|saved|blocked)\.\s*|Penalty (?:missed|saved)!.*?\.\s*)?"
                         + _PERSON + r" (?P<rest>.*)$")
_ASSIST = re.compile(r"Assisted by (?P<a>.+?)(?: with an? (?P<how>cross|through ball|headed pass|pass))?"
                     r"(?: following [^.]*)?\.(?:\s|$)")
_FOUL = re.compile(r"^Foul by " + _PERSON)
_WINS_FK = re.compile(r"^" + _PERSON + r" wins a free kick")
_DRAWS_PEN = re.compile(r"^Penalty [^.]+\. (?P<name>.+?) draws a foul in the penalty area")
_PEN_CONCEDED = re.compile(r"^Penalty conceded by " + _PERSON)
_OFFSIDE = re.compile(r"^Offside, (?P<team>[^.]+)\. (?:.+? tries a through ball, but )?(?P<name>.+?) is caught offside")
_CORNER = re.compile(r"^Corner, (?P<team>[^.]+)\. Conceded by (?P<name>.+?)\.$")
_OWN_GOAL = re.compile(r"^Own Goal by " + _PERSON)
_HAND = re.compile(r"^Hand ball by " + _PERSON)


def _minute(c: Dict[str, Any]) -> Optional[int]:
    disp = str(((c.get("time") or {}).get("displayValue")) or "")
    m = re.match(r"\s*(\d+)'?(?:\s*\+\s*(\d+))?", disp)
    if m:
        return int(m.group(1)) + (int(m.group(2)) if m.group(2) else 0)
    v = (c.get("time") or {}).get("value")
    return int(float(v) // 60) + 1 if isinstance(v, (int, float)) else None


def _zone(rest: str):
    for name, xy, inside in ZONES:
        if name in rest:
            return name, xy, inside
    return None, None, None


def parse_shot(text: str) -> Optional[Dict[str, Any]]:
    t = text.strip()
    is_goal = t.startswith("Goal!")
    if not (is_goal or t.startswith(("Attempt ", "Penalty missed", "Penalty saved")) or re.search(
            r"\) hits the (?:left |right )?(?:post|bar|crossbar)", t)):
        return None
    m = _SHOT_START.match(t)
    if not m:
        return None
    rest = m.group("rest")
    if is_goal:
        outcome = "Goal"
    elif t.startswith("Attempt saved") or t.startswith("Penalty saved"):
        outcome = "Saved"
    elif t.startswith("Attempt blocked"):
        outcome = "Blocked"
    elif re.search(r"\bhits the (?:left |right )?(?:post|bar|crossbar)", rest):
        outcome = "Post"
    else:
        outcome = "Missed"
    penalty = "penalty" in rest.lower() or t.startswith("Penalty")
    if "header" in rest:
        body = "Header"
    elif "left footed" in rest:
        body = "LeftFoot"
    elif "right footed" in rest:
        body = "RightFoot"
    else:
        body = "Other"
    zone, xy, inside = _zone(rest)
    if penalty:
        zone, xy, inside = "penalty", (108.0, 40.0), True
    if "following a corner" in t:
        situation = "FromCorner"
    elif "direct free kick" in t:
        situation = "FreeKick"
    elif penalty:
        situation = "Penalty"
    elif "set piece" in t:
        situation = "SetPiece"
    elif "fast break" in t:
        situation = "FastBreak"
    else:
        situation = "RegularPlay"
    a = _ASSIST.search(t)
    return {"player": m.group("name").strip(), "team": m.group("team").strip(), "outcome": outcome, "body": body,
            "zone": zone, "xy": xy, "inside": inside, "situation": situation,
            "assist": a.group("a").strip() if a else None, "assist_how": (a.group("how") if a else None)}


def _tokens(name: str) -> set:
    import unicodedata

    t = unicodedata.normalize("NFKD", letters(name)).encode("ascii", "ignore").decode().lower()
    return {w for w in re.split(r"[^a-z0-9]+", t) if len(w) >= 3 and w not in ("club", "clube", "futebol", "esporte")}


def team_resolver(teams: Tuple[str, str]):
    """A narração às vezes escreve o nome longo do clube ("Atlético Mineiro") e a partida guarda o curto
    ("Atlético-MG"): devolve sempre o nome da PARTIDA (palavras em comum); sem nenhuma em comum, o nome lido."""
    known = [t for t in teams if t]
    toks = {t: _tokens(t) for t in known}
    memo: Dict[str, str] = {}

    def res(name: str) -> str:
        name = str(name or "").strip()
        if not name or name in toks:
            return name
        if name not in memo:
            mine = _tokens(name)
            score = sorted(((len(mine & tk), t) for t, tk in toks.items()), reverse=True)
            ok = score and score[0][0] > 0 and (len(score) < 2 or score[0][0] > score[1][0])
            memo[name] = score[0][1] if ok else name
        return memo[name]

    return res


def parse(commentary: List[Dict[str, Any]], teams: Tuple[str, str] = ("", "")) -> Dict[str, Any]:
    """Devolve {"players": {(time, nome): {chave: n}}, "shots": [linhas de match_shots sem match_id]}."""
    players: Dict[Tuple[str, str], Dict[str, float]] = {}
    shots: List[Dict[str, Any]] = []
    res = team_resolver(teams)
    other = {teams[0]: teams[1], teams[1]: teams[0]} if all(teams) else {}

    def add(team: str, name: str, key: str, n: float = 1.0) -> None:
        team = res(team)
        if not name or not team:
            return
        d = players.setdefault((team.strip(), name.strip()), {})
        d[key] = d.get(key, 0.0) + n

    for c in commentary or []:
        t = str(c.get("text") or "").strip()
        if not t:
            continue
        minute = _minute(c)
        period = str(((c.get("play") or {}).get("period") or {}).get("number") or "")
        s = parse_shot(t)
        if s:
            team, name = res(s["team"]), s["player"]
            if s["inside"] is True:
                add(team, name, "shots_inside_box")
            elif s["inside"] is False:
                add(team, name, "shots_outside_box")
            if s["body"] == "Header":
                add(team, name, "headed_shots")
            if s["outcome"] == "Blocked":
                add(team, name, "shots_blocked")
            if s["outcome"] in ("Missed", "Post"):
                add(team, name, "shots_off_target")
            if s["outcome"] == "Post":
                add(team, name, "hit_woodwork")
            if s["assist"]:
                add(team, s["assist"], "chances_created")
                if s["assist_how"] == "cross":
                    add(team, s["assist"], "crosses_to_shot")
                elif s["assist_how"] == "through ball":
                    add(team, s["assist"], "through_balls_to_shot")
            x, y = s["xy"] if s["xy"] else (None, None)
            shots.append({"team_name": team, "player_name": name, "minute": minute, "x": x, "y": y, "xg": None,
                          "xgot": None, "outcome": s["outcome"], "situation": s["situation"], "shot_type": s["body"],
                          "period": period, "on_target": 1 if s["outcome"] in ("Goal", "Saved") else 0,
                          "own_goal": 0, "source": SOURCE, "assist": s["assist"], "zone": s["zone"]})
            continue
        m = _OWN_GOAL.match(t)
        if m:
            shots.append({"team_name": other.get(res(m.group("team")), ""), "player_name": m.group("name").strip(),
                          "minute": minute, "x": None, "y": None, "xg": None, "xgot": None, "outcome": "Goal",
                          "situation": "OwnGoal", "shot_type": "Other", "period": period, "on_target": 1,
                          "own_goal": 1, "source": SOURCE, "assist": None, "zone": None})
            continue
        m = _WINS_FK.match(t)
        if m:
            add(m.group("team"), m.group("name"), "was_fouled")
            continue
        m = _PEN_CONCEDED.match(t)
        if m:
            add(m.group("team"), m.group("name"), "penalties_conceded")
            continue
        m = _DRAWS_PEN.match(t)
        if m:
            team = t.split(".")[0].replace("Penalty", "").strip()
            add(team, m.group("name"), "penalties_won")
            add(team, m.group("name"), "was_fouled")
            continue
        m = _OFFSIDE.match(t)
        if m:
            add(m.group("team"), m.group("name"), "offsides")
            continue
        m = _CORNER.match(t)
        if m and other:
            add(other.get(res(m.group("team")), ""), m.group("name"), "corners_conceded")
            continue
        m = _HAND.match(t)
        if m:
            add(m.group("team"), m.group("name"), "hand_balls")
    return {"players": players, "shots": shots}


def _fold(name: str) -> str:
    import unicodedata

    t = unicodedata.normalize("NFKD", letters(name)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", t).split())


def player_resolver(names):
    """Rodada 28r: a narração escreve o nome por extenso ("Kaio Pantaleão", "Walter Kannemann") e a escalação usa o
    nome de camisa ("Kaio", "Wálter Kannemann") — o mesmo atleta virava duas linhas. Devolve o nome da escalação quando
    há UM candidato só: grafia igual sem acento, ou todas as palavras de um nome dentro do outro. Senão, o original
    (apelido como "Huguinho" não é adivinhado)."""
    names = [n for n in dict.fromkeys(names) if n]
    folded = {n: _fold(n) for n in names}

    def resolve(name: str) -> str:
        if not name or name in folded:
            return name
        f = _fold(name)
        same = [n for n, g in folded.items() if g == f]
        if len(same) == 1:
            return same[0]
        tok = set(f.split())
        if not tok:
            return name
        inside = [n for n, g in folded.items() if g and (tok <= set(g.split()) or set(g.split()) <= tok)]
        return inside[0] if len(inside) == 1 else name

    return resolve


def merge_player_stats(rows: List[Dict[str, Any]], derived: Dict[Tuple[str, str], Dict[str, float]]) -> List[Dict[str, Any]]:
    """Junta os números da narração aos números por jogador da ESPN SEM sobrescrever chave oficial. Quem aparece na
    narração e não tem linha (raro) ganha uma linha só com o que foi narrado. Rodada 28r: o nome da narração é
    trocado pelo da escalação do mesmo time quando o candidato é único (`player_resolver`)."""
    idx = {(r.get("team_name", ""), r.get("player_name", "")): r for r in rows}
    by_team: Dict[str, List[str]] = {}
    for t, n in idx:
        by_team.setdefault(t, []).append(n)
    resolvers = {t: player_resolver(ns) for t, ns in by_team.items()}
    out = list(rows)
    for key, vals in derived.items():
        if key[0] in resolvers:
            key = (key[0], resolvers[key[0]](key[1]))
        r = idx.get(key)
        if r is None:
            r = {"team_name": key[0], "player_name": key[1], "position": "", "minutes": None, "rating": None,
                 "stats": {}}
            out.append(r)
            idx[key] = r
        st = r.setdefault("stats", {})
        for k, v in vals.items():
            if k not in st:
                st[k] = v
    return out


SHOT_COLS = ("team_name", "player_name", "minute", "x", "y", "xg", "xgot", "outcome", "situation", "shot_type",
             "period", "on_target", "own_goal", "source")
_SHOTS_DDL = ("CREATE TABLE IF NOT EXISTS match_shots (match_id INTEGER, team_name TEXT, player_name TEXT, minute INTEGER, "
              "x REAL, y REAL, xg REAL, xgot REAL, outcome TEXT, situation TEXT, shot_type TEXT, period TEXT, "
              "on_target INTEGER, own_goal INTEGER, source TEXT)")


def save_shots(conn, match_id: int, shots: List[Dict[str, Any]]) -> int:
    """Grava o mapa de chutes da narração. Nunca apaga chutes de outra fonte (ex.: FotMob com xG) — e se o jogo já
    tem chutes de outra fonte, não grava (evita contar duas vezes)."""
    conn.execute(_SHOTS_DDL)
    have = conn.execute("SELECT COUNT(*) FROM match_shots WHERE match_id = ? AND COALESCE(source,'') <> ?",
                        (int(match_id), SOURCE)).fetchone()[0]
    if have:
        return 0
    conn.execute("DELETE FROM match_shots WHERE match_id = ? AND source = ?", (int(match_id), SOURCE))
    conn.executemany(f"INSERT INTO match_shots (match_id, {', '.join(SHOT_COLS)}) VALUES (?{', ?' * len(SHOT_COLS)})",
                     [(int(match_id), *[s.get(k) for k in SHOT_COLS]) for s in shots])
    return len(shots)


def repair_names(conn, since: Optional[str] = None, commit_every: int = 0, pause=None) -> Dict[str, int]:
    """Rodada 28r: junta, no banco, a linha criada pela narração com nome por extenso à linha da escalação do mesmo
    atleta (candidato único no mesmo time — `player_resolver`); o que já existe na linha da escalação não muda. Os
    chutes da narração ganham o mesmo nome. Idempotente; linha sem candidato único fica como está."""
    import json as _json

    params: list = []
    cond = ""
    if since:
        cond = " AND m.match_date >= ?"
        params.append(since)
    rows = conn.execute(
        "SELECT p.match_id, p.team_name, p.player_name, p.stats_json FROM match_player_stats p "
        "JOIN matches m ON m.match_id = p.match_id WHERE m.data_source = 'espn' AND p.minutes IS NULL" + cond +
        " AND NOT EXISTS (SELECT 1 FROM match_lineups l WHERE l.match_id = p.match_id AND l.team_name = p.team_name "
        "AND l.player_name = p.player_name)", params).fetchall()
    out = {"linhas": 0, "chutes": 0}
    cache: Dict[Tuple[int, str], Any] = {}
    for i, (mid, team, name, js) in enumerate(rows, 1):
        if commit_every and i % commit_every == 0:       # rodada 28s: grava aos poucos (não prende a trava de escrita)
            conn.commit()
            if pause:
                pause()
        key = (mid, team)
        if key not in cache:
            names = [r[0] for r in conn.execute("SELECT player_name FROM match_lineups WHERE match_id = ? AND "
                                                "team_name = ?", (mid, team))]
            cache[key] = player_resolver(names) if names else None
        res = cache[key]
        right = res(name) if res else name
        if right == name:
            continue
        row = conn.execute("SELECT stats_json FROM match_player_stats WHERE match_id = ? AND team_name = ? AND "
                           "player_name = ?", (mid, team, right)).fetchone()
        if row:
            st = _json.loads(row[0] or "{}")
            for k, v in _json.loads(js or "{}").items():
                st.setdefault(k, v)
            conn.execute("UPDATE match_player_stats SET stats_json = ? WHERE match_id = ? AND team_name = ? AND "
                         "player_name = ?", (_json.dumps(st, ensure_ascii=False), mid, team, right))
            conn.execute("DELETE FROM match_player_stats WHERE match_id = ? AND team_name = ? AND player_name = ?",
                         (mid, team, name))
        else:
            conn.execute("UPDATE match_player_stats SET player_name = ? WHERE match_id = ? AND team_name = ? AND "
                         "player_name = ?", (right, mid, team, name))
        out["linhas"] += 1
        try:
            cur = conn.execute("UPDATE match_shots SET player_name = ? WHERE match_id = ? AND team_name = ? AND "
                               "player_name = ? AND source = ?", (right, mid, team, name, SOURCE))
            out["chutes"] += cur.rowcount or 0
        except Exception:                                   # noqa: BLE001 — base sem a tabela de chutes
            pass
    return out
