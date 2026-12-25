"""TEMPORÁRIO (não entra no PR): quantas linhas cada etapa da montagem do Scout junta e que exceções ela engole, no código de `app_ref`.
Só contagens, tipo do erro e linha do código; valores das mensagens são mascarados."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
CHILD = r'''
import sys, warnings, logging
sys.path.insert(0, "."); print("base de jogos definida:", bool(__import__("os").getenv("TACTICAL_DB_PATH")))
warnings.simplefilter("ignore"); logging.disable(logging.WARNING)
import pandas as pd
from collections import Counter, defaultdict
from src.data_hub.db import DataHubDB
from src.data_lake.ids import team_core
from src.scout import engine as E, snapshot as S
got = {}
real = E.match_market_to_history
def spy(p, h):
    r = real(p, h); got.update(p=p.copy(), h=h.copy(), r=r); return r
E.match_market_to_history = spy
class Stop(Exception): pass
at = S.attach_club_metadata
def spy2(u, clubs):
    out = at(u, clubs); got.update(u=u.copy(), out=out.copy(), clubs=clubs.copy()); raise Stop
S.attach_club_metadata = spy2
try: S.build_universe(DataHubDB())
except Stop: pass
p, h, r = got["p"], got["h"], got["r"].dropna()
team = dict(zip(h["core"], h["ultimo_time"].map(E._safe_str))); last = dict(zip(h["core"], h["ultimo_jogo"].astype(str)))
cut = (pd.Timestamp.today() - pd.Timedelta(days=400)).strftime("%Y-%m-%d")
x = pd.DataFrame([(E._safe_str(p.at[i, "clube_id"]), E._safe_str(p.at[i, "clube"]), team[k]) for i, k in r.items() if last.get(k, "") >= cut and team.get(k) and E._safe_str(p.at[i, "clube"])], columns=["id", "cad", "jogo"])
x["jc"] = x["jogo"].map(team_core)
like = lambda a, b: E._club_like(team_core(a), team_core(b)) or E._club_qkey(team_core(a)) == E._club_qkey(team_core(b))
n = x.groupby(["id", "cad", "jc"]).agg(n=("jogo", "size"), jogo=("jogo", lambda v: v.mode().iloc[0])).reset_index()
nc = x.groupby("id").size(); nt = x.groupby("jc").size()
n["share_c"] = n["n"] / n["id"].map(nc); n["share_t"] = n["n"] / n["jc"].map(nt)
n["like"] = [like(a, b) for a, b in zip(n["cad"], n["jogo"])]
print("## O nome do clube no cadastro e nos jogos")
print("clubes do cadastro com atleta ligado e jogando:", n["id"].nunique(), "· atletas:", len(x))
ok = n[n["n"].ge(3) & n["share_c"].ge(.4) & n["share_t"].ge(.4)]
print("mesmo clube pelos atletas (3+, 40% dos dois lados):", len(ok), "· reconhecidos pelo nome:", int(ok["like"].sum()), "· NÃO reconhecidos pelo nome:", int((~ok["like"]).sum()), "com", int(ok.loc[~ok["like"], "n"].sum()), "atletas")
miss = ok[~ok["like"]].sort_values("n", ascending=False)
print("\n".join(f"{a} = {b} ({k}; {c:.0%} dos inscritos, {t:.0%} dos que jogam lá)" for a, b, k, c, t in zip(miss["cad"], miss["jogo"], miss["n"], miss["share_c"], miss["share_t"])))
far = n[n["n"].ge(3) & ~n["like"] & ~n.index.isin(ok.index)].sort_values("n", ascending=False).head(25)
print("\nfora do limite (não juntar):"); print("\n".join(f"{a} / {b} ({k}; {c:.0%}, {t:.0%})" for a, b, k, c, t in zip(far["cad"], far["jogo"], far["n"], far["share_c"], far["share_t"])))
u, out = got["u"], got["out"]
obs = E._boolean_mask(u["clube_observado"]); hasid = u["clube_id"].map(E._safe_str).ne("")
print("\natletas com clube observado e código no cadastro:", int((obs & hasid).sum()), "· sem liga do clube:", int((obs & hasid & out["clube_liga"].map(E._safe_str).eq("")).sum()), "· sem país:", int((obs & hasid & out["clube_pais"].map(E._safe_str).eq("")).sum()), "· sem valor do elenco:", int((obs & hasid & pd.to_numeric(out["clube_valor_total_eur"], errors="coerce").isna()).sum()))
off = {(E._safe_str(a), team_core(b)) for a, b in zip(miss["id"], miss["jogo"])}
bad = pd.Series([(E._safe_str(a), team_core(E._safe_str(b))) in off if E._safe_str(b) else False for a, b in zip(u["clube_id"], u["clube"])], index=u.index)
print("desses, no MESMO clube com outro nome:", int((obs & bad).sum()), "· sem liga:", int((obs & bad & out["clube_liga"].map(E._safe_str).eq("")).sum()))
print("ligas dos clubes não reconhecidos:", dict(Counter(got["clubs"].assign(i=got["clubs"]["transfermarkt_id"].map(E._safe_str)).query("i in @miss.id")["liga"]).most_common(20)) if "liga" in got["clubs"] else list(got["clubs"].columns))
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
