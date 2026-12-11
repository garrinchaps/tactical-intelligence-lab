"""Rodada 28m (TIL-COMP-002/004): a MESMA competição vem com nomes e temporadas escritos de jeitos diferentes pelas
fontes ("Champions League" × "UEFA Champions League" × "uefa.champions"; "2026/2027" × "2026-27"). A tela da competição e
a busca agrupam pela chave canônica; o nome mostrado é o mais frequente. Nada é renomeado na base."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Iterable, List

ALIASES = {   # chave dobrada (sem acento, minúscula, sem temporada) → chave canônica
    "uefa champions league": "champions league", "champions league": "champions league",
    "uefa champions": "champions league", "liga dos campeoes": "champions league", "liga de campeones": "champions league",
    "uefa europa league": "europa league", "europa league": "europa league", "uefa europa": "europa league",
    "uefa europa conference league": "conference league", "uefa conference league": "conference league",
    "conference league": "conference league",
    "campeonato brasileiro serie a": "brasileirao serie a", "brasileirao serie a": "brasileirao serie a",
    "brasileirao": "brasileirao serie a", "serie a brasil": "brasileirao serie a", "bra 1": "brasileirao serie a",
    "brazilian serie a": "brasileirao serie a", "brasileiro serie a": "brasileirao serie a",
    "campeonato brasileiro serie b": "brasileirao serie b", "brasileirao serie b": "brasileirao serie b",
    "bra 2": "brasileirao serie b", "brazilian serie b": "brasileirao serie b",
    "copa do brasil": "copa do brasil", "bra copa do brazil": "copa do brasil", "brazilian cup": "copa do brasil",
    "conmebol libertadores": "libertadores", "copa libertadores": "libertadores", "libertadores": "libertadores",
    "conmebol sudamericana": "sul americana", "copa sudamericana": "sul americana", "sul americana": "sul americana",
    "fifa club world cup": "mundial de clubes", "club world cup": "mundial de clubes", "mundial de clubes": "mundial de clubes",
    "premier league": "premier league", "english premier league": "premier league", "eng 1": "premier league",
    "la liga": "laliga", "laliga": "laliga", "primera division": "laliga", "esp 1": "laliga",
    "copa del rey": "copa del rey", "spanish copa del rey": "copa del rey", "esp copa del rey": "copa del rey",
    "supercopa de espana": "supercopa de espana", "spanish supercopa": "supercopa de espana",
    "brazil serie a": "brasileirao serie a", "brazilian serie a betano": "brasileirao serie a",
    "brazil serie b": "brasileirao serie b", "brasileiro serie b": "brasileirao serie b",
    "campeonato mineiro": "campeonato mineiro", "mineiro": "campeonato mineiro", "bra camp mineiro": "campeonato mineiro",
    "brazil campeonato mineiro": "campeonato mineiro", "mineiro modulo i": "campeonato mineiro",
    "paulista serie a1": "campeonato paulista", "campeonato paulista": "campeonato paulista",
    "brazil campeonato paulista": "campeonato paulista", "carioca": "campeonato carioca",
    "campeonato carioca": "campeonato carioca", "brazil campeonato carioca": "campeonato carioca",
    "gaucho": "campeonato gaucho", "campeonato gaucho": "campeonato gaucho",
    "fifa club world cup": "mundial de clubes", "fifa world cup club": "mundial de clubes",
    "intercontinental cup": "copa intercontinental", "fifa intercontinental cup": "copa intercontinental",
}
_SEASON_RX = re.compile(r"\s*\b(19|20)\d{2}(\s*[/-]\s*(19|20)?\d{2})?\b\s*")


def _fold(s: Any) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def comp_key(name: Any) -> str:
    """Chave canônica da competição (sem temporada no nome, sem 'UEFA', sem pontuação)."""
    k = _fold(_SEASON_RX.sub(" ", str(name or "")))
    return ALIASES.get(k, k)


def season_key(season: Any) -> str:
    """'2026/2027', '2026-27', '2026/27' → '2026/27'; um ano só fica como está."""
    s = str(season or "").strip()
    m = re.match(r"^\s*((?:19|20)\d{2})\s*[/-]\s*((?:19|20)?\d{2})\s*$", s)
    if m:
        return f"{m.group(1)}/{m.group(2)[-2:]}"
    return s


def same_competition(names: Iterable[Any], name: Any) -> List[str]:
    """Todos os nomes da lista que são a mesma competição que `name`."""
    k = comp_key(name)
    return sorted({str(n) for n in names if isinstance(n, str) and comp_key(n) == k})


def display_names(counts: Dict[str, int]) -> Dict[str, str]:
    """chave → nome mais usado (para mostrar)."""
    best: Dict[str, tuple] = {}
    for n, c in counts.items():
        k = comp_key(n)
        if k not in best or c > best[k][1]:
            best[k] = (n, c)
    return {k: v[0] for k, v in best.items()}
