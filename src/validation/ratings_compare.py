"""Rodada 34 — as notas do app antes × depois das correções, na MESMA base (`scripts/antes_depois_notas.py`).

As correções da rodada (goleiros sem nota, zero falso da ESPN, atuação contada duas vezes, por 90 dividido por minutos sem medição…)
mudam as notas dos Rankings e do Scout quando o PR for integrado. Aqui se mede quanto, para quem decide. Dizer que mudou não é dizer que
melhorou: a única medida de qualidade daqui é a estabilidade entre metades da temporada; acerto pede desfecho (`validation.backtest`).

O que sai em `compare` e `to_md` é agregado (público). `leaders`, `movers`, `lost`, `split_people` e `case_files` trazem nomes, sem valor de mercado, taxa nem contrato."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from src.data_lake.ids import player_core, team_core

COLUMNS = (("qualidade", "nota do Scout"), ("potencial", "potencial"), ("minutos_12m", "minutos no ano"), ("rating_12m", "nota média dos jogos no ano"))
STEPS = (1, 3, 5)
TOPS = (11, 50, 100, 500)
FAR = 5                   # pontos de nota: daqui para cima a mudança pede explicação
ENGINES = {"A": "A Raio-X", "B": "B Top 5", "C": "C Recrutamento", "D": "D Joias U23"}
FAMILIES = {"GK": "goleiro", "CB": "zagueiro", "FB": "lateral", "DM": "volante", "CM": "meia central", "AM": "meia ofensivo", "WIDE": "ponta",
            "ST": "centroavante", "MID": "meio-campo", "": "sem função"}


def _num(d: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(d[col], errors="coerce") if col in d else pd.Series(np.nan, index=d.index)


def _id(d: pd.DataFrame, col: str) -> pd.Series:
    v = _num(d, col)
    return v.where(v > 0).map(lambda x: "" if pd.isna(x) else str(int(x)))


def _name_club(d: pd.DataFrame) -> pd.Series:
    club = d["clube"].fillna("").astype(str) if "clube" in d else pd.Series("", index=d.index)
    core = {c: team_core(c) for c in club.unique()}
    name = d["_core"].fillna("").astype(str)
    return (name + "|" + club.map(core)).where(name.ne(""), "")


KEYS = (lambda d: _id(d, "transfermarkt_id"), lambda d: _id(d, "fotmob_id"), _name_club)
KEY_NAMES = ("id do cadastro", "id da FotMob", "nome e clube")
# o que é cada linha repetida
SPLIT, AGES, BOTH, NEITHER = ("uma linha com o cadastro e sem jogos, a outra com os jogos", "idades com mais de dois anos de diferença: podem ser duas pessoas",
                              "as duas linhas com minutos no ano", "nenhuma das duas com minutos no ano")
# por que quem tinha nota ficou sem
ELSEWHERE, NO_MINUTES, ZERO, NO_ROLE, UNRATED = ("os jogos dele estão em outra linha", "perdeu os minutos do ano e não há outra linha dele",
                                                 "sem minutos no ano nas duas versões", "tem minutos e ficou sem função", "tem minutos e função, e ficou sem nota")


def pair(a: pd.DataFrame, b: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """A mesma pessoa nos dois mercados: id do Transfermarkt, id da FotMob, nome + clube, nessa ordem e só quando a chave é única nos
    dois. Conta também as linhas REPETIDAS: sem par, mas com a chave de alguém já pareado (o atleta que aparecia duas vezes)."""
    keys = [(f(a), f(b)) for f in KEYS]
    left_a, left_b, pairs = a.index, b.index, []
    for ka, kb in keys:
        x, y = ka.loc[left_a], kb.loc[left_b]
        x, y = (s[s.ne("") & ~s.duplicated(keep=False)] for s in (x, y))
        got = pd.DataFrame({"k": x, "a": x.index}).merge(pd.DataFrame({"k": y, "b": y.index}), on="k")[["a", "b"]]
        pairs.append(got)
        left_a, left_b = left_a.difference(got["a"], sort=False), left_b.difference(got["b"], sort=False)
    p = pd.concat(pairs, ignore_index=True)

    def again(left, side: int) -> int:
        """Linhas sem par com alguma chave (do lado delas) igual à de uma linha já pareada, em qualquer dos dois mercados."""
        hit = pd.Series(False, index=left)
        for ka, kb in keys:
            mine = (ka, kb)[side].loc[left]
            taken = set(ka.loc[p["a"]]) | set(kb.loc[p["b"]])
            hit |= mine.ne("") & mine.isin(taken - {""})
        return int(hit.sum())

    ra, rb = again(left_a, 0), again(left_b, 1)
    return p, {"antes": len(a), "depois": len(b), "pares": len(p), "repetidas_antes": ra, "repetidas_depois": rb,
               "so_antes": len(left_a) - ra, "so_depois": len(left_b) - rb}


def repeated(a: pd.DataFrame, b: pd.DataFrame, p: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Cada linha repetida de `pair`, com a linha da mesma pessoa no mesmo mercado (`outra`), o tipo e a chave que as liga.
    Repetida é a linha sem par cuja chave (id do cadastro, id da FotMob, nome e clube) é a de alguém já pareado: a pessoa tem uma linha só na
    outra versão e duas nesta. Não é temporada nem partida: o mercado tem uma linha por atleta."""
    keys = [(f(a), f(b)) for f in KEYS]
    out = {}
    for name, d, mine, side in (("antes", a, p["a"], 0), ("depois", b, p["b"], 1)):
        minutes, age = _num(d, "minutos_12m").fillna(0) > 0, _num(d, "idade")
        left, rows = d.index.difference(mine, sort=False), []
        owners = [{**dict(zip(kb.loc[p["b"]], mine)), **dict(zip(ka.loc[p["a"]], mine))} for ka, kb in keys]
        for i in left:
            hit = next(((o[k], by) for o, pair_, by in zip(owners, keys, KEY_NAMES) if (k := pair_[side].at[i]) and k in o), None)
            if hit is None:
                continue
            j, by = hit
            kind = (AGES if abs(age[i] - age[j]) > 2 else SPLIT if minutes[i] != minutes[j] else BOTH if minutes[i] else NEITHER)
            rows.append((i, j, kind, by))
        out[name] = pd.DataFrame(rows, columns=["linha", "outra", "tipo", "chave"])
    return out


