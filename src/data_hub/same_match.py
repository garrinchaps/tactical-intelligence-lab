"""A mesma partida publicada por duas fontes, reconhecida pelos ATLETAS em comum — não pela grafia dos clubes (rodada 34).

`groups` liga os registros, `club_names`, `season_names` e `athlete_names` dão um nome só ao clube, à temporada e ao atleta, e
`one_source` deixa uma fonte por partida. Usado nas notas dos Rankings (`scout.evaluation`), no histórico do Scout (`scout.engine`) e no xG do clube.

A FotMob escreve "Ajax" e a ESPN "Ajax Amsterdam": pelo nome, um jogo virava dois e cada atleta jogava duas vezes (64.511 atuações na
base real, sondagem 51719040798). Dois jogos diferentes no mesmo dia não têm os mesmos atletas nos dois times: essa é a prova."""

from __future__ import annotations

import json
from typing import Collection, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

from src.data_hub.match_sides import closeness

BOTH, ONE = 5, 6                 # atletas em comum que provam o jogo: somados os dois times; ou de um time só (a outra lista ilegível)
OVERLAP, OVERLAP_ONE = .5, .6    # parte do menor elenco: metade dispensa o placar igual; com um time só, 60% E o placar igual
RIVAL = 1                        # com um time só, o nome do rival não pode ser outro (`closeness`: 1 = metade das palavras)
COMMON = 12                      # nome em mais atuações que isso no mesmo dia ("Gabriel") não prova nada
GAP = 3                          # minutos: a mesma atuação em duas fontes difere no máximo por isso
SHARE = .8                       # atleta com dois nomes: parte dos jogos sem par que os dois dividem
PROOF = 3                        # …e quantos jogos com os mesmos minutos, quando os nomes não se parecem
RULES = ("os dois times, metade do elenco", "os dois times, mesmo placar", "um time só, 60% dele e mesmo placar",
         "um dia de diferença, metade do elenco e mesmo placar")


def _shared(k: np.ndarray, node: np.ndarray, match: np.ndarray, shift: int) -> pd.DataFrame:
    """Atletas em comum de cada par (time num jogo × time noutro jogo), com os jogos a `shift` dias."""
    size = pd.Series(k).map(pd.Series(k).value_counts()).to_numpy()
    ok = size <= COMMON
    a = pd.DataFrame({"k": k[ok] + shift, "i": node[ok], "mi": match[ok]})
    b = pd.DataFrame({"k": k[ok], "j": node[ok], "mj": match[ok]})
    p = a.merge(b, on="k")
    p = p[p["mi"] < p["mj"]] if shift == 0 else p
    return p.groupby(["mi", "mj", "i", "j"], as_index=False).size().rename(columns={"size": "n"}).assign(dias=shift)


