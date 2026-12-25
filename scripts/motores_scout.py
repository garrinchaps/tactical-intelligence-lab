"""Rodada 34 · L5 (prova, sem mudar nada): os 4 caminhos de recomendação do Scout dão nomes contraditórios?

Para cada clube e posição roda, com os MESMOS dados (elenco, verba, mercado):
  A) Raio-X / etapas de conferência   — `opportunities.scan` via `Coordenador` (rodada 30/31)
  B) Top 5 sugeridos                   — `engine.recommend` (rodadas 21–27h)
  C) 🎯 Recrutamento                   — `recruitment.decide.evaluate` com o perfil da carência (rodada 29)
  D) Joias U23                         — a mesma regra da aba (rodada 11/27i), filtrada pela posição
e passa CADA nome de B, C e D pela régua do Raio-X (`opportunities.explain`, o "por que não?"). Contradição = um motor
sugere e o Raio-X diz que o nome não melhora o elenco ou não é viável.

Saída: resumo no GITHUB_STEP_SUMMARY (só contagens, posições e motivos agregados — nenhum nome, valor ou contrato) e
detalhe em `motores_scout.md` (artefato de 1 dia, nomes sem valores de mercado). Nada é gravado no banco.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, os.getcwd())
sys.path.insert(0, str(Path(__file__).resolve().parent))

CLUBS = ["Cruzeiro", "Palmeiras", "Corinthians", "Barcelona", "Fiorentina"]
ROLES = {"RB": "lateral-direito", "CB": "zagueiro", "CM": "meia central", "ST": "centroavante"}
TOP = 5


def _names(df: pd.DataFrame, col: str = "nome") -> list:
    if df is None or df.empty or col not in df:
        return []
    return [str(x) for x in df[col].tolist()]


def _joias(pool: pd.DataFrame, role: str, financial: dict, own: set) -> list:
    """Mesma regra da aba Joias U23 (scout.py, rodada 27i), sem a parte de tela, filtrada pela posição."""
    from src.data_lake.ids import team_core
    from src.scout import engine as E

    g = pool[pool["papel"] == role].copy()
    if g.empty:
        return []
    g = g[~g["clube"].astype(str).map(team_core).isin(own)]
    budget = float(financial.get("orcamento_proxy_eur") or 0) or None
    own_value = float(financial.get("valor_elenco_eur") or 0) or None
    fx = financial.get("faixa_proxy_eur") or [None, None]
    capacity = max([x for x in (financial.get("maior_taxa_5_anos_eur"), fx[1], (budget or 0) * 1.5) if x] or [8e6])
    cap = max(capacity * .75, 2e6)
    pot = pd.to_numeric(g.get("potencial"), errors="coerce") if "potencial" in g else pd.Series(float("nan"), g.index)
    ages = pd.to_numeric(g["idade"], errors="coerce").floordiv(1)
    mv = pd.to_numeric(g["valor_mercado_eur"], errors="coerce")
    nm = financial.get("nat_market") or {}
    affs = g["nacionalidade"].map(lambda n: (nm.get(E._first_nat(n)) or (50, ""))[0]) if "nacionalidade" in g \
        else pd.Series(50, index=g.index)
    cv = pd.to_numeric(g["clube_valor_total_eur"], errors="coerce") if "clube_valor_total_eur" in g \
        else pd.Series(float("nan"), g.index)
    ok = (ages.le(23) & pot.notna() & (mv.isna() | mv.le(cap)) & (affs >= 45)
          & (cv.isna() | (own_value is None) | (cv <= (own_value or 0) * 1.5)))
    g = g[ok].assign(_aff=affs[ok], _pot=pot[ok])
    g = g.assign(_rank=g["_pot"] * .6 + pd.to_numeric(g["qualidade"], errors="coerce").fillna(40) * .25 + g["_aff"] * .15)
    return _names(g.sort_values("_rank", ascending=False).head(TOP))


def _idx(frame: pd.DataFrame, u: pd.DataFrame) -> dict:
    """Nome → linha do mercado, só quando a linha confere (mesmo índice e mesmo nome)."""
    out = {}
    if frame is None or frame.empty or "nome" not in frame:
        return out
    for i, n in zip(frame.index, frame["nome"].astype(str)):
        if i in u.index and str(u.at[i, "nome"]) == n:
            out[n] = i
    return out


def main() -> int:
    logging.disable(logging.WARNING)
    from raio_x_clubes import _base                 # mesma preparação: base cheia + fotografia do Scout no lugar

    print(f"Base: {_base()}")
    from src.data_lake.ids import team_core
    from src.intelligence.agents import query as Q
    from src.intelligence.agents.provider import AppProvider
    from src.intelligence.agents.team import Coordenador
    from src.recruitment import core as C
    from src.recruitment import decide as Dc
    from src.recruitment import profile as PR
    from src.scout import engine as E

    prov = AppProvider()
    u = prov.universe()
    if u is None or u.empty:
        print("Mercado do Scout VAZIO — nada a comparar.")
        return 1
    clubs_known = prov.clubs()
    data = prov._data()
    summary = [f"### 4 motores do Scout lado a lado — mercado {len(u)} jogadores", "",
               "| Clube | Posição | A Raio-X | B Top 5 | C Recrut. | D Joias | A∩B | A∩C | B∩C | "
               "B/C/D barrados pelo Raio-X | s |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    detail, reasons = [], Counter()
    totals = Counter()
    prof_rows: list = []                                  # 2ª conferência do PR #52: o PERFIL de cada lista
    for club_q in CLUBS:
        club = Q.find_club(f"o {club_q} ", clubs_known)
        if not club:
            summary.append(f"| {club_q} | — | clube não achado no mercado | | | | | | | | |")
            continue
        roster, aliases, used = prov.roster(club)
        buyer = dict(prov.buyer(club, roster) or {})
        buyer.setdefault("club_aliases", aliases)
        info = E.market_club(data.get("clubs", pd.DataFrame()), club) or {}
        country, comp = str(info.get("pais") or ""), str(info.get("liga") or "")
        own = {team_core(a) for a in (aliases or [club])}
        pool = u[u["papel"].isin(E.ROLE_LABELS)] if "papel" in u else u
        nucleo = C.Nucleo(club, u, roster, aliases=aliases, buyer=buyer, notes=prov.notes(),
                          evaluations=prov.evaluations(), used_roles=used)
        detail.append(f"\n\n## {club} (pedido: {club_q}) — elenco {len(roster)} · liga {comp or 'n/d'}")
        for role, label in ROLES.items():
            t0 = time.time()
            idx: dict = {}
            res = Coordenador().run(f"Qual {label} o {club} deveria contratar?", prov)
            a = [str(c["nome"]) for c in res.get("recomendados") or []]
            a_club = {str(c["nome"]): str(c.get("clube") or "?") for c in res.get("recomendados") or []}
            try:
                rb = E.recommend(pool, [{"papel": role, "urgencia": 60, "motivo": "bateria r34"}], buyer, country, comp,
                                 roster=roster)
                if "papel_alvo" in rb:
                    rb = rb[rb["papel_alvo"] == role]
                b = _names(rb.head(TOP))
                idx.update(_idx(rb.head(TOP), u))
            except Exception as exc:                    # noqa: BLE001
                b = [f"(erro {type(exc).__name__})"]
            try:
                prof = PR.from_need({"papel": role, "motivo": "bateria r34"}, club, buyer.get("orcamento_proxy_eur"))
                # os MESMOS padrões do formulário da aba (recruitment_view): idade 16–34 quando a necessidade não diz
                prof.idade_min = prof.idade_min if prof.idade_min is not None else 16.0
                prof.idade_max = prof.idade_max if prof.idade_max is not None else 34.0
                rc = Dc.evaluate(u, prof, buyer=buyer, buyer_country=country, roster=roster, competition=comp,
                                 buyer_league=str(buyer.get("liga") or comp))
                c = _names(rc.get("ranking", pd.DataFrame()).head(TOP))
                idx.update(_idx(rc.get("ranking", pd.DataFrame()).head(TOP), u))
            except Exception as exc:                    # noqa: BLE001
                c = [f"(erro {type(exc).__name__})"]
            try:
                d = _joias(pool, role, buyer, own)
                idx.update({n: i for n, i in ((str(pool.at[i, "nome"]), i) for i in pool.index) if n in d})
            except Exception as exc:                    # noqa: BLE001
                d = [f"(erro {type(exc).__name__})"]
            bar = _bar(nucleo, role)
            for engine, names in (("A", a), ("B", b), ("C", c), ("D", d)):
                for n in names:
                    if n.startswith("(erro"):
                        continue
                    i = idx.get(n) if engine != "A" else _find(u, n, a_club.get(n))
                    prof_rows.append(_profile_row(u, i, engine, club_q, role, bar))
            group = next((g for g in res.get("grupos_alvo") or [] if g), None)
            barred = []
            for engine, names in (("B", b), ("C", c), ("D", d)):
                for n in names:
                    if n.startswith("(erro") or n in a or group is None:
                        continue
                    # rodada 34: o NÚCLEO canônico (mesma régua do Raio-X), com a linha exata do mercado
                    v = nucleo.verdict(n, role, row_index=idx.get(n))
                    e = {"status": v["status"], "texto": v.get("motivo") or ""}
                    if e.get("status") == "barrado":
                        first = (e.get("texto") or "").split("\n")[0]
                        key = _reason_key(first)
                        reasons[key] += 1
                        barred.append((engine, n, first))
                    totals[f"{engine}_{e.get('status')}"] += 1
            dt = time.time() - t0
            ia, ib, ic = set(a), set(b), set(c)
            summary.append(f"| {club_q} | {label} | {len(a)} | {len(b)} | {len(c)} | {len(d)} | {len(ia & ib)} | "
                           f"{len(ia & ic)} | {len(ib & ic)} | {len(barred)} | {dt:.1f} |")
            a_txt = ", ".join("%s (%s)" % (n, a_club.get(n)) for n in a) or "—"
            detail.append(f"\n### {label}\n- **A Raio-X:** {a_txt}\n- **B Top 5:** {', '.join(b) or '—'}"
                          f"\n- **C Recrutamento:** {', '.join(c) or '—'}\n- **D Joias:** {', '.join(d) or '—'}")
            for engine, n, why in barred:
                detail.append(f"  - {engine} sugere **{n}**, o Raio-X barra: {why[:220]}")
    summary += ["", "#### Por que o Raio-X barra nomes dos outros motores (agregado)", "",
                "| Motivo | vezes |", "|---|---|"] + [f"| {k} | {v} |" for k, v in reasons.most_common()]
    summary += ["", "#### Situação de cada nome de B/C/D na régua do Raio-X", "", "| motor_status | nomes |",
                "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(totals.items())]
    summary += profile_table(prof_rows)
    text = "\n".join(summary)
    print(text)
    Path("motores_scout.md").write_text("# 4 motores do Scout\n\n" + text + "".join(detail), encoding="utf-8")
    sp = os.environ.get("GITHUB_STEP_SUMMARY")
    if sp:
        with open(sp, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


def _bar(nucleo, role: str):
    """Régua da posição no raio-X: o titular MAIS FRACO que fica (2 vagas de zagueiro, etc.)."""
    from src.recruitment import core as C
    from src.recruitment import squad_intel as SI

    gk = C.group_key(role)
    g = nucleo.groups.get(gk) if gk else None
    if not g:
        return None
    stay = [p for p in g.get("jogadores") or [] if p.get("fica") and p.get("qualidade") is not None]
    n = SI.STARTERS.get(gk, 1)
    return min(p["qualidade"] for p in stay[:n]) if len(stay) >= 1 else None


def _find(u: pd.DataFrame, name: str, club: str):
    hit = u.index[(u["nome"].astype(str) == name) & (u["clube"].astype(str) == str(club))] if "clube" in u else []
    return hit[0] if len(hit) else None


def _num(u: pd.DataFrame, i, col: str):
    if i is None or col not in u:
        return None
    v = pd.to_numeric(pd.Series([u.at[i, col]]), errors="coerce").iloc[0]
    return None if pd.isna(v) else float(v)


def _profile_row(u: pd.DataFrame, i, engine: str, club: str, role: str, bar) -> dict:
    q = _num(u, i, "qualidade")
    return {"motor": engine, "clube": club, "posicao": role, "achado": i is not None, "idade": _num(u, i, "idade"),
            "qualidade": q, "potencial": _num(u, i, "potencial"), "valor": _num(u, i, "valor_mercado_eur"),
            "minutos": _num(u, i, "minutos_12m"), "folga": None if q is None or bar is None else q - bar,
            "posicao_exata": None if i is None or "papel" not in u else str(u.at[i, "papel"]) == role}


def profile_table(rows: list) -> list:
    """Que pergunta cada motor responde: idade, qualidade, potencial, preço, minutos, distância ao titular que fica e
    posição exata × vizinha das listas — medianas sobre todas as posições e clubes."""
    if not rows:
        return []
    P = pd.DataFrame(rows)
    names = {"A": "A Raio-X", "B": "B Top 5", "C": "C Recrutamento", "D": "D Joias U23"}
    out = ["", "#### Perfil das listas de cada motor (2ª conferência do PR #52)", "",
           "Medianas sobre os 5 clubes × 4 posições. Folga = qualidade − titular mais fraco que fica na posição.", "",
           "| motor | nomes | achados no mercado | idade | qualidade | potencial | valor (mi €) | minutos 12m | "
           "folga ao titular | % acima do titular | % posição exata |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    med = lambda s: "—" if s.dropna().empty else f"{s.dropna().median():.1f}"
    for m, g in P.groupby("motor"):
        f = g["folga"].dropna()
        ex = g["posicao_exata"].dropna()
        out.append(f"| {names.get(m, m)} | {len(g)} | {int(g['achado'].sum())} | {med(g['idade'])} | {med(g['qualidade'])} | "
                   f"{med(g['potencial'])} | {med(g['valor'] / 1e6)} | {med(g['minutos'])} | {med(g['folga'])} | "
                   f"{'—' if f.empty else f'{100 * (f >= 0).mean():.0f}%'} | "
                   f"{'—' if ex.empty else f'{100 * ex.astype(bool).mean():.0f}%'} |")
    return out


def _reason_key(text: str) -> str:
    """Agrupa o motivo do "por que não?" em poucas categorias (sem nome nem número)."""
    t = text.lower()
    for k, words in (("abaixo do titular/nível", ("abaixo", "nível", "titular", "não melhora", "pior")),
                     ("preço/verba", ("preço", "verba", "teto", "€")), ("idade", ("anos", "idade")),
                     ("rival/ídolo", ("rival", "ídolo")), ("posição", ("posição", "joga de")),
                     ("sem nota/amostra", ("sem nota", "amostra", "minutos")), ("mercado/fluxo", ("mercado", "fluxo")),
                     ("próprio clube", ("já é do", "próprio clube"))):
        if any(w in t for w in words):
            return k
    return "outro"


if __name__ == "__main__":
    raise SystemExit(main())