def lost_ratings(a: pd.DataFrame, b: pd.DataFrame, p: pd.DataFrame, again: pd.DataFrame) -> pd.DataFrame:
    """Quem tinha nota do Scout e ficou sem, e por quê. `again` = as linhas repetidas de depois (`repeated`)."""
    qa, qb, ma, mb = (_num(d, c) for c in ("qualidade", "minutos_12m") for d in (a, b))
    twins = again.groupby("outra")["linha"].agg(list).to_dict() if len(again) else {}
    rows = []
    for i, j in p[["a", "b"]].itertuples(index=False):
        if pd.isna(qa[i]) or pd.notna(qb[j]):
            continue
        has = mb[j] > 0
        if not has and any(mb[t] > 0 for t in twins.get(j, [])):
            why = ELSEWHERE
        elif not has:
            why = NO_MINUTES if ma[i] > 0 else ZERO
        else:
            why = UNRATED if str(b.at[j, "papel"] or "").strip() not in ("", "nan", "None") else NO_ROLE
        rows.append((i, j, why))
    return pd.DataFrame(rows, columns=["a", "b", "motivo"])


LAYERS = (("modelo", "modelo"), ("ajuste_brasil", "ajuste do Brasil"), ("faixa_da_liga", "colocação na própria liga"), ("so_base", "só jogos de base"),
          ("estimada_pela_base", "estimada pela seleção de base"), ("ancora_referencia", "referência do dono"), ("fase_recente", "fase recente"))
PARTS = (("clube", "clube"), ("clube_liga", "liga"), ("papel", "função"), ("idade", "idade"), ("minutos_12m", "minutos no ano"), ("jogos_12m", "jogos no ano"),
         ("rating_12m", "nota média dos jogos"), ("ovr_reputacao", "reputação (0–100)"), ("ovr_desempenho", "desempenho na função (0–100)"),
         ("ovr_nota_fotmob", "nota dos jogos ajustada pela liga (0–100)"), ("ovr_nivel", "nível do clube e da liga (0–100)"),
         ("ovr_disponibilidade", "disponibilidade (0–100)"), ("selecao_principal_jogos", "jogos pela seleção"),
         ("historico_ambiguo", "homônimos no cadastro sem prova de quem jogou"), ("sem_cadastro_mercado", "linha só com os jogos, sem cadastro"),
         ("identidade_a_confirmar", "identidade a confirmar"), ("fonte_clube_observado", "de onde vem o clube"), ("ultimo_jogo", "último jogo"))

SUMS = tuple((f"conta_{a}_{k}", f"conta: {b} {label}") for k, label in (("reputacao", "da reputação"), ("desempenho", "do desempenho"),
             ("nota_dos_jogos", "da nota dos jogos"), ("nivel", "do nível")) for a, b in (("desvio", "desvio"), ("peso", "peso (%)"))) + (
    ("conta_soma", "conta: soma ponderada"), ("conta_regua", "conta: na régua da posição, com minutos e idade"),
    ("conta_correcao", "conta: correção aprendida nas referências"), ("conta_colocacao", "conta: colocação no mercado"))


