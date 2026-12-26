"""Rodada 34 (3ª conferência do PR #52) — cadastro do Transfermarkt PONTO NO TEMPO, para o backtest.

O pacote da base já trazia valores de mercado datados, transferências e datas de nascimento, mas o backtest não os abria e
dizia "indisponível nesta base". Aqui cada informação só responde pelo que se sabia ANTES do corte:

* `ValueHistory.at(corte)` — último valor publicado com data < corte;
* `Births.age(...)` — idade na data (nascimento não muda: não há futuro nele);
* `signings(...)` — contratações de verdade, sem depender de o atleta ter jogado no clube novo (é o que tira o viés de
  sobrevivência). Ficam fora, contados: volta de empréstimo, movimento interno (base/time B → principal), destino que é
  time de base/reserva, "sem clube"/aposentadoria, data futura (fim de empréstimo agendado) e linha repetida;
* `ClubIndex` — quais nomes de clube da base são o mesmo clube e quantos jogos ele tem na janela.

Homônimo (dois cadastros com o mesmo nome) nunca é adivinhado: sem id, fica sem valor e sem idade.
Valor, taxa e data de contrato de cada atleta nunca saem no resumo público — só contagens e resultados agregados.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

LOAN_BACK_DAYS = 900          # X→Y seguido de Y→X em até isto = volta de empréstimo (o cadastro não marca o tipo)
NO_CLUB = {"", "nan", "none", "without club", "retired", "career break", "unknown", "disqualification", "ban",
           "vereinslos", "karriereende", "sem clube", "fim de carreira", "---"}
_RESERVE = re.compile(r"(\b(u|sub)[\s.-]?(1[4-9]|2[0-3])s?\b|\b(ii|iii|b|c)$|\bres\.?$|\breserves?\b|\byouth\b|\byth\.?\b|"
                      r"\bjugend\b|\bprimavera\b|\bjuvenil\b|\bcastilla\b|\batletic\b|^jong\b|\bacademy\b|\baspirantes\b|"
                      r"\bfutures\b|\bnext gen\b|\bdevelopment\b|\bfuturo$)")


def _tid(s: pd.Series) -> pd.Series:
    return s.astype(str).str.replace(r"\.0$", "", regex=True)


def _norm(name: Any) -> str:
    from src.data_lake.ids import norm

    return norm(str(name or ""))


@lru_cache(maxsize=100_000)
def is_reserve(club: str) -> bool:
    """Time de base, B ou reserva pelo NOME ("Barcelona Atlètic", "Jong Ajax", "Dortmund II", "Santos U20")."""
    return bool(_RESERVE.search(_norm(club)))


@lru_cache(maxsize=100_000)
def _parent(club: str) -> str:
    """Núcleo do clube sem a marca de base/reserva ("Jong Ajax" → "ajax")."""
    from src.data_lake.ids import team_core

    return team_core(" ".join(_RESERVE.sub(" ", _norm(club)).split()))


def _same_club(a: str, b: str, ida: str = "", idb: str = "") -> bool:
    """Movimento dentro do mesmo clube (time B/base ↔ principal, ou grafia diferente). Com os ids do cadastro, dois times
    principais de ids diferentes são clubes diferentes mesmo com nome igual (Barcelona × Barcelona SC)."""
    from src.validation.backtest import club_like

    if ida and ida == idb:
        return True
    if is_reserve(a) or is_reserve(b):
        x, y = set(_parent(a).split()), set(_parent(b).split())
        return bool(x and y) and (x <= y or y <= x)
    return club_like(a, b) and not (ida and idb)


class ValueHistory:
    """Valores datados por atleta. Pelo id, todos; pelo nome, só quem tem UM cadastro (homônimo fica fora)."""

    def __init__(self, valuations: Optional[pd.DataFrame], names: Optional[pd.DataFrame]):
        self._memo: Dict[str, Dict[str, float]] = {}
        self._core: Dict[str, str] = {}
        self._span: Optional[Dict[str, Tuple[int, int]]] = None      # montado no primeiro `between`
        self._v = pd.DataFrame(columns=["tid", "d", "v"])
        if valuations is None or valuations.empty:
            return
        v = pd.DataFrame({"tid": _tid(valuations["transfermarkt_id"]), "d": valuations["data"].astype(str).str[:10],
                          "v": pd.to_numeric(valuations["valor_mercado_eur"], errors="coerce")})
        self._v = v[v["v"] > 0].sort_values(["tid", "d", "v"]).reset_index(drop=True)
        if names is None or names.empty:
            return
        from src.data_lake.ids import player_core

        nm = names[["transfermarkt_id", "nome"]].dropna().copy()
        nm["tid"] = _tid(nm["transfermarkt_id"])
        nm["core"] = nm["nome"].map(player_core)
        nm = nm[nm["core"].map(nm.groupby("core")["tid"].nunique()) == 1].drop_duplicates("tid")
        self._core = dict(zip(nm["tid"], nm["core"]))

    @property
    def empty(self) -> bool:
        return self._v.empty

    def by_id(self, cutoff: str) -> Dict[str, float]:
        """Último valor publicado ANTES de `cutoff` (data < corte), por id do cadastro."""
        if cutoff not in self._memo:
            w = self._v[self._v["d"] < str(cutoff)]
            last = w[~w["tid"].duplicated(keep="last")]
            self._memo[cutoff] = dict(zip(last["tid"], last["v"].astype(float)))
        return self._memo[cutoff]

    def between(self, start: str, end: str, core: Optional[str] = None, tid: Optional[str] = None) -> Optional[float]:
        """Último valor publicado em [start, end) — é RESULTADO (o que aconteceu depois), nunca entra em previsão."""
        if self._span is None:
            t = self._v["tid"].to_numpy(dtype=object)
            cut = np.flatnonzero(np.r_[True, t[1:] != t[:-1]]) if len(t) else np.array([], int)
            self._span = {t[a]: (int(a), int(b)) for a, b in zip(cut, np.r_[cut[1:], len(t)])}
            self._days, self._tid_of = self._v["d"].to_numpy(dtype="U10"), {c: i for i, c in self._core.items()}
        a, b = self._span.get(str(tid), (0, 0)) if tid not in (None, "", "nan", "None") else (0, 0)
        if a == b:
            a, b = self._span.get(self._tid_of.get(core or ""), (0, 0))
        i = a + int(np.searchsorted(self._days[a:b], str(end))) - 1
        return float(self._v["v"].iat[i]) if i >= a and b > a and self._days[i] >= str(start) else None

    def at(self, cutoff: str) -> Dict[str, float]:
        """O mesmo, por núcleo do nome (só nomes com um cadastro)."""
        key = f"nome|{cutoff}"
        if key not in self._memo:
            self._memo[key] = {self._core[t]: v for t, v in self.by_id(cutoff).items() if t in self._core}
        return self._memo[key]


class Births:
    def __init__(self, names: Optional[pd.DataFrame]):
        self.by_id: Dict[str, pd.Timestamp] = {}
        self.by_core: Dict[str, pd.Timestamp] = {}
        if names is None or names.empty or "nascimento" not in names:
            return
        from src.data_lake.ids import player_core

        d = pd.DataFrame({"tid": _tid(names["transfermarkt_id"]), "core": names["nome"].map(player_core),
                          "b": pd.to_datetime(names["nascimento"].astype(str).str[:10], errors="coerce")}).dropna()
        self.by_id = dict(zip(d["tid"], d["b"]))
        one = d[d["core"].map(d.groupby("core")["b"].nunique()) == 1].drop_duplicates("core")   # homônimo: não chuta
        self.by_core = dict(zip(one["core"], one["b"]))

    @property
    def empty(self) -> bool:
        return not self.by_id

    def age(self, day: str, core: Optional[str] = None, tid: Optional[str] = None) -> Optional[float]:
        b = self.by_id.get(str(tid)) if tid not in (None, "") else None
        b = b if b is not None else self.by_core.get(core or "")
        if b is None:
            return None
        a = (pd.Timestamp(day) - b).days / 365.25
        return round(a, 2) if 13 <= a <= 50 else None


class Market:
    """Valor e idade NA DATA: pelo id do cadastro quando a contratação o traz; senão pelo nome, se for único."""

    def __init__(self, valuations: Optional[pd.DataFrame], names: Optional[pd.DataFrame]):
        self.values, self.births = ValueHistory(valuations, names), Births(names)

    def value(self, cutoff: str, core: Optional[str] = None, tid: Optional[str] = None) -> Optional[float]:
        got = self.values.by_id(cutoff).get(str(tid)) if tid not in (None, "", "nan", "None") else None
        return got if got is not None else (self.values.at(cutoff).get(core) if core else None)

    def age(self, day: str, core: Optional[str] = None, tid: Optional[str] = None) -> Optional[float]:
        return self.births.age(day, core, tid)


def _mark_returns(t: pd.DataFrame) -> np.ndarray:
    """Volta de empréstimo: Y→X quando a saída anterior ainda em aberto foi X→Y (≤ LOAN_BACK_DAYS). A compra que vem
    depois da volta (X→Y de novo) continua sendo contratação."""
    out = np.zeros(len(t), dtype=bool)
    ids = "de_id" in t and "para_id" in t
    a = (t["de_id"] if ids else t["de_clube"]).astype(str).tolist()
    b = (t["para_id"] if ids else t["para_clube"]).astype(str).tolist()
    who, days = t["quem"].tolist(), pd.to_datetime(t["data"], errors="coerce").tolist()
    cur, still = None, []
    for i in range(len(t)):
        if who[i] != cur:
            cur, still = who[i], []
        hit = next((j for j in reversed(still) if a[j] == b[i] and b[j] == a[i]
                    and (days[i] - days[j]).days <= LOAN_BACK_DAYS), None)
        if hit is not None:
            out[i] = True
            still.remove(hit)
        else:
            still.append(i)
    return out


def _known_clubs(t: pd.DataFrame) -> List[tuple]:
    """Clubes do atleta no cadastro até cada transferência (o empréstimo anterior conta): é por eles que se confirma que
    o nome dos jogos é essa pessoa. Quem volta de empréstimo e é vendido no dia seguinte jogou pelo clube do meio."""
    out, seen, cur = [], [], None
    for who, a, b in zip(t["quem"], t["de_clube"], t["para_clube"]):
        if who != cur:
            cur, seen = who, []
        out.append(tuple(dict.fromkeys([c for c in [a, *reversed(seen)] if c]))[:6])
        seen += [a, b]
    return out


COLS = ["core", "player_name", "data", "de_clube", "para_clube", "origem", "tid", "taxa_eur", "proxima", "clubes_antes"]


def signings(transfers: Optional[pd.DataFrame], until: Optional[str] = None) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Contratações do cadastro e a conta do que ficou de fora. `proxima` = data da transferência seguinte do atleta."""
    empty = pd.DataFrame(columns=COLS)
    if transfers is None or transfers.empty or not {"nome", "data", "para_clube"} <= set(transfers.columns):
        return empty, {}
    from src.data_lake.ids import player_core

    t = pd.DataFrame({"player_name": transfers["nome"].astype(str), "data": transfers["data"].astype(str).str[:10],
                      "para_clube": transfers["para_clube"].fillna("").astype(str)})
    t["de_clube"] = transfers["de_clube"].fillna("").astype(str) if "de_clube" in transfers else ""
    t["core"] = t["player_name"].map(player_core)
    t["tid"] = _tid(transfers["transfermarkt_id"]) if "transfermarkt_id" in transfers else ""
    t["taxa_eur"] = pd.to_numeric(transfers["taxa_eur"], errors="coerce") if "taxa_eur" in transfers else np.nan
    if {"de_clube_id", "para_clube_id"} <= set(transfers.columns):
        t["de_id"], t["para_id"] = _tid(transfers["de_clube_id"]), _tid(transfers["para_clube_id"])
    t["quem"] = np.where(t["tid"].isin(["", "nan", "None"]), t["core"], t["tid"])
    n = {"linhas_no_cadastro": int(len(t))}
    t = t[(t["core"] != "") & t["data"].str.match(r"\d{4}-\d{2}-\d{2}")]
    n["sem_nome_ou_data"] = n["linhas_no_cadastro"] - len(t)
    k = len(t)
    t = t.drop_duplicates(["quem", "data", "de_clube", "para_clube"])
    n["repetidas"] = k - len(t)
    t = t.sort_values(["quem", "data", "de_clube", "para_clube"]).reset_index(drop=True)
    t["volta"] = _mark_returns(t)
    t["clubes_antes"] = _known_clubs(t)
    nxt = t.groupby("quem")["data"].shift(-1)
    t["proxima"] = nxt.where(nxt.notna(), None)
    if until:
        k = len(t)
        t = t[t["data"] <= str(until)[:10]]
        n["data_futura"] = k - len(t)
    for name, bad in (("sem_clube_de_destino", lambda d: d["para_clube"].map(lambda c: _norm(c) in NO_CLUB)),
                      ("volta_de_emprestimo", lambda d: d["volta"]),
                      ("movimento_interno", lambda d: pd.Series(
                          [_same_club(a, b, i, j) for a, b, i, j in zip(
                              d["de_clube"], d["para_clube"], *((d["de_id"], d["para_id"]) if "de_id" in d else
                                                                ([""] * len(d), [""] * len(d))))], index=d.index)),
                      ("destino_base_ou_reserva", lambda d: d["para_clube"].map(is_reserve))):
        k = len(t)
        if k:
            t = t[~bad(t).astype(bool)]
        n[name] = k - len(t)
    t["origem"] = "Transfermarkt (tm_transferencias)"
    n["contratacoes"] = int(len(t))
    return t[COLS].reset_index(drop=True), n


