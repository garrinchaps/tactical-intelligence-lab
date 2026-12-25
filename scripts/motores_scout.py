"""Rodada 34 (3ª conferência do PR #52) — os 4 motores do Scout lado a lado na base REAL (`site-diagnostico.yml`,
`motores=sim`), medidos por `src/validation/engine_compare.py`. Nada é gravado no banco e nenhum motor muda.

Cada busca (clube × posição) é montada pelas MESMAS funções da aba do Scout (elenco, comprador, quem é nosso, filtros de
fábrica). Mede três coisas:
  1. na tela — quem cada motor mostra e, para cada ausência, a etapa e a causa registradas pelo próprio motor;
  2. na arena justa — os mesmos jogadores e os limites mais apertados para todos: o que sobra é critério;
  3. quanto a bateria ANTIGA errava (execuções 51701855403 e 51703311537): mesmos motores com o comprador incompleto.

O que sai no resumo e no registro PÚBLICOS: contagens, medianas com denominador, causas, tempo, memória. Os nomes (sem
valor de mercado, taxa ou contrato) vão só para `motores_scout.md`, artefato de 1 dia.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
import traceback
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, os.getcwd())
sys.path.insert(0, str(Path(__file__).resolve().parent))


def _env(name: str, default: str) -> list:
    return [x.strip() for x in (os.environ.get(name) or default).split(",") if x.strip()]


# os 5 primeiros clubes e as 4 primeiras posições são os das execuções anteriores; o resto amplia a amostra
CLUBS = _env("TIL_MOTORES_CLUBES", "Cruzeiro,Palmeiras,Corinthians,Barcelona,Fiorentina,Flamengo,Vila Nova,Getafe")
ROLES = _env("TIL_MOTORES_POSICOES", "RB,CB,CM,ST,GK,LB,DM,RW")


def club_context(prov, name: str, u: pd.DataFrame, refs: dict) -> dict:
    """Tudo do clube, pelas funções da aba: elenco, diagnóstico, comprador completo, raio-X e finanças."""
    from src.intelligence.agents import query as Q
    from src.recruitment import market_intel as MI
    from src.recruitment import squad_intel as SI
    from src.scout import engine as E
    from src.squad import data as D
    from src.ui.context import get_service
    from src.ui.pages import scout as SP

    club = Q.find_club(f"o {name} ", prov.clubs())
    if not club:
        raise LookupError("clube fora do mercado do Scout")
    db, version = get_service().db, _version()
    roster, aliases, used = prov.roster(club)
    info = E.market_club(prov._data().get("clubs", pd.DataFrame()), club) or {}
    transfers = D.table("tm_transferencias", None, "para_clube_id", [info["transfermarkt_id"]]) \
        if info.get("transfermarkt_id") is not None else pd.DataFrame()
    records = roster.replace({np.nan: None}).to_dict("records") if not roster.empty else []
    diagnosis = SP._diagnosis(club, version, records)
    season = date.today().year + 1                        # a aba abre na próxima temporada
    buyer = SP.buyer_context(club, aliases, info, roster, transfers, u, version, diagnosis.get("estilo"), db, season)
    partial = dict(prov.buyer(club, roster) or {})
    xray = SI.xray(roster, u, prov.notes(), prov.evaluations(), club=club, club_aliases=aliases, used_roles=used)
    return {"clube": club, "elenco": roster, "aliases": aliases, "pais": str(info.get("pais") or ""),
            "liga": str(info.get("liga") or ""), "comprador": buyer, "parcial": {**partial, "club_aliases": aliases},
            "grupos": {g["chave"]: g for g in xray["grupos"]}, "referencia": xray.get("referencia"),
            "financas": MI.club_finance(club, partial, prov.notes()), "notas": prov.notes(), "temporada": season,
            "refs": refs, "versao": version, "urgencias": {n.get("papel"): SP._urg(n.get("urgencia"), 40)
                                                          for n in diagnosis.get("necessidades") or []}}


def _version() -> str:
    from src.scout import snapshot as S

    return S.version()


def cell_for(ctx: dict, role: str):
    """A busca do clube por esta posição, como a aba a faria."""
    from src.recruitment import core as C
    from src.recruitment import squad_intel as SI
    from src.scout import engine as E
    from src.ui.pages import scout as SP
    from src.validation import engine_compare as EC

    key = C.group_key(role)
    group = ctx["grupos"].get(key) or SI.classify(key, SI.GROUP_LABEL.get(key, key), [], [], ctx.get("referencia"),
                                                  next((g[4] for g in SI.GROUPS if g[0] == key), []))
    age, q, fee = (E.TOP3_DEFAULTS[k] for k in ("age", "q", "fee"))
    rules = (("idade", {"age": age, "stars": True}), ("nota_minima", {"q": q, "stars": True}),
             ("preco", {"fee": fee, "stars": True}), ("patamar", {"stars": False}))
    return EC.Cell(
        ctx["clube"], role, ctx["elenco"], ctx["comprador"], group, ctx["financas"], ctx["aliases"], ctx["pais"],
        ctx["liga"], ctx["notas"], ctx["temporada"], ctx["urgencias"].get(role, 40), ctx["refs"],
        nossos=lambda d: SP._not_ours(d, ctx["clube"], ctx["versao"], ctx["elenco"]),
        filtros_b=[(s, lambda d, f=f: SP._apply_ai_filters(d, f)) for s, f in rules])


def old_cell(cell, ctx: dict):
    """A mesma busca como a bateria antiga a montava: comprador sem estilo, nacionalidades nem nome, e sem as regras da aba."""
    return replace(cell, comprador=ctx["parcial"], nossos=lambda d: d, filtros_b=(), temporada=None, urgencia=60)


def detail(rep: dict, u: pd.DataFrame) -> list:
    """Nomes de uma busca (artefato de 1 dia): quem cada motor mostra e por que falta nos outros. Sem valor nem contrato."""
    from src.validation import engine_compare as EC

    tag = lambda i: f"{u.at[i, 'nome']} ({u.at[i, 'clube']}, {u.at[i, 'papel']})"
    L = [f"\n### {rep['clube']} · {rep['papel']}"]
    for m, run in rep["tela"].items():
        L.append(f"- **{EC.NAMES[m]}:** " + (f"erro {run.erro}" if run.erro else ", ".join(tag(i) for i in run.lista) or "—"))
    for r in rep["ausencias"]:
        place = f", {r['posto']}º de {r['de']}" if r["posto"] else ""
        L.append(f"  - {tag(r['linha'])}: em {r['mostra']}, não em {r['nao_mostra']} — {r['causa']}: "
                 f"{EC.STAGES.get(r['etapa'], ('', r['etapa']))[1]}{place}")
    for label, a in rep["arena"].items():
        if a.get("motores"):
            L.append(f"- Arena {label}: {a['n']} jogadores")
            L += [f"  - {EC.NAMES[m]}: " + (", ".join(tag(i) for i in r.lista) or "—") for m, r in a["motores"].items()]
    return L


def changed(new: dict, old: dict, who: pd.Series) -> dict:
    """motor → [nomes da tela que a bateria antiga não mostrava, nomes da tela]."""
    out = {}
    for m, o in old.items():
        if o.erro is None and new[m].erro is None:
            before = {who[i] for i in o.lista}
            out[m] = [sum(who[i] not in before for i in new[m].lista), len(new[m].lista)]
    return out


def shown(rep: dict, u: pd.DataFrame) -> dict:
    """motor → quem ele mostra na tela, com o que identifica a pessoa em outra fotografia do mercado."""
    val = lambda i, c: (u.at[i, c] if c in u and pd.notna(u.at[i, c]) else None)
    ident = lambda v: int(float(v)) if v not in (None, "") else None
    who = lambda i: {"tm": ident(val(i, "transfermarkt_id")), "fm": ident(val(i, "fotmob_id")), "nome": val(i, "nome"), "clube": val(i, "clube"),
                     "papel": val(i, "papel")}
    return {m: [who(i) for i in run.lista] for m, run in rep["tela"].items() if run.erro is None}


def measure(info: dict) -> dict:
    """A bateria na base já presa (`_base_real.prepare`) e na fotografia do Scout da pasta atual. {} = mercado vazio."""
    import _base_real as BR

    from src.intelligence.agents.provider import AppProvider
    from src.recruitment import core as C
    from src.scout import roles as R
    from src.validation import engine_compare as EC

    if C.enabled():
        raise SystemExit("TIL_SCOUT_NUCLEO está ligado: esta medição é dos 4 motores como estão no app. Cancelada.")
    t0 = time.time()
    prov = AppProvider()
    u = prov.universe()
    if u is None or u.empty:
        print("::error::mercado do Scout vazio: nada a comparar")
        return {}
    refs, who = R.reference(u), EC.people(u)
    reports, moved, failed, names, lists = [], {}, [], [], {}
    for club in CLUBS:
        try:
            ctx = club_context(prov, club, u, refs)
        except Exception as exc:                          # noqa: BLE001 — um clube que falha não some: aparece no resumo
            failed.append(f"{club}: {type(exc).__name__}")
            print(f"  {club}: {type(exc).__name__} em {traceback.extract_tb(exc.__traceback__)[-1].name}")
            continue
        for role in ROLES:
            t = time.time()
            cell = cell_for(ctx, role)
            rep = EC.cell_report(u, cell, who)
            reports.append(rep)
            EC.add(moved, changed(rep["tela"], EC.run_all(u, old_cell(cell, ctx), "BCD"), who))
            names += detail(rep, u)
            lists[f"{club}|{role}"] = shown(rep, u)
            print(f"  [{time.time() - t0:5.0f} s] {club} {role}: " + " ".join(
                f"{m}={'erro ' + r.erro if r.erro else len(r.lista)}" for m, r in rep["tela"].items())
                + " · arena " + "/".join(str(a["n"]) for a in rep["arena"].values()) + f" · {time.time() - t:.1f} s", flush=True)
    s = EC.summarize(reports, u, who)
    head = ["### Os 4 motores do Scout lado a lado", "", BR.banner(info), "",
            f"Mercado do Scout: {len(u)} linhas, {who.nunique()} pessoas. {len(reports)} buscas: {len(CLUBS) - len(failed)} "
            f"de {len(CLUBS)} clubes × {len(ROLES)} posições. Clubes que falharam: {'; '.join(failed) or 'nenhum'}. "
            f"{time.time() - t0:.0f} s, pico de memória {_peak_mb():.0f} MB. Núcleo experimental desligado.", ""]
    tail = ["", "#### Quanto a bateria antiga (comprador incompleto, sem as regras da aba) mudava as listas", "",
            "| motor | nomes da tela que ela não mostrava |", "|---|---|",
            *(f"| {EC.NAMES[m]} | {EC._of(v)} |" for m, v in moved.items()),
            "", "O Raio-X só lê a parte financeira do comprador, que era a mesma: as listas dele não mudam."]
    text = "\n".join(head) + "\n" + EC.to_md(s) + "\n".join(tail)
    return {"texto": text, "numeros": {**s, "bateria_antiga": moved, "clubes_que_falharam": failed}, "nomes": names, "listas": lists}


def main() -> int:
    logging.disable(logging.WARNING)
    import _base_real as BR

    info = BR.prepare(os.environ.get("TIL_MOTORES_BASE") or "cheia")
    BR.check_app_base(info)
    print(BR.banner(info))
    r = measure(info)
    if not r:
        return 1
    print(r["texto"])
    print("::group::números agregados (JSON, sem nomes)")
    print(json.dumps(r["numeros"], ensure_ascii=False, default=float))
    print("::endgroup::")
    BR.write_summary(r["texto"])
    Path("motores_scout.md").write_text(r["texto"] + "\n\n## Nomes de cada busca\n" + "\n".join(r["nomes"]), encoding="utf-8")
    return 0 if r["listas"] else 1


def _peak_mb() -> float:
    try:
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    except Exception:                                    # noqa: BLE001 — Windows não tem
        return float("nan")


if __name__ == "__main__":
    raise SystemExit(main())