def _codes(d: pd.DataFrame):
    """(partida de cada linha, ids das partidas, nó = time numa partida de cada linha, partida de cada nó, o outro nó da partida)."""
    match, ids = pd.factorize(d["match_id"], sort=True)
    team, names = pd.factorize(d["team"].fillna("").astype(str), sort=True)
    node, raw = pd.factorize(match.astype("int64") * len(names) + team, sort=True)
    owner, at = (raw // len(names)).astype("int64"), np.arange(len(raw))
    ends = pd.Series(at).groupby(owner).agg(["min", "max", "size"]).reindex(owner)
    return match, np.asarray(ids), node, owner, np.where(ends["size"] == 2, ends["min"] + ends["max"] - at, -1)


def links(d: pd.DataFrame, codes=None, refused: Optional[int] = None) -> pd.DataFrame:
    """Os pares de registros da mesma partida real: mi, mj (posição da partida em ordem de id), i, j (o time em comum), n (atletas dos
    dois times em comum) e `regra` (`RULES`). `d` como em `groups`. `refused` (auditoria): traz também, com regra −1, os pares recusados
    com essa quantidade de atletas em comum."""
    match, ids, node, owner, other = codes or _codes(d)
    code, days = pd.factorize(d["day"].fillna("").astype(str).str[:10])                  # sem data: não liga a nada
    t = pd.to_datetime(pd.Series(days), errors="coerce").sub(pd.Timestamp("1850-01-01")).dt.days.to_numpy(dtype=float)[code]
    core = d["core"].fillna("").astype(str)
    u = pd.DataFrame({"n": node, "p": pd.factorize(core)[0].astype("int64"), "t": t, "m": match})[core.ne("").to_numpy()]
    u = u.dropna().drop_duplicates(["n", "p"])
    if u.empty:
        return pd.DataFrame({c: pd.Series(dtype="int64") for c in ("mi", "mj", "i", "j", "n", "regra")})
    k = u["p"].to_numpy() * 100_000 + u["t"].to_numpy().astype("int64")                  # 100 mil dias: de 1850 a 2123
    e = pd.concat([_shared(k, u["n"].to_numpy(), u["m"].to_numpy(), s) for s in (0, 1)], ignore_index=True)
    size = np.bincount(u["n"].to_numpy(), minlength=len(owner))
    whole = np.bincount(owner, weights=size, minlength=len(ids))
    e = e.sort_values(["mi", "mj", "n", "i", "j"], ascending=[True, True, False, True, True], kind="stable")
    top = e.drop_duplicates(["mi", "mj"])                                                # o time com mais atletas em comum…
    back = e.merge(top[["mi", "mj", "i", "j"]], on=["mi", "mj"], suffixes=("", "_1"))    # …e o OUTRO time de cada registro
    back = back[(back["i"] != back["i_1"]) & (back["j"] != back["j_1"])].drop_duplicates(["mi", "mj"])[["mi", "mj", "n"]]
    top = top.merge(back.rename(columns={"n": "n2"}), on=["mi", "mj"], how="left").fillna({"n2": 0})
    s = d[["home_score", "away_score"]].assign(_m=match).drop_duplicates("_m").set_index("_m").sort_index()
    s = np.sort(s.apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float), axis=1)   # campo neutro: a fonte pode trocar o mando
    mi, mj, i, j, n1, n2 = (top[c].to_numpy() for c in ("mi", "mj", "i", "j", "n", "n2"))
    score, near = (s[mi] == s[mj]).all(axis=1), top["dias"].to_numpy() == 0              # placar desconhecido não é placar igual
    both, half = (n2 >= 2) & (n1 + n2 >= BOTH), n1 + n2 >= OVERLAP * np.minimum(whole[mi], whole[mj])
    one = near & (n1 >= ONE) & (n1 >= OVERLAP_ONE * np.minimum(size[i], size[j])) & score & ~(both & (half | score))
    if "name" in d and one.any():                                                        # torneio curto: o time joga 2× no dia, contra outro
        name = d["name"].fillna("").astype(str).groupby(node).first()
        for x in np.flatnonzero(one):
            a, b = other[i[x]], other[j[x]]
            one[x] = a < 0 or b < 0 or closeness(name[a], name[b]) >= RIVAL
    rule = np.select([near & both & half, near & both & score, one, ~near & both & half & score], [0, 1, 2, 3], -1)
    keep = (rule >= 0) | (False if refused is None else n1 + n2 >= refused)
    return pd.DataFrame({"mi": mi, "mj": mj, "i": i, "j": j, "n": (n1 + n2).astype("int64"), "regra": rule})[keep].reset_index(drop=True)


