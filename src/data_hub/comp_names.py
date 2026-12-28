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
    "campeonato brasileiro serie c": "brasileirao serie c", "brasileirao serie c": "brasileirao serie c",
    "brazil serie c": "brasileirao serie c", "bra 3": "brasileirao serie c", "brazilian serie c": "brasileirao serie c",
    "serie c": "brasileirao serie c", "campeonato brasileiro serie d": "brasileirao serie d",
    "brasileirao serie d": "brasileirao serie d", "brazil serie d": "brasileirao serie d",
    "brazilian serie d": "brasileirao serie d", "serie d": "brasileirao serie d",
    "campeonato mineiro": "campeonato mineiro", "mineiro": "campeonato mineiro", "bra camp mineiro": "campeonato mineiro",
    "brazil campeonato mineiro": "campeonato mineiro", "mineiro modulo i": "campeonato mineiro",
    "paulista serie a1": "campeonato paulista", "campeonato paulista": "campeonato paulista",
    "brazil campeonato paulista": "campeonato paulista", "carioca": "campeonato carioca",
    "campeonato carioca": "campeonato carioca", "brazil campeonato carioca": "campeonato carioca",
    "gaucho": "campeonato gaucho", "campeonato gaucho": "campeonato gaucho",
    "fifa world cup club": "mundial de clubes",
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


_CHAMPIONSHIP = {k: c for c, ks in {"en": ("", "english", "efl", "england", "inglaterra"), "us": ("usl",), None: ("scottish", "scotland", "escocia")}.items() for k in ks}


def is_championship(name: Any) -> bool:
    """Rodada 34 — a "Championship" é uma LIGA (segunda divisão da Inglaterra, da Escócia ou a USL). O nome contém "champions", e as listas de palavras de copa
    a tomavam pela Champions League. "European Championship" e outras de seleção não entram aqui."""
    k = comp_key(name)
    return k.endswith("championship") and k[:-len("championship")].strip() in _CHAMPIONSHIP


def championship_country(name: Any):
    """Código do país dela ("en", "us"); a Escócia não tem código na tabela de países: lacuna."""
    return _CHAMPIONSHIP.get(comp_key(name)[:-len("championship")].strip()) if is_championship(name) else None


def season_key(season: Any) -> str:
    """'2026/2027', '2026-27', '2026/27' → '2026/27'; um ano só fica como está."""
    s = str(season or "").strip()
    m = re.match(r"^\s*((?:19|20)\d{2})\s*[/-]\s*((?:19|20)?\d{2})\s*$", s)
    if m:
        return f"{m.group(1)}/{m.group(2)[-2:]}"
    return s


_SPLIT = re.compile(r"^(?:19|20)\d{2}/\d{2}$")
_YEAR = re.compile(r"^(?:19|20)\d{2}$")


def split_season_from_date(year: str, date: Any) -> str:
    """Temporada de ano cruzado pela data do jogo: julho em diante = Y/Y+1; antes = Y-1/Y."""
    try:
        d = str(date)[:10]
        y, mth = int(d[:4]), int(d[5:7])
    except (TypeError, ValueError):
        return year
    start = y if mth >= 7 else y - 1
    return f"{start}/{str(start + 1)[-2:]}"


def harmonize_seasons(df, comp_col: str = "competition_name", season_col: str = "season_name",
                      date_col: str = "match_date"):
    """Rodada 28n: chave de temporada que junta fontes com rótulos diferentes para a MESMA temporada.

    A ESPN chama a Champions 2026/27 de "2026" e a FotMob de "2026/2027" — a página da competição mostrava 2026/27
    com 0 jogos com lances (os lances da ESPN ficavam numa "temporada 2026" à parte). Regra: numa competição em que
    alguma fonte usa temporada de ano cruzado ("2026/27"), um rótulo de ano único vira a temporada de ano cruzado
    pela DATA do jogo (julho em diante = começo da temporada). Competições de ano único (Brasileirão) não mudam.
    Devolve uma Series alinhada ao df."""
    import pandas as pd

    if df is None or len(df) == 0:
        return pd.Series([], dtype=object)
    sk = df[season_col].map(season_key).astype(str)
    ck = df[comp_col].map(comp_key)
    split_comps = set(ck[sk.str.match(_SPLIT)].unique())
    if not split_comps or date_col not in df.columns:
        return sk
    fix = ck.isin(split_comps) & sk.str.match(_YEAR)
    if fix.any():
        sk = sk.copy()
        sk[fix] = [split_season_from_date(y, d) for y, d in zip(sk[fix], df.loc[fix, date_col])]
    return sk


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
