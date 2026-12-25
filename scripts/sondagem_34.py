"""TEMPORÁRIO (não entra no PR): quantas linhas cada etapa da montagem do Scout junta e que exceções ela engole, no código de `app_ref`.
Só contagens, tipo do erro e linha do código; valores das mensagens são mascarados."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
CHILD = r'''
import sys, os
sys.path.insert(0, "."); print("base de jogos definida:", bool(os.getenv("TACTICAL_DB_PATH")))
import pandas as pd
from src.data_hub.db import DataHubDB
q = lambda c, s: pd.read_sql_query(s, c)
P = {"sem lances guardados": 0}
with DataHubDB().connect() as c:
    print("## Lances guardados e xG por chute")
    e = q(c, "SELECT match_id, COUNT(*) n, SUM(type_name='Shot') chutes, SUM(type_name='Shot' AND shot_statsbomb_xg IS NOT NULL) com_xg, SUM(type_name='Shot' AND shot_statsbomb_xg > 0) xg_pos FROM events GROUP BY match_id")
    m = q(c, "SELECT match_id, COALESCE(data_source,'') src, competition_name comp, substr(match_date,1,4) ano, data_level FROM matches WHERE match_id IN (SELECT DISTINCT match_id FROM events)")
    e = e.merge(m, on="match_id", how="left"); e["fx"] = pd.cut(e["com_xg"] / e["chutes"].where(e["chutes"] > 0), [-1, 0, .5, .999, 1], labels=["nenhum", "ate metade", "quase todos", "todos"])
    print("partidas com lances:", len(e)); print(pd.crosstab(e["src"], e["fx"], dropna=False).to_string())
    z = e[(e["chutes"] > 0) & (e["com_xg"] == 0)]; print("sem nenhum xG:", len(z), z.groupby(["src", "comp"]).size().sort_values(ascending=False).head(15).to_dict())
    print("\n## Mapa de chutes (match_shots)")
    print(q(c, "SELECT source, COUNT(DISTINCT match_id) partidas, COUNT(*) chutes, SUM(xg IS NOT NULL) com_xg FROM match_shots GROUP BY source").to_string())
    print("partidas em que nenhum chute tem xG:", q(c, "SELECT source, COUNT(*) n FROM (SELECT match_id, MIN(source) source, MAX(xg IS NOT NULL) k FROM match_shots GROUP BY match_id) WHERE k = 0 GROUP BY source").to_dict("records"))
    print("\n## Cartões por jogador (chave yellow_cards)")
    print(q(c, "SELECT CASE WHEN match_id >= 12000000000 THEN 'fotmob' WHEN match_id BETWEEN 500000000 AND 1999999999 THEN 'espn' ELSE 'outra' END src, COUNT(*) n, SUM(json_extract(stats_json,'$.yellow_cards') IS NOT NULL) com FROM match_player_stats GROUP BY 1").to_string())
    print("\n## PPDA aproximado: desarmes, interceptações e faltas do time")
    t = q(c, "SELECT match_id, team_name, MAX(stat_key='tackles_won') d, MAX(stat_key='interceptions') i, MAX(stat_key='fouls') f, MAX(stat_key='passes_total') p, MAX(stat_key='passes_accurate') pa FROM match_team_stats GROUP BY match_id, team_name")
    t = t[(t["p"] == 1) | (t["pa"] == 1)]; print(t.groupby(["d", "i", "f"]).size().to_string())
'''


def main() -> int:
    sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent)]
    import _base_real as BR

    i = BR.prepare("cheia")
    BR.check_app_base(i)
    print(BR.banner(i), flush=True)
    Path("_etapas.py").write_text(CHILD, encoding="utf-8")
    return subprocess.run([sys.executable, "_etapas.py"], env={**os.environ, "PYTHONPATH": "."}).returncode


if __name__ == "__main__":
    raise SystemExit(main())