def groups(d: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
    """`d`: uma linha por atuação, com match_id, team (o time dentro da partida), core (nome normalizado do atleta), day, home_score e
    away_score; e `name`, o nome do time (sem ele não se distinguem dois jogos curtos do mesmo time no mesmo dia).

    Devolve (jogo, time) de cada linha: jogo = o menor match_id da partida real; time = o mesmo número para o mesmo time dessa partida em
    todas as fontes. A prova de que é a mesma partida está em `links`."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    if d.empty:
        return pd.Series(dtype="int64", index=d.index), pd.Series(dtype="int64", index=d.index)
    codes = match, ids, node, owner, other = _codes(d)
    e = links(d, codes)
    i, j = e["i"].to_numpy(), e["j"].to_numpy()
    pair = (other[i] >= 0) & (other[j] >= 0)                                             # o outro time é quem sobra em cada registro
    i, j = np.concatenate([i, other[i][pair]]), np.concatenate([j, other[j][pair]])
    join = lambda a, b, n: connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n)), directed=False)[1]
    squad, whole = join(i, j, len(owner)), join(e["mi"].to_numpy(), e["mj"].to_numpy(), len(ids))
    twisted = pd.DataFrame({"m": owner, "s": squad}).duplicated(keep=False).to_numpy()   # os dois times do jogo num só: ligação desfeita
    bad = np.isin(whole, whole[owner[twisted]])
    squad = np.where(bad[owner], squad.max() + 1 + np.arange(len(owner)), squad)
    lead = pd.Series(np.arange(len(ids))).groupby(whole).transform("min").to_numpy()
    game = np.where(bad, np.arange(len(ids)), lead)
    return pd.Series(ids[game[match]], index=d.index), pd.Series(squad[node], index=d.index)


def twins(d: pd.DataFrame) -> pd.Series:
    """As linhas das partidas publicadas em mais de um registro (`game` vem de `groups`)."""
    return d.groupby("game")["match_id"].transform("nunique").gt(1)


def one_source(d: pd.DataFrame, measured: pd.Series, fill: Sequence[str]) -> pd.DataFrame:
    """Cada partida real com UMA fonte: a que MEDE mais números naquele jogo (`measured`: quantos, por match_id; contar números escritos
    premiava quem escreve os zeros). Das outras vêm só as colunas de `fill` que faltarem e o atleta que ela não lista.

    Antes a escolha era atleta por atleta, pelo nome do clube: nomes diferentes contavam o jogo 2× e, com nomes iguais, um jogo ficava
    em duas partidas (a % dos minutos do time caía pela metade). `d`: match_id, game, squad (de `groups`), core, player_name, minutes e as
    colunas de `fill`, com índice único. O `match_id` continua sendo o da fonte da linha; o índice das linhas que ficam também."""
    twin = twins(d)
    if not twin.any():
        return d
    x = d[twin]
    rank = x.groupby("match_id").agg(game=("game", "first"), n=("core", "size"))
    rank = rank.assign(mede=measured.reindex(rank.index).fillna(0)).reset_index()
    rank = rank.sort_values(["game", "mede", "n", "match_id"], ascending=[True, False, False, True], kind="stable")
    main = rank.drop_duplicates("game")["match_id"]
    order = x["match_id"].map(pd.Series(range(len(rank)), index=rank["match_id"]))
    x = x.assign(_o=order).sort_values(["_o", "minutes", "player_name"], ascending=[True, False, True], kind="stable")
    x = x.drop_duplicates(["match_id", "squad", "core"])
    is_main = x["match_id"].isin(set(main))
    a, b = x[is_main].copy(), x[~is_main]
    donor = b.drop_duplicates(["squad", "core"]).set_index(["squad", "core"])
    key = pd.MultiIndex.from_frame(a[["squad", "core"]])
    for c in fill:
        got = pd.Series(donor[c].reindex(key).to_numpy(), index=a.index)
        gap = a[c].isna() if pd.api.types.is_numeric_dtype(a[c]) else a[c].isna() | a[c].astype(str).str.strip().eq("")
        a[c] = a[c].where(~(gap & got.notna()), got)
    alone = b[~pd.MultiIndex.from_frame(b[["squad", "core"]]).isin(key)].drop_duplicates(["squad", "core"])
    extra = _not_listed(alone, a[~key.isin(donor.index)])
    return pd.concat([d[~twin], a.drop(columns="_o"), extra.drop(columns="_o")]).sort_index()


def _not_listed(alone: pd.DataFrame, mine: pd.DataFrame) -> pd.DataFrame:
    """Dos atletas que só a outra fonte lista (`alone`), os que faltam mesmo na principal. Se a principal também tem nomes sem par
    (`mine`), são as mesmas pessoas com outra grafia: saem tantos quantos, primeiro os de nome parecido, depois os de minutos iguais."""
    spare = mine.groupby("squad").size().reindex(alone["squad"]).fillna(0).to_numpy()
    n = alone.groupby("squad")["core"].transform("size").to_numpy()
    keep = alone[spare == 0]
    some = alone[(spare > 0) & (n > spare)]
    if some.empty:
        return keep.copy()
    from src.scout.engine import name_match

    out = [keep]
    theirs = dict(tuple(mine.groupby("squad")))
    for squad, x in some.groupby("squad"):
        for m in theirs[squad].sort_values("core", kind="stable").itertuples():
            like = [not name_match(m.player_name, p) for p in x["player_name"]]
            x = x.assign(_l=like, _d=(x["minutes"] - m.minutes).abs()).sort_values(["_l", "_d", "core"], kind="stable").iloc[1:]
        out.append(x.drop(columns=["_l", "_d"]))
    return pd.concat(out).copy()


def club_names(d: pd.DataFrame) -> pd.Series:
    """Um nome só por clube: o mais usado. Une o que duas fontes escreveram no MESMO jogo (em 2 jogos ou mais e em 80% dos jogos em
    comum daquele nome) e, dentro da competição, as grafias do mesmo núcleo ("Santos" × "Santos FC")."""
    from src.data_lake.ids import team_core

    u = d[["match_id", "game", "squad", "comp", "team_name"]].drop_duplicates(["match_id", "squad", "team_name"])
    freq = u["team_name"].value_counts()
    better = lambda a, b: (-freq.get(a, 0), a) < (-freq.get(b, 0), b)
    to: Dict[str, str] = {}
    pairs: Dict[tuple, int] = {}
    total: Dict[str, int] = {}
    linked = u[u.groupby("squad")["match_id"].transform("nunique").gt(1)]
    for names in linked.groupby("squad")["team_name"].unique():
        for x in names:
            total[x] = total.get(x, 0) + 1
            for y in names:
                if x != y:
                    pairs[(x, y)] = pairs.get((x, y), 0) + 1
    for (x, y), n in sorted(pairs.items(), key=lambda i: (-i[1], i[0])):
        if n >= 2 and n >= .8 * total[x] and better(y, x):
            to.setdefault(x, y)

    def last(name: str) -> str:
        seen = {name}
        while to.get(name) and to[name] not in seen:
            name = to[name]
            seen.add(name)
        return name

    name = d["team_name"].map({n: last(n) for n in freq.index}).fillna(d["team_name"])
    k = pd.DataFrame({"comp": u["comp"], "name": name[u.index]}).groupby(["comp", "name"], as_index=False).size()
    k["core"] = k["name"].map(team_core)
    k = k[k["core"].ne("")].sort_values(["comp", "core", "size", "name"], ascending=[True, True, False, True], kind="stable")
    k["best"] = k.groupby(["comp", "core"])["name"].transform("first")
    k = k[k["best"] != k["name"]].set_index(["comp", "name"])["best"]
    if k.empty:
        return name
    return pd.Series(k.reindex(pd.MultiIndex.from_arrays([d["comp"], name])).to_numpy(), index=d.index).fillna(name)


def _alike(a: str, b: str) -> bool:
    """Os dois nomes podem ser da mesma pessoa? Escritos de outro jeito (`engine.name_match`) ou um dentro do outro ("Kaiki" × "Kaiki Bruno")."""
    from src.scout.engine import name_match

    x, y = set(a.split()), set(b.split())
    return ((x < y or y < x) and any(len(w) >= 4 for w in x & y)) or name_match(a, b)


def _pairs(d: pd.DataFrame, node: np.ndarray, core: np.ndarray) -> Tuple[pd.DataFrame, pd.Series]:
    """Os pares de nomes que ocupam a mesma vaga, um em cada fonte: a, b (nós), n (jogos), eq (jogos com os mesmos minutos) e a parte dos
    jogos sem par (`share`). E em quantos jogos de duas fontes cada nome aparece."""
    x = pd.DataFrame({"m": d["match_id"].to_numpy(), "s": d["squad"].to_numpy(), "k": node, "c": core,
                      "min": pd.to_numeric(d["minutes"], errors="coerce").to_numpy()})[core >= 0]
    x = x[x.groupby("s")["m"].transform("nunique").gt(1)].drop_duplicates(["m", "s", "k"])
    a = x[x.groupby(["s", "c"])["m"].transform("nunique") < x.groupby("s")["m"].transform("nunique")]      # a outra fonte não o lista
    p = a.merge(a, on="s", suffixes=("", "_b"))
    p = p[(p["m"] < p["m_b"]) & (p["c"] != p["c_b"])]
    p = pd.DataFrame({"a": np.minimum(p["k"], p["k_b"]), "b": np.maximum(p["k"], p["k_b"]), "s": p["s"], "eq": (p["min"] - p["min_b"]).abs() <= GAP})
    p = p.groupby(["a", "b", "s"], as_index=False)["eq"].max().groupby(["a", "b"], as_index=False).agg(n=("eq", "size"), eq=("eq", "sum"))
    alone, listed = a.groupby("k")["s"].nunique(), x.groupby("k")["s"].nunique()
    p["share"] = p["n"] / np.minimum(p["a"].map(alone), p["b"].map(alone))
    return p[p["eq"] >= 1].reset_index(drop=True), listed


class Lists:
    """As listas publicadas em que dois nomes são duas pessoas: a relação de cada partida (com o banco, que não tem números) e o elenco do
    clube, com qualquer das grafias dele nas relações. Só lê as partidas pedidas em `read`."""

    def __init__(self, db):
        self.db = db

    def read(self, matches: Collection[int], codes: Dict[str, int]) -> "Lists":
        """`codes`: os núcleos que interessam. Guarda, por núcleo, as relações e os elencos em que ele aparece."""
        from src.data_lake.ids import player_core

        self.sheets: Dict[int, Set[int]] = {}                                          # núcleo → relações
        self.match: List[int] = []                                                     # relação → partida
        self.club: List[str] = []                                                      # relação → clube, com a grafia da fonte
        self.squads: Dict[int, Dict[tuple, str]] = {}                                  # núcleo → {(tabela, clube): nascimento}
        code = lambda names: names.map({n: codes.get(player_core(str(n)), -1) for n in names.unique()})
        ids = sorted(int(m) for m in matches)
        with self.db.connect() as conn:
            for i in range(0, len(ids), 4000):
                x = pd.read_sql_query("SELECT match_id, team_name, player_name FROM match_lineups WHERE match_id IN (SELECT value FROM json_each(?))",
                                      conn, params=[json.dumps(ids[i:i + 4000])])
                x = x.assign(c=code(x["player_name"]))
                x = x[x["c"] >= 0]
                if x.empty:
                    continue
                x["l"] = x.groupby(["match_id", "team_name"], sort=True).ngroup() + len(self.match)
                one = x.drop_duplicates("l").sort_values("l")
                self.match += one["match_id"].tolist()
                self.club += one["team_name"].map({t: _club(t) for t in one["team_name"].unique()}).tolist()
                for c, ls in x.groupby("c")["l"]:
                    self.sheets.setdefault(int(c), set()).update(ls.tolist())
            clubs = set(self.club)
            for table in ("fotmob_rosters", "espn_rosters"):
                if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone():
                    continue
                r = pd.read_sql_query(f"SELECT team, name, birth FROM {table}", conn)
                r = r.assign(club=r["team"].map({t: _club(t) for t in r["team"].unique()}))
                r = r[r["club"].isin(clubs)]
                r = r.assign(c=code(r["name"]))
                for t in r[r["c"] >= 0].itertuples():
                    self.squads.setdefault(int(t.c), {})[(table, t.club)] = "" if pd.isna(t.birth) else str(t.birth)[:10]
        return self

    def two(self, a: int, b: int, matches: Set[int]) -> bool:
        """Os núcleos `a` e `b` estão na mesma relação de uma destas partidas, ou no mesmo elenco do clube que as jogou? O elenco da ESPN repete
        atleta com dois ids: nele só nascimentos diferentes provam."""
        if a == b:                                                                     # o mesmo nome em duas grafias do clube
            return False
        mine = [i for i in self.sheets.get(a, set()) | self.sheets.get(b, set()) if self.match[i] in matches]
        if any(i in self.sheets.get(a, set()) and i in self.sheets.get(b, set()) for i in mine):
            return True
        x, y = self.squads.get(a, {}), self.squads.get(b, {})
        both = [k for k in x.keys() & y.keys() if k[0] == "fotmob_rosters" or (x[k] and y[k] and x[k] != y[k])]
        return bool(both) and any(k[1] == self.club[i] for i in mine for k in both)


def _club(name: object) -> str:
    from src.data_lake.ids import team_core
    from src.scout.engine import _club_qkey

    return _club_qkey(team_core(str(name or "")))


def athlete_names(d: pd.DataFrame, known: Collection[str] = frozenset(), lists: Optional[Lists] = None) -> pd.Series:
    """Um nome só por atleta em cada clube. A ESPN escreve "Andy Robertson" e a FotMob "Andrew Robertson"; como a fonte que fica
    (`one_source`) varia de jogo para jogo, ele virava duas pessoas com parte dos jogos cada uma (execução 51782125280: 2.083 → 429 minutos).

    A prova são os jogos: os dois nomes ocupam a mesma vaga, um em cada fonte, com os mesmos minutos. Com nomes parecidos basta um jogo;
    sem isso ("Hulk" × "Givanildo Vieira"), `PROOF` jogos, em `SHARE` de todos os que os dois disputaram, e nenhum outro candidato à altura.
    Nunca se juntam dois nomes da mesma lista (com `lists`, também o banco e o elenco do clube: "Benjamín Moyano" e "Facundo Gallardo" são
    companheiros, e a ESPN pôs um onde a FotMob pôs o outro), nem dois ids diferentes da FotMob; na dúvida, ficam separados. O nome que fica é
    o do cadastro (`known`: núcleos sem homônimo), depois o que tem id da FotMob, depois o mais usado.

    `d`: match_id, squad (de `groups`), team_name (de `club_names`), core, minutes e, quando houver, _fid. Devolve o núcleo de cada linha."""
    core, cores = pd.factorize(d["core"].where(d["core"].fillna("").astype(str).ne("")), sort=True)
    team = pd.factorize(d["team_name"].fillna("").astype(str), sort=True)[0].astype("int64")
    node = np.where(core >= 0, team * (len(cores) + 1) + core, -1)
    p, listed = _pairs(d, node, core)
    name = pd.Series(core, index=node).groupby(level=0).first().map(lambda c: cores[c] if c >= 0 else "")
    fid = pd.to_numeric(d["_fid"], errors="coerce").to_numpy() if "_fid" in d else np.full(len(d), np.nan)
    has = (core >= 0) & ~np.isnan(fid)
    ids: Dict[int, Set[float]] = pd.Series(fid[has], index=node[has]).groupby(level=0).agg(set).to_dict()
    same = pd.DataFrame({"t": team[has], "f": fid[has], "k": node[has]}).drop_duplicates().sort_values(["t", "f", "k"])
    same = same[same["k"].map(lambda k: len(ids[k])).eq(1) & same.duplicated(["t", "f"], keep=False)]       # o mesmo id com duas grafias
    first = same.groupby(["t", "f"])["k"].transform("first")
    renamed = [(int(a), int(b)) for a, b in zip(first, same["k"]) if a != b]
    pick = sorted({int(k) for k in pd.concat([p["a"], p["b"]])} | {k for e in renamed for k in e})
    rows = d["match_id"][np.isin(node, pick)]
    seen: Dict[int, set] = rows.groupby(node[np.isin(node, pick)]).agg(set).to_dict()
    if lists is not None and pick:
        size = len(cores) + 1
        lists.read(rows.unique(), {cores[k % size]: k % size for k in pick})
        two = lambda x, y: lists.two(x % size, y % size, seen[x] | seen[y])
    else:
        two = lambda x, y: False
    clash = lambda x, y: bool(seen[x] & seen[y]) or bool(ids.get(x) and ids.get(y) and not ids[x] & ids[y]) or two(x, y)
    group: Dict[int, List[int]] = {}

    def join(x: int, y: int) -> None:
        gx, gy = group.get(x, [x]), group.get(y, [y])
        if gx is not gy and not any(clash(i, j) for i in gx for j in gy):
            whole = [*gx, *gy]
            group.update({k: whole for k in whole})

    for x, y in renamed:
        join(x, y)
    p = p[np.array([not clash(a, b) for a, b in zip(p["a"], p["b"])], dtype=bool)]
    like = np.array([_alike(name[a], name[b]) for a, b in zip(p["a"], p["b"])], dtype=bool)
    for alike in (True, False):
        e = p[like == alike]
        e = e.assign(w=e["eq"]) if alike else e.assign(w=e["eq"] / np.maximum(e["a"].map(listed), e["b"].map(listed)))
        if not alike:
            e = e[~e["a"].isin(group.keys()) & ~e["b"].isin(group.keys())]
        near: Dict[int, List[Tuple[float, int]]] = {}
        for a, b, w in zip(e["a"], e["b"], e["w"]):
            near.setdefault(a, []).append((w, b))
            near.setdefault(b, []).append((w, a))
        good = e[e["share"] >= SHARE] if alike else e[(e["eq"] >= PROOF) & (e["w"] >= SHARE)]
        order = good.assign(x=good["a"].map(name), y=good["b"].map(name)).sort_values(["w", "x", "y", "a"], ascending=[False, True, True, True], kind="stable")
        for a, b, w in zip(order["a"], order["b"], order["w"]):
            limit = .2 * w if alike else w - .2                                          # outro candidato à altura: não se escolhe no chute
            if not any(v > limit and k != j and (not alike or clash(k, j)) for i, j in ((a, b), (b, a)) for v, k in near[i]):
                join(a, b)
    if not group:
        return d["core"]
    used = pd.Series(node).value_counts()
    best = {k: min((name[i] not in known, i not in ids, -int(used[i]), name[i]) for i in g)[-1] for k, g in group.items()}
    return pd.Series(node, index=d.index).map(best).fillna(d["core"])


def season_names(d: pd.DataFrame) -> pd.Series:
    """Um rótulo só por temporada: a ESPN chama 2026/27 de "2026" e a FotMob de "2026-2027" (`comp_names.harmonize_seasons`)."""
    from src.data_hub.comp_names import comp_key, harmonize_seasons

    u = d[["comp", "season", "day"]].drop_duplicates().reset_index(drop=True)
    u["key"] = harmonize_seasons(u, "comp", "season", "day")
    u["ck"] = u["comp"].map(comp_key)
    n = u.merge(d.groupby(["comp", "season", "day"], as_index=False).size(), on=["comp", "season", "day"])
    n = n[n["key"].str.contains("/").eq(n["season"].astype(str).str.contains("[/-]"))]       # "2026" não serve de rótulo para 2026/27
    n = n.groupby(["ck", "key", "season"], as_index=False)["size"].sum()
    n = n.sort_values(["size", "season"], ascending=[False, True], kind="stable").drop_duplicates(["ck", "key"])
    label = n.set_index(["ck", "key"])["season"]
    u["label"] = label.reindex(pd.MultiIndex.from_frame(u[["ck", "key"]])).to_numpy()
    u["label"] = u["label"].where(u["label"].notna(), u["key"])
    return pd.Series(u.set_index(["comp", "season", "day"])["label"].reindex(pd.MultiIndex.from_frame(d[["comp", "season", "day"]])).to_numpy(),
                     index=d.index)
