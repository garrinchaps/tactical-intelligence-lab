"""Rodada 28h — tudo o que a ESPN publica de uma partida, pela API "core" (a mesma que alimenta o site deles).

Por partida (temporadas recentes, ligas com dados da Opta: Brasileirão A/B, Copa do Brasil, Libertadores, Premier
League, Argentina, MLS…):

* estatísticas COMPLETAS de cada time — xG (total, jogada, bola parada, no alvo), xA, grandes chances, PPDA, entradas
  no terço final e na área, toques na área, recuperações por terço, duelos, dribles, desarmes, cortes, bolas longas,
  cruzamentos, perdas de posse, contra-ataques… (`competitors/{id}/statistics`);
* estatísticas COMPLETAS de cada jogador — xG, xA, passes certos/tentados, passes no terço final, bolas longas,
  cruzamentos, desarmes ganhos/tentados, interceptações, cortes, recuperações por terço, duelos (chão/ar), dribles,
  toques, toques na área, conduções progressivas, perdas, faltas sofridas, grandes chances; goleiro: defesas, xGOT
  enfrentado, gols evitados, saídas (`competitors/{id}/roster/{atleta}/statistics/0`);
* TODOS os lances com coordenadas (≈ 1.300–1.900 por jogo: passe com origem e destino, cruzamento, desarme, drible,
  interceptação, corte, duelo aéreo, falta, chute com xG/parte do corpo/situação…) → nível 🟢 LANCES, com xT, redes
  de passe, mapa de chutes exato e rede de perigo (`plays`).

Honestidade:
* a ESPN não diz se cada passe chegou — "passe certo" nos LANCES é deduzido pela ação seguinte do mesmo time (perto de
  82% contra 88% oficiais no jogo de teste). As estatísticas oficiais de passe (time e jogador) ficam como vieram.
* números de goleiro na ficha de jogador de linha (xG cedido com ele em campo etc.) não entram como se fossem dele.
* em temporadas antigas a ESPN só tem os lances principais (~200): aí só o mapa de chutes é gravado, sem virar LANCES.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import pandas as pd

from src.data_hub.boxscore import STAT_LABELS, stat_row

CORE = "https://sports.core.api.espn.com/v2/sports/soccer/leagues"
SOURCE = "espn_opta"
FULL_PLAYS = 700          # abaixo disso a ESPN só tem os lances principais (temporadas antigas / ligas sem Opta)

# ------------------------------------------------------------------ times
TEAM_MAP = {   # chave da ESPN → chave do app (as que já existem em STAT_LABELS)
    "expectedGoals": "xg", "bigChanceCreated": "big_chances", "shotAssists": "key_passes",
    "attemptsIbox": "shots_inside_box", "attemptsObox": "shots_outside_box", "shotsOffTarget": "shots_off_target",
    "wonContest": "dribbles_completed", "aerialsWon": "aerials_won", "goalsPrevented": "goals_prevented",
    "possessionPct": "possession_pct", "totalShots": "shots_total", "shotsOnTarget": "shots_on_target",
    "blockedShots": "shots_blocked", "wonCorners": "corners", "foulsCommitted": "fouls", "offsides": "offsides",
    "yellowCards": "yellow_cards", "redCards": "red_cards", "saves": "saves", "totalPasses": "passes_total",
    "accuratePasses": "passes_accurate", "passPct": "pass_accuracy_pct", "totalCrosses": "crosses_total",
    "accurateCrosses": "crosses_accurate", "totalLongBalls": "long_balls_total",
    "accurateLongBalls": "long_balls_accurate", "totalTackles": "tackles_total", "effectiveTackles": "tackles_won",
    "interceptions": "interceptions", "totalClearance": "clearances",
}
TEAM_EXTRA = {   # números novos (rótulos em português; entram em STAT_LABELS)
    "expectedGoalsOnTarget": ("xgot", "xG no alvo (xGOT)"), "expectedAssists": ("xa", "xA (assistências esperadas)"),
    "expectedGoalsOpenPlay": ("xg_open_play", "xG em jogada"), "expectedGoalsSetPlay": ("xg_set_play", "xG de bola parada"),
    "expectedGoalsNonPenalty": ("npxg", "xG sem pênalti"), "bigChanceMissed": ("big_chances_missed", "Grandes chances perdidas"),
    "ppda": ("ppda", "PPDA (passes do rival por ação defensiva)"), "finalThirdEntries": ("final_third_entries", "Entradas no terço final"),
    "penAreaEntries": ("box_entries", "Entradas na área"), "touchesInOppBox": ("touches_opp_box", "Toques na área rival"),
    "successfulFinalThirdPasses": ("final_third_passes_accurate", "Passes certos no terço final"),
    "totalFinalThirdPasses": ("final_third_passes_total", "Passes no terço final"),
    "ballRecovery": ("recoveries", "Recuperações de bola"), "possWonAtt3rd": ("poss_won_att3rd", "Bolas recuperadas no ataque"),
    "possWonMid3rd": ("poss_won_mid3rd", "Bolas recuperadas no meio"), "possWonDef3rd": ("poss_won_def3rd", "Bolas recuperadas na defesa"),
    "duelsWon": ("duels_won", "Duelos ganhos"), "duels": ("duels_total", "Duelos disputados"),
    "groundDuelsWon": ("ground_duels_won", "Duelos no chão ganhos"), "aerialsLost": ("aerials_lost", "Duelos aéreos perdidos"),
    "totalContest": ("dribbles_total", "Dribles tentados"), "dispossessed": ("dispossessed", "Perdas de posse (desarmado)"),
    "unsuccessfulTouch": ("bad_touches", "Domínios errados"), "touches": ("touches", "Toques na bola"),
    "totalFastbreak": ("fast_breaks", "Contra-ataques"), "foulsSuffered": ("fouls_suffered", "Faltas sofridas"),
    "fouledFinalThird": ("fouled_final_third", "Faltas sofridas no terço final"),
    "attemptsConcededIbox": ("shots_conceded_inside_box", "Chutes cedidos dentro da área"),
    "attemptsConcededObox": ("shots_conceded_outside_box", "Chutes cedidos de fora da área"),
    "defensiveActions": ("defensive_actions", "Ações defensivas"), "challengeLost": ("dribbled_past", "Vezes driblado"),
    "expectedGoalsConceded": ("xg_conceded", "xG cedido"), "shotsFaced": ("shots_faced", "Chutes enfrentados"),
    "accurateThrows": ("throws_accurate", "Laterais certos"), "totalThrows": ("throws_total", "Laterais"),
    "totalFwdZonePass": ("passes_forward_half", "Passes no campo de ataque"),
    "totalBackZonePass": ("passes_own_half", "Passes no próprio campo"),
    "goalKicks": ("goal_kicks", "Tiros de meta"), "accurateGoalKicks": ("goal_kicks_accurate", "Tiros de meta certos"),
}
for _k, (_key, _label) in TEAM_EXTRA.items():
    STAT_LABELS.setdefault(_key, (_label, _key not in ("dispossessed", "bad_touches", "xg_conceded", "dribbled_past",
                                                       "shots_conceded_inside_box", "shots_conceded_outside_box",
                                                       "aerials_lost", "big_chances_missed", "ppda")))
PCT_FROM_RATIO = {"passPct", "duelWinPct", "aerialDuelPct", "crossPct", "longballPct", "tacklePct", "shotPct",
                  "onTargetPct", "throughBallPct"}


def flat_stats(stats_json: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    """{categoria: {nome: valor}} de uma resposta /statistics da ESPN."""
    out: Dict[str, Dict[str, float]] = {}
    for c in ((stats_json or {}).get("splits") or {}).get("categories") or []:
        d = out.setdefault(str(c.get("name") or ""), {})
        for s in c.get("stats") or []:
            v = s.get("value")
            if s.get("name") and isinstance(v, (int, float)):
                d[s["name"]] = float(v)
    return out


def team_stat_rows(stats_json: Dict[str, Any], team: str) -> List[Dict[str, Any]]:
    cats = flat_stats(stats_json)
    allv: Dict[str, float] = {}
    for d in cats.values():
        allv.update({k: v for k, v in d.items() if k not in allv})
    rows, seen = [], set()
    for k, v in allv.items():
        key = TEAM_MAP.get(k) or (TEAM_EXTRA.get(k) or (None,))[0]
        if not key or key in seen:
            continue
        if k in ("possessionPct", "passPct") and v <= 1.0:
            v = v * 100                                  # ESPN: posse em 0–100, mas passPct do time em fração (0,827)
        r = stat_row(team, key, round(v, 3))
        if r:
            rows.append(r)
            seen.add(key)
    if "passes_accurate" in seen and "passes_total" in seen and "pass_accuracy_pct" not in seen:
        a = next(r["value"] for r in rows if r["stat_key"] == "passes_accurate")
        t = next(r["value"] for r in rows if r["stat_key"] == "passes_total")
        if t:
            rows.append(stat_row(team, "pass_accuracy_pct", round(100 * a / t, 1)))
    return rows


# ------------------------------------------------------------------ jogadores
PLAYER_MAP = {   # chave da ESPN → chave(s) que o app já lê (Scout, nota por estatísticas, Comparar…)
    "expectedGoals": ("xg",), "expectedAssists": ("xa",), "shotAssists": ("chances_created",),
    "defensiveInterventions": ("defensive_actions",), "touches": ("touches",), "interceptions": ("interceptions",),
    "effectiveTackles": ("tackles", "matchstats.headers.tackles"), "totalTackles": ("tackles_total",),
    "ballRecovery": ("recoveries",), "totalClearance": ("clearances",), "aerialsWon": ("aerials_won",),
    "wonContest": ("dribbles_succeeded", "successful_dribbles"), "totalContest": ("dribbles_succeeded_total",),
    "accuratePasses": ("accurate_passes",), "totalPasses": ("accurate_passes_total",),
    "duelsWon": ("duel_won",), "duelsLost": ("duel_lost",), "accurateCrosses": ("accurate_crosses",),
    "totalCrosses": ("accurate_crosses_total",), "accurateLongBalls": ("long_balls_accurate",),
    "totalLongBalls": ("long_balls_accurate_total",), "successfulFinalThirdPasses": ("passes_into_final_third",),
    "touchesInOppBox": ("touches_opp_box",), "foulsSuffered": ("was_fouled",), "blockedShots": ("shot_blocks",),
    "timesTackled": ("dispossessed",), "bigChanceCreated": ("big_chances_created",),
    "bigChanceMissed": ("big_chance_missed",), "penaltyKickGoals": ("penalty_goals",),
    "yellowCards": ("yellow_cards",), "redCards": ("red_cards",), "progressiveCarries": ("progressive_carries",),
    "finalThirdEntries": ("final_third_entries",), "penAreaEntries": ("box_entries",),
    "groundDuelsWon": ("ground_duels_won",), "aerialsLost": ("aerials_lost",),
    "possWonAtt3rd": ("poss_won_att3rd",), "possWonMid3rd": ("poss_won_mid3rd",), "possWonDef3rd": ("poss_won_def3rd",),
    "secondAssists": ("second_assists",), "expectedGoalsOnTarget": ("xgot",),
    "totalFinalThirdPasses": ("final_third_passes_total",), "accurateThroughBalls": ("through_balls_accurate",),
    "totalThroughBalls": ("through_balls_total",), "turnover": ("turnovers",),
}
GK_MAP = {"saves": ("saves",), "goalsConceded": ("goals_conceded",), "goalsPrevented": ("goals_prevented",),
          "expectedGoalsOnTargetConceded": ("xgot_faced",), "goodHighClaim": ("keeper_high_claim",),
          "accurateKeeperSweeper": ("keeper_sweeper",), "crossesCaught": ("crosses_caught",), "punches": ("punches",),
          "shotsFaced": ("shots_faced",), "penaltyKicksSaved": ("penalties_saved",), "bigChanceSaves": ("big_chance_saves",)}
# camelCase que o app já usa (vieram do resumo da ESPN) — continuam com o mesmo nome
KEEP_CAMEL = {"totalGoals", "goalAssists", "totalShots", "shotsOnTarget", "foulsCommitted", "foulsSuffered",
              "ownGoals", "offsides", "minutes", "shotsOffTarget", "shotsOnPost", "shotsHeaded", "leftFootedShots",
              "rightFootedShots", "headedGoals", "freeKickGoals", "handBalls", "wonCorners"}
NOISE = {"appearances", "avgRatingFromCorrespondent", "avgRatingFromDataFeed", "avgRatingFromEditor",
         "avgRatingFromUser", "dnp", "draws", "losses", "winPct", "wins", "timeStarted", "timeEnded", "suspensions",
         "rescindedRedCard", "starts", "subIns", "subOuts", "goalDifference", "gameWinningAssists", "gameWinningGoals",
         # na ficha de jogador de linha estes vêm do TIME com ele em campo — não são números dele
         "attemptsInBox", "attemptsOutBox", "lostCorners"}


def repair_goal_kicks(conn) -> Dict[str, int]:
    """Rodada 28o: de 11/12 a 16/12/2026 o conversor contava TIRO DE META ("Goal Kick") como gol — lances, mapa de
    chutes e placar dos lances errados (Bayern 3 x 5 Slavia virava outro placar). Acha os jogos da ESPN cujos lances
    ou chutes da Opta têm MAIS gols que o placar oficial, apaga só o que a ESPN Opta gravou (lances e chutes
    `espn_opta`) e tira o jogo de `source_state_core` — a próxima `espn_detalhes` baixa de novo, já certo.
    Estatísticas e fichas dos jogadores ficam (não dependem do tipo do lance). Nada de outra fonte é tocado."""
    out = {"jogos": 0}
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS source_state_core (match_id INTEGER PRIMARY KEY, tentado_em TEXT, "
                     "lances INTEGER, jogadores INTEGER)")
        rows = conn.execute(
            "SELECT m.match_id, COALESCE(m.home_score,0) + COALESCE(m.away_score,0), "
            "(SELECT COUNT(*) FROM events e WHERE e.match_id = m.match_id AND e.type_name = 'Shot' "
            " AND e.shot_outcome_name = 'Goal'), "
            "(SELECT COUNT(*) FROM match_shots s WHERE s.match_id = m.match_id AND s.source = ? AND s.outcome = 'Goal') "
            "FROM matches m WHERE m.data_source = 'espn' AND m.match_id IN (SELECT match_id FROM source_state_core)",
            (SOURCE,)).fetchall()
    except Exception:                                  # noqa: BLE001 — base sem as tabelas: nada a consertar
        return out
    for mid, total, ev_goals, shot_goals in rows:
        if (ev_goals or 0) <= (total or 0) + 1 and (shot_goals or 0) <= (total or 0) + 1:
            continue                                    # +1: gol contra pode aparecer como chute do outro time
        conn.execute("DELETE FROM events WHERE match_id = ? AND event_id LIKE 'espn%'", (mid,))
        conn.execute("DELETE FROM match_shots WHERE match_id = ? AND source = ?", (mid, SOURCE))
        conn.execute("DELETE FROM source_state_core WHERE match_id = ?", (mid,))
        if not conn.execute("SELECT 1 FROM events WHERE match_id = ? LIMIT 1", (mid,)).fetchone():
            conn.execute("UPDATE matches SET data_level = 'BOXSCORE' WHERE match_id = ? AND data_level = 'EVENTS'", (mid,))
        out["jogos"] += 1
    return out


def repair_units(conn) -> Dict[str, int]:
    """ESPN-CONTRACT-001: conserta o que a rodada 28h gravou com unidade errada — acerto de passe do TIME com o
    texto em fração ("0.827" em vez de 82,7) e porcentagem de jogador sem denominador (0 duelos virava 0% de duelos ganhos).
    Idempotente: só mexe em jogos da ESPN; a fração só vira porcentagem com prova pelos totais do mesmo time."""
    import json as _json

    out = {"times": 0, "jogadores": 0, "sem_prova": 0}
    # rodada 28j (revisão do ChatGPT): só multiplica por 100 quando os TOTAIS do mesmo time no mesmo jogo provam que o
    # número é fração (certos ÷ tentados ≈ valor). Uma porcentagem baixa legítima (certos ÷ tentados × 100 ≈ valor)
    # fica como está, e sem totais nada é mexido (contado em "sem_prova").
    espn = "SELECT match_id FROM matches WHERE data_source = 'espn'"
    cands = conn.execute(
        "SELECT rowid, match_id, team_name, value FROM match_team_stats WHERE stat_key = 'pass_accuracy_pct' "
        f"AND value IS NOT NULL AND value > 0 AND value <= 1 AND match_id IN ({espn})").fetchall()
    for rowid, mid, team, val in cands:
        tot = dict(conn.execute(
            "SELECT stat_key, value FROM match_team_stats WHERE match_id = ? AND team_name = ? "
            "AND stat_key IN ('passes_total', 'passes_accurate')", (mid, team)).fetchall())
        total, acc = tot.get("passes_total"), tot.get("passes_accurate")
        if not total or acc is None or total <= 0:
            out["sem_prova"] += 1
            continue
        ratio = float(acc) / float(total)
        if abs(float(val) - ratio) <= 0.015 and abs(float(val) - 100 * ratio) > 0.5:
            fixed = round(float(val) * 100, 1)
            conn.execute("UPDATE match_team_stats SET value = ?, display_value = ? WHERE rowid = ?",
                         (fixed, f"{fixed:g}", rowid))
            out["times"] += 1
        else:
            out["sem_prova"] += 1                # legítimo (≈ 100 × razão) ou contraditório: não mexe
    # o valor já era convertido em boxscore.stat_row, mas o texto exibido ficava "0.827"
    cur = conn.execute(
        "UPDATE match_team_stats SET display_value = CAST(value AS TEXT) WHERE stat_key = 'pass_accuracy_pct' "
        "AND value > 1 AND display_value GLOB '0.*' "
        "AND match_id IN (SELECT match_id FROM matches WHERE data_source = 'espn')")
    out["times"] += cur.rowcount or 0
    rows = conn.execute(
        "SELECT p.match_id, p.team_name, p.player_name, p.stats_json FROM match_player_stats p "
        "JOIN matches m ON m.match_id = p.match_id WHERE m.data_source = 'espn' "
        "AND (p.stats_json LIKE '%duels_won_pct%' OR p.stats_json LIKE '%accurate_passes_pct%')").fetchall()
    for mid, team, name, js in rows:
        try:
            st = _json.loads(js or "{}")
        except ValueError:
            continue
        changed = False
        if "duels_won_pct" in st and ("duel_won" in st or "duel_lost" in st) \
                and not ((st.get("duel_won") or 0) + (st.get("duel_lost") or 0)):
            st.pop("duels_won_pct")
            changed = True
        if "accurate_passes_pct" in st and st.get("accurate_passes_total") is not None \
                and not st.get("accurate_passes_total"):
            st.pop("accurate_passes_pct")
            changed = True
        if changed:
            conn.execute("UPDATE match_player_stats SET stats_json = ? WHERE match_id = ? AND team_name = ? AND "
                         "player_name = ?", (dumps(st), mid, team, name))
            out["jogadores"] += 1
    return out


def player_stat_dict(stats_json: Dict[str, Any], is_gk: bool) -> Dict[str, Any]:
    cats = flat_stats(stats_json)
    out: Dict[str, Any] = {}
    for cat, d in cats.items():
        if cat == "goalKeeping" and not is_gk:
            continue                                     # números do goleiro do time, não do zagueiro
        for k, v in d.items():
            if k in NOISE:
                continue
            m = (GK_MAP.get(k) if cat == "goalKeeping" else None) or PLAYER_MAP.get(k)
            if m:
                for key in m:
                    out.setdefault(key, v)
            elif k in KEEP_CAMEL:
                out.setdefault(k, v)
            elif k in PCT_FROM_RATIO:
                continue
    gen = cats.get("general", {})
    off = cats.get("offensive", {})
    # ESPN-CONTRACT-001: cada porcentagem só existe com o SEU denominador > 0 (0 duelos ≠ 0% de duelos ganhos)
    passes = gen.get("totalPasses") or off.get("totalPasses")
    if passes:
        acc = gen.get("accuratePasses", off.get("accuratePasses"))
        out["accurate_passes_pct"] = round(100 * acc / passes, 1) if acc is not None else \
            (round(100 * gen["passPct"], 1) if gen.get("passPct") is not None else None)
        if out["accurate_passes_pct"] is None:
            out.pop("accurate_passes_pct")
    duels = gen.get("duels")
    if duels:
        won = gen.get("duelsWon")
        if won is not None:
            out["duels_won_pct"] = round(100 * won / duels, 1)
        elif gen.get("duelWinPct") is not None:
            out["duels_won_pct"] = round(100 * gen["duelWinPct"], 1)
    if gen.get("aerialsWon") is not None and gen.get("aerialsLost") is not None:
        out["aerials_won_total"] = gen["aerialsWon"] + gen["aerialsLost"]
    if gen.get("minutes") is not None:
        out["minutes"] = gen["minutes"]
    if out.get("xg") is not None and out.get("xa") is not None:
        out["xg_xa"] = round(out["xg"] + out["xa"], 3)
    return out


# ------------------------------------------------------------------ lances
TYPE_RAW = {   # tipo da ESPN (Opta) → tipo cru do conversor do OpenPlay
    "Pass": "pass", "Cross": "pass", "Free Kick": "pass", "Goal Kick": "pass", "Throw In": "pass",
    "Offside": "offsidepass", "Take On": "takeon", "Tackle": "tackle", "Attempted tackle": "challenge",
    "Aerial": "aerial", "Interception": "interception", "Clear": "clearance", "Ball touch": "balltouch",
    "Dispossessed": "dispossessed", "Blocked Pass": "blockedpass", "Ball Recovery": "ballrecovery",
    "Recovery": "ballrecovery", "Claim": "claim", "Punch": "punch", "Keeper Sweeper": "keepersweeper",
    "Smother": "smother", "Keeper Pick-up": "keeperpickup", "Shield ball opp": "shieldballopp", "Error": "error",
    "Shot Off Target": "missedshots", "Shot On Target": "savedshot", "Shot Blocked": "blockedshot",
    "Shot Hit Woodwork": "shotonpost", "Goal": "goal", "Own Goal": "goal", "Penalty Goal": "goal",
}
PASS_SET = {"Pass", "Cross", "Free Kick", "Goal Kick", "Throw In"}
INFER_OK = PASS_SET | {"Take On", "Aerial"}
SKIP_TEAMLESS = {"Start Delay", "End Delay", "Kickoff", "Halftime", "Start 2nd Half", "End Regular Time",
                 "Corner Awarded", "Out", "Assists Shot", "Assist", "End Extra Time", "Start Extra Time"}
BODY = {"Left Foot": "Left Foot", "Right Foot": "Right Foot", "Head": "Head", "Header": "Head"}
PATTERN = {"Fast Break": "q_fastbreak", "From Corner": "q_fromcorner", "Set Piece": "q_setpiece",
           "Free Kick": "q_directfreekick", "Penalty": "q_penalty"}


def norm_type(it: Dict[str, Any]) -> str:
    """Rodada 28m: a ESPN escreve o gol de vários jeitos ("Goal - Header", "Goal - Free-kick", "Penalty - Scored",
    "Penalty - Saved"…). Antes esses lances eram DESCARTADOS (o Barcelona 2 x 1 City ficava com 1 gol nos lances).
    Devolve o tipo canônico que o resto do conversor entende; marca pênalti em `it['penaltyKick']`."""
    t = str((it.get("type") or {}).get("text") or "").strip()
    low = t.lower()
    if low.startswith("penalty"):
        it.setdefault("penaltyKick", True)
        if "scored" in low or "goal" in low:
            return "Penalty Goal"
        if "saved" in low:
            return "Shot On Target"
        if "missed" in low or "post" in low or "wide" in low:
            return "Shot Hit Woodwork" if "post" in low else "Shot Off Target"
        return t
    from src.data_hub.quality import is_goal_text

    if low.startswith("own goal") or (is_goal_text(low) and it.get("ownGoal")):
        return "Own Goal"
    if is_goal_text(low):
        return "Goal"
    if it.get("scoringPlay") and t not in TYPE_RAW:
        return "Own Goal" if it.get("ownGoal") else "Goal"
    return t


def _ref_id(d: Any, kind: str) -> str:
    ref = str((d or {}).get("$ref") or "")
    m = re.search(rf"/{kind}/(\d+)", ref)
    return m.group(1) if m else ""


def _minute(clock: Dict[str, Any], period: int) -> Tuple[int, int]:
    disp = str((clock or {}).get("displayValue") or "")
    m = re.match(r"\s*(\d+)'?(?:\s*\+\s*(\d+))?", disp)
    v = float((clock or {}).get("value") or 0)
    sec = int(v % 60)
    if m:
        base = int(m.group(1)) + (int(m.group(2)) if m.group(2) else 0)
        return max(base - 1, 0), sec                      # StatsBomb: minuto = tempo decorrido (0' = 1º minuto)
    return int(v // 60), sec


def plays_frame(items: List[Dict[str, Any]], teams: Dict[str, str], athletes: Dict[str, str],
                gk_ids: Iterable[str] = ()) -> pd.DataFrame:
    """Lances da ESPN → tabela no formato que `OpenPlayProvider.convert_events` entende (Opta 0–100)."""
    gk = {str(g) for g in gk_ids}
    team_of_athlete: Dict[str, str] = {}
    seq = [it for it in items if (it.get("type") or {}).get("text") not in ("Start Delay", "End Delay")]
    seq.sort(key=lambda it: (int((it.get("period") or {}).get("number") or 1), float((it.get("clock") or {}).get("value") or 0),
                             int(str(it.get("id") or 0)) if str(it.get("id") or "").isdigit() else 0))
    rows: List[Dict[str, Any]] = []
    corner_for = ""                                       # time que ganhou o escanteio (o próximo passe dele da bandeira é a cobrança)

    def name_of(aid: str, text: str = "") -> str:
        if aid and athletes.get(aid):
            return athletes[aid]
        m = re.match(r"^(?:Goal!.*?\.\s*|Attempt \w+\.\s*)?([^()]+?) \(", text or "")
        return m.group(1).strip() if m else ""

    for i, it in enumerate(seq):
        t = norm_type(it)
        team = teams.get(_ref_id(it.get("team"), "teams"), "")
        parts = it.get("participants") or []
        period = int((it.get("period") or {}).get("number") or 1)
        minute, sec = _minute(it.get("clock") or {}, period)
        base = {"period": period, "minute": minute, "second": sec, "team": team,
                "x": it.get("fieldPositionX"), "y": it.get("fieldPositionY"),
                "end_x": it.get("fieldPosition2X"), "end_y": it.get("fieldPosition2Y")}
        aid = _ref_id((parts[0] if parts else {}).get("athlete"), "athletes")
        player = name_of(aid, it.get("text") or "")
        if aid and team:
            team_of_athlete[aid] = team
        if t == "Corner Awarded":
            corner_for = team
            continue
        if t in ("Assists Shot", "Assist"):               # marca o passe que gerou o chute / o gol
            for r in reversed(rows[-12:]):
                if r["type"] == "pass" and r["player"] == player:
                    r["q_keypass" if t == "Assists Shot" else "q_assist"] = True
                    break
            continue
        if t == "Substitution":
            pin = next((p for p in parts if p.get("type") == "subbed-in"), None)
            pout = next((p for p in parts if p.get("type") == "subbed-out"), None)
            if pout:
                rows.append({**base, "type": "substitutionoff", "outcome": "", "x": None, "y": None,
                             "player": name_of(_ref_id(pout.get("athlete"), "athletes"))})
            if pin:
                rows.append({**base, "type": "substitutionon", "outcome": "", "x": None, "y": None,
                             "player": name_of(_ref_id(pin.get("athlete"), "athletes"))})
            continue
        if t in ("Yellow Card", "Red Card") or it.get("redCard") and t not in TYPE_RAW:
            red, second = t == "Red Card" or bool(it.get("redCard")), "second yellow" in str(it.get("text") or "").lower()
            rows.append({**base, "type": "card", "outcome": "", "player": player, "q_yellow": t == "Yellow Card" and not second,
                         "q_red": red and not second, "q_secondyellow": second})
            continue
        if t == "Foul":
            fouler = next((p for p in parts if p.get("type") == "fouler"), None)
            fouled = next((p for p in parts if p.get("type") == "fouled"), None)
            for p, ok in ((fouler, False), (fouled, True)):
                if not p:
                    continue
                a = _ref_id(p.get("athlete"), "athletes")
                tm = teams.get(_ref_id(p.get("team"), "teams"), "") or team_of_athlete.get(a, "")
                rows.append({**base, "type": "foul", "outcome": "successful" if ok else "unsuccessful",
                             "player": name_of(a), "team": tm or team})
            continue
        if t == "Save" and aid and aid not in gk:
            raw = "blockedpass"                            # "defesa" de jogador de linha = bloqueio do chute
        else:
            raw = TYPE_RAW.get(t)
        if raw is None or not team:
            continue
        row = {**base, "type": raw, "player": player, "outcome": ""}
        if t == "Save":
            row["type"] = raw if raw == "blockedpass" else "save"
        if t == "Cross":
            row["q_cross"] = True
        elif t == "Free Kick":
            row["q_freekicktaken"] = True
        elif t == "Goal Kick":
            row["q_goalkick"] = True
        elif t == "Throw In":
            row["q_throwin"] = True
        if corner_for and raw == "pass" and team == corner_for:
            xx, yy = float(row["x"] or 0), float(row["y"] or 50)
            if xx >= 98 and (yy <= 2 or yy >= 98):          # saiu da bandeira: é a cobrança do escanteio
                row["q_cornertaken"] = True
            corner_for = ""
        elif corner_for and raw in ("pass", "shot", "clearance", "interception", "aerial"):
            corner_for = ""
        if t in ("Tackle", "Interception", "Clear", "Ball touch"):
            row["outcome"] = "successful"                 # desarme ganho (o perdido é "Attempted tackle")
        elif t in ("Attempted tackle", "Offside", "Dispossessed"):
            row["outcome"] = "unsuccessful"
        elif t in INFER_OK:
            # a ESPN não diz se o passe chegou: certo = a próxima ação com time é do MESMO time (e não foi pra fora)
            nxt = next((x for x in seq[i + 1:i + 5] if _ref_id(x.get("team"), "teams")
                        and (x.get("type") or {}).get("text") not in ("Assists Shot", "Assist")), None)
            out = i + 1 < len(seq) and (seq[i + 1].get("type") or {}).get("text") == "Out"
            same = nxt is not None and teams.get(_ref_id(nxt.get("team"), "teams"), "") == team
            if t == "Aerial":
                row["outcome"] = "successful" if same else "unsuccessful"
            else:
                row["outcome"] = "successful" if same and not out else "unsuccessful"
        if raw in ("missedshots", "savedshot", "blockedshot", "shotonpost", "goal"):
            row["xg"] = it.get("expectedGoals")
            row["body_part"] = BODY.get(((it.get("contactType") or {}).get("text") or ""))
            info = ((it.get("shotInfo") or {}).get("text") or "")
            if it.get("penaltyKick") or info == "Penalty":
                row["q_penalty"] = True
            elif PATTERN.get(info):
                row[PATTERN[info]] = True
            if it.get("ownGoal"):
                row["q_owngoal"] = True
            row["outcome"] = "goal" if raw == "goal" else ""
        rows.append(row)
    return pd.DataFrame(rows)


def to_events(items: List[Dict[str, Any]], internal_id: int, teams: Dict[str, str], athletes: Dict[str, str],
              gk_ids: Iterable[str], meta: Dict[str, Any]) -> pd.DataFrame:
    from src.data_hub.sources.openplay import OpenPlayProvider as OP

    raw = plays_frame(items, teams, athletes, gk_ids)
    if raw.empty:
        return raw
    for c in ("x", "y", "end_x", "end_y"):
        raw[c] = pd.to_numeric(raw[c], errors="coerce").clip(0, 100)
    df = OP.convert_events(raw, int(internal_id), meta.get("home_team_name", ""))
    if df.empty:
        return df
    df["event_id"] = df["event_id"].str.replace("op", "espn", regex=False)
    return OP.check_own_goals(df, meta.get("home_team_name", ""), meta.get("away_team_name", ""),
                              meta.get("home_score"), meta.get("away_score"))


def shots_rows(items: List[Dict[str, Any]], teams: Dict[str, str], athletes: Dict[str, str]) -> List[Dict[str, Any]]:
    """Mapa de chutes com a posição EXATA e o xG da Opta (escala 120×80, ataque para a direita)."""
    out = []
    out_map = {"Goal": "Goal", "Own Goal": "Goal", "Penalty Goal": "Goal", "Shot On Target": "Saved",
               "Shot Off Target": "Missed", "Shot Blocked": "Blocked", "Shot Hit Woodwork": "Post"}
    for it in items:
        t = norm_type(it)
        if t not in out_map or it.get("shootout"):
            continue
        x, y = it.get("fieldPositionX"), it.get("fieldPositionY")
        period = int((it.get("period") or {}).get("number") or 1)
        minute, _ = _minute(it.get("clock") or {}, period)
        parts = it.get("participants") or []
        aid = _ref_id((parts[0] if parts else {}).get("athlete"), "athletes")
        info = ((it.get("shotInfo") or {}).get("text") or "")
        situation = ("Penalty" if it.get("penaltyKick") or info == "Penalty" else
                     {"Fast Break": "FastBreak", "From Corner": "FromCorner", "Set Piece": "SetPiece",
                      "Free Kick": "FreeKick", "Regular Play": "RegularPlay"}.get(info, "RegularPlay"))
        team = teams.get(_ref_id(it.get("team"), "teams"), "")
        own = bool(it.get("ownGoal"))
        out.append({"team_name": team, "player_name": athletes.get(aid, ""), "minute": minute + 1,
                    "x": round(float(x) * 1.2, 2) if isinstance(x, (int, float)) else None,
                    "y": round((100 - float(y)) * 0.8, 2) if isinstance(y, (int, float)) else None,
                    "xg": it.get("expectedGoals"), "xgot": it.get("expectedGoalsOnTarget"),
                    "outcome": out_map[t], "situation": "OwnGoal" if own else situation,
                    "shot_type": BODY.get(((it.get("contactType") or {}).get("text") or ""), "Other"),
                    "period": str(period), "on_target": 1 if out_map[t] in ("Goal", "Saved") else 0,
                    "own_goal": int(own), "source": SOURCE})
    return out


def save_shots(conn, match_id: int, shots: List[Dict[str, Any]]) -> int:
    """Chutes exatos da Opta substituem os aproximados da narração; nunca apagam os de outra fonte (FotMob)."""
    from src.data_hub.sources import espn_commentary as N

    if not shots:
        return 0
    conn.execute(N._SHOTS_DDL)
    other = conn.execute("SELECT COUNT(*) FROM match_shots WHERE match_id = ? AND COALESCE(source,'') NOT IN (?, ?)",
                         (int(match_id), SOURCE, N.SOURCE)).fetchone()[0]
    if other:
        return 0
    conn.execute("DELETE FROM match_shots WHERE match_id = ? AND source IN (?, ?)", (int(match_id), SOURCE, N.SOURCE))
    conn.executemany(f"INSERT INTO match_shots (match_id, {', '.join(N.SHOT_COLS)}) VALUES (?{', ?' * len(N.SHOT_COLS)})",
                     [(int(match_id), *[s.get(k) for k in N.SHOT_COLS]) for s in shots])
    return len(shots)


def momentum_rows(items: List[Dict[str, Any]], teams_by_competitor: Dict[str, str]) -> List[Dict[str, Any]]:
    """Domínio minuto a minuto (probabilidade do time de marcar, publicada pela ESPN/Opta)."""
    out = []
    for it in items:
        team = teams_by_competitor.get(_ref_id(it.get("competitor"), "competitors"), "")
        if team and isinstance(it.get("probability"), (int, float)):
            out.append({"minuto": int(float(it.get("clock") or 0) // 60) + int(float(it.get("addedClock") or 0) // 60),
                        "periodo": it.get("period"), "time": team, "valor": float(it["probability"])})
    return out


def momentum_series(rows: List[Dict[str, Any]], home: str) -> List[List[float]]:
    """Mesmo formato do momentum da FotMob ([minuto, valor], +100 = mandante por cima, −100 = visitante), para a
    página do jogo e o Assistente lerem igual. A ESPN publica, por minuto, o time por cima e a probabilidade de gol
    dele; o valor é essa probabilidade relativa ao maior pico do jogo."""
    peak = max((r["valor"] for r in rows), default=0.0)
    if peak <= 0:
        return []
    return [[int(r["minuto"]), round(100.0 * r["valor"] / peak * (1 if r["time"] == home else -1), 1)] for r in rows]


# ------------------------------------------------------------------ busca
def fetch(get: Callable[[str, Dict[str, Any]], Dict[str, Any]], league: str, event_id: int,
          summary: Dict[str, Any], with_players: bool = True) -> Dict[str, Any]:
    """Baixa tudo da API core. `get(url, params)` faz o pedido (o provedor da ESPN controla ritmo e erros)."""
    base = f"{CORE}/{league}/events/{event_id}/competitions/{event_id}"
    teams: Dict[str, str] = {}
    athletes: Dict[str, str] = {}
    gk_ids: set = set()
    played: List[Tuple[str, str, str, bool]] = []          # (time_id, atleta_id, nome, goleiro)
    for r in summary.get("rosters") or []:
        tid = str((r.get("team") or {}).get("id") or "")
        tname = (r.get("team") or {}).get("displayName") or ""
        if tid:
            teams[tid] = tname
        for p in r.get("roster") or []:
            a = p.get("athlete") or {}
            aid = str(a.get("id") or "")
            if not aid:
                continue
            athletes[aid] = a.get("displayName") or a.get("fullName") or ""
            is_gk = ((p.get("position") or {}).get("abbreviation") or "") in ("G", "GK")
            if is_gk:
                gk_ids.add(aid)
            if p.get("starter") or (p.get("subbedIn") if not isinstance(p.get("subbedIn"), dict)
                                    else (p.get("subbedIn") or {}).get("didSub")):
                played.append((tid, aid, athletes[aid], is_gk))
    for c in ((summary.get("header") or {}).get("competitions") or [{}])[0].get("competitors") or []:
        tid = str(c.get("id") or (c.get("team") or {}).get("id") or "")
        if tid and tid not in teams:
            teams[tid] = (c.get("team") or {}).get("displayName") or ""
    out: Dict[str, Any] = {"teams": teams, "athletes": athletes, "gk_ids": gk_ids, "team_stats": {}, "players": {},
                           "plays": [], "momentum": [], "errors": 0}
    for tid, tname in teams.items():
        try:
            out["team_stats"][tname] = get(f"{base}/competitors/{tid}/statistics", {})
        except Exception:
            out["errors"] += 1
    page, pages = 1, 1
    while page <= pages and page <= 5:
        try:
            d = get(f"{base}/plays", {"limit": 1000, "page": page})
        except Exception:
            out["errors"] += 1
            break
        out["plays"].extend(d.get("items") or [])
        pages = int(d.get("pageCount") or 1)
        page += 1
    try:
        m = get(f"{base}/momentum", {"limit": 200})
        out["momentum"] = momentum_rows(m.get("items") or [], teams)
    except Exception:
        pass
    if with_players:
        for tid, aid, name, is_gk in played:
            try:
                st = get(f"{base}/competitors/{tid}/roster/{aid}/statistics/0", {})
            except Exception:
                out["errors"] += 1
                continue
            d = player_stat_dict(st, is_gk)
            if d:
                out["players"][(teams.get(tid, ""), name)] = d
    return out


def merge_player_rows(existing: Dict[str, Any], core: Dict[str, Any]) -> Dict[str, Any]:
    """Junta: o que a API core trouxe completa a ficha; chave que já existe na ficha da ESPN não muda de valor."""
    out = dict(existing or {})
    for k, v in (core or {}).items():
        if k not in out or out[k] is None:
            out[k] = v
    return out


def dumps(d: Dict[str, Any]) -> str:
    return json.dumps(d, ensure_ascii=False)
