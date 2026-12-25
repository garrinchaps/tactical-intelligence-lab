"""TEMPORÁRIO (não entra no PR): quantas linhas cada etapa da montagem do Scout junta e que exceções ela engole, no código de `app_ref`.
Só contagens, tipo do erro e linha do código; valores das mensagens são mascarados."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
CHILD = r'''
import sys, warnings, logging, os
sys.path.insert(0, "."); print("base de jogos definida:", bool(os.getenv("TACTICAL_DB_PATH")))
warnings.simplefilter("ignore"); logging.disable(logging.WARNING)
import pandas as pd
from src.data_hub.db import DataHubDB
from src.scout import engine as E, snapshot as S
got = {}
real = E.build_market_universe
def spy(tm, *a, **k):
    if tm is not None and len(tm) > got.get("n", 0): got["n"], got["tm"] = len(tm), tm
    return real(tm, *a, **k)
E.build_market_universe = spy
if hasattr(S, "build_market_universe"): S.build_market_universe = spy
r = S.build_universe(DataHubDB()); u = r["universe"]; tm = got["tm"]
print("## De quem é o cadastro")
fold = lambda s: E.player_core(str(s))
tm = tm.assign(_c=tm["nome"].map(fold), id=pd.to_numeric(tm["transfermarkt_id"], errors="coerce"))
show = [c for c in ("nome", "clube", "nacionalidade", "nascimento", "funcao", "ultima_temporada", "id") if c in tm]
for words in (("pagano",), ("kalimuendo",), ("szoboszlai",), ("nypan",), ("palacios", "jhon")):
    print("---", words)
    x = u[u["nome"].map(fold).map(lambda c: all(w in c.split() or w in c for w in words))]
    cols = [c for c in ("nome", "clube", "idade", "nacionalidade", "papel", "jogos_12m", "minutos_12m", "transfermarkt_id", "fotmob_id", "pid") if c in x]
    print("no Scout:"); print(x[cols].to_string(index=False))
    ids = set(pd.to_numeric(x["transfermarkt_id"], errors="coerce").dropna())
    y = tm[tm["_c"].map(lambda c: all(w in c for w in words)) | tm["id"].isin(ids)]
    print("no cadastro:"); print(y[show].to_string(index=False))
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