def _cell(r: Dict[str, Any], c: str) -> str:
    v = r.get(c)
    if v is None or (isinstance(v, float) and np.isnan(v)) or str(v).strip() in ("", "nan", "None", "<NA>"):
        return "sem dado"
    return f"{v:g}" if isinstance(v, (int, float, np.number)) else str(v)


def case_files(a: pd.DataFrame, b: pd.DataFrame, names: Sequence[str]) -> List[str]:
    """Ficha de cada atleta pedido ("Nome" ou "Nome|Clube"), antes e depois: os dados da nota, o que falta e a nota depois de cada camada. Com
    nomes (artefato de 1 dia) e sem o valor de mercado: só se ele existe."""
    L: List[str] = []
    for ask in names:
        name, _, club = ask.partition("|")
        L += ["", f"### {ask}", "", "| | antes | depois |", "|---|---|---|"]
        found = []
        for d in (a, b):
            hit = d[d["_core"].astype(str).eq(player_core(name)) | d["nome"].astype(str).map(player_core).eq(player_core(name))]
            if "apelidos_core" in d and hit.empty:
                hit = d[d["apelidos_core"].fillna("").astype(str).map(lambda s: player_core(name) in s.split("|"))]
            if club:
                hit = hit[hit["clube"].fillna("").astype(str).map(team_core).str.contains(team_core(club), regex=False)]
            hit = hit.assign(_m=_num(hit, "minutos_12m").fillna(-1)).sort_values("_m", ascending=False, kind="stable")
            found.append((hit.iloc[0].to_dict() if len(hit) else {}, len(hit)))
        (x, nx), (y, ny) = found
        L.append(f"| linhas com esse nome | {nx} | {ny} |")
        if not x and not y:
            continue
        L += [f"| {label} | {_cell(x, c)} | {_cell(y, c)} |" for c, label in PARTS]
        has = lambda r: "sem dado" if _cell(r, "valor_mercado_eur") == "sem dado" else "tem"
        L.append(f"| valor de mercado | {has(x)} | {has(y)} |")
        L += [f"| {label} | {_cell(x, c)} | {_cell(y, c)} |" for c, label in SUMS if c in a or c in b]
        L += [f"| nota: {label} | {_cell(x, 'camada_' + k)} | {_cell(y, 'camada_' + k)} |" for k, label in LAYERS]
        L += [f"| **{label}** | {_cell(x, c)} | {_cell(y, c)} |" for c, label in (("qualidade", "nota do Scout"), ("potencial", "potencial"))]
    return L


def split_people(a: pd.DataFrame, b: pd.DataFrame, p: pd.DataFrame, n: int = 1000) -> List[str]:
    """As linhas repetidas de depois e as notas perdidas, uma a uma (com nomes: só no artefato de 1 dia)."""
    again, mb = repeated(a, b, p)["depois"], _num(b, "minutos_12m")
    mins = lambda j: f"{mb[j]:g} min" if mb[j] > 0 else "sem minutos"
    who = lambda j: f"{b.at[j, 'nome']} ({b.at[j, 'clube']}, {mins(j)})"
    why, qa = lost_ratings(a, b, p, again), _num(a, "qualidade")
    L = ["## Linhas repetidas da mesma pessoa, depois"]
    L += [f"- {r.tipo} · mesmo {r.chave}: {who(r.linha)} e {who(r.outra)}" for r in again.sort_values(["tipo", "linha"]).head(n).itertuples()]
    L += ["", "## Quem perdeu a nota do Scout"]
    L += [f"- {r.motivo}: {who(r.b)}, tinha {qa[r.a]:g}" for r in why.sort_values(["motivo", "b"]).head(n).itertuples()]
    return L


def shift(x: pd.Series, y: pd.Series) -> Dict[str, Any]:
    """Quanto um número mudou entre pares (mesma posição). Ganhar ou perder o número é contado à parte: não é mudança de zero."""
    x, y = pd.to_numeric(pd.Series(np.asarray(x)), errors="coerce"), pd.to_numeric(pd.Series(np.asarray(y)), errors="coerce")
    d = (y - x).dropna()
    q = (lambda p: round(float(d.quantile(p)), 2)) if len(d) else (lambda p: None)
    return {"n": len(d), "mediana": q(.5), "p10": q(.1), "p90": q(.9), "mudou": {str(s): int((d.abs() >= s).sum()) for s in STEPS},
            "ganhou": int((x.isna() & y.notna()).sum()), "perdeu": int((x.notna() & y.isna()).sum())}


