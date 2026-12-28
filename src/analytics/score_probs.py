"""
Rodada 25b — probabilidades do jogo: placares (como o gráfico do Sofascore), vitória/empate/derrota e, em mata-mata,
classificação (ou título, se for final).

Como é calculado (estimativa, não certeza):
  * força de cada time nos últimos 40 jogos com estatísticas (rodada 28m: eram 20), com PESO pelo tempo — o jogo mais
    recente vale 1, o 12º vale metade, o 24º um quarto — gols esperados A FAVOR e CONTRA (xG da FotMob/ESPN;
    sem xG, os gols), 70% xG + 30% gols, puxada para a média com poucos jogos;
  * gols esperados do jogo: ataque de um × defesa do outro ÷ média, com vantagem de mando (+10% / −10%);
  * placares por Poisson com a correção de Dixon-Coles para 0×0, 1×0, 0×1 e 1×1 (empates baixos são mais comuns do que
    a Poisson simples diz);
  * mata-mata jogo único: empate vai para prorrogação (30 min = 1/3 dos gols esperados) e pênaltis (50%);
  * jogo de volta: soma o placar da ida (achado na base: mesmo confronto, mesma competição, até 70 dias antes);
  * final: classificação = título.

Rodada 28v (TIL-FUT-070…075, TIL-MODEL-085) — contexto e honestidade (a previsão-base não mudou):
  * o TIPO do jogo vem da fase informada pela fonte (stage/round/leg) quando existir; sem ela, da ida achada na base
    (perto o bastante para ser ida/volta) e, por último, do nome da competição com confiança BAIXA. Competição de
    formato misto (Champions com fase de liga, Libertadores com grupos, Copa do Mundo…) sem fase conhecida fica
    "indefinido": só o resultado dos 90 min, e o usuário escolhe o tipo;
  * jogo de volta sem ida verificada NÃO assume 0 x 0: sem classificação até a ida ser achada (ou informada pelo
    usuário, com esse rótulo); cópias da ida com placares diferentes entre fontes = não verificada;
  * mando em três estados (`venue_state`): casa confirmada, neutro confirmado, não identificado — nunca "neutro" só
    porque é final;
  * a força de cada time diz o primeiro e o último jogo usados, N bruto, N efetivo e quantos têm xG.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from src.data_hub.comp_names import is_championship

MAX_GOALS = 7
MODEL_VERSION = "Poisson + Dixon-Coles · r28u"
PENALTY_PREMISE = .5    # disputa de pênaltis 50% × 50%: PREMISSA (sem dado de cobradores e goleiros), não medida
RHO = -0.08          # correção de Dixon-Coles (valor típico da literatura)
HOME_ADV = 1.10
CROSS_LEVEL_KEEP = .5   # r28t: sem competição em comum, metade do desvio de cada força
# r28t (TIL-010): backtest fora da amostra na base real (18/12/2026, 236 jogos de 6 ligas, força só com jogos anteriores)
BACKTEST = {"jogos": 236, "brier_1x2": .603, "brier_ingenuo": .642, "logloss": 1.007, "logloss_ingenuo": 1.060,
            "previsoes_70": 3, "acerto_70": .667, "gols_previstos": 2.96, "gols_reais": 3.21}
CUP_WORDS = ("copa", "cup", "pokal", "coupe", "coppa", "taça", "taca", "libertadores", "sudamericana", "sul-americana",
             "champions", "europa league", "conference", "recopa", "supercopa", "super cup", "fa cup", "efl", "trophy")
# r28v (TIL-FUT-070): competições de FORMATO MISTO — fase de liga/grupos E mata-mata. Pelo nome não dá para saber em
# qual fase o jogo está (o "champions" acima fazia um jogo da fase de liga virar mata-mata com prorrogação).
MIXED_WORDS = ("champions", "europa league", "conference", "libertadores", "sudamericana", "sul-americana",
               "copa do mundo", "world cup", "mundial", "copa america", "copa américa", "euro 20", "eurocopa",
               "gold cup", "nations league", "asian cup", "africa cup", "copa africana", "concacaf", "afc ",
               "caf ", "club world", "leagues cup", "copa do nordeste", "copa verde")
_STAGE_LEAGUE = ("league phase", "fase de liga", "group", "grupo", "regular season", "temporada regular",
                 "matchday", "jornada", "rodada", "round robin", "friendly", "amistoso", "fase de classificação")
_STAGE_FINAL = ("final",)
_STAGE_KO = ("round of", "oitavas", "quartas", "semi", "quarter", "playoff", "play-off", "knockout", "eliminat",
             "mata-mata", "1/8", "1/16", "fase final", "repescagem", "preliminar", "qualifying")
VOLTA_CLOSE_DAYS = 14        # ida achada até 14 dias antes: ida/volta em qualquer competição
VOLTA_CUP_DAYS = 35          # copa de mata-mata pelo nome: ida/volta até 35 dias (Copa do Brasil espaça mais)


def _pois(lam: float, k: int) -> float:
    return math.exp(-lam) * lam ** k / math.factorial(k)


def score_matrix(lh: float, la: float, rho: float = RHO, n: int = MAX_GOALS) -> np.ndarray:
    """Matriz P[gols mandante, gols visitante] (0..n), normalizada para somar 1."""
    m = np.array([[_pois(lh, i) * _pois(la, j) for j in range(n + 1)] for i in range(n + 1)])
    tau = {(0, 0): 1 - lh * la * rho, (0, 1): 1 + lh * rho, (1, 0): 1 + la * rho, (1, 1): 1 - rho}
    for (i, j), t in tau.items():
        m[i, j] *= max(t, 0.0)
    return m / m.sum()


def omitted_mass(lh: float, la: float, n: int = MAX_GOALS) -> float:
    """Rodada 28u (TIL-FUT-047): probabilidade dos placares com MAIS de `n` gols de um lado — a matriz 0..n é
    normalizada, então essa massa é redistribuída; a tela avisa quando ela não é desprezível."""
    ph = sum(_pois(lh, i) for i in range(n + 1))
    pa = sum(_pois(la, j) for j in range(n + 1))
    return float(max(0.0, 1.0 - ph * pa))


def outcome(m: np.ndarray) -> Dict[str, float]:
    home = float(np.tril(m, -1).sum())
    away = float(np.triu(m, 1).sum())
    return {"mandante": home, "empate": float(np.trace(m)), "visitante": away}


HALF_LIFE = 12      # jogos: o peso cai pela metade a cada 12 jogos para trás


def team_strength(db, names: Sequence[str], n: int = 40, before: Optional[str] = None) -> Dict[str, Any]:
    from src.analytics import team_history as TH

    m = TH._matches(db, list(names), n=n, before=before)
    v = TH._vectors(db, m, list(names)) if not m.empty else pd.DataFrame()
    if v.empty:
        return {"jogos": 0}
    home = v["home_team_name"].isin(names)
    gf = pd.Series(np.where(home, v["home_score"], v["away_score"]), index=v.index).astype(float)
    ga = pd.Series(np.where(home, v["away_score"], v["home_score"]), index=v.index).astype(float)
    xf = pd.to_numeric(v.get("f_xg"), errors="coerce") if "f_xg" in v else pd.Series(np.nan, index=v.index)
    xa = pd.to_numeric(v.get("c_xg"), errors="coerce") if "c_xg" in v else pd.Series(np.nan, index=v.index)
    order = pd.to_datetime(v.get("match_date"), errors="coerce").rank(ascending=False, method="first").fillna(1) - 1 \
        if "match_date" in v else pd.Series(range(len(v)), index=v.index, dtype=float)
    w = np.power(.5, order.to_numpy(dtype=float) / HALF_LIFE)
    att = float(np.average((.7 * xf.fillna(gf) + .3 * gf).to_numpy(dtype=float), weights=w))
    dfn = float(np.average((.7 * xa.fillna(ga) + .3 * ga).to_numpy(dtype=float), weights=w))
    n_eff = float(w.sum() ** 2 / (w ** 2).sum())          # quantos jogos "valem" depois do peso
    days = pd.to_datetime(v["match_date"].astype(str).str[:10], errors="coerce") if "match_date" in v else pd.Series(dtype="datetime64[ns]")
    first = days.min() if len(days) and days.notna().any() else None
    last = days.max() if len(days) and days.notna().any() else None
    return {"jogos": int(len(v)), "jogos_efetivos": round(n_eff, 1), "ataque": att, "defesa": dfn,
            "com_xg": int(xf.notna().sum()), "competicoes": v["competition_name"].dropna().unique().tolist(),
            # r28v (TIL-FUT-075): data de corte — o primeiro e o último jogo que entraram na força
            "primeiro_jogo": first.strftime("%Y-%m-%d") if first is not None else None,
            "ultimo_jogo": last.strftime("%Y-%m-%d") if last is not None else None}


def expected_goals(home: Dict[str, Any], away: Dict[str, Any], neutral: bool = False) -> Dict[str, float]:
    base = 1.35                                   # gols por time por jogo (média de futebol profissional)
    def shrink(x, n):
        w = min(1.0, (n or 0) / 12)          # n = jogos efetivos (com o peso do tempo) quando houver
        return base + (x - base) * w if x == x else base
    nh = home.get("jogos_efetivos", home.get("jogos"))
    na = away.get("jogos_efetivos", away.get("jogos"))
    ha, hd = shrink(home.get("ataque", base), nh), shrink(home.get("defesa", base), nh)
    aa, ad = shrink(away.get("ataque", base), na), shrink(away.get("defesa", base), na)
    # rodada 28t (TIL-010): a força de cada time é medida contra os adversários DELE. Sem nenhuma competição em comum
    # nas duas amostras (Cruzeiro da Série A × Villa Nova do Mineiro), multiplicar ataque × defesa infla o placar
    # (4,48 × 1,20 de gols esperados): o nível dos adversários de cada um não é comparável. Nesse caso os desvios
    # voltam METADE para a média — e a saída diz que é comparação entre níveis diferentes.
    ch = {str(c) for c in home.get("competicoes") or []}
    ca = {str(c) for c in away.get("competicoes") or []}
    cross = bool(ch and ca and not (ch & ca))
    if cross:
        ha, hd, aa, ad = (base + (x - base) * CROSS_LEVEL_KEEP for x in (ha, hd, aa, ad))
    adv = 1.0 if neutral else HOME_ADV
    lh = max(.15, ha * ad / base * adv)
    la = max(.15, aa * hd / base / adv)
    return {"mandante": round(lh, 2), "visitante": round(la, 2), "entre_niveis": cross}


def first_leg(db, home_names: Sequence[str], away_names: Sequence[str], competition: str, kickoff: str,
              days: int = 70) -> Optional[Dict[str, Any]]:
    """Jogo de ida: mesmo confronto (mando invertido), mesma competição, até `days` dias antes.
    r28v (TIL-FUT-072): sem LIMIT antes do filtro da competição (a consulta já é restrita à dupla e à janela; com 20+
    jogos da dupla em outras competições, a ida ficava de fora). Cópias da mesma ida em várias fontes (±1 dia) contam
    como uma; placares diferentes entre elas = `divergente` (ida não verificada)."""
    if not competition or not kickoff:
        return None
    from src.data_hub.comp_names import comp_key

    try:
        ko = pd.to_datetime(str(kickoff)[:10])
    except Exception:                          # noqa: BLE001
        return None
    if pd.isna(ko):
        return None
    since = (ko - pd.Timedelta(days=days)).date().isoformat()
    ph, pa = ",".join("?" * len(home_names)), ",".join("?" * len(away_names))
    try:
        with db.connect() as conn:          # r28u: competição pela chave canônica ("UEFA Champions League" = "Champions League")
            r = pd.read_sql_query(
                f"SELECT match_date, home_team_name, away_team_name, home_score, away_score, competition_name FROM matches "
                f"WHERE home_team_name IN ({pa}) AND away_team_name IN ({ph}) "
                f"AND match_date >= ? AND match_date < ? AND home_score IS NOT NULL ORDER BY match_date DESC",
                conn, params=[*away_names, *home_names, since, str(kickoff)[:10]])
    except Exception:
        return None
    k = comp_key(competition)
    r = r[r["competition_name"].map(comp_key) == k] if not r.empty else r
    if r.empty:
        return None
    d = pd.to_datetime(r["match_date"].astype(str).str[:10], errors="coerce")
    newest = d.max()
    same = r[(d >= newest - pd.Timedelta(days=1))]           # a mesma ida em várias fontes
    scores = {(int(a), int(b)) for a, b in zip(same["home_score"], same["away_score"])}
    x = same.iloc[0]
    # placar da ida do ponto de vista do mandante de HOJE (que foi visitante na ida)
    return {"data": str(x["match_date"])[:10], "competicao": str(x["competition_name"]), "gols_mandante_hoje": int(x["away_score"]),
            "gols_visitante_hoje": int(x["home_score"]), "origem": "base", "fontes": int(len(same)),
            "divergente": len(scores) > 1, "placares": sorted(scores),
            "dias_antes": int((ko - newest).days) if pd.notna(newest) else None}


def advance(m: np.ndarray, lh: float, la: float, agg_home: int = 0) -> Dict[str, float]:
    """Chance de cada lado passar: resultado do jogo + placar agregado; empate no agregado → prorrogação e pênaltis."""
    n = m.shape[0]
    p_home = p_away = p_tie = 0.0
    for i in range(n):
        for j in range(n):
            d = i - j + agg_home
            if d > 0:
                p_home += m[i, j]
            elif d < 0:
                p_away += m[i, j]
            else:
                p_tie += m[i, j]
    et = outcome(score_matrix(lh / 3, la / 3, rho=0.0, n=5))
    p_home += p_tie * (et["mandante"] + PENALTY_PREMISE * et["empate"])
    p_away += p_tie * (et["visitante"] + (1 - PENALTY_PREMISE) * et["empate"])
    return {"mandante": p_home, "visitante": p_away, "prorrogacao_ou_penaltis": p_tie}


def _has(text: str, words) -> bool:
    return any(w in text for w in words)


def stage_info(competition: str, fixture: Optional[Dict[str, Any]] = None, leg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """r28v (TIL-FUT-070 / TIL-MODEL-085): tipo do jogo — 'pontos', 'ida', 'volta', 'unico', 'final' ou 'indefinido' —
    com o MÉTODO e a CONFIANÇA. Ordem: (1) fase/rodada/perna informadas pela fonte (`stage`, `round`, `leg`, `notes`
    do jogo, quando a fonte traz); (2) ida achada na base (`leg`, de `first_leg`) perto o bastante para ser ida/volta;
    (3) nome da competição — só como último recurso e com confiança baixa. Formato misto sem fase = 'indefinido'."""
    c = str(competition if isinstance(competition, str) else "").lower()
    fx = fixture or {}
    stage = " ".join(str(fx.get(k) or "") for k in ("stage", "round", "notes", "phase", "round_name")).lower().strip()
    try:
        leg_no = int(fx.get("leg")) if fx.get("leg") not in (None, "") else None
    except (TypeError, ValueError):
        leg_no = None
    if stage or leg_no:
        src = "fase informada pela fonte" + (f" ({stage})" if stage else "")
        if _has(stage, _STAGE_LEAGUE) and not _has(stage, _STAGE_KO + _STAGE_FINAL):
            return {"tipo": "pontos", "metodo": src, "confianca": "alta", "fase": stage or "fase de liga/grupos"}
        if leg_no == 2 or "2nd leg" in stage or "volta" in stage or "second leg" in stage:
            return {"tipo": "volta", "metodo": src, "confianca": "alta", "fase": stage or "jogo de volta"}
        if leg_no == 1 or "1st leg" in stage or "first leg" in stage or " ida" in f" {stage}":
            return {"tipo": "ida", "metodo": src, "confianca": "alta", "fase": stage or "jogo de ida"}
        if _has(stage, _STAGE_FINAL) and not _has(stage, ("semi", "quarter", "quartas", "oitavas", "1/8", "1/16")):
            return {"tipo": "final", "metodo": src, "confianca": "alta", "fase": stage}
        if _has(stage, _STAGE_KO):
            return {"tipo": "unico", "metodo": src + " — mata-mata de jogo único (sem perna informada)",
                    "confianca": "média", "fase": stage}
    league = is_championship(competition)                    # rodada 34: "Championship" contém "champions"
    mixed, cup = not league and _has(c, MIXED_WORDS), not league and _has(c, CUP_WORDS)
    if leg:
        gap = leg.get("dias_antes")
        close = gap is not None and (gap <= VOLTA_CLOSE_DAYS or (cup and not mixed and gap <= VOLTA_CUP_DAYS))
        if close:
            return {"tipo": "volta", "metodo": f"ida achada na base em {leg.get('data')} ({gap} dias antes, mando "
                    "invertido, mesma competição)", "confianca": "média", "fase": "jogo de volta (deduzido)"}
        if not cup:
            return {"tipo": "pontos", "metodo": "nome da competição (liga); o reencontro de "
                    f"{leg.get('data')} é turno/returno", "confianca": "média", "fase": "campeonato"}
        return {"tipo": "indefinido", "metodo": f"reencontro na mesma competição {gap} dias antes — pode ser grupo "
                "(ida e volta da fase de grupos) ou mata-mata", "confianca": "baixa", "fase": "não identificada"}
    if mixed:
        return {"tipo": "indefinido", "metodo": "nome da competição — formato misto (fase de liga/grupos e mata-mata); "
                "a fonte não informa a fase", "confianca": "baixa", "fase": "não identificada"}
    if cup:
        return {"tipo": "unico", "metodo": "nome da competição (copa) — fase e perna não verificadas",
                "confianca": "baixa", "fase": "mata-mata (pelo nome)"}
    return {"tipo": "pontos", "metodo": "nome da competição (sem palavra de copa)", "confianca": "média",
            "fase": "campeonato"}


def guess_kind(db, home_names, away_names, competition: str, kickoff: str, fixture: Optional[Dict[str, Any]] = None) -> str:
    return stage_info(competition, fixture, first_leg(db, home_names, away_names, competition, kickoff))["tipo"]


def _venue(x: Any) -> str:
    import re
    import unicodedata

    t = unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def venue_state(db, fixture: Optional[Dict[str, Any]], home_names: Sequence[str]) -> Dict[str, Any]:
    """r28v (TIL-FUT-074): mando em TRÊS estados — 'casa_confirmada', 'neutro_confirmado', 'nao_identificado'.
    (1) campo `neutral`/`neutralSite` do jogo, quando a fonte traz; (2) estádio do jogo = estádio em que o mandante
    mais jogou em casa na base (2+ jogos) → casa confirmada; estádio diferente → só um INDÍCIO de campo neutro (fica
    não identificado); (3) sem estádio → não identificado. Nunca infere neutro só porque é final."""
    fx = fixture or {}
    for k in ("neutral", "neutralSite", "neutro"):
        v = fx.get(k)
        if v is not None and v == v and str(v).strip() != "":
            yes = str(v).strip().lower() in ("1", "true", "sim", "yes", "t")
            return {"estado": "neutro_confirmado" if yes else "casa_confirmada", "metodo": "informado pela fonte"}
    ven = _venue(fx.get("venue") or fx.get("stadium_name"))
    if not ven:
        return {"estado": "nao_identificado", "metodo": "a fonte não informa o estádio nem se o campo é neutro"}
    names = [str(n) for n in (home_names or []) if n]
    if db is None or not names:
        return {"estado": "nao_identificado", "metodo": f"estádio {fx.get('venue')} sem histórico do mandante"}
    ph = ",".join("?" * len(names))
    seen: List[str] = []
    try:
        with db.connect() as conn:
            for q in (f"SELECT venue FROM fixtures WHERE home IN ({ph})",
                      f"SELECT stadium_name FROM matches WHERE home_team_name IN ({ph}) ORDER BY match_date DESC LIMIT 60"):
                try:
                    seen += [_venue(r[0]) for r in conn.execute(q, names).fetchall() if r[0]]
                except Exception:              # noqa: BLE001 — tabela/coluna ausente
                    continue
    except Exception:                          # noqa: BLE001
        seen = []
    from collections import Counter

    cnt = Counter(v for v in seen if v)
    if not cnt:
        return {"estado": "nao_identificado", "metodo": f"estádio {fx.get('venue')} sem histórico do mandante na base"}
    habit, n = cnt.most_common(1)[0]
    if cnt.get(ven, 0) >= 2:
        return {"estado": "casa_confirmada", "metodo": f"estádio {fx.get('venue')} = casa habitual do mandante "
                f"({cnt[ven]} jogos dele lá na base)"}
    return {"estado": "nao_identificado", "metodo": f"estádio {fx.get('venue')} não é a casa habitual do mandante "
            f"na base — indício de campo neutro (ou casa provisória), não confirmado"}


def predict(db, home: str, away: str, home_names: Sequence[str], away_names: Sequence[str], competition: str = "",
            kickoff: str = "", kind: str = "auto", neutral: bool = False, fixture: Optional[Dict[str, Any]] = None,
            first_leg_manual: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """kind: 'auto', 'pontos' (campeonato), 'ida' (ida de mata-mata), 'unico' (mata-mata jogo único), 'volta' (jogo
    de volta), 'final'. `first_leg_manual` = (gols do mandante de hoje, gols do visitante de hoje) na ida, informado
    pelo usuário."""
    hs, as_ = team_strength(db, home_names), team_strength(db, away_names)
    if not hs.get("jogos") and not as_.get("jogos"):
        return {"ok": False, "motivo": "nenhum dos dois times tem jogos com estatísticas na base"}
    xg = expected_goals(hs, as_, neutral)
    m = score_matrix(xg["mandante"], xg["visitante"])
    res = outcome(m)
    flat = sorted(((float(m[i, j]), i, j) for i in range(m.shape[0]) for j in range(m.shape[1])), reverse=True)
    top = [{"placar": f"{i} x {j}", "prob": p} for p, i, j in flat[:8]]
    found = first_leg(db, home_names, away_names, competition, kickoff) if kind in ("auto", "volta") else None
    if kind == "auto":
        fase = stage_info(competition, fixture, found)
    else:
        fase = {"tipo": kind, "metodo": "escolhido por você", "confianca": "informado", "fase": kind}
    kind = fase["tipo"]
    out = {"ok": True, "gols_esperados": xg, "resultado": res, "placares": top, "matriz": m.tolist(), "tipo": kind,
           "fase": fase,
           "mais_provavel": top[0]["placar"], "over_2_5": float(sum(m[i, j] for i in range(m.shape[0])
                                                                    for j in range(m.shape[1]) if i + j >= 3)),
           "ambos_marcam": float(m[1:, 1:].sum()), "base": {home: hs, away: as_}, "neutro": bool(neutral),
           "massa_fora": omitted_mass(xg["mandante"], xg["visitante"]), "modelo": MODEL_VERSION}
    if kind in ("unico", "final"):
        out["classificacao"] = advance(m, xg["mandante"], xg["visitante"], 0)
        out["titulo"] = kind == "final"
    elif kind == "volta":
        leg = None
        if first_leg_manual is not None and len(first_leg_manual) == 2:
            leg = {"gols_mandante_hoje": int(first_leg_manual[0]), "gols_visitante_hoje": int(first_leg_manual[1]),
                   "origem": "informado pelo usuário", "data": None}
            out["ida_status"] = "informada pelo usuário"
        elif found and not found.get("divergente"):
            leg = found
            out["ida_status"] = "achada na base"
        elif found:
            out["ida_status"] = "divergente entre fontes"
        else:
            out["ida_status"] = "não encontrada"
        out["ida"] = leg or found
        if leg is not None:                   # sem ida verificada NÃO há classificação (nada de 0 x 0 presumido)
            out["classificacao"] = advance(m, xg["mandante"], xg["visitante"],
                                           leg["gols_mandante_hoje"] - leg["gols_visitante_hoje"])
            out["titulo"] = False
    return out