class ClubIndex:
    """Nomes de clube da base que são o mesmo clube, e os dias em que ele jogou. O resultado é o mesmo de comparar com
    todos os nomes (`club_like`): dois nomes só casam se tiverem ao menos uma palavra em comum."""

    @classmethod
    def from_matches(cls, matches: pd.DataFrame) -> "ClubIndex":
        """Jogos com PLACAR (não diz se há números por jogador)."""
        return cls(pd.concat([matches[["day", "home_team_name"]].rename(columns={"home_team_name": "t"}),
                              matches[["day", "away_team_name"]].rename(columns={"away_team_name": "t"})]))

    @classmethod
    def from_games(cls, games: pd.DataFrame) -> "ClubIndex":
        """Jogos com NÚMEROS POR JOGADOR — é o que permite dizer que alguém jogou 0 minuto."""
        return cls(games[["day", "team_name"]].rename(columns={"team_name": "t"}))

    def __init__(self, pairs: pd.DataFrame):
        from src.data_lake.ids import team_core

        d = pairs.dropna().drop_duplicates()
        d = d.assign(c=d["t"].astype(str).map(team_core), day=d["day"].astype(str)).drop_duplicates(["c", "day"])
        self.days = {c: np.sort(g.to_numpy(dtype="U10")) for c, g in d.groupby("c")["day"]}
        self._by_word: Dict[str, set] = {}
        for c in self.days:
            for w in c.split():
                self._by_word.setdefault(w, set()).add(c)
        self._memo: Dict[str, List[str]] = {}

    def cores(self, club: str) -> List[str]:
        from src.data_lake.ids import team_core
        from src.scout.engine import _club_like

        c = team_core(str(club or ""))
        if c not in self._memo:
            cand = set().union(*(self._by_word.get(w, set()) for w in c.split())) if c else set()
            self._memo[c] = sorted(x for x in cand if x == c or _club_like(x, c))
        return self._memo[c]

    def count(self, club: str, start: str, end: str) -> int:
        """Dias com jogo do clube em [start, end) — grafias e fontes diferentes do mesmo dia contam uma vez."""
        parts = [d[np.searchsorted(d, start):np.searchsorted(d, end)] for d in (self.days[c] for c in self.cores(club))]
        return int(len(np.unique(np.concatenate(parts)))) if parts else 0

    def played(self, club: str, start: str, end: str) -> bool:
        return self.count(club, start, end) > 0


def age_band(age: Iterable[Any]) -> pd.Series:
    """Faixas de idade do Scout (≤ 21, 22–25, 26–29, 30+); sem idade = "sem idade" (lacuna, não faixa)."""
    a = pd.to_numeric(pd.Series(list(age)), errors="coerce")
    out = pd.cut(a, [0, 22, 26, 30, 99], right=False, labels=["até 21", "22 a 25", "26 a 29", "30 ou mais"]).astype(object)
    return out.where(a.notna(), "sem idade")
