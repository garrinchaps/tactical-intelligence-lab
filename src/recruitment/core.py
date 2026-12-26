"""Rodada 34 — NÚCLEO CANÔNICO de recomendação do Scout (EXPERIMENTAL, desligado por padrão).

Problema provado na base real (bateria `scripts/motores_scout.py`, 5 clubes × 4 posições): o Scout tem quatro motores
que não conversam — Raio-X (`opportunities.scan`), Top 5 (`engine.recommend`), Recrutamento (`decide.evaluate`) e
Joias U23 (regra própria da aba). A régua do Raio-X barra ~70% dos nomes que as outras três abas sugerem, quase
sempre por "abaixo do titular" ou idade. Ou seja: a mesma tela dá conselhos que se contradizem.

Este módulo é UMA régua para todas as abas: o elenco do clube (raio-X), a verba e as notas de mercado entram uma vez e
qualquer nome — venha de que aba vier — recebe o mesmo veredito (`entra` numa faixa, ou `barrado` com a 1ª regra que
o barra). As abas continuam ordenando do jeito delas; o núcleo só diz se o nome passa na régua do elenco.

Nada muda na tela sem `TIL_SCOUT_NUCLEO=1` (decisão do dono depois da revisão). Nenhuma nota é recalculada."""

from __future__ import annotations

import os
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

from src.recruitment import market_intel as MI
from src.recruitment import opportunities as OP
from src.recruitment import squad_intel as SI
from src.scout import ownership as OWN

ON = ("1", "true", "sim", "yes", "on")


def enabled() -> bool:
    """Ligado só com TIL_SCOUT_NUCLEO=1 (falha fechada: qualquer outra coisa = desligado)."""
    return str(os.environ.get("TIL_SCOUT_NUCLEO", "")).strip().lower() in ON


def group_key(role: Optional[str]) -> Optional[str]:
    """Posição do Scout (RWB, LM, ST…) → grupo do raio-X (RB, LW, ST…)."""
    if not role:
        return None
    for g in SI.GROUPS:
        if role == g[0] or role in g[2]:
            return g[0]
    return None


class Nucleo:
    """Contexto do clube montado UMA vez; `verdict` aplica a régua a qualquer linha do mercado."""

    def __init__(self, club: str, universe: pd.DataFrame, roster: pd.DataFrame, aliases: Optional[List[str]] = None,
                 buyer: Optional[Dict[str, Any]] = None, notes: Optional[List[Dict]] = None, evaluations=None,
                 used_roles: Optional[set] = None, xray: Optional[Dict[str, Any]] = None):
        from src.scout import roles as _R

        self.club = club
        self.universe = universe if universe is not None else pd.DataFrame()
        self.aliases = list(aliases or [club])
        self.notes = list(notes or [])
        self.finance = MI.club_finance(club, buyer or {}, self.notes)
        self.nossos = lambda d: d[~OWN.mine(d, self.aliases, roster)]
        self.x = xray if xray is not None else SI.xray(roster, self.universe, self.notes, evaluations, club=club,
                                                       club_aliases=self.aliases, used_roles=used_roles)
        self.groups = {g["chave"]: g for g in self.x.get("grupos", [])}
        self.refs = _R.reference(self.universe) if not self.universe.empty else {}
        self._memo: Dict[Any, Dict[str, Any]] = {}

    def verdict(self, name: str, role: Optional[str] = None, row_index: Any = None) -> Dict[str, Any]:
        """{status, regra, faixa, motivo} — a mesma resposta do "por que não o X?" do Chat."""
        key = (row_index, str(name), role)
        if key in self._memo:
            return self._memo[key]
        gk = group_key(role) or (group_key(self.universe.at[row_index, "papel"]) if row_index is not None
                                 and row_index in self.universe.index and "papel" in self.universe else None)
        g = self.groups.get(gk) if gk else None
        if g is None:
            out = {"status": "sem_grupo", "regra": None, "faixa": None,
                   "motivo": "posição fora do raio-X deste elenco (o clube não usa ou não há elenco identificado)"}
        else:
            e = OP.explain(self.universe, name, g, self.club, self.finance, self.notes, club_aliases=self.aliases,
                           refs=self.refs, row_index=row_index, nossos=self.nossos)
            first = str(e.get("texto") or "").split("\n")[0]
            out = {"status": e.get("status"), "regra": e.get("regra"),
                   "faixa": OP.band_label(e["candidato"]) if e.get("candidato") else None,
                   "situacao": g.get("situacao"), "motivo": first.split(": ", 1)[-1] if ":" in first else first}
        self._memo[key] = out
        return out

    def annotate(self, rows: pd.DataFrame, role_col: str = "papel") -> pd.DataFrame:
        """Acrescenta `nucleo_status`, `nucleo_faixa`, `nucleo_motivo` sem mudar ordem nem linhas."""
        if rows is None or rows.empty:
            return rows
        st, fx, mo = [], [], []
        for idx, r in rows.iterrows():
            ri = idx if idx in self.universe.index and str(self.universe.at[idx, "nome"]) == str(r.get("nome")) else None
            v = self.verdict(str(r.get("nome")), r.get(role_col) or r.get("papel"), row_index=ri)
            st.append(v["status"])
            fx.append(v.get("faixa"))
            mo.append(v.get("motivo"))
        return rows.assign(nucleo_status=st, nucleo_faixa=fx, nucleo_motivo=mo)


def badge(v: Dict[str, Any]) -> str:
    """Selo curto para cartões e tabelas."""
    s = v.get("status")
    if s == "entra":
        return f"✅ passa na régua do elenco ({v.get('faixa')})"
    if s == "barrado":
        return f"⚠️ a régua do elenco barra: {v.get('motivo')}"
    if s == "sem_grupo":
        return "— sem raio-X para esta posição"
    return f"— {v.get('motivo') or s}"


def agreement(engines: Dict[str, Iterable[str]], verdicts: Dict[str, Dict[str, str]]) -> Dict[str, Any]:
    """Resumo de coerência: quantos nomes de cada motor passam na régua comum (para a bateria e os testes)."""
    out = {}
    for eng, names in engines.items():
        names = list(names)
        vs = [verdicts.get(eng, {}).get(n) for n in names]
        out[eng] = {"nomes": len(names), "entra": sum(1 for v in vs if v == "entra"),
                    "barrado": sum(1 for v in vs if v == "barrado"),
                    "outros": sum(1 for v in vs if v not in ("entra", "barrado"))}
    return out
