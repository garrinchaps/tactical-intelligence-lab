"""Rodada 34 — a ligação entre o cadastro (Transfermarkt) e as pessoas dos jogos está certa? E em quantas não dá para saber?

`engine.match_market_to_history` usa a data de nascimento para recusar homônimos, então conferir as ligações dela pela própria data não prova nada.
Aqui a data é ESCONDIDA dos jogos, a ligação é refeita só com nome, clube, país e posição, e a data confere depois. Sai a taxa de erro de cada tipo
de evidência (nome principal, outra grafia ou parte do nome × clube de hoje, anterior ou outro): é o risco de quem não tem data dos dois lados.

Só a data do elenco da FotMob confere: a da ESPN se repete entre homônimos. Datas a até 3 dias = a mesma pessoa; mais de 13 meses = outra; entre
as duas, em dúvida. O que sai em `to_md` são contagens; `wrong` traz nomes (só no artefato de 1 dia), sem as datas."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple

import numpy as np
import pandas as pd

from src.data_lake.ids import player_core, team_core
from src.scout import engine as E

MAIN, ALSO, PART = "nome principal", "outra grafia publicada", "parte do nome"
NOW, BEFORE, OTHER, NOCLUB = "clube de hoje", "clube anterior", "outro clube", "cadastro sem clube"
SAME_DAYS, OTHER_DAYS = 3, 400


def capture(call: Callable[[], Any]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Roda `call` (a montagem do mercado) e devolve o cadastro e os jogos exatamente como chegaram à ligação."""
    real, got = E.match_market_to_history, []

    def spy(p, hist):
        got.append((p.copy(), hist.copy()))
        return real(p, hist)

    E.match_market_to_history = spy
    try:
        call()
    finally:
        E.match_market_to_history = real
    if not got:
        raise RuntimeError("a montagem não passou pela ligação do cadastro com os jogos")
    return got[0]


def _links(p: pd.DataFrame, hist: pd.DataFrame, truth: pd.DataFrame) -> pd.DataFrame:
    """Cada ligação feita com `hist`, a evidência que a sustenta e a distância entre as datas de `truth`."""
    got = E.match_market_to_history(p, hist).dropna()
    people = {r["core"]: r for r in truth.to_dict("records")}
    born = pd.to_datetime(p["nascimento"], errors="coerce") if "nascimento" in p else pd.Series(pd.NaT, index=p.index)
    rows = []
    for i, key in got.items():
        r, core = people[key], str(p.at[i, "_core"])
        main = player_core(str(r.get("core_nome") or key))
        also = set(E._safe_str(r.get("grafias")).split("|"))
        club = team_core(E._safe_str(p.at[i, "clube"])) if E._safe_str(p.at[i, "clube"]) else ""
        like = lambda past: any(E._club_like(club, x) for x in E._clubs_of(r, past=past))
        other = pd.to_datetime(r.get("nascimento_fm"), errors="coerce")
        if E._safe_str(r.get("nascimento_fm_fonte")) == "ESPN":
            other = pd.NaT
        gap = abs((born[i] - other).days) if pd.notna(born[i]) and pd.notna(other) else np.nan
        rows.append((MAIN if core == main else ALSO if core in also else PART,
                     NOCLUB if not club else NOW if like(False) else BEFORE if like(True) else OTHER, gap, str(p.at[i, "nome"]),
                     str(r.get("nome_observado") or r.get("core_nome")), str(p.at[i, "clube"]), str(r.get("ultimo_time"))))
    return pd.DataFrame(rows, columns=["nome", "clube", "dias", "cadastro", "jogos", "clube_cadastro", "clube_jogos"])


def _table(d: pd.DataFrame) -> pd.DataFrame:
    gap = d["dias"]
    g = d.assign(ligacoes=1, conferidas=gap.notna().astype(int), certas=(gap <= SAME_DAYS).astype(int), erradas=(gap > OTHER_DAYS).astype(int),
                 duvida=((gap > SAME_DAYS) & (gap <= OTHER_DAYS)).astype(int), confirmadas=(gap <= SAME_DAYS).astype(int))
    return g.groupby(["nome", "clube"], as_index=False)[["ligacoes", "conferidas", "certas", "erradas", "duvida", "confirmadas"]].sum()


def audit(p: pd.DataFrame, hist: pd.DataFrame) -> Dict[str, Any]:
    """`p` e `hist` como a ligação os recebe (`capture`)."""
    hidden = hist.copy()
    hidden["nascimento_fm"] = None
    used, blind = _links(p, hist, hist), _links(p, hidden, hist)
    real = E.match_market_to_history(p, hist)
    free = ~hist["core"].isin(set(real.dropna()))
    minutes = pd.to_numeric(hist["minutos_12m"], errors="coerce") if "minutos_12m" in hist else pd.Series(np.nan, index=hist.index)
    plays = minutes >= 900
    return {"cadastro": len(p), "jogos": len(hist), "ligadas": int(real.notna().sum()), "sem_ligacao": int(real.isna().sum()),
            "jogos_sem_cadastro": int(free.sum()), "com_900": int(plays.sum()), "com_900_sem_cadastro": int((plays & free).sum()),
            "uso": _table(used), "cegas": _table(blind), "erradas": blind[blind["dias"] > OTHER_DAYS]}


def wrong(r: Dict[str, Any], n: int = 200) -> List[str]:
    """As ligações às cegas que a data desmente (com nomes: só no artefato). No uso normal a data já as recusa."""
    return [f"- {x.nome} × {x.clube}: cadastro {x.cadastro} ({x.clube_cadastro}) · jogos {x.jogos} ({x.clube_jogos})"
            for x in r["erradas"].sort_values(["nome", "clube", "cadastro"]).head(n).itertuples()]


_i = lambda v: f"{int(v):,}".replace(",", ".")
_of = lambda a, b: f"{_i(a)} de {_i(b)}" + (f" ({100 * a / b:.1f}%)".replace(".", ",") if b else "")


def to_md(r: Dict[str, Any]) -> str:
    u, c = r["uso"], r["cegas"]
    total = lambda t, k: int(t[k].sum()) if len(t) else 0
    L = [f"Cadastro: {_i(r['cadastro'])} atletas; jogos: {_i(r['jogos'])} pessoas. Ligados: {_i(r['ligadas'])}. No uso normal, a data de nascimento dos "
         f"dois lados confirma {_of(total(u, 'confirmadas'), r['ligadas'])}; nos outros falta a data de um dos lados ou ela difere em menos de 13 meses.",
         f"Pessoas dos jogos sem cadastro: {_of(r['jogos_sem_cadastro'], r['jogos'])}; entre as que têm 900+ minutos no ano, "
         f"{_of(r['com_900_sem_cadastro'], r['com_900'])}.", "",
         "Ligação às cegas (data de nascimento escondida e usada só para conferir): erradas "
         f"{_of(total(c, 'erradas'), total(c, 'conferidas'))} das que dá para conferir.", "",
         "| evidência: nome | clube | ligações no uso normal | às cegas | dá para conferir | certas | em dúvida | erradas |", "|---|---|---|---|---|---|---|---|"]
    use = u.set_index(["nome", "clube"])["ligacoes"].to_dict()
    for x in c.sort_values("ligacoes", ascending=False, kind="stable").itertuples():
        L.append(f"| {x.nome} | {x.clube} | {_i(use.get((x.nome, x.clube), 0))} | {_i(x.ligacoes)} | {_i(x.conferidas)} | {_i(x.certas)} | {_i(x.duvida)} | "
                 f"{_of(x.erradas, x.conferidas)} |")
    return "\n".join(L)
