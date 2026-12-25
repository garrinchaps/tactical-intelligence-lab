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
from collections import Counter
from src.data_hub.db import DataHubDB
from src.data_lake.ids import team_core
from src.scout import engine as E, snapshot as S
from src.squad import data as D
got = {}
real = E.identity_sanity
def spy(u, clubs=None):
    out = real(u, clubs); got.update(u=u.reset_index(drop=True).copy(), out=out.reset_index(drop=True).copy()); return out
E.identity_sanity = spy
S.build_universe(DataHubDB())
u, out = got["u"], got["out"].iloc[: len(got["u"])]
was = u["identidade_conflito"] if "identidade_conflito" in u else pd.Series(None, index=u.index)
hit = out["identidade_conflito"].notna() & was.isna()
ids = u["transfermarkt_id"].map(E._safe_str)
print("## Conferência da ficha contra os jogos, na base real")
print("linhas:", len(u), "· com cadastro e jogos no ano:", int((ids.ne("") & (pd.to_numeric(u["minutos_12m"], errors="coerce").fillna(0) > 0)).sum()), "· separadas:", int(hit.sum()), "· linhas criadas:", len(got["out"]) - len(u))
t = D.table("tm_transferencias")
t["transfermarkt_id"] = t["transfermarkt_id"].map(E._safe_str)
t = t[t["transfermarkt_id"].isin(set(ids[hit]))]
to = {k: [team_core(E._safe_str(x)) for x in g["para_clube"] if E._safe_str(x)] for k, g in t.groupby("transfermarkt_id")}
born, fm = (pd.to_datetime(u[c], errors="coerce") for c in ("nascimento", "nascimento_fm"))
rows = []
for i in u.index[hit]:
    r = u.loc[i]; club = team_core(E._safe_str(r["clube"]))
    a, b = E._country_code(r.get("nacionalidade")), E._country_code(r.get("nacionalidade_fm")) or E._country_code(r.get("nacionalidade_observada"))
    gap = abs((born[i] - fm[i]).days) if pd.notna(born[i]) and pd.notna(fm[i]) else None
    rows.append(dict(motivo=out.at[i, "identidade_conflito"], pais=("país de nascença não conferível" if not a or not b else "mesma nacionalidade" if a == b else "nacionalidade diferente"),
                     data=("data não conferível" if gap is None else "mesma data" if gap <= 3 else "outra data" if gap > 400 else "data em dúvida"),
                     transf=("o registro de transferências mostra a ida ao clube de hoje" if any(E._club_like(x, club) or E._club_qkey(x) == E._club_qkey(club) for x in to.get(ids[i], [])) else
                             "tem transferências, nenhuma para o clube de hoje" if to.get(ids[i]) else "sem transferências no registro"), nome=str(r["nome"])))
x = pd.DataFrame(rows)
if len(x):
    for cols in (["motivo"], ["motivo", "transf"], ["motivo", "data"], ["motivo", "pais", "data", "transf"]):
        print("\npor", " × ".join(cols)); print(x.groupby(cols).size().sort_values(ascending=False).to_string())
    for name, m in (("nacionalidade diferente e transferência confirmada", x["pais"].eq("nacionalidade diferente") & x["transf"].str.startswith("o registro")),
                    ("mesma nacionalidade, sem ida ao clube de hoje", x["pais"].eq("mesma nacionalidade") & x["transf"].str.startswith("tem"))):
        print("\nexemplos,", name, ":", ", ".join(x.loc[m, "nome"].sort_values().head(6)))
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
