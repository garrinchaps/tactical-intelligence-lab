"""TEMPORÁRIO (não entra no PR): quantas linhas cada etapa da montagem do Scout junta e que exceções ela engole, no código de `app_ref`.
Só contagens, tipo do erro e linha do código; valores das mensagens são mascarados."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
CHILD = r'''
import sys, warnings, logging, os, time
sys.path.insert(0, "."); print("base de jogos definida:", bool(os.getenv("TACTICAL_DB_PATH")))
warnings.simplefilter("ignore"); logging.disable(logging.WARNING)
import pandas as pd
from src.data_hub.db import DataHubDB
from src.data_hub import minutes as M
db = DataHubDB()
Q = """SELECT m.match_date d, m.competition_name comp, p.match_id mid, p.team_name t, COUNT(*) n, SUM(p.minutes IS NULL) nulos, SUM(COALESCE(p.minutes, 0) > 0) jogaram,
       EXISTS(SELECT 1 FROM match_lineups l WHERE l.match_id = p.match_id) tem, EXISTS(SELECT 1 FROM match_lineups l WHERE l.match_id = p.match_id AND l.team_name = p.team_name) mesmo
       FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id WHERE m.data_source = 'espn' GROUP BY 3, 4"""
with db.connect() as c:
    print("## Times sem minutos na ESPN")
    a = pd.read_sql_query(Q, c)
    s_ = a[(a["jogaram"] == 0) & (a["n"] >= 8)]
    print("times por jogo com números:", len(a), "· com 8+ atletas e ninguém com minutos:", len(s_), "· destes com escalação:", int((s_["tem"] > 0).sum()), "· com escalação e outro nome:", int(((s_["tem"] > 0) & (s_["mesmo"] == 0)).sum()))
    t0 = time.time()
    try:
        r = M.fill_from_timeline(c)
        b = pd.read_sql_query(Q, c)
    finally:
        c.rollback()
    x = a.merge(b[["mid", "t", "nulos", "jogaram"]], on=["mid", "t"], suffixes=("", "_2"))
    y = x[x["nulos_2"] < x["nulos"]]
    print("preenchido na cópia, sem gravar:", r, "· times por jogo que ganham minutos:", len(y), "· atuações com minutos a mais:", int((y["jogaram_2"] - y["jogaram"]).sum()), f"· {time.time() - t0:.0f} s")
    print(y.groupby("t").size().sort_values(ascending=False).head(15).to_string())
    print(y.groupby("comp").size().sort_values(ascending=False).head(15).to_string())
    print("de", y["d"].min(), "a", y["d"].max())
    k = b[(b["jogaram"] == 0) & (b["n"] >= 8) & (b["tem"] > 0)]
    print("continuam sem minutos, com escalação:", len(k)); print(k.sort_values("d", ascending=False).head(8)[["d", "comp", "t", "n", "mesmo"]].to_string(index=False))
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