def top(a: pd.DataFrame, b: pd.DataFrame, p: pd.DataFrame, col: str, ks: Sequence[int] = TOPS) -> Dict[str, List[int]]:
    """Dos k primeiros de antes, quantos continuam entre os k primeiros (empate na nota do último: entram todos os empatados)."""
    to = dict(zip(p["a"], p["b"]))
    out = {}
    for k in ks:
        va, vb = _num(a, col).dropna(), _num(b, col).dropna()
        if va.empty or vb.empty:
            continue
        first = va.sort_values(ascending=False, kind="stable").index[:k]
        cut = vb.nlargest(min(k, len(vb))).min()
        out[str(k)] = [sum(vb.get(to.get(i), -np.inf) >= cut for i in first), len(first)]
    return out


def _same(p: Dict[str, Any], q: Dict[str, Any]) -> bool:
    for k in ("tm", "fm"):
        if p.get(k) and q.get(k):
            if int(p[k]) == int(q[k]):
                return True
            if k == "tm":                                    # dois cadastros diferentes são duas pessoas… salvo o mesmo id na FotMob
                continue
            return False
    if p.get("tm") and q.get("tm"):
        return False
    return p.get("nome") == q.get("nome") and team_core(str(p.get("clube") or "")) == team_core(str(q.get("clube") or ""))


def lists(a: Dict[str, Dict[str, List[Dict]]], b: Dict[str, Dict[str, List[Dict]]]) -> Dict[str, Dict[str, int]]:
    """Por motor, nas mesmas buscas: nomes que ficam, entram e saem quando só as notas mudam."""
    out: Dict[str, Dict[str, int]] = {}
    for cell in a:
        for m in a[cell]:
            if cell not in b or m not in b[cell]:
                continue
            x, y = a[cell][m], b[cell][m]
            both = sum(any(_same(p, q) for q in y) for p in x)
            r = out.setdefault(m, {k: 0 for k in ("buscas", "iguais", "antes", "depois", "em_comum", "entram", "saem")})
            for k, v in (("buscas", 1), ("iguais", int(both == len(x) == len(y))), ("antes", len(x)), ("depois", len(y)), ("em_comum", both),
                         ("entram", len(y) - both), ("saem", len(x) - both)):
                r[k] += v
    return out


def levels(a: Sequence[Dict], b: Sequence[Dict]) -> Dict[str, Dict[str, List]]:
    """Nível de cada competição: a estimativa prévia, o que foi usado (aprendido quando há pares) e quantos jogadores ligam as réguas."""
    x, y = ({r["comp"]: r for r in rows or []} for rows in (a, b))
    get = lambda c, k: [d.get(c, {}).get(k) for d in (x, y)]
    return {c: {"previo": get(c, "nivel_previo"), "usado": get(c, "nivel"), "pares": get(c, "pares")} for c in sorted(set(x) | set(y))}


