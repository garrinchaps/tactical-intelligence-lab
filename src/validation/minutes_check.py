"""Rodada 34 — os minutos do app conferidos com uma terceira fonte: as aparições do Transfermarkt (`tm_aparicoes`), que as notas não usam.

`ratings_compare` mostra QUANTO as notas mudam com as correções da rodada; aqui se mede qual das duas versões ACERTA os minutos, a base de
tudo: a nota pondera por eles, os números por 90 dividem por eles e os motores os usam como filtro.

O pacote cobre ligas europeias, copas e torneios continentais; o resto da base (Brasil, Argentina, segundas divisões…) não é conferido.
Só agregados saem daqui."""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

VERSIONS = ("antes", "depois")
FOUND = 8                 # atletas do jogo achados nas DUAS versões para dizer que a base tem o jogo
GAP = 5                   # minutos de tolerância (acréscimos, minuto da troca)
NEAR = .1                 # total do ano "perto": até 10% de diferença
MIN_MINUTES = 900         # total do ano: só quem jogou isso no pacote


def _tm(tm: Optional[pd.DataFrame]) -> pd.DataFrame:
    if tm is None or tm.empty or not {"transfermarkt_id", "nome", "data", "minutos", "jogo_id"} <= set(tm.columns):
        return pd.DataFrame()
    x = tm.assign(minutos=pd.to_numeric(tm["minutos"], errors="coerce"), data=tm["data"].astype(str).str[:10])
    return x[x["minutos"] > 0]


def appearances(ours: Dict[str, pd.DataFrame], tm: Optional[pd.DataFrame]) -> Optional[Dict[str, Any]]:
    """Cada aparição do pacote procurada em cada versão pelo nome e pela data (± 1 dia de fuso). `ours[versão]`: core, day, minutes.
    Um jogo só entra se as duas versões acham `FOUND` atletas dele (a base tem o jogo). Ficam de fora o nome de dois atletas no pacote e o que
    só uma das versões conhece."""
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
    x = x[~twice & known["antes"] & known["depois"]].groupby(["jogo_id", "core", "data"], as_index=False)["minutos"].sum().reset_index(names="i")
    days = pd.concat([x.assign(day=(pd.to_datetime(x["data"]) + pd.Timedelta(days=k)).dt.strftime("%Y-%m-%d")) for k in (-1, 0, 1)])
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
    return out


def totals(markets: Dict[str, pd.DataFrame], tm: Optional[pd.DataFrame], today: str) -> Optional[Dict[str, Any]]:
    """Os minutos do último ano que o Scout mostra (`minutos_12m`) ÷ os do pacote, na mesma pessoa pelo id do Transfermarkt. O app também
    conta competições que o pacote não tem (seleção, copas menores): passar um pouco de 1 é esperado; dobro e metade, não."""
    x = _tm(tm)
    if x.empty:
        return None
    since = str((pd.Timestamp(today) - pd.Timedelta(days=365)).date())
    ids = lambda s: s.astype(str).str.replace(r"\.0$", "", regex=True)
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
    if t:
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
