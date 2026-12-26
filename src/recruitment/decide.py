"""
Rodada 29 — ÍNDICE DE RECOMENDAÇÃO CONTEXTUAL que não esconde as quatro dimensões.

    índice = Σ peso_d × valor_d  /  Σ peso_d (só das dimensões com valor)

* Os pesos dependem do OBJETIVO do perfil (agora / desenvolvimento / revenda) e da família da posição (`WEIGHTS`,
  `FAMILY_ADJ`). São PESOS EDITORIAIS: escritos à mão com a justificativa ao lado, ainda sem calibração histórica
  (não há na base um histórico de contratações com o desfecho para ajustar).
* Dimensão sem valor NÃO vira zero nem média: sai da conta e a confiança cai (ela vale 0 na confiança agregada).
* Confiança agregada = Σ peso_d × confiança_d. Ela NÃO mexe no índice; decide a FAIXA do ranking:
  "recomendável" (≥ 0,45) → "baixa confiança" → e quem não tem base (sem overall ou < 90 min) fica FORA do ranking,
  numa lista própria "sem base para recomendar". Assim um percentil alto em 120 minutos nunca chega ao topo.
* Sensibilidade: cada peso varia ±25% (renormalizado) e o ranking é refeito; cada linha diz a melhor e a pior posição.
* Votos 👍/👎 são NOTA HUMANA separada (coluna `nota_humana`, origem: você) e não entram em nada disto.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from src.recruitment import dimensions as Dm
from src.recruitment.profile import RISK_CEILING, TRAITS, SearchProfile
from src.scout.ordering import rank_by

DIM_LABEL = {"A": "Qualidade esportiva", "B": "Adequação tática", "C": "Potencial", "D": "Viabilidade"}
DIMS = ("A", "B", "C", "D")

# Pesos por objetivo — por quê:
#  agora           → render já: qualidade manda, encaixe na função logo atrás, viabilidade decide se acontece;
#                    potencial quase não importa para quem precisa jogar no próximo jogo.
#  desenvolvimento → crescer no clube: o potencial passa a mandar, mas sem qualidade mínima não joga para evoluir.
#  revenda         → valorizar e vender: potencial e viabilidade (comprar barato) mandam; função pesa pouco.
WEIGHTS: Dict[str, Dict[str, float]] = {
    "agora": {"A": .40, "B": .25, "C": .05, "D": .30},
    "desenvolvimento": {"A": .20, "B": .20, "C": .35, "D": .25},
    "revenda": {"A": .15, "B": .10, "C": .40, "D": .35},
}
# Ajuste por família da posição — por quê: a função do goleiro quase não é medida pelas fontes abertas (só defesas
# por 90 e passe), então a adequação tática pesa menos e a qualidade mais; no zagueiro, posicionamento sem bola não é
# medido (mesma lógica, mais branda).
FAMILY_ADJ: Dict[str, Dict[str, float]] = {"GK": {"A": +.10, "B": -.10}, "CB": {"A": +.05, "B": -.05}}
TIER_ORDER = {"recomendavel": 0, "baixa_confianca": 1}
TIER_LABEL = {"recomendavel": "Recomendável", "baixa_confianca": "Baixa confiança (dado fraco)",
              "sem_base": "Sem base para recomendar"}
CONF_RECOMMEND = .45
MIN_MINUTES_BASE = 90.0
SENS_FACTORS = (.75, 1.25)
BELOW_STARTER = 3.0


def weights_for(objective: str, position: str) -> Dict[str, float]:
    from src.scout.roles import family

    w = dict(WEIGHTS.get(objective) or WEIGHTS["agora"])
    for k, d in FAMILY_ADJ.get(family(position), {}).items():
        w[k] = max(0.0, w[k] + d)
    s = sum(w.values())
    return {k: v / s for k, v in w.items()}


def index_of(dims: Dict[str, Dict[str, Any]], w: Dict[str, float]) -> Tuple[Optional[float], Dict[str, float], List[str]]:
    """(índice, pontos por dimensão — somam o índice —, lacunas)."""
    have = {k: w[k] for k in DIMS if dims[k]["valor"] is not None and w[k] > 0}
    gaps = [k for k in DIMS if dims[k]["valor"] is None]
    if not have:
        return None, {}, gaps
    s = sum(have.values())
    pts = {k: have[k] / s * dims[k]["valor"] for k in have}
    return round(sum(pts.values()), 1), {k: round(v, 1) for k, v in pts.items()}, gaps


def confidence_of(dims: Dict[str, Dict[str, Any]], w: Dict[str, float]) -> float:
    return round(sum(w[k] * (dims[k]["confianca"] if dims[k]["valor"] is not None else 0.0) for k in DIMS), 2)


def person_key(row: Dict[str, Any]) -> str:
    """Mesma pessoa = mesmo pid (ou id da FotMob); sem id, nome normalizado + idade arredondada."""
    from src.data_lake.ids import player_core

    def _ok(v):
        return v is not None and not (isinstance(v, float) and np.isnan(v)) and str(v).strip() not in ("", "nan", "None")

    # auditoria r29: o id da FotMob vem ANTES do pid (duas linhas da mesma pessoa com pid diferente — "fm999" ×
    # "tm:5" — e o mesmo id da FotMob apareciam duas vezes); pid "fm<id>" é o mesmo id da FotMob.
    fid = row.get("fotmob_id")
    if _ok(fid):
        try:
            return f"fotmob:{int(float(fid))}"
        except (TypeError, ValueError):
            return f"fotmob:{str(fid).strip()}"
    pid = row.get("pid")
    if _ok(pid):
        s = str(pid).strip()
        if s.startswith("fm") and s[2:].isdigit():
            return f"fotmob:{int(s[2:])}"
        return f"pid:{s}"
    age = Dm._num(row.get("idade"))
    core = row.get("_core") or player_core(row.get("nome"))
    return f"nome:{core}|{'' if age is None else round(age)}"


def dedupe_people(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    d = df.copy()
    d["_pessoa"] = [person_key(r) for r in d.to_dict("records")]
    m = pd.to_numeric(d["minutos_12m"], errors="coerce") if "minutos_12m" in d else pd.Series(0.0, index=d.index)
    d["_m"] = m.fillna(-1)
    d = rank_by(d, "_m").drop_duplicates("_pessoa", keep="first")
    return d.drop(columns=["_m"])


def _traits_check(row: Dict[str, Any], refs, want: Sequence[str], forbid: Sequence[str]) -> Tuple[List[str], List[str]]:
    """(motivos de exclusão, características não verificáveis)."""
    from src.scout import roles as R

    fam = R.family(row.get("papel"))
    ds = R.dim_scores(R.metrics_from_row(row), refs.get(fam) or {}) if fam else {}
    out, unk = [], []

    def has(t):
        spec = TRAITS[t]
        d = ds.get(spec["dim"])
        if d is None:
            return None
        return d["pct"] >= spec["lim"] if spec["op"] == ">=" else d["pct"] <= spec["lim"]

    for t in want:
        h = has(t)
        if h is None:
            unk.append(t)
        elif not h:
            out.append(f"não tem a característica obrigatória '{t}'")
    for t in forbid:
        h = has(t)
        if h is None:
            unk.append(t)
        elif h:
            out.append(f"tem a característica proibida '{t}'")
    return out, unk


def _human_note(core: str, votes: Optional[Dict[str, Tuple[int, int]]]) -> str:
    from src.scout.engine import normalize_vote_counts

    up, down = normalize_vote_counts((votes or {}).get(core, (0, 0)))
    if not (up or down):
        return ""
    return f"👍 {up} · 👎 {down} (nota humana separada, origem: você — não entra no índice)"


def candidate_pool(universe: pd.DataFrame, profile: SearchProfile, buyer: Optional[Dict[str, Any]] = None,
                   limit: int = 300, trace: Optional[Any] = None,
                   nossos: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Pré-seleção vetorial (barata): posição compatível, fora do próprio clube, idade, verba grosseira, sem duplicata.
    `trace` (rodada 34, `scout.trace.Trace`): registro opcional de quem saiu em cada etapa, sem mudar nada.
    `nossos` (rodada 34): tira o elenco e os emprestados do clube (`scout.ownership`), que podem estar em outro clube no mercado."""
    from src.data_lake.ids import team_core
    from src.squad.formations import fit as pos_fit

    stats = {"universo": 0, "posicao": 0, "proprio_clube": 0, "idade": 0, "verba_grosseira": 0, "duplicados": 0,
             "fora_pre_selecao": 0}
    if universe is None or universe.empty or "papel" not in universe:
        return pd.DataFrame(), stats
    u = universe

    def gone(stage, before):
        if trace is not None:
            trace.drop(stage, before.index, u.index)

    if trace is not None:
        trace.start(u.index)
    stats["universo"] = len(u)
    ok = u["papel"].map(lambda p: pos_fit(profile.posicao, p) >= .60)
    stats["posicao"] = int((~ok).sum())
    u = u[ok]
    gone("posicao", universe)
    own = {team_core(x) for x in ([profile.clube] + list((buyer or {}).get("club_aliases") or [])) if x}
    if own and "clube" in u:
        mine = u["clube"].map(lambda x: team_core(str(x or ""))).isin(own)
        stats["proprio_clube"] = int(mine.sum())
        before, u = u, u[~mine]
        gone("proprio_clube", before)
    if nossos is not None:
        before, u = u, nossos(u)
        stats["proprio_clube"] += len(before) - len(u)
        gone("nosso_elenco", before)
    age = pd.to_numeric(u["idade"], errors="coerce") if "idade" in u else pd.Series(np.nan, index=u.index)
    bad = pd.Series(False, index=u.index)
    if profile.idade_min is not None:
        bad |= age.notna() & (age < profile.idade_min)
    if profile.idade_max is not None:
        bad |= age.notna() & (age > profile.idade_max)
    stats["idade"] = int(bad.sum())
    before, u = u, u[~bad]
    gone("idade", before)
    if profile.orcamento_eur and profile.negociacao == "compra" and "valor_mercado_eur" in u:
        # o menor fator de preço do Scout é 0,28 (contrato perto do fim) → acima de 1,2 / 0,28 da verba não cabe nunca
        mv = pd.to_numeric(u["valor_mercado_eur"], errors="coerce")
        far = mv.notna() & (mv > profile.orcamento_eur * Dm.BUDGET_HARD_CAP / .28)
        stats["verba_grosseira"] = int(far.sum())
        before, u = u, u[~far]
        gone("preco", before)
    n0 = len(u)
    before, u = u, dedupe_people(u)
    gone("mesma_pessoa", before)
    stats["duplicados"] = n0 - len(u)
    q = pd.to_numeric(u["qualidade"], errors="coerce") if "qualidade" in u else pd.Series(np.nan, index=u.index)
    p = pd.to_numeric(u["potencial"], errors="coerce") if "potencial" in u else pd.Series(np.nan, index=u.index)
    key = q.fillna(0) if profile.objetivo == "agora" else pd.concat([q, p], axis=1).max(axis=1).fillna(0)
    # auditoria r29: o corte da pré-seleção é por overall/potencial, ANTES do encaixe na função — quem encaixa bem mas
    # tem overall menor pode ficar de fora; a contagem é dita na tela (nunca um corte calado)
    stats["fora_pre_selecao"] = max(0, len(u) - int(limit))
    before, u = u, rank_by(u.assign(_pre=key.values), "_pre").head(limit).drop(columns=["_pre"])   # r34: desempate declarado
    gone("pre_selecao", before)
    return u, stats