def rankings(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    """As avaliações dos Rankings: tamanho, cobertura da função e da nota, estabilidade entre metades e mudança de quem tem par."""
    da, db = a["jogadores"], b["jogadores"]
    both = lambda f: [f(da), f(db)]
    fam = lambda d: d["family"].fillna("").astype(str) if "family" in d else pd.Series("", index=d.index)
    rated = lambda d: _num(d, "geral_entre_ligas").notna()
    out: Dict[str, Any] = {
        "linhas": both(len), "atletas": both(lambda d: int(d["core"].nunique())), "minutos": both(lambda d: int(_num(d, "minutes").sum())),
        "jogos": [a.get("jogos"), b.get("jogos")], "com_funcao": both(lambda d: int(fam(d).ne("").sum())), "com_nota": both(lambda d: int(rated(d).sum())),
        "com_900_min": both(lambda d: int((_num(d, "minutes") >= 900).sum()))}
    va, vb = a.get("validacao") or {}, b.get("validacao") or {}
    out["estabilidade"] = [{"r": v.get("estabilidade_turnos"), "n": v.get("estabilidade_n")} for v in (va, vb)]
    pa, pb = va.get("estabilidade_por_familia") or {}, vb.get("estabilidade_por_familia") or {}
    names = sorted((set(fam(da)) | set(fam(db)) | set(pa) | set(pb)) - {""})
    out["familias"] = {f: {"com_nota": [int((rated(da) & fam(da).eq(f)).sum()), int((rated(db) & fam(db).eq(f)).sum())],
                           "estabilidade": [pa.get(f), pb.get(f)]} for f in names}
    one = lambda d: d[~d.duplicated(["core", "comp"], keep=False)].set_index(["core", "comp"])["geral_entre_ligas"]
    m = pd.concat([one(da).rename("x"), one(db).rename("y")], axis=1, join="inner")
    out["nota"] = shift(m["x"], m["y"])
    full = m.dropna()
    out["ordem"] = round(float(full["x"].rank().corr(full["y"].rank())), 3) if len(full) >= 20 else None
    out["niveis"] = levels(a.get("niveis"), b.get("niveis"))
    return out


def _clubless(d: pd.DataFrame) -> int:
    """Linhas do mercado sem clube, ou com uma seleção no lugar dele."""
    from src.squad.planner import national_team_key

    club = d["clube"].fillna("").astype(str).str.strip() if "clube" in d else pd.Series("", index=d.index)
    odd = {c for c in club.unique() if c in ("", "None", "nan") or national_team_key(c)}
    return int(club.isin(odd).sum())


def scout(a: pd.DataFrame, b: pd.DataFrame) -> Dict[str, Any]:
    p, n = pair(a, b)
    x, y = a.loc[p["a"]], b.loc[p["b"]]
    out: Dict[str, Any] = {"linhas": n, "topo": top(a, b, p, "qualidade"), "sem_clube": [_clubless(a), _clubless(b)]}
    out["colunas"] = {c: shift(_num(x, c), _num(y, c)) for c, _ in COLUMNS}
    again = repeated(a, b, p)
    out["repetidas"] = {k: {str(t): int(m) for t, m in v["tipo"].value_counts().items()} for k, v in again.items()}
    out["perdas"] = {str(t): int(m) for t, m in lost_ratings(a, b, p, again["depois"])["motivo"].value_counts().items()}
    q = pd.DataFrame({"x": _num(x, "qualidade").to_numpy(), "y": _num(y, "qualidade").to_numpy(), "papel": y["papel"].fillna("").astype(str).to_numpy()})
    from src.scout.overall import FAMILY

    out["familias"] = {f: shift(g["x"], g["y"]) for f, g in q.groupby(q["papel"].map(FAMILY).fillna("")) if f}
    full = q.dropna(subset=["x", "y"])
    out["ordem"] = round(float(full["x"].rank().corr(full["y"].rank())), 3) if len(full) >= 20 else None
    out["o_que_mudou"] = causes(a, b, p)
    ca, cb = (_num(d, "selecao_principal_jogos").fillna(0).to_numpy() for d in (x, y))
    both = (ca > 0) & (cb > 0)
    out["selecao"] = {"pares": int(both.sum()), "igual": int((ca == cb)[both].sum()), "menos": int((cb < ca)[both].sum()), "mais": int((cb > ca)[both].sum()),
                      "ganha": int(((ca == 0) & (cb > 0)).sum()), "perde": int(((ca > 0) & (cb == 0)).sum())}
    ma, mb = _num(x, "minutos_12m").to_numpy(), _num(y, "minutos_12m").to_numpy()
    ok = (ma > 0) & (mb > 0)
    ratio = mb[ok] / ma[ok]
    out["minutos"] = {"n": int(ok.sum()), "iguais": int((np.abs(ratio - 1) < .02).sum()), "caem_para_metade": int((ratio < .6).sum()),
                      "caem": int(((ratio >= .6) & (ratio <= .98)).sum()), "sobem": int((ratio >= 1.02).sum())}
    return out


def changed(x: pd.DataFrame, y: pd.DataFrame) -> Dict[str, pd.Series]:
    """O que mudou em cada par (linhas na mesma ordem), entre os ingredientes da nota que a fotografia guarda. "" = igual. A base é a mesma nas duas
    versões: valor de mercado e idade só mudam quando muda o cadastro ligado à pessoa. O valor nunca é escrito."""
    blank = pd.Series("", index=x.index)
    text = lambda d, c: d[c].fillna("").astype(str).str.strip() if c in d else blank
    num = lambda c: (_num(x, c), _num(y, c)) if c in x and c in y else (blank.map(lambda _: np.nan),) * 2
    g = lambda v: "—" if pd.isna(v) else f"{v:g}"

    def words(c: str) -> pd.Series:
        u, v = text(x, c), text(y, c)
        return (u.where(u.ne(""), "—") + " → " + v.where(v.ne(""), "—")).where(u.ne(v), "")

    def numbers(c: str, step: float, ratio: bool = False) -> pd.Series:
        u, v = num(c)
        far = (v / u.where(u > 0) - 1).abs() > step if ratio else (v - u).abs() >= step
        return pd.Series([f"{g(i)} → {g(j)}" for i, j in zip(u, v)], index=x.index).where(far | u.notna().ne(v.notna()), "")

    u, v = (s.where(s > 0) for s in num("valor_mercado_eur"))
    value = pd.Series(np.select([u.notna() & v.isna(), u.isna() & v.notna(), (v / u - 1).abs() > .01], ["(tinha → não tem)", "(não tinha → tem)", "(de outro cadastro)"], ""), index=x.index)
    return {"clube": words("clube"), "liga": words("clube_liga"), "função": words("papel"), "idade": numbers("idade", 1), "valor de mercado": value,
            "minutos": numbers("minutos_12m", .02, ratio=True), "nota dos jogos": numbers("rating_12m", .1), "desempenho na função": numbers("ovr_desempenho", 10),
            "nível": numbers("ovr_nivel", 3), "jogos pela seleção": numbers("selecao_principal_jogos", 1)}


def causes(a: pd.DataFrame, b: pd.DataFrame, p: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """Entre quem subiu ou desceu `FAR` pontos ou mais: em quantos cada ingrediente mudou (um atleta pode contar em vários)."""
    x, y = a.loc[p["a"]].reset_index(drop=True), b.loc[p["b"]].reset_index(drop=True)
    d, what = _num(y, "qualidade") - _num(x, "qualidade"), changed(x, y)
    hit = pd.DataFrame({k: v.ne("") for k, v in what.items()})
    hit["nada dele"] = ~hit.any(axis=1)
    return {k: {"n": int(m.sum()), "o_que": {c: int(n) for c, n in hit[m].sum().items() if n}} for k, m in (("descem", d <= -FAR), ("sobem", d >= FAR))}


def compare(before: tuple, after: tuple) -> Dict[str, Any]:
    """`before`/`after`: (mercado do Scout, avaliações dos Rankings, listas dos motores)."""
    if any(not isinstance(x[0], pd.DataFrame) or x[0].empty for x in (before, after)):
        raise ValueError("mercado do Scout vazio: sem comparação (não são zero mudanças)")
    return {"scout": scout(before[0], after[0]), "rankings": rankings(before[1], after[1]), "motores": lists(before[2], after[2])}


def leaders(a: pd.DataFrame, b: pd.DataFrame, p: pd.DataFrame, n: int = 30) -> List[str]:
    """Os n primeiros do mercado em cada versão, com a colocação e a nota na outra (com nomes: só no artefato de 1 dia)."""
    qa, qb = _num(a, "qualidade"), _num(b, "qualidade")
    place = lambda q: q.rank(ascending=False, method="min")
    pa, pb, to = place(qa), place(qb), dict(zip(p["a"], p["b"]))
    back = {j: i for i, j in to.items()}
    out = []
    for label, other, d, q, q2, p2, link in (("antes", "depois", a, qa, qb, pb, to), ("depois", "antes", b, qb, qa, pa, back)):
        rows = []
        for k, i in enumerate(q.dropna().sort_values(ascending=False, kind="stable").index[:n], 1):
            j = link.get(i)
            where = f"{other} {int(p2[j])}.º, {q2[j]:g}" if j is not None and pd.notna(q2[j]) else f"{other} sem nota"
            rows.append(f"{k}. {d.at[i, 'nome']} {q[i]:g} ({where})")
        out.append(f"- {label}: " + " · ".join(rows))
    return out


def movers(a: pd.DataFrame, b: pd.DataFrame, p: pd.DataFrame, n: int = 40, min_minutes: float = 900) -> List[str]:
    """Quem mais subiu e quem mais caiu na nota do Scout (com nomes, sem valor de mercado: só no artefato de 1 dia)."""
    x, y = a.loc[p["a"]].reset_index(drop=True), b.loc[p["b"]].reset_index(drop=True)
    d = _num(y, "qualidade") - _num(x, "qualidade")
    d = d[(np.maximum(_num(x, "minutos_12m").fillna(0), _num(y, "minutos_12m").fillna(0)) >= min_minutes) & d.ne(0)].dropna()
    order = d.sort_values(kind="stable")
    v = lambda s, i: "—" if pd.isna(s[i]) else f"{s[i]:g}"
    qa, qb, ma, mb, ra, rb = (_num(t, c) for c in ("qualidade", "minutos_12m", "rating_12m") for t in (x, y))
    line = lambda i: (f"- {y.at[i, 'nome']} ({y.at[i, 'clube']}, {y.at[i, 'papel']}): nota {v(qa, i)} → {v(qb, i)} · minutos no ano {v(ma, i)} → "
                      f"{v(mb, i)} · nota dos jogos {v(ra, i)} → {v(rb, i)} · mudou: "
                      + ("; ".join(f"{k} {s[i]}" for k, s in what.items() if s[i] and k not in ("minutos", "nota dos jogos"))
                         or ("só minutos ou nota dos jogos" if what["minutos"][i] or what["nota dos jogos"][i] else "nada dele (só a régua)")))
    what = changed(x, y)
    up, down = order.index[::-1][:n], order.index[:n]
    return [line(i) for i in up if d[i] > 0] + [line(i) for i in down if d[i] < 0]


def lost(a: pd.DataFrame, b: pd.DataFrame, p: pd.DataFrame, n: int = 60) -> List[str]:
    """Quem tinha minutos no ano e ficou sem (com nomes: só no artefato de 1 dia). É o sinal de uma pessoa partida em duas; ao lado, quem é do
    mesmo clube, tem uma palavra do nome em comum e tem minutos."""
    ma, mb = _num(a, "minutos_12m"), _num(b, "minutos_12m")
    out = []
    gone = p[ma.reindex(p["a"]).notna().to_numpy() & mb.reindex(p["b"]).isna().to_numpy()]
    for i, j in sorted(zip(gone["a"], gone["b"]), key=lambda t: (-ma[t[0]], t[0]))[:n]:
        words = {w for w in player_core(str(b.at[j, "nome"])).split() if len(w) >= 3}
        near = [f"{b.at[k, 'nome']} {mb[k]:g}" for k in b.index[b["clube"].eq(b.at[j, "clube"]) & mb.notna()] if k != j and words & set(player_core(str(b.at[k, "nome"])).split())]
        out.append(f"- {b.at[j, 'nome']} ({b.at[j, 'clube']}): {ma[i]:g} → sem minutos; no mesmo clube: {', '.join(near) or 'ninguém parecido'}")
    return out


# ------------------------------------------------------------------------------------------------------------- texto
_i = lambda v: "—" if pd.isna(v) else f"{int(v):,}".replace(",", ".")
_x = lambda v: "—" if pd.isna(v) else f"{v:g}".replace(".", ",")
_of = lambda a, b: f"{_i(a)} de {_i(b)}" + (f" ({100 * a / b:.0f}%)" if b else "")


def to_md(s: Dict[str, Any]) -> str:
    r, c, m = s["rankings"], s["scout"], s["motores"]
    row = lambda name, v, f=_i: f"| {name} | {f(v[0])} | {f(v[1])} |"
    L = ["#### Rankings (avaliação por jogador e competição)", "", "| | antes | depois |", "|---|---|---|",
         row("partidas", r["jogos"]), row("linhas (jogador × competição × clube)", r["linhas"]), row("nomes de atleta", r["atletas"]),
         row("minutos somados", r["minutos"]), row("linhas com função", r["com_funcao"]), row("linhas com 900+ minutos", r["com_900_min"]),
         row("linhas com a nota geral entre ligas", r["com_nota"]),
         row("estabilidade entre metades (ρ, n)", r["estabilidade"], lambda v: f"{_x(v['r'])} (n={_i(v['n'])})"), "",
         "| função | com nota antes | depois | estabilidade antes | depois |", "|---|---|---|---|---|"]
    st = lambda v: "—" if not v else f"{_x(v['r'])} (n={_i(v['n'])})"
    L += [f"| {FAMILIES.get(f, f)} | {_i(v['com_nota'][0])} | {_i(v['com_nota'][1])} | {st(v['estabilidade'][0])} | {st(v['estabilidade'][1])} |"
          for f, v in r["familias"].items()]
    moved = lambda v: f"mediana {_x(v['mediana'])}, 80% entre {_x(v['p10'])} e {_x(v['p90'])}; mudou 3+ em {_of(v['mudou']['3'], v['n'])}, 5+ em {_of(v['mudou']['5'], v['n'])}"
    L += ["", f"Nota geral de quem tem uma linha só nos dois: {moved(r['nota'])}; ganhou nota {_i(r['nota']['ganhou'])}, perdeu {_i(r['nota']['perdeu'])}. "
              f"Ordem dos jogadores: ρ {_x(r['ordem'])}.", ""]
    both = {c: v for c, v in r["niveis"].items() if None not in v["usado"]}
    far = sorted((c for c, v in both.items() if abs(v["usado"][1] - v["usado"][0]) >= .03 or abs(v["previo"][1] - v["previo"][0]) >= .03),
                 key=lambda c: -abs(both[c]["usado"][1] - both[c]["usado"][0]))
    if both:
        L += [f"Nível das competições (0 a 1): {_i(len(both))} competições nos dois; {_i(len(far))} mudaram 0,03 ou mais na estimativa prévia ou no "
              "nível usado.", ""]
    if far:
        go = lambda v, f=_x: f"{f(v[0])} → {f(v[1])}"
        L += ["| competição | estimativa prévia | nível usado | jogadores que ligam as réguas |", "|---|---|---|---|"]
        L += [f"| {c} | {go(both[c]['previo'])} | {go(both[c]['usado'])} | {go(both[c]['pares'], _i)} |" for c in far] + [""]
    L += [
          "#### Mercado do Scout", "",
          "{antes} linhas antes, {depois} depois; {pares} com par. Linhas repetidas da mesma pessoa: {repetidas_antes} antes, {repetidas_depois} "
          "depois. Sem par: {so_antes} só antes, {so_depois} só depois.".format(**{k: _i(v) for k, v in c["linhas"].items()})
          + " Sem clube, ou com uma seleção no lugar do clube: {} antes, {} depois.".format(*map(_i, c["sem_clube"])), "",
          "| número | pares | mediana da mudança | 80% entre | mudou 1+ | 3+ | 5+ | ganhou | perdeu |", "|---|---|---|---|---|---|---|---|---|"]
    names = dict(COLUMNS)
    line = lambda n, v: (f"| {n} | {_i(v['n'])} | {_x(v['mediana'])} | {_x(v['p10'])} e {_x(v['p90'])} | {_of(v['mudou']['1'], v['n'])} | "
                         f"{_of(v['mudou']['3'], v['n'])} | {_of(v['mudou']['5'], v['n'])} | {_i(v['ganhou'])} | {_i(v['perdeu'])} |")
    L += [line(names[k], v) for k, v in c["colunas"].items()] + [line(f"nota do Scout · {FAMILIES.get(f, f)}", v) for f, v in c["familias"].items()]
    rep, gone = c["repetidas"], c["perdas"]
    kinds = [k for k in (SPLIT, BOTH, NEITHER, AGES) if rep["antes"].get(k) or rep["depois"].get(k)]
    if kinds:
        L += ["", "Linhas repetidas, por tipo:", "", "| tipo | antes | depois |", "|---|---|---|"]
        L += [f"| {k} | {_i(rep['antes'].get(k, 0))} | {_i(rep['depois'].get(k, 0))} |" for k in kinds]
    if gone:
        L += ["", f"Por que {_i(sum(gone.values()))} atletas com nota antes ficaram sem: " + "; ".join(f"{k}: {_i(gone[k])}" for k in (ELSEWHERE, NO_MINUTES, ZERO, NO_ROLE, UNRATED)
                                                                                                     if gone.get(k)) + "."]
    w, why, t = c["minutos"], c["o_que_mudou"], c["selecao"]
    if why["descem"]["n"] or why["sobem"]["n"]:
        cell = lambda k, side: _of(why[side]["o_que"][k], why[side]["n"]) if why[side]["o_que"].get(k) else "—"
        L += ["", f"O que mudou em quem desceu ou subiu {FAR} pontos ou mais (um atleta pode contar em várias linhas; \"nada dele\" = os números dele são "
                  "os mesmos e a régua, que é feita com todos, se moveu):", "", "| ingrediente | descem | sobem |", "|---|---|---|"]
        keys = sorted({*why["descem"]["o_que"], *why["sobem"]["o_que"]}, key=lambda k: -why["descem"]["o_que"].get(k, 0) - why["sobem"]["o_que"].get(k, 0))
        L += [f"| {k} | {cell(k, 'descem')} | {cell(k, 'sobem')} |" for k in keys]
    L += ["", f"Minutos no ano, de quem tem nos dois ({_i(w['n'])}): iguais {_of(w['iguais'], w['n'])}, caem para a metade ou quase "
              f"{_of(w['caem_para_metade'], w['n'])}, caem menos {_of(w['caem'], w['n'])}, sobem {_of(w['sobem'], w['n'])}.",
          f"Jogos pela seleção principal em três anos, de quem tem nos dois ({_i(t['pares'])}): iguais {_of(t['igual'], t['pares'])}, menos "
          f"{_of(t['menos'], t['pares'])}, mais {_of(t['mais'], t['pares'])}; passaram a ter {_i(t['ganha'])}, deixaram de ter {_i(t['perde'])}.",
          f"Ordem da nota do Scout: ρ {_x(c['ordem'])}. Continuam no topo: " + ", ".join(f"{a} dos {n} primeiros" for a, n in c["topo"].values()) + ".", "",
          "#### Listas dos 4 motores: mesma busca e mesmo código, só as notas mudam", "",
          "| motor | buscas | listas iguais | nomes antes | depois | em comum | entram | saem |", "|---|---|---|---|---|---|---|---|"]
    L += [f"| {ENGINES[k]} | {_i(v['buscas'])} | {_of(v['iguais'], v['buscas'])} | {_i(v['antes'])} | {_i(v['depois'])} | {_of(v['em_comum'], v['antes'])} | "
          f"{_i(v['entram'])} | {_i(v['saem'])} |" for k, v in m.items()]
    return "\n".join(L)
