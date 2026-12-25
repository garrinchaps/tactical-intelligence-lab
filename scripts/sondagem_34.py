"""TEMPORÁRIO (não entra no PR): quantas linhas cada etapa da montagem do Scout junta e que exceções ela engole, no código de `app_ref`.
Só contagens, tipo do erro e linha do código; valores das mensagens são mascarados."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
CHILD = r'''
import functools, re, sys, time, traceback, warnings, logging
sys.path.insert(0, "."); print("base de jogos definida:", bool(__import__("os").getenv("TACTICAL_DB_PATH")))
warnings.simplefilter("ignore"); logging.disable(logging.WARNING)
from src.data_hub.db import DataHubDB
from src.scout import engine as E, snapshot as S
import pandas as pd
print("pandas", pd.__version__)
LOG = []
def mask(x):
    return re.sub(r"\d", "#", re.sub(r"'[^']*'|\"[^\"]*\"", "'…'", str(x)))[:200]
def wrap(mod, name):
    f = getattr(mod, name, None)
    if f is None:
        LOG.append(f"{name}: não existe nesta versão"); return
    @functools.wraps(f)
    def g(*a, **k):
        n = next((len(x) for x in a if isinstance(x, pd.DataFrame)), None); t = time.time()
        try:
            r = f(*a, **k)
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)
            LOG.append(f"{name}: {n} linhas -> ERRO {type(e).__name__} em " + " < ".join(f"{Path(x.filename).name}:{x.lineno} ({x.name})" for x in tb[::-1] if "/src/" in x.filename)[:300] + f" · {mask(e)}")
            fr = [x for x in tb if "/src/" in x.filename][-1]; LOG.append("    " + mask(fr.line))
            loc = e.__traceback__
            while loc.tb_next: loc = loc.tb_next
            tb_ = e.__traceback__
            while tb_:
                if tb_.tb_frame.f_code.co_name == "_absorb":
                    v = tb_.tb_frame.f_locals; c = v.get("col"); LOG.append(f"    coluna {c}: tipo {v['d'][c].dtype}, valor do tipo {type(v.get('v')).__name__}")
                tb_ = tb_.tb_next
            raise
        LOG.append(f"{name}: {n} -> {len(r) if isinstance(r, pd.DataFrame) else type(r).__name__} linhas · {time.time() - t:.0f} s")
        return r
    setattr(mod, name, g)
from pathlib import Path
for n in ("load_player_history", "build_market_universe", "fill_homonyms_from_club", "add_quality_scores", "merge_external_ratings", "merge_rankings", "canonical_clubs", "fix_club_leagues",
          "youth_caps", "merge_youth", "senior_caps", "merge_senior", "youth_only_players", "merge_club_aliases", "merge_cross_source_duplicates", "merge_verified_player_duplicates",
          "merge_identity_gaps", "identity_sanity", "drop_stale_cadastro"):
    wrap(E, n)
wrap(S, "attach_club_metadata")
from src.data_hub import gender as G
wrap(G, "drop_women_players")
dt = {}
orig = E.merge_club_aliases
def spy(u):
    dt.update({c: str(t) for c, t in u.dtypes.items()}); return orig(u)
E.merge_club_aliases = spy
u = S.build_universe(DataHubDB())["universe"]
print("## Etapas da montagem do Scout")
print("\n".join("- " + x for x in LOG))
from collections import Counter
print("tipos das colunas antes da junção:", dict(Counter(dt.values())))
print({c: dt.get(c) for c in ("clube_liga", "clube_pais", "clube_valor_total_eur", "clube_id", "clube_tm", "clube", "origem", "liga", "fotmob_id", "transfermarkt_id", "idade", "nascimento")})
fid = pd.to_numeric(u["fotmob_id"], errors="coerce").dropna() if "fotmob_id" in u else pd.Series(dtype=float); tid = u["transfermarkt_id"].map(lambda x: str(x) if pd.notna(x) else "")
print("final:", len(u), "linhas; id da FotMob repetido:", int(fid.duplicated().sum()), "; id do cadastro repetido:", int(tid[tid.ne("") & tid.ne("nan")].duplicated().sum()))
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
