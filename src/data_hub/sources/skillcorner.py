"""
Rodada 29 — SkillCorner Open Data: TRACKING (posição de todos os jogadores e da bola, 10 quadros por segundo).

Fonte: https://github.com/SkillCorner/opendata — licença MIT (Copyright (c) 2020 SkillCorner); o README pede crédito.
Política: ALLOW_WITH_ATTRIBUTION (`license_policy.ATTRIBUTION["skillcorner"]`). 10 jogos da A-League 2024/25.

Leitura própria (json + net.download; sem kloppy):

  data/matches.json                                 lista dos jogos
  data/matches/{id}/{id}_match.json                 escalação, minutos, placar, árbitro, tamanho do campo
  data/matches/{id}/{id}_tracking_extrapolated.jsonl  um quadro por linha (Git LFS, ~90 MB por jogo)

O que vai para o banco (faixa de id 13B = 13_000_000_000 + id da SkillCorner):
  matches             placar, data, competição, temporada (país = código da área, "AUS")
  match_lineups       quem jogou, número, função (acrônimo SkillCorner: RW, CM…), titular = entrou em 00:00:00
  match_player_stats  minutos (da própria fonte) + físico CALCULADO pelo laboratório do tracking (estimativa):
                      distance_m, hi_distance_m (> 19,8 km/h), sprints (trechos ≥ 25,2 km/h), top_speed_kmh
                      — amostra de 1 s; velocidade acima de 38 km/h é descartada como ruído
  match_team_stats    possession_pct = % dos quadros amostrados com o time marcado em posse pela SkillCorner
                      (estimativa: quadros sem posse marcada ficam fora); distance_m do time
  match_tracking      resumo (quadros, amostra, % de detecção, campo, método)
  match_tracking_frames  1 quadro por segundo (bola + jogadores) em METROS, centro do campo = (0, 0), como a fonte
                      publica; `home_team_side` por período fica no resumo (não convertemos para 120×80 sem conferir o
                      eixo y — isso fica marcado como lacuna)

Nível do jogo: BOXSCORE (há estatística de equipe de verdade: posse) — não EVENTS (a fonte aberta não traz lances
com tipo/resultado no mesmo formato). Nenhum teste baixa nada: `root=` aponta para uma cópia local (fixture ou clone).

    python -m src.data_hub.sources.skillcorner --limite 2          # baixa e processa 2 jogos (~180 MB, apagados depois)
    python -m src.data_hub.sources.skillcorner --pasta C:\\dados\\skillcorner\\data   # clone local (git lfs pull)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

from src.data_hub.registry import SOURCES, DataLevel

SOURCE = "skillcorner"
RAW = "https://raw.githubusercontent.com/SkillCorner/opendata/master/data"
LFS = "https://media.githubusercontent.com/media/SkillCorner/opendata/master/data"
OFFSET = SOURCES[SOURCE].id_offset
FPS = 10
STEP = 10                         # 1 amostra por segundo
HI_SPEED = 19.8 / 3.6             # m/s
SPRINT_SPEED = 25.2 / 3.6
MAX_SPEED = 38.0 / 3.6            # acima disso (recorde humano em jogo ≈ 37 km/h) é salto de rastreamento
METHOD = ("físico calculado pelo laboratório a partir do tracking SkillCorner (amostra de 1 s, posições extrapoladas "
          "quando o jogador sai da imagem; velocidade > 38 km/h descartada) — estimativa")

TRACKING_DDL = """
CREATE TABLE IF NOT EXISTS match_tracking (
    match_id INTEGER PRIMARY KEY, source TEXT, fps INTEGER, step INTEGER, frames INTEGER, frames_used INTEGER,
    players_tracked INTEGER, detected_share REAL, pitch_length REAL, pitch_width REAL, home_side_json TEXT,
    method TEXT, license TEXT, ingested_at TEXT
);
CREATE TABLE IF NOT EXISTS match_tracking_frames (
    match_id INTEGER, frame INTEGER, period INTEGER, ts TEXT, ball_x REAL, ball_y REAL, possession TEXT,
    players_json TEXT, PRIMARY KEY (match_id, frame)
);
"""

_FRAME_RE = re.compile(r'^\{"frame":\s*(\d+)')


def internal_id(sc_id: int) -> int:
    return OFFSET + int(sc_id)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _clock_to_min(t: Optional[str]) -> Optional[float]:
    if not t:
        return None
    try:
        h, m, s = (float(x) for x in str(t).split(":"))
        return h * 60 + m + s / 60
    except ValueError:
        return None


# ------------------------------------------------------------------------------------------------ parsing (puro)
def parse_match(meta: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[int, Dict[str, Any]]]:
    """match.json → (registro da partida, escalações, jogadores por id)."""
    ed = meta.get("competition_edition") or {}
    comp = ed.get("competition") or {}
    season = ed.get("season") or {}
    home, away = meta.get("home_team") or {}, meta.get("away_team") or {}
    names = {home.get("id"): home.get("name") or home.get("short_name") or "Mandante",
             away.get("id"): away.get("name") or away.get("short_name") or "Visitante"}
    rnd = meta.get("competition_round") or {}
    ref = next((f"{r.get('first_name', '')} {r.get('last_name', '')}".strip() for r in meta.get("referees") or []
                if str((r.get("referee_role") or {}).get("name", "")).lower().startswith("main")), "")
    rec = {
        "match_id": internal_id(meta["id"]),
        "competition_id": int(comp.get("id") or 0), "competition_name": comp.get("name") or "SkillCorner",
        "season_id": int(season.get("id") or 0), "season_name": season.get("name") or "",
        "match_date": str(meta.get("date_time") or "")[:10],
        "home_team_id": int(home.get("id") or 0), "home_team_name": names[home.get("id")],
        "away_team_id": int(away.get("id") or 0), "away_team_name": names[away.get("id")],
        "home_score": meta.get("home_team_score"), "away_score": meta.get("away_team_score"),
        "stadium_name": (meta.get("stadium") or {}).get("name") or "", "referee_name": ref,
        "data_source": SOURCE, "data_level": DataLevel.BOXSCORE, "source_match_id": str(meta["id"]),
        "country_name": comp.get("area") or "", "round_name": str(rnd.get("name") or ""),
        "status": "FT" if str(meta.get("status")) == "closed" else str(meta.get("status") or ""),
        "extra": {"skillcorner": {"pitch": [meta.get("pitch_length"), meta.get("pitch_width")],
                                  "home_team_side": meta.get("home_team_side"), "gender": comp.get("gender")}},
    }
    players: Dict[int, Dict[str, Any]] = {}
    lineups = []
    for p in meta.get("players") or []:
        team = names.get(p.get("team_id"))
        if not team:
            continue
        name = (f"{p.get('first_name') or ''} {p.get('last_name') or ''}".strip() or p.get("short_name")
                or str(p.get("id")))
        role = p.get("player_role") or {}
        total = ((p.get("playing_time") or {}).get("total") or {})
        played = total.get("minutes_played")
        starter = str(p.get("start_time") or "") == "00:00:00"
        info = {"id": p.get("id"), "name": name, "team": team, "position": role.get("acronym") or "",
                "minutes": None if played is None else int(round(float(played))), "starter": starter,
                "number": p.get("number"), "goals": p.get("goal"), "own_goals": p.get("own_goal"),
                "yellow": p.get("yellow_card"), "red": p.get("red_card"), "birthday": p.get("birthday")}
        players[int(p["id"])] = info          # o tracking usa o MESMO id (`player_id` = players[].id; conferido)
        lineups.append({"team_name": team, "player_name": name, "shirt_number": str(p.get("number") or ""),
                        "position": info["position"], "is_starter": int(starter), "formation": None, "coach": None})
    return rec, lineups, players


def frames_from_lines(lines: Iterable[str], step: int = STEP) -> Iterator[Dict[str, Any]]:
    """Só os quadros múltiplos de `step` (lê o número do quadro sem decodificar a linha inteira)."""
    for line in lines:
        m = _FRAME_RE.match(line)
        if not m or int(m.group(1)) % step:
            continue
        try:
            yield json.loads(line)
        except ValueError:
            continue


def physical(frames: Iterable[Dict[str, Any]], players: Dict[int, Dict[str, Any]], step: int = STEP,
             fps: int = FPS) -> Dict[str, Any]:
    """Físico por jogador + posse por time a partir dos quadros amostrados. Trecho só conta entre dois quadros
    consecutivos da amostra, no mesmo período, com o jogador presente nos dois."""
    last: Dict[int, Tuple[int, int, float, float]] = {}
    acc: Dict[int, Dict[str, float]] = {}
    poss = {"home team": 0, "away team": 0}
    frames_used = det = seen = 0
    sample: List[Dict[str, Any]] = []
    for fr in frames:
        period = fr.get("period")
        pdata = fr.get("player_data") or []
        if period is None or not pdata:
            continue
        frames_used += 1
        g = (fr.get("possession") or {}).get("group")
        if g in poss:
            poss[g] += 1
        f = int(fr["frame"])
        ball = fr.get("ball_data") or {}
        sample.append({"frame": f, "period": int(period), "ts": fr.get("timestamp"), "ball_x": ball.get("x"),
                       "ball_y": ball.get("y"), "possession": g,
                       "players": [[p.get("player_id"), p.get("x"), p.get("y")] for p in pdata]})
        for p in pdata:
            pid, x, y = p.get("player_id"), p.get("x"), p.get("y")
            if pid is None or x is None or y is None:
                continue
            seen += 1
            det += 1 if p.get("is_detected") else 0
            pid = int(pid)
            a = acc.setdefault(pid, {"distance_m": 0.0, "hi_distance_m": 0.0, "sprints": 0, "top": 0.0, "_in": 0})
            prev = last.get(pid)
            last[pid] = (f, int(period), float(x), float(y))
            if not prev or prev[1] != int(period) or f - prev[0] != step:
                a["_in"] = 0
                continue
            d = math.hypot(float(x) - prev[2], float(y) - prev[3])
            v = d / (step / fps)
            if v > MAX_SPEED:
                a["_in"] = 0
                continue
            a["distance_m"] += d
            if v > HI_SPEED:
                a["hi_distance_m"] += d
            if v >= SPRINT_SPEED:
                if not a["_in"]:
                    a["sprints"] += 1
                a["_in"] = 1
            else:
                a["_in"] = 0
            a["top"] = max(a["top"], v)
    per_player = {}
    for pid, a in acc.items():
        per_player[pid] = {"distance_m": round(a["distance_m"], 1), "hi_distance_m": round(a["hi_distance_m"], 1),
                           "sprints": int(a["sprints"]), "top_speed_kmh": round(a["top"] * 3.6, 1)}
    tot = poss["home team"] + poss["away team"]
    possession = None if not tot else {"home": round(100 * poss["home team"] / tot, 1),
                                       "away": round(100 * poss["away team"] / tot, 1)}
    return {"players": per_player, "possession": possession, "frames_used": frames_used,
            "detected_share": round(det / seen, 3) if seen else None, "sample": sample}


def build_box(rec: Dict[str, Any], lineups: List[Dict[str, Any]], players: Dict[int, Dict[str, Any]],
              phys: Dict[str, Any]) -> Dict[str, Any]:
    """Pacote para DataHubDB.save_boxscore (números ausentes ficam ausentes — nunca zero)."""
    by_name: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for pid, info in players.items():
        key = (info["team"], info["name"])
        st = dict(by_name.get(key, {}).get("stats", {}))
        st.update({k: info[k] for k in ("goals", "own_goals", "yellow", "red") if info.get(k) is not None})
        if pid in phys["players"] and (info.get("minutes") or 0) > 0:
            st.update(phys["players"][pid])
            st["metodo_fisico"] = "tracking_fisico"
        by_name[key] = {"team_name": info["team"], "player_name": info["name"], "position": info["position"],
                        "minutes": info["minutes"], "rating": None, "stats": st}
    pstats = [v for v in by_name.values() if v["minutes"]]
    team_stats = []
    if phys.get("possession"):
        for side, team in (("home", rec["home_team_name"]), ("away", rec["away_team_name"])):
            v = phys["possession"][side]
            team_stats.append({"team_name": team, "stat_key": "possession_pct",
                               "stat_label": "Posse (tracking SkillCorner, % dos quadros com posse marcada)",
                               "value": v, "display_value": f"{v:.0f}%"})
    for team in (rec["home_team_name"], rec["away_team_name"]):
        dist = [p["stats"]["distance_m"] for p in pstats if p["team_name"] == team and "distance_m" in p["stats"]]
        if dist:
            total = round(sum(dist), 0)
            team_stats.append({"team_name": team, "stat_key": "distance_m",
                               "stat_label": "Distância percorrida (tracking, estimativa)", "value": total,
                               "display_value": f"{total / 1000:.1f} km"})
    return {"team_stats": team_stats, "lineups": lineups, "player_stats": pstats}


# ------------------------------------------------------------------------------------------------ provedor
class SkillCornerProvider:
    def __init__(self, db, root: Optional[str | Path] = None, cache_dir: str | Path = "data/raw/skillcorner",
                 step: int = STEP, keep_tracking: bool = False):
        self.db = db
        env = os.getenv("SKILLCORNER_OPEN_DATA_PATH", "")
        self.root = Path(root) if root else (Path(env) if env else None)
        self.cache = Path(cache_dir)
        self.step = int(step)
        self.keep = keep_tracking

    # leitura (pasta local ou GitHub)
    def _json(self, rel: str) -> Any:
        if self.root is not None:
            return json.loads((self.root / rel).read_text(encoding="utf-8"))
        from src.data_hub import net

        r = net.get(f"{RAW}/{rel}", source=SOURCE)
        r.raise_for_status()
        return r.json()

    def list_matches(self) -> List[Dict[str, Any]]:
        return list(self._json("matches.json") or [])

    def match_meta(self, sc_id: int) -> Dict[str, Any]:
        return self._json(f"matches/{sc_id}/{sc_id}_match.json")

    def _tracking_path(self, sc_id: int) -> Tuple[Path, bool]:
        rel = f"matches/{sc_id}/{sc_id}_tracking_extrapolated.jsonl"
        if self.root is not None:
            return self.root / rel, False
        from src.data_hub import net

        dest = self.cache / f"{sc_id}_tracking_extrapolated.jsonl"
        net.download(f"{LFS}/{rel}", dest, source=SOURCE)
        head = dest.read_bytes()[:200] if dest.exists() else b""
        if head.startswith(b"version https://git-lfs"):          # ponteiro do LFS, não o arquivo
            dest.unlink(missing_ok=True)
            raise RuntimeError(f"tracking do jogo {sc_id} veio como ponteiro do Git LFS (arquivo não servido)")
        return dest, not self.keep

    def ingest(self, sc_id: int, progress: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
        say = progress or (lambda m: None)
        meta = self.match_meta(sc_id)
        rec, lineups, players = parse_match(meta)
        path, temp = self._tracking_path(sc_id)
        try:
            with open(path, encoding="utf-8") as fh:
                phys = physical(frames_from_lines(fh, self.step), players, step=self.step)
        finally:
            if temp:
                Path(path).unlink(missing_ok=True)
        box = build_box(rec, lineups, players, phys)
        if not box["team_stats"]:
            rec["data_level"] = DataLevel.RESULT
        self.db.upsert_matches([rec])
        self.db.save_boxscore(rec["match_id"], box)
        self._save_tracking(rec, meta, phys)
        say(f"  skillcorner {sc_id}: {rec['home_team_name']} {rec['home_score']} x {rec['away_score']} "
            f"{rec['away_team_name']} · {phys['frames_used']} quadros · {len(phys['players'])} jogadores")
        return {"match_id": rec["match_id"], "frames_used": phys["frames_used"], "players": len(phys["players"])}

    def _save_tracking(self, rec: Dict[str, Any], meta: Dict[str, Any], phys: Dict[str, Any]) -> None:
        from src.data_hub import license_policy as lic

        mid = rec["match_id"]
        with self.db.connect() as conn:
            conn.executescript(TRACKING_DDL)
            conn.execute("DELETE FROM match_tracking_frames WHERE match_id = ?", (mid,))
            conn.executemany(
                "INSERT OR REPLACE INTO match_tracking_frames VALUES (?,?,?,?,?,?,?,?)",
                [(mid, s["frame"], s["period"], s["ts"], s["ball_x"], s["ball_y"], s["possession"],
                  json.dumps(s["players"], separators=(",", ":"))) for s in phys["sample"]])
            conn.execute(
                "INSERT OR REPLACE INTO match_tracking VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (mid, SOURCE, FPS, self.step, (meta.get("match_periods") or [{}])[-1].get("end_frame"),
                 phys["frames_used"], len(phys["players"]), phys["detected_share"], meta.get("pitch_length"),
                 meta.get("pitch_width"), json.dumps(meta.get("home_team_side")), METHOD,
                 lic.ATTRIBUTION.get(SOURCE, ""), _now()))

    def sync(self, limit: Optional[int] = None, progress: Optional[Callable[[str], None]] = None) -> Dict[str, int]:
        say = progress or (lambda m: None)
        done = set()
        try:
            with self.db.connect() as conn:
                conn.executescript(TRACKING_DDL)
                done = {int(r[0]) for r in conn.execute("SELECT match_id FROM match_tracking WHERE source = ?",
                                                        (SOURCE,))}
        except Exception:
            done = set()
        todo = [m for m in self.list_matches() if internal_id(m["id"]) not in done]
        if limit is not None:
            todo = todo[: max(0, int(limit))]
        added = errors = 0
        for m in todo:
            try:
                self.ingest(int(m["id"]), say)
                added += 1
            except Exception as exc:          # um jogo com problema não derruba os outros
                errors += 1
                say(f"  skillcorner {m.get('id')}: falhou ({type(exc).__name__}: {str(exc)[:120]})")
        return {"added": added, "updated": 0, "erros": errors, "ja_tinha": len(done)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="SkillCorner Open Data (tracking, MIT) → banco do laboratório")
    ap.add_argument("--limite", type=int, default=None, help="quantos jogos novos processar")
    ap.add_argument("--pasta", default=None, help="pasta 'data' de um clone local (com git lfs pull)")
    ap.add_argument("--manter", action="store_true", help="não apaga o tracking baixado (~90 MB por jogo)")
    a = ap.parse_args(argv)
    from src.data_hub.db import DataHubDB

    res = SkillCornerProvider(DataHubDB(), root=a.pasta, keep_tracking=a.manter).sync(a.limite, progress=print)
    print(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
