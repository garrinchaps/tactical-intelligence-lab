"""
Rodada 28t (TIL-008) — validade das informações de lesão.

As lesões vêm do elenco guardado (FotMob até a API fechar em 12/2026; ESPN `--only espn_elencos`). O texto da FotMob
traz a VOLTA PREVISTA em inglês ("Mid December 2026", "Early January 2027", "Late February 2027"). Antes ninguém conferia
se essa previsão já tinha passado: num relatório de 18/12/2026 o jogador seguia "fora — Mid December 2026".

Regras (sem inventar status novo — só a fonte confirma volta ou lesão):
  * previsão de volta já vencida → **vencida**: sai da lista de desfalques ativos e vira "dúvida (previsão de volta
    vencida em …; sem nova confirmação da fonte)";
  * elenco conferido há mais de `STALE_DAYS` dias → **desatualizada**: continua como desfalque, com "não verificada
    desde DD/MM";
  * caso contrário → **ativa**.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime
from typing import Any, Optional, Tuple

import pandas as pd

STALE_DAYS = 14
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS.update({"janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
               "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12})
PART_DAY = {"early": 10, "início": 10, "inicio": 10, "mid": 15, "meados": 15, "late": 31, "fim": 31, "final": 31}


def _to_date(v: Any) -> Optional[date]:
    if v is None or (isinstance(v, float) and v != v):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        ts = pd.to_datetime(str(v)[:19], errors="coerce")
        return None if pd.isna(ts) else ts.date()
    except Exception:
        return None


def expected_return(text: Any) -> Optional[date]:
    """Último dia do período de volta prevista escrito no texto ("Mid December 2026" → 15/12/2026; "Early" → dia 10, "Late" → último dia); None sem data."""
    t = str(text or "").strip().lower()
    if not t:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.search(r"(?:(early|mid|late|início|inicio|meados|fim|final)\s+(?:de\s+)?)?([a-zçã]+)\.?\s+(?:de\s+)?(\d{4})", t)
    if not m or m.group(2) not in MONTHS:
        return None
    y, mo = int(m.group(3)), MONTHS[m.group(2)]
    last = calendar.monthrange(y, mo)[1]
    return date(y, mo, min(PART_DAY.get(m.group(1) or "", last), last))


def classify(text: Any, checked_at: Any = None, today: Optional[date] = None) -> Tuple[str, str]:
    """(estado, nota) — estado em {"", "ativa", "vencida", "desatualizada"}; "" = sem lesão informada."""
    t = str(text or "").strip()
    if not t:
        return "", ""
    today = today or date.today()
    ret = expected_return(t)
    seen = _to_date(checked_at)
    seen_txt = f"informação de {seen:%d/%m/%Y}" if seen else "data da informação desconhecida"
    if ret is not None and ret < today:
        return "vencida", (f"dúvida — previsão de volta ({t}) vencida em {ret:%d/%m/%Y}; {seen_txt}, sem nova "
                           "confirmação da fonte")
    if seen is not None and (today - seen).days > STALE_DAYS:
        return "desatualizada", f"{t} (não verificada desde {seen:%d/%m/%Y})"
    if seen is None:
        return "desatualizada", f"{t} ({seen_txt})"
    return "ativa", t


def annotate(r: pd.DataFrame, checked_col: Optional[str] = None, today: Optional[date] = None) -> pd.DataFrame:
    """Acrescenta `lesao_estado`/`lesao_nota`; tira de `lesao` (desfalques ATIVOS) só o que está vencido — o texto
    original fica em `lesao_fonte`."""
    if r is None or r.empty or "lesao" not in r:
        return r
    r = r.copy()
    checked = r[checked_col] if checked_col and checked_col in r else pd.Series([None] * len(r), index=r.index)
    res = [classify(t, c, today) for t, c in zip(r["lesao"].fillna("").astype(str), checked)]
    r["lesao_fonte"] = r["lesao"].fillna("").astype(str)
    r["lesao_estado"] = [e for e, _ in res]
    r["lesao_nota"] = [n for _, n in res]
    r["lesao"] = [("" if e == "vencida" else (n if e == "desatualizada" else t))
                  for (e, n), t in zip(res, r["lesao_fonte"])]
    return r
