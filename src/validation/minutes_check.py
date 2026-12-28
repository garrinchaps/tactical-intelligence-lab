"""Rodada 34 — os minutos do app conferidos com uma terceira fonte: as aparições do Transfermarkt (`tm_aparicoes`), que as notas não usam.

`ratings_compare` mostra QUANTO as notas mudam com as correções da rodada; aqui se mede qual das duas versões ACERTA os minutos, a base de
tudo: a nota pondera por eles, os números por 90 dividem por eles e os motores os usam como filtro.

O pacote cobre ligas europeias, copas e torneios continentais; o resto da base (Brasil, Argentina, segundas divisões…) não é conferido.
Só agregados saem daqui."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

VERSIONS = ("antes", "depois")
FOUND = 8                 # atletas do jogo achados nas DUAS versões para dizer que a base tem o jogo
GAP = 5                   # minutos de tolerância (acréscimos, minuto da troca)
NEAR = .1                 # total do ano "perto": até 10% de diferença
MIN_MINUTES = 900         # total do ano: só quem jogou isso no pacote
LAG = 60                  # dias que o pacote pode estar atrás do fim do ano do Scout; além disso, os períodos são outros
REPEATS = ("duas_no_clube_dele", "so_uma_no_clube_dele", "clube_nao_reconhecido")


def _tm(tm: Optional[pd.DataFrame]) -> pd.DataFrame:
    if tm is None or tm.empty or not {"transfermarkt_id", "nome", "data", "minutos", "jogo_id"} <= set(tm.columns):
        return pd.DataFrame()
    x = tm.assign(minutos=pd.to_numeric(tm["minutos"], errors="coerce"), data=tm["data"].astype(str).str[:10])
    return x[x["minutos"] > 0]


def _around(x: pd.DataFrame) -> pd.DataFrame:
    """As aparições `x` (com `i`) nas três datas possíveis: a do pacote e um dia de fuso para cada lado."""
    return pd.concat([x.assign(day=(pd.to_datetime(x["data"]) + pd.Timedelta(days=k)).dt.strftime("%Y-%m-%d")) for k in (-1, 0, 1)])


def _twice(x: pd.DataFrame, o: pd.DataFrame, clubs: pd.DataFrame) -> pd.DataFrame:
    """As aparições achadas mais de uma vez, uma linha por achado, com `dele`: a linha é do clube que o pacote dá ao atleta naquele jogo?"""
    from src.data_lake.ids import team_core
    from src.scout.engine import _club_like

    name = clubs.assign(k=pd.to_numeric(clubs["transfermarkt_id"], errors="coerce")).drop_duplicates("k").set_index("k")["nome"]
    h = _around(x.assign(clube=pd.to_numeric(x["clube_id"], errors="coerce").map(name))).merge(o[["core", "day", "minutes", "team_name"]], on=["core", "day"])
    h = h[h["i"].duplicated(keep=False)]
    pairs = h[["team_name", "clube"]].drop_duplicates()
    like = {(a, b): isinstance(b, str) and _club_like(team_core(str(a or "")), team_core(b)) for a, b in zip(pairs["team_name"], pairs["clube"])}
    return h.assign(dele=[like[k] for k in zip(h["team_name"], h["clube"])]).sort_values(["i", "day", "team_name"])


def repeated(ours: pd.DataFrame, tm: Optional[pd.DataFrame], clubs: Optional[pd.DataFrame], n: int = 40) -> List[str]:
    """Amostra das contadas duas vezes no clube do atleta e, depois, das de clube não reconhecido (artefato: tem nome de atleta)."""
    from src.data_lake.ids import player_core

    x = _tm(tm)
    if x.empty or clubs is None or clubs.empty or "clube_id" not in x or "team_name" not in ours:
        return []
    x = x.assign(core=x["nome"].map({k: player_core(k) for k in x["nome"].unique()})).reset_index(drop=True).reset_index(names="i")
    x = x[x["core"].map(x.groupby("core")["transfermarkt_id"].nunique()).eq(1) & x["core"].ne("")]
    h = _twice(x, ours.assign(day=ours["day"].astype(str).str[:10]), clubs)
    many = h.groupby("i")["dele"].transform("sum")
    return [f"- {g['core'].iat[0]} ({g['clube'].iat[0]}, {g['data'].iat[0]}): " + " · ".join(f"{t} {d} {m:g} min" for t, d, m in zip(g["team_name"], g["day"], g["minutes"]))
            for part in (h[many >= 2], h[many == 0]) for _, g in list(part.groupby("i"))[:: max(1, part["i"].nunique() // n)][:n]]


def appearances(ours: Dict[str, pd.DataFrame], tm: Optional[pd.DataFrame], clubs: Optional[pd.DataFrame] = None) -> Optional[Dict[str, Any]]:
    """Cada aparição do pacote procurada em cada versão pelo nome e pela data (± 1 dia de fuso). `ours[versão]`: core, day, minutes.
    Um jogo só entra se as duas versões acham `FOUND` atletas dele (a base tem o jogo). Ficam de fora o nome de dois atletas no pacote e o que
    só uma das versões conhece. Com `clubs` (`tm_clubes`) e o clube de cada linha, as repetidas são separadas em `REPEATS`: contagem dobrada
    ou homônimo de outro clube, que o pacote não tem."""
    from src.data_lake.ids import player_core

    x = _tm(tm)
    if x.empty:
        return None
    x = x.assign(core=x["nome"].map({n: player_core(n) for n in x["nome"].unique()}))
    twice = x["core"].map(x.groupby("core")["transfermarkt_id"].nunique()).gt(1) | x["core"].eq("")
    out: Dict[str, Any] = {"homonimos_fora": int(x.loc[twice, "transfermarkt_id"].nunique())}
    known = {v: x["core"].isin(set(ours[v]["core"])) for v in VERSIONS}                                   # "depois" fica com o nome do cadastro:
    alone = lambda v, o: int(x.loc[~twice & known[v] & ~known[o], "core"].nunique())                      # nome que só uma tem não conta contra a outra
    out["so_uma_versao"] = {"antes": alone("antes", "depois"), "depois": alone("depois", "antes")}
    x = x[~twice & known["antes"] & known["depois"]]
    sums = {"minutos": "sum", **({"clube_id": "first"} if "clube_id" in x else {})}
    x = x.groupby(["jogo_id", "core", "data"], as_index=False).agg(sums).reset_index(names="i")
    days = _around(x)
    got = {}
    for v in VERSIONS:
        o = ours[v].assign(day=ours[v]["day"].astype(str).str[:10], minutes=pd.to_numeric(ours[v]["minutes"], errors="coerce"))
        hit = days.merge(o[["core", "day", "minutes"]], on=["core", "day"]).groupby("i")["minutes"].agg(["size", "first"])
        got[v] = hit.reindex(x["i"])
    both = pd.Series(True, index=x.index)
    for v in VERSIONS:
        both &= got[v]["size"].notna().groupby(x["jogo_id"].to_numpy()).transform("sum").ge(FOUND).to_numpy()
    x = x[both]
    out.update(aparicoes=len(x), jogos=int(x["jogo_id"].nunique()), atletas=int(x["core"].nunique()), versoes={})
    for v in VERSIONS:
        h = got[v].loc[x["i"]]
        one, right = h["size"].eq(1).to_numpy(), (h["first"].to_numpy() - x["minutos"].to_numpy())
        right = one & (abs(right) <= GAP)
        out["versoes"][v] = {"uma_vez_certa": int(right.sum()), "uma_vez_outros_minutos": int((one & ~right).sum()), "nao_achada": int(h["size"].isna().sum()),
                             "repetida": int(h["size"].ge(2).sum())}
    if clubs is not None and not clubs.empty and "clube_id" in x and all("team_name" in ours[v] for v in VERSIONS):
        out["repetidas"] = {}
        for v in VERSIONS:
            many = _twice(x, ours[v].assign(day=ours[v]["day"].astype(str).str[:10]), clubs).groupby("i")["dele"].sum()
            out["repetidas"][v] = dict(zip(REPEATS, (int(many.ge(2).sum()), int(many.eq(1).sum()), int(many.eq(0).sum()))))
    return out


def totals(markets: Dict[str, pd.DataFrame], tm: Optional[pd.DataFrame], today: str) -> Optional[Dict[str, Any]]:
    """Os minutos do último ano que o Scout mostra (`minutos_12m`) ÷ os do pacote, na mesma pessoa pelo id do Transfermarkt. O app também
    conta competições que o pacote não tem (seleção, copas menores): passar um pouco de 1 é esperado; dobro e metade, não.
    Pacote que acaba mais de `LAG` dias antes de `today` não confere nada: seriam períodos diferentes."""
    x = _tm(tm)
    if x.empty:
        return None
    since = str((pd.Timestamp(today) - pd.Timedelta(days=365)).date())
    ids = lambda s: s.astype(str).str.replace(r"\.0$", "", regex=True)
    last = str(x["data"].max())
    if (pd.Timestamp(today) - pd.Timestamp(last)).days > LAG:
        return {"desde": since, "ultima_aparicao": last, "versoes": {}}
    x = x[x["data"] >= since]
    ref = x["minutos"].groupby(ids(x["transfermarkt_id"])).sum()
    ref = ref[ref >= MIN_MINUTES]
    mins = {}
    for v in VERSIONS:
        m = markets[v].assign(k=ids(markets[v]["transfermarkt_id"]), m=pd.to_numeric(markets[v]["minutos_12m"], errors="coerce"))
        mins[v] = m[m["k"].isin(ref.index) & ~m["k"].duplicated(keep=False)].set_index("k")["m"]
    both = mins["antes"].index.intersection(mins["depois"].index)                                         # as mesmas pessoas nas duas versões
    if both.empty:
        return None
    out: Dict[str, Any] = {"n": len(both), "desde": since, "ultima_aparicao": str(x["data"].max()), "versoes": {}}
    for v in VERSIONS:
        r = (mins[v].loc[both] / ref.loc[both]).dropna()
        out["versoes"][v] = {"com_numero": len(r), "perto": int(r.between(1 - NEAR, 1 + NEAR).sum()), "metade_ou_menos": int(r.le(.55).sum()),
                             "uma_vez_e_meia_ou_mais": int(r.ge(1.5).sum()), "mediana": round(float(r.median()), 3) if len(r) else None}
    return out


def to_md(a: Optional[Dict[str, Any]], t: Optional[Dict[str, Any]]) -> str:
    i = lambda v: f"{int(v):,}".replace(",", ".")
    of = lambda v, n: f"{i(v)} de {i(n)}" + (f" ({100 * v / n:.1f}%)".replace(".", ",") if n else "")
    L = ["#### Quem acerta os minutos? Conferência com uma terceira fonte (aparições do Transfermarkt)", ""]
    if not a and not t:
        return "\n".join(L + ["Sem o pacote do Transfermarkt nesta base: sem conferência."])
    if a:
        n = a["aparicoes"]
        L += [f"{i(n)} aparições de {i(a['atletas'])} atletas em {i(a['jogos'])} jogos que as duas versões têm na base (jogo que falta na base não conta contra "
              f"ninguém; {i(a['homonimos_fora'])} atletas com homônimo no pacote ficaram de fora, e {i(sum(a['so_uma_versao'].values()))} cujo nome só uma das "
              f"versões conhece: {i(a['so_uma_versao']['antes'])} só antes, {i(a['so_uma_versao']['depois'])} só depois).", "",
              f"| versão | uma vez, mesmos minutos (± {GAP}) | uma vez, outros minutos | não achada no nome dele | contada mais de uma vez |", "|---|---|---|---|---|"]
        L += [f"| {v} | " + " | ".join(of(a["versoes"][v][k], n) for k in ("uma_vez_certa", "uma_vez_outros_minutos", "nao_achada", "repetida")) + " |" for v in VERSIONS]
        L.append("")
        if a.get("repetidas"):
            L += ["Das contadas mais de uma vez, quantas linhas são do clube que o pacote dá ao atleta naquele jogo:", "",
                  "| versão | duas ou mais: contagem dobrada | só uma: a outra é de um homônimo de outro clube | nenhuma: clube não reconhecido pelo nome |", "|---|---|---|---|"]
            L += [f"| {v} | " + " | ".join(i(a["repetidas"][v][k]) for k in REPEATS) + " |" for v in VERSIONS] + [""]
    if t and not t["versoes"]:
        L += [f"Total do ano: sem conferência. O pacote acaba em {t['ultima_aparicao']} e o ano que o Scout mostra começa em {t['desde']} e vai até hoje: seriam "
              "períodos diferentes.", ""]
    elif t:
        L += [f"Minutos do ano no mercado do Scout ÷ os do Transfermarkt, {i(t['n'])} atletas com {MIN_MINUTES}+ minutos no pacote desde {t['desde']} (última "
              f"aparição do pacote: {t['ultima_aparicao']}):", "",
              "| versão | com número | até 10% de diferença | metade ou menos | uma vez e meia ou mais | mediana |", "|---|---|---|---|---|---|"]
        for v in VERSIONS:
            r = t["versoes"][v]
            med = "—" if r["mediana"] is None else f"{r['mediana']:g}".replace(".", ",")
            L.append(f"| {v} | {of(r['com_numero'], t['n'])} | " + " | ".join(of(r[k], r["com_numero"]) for k in ("perto", "metade_ou_menos", "uma_vez_e_meia_ou_mais"))
                     + f" | {med} |")
        L.append("")
    return "\n".join(L)
