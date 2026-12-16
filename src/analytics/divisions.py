"""Rodada 28o — "listas das Séries A, B, C e D de 2027 pela tabela de 2026".

Calcula a classificação de cada série a partir dos PLACARES da base (3/1/0, uma partida por confronto) e aplica a
regra de acesso/rebaixamento. A regra é DECLARADA (`RULES`) e a saída diz que é uma estimativa:
- Série A, B e C: a tabela de pontos corridos decide (na Série C a 2ª fase muda a ordem dos 8 primeiros — a lista diz isso);
- Série D: o acesso é por mata-mata. Sobem os 4 que avançaram mais (mais jogos na temporada); sem mata-mata na base,
  a lista avisa que não dá para saber.
Nada é inventado: série sem jogos de 2026 na base fica "sem dados"."""
from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

SERIES = ("brasileirao serie a", "brasileirao serie b", "brasileirao serie c", "brasileirao serie d")
LABEL = {"brasileirao serie a": "Série A", "brasileirao serie b": "Série B", "brasileirao serie c": "Série C",
         "brasileirao serie d": "Série D"}
# (quantos sobem para a série de cima, quantos descem para a de baixo) — regulamento CBF 2026; conferir a cada ano
RULES = {"brasileirao serie a": (0, 4), "brasileirao serie b": (4, 4), "brasileirao serie c": (4, 4),
         "brasileirao serie d": (4, 0)}
MIN_GAMES = 30   # menos jogos que isso = temporada incompleta na base (aviso)


def _season_games(cat: pd.DataFrame, key: str, season: str) -> pd.DataFrame:
    from src.data_hub.comp_names import comp_key, harmonize_seasons

    if cat is None or cat.empty:
        return cat.iloc[0:0] if cat is not None else pd.DataFrame()
    m = cat[cat["competition_name"].map(comp_key) == key].copy()
    if m.empty:
        return m
    m["_sea"] = harmonize_seasons(m)
    return m[m["_sea"].astype(str) == str(season)].dropna(subset=["home_score", "away_score"])


def table_for(cat: pd.DataFrame, key: str, season: str) -> pd.DataFrame:
    from src.ui.pages.competition import league_dedupe, standings

    g = _season_games(cat, key, season)
    if g is None or g.empty:
        return pd.DataFrame()
    if key != "brasileirao serie d":
        g = league_dedupe(g)
    return standings(g)


def next_season(cat: pd.DataFrame, season: str = "2026") -> Dict[str, Dict]:
    """série → {"times": [...], "sobem": [...], "descem": [...], "chegam": [...], "avisos": [...], "jogos": n}."""
    tabs = {k: table_for(cat, k, season) for k in SERIES}
    out: Dict[str, Dict] = {}
    up: Dict[str, List[str]] = {}
    down: Dict[str, List[str]] = {}
    notes: Dict[str, List[str]] = {k: [] for k in SERIES}
    for k in SERIES:
        t = tabs[k]
        n_up, n_down = RULES[k]
        if t is None or t.empty:
            notes[k].append("sem jogos desta série em " + season + " na base")
            up[k], down[k] = [], []
            continue
        teams = t["time"].tolist()
        if k == "brasileirao serie d":
            # mata-mata: quem foi mais longe jogou mais vezes
            j = t.sort_values(["J", "P", "SG"], ascending=False)
            spread = int(j["J"].max() - j["J"].median()) if len(j) else 0
            up[k] = j["time"].head(n_up).tolist() if spread >= 4 else []
            if not up[k]:
                notes[k].append("acesso por mata-mata e a base não tem os confrontos finais — os 4 que sobem não dá "
                                "para saber pelos placares")
            else:
                notes[k].append("acesso por mata-mata: sobem os 4 que mais avançaram (mais jogos) — estimativa")
            down[k] = []
        else:
            up[k] = teams[:n_up] if n_up else []
            down[k] = teams[-n_down:] if n_down and len(teams) > n_down else []
            if k == "brasileirao serie c":
                notes[k].append("na Série C a 2ª fase (quadrangulares) decide o acesso; a lista usa a soma de pontos — "
                                "estimativa")
        games = int(t["J"].sum() // 2)
        if games < MIN_GAMES:
            notes[k].append(f"só {games} jogos na base — temporada incompleta")
    for i, k in enumerate(SERIES):
        t = tabs[k]
        base = t["time"].tolist() if t is not None and not t.empty else []
        stay = [x for x in base if x not in up.get(k, []) and x not in down.get(k, [])]
        arrive_from_above = down.get(SERIES[i - 1], []) if i > 0 else []
        arrive_from_below = up.get(SERIES[i + 1], []) if i + 1 < len(SERIES) else []
        out[k] = {"serie": LABEL[k], "times": sorted(set(stay + arrive_from_above + arrive_from_below)),
                  "sobem": up.get(k, []), "descem": down.get(k, []),
                  "chegam": arrive_from_above + arrive_from_below, "avisos": notes[k],
                  "jogos": int(t["J"].sum() // 2) if t is not None and not t.empty else 0}
    return out


def team_division(plan: Dict[str, Dict], team: str) -> Optional[str]:
    """Em que série o time joga no ano seguinte (pela lista calculada), ou None."""
    for k, v in plan.items():
        if team in v.get("times", []):
            return v["serie"]
    return None


if __name__ == "__main__":       # python -m src.analytics.divisions [temporada]
    import sys

    from src.data_hub.db import DataHubDB

    sea = sys.argv[1] if len(sys.argv) > 1 else "2026"
    _db = DataHubDB()
    plan = next_season(_db.catalog_memo(_db.stable_version(force=True)), sea)
    for v in plan.values():
        print(f"\n== {v['serie']} {int(sea) + 1} ({len(v['times'])} times) ==")
        print(", ".join(v["times"]) or "—")
        for a in v["avisos"]:
            print("  aviso:", a)
