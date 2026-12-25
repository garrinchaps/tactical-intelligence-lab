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
from src.scout import overall as O, snapshot as S
kept = []
real = O.calibrate
def spy(*a, **k):
    r = real(*a, **k); kept.append(r); return r
O.calibrate = spy
u = S.build_universe(DataHubDB())["universe"]
print("## Pesos escolhidos na montagem")
r = max(kept, key=lambda x: len(x.get("alvos") or {}), default=None)
if r:
    print("escolhido:", r["pesos"], "· referências achadas:", len(r["alvos"]), "· erro médio fora da amostra:", r["erro_cv"])
    g = pd.DataFrame(r["grade"])
    g["objetivo"] = -pd.to_numeric(g["erro_medio_alvos"]) - 3 * g["tetos_estourados_medio"]
    print(g.sort_values("objetivo", ascending=False, kind="stable").to_string(index=False))
    c = r["correcao"]
    if c: print("correção:", {k: round(b, 2) for k, b in zip(c["cols"], c["beta"])}, "· n", c["n"])
t = pd.to_numeric(u.get("ovr_nota_fotmob"), errors="coerce"); m = pd.to_numeric(u["minutos_12m"], errors="coerce").fillna(0); q = pd.to_numeric(u["qualidade"], errors="coerce")
k = (m >= 900) & q.notna()
print("900+ min com nota:", int(k.sum()), "· sem nota dos jogos:", int((k & t.isna()).sum()), "· mediana da nota com e sem:", q[k & t.notna()].median(), q[k & t.isna()].median())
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
