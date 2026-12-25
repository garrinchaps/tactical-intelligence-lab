"""Rodada 34 — onde o atleta do cadastro perde os minutos para outra linha do mesmo clube (base REAL). Só nomes, clubes, datas e minutos."""
import logging, os, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).resolve().parent))
logging.disable(logging.WARNING)
import _base_real as B
info = B.prepare("cheia"); B.check_app_base(info)
from src.data_hub.db import DataHubDB
from src.data_lake.ids import player_core
from src.scout import engine as E, evaluation as EV, snapshot as S
from src.squad import data as D
CASES = [("Ivan Lima", "Lima", "Piast"), ("Jhon Alex Palacios", "John Palacios", "Orenburg"), ("Riquelme", "Riquelme Avellar", "Vasco"), ("Pedro Rangel", "Pedro Martins", "Sport"),
         ("Lucas Lohan", "Lucas Silva", "Vit"), ("Esat Buğa", "Ismail Buga", "Konya"), ("Anıl Yiğit Çınar", "Anil Yigit Cinar", "Kara"), ("Juanse Rodríguez", "Yefrei Rodríguez", "Tondela"),
         ("Karl Gunnarsson", "Karl Gunnarsson", "ster"), ("Cheick Oumar Konaté", "Cheick Konaté", "Kifisia"), ("Jesús Rivas", "Jesus Rivas", "Puebla"), ("Miguel Crespo", "Miguel Crespo", "Basak"),
         ("Wallace", "Wallace", "Londrina"), ("Ousmane Camara", "Ousmane Camara", "Castell"), ("Pablo García", "Pablo García", "Gij"), ("Ádám Nagy", "Adam Nagy", "Ferenc")]
want = {player_core(x) for a, b, _ in CASES for x in (a, b)}
db = DataHubDB()
tm = D.table("tm_jogadores"); tm = tm[tm["nome"].astype(str).map(player_core).isin(want)]
with db.connect() as c:
    names = [r[0] for r in c.execute("SELECT DISTINCT player_name FROM match_player_stats WHERE player_name IS NOT NULL")]
    names = [n for n in names if player_core(n) in want]
    ph = ",".join("?" * len(names))
    st = pd.read_sql_query(f"""SELECT p.player_name, p.team_name, m.data_source, CAST(json_extract(p.stats_json,'$.fotmob_id') AS INTEGER) fid, COUNT(*) n, SUM(p.minutes) mins, MIN(m.match_date) de, MAX(m.match_date) ate
        FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id WHERE p.player_name IN ({ph}) AND m.match_date >= date('now','-365 days') AND p.minutes > 0 GROUP BY 1,2,3,4""", c, params=names)
    ro = pd.read_sql_query("SELECT player_id, name, team, substr(birth,1,4) ano, position, substr(fetched_at,1,10) em FROM fotmob_rosters", c)
    es = pd.read_sql_query("SELECT * FROM espn_rosters", c)
st["core"], ro["core"], es["core"] = st["player_name"].map(player_core), ro["name"].map(player_core), es["name"].map(player_core)
for a, b, club in CASES:
    k = {player_core(a), player_core(b)}
    print(f"\n### {a} × {b} ({club})")
    t = tm[tm["nome"].map(player_core).isin(k)]
    print("cadastro:", [(r.nome, r.clube, str(r.nascimento)[:4], r.posicao, str(r.ultima_temporada)) for r in t.itertuples()][:8])
    print("jogos:", [tuple(x) for x in st[st["core"].isin(k)].drop(columns="core").itertuples(index=False)][:14])
    print("elenco FotMob:", [tuple(x) for x in ro[ro["core"].isin(k)].drop(columns="core").itertuples(index=False)][:8])
    print("elenco ESPN:", [(r["name"], r["team"], str(r.get("birth"))[:4]) for _, r in es[es["core"].isin(k)].iterrows()][:8])
SHOW = ("nome", "clube", "clube_tm", "papel", "minutos_12m", "pid", "_hkey", "historico_ambiguo", "apelidos_core", "grafias", "posicao_observada", "nascimento_fm", "clube_fm", "clube_liga", "competicao_principal", "nivel_competicao_principal", "_lvl")
def show(tag, u):
    if not isinstance(u, pd.DataFrame) or u.empty: return
    core = u["_core"] if "_core" in u else u["core_nome"] if "core_nome" in u else u["nome"].map(player_core)
    hit = core.astype(str).isin(want)
    for col in ("apelidos_core", "grafias"):
        if col in u: hit |= u[col].fillna("").astype(str).map(lambda s: bool(set(s.split("|")) & want))
    v = u[hit]; v = v[[c for c in (*SHOW, "core", "core_nome", "ultimo_time", "minutos") if c in v]]
    print(f"\n::group::{tag}: {len(u)} linhas, {len(v)} dos casos"); 
    for r in v.head(90).to_dict("records"): print("  ", {k: x for k, x in r.items() if not (x is None or x != x or x == "")})
    print("::endgroup::", flush=True)
def wrap(mod, name, tag=None):
    f = getattr(mod, name)
    def g(*a, **k):
        out = f(*a, **k); show(tag or name, out); return out
    setattr(mod, name, g)
res = EV.build(db); EV.save(res)
ev = res["jogadores"] if "jogadores" in res else None
if ev is not None:
    v = ev[ev["core"].isin(want)]; print("\nRankings:", [tuple(x) for x in v[[c for c in ("player_name", "team_name", "comp", "season", "minutes", "nivel_competicao") if c in v]].itertuples(index=False)][:60])
for n in ("load_player_history", "build_market_universe", "fill_homonyms_from_club", "merge_rankings", "canonical_clubs", "fix_club_leagues", "youth_only_players", "merge_club_aliases", "merge_cross_source_duplicates",
          "merge_verified_player_duplicates", "merge_identity_gaps", "identity_sanity", "drop_stale_cadastro"):
    wrap(E, n)
u = S.build_universe(db)["universe"]
liga = u["clube_liga"].fillna("").astype(str).str.strip().ne(""); niv = pd.to_numeric(u["nivel_competicao_principal"], errors="coerce").notna(); q = pd.to_numeric(u["qualidade"], errors="coerce").notna()
print("\nCom nota:", int(q.sum()), "· sem nível da competição:", int((q & ~niv).sum()), "· destes, com liga conhecida:", int((q & ~niv & liga).sum()), "· homônimos entre eles:", int((q & ~niv & liga & u["_core"].duplicated(keep=False)).sum()))
import re
bad = re.compile("[ıŁłØøĐđÐðßÆæŒœÞþƏəĦħ]")
print("Nomes de atleta com letra que a normalização apaga:", sum(bool(bad.search(n)) for n in [r[0] for r in db.connect().__enter__().execute("SELECT DISTINCT player_name FROM match_player_stats WHERE player_name IS NOT NULL")]))
