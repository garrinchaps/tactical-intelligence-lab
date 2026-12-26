"""De onde os agentes leem os dados. `FrameProvider` (testes, scripts) e `AppProvider` (o app: fotografia do Scout,
elenco do clube como na tela do Scout, registro de mercado e avaliações do laboratório)."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd


class FrameProvider:
    def __init__(self, universe: pd.DataFrame, rosters: Dict[str, pd.DataFrame], notes: Optional[List[Dict]] = None,
                 buyers: Optional[Dict[str, Dict]] = None, evaluations: Optional[pd.DataFrame] = None,
                 used: Optional[Dict[str, set]] = None):
        self._u, self._r, self._n = universe, rosters, notes or []
        self._b, self._e, self._used = buyers or {}, evaluations, used or {}

    def clubs(self) -> List[str]:
        return list(self._r)

    def universe(self) -> pd.DataFrame:
        return self._u

    def roster(self, club: str) -> Tuple[pd.DataFrame, List[str], Optional[set]]:
        return self._r.get(club, pd.DataFrame()), [club], self._used.get(club)

    def not_ours(self, club: str) -> Callable[[pd.DataFrame], pd.DataFrame]:
        from src.scout import ownership as OWN

        return lambda d: d[~OWN.mine(d, [club], self._r.get(club))]

    def buyer(self, club: str, roster: pd.DataFrame) -> Dict[str, Any]:
        return self._b.get(club, {})

    def notes(self) -> List[Dict]:
        from src.recruitment import market_intel as MI

        return MI.notes(rows=self._n) if self._n and "status_rotulo" not in self._n[0] else self._n

    def evaluations(self) -> Optional[pd.DataFrame]:
        return self._e


def rank_clubs(u: pd.DataFrame, names) -> List[str]:
    """Clubes do mais forte para o mais fraco (mediana da qualidade dos 11 melhores): no empate de nome
    ("Barcelona" × "Barcelona SC"), `find_club` fica com o primeiro — o clube maior — e o nome exato vence."""
    names = set(names)
    if u is None or u.empty or "clube" not in u or "qualidade" not in u:
        return sorted(names)
    q = pd.to_numeric(u["qualidade"], errors="coerce")
    sub = u.assign(_q=q)[u["clube"].astype(str).isin(names)]
    strength = sub.groupby(sub["clube"].astype(str))["_q"].apply(lambda s: s.nlargest(11).median())
    return sorted(names, key=lambda c: (-(strength.get(c) if pd.notna(strength.get(c)) else -1), c))


class AppProvider:
    """Usa as mesmas funções da tela do Scout (mesmo elenco, mesma qualidade, mesma verba)."""

    def __init__(self):
        self._cache: Dict[str, Any] = {}

    def _data(self):
        if "data" not in self._cache:
            from src.scout import snapshot as S

            self._cache["data"] = S.cached_data() or {}
        return self._cache["data"]

    def clubs(self) -> List[str]:
        if "clubs" not in self._cache:
            u = self.universe()
            names = set()
            if u is not None and not u.empty and "clube" in u:
                vc = u["clube"].dropna().astype(str).value_counts()
                names = set(vc[vc >= 8].index)               # clube com elenco de verdade no mercado
            self._cache["clubs"] = rank_clubs(u, names)
        return self._cache["clubs"]

    def universe(self) -> pd.DataFrame:
        u = self._data().get("universe")
        return u if isinstance(u, pd.DataFrame) else pd.DataFrame()

    def roster(self, club: str):
        key = "roster|" + club
        if key not in self._cache:
            from src.scout import engine as E
            from src.scout import snapshot as S
            from src.ui.context import get_service
            from src.ui.pages.clubs import same_team_names
            from src.ui.pages.scout import _club_squad

            sq = _club_squad(club, S.version(), self.universe()).get("squad", pd.DataFrame())
            aliases = same_team_names(club)
            try:
                used = E.roles_used(get_service().db, aliases)
            except Exception:
                used = None
            self._cache[key] = (sq, aliases, used)
        return self._cache[key]

    def not_ours(self, club: str) -> Callable[[pd.DataFrame], pd.DataFrame]:
        """O mercado sem quem já é do clube (elenco e emprestados), pela mesma regra das outras abas do Scout."""
        from src.scout import snapshot as S
        from src.ui.pages.scout import _not_ours

        roster = self.roster(club)[0]
        return lambda d: _not_ours(d, club, S.version(), roster)

    def buyer(self, club: str, roster: pd.DataFrame) -> Dict[str, Any]:
        try:
            from src.scout import engine as E
            from src.squad import data as D
            from src.ui.context import get_service

            info = E.market_club(self._data().get("clubs", pd.DataFrame()), club)
            tr = D.table("tm_transferencias", None, "para_clube_id", [info["transfermarkt_id"]]) \
                if info and info.get("transfermarkt_id") is not None else pd.DataFrame()
            return E.buyer_financial_profile(get_service().db, info, roster, tr)
        except Exception:
            return {}

    def notes(self) -> List[Dict]:
        if "notes" not in self._cache:
            from src.recruitment import market_intel as MI
            from src.ui.context import get_service

            db = get_service().db
            try:
                MI.seed(db)
            except Exception:
                pass
            self._cache["notes"] = MI.notes(db)
        return self._cache["notes"]

    def evaluations(self) -> Optional[pd.DataFrame]:
        if "ev" not in self._cache:
            from pathlib import Path

            p = Path("data/processed/evaluations.parquet")
            try:
                self._cache["ev"] = pd.read_parquet(p, columns=["core", "team_name", "season", "comp", "minutes",
                                                                "games_strong", "rating_strong", "games_weak",
                                                                "rating_weak"]) if p.exists() else None
            except Exception:
                self._cache["ev"] = None
        return self._cache["ev"]