def evaluate(universe: pd.DataFrame, profile: SearchProfile, buyer: Optional[Dict[str, Any]] = None,
             buyer_country: str = "", roster: Optional[pd.DataFrame] = None,
             votes: Optional[Dict[str, Tuple[int, int]]] = None, refs=None, limit: int = 300,
             competition: str = "", buyer_league: str = "", trace: Optional[Any] = None,
             nossos: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> Dict[str, Any]:
    """Avalia os candidatos do perfil. Devolve ranking, fora do perfil, sem base, sensibilidade e o que foi usado."""
    from src.scout import roles as R

    errs = profile.validate()
    empty = {"ranking": pd.DataFrame(), "fora_do_perfil": pd.DataFrame(), "sem_base": pd.DataFrame(),
             "pesos": {}, "filtros": {}, "erros": errs, "sensibilidade": {}}
    if errs:
        return empty
    if refs is None:
        refs = R.reference(universe) if universe is not None and not universe.empty else {}
    w = weights_for(profile.objetivo, profile.posicao)
    pool, stats = candidate_pool(universe, profile, buyer, limit, trace, nossos)
    starter_q = None
    if roster is not None and not roster.empty and "papel" in roster and "qualidade" in roster:
        from src.squad.formations import fit as pos_fit

        same = roster[roster["papel"].map(lambda p: pos_fit(profile.posicao, p) >= .8)]
        qq = pd.to_numeric(same["qualidade"], errors="coerce").dropna()
        starter_q = float(qq.max()) if not qq.empty else None
    rows, out_rows, nobase = [], [], []
    ceiling = RISK_CEILING.get(profile.risco, 1.0)
    for line, c in zip(pool.index, pool.to_dict("records")):
        A = Dm.quality(c, refs, profile.funcao)
        B = Dm.tactical(c, refs, profile.posicao, profile.funcao)
        C = Dm.potential(c)
        D = Dm.viability(c, buyer or {}, buyer_country, profile.negociacao, profile.orcamento_eur, competition)
        dims = {"A": A, "B": B, "C": C, "D": D}
        idx, pts, gaps = index_of(dims, w)
        conf = confidence_of(dims, w)
        rk = Dm.risk(dims, w)
        mins = Dm.minutes(c)
        base = {"nome": c.get("nome"), "_core": c.get("_core"), "pessoa": c.get("_pessoa") or person_key(c),
                "papel": c.get("papel"), "idade": c.get("idade"), "clube": c.get("clube"),
                "liga": c.get("clube_liga") or c.get("liga"), "nacionalidade": c.get("nacionalidade"),
                "minutos_12m": mins, "qualidade_scout": Dm._num(c.get("qualidade")),
                "potencial_scout": Dm._num(c.get("potencial")),
                **{f"dim_{k}": dims[k]["valor"] for k in DIMS}, **{f"conf_{k}": dims[k]["confianca"] for k in DIMS},
                "indice": idx, "pontos": pts, "lacunas": [DIM_LABEL[g] for g in gaps], "confianca": conf, "risco": rk,
                "dimensoes": dims, "preco": D.get("preco") or {}, "aceitacao": Dm.acceptance(c, buyer_country,
                                                                                               buyer_league, D.get("mercado")),
                "disponibilidade": Dm.availability(c), "nota_humana": _human_note(str(c.get("_core") or ""), votes),
                "avisos": [], **({"_linha": line} if trace is not None else {})}
        if A["valor"] is None or mins is None or mins < MIN_MINUTES_BASE:
            base["faixa"] = "sem_base"
            base["motivo_sem_base"] = ("sem overall no Scout" if A["valor"] is None else
                                       "minutagem desconhecida" if mins is None else
                                       f"só {mins:.0f} min no ano (mínimo {MIN_MINUTES_BASE:.0f})")
            if trace is not None:
                trace.out("sem_nota" if A["valor"] is None else "amostra", [line], base["motivo_sem_base"])
            nobase.append(base)
            continue
        why_out: List[str] = []
        stage_out: List[str] = []                        # a etapa de cada motivo, na mesma ordem (só para o registro)
        ratio = D.get("razao_verba")
        if ratio is not None and ratio > Dm.BUDGET_HARD_CAP:
            why_out.append(f"preço-base estimado {ratio:.0%} da verba (acima de {Dm.BUDGET_HARD_CAP:.0%})")
            stage_out.append("preco")
        if "fim de contrato não confirmado" in (base["preco"].get("avisos") or []):
            why_out.append("fim de contrato não confirmado")
            stage_out.append("contrato")
        if (profile.idade_min is not None or profile.idade_max is not None) and Dm._num(c.get("idade")) is None:
            # auditoria r29: idade desconhecida passa pelo filtro (não vira exclusão), mas nunca calada
            base["avisos"].append("idade desconhecida: o filtro de idade não pôde ser conferido")
        t_out, t_unk = _traits_check(c, refs, profile.obrigatorias, profile.proibidas)
        why_out += t_out
        stage_out += ["caracteristicas"] * len(t_out)
        if t_unk:
            base["avisos"].append("não verificável pelos números: " + ", ".join(t_unk))
        if profile.papel_no_elenco == "titular" and starter_q is not None and A["valor"] < starter_q - BELOW_STARTER:
            why_out.append(f"qualidade {A['valor']:.0f} abaixo do titular atual ({starter_q:.0f}) — não é para titular")
            stage_out.append("nivel")
        if rk > ceiling:
            why_out.append(f"risco {rk:.2f} acima do aceitável ({profile.risco})")
            stage_out.append("risco")
        if (profile.salario_max_eur or profile.salario_min_eur) and base["preco"].get("salario") == "indeterminado":
            base["avisos"].append("faixa salarial não conferida: salário indeterminado")
        if why_out:
            base["faixa"] = "fora_do_perfil"
            base["motivo_fora"] = "; ".join(why_out)
            if trace is not None:
                trace.out(stage_out[0], [line], base["motivo_fora"])
            out_rows.append(base)
            continue
        base["faixa"] = "recomendavel" if conf >= CONF_RECOMMEND else "baixa_confianca"
        rows.append(base)
    ranked = pd.DataFrame(rows)
    sens = {}
    if not ranked.empty:
        ranked["_t"] = ranked["faixa"].map(TIER_ORDER)
        ranked = ranked.sort_values(["_t", "indice"], ascending=[True, False]).drop(columns=["_t"]).reset_index(drop=True)
        ranked["posicao_ranking"] = np.arange(1, len(ranked) + 1)
        ranked, sens = sensitivity(ranked, w)
        ranked["por_que"] = explain_positions(ranked)
        if trace is not None:
            trace.ordem = ranked["_linha"].tolist()
            ranked = ranked.drop(columns=["_linha"])
    if trace is not None:
        for r in out_rows + nobase:
            r.pop("_linha", None)
    return {"ranking": ranked, "fora_do_perfil": pd.DataFrame(out_rows), "sem_base": pd.DataFrame(nobase),
            "pesos": w, "filtros": stats, "erros": [], "sensibilidade": sens, "titular_atual": starter_q}


def _rank_with(ranked: pd.DataFrame, w: Dict[str, float]) -> pd.Series:
    idx = [index_of(d, w)[0] for d in ranked["dimensoes"]]
    tmp = pd.DataFrame({"t": ranked["faixa"].map(TIER_ORDER), "i": idx}, index=ranked.index)
    order = tmp.sort_values(["t", "i"], ascending=[True, False]).index
    return pd.Series(np.arange(1, len(order) + 1), index=order).reindex(ranked.index)


def sensitivity(ranked: pd.DataFrame, w: Dict[str, float], top: int = 5) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Cada peso ×0,75 e ×1,25 (renormalizado): melhor/pior posição de cada linha e se o top muda."""
    base_rank = ranked["posicao_ranking"]
    ranks = {}
    for k in DIMS:
        for f in SENS_FACTORS:
            w2 = dict(w)
            w2[k] = w[k] * f
            s = sum(w2.values())
            w2 = {kk: v / s for kk, v in w2.items()}
            ranks[f"{k}×{f:g}"] = _rank_with(ranked, w2)
    R_ = pd.DataFrame(ranks)
    r = ranked.copy()
    r["rank_melhor"] = R_.min(axis=1).astype(int)
    r["rank_pior"] = R_.max(axis=1).astype(int)
    r["estavel"] = (r["rank_pior"] - r["rank_melhor"]) <= 1
    top_base = set(base_rank[base_rank <= top].index)
    changes = [name for name, col in R_.items() if set(col[col <= top].index) != top_base]
    leader = int(base_rank.idxmin())
    leader_changes = [name for name, col in R_.items() if int(col.idxmin()) != leader]
    return r, {"cenarios": list(R_.columns), "top": top, "top_muda_em": changes, "lider_muda_em": leader_changes,
               "texto": ("O líder e o top %d não mudam com nenhum peso ±25%%." % top if not changes and not leader_changes
                         else ("O líder muda em: " + ", ".join(leader_changes) + ". " if leader_changes else "")
                         + ("O top %d muda em: %s." % (top, ", ".join(changes)) if changes else ""))}


def explain_positions(ranked: pd.DataFrame) -> List[str]:
    out = []
    recs = ranked.to_dict("records")
    for i, r in enumerate(recs):
        pts = r.get("pontos") or {}
        txt = f"{i + 1}º ({TIER_LABEL.get(r['faixa'], r['faixa'])}): índice {r['indice']:.1f}"
        if pts:
            k = max(pts, key=pts.get)
            txt += f", quem mais soma é {DIM_LABEL[k].lower()} ({pts[k]:.1f} pts)"
        if r.get("lacunas"):
            txt += "; sem valor em " + ", ".join(x.lower() for x in r["lacunas"]) + " (fora da conta, confiança menor)"
        if i > 0:
            up = recs[i - 1]
            diff = {k: (pts.get(k, 0) - (up.get("pontos") or {}).get(k, 0)) for k in DIMS}
            lose = [k for k, v in sorted(diff.items(), key=lambda x: x[1]) if v < -.5][:2]
            win = [k for k, v in sorted(diff.items(), key=lambda x: -x[1]) if v > .5][:1]
            if up["faixa"] != r["faixa"]:
                txt += f". Atrás de {up['nome']} pela faixa de confiança, não pelo índice"
            elif lose:
                txt += f". Atrás de {up['nome']} por {', '.join(DIM_LABEL[k].lower() for k in lose)}"
                if win:
                    txt += f" (mesmo melhor em {DIM_LABEL[win[0]].lower()})"
        if not r.get("estavel", True):
            txt += f". Posição sensível aos pesos: entre {r['rank_melhor']}º e {r['rank_pior']}º"
        out.append(txt + ".")
    return out
