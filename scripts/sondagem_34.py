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
from collections import Counter
from src.data_hub.db import DataHubDB
from src.scout import engine as E, snapshot as S
keep = {}
orig = E.load_player_history
def spy(*a, **k):
    r = orig(*a, **k); keep["h"] = r; return r
E.load_player_history = spy
orig2 = E.match_market_to_history
def spy2(p, hist, *a, **k):
    r = orig2(p, hist, *a, **k); keep["p"] = p.assign(_lig=r); return r
E.match_market_to_history = spy2
import tempfile
from pathlib import Path
from src.scout import evaluation as EV
tmp = Path(tempfile.mkdtemp())
for k, v in list(vars(EV).items()):
    if isinstance(v, Path) and "processed" in str(v): setattr(EV, k, tmp / v.name)
db = DataHubDB(); EV.save(EV.build(db)); print("Rankings montados agora:", sorted(x.name for x in tmp.iterdir()))
u = S.build_universe(db)["universe"]; h = keep["h"]
print("## Liga e casos")
txt = lambda c, d=None: (u if d is None else d)[c].map(E._safe_str) if c in (u if d is None else d) else pd.Series("", index=(u if d is None else d).index)
m = pd.to_numeric(u["minutos_12m"], errors="coerce").fillna(0); li, cl, q = txt("clube_liga"), txt("clube"), pd.to_numeric(u["qualidade"], errors="coerce")
print("linhas", len(u), "· com 450+ min", int((m >= 450).sum()), "· destas sem liga", int(((m >= 450) & li.eq("")).sum()), "· com nota", int(q.notna().sum()))
g = pd.DataFrame({"c": cl, "m": m})[(m >= 450) & li.eq("") & cl.ne("")].groupby("c").size().sort_values(ascending=False, kind="stable")
print("clubes sem liga:", len(g)); print(g.head(25).to_string())
for w in ("Derby County", "Millwall", "Wrexham", "Preston North End", "Bristol City", "Birmingham City", "Atlético-GO", "Athletic Club MG", "Athletic", "Hull City", "Burnley"):
    r = cl.eq(w); print(w, "· linhas", int(r.sum()), "· ligas", Counter(li[r]).most_common(3), "· nota mediana", q[r & (m >= 450)].median())
cols = [c for c in ("nome", "clube", "clube_liga", "papel", "idade", "jogos_12m", "minutos_12m", "qualidade", "transfermarkt_id", "fotmob_id", "pid", "fonte_clube_observado", "homonimo_sem_prova", "ultimo_jogo", "rating_12m", "qualidade_desempenho") if c in u]
hc = [c for c in ("core", "core_nome", "ultimo_time", "clube_fm", "posicao_observada", "pid", "jogos_12m", "minutos_12m", "ultimo_jogo", "nascimento_fm", "grafias") if c in h]
def show(t, names, club=None, gk=False):
    pat = "|".join(names); a = u["nome"].map(lambda x: E.player_core(E._safe_str(x))); b = h["core_nome"].astype(str)
    x = u[a.str.contains(pat, regex=True) & (cl.str.contains(club) if club else True)]; y = h[b.str.contains(pat, regex=True) & (txt("ultimo_time", h).str.contains(club) if club else True)]
    p = keep["p"]; pc = [c for c in ("nome", "clube", "nacionalidade", "nascimento", "funcao", "posicao", "ultima_temporada", "transfermarkt_id", "_lig") if c in p]
    print("cadastro:"); print(p[p["nome"].map(lambda x: E.player_core(E._safe_str(x))).str.contains(pat, regex=True) & (p["clube"].map(E._safe_str).str.contains(club) if club else True)][pc].to_string(index=False))
    print("---", t); print(x[cols].to_string(index=False)); print("histórico:"); print(y[hc].to_string(index=False))
show("Maga", ["^maga$"]); show("Victor Hugo", ["^victor hugo$"]); show("goleiros do Palmeiras", ["^carlos ", "^weverton", "^marcelo lomba"], "Palmeiras")
with db.connect() as c:
    print(pd.read_sql_query("SELECT m.data_source f, p.player_name n, p.position pos, COUNT(*) j, SUM(p.minutes) mi, MIN(m.match_date) de, MAX(m.match_date) ate FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id "
        "WHERE p.team_name = 'Palmeiras' AND m.match_date >= '2025-12-22' AND (p.position IN ('G', 'GK', 'Goalkeeper') OR p.player_name LIKE 'Carlos%') GROUP BY 1, 2, 3 ORDER BY 2, 1", c).to_string(index=False))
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
