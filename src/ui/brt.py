"""Rodada 28m (TIL-TIMEZONE-001): todo horário na tela em horário de Brasília. As fontes gravam em UTC
("2027-01-06 22:30" = 19:30 em Brasília). O Brasil não tem horário de verão desde 2019, então é UTC−3 fixo (sem
depender do pacote tzdata, que falta no Windows). Meia-noite UTC exata costuma ser "horário ainda não marcado" na fonte:
aparece como "horário não confirmado", nunca como 21:00."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

BRT = timezone(timedelta(hours=-3), "Brasília")


def parse_utc(ts: Any) -> Optional[datetime]:
    s = str(ts or "").strip().replace("Z", "+00:00")
    if not s or s.lower() in ("nan", "none", "nat"):
        return None
    for cut in (s, s[:25], s[:19], s[:16], s[:10]):
        try:
            d = datetime.fromisoformat(cut.replace(" ", "T") if "T" not in cut and len(cut) > 10 else cut)
        except ValueError:
            continue
        if len(cut) == 10:
            return d.replace(tzinfo=timezone.utc)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return None


def has_time(ts: Any) -> bool:
    s = str(ts or "")
    return len(s) > 10 and s[11:16] not in ("", "00:00")


def to_brt(ts: Any, with_date: bool = True, short: bool = False) -> str:
    """'2027-01-06 22:30' (UTC) → '06/01/2027 19:30 (Brasília)'. Sem hora conhecida → 'horário não confirmado'."""
    d = parse_utc(ts)
    if d is None:
        return str(ts or "")
    if not has_time(ts):
        day = d.strftime("%d/%m" if short else "%d/%m/%Y")
        return f"{day} (horário não confirmado)" if with_date else "horário não confirmado"
    b = d.astimezone(BRT)
    if not with_date:
        return b.strftime("%H:%M")
    return b.strftime("%d/%m %H:%M" if short else "%d/%m/%Y %H:%M") + ("" if short else " (Brasília)")


def brt_date(ts: Any) -> str:
    """Data (aaaa-mm-dd) do jogo em Brasília — um jogo às 01:00 UTC é do dia anterior aqui."""
    d = parse_utc(ts)
    if d is None:
        return str(ts or "")[:10]
    return (d.astimezone(BRT) if has_time(ts) else d).strftime("%Y-%m-%d")
