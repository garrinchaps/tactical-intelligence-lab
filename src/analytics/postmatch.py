"""
Rodada 29 — 📋 PÓS-JOGO num lugar só (antes estava espalhado entre Padrões, Fortes e fracos e o Assistente).

Blocos, cada afirmação com rótulo e número:
  * FATO           — número medido neste jogo (fonte da partida);
  * PADRÃO         — média dos jogos ANTERIORES do time (só antes da data deste jogo; a cópia do mesmo jogo vinda de
                     outra fonte, ±1 dia contra o mesmo adversário, é descartada);
  * INTERPRETAÇÃO  — leitura nossa a partir dos dois acima (associação, não causa).

  1. O que funcionou / o que falhou (este jogo × rival e × habitual);
  2. Plano × execução — só se houve plano de jogo REGISTRADO antes do jogo (Escalação → pré-jogo grava em
     data/learning/planos_registrados.jsonl); sem plano, diz que não há plano registrado;
  3. Comparação com os últimos 5 jogos do time (médias);
  4. Desempenho individual — melhores/piores pela nota DISPONÍVEL (sem nota na fonte → diz isso, nada inventado);
  5. Ajustes sugeridos, cada um ligado à evidência que o motivou;
  6. Reação ao placar (só com lances: produção vencendo/empatando/perdendo).

Nível EVENTS (lances) × BOXSCORE (estatísticas): no BOXSCORE nenhuma afirmação é espacial (corredor, zona, altura) —
os limites dizem o que não dá para ler sem lances.
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

FATO, PADRAO, INTERP = "FATO", "PADRÃO", "INTERPRETAÇÃO"
LAST_N = 5
PLAN_PATH = os.path.join("data", "learning", "planos_registrados.jsonl")

# métrica → (rótulo, maior é melhor?)
METRICS = {
    "f_xg": ("xG criado", True), "c_xg": ("xG cedido", False),
    "f_shots_total": ("finalizações", True), "c_shots_total": ("finalizações cedidas", False),
    "f_shots_on_target": ("finalizações no alvo", True), "c_shots_on_target": ("finalizações no alvo cedidas", False),
    "f_big_chances": ("grandes chances criadas", True), "c_big_chances": ("grandes chances cedidas", False),
    "f_touches_opp_box": ("toques na área rival", True), "c_touches_opp_box": ("toques do rival na nossa área", False),
    "f_shots_inside_box": ("finalizações de dentro da área", True),
    "c_shots_inside_box": ("finalizações do rival de dentro da área", False),
    "f_possession_pct": ("posse de bola (%)", None), "f_pass_accuracy_pct": ("acerto de passe (%)", True),
    "f_crosses_total": ("cruzamentos", None), "f_corners": ("escanteios", True),
    "f_long_balls_accurate": ("bolas longas certas", None), "f_shots_outside_box": ("finalizações de fora", None),
    "f_fouls": ("faltas cometidas", None), "f_ppda": ("PPDA aproximado (menor = pressiona mais)", None),
}
SPATIAL_WORDS = ("corredor", "coordenad", "zona ", "faixa central", "lado esquerdo", "lado direito", "altura do bloco",
                 "linha alta", "entrelinhas", "meia-lua")


def item(label: str, text: str, number: Any = None) -> Dict[str, Any]:
    return {"rotulo": label, "texto": text, "numero": number}


def _num(v: Any) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) else None


def _fmt(v: Optional[float]) -> str:
    if v is None:
        return "—"
    return f"{v:.0f}" if abs(v - round(v)) < 1e-9 else f"{v:.2f}".replace(".", ",")


def with_ppda(vec: Dict[str, Any]) -> Dict[str, Any]:
    """PPDA APROXIMADO = passes do rival ÷ (desarmes + interceptações + faltas) — no campo inteiro."""
    v = dict(vec)
    if _num(v.get("f_ppda")) is None:
        p = _num(v.get("c_passes_total"))
        d = sum(x for x in (_num(v.get("f_tackles_won")), _num(v.get("f_interceptions")), _num(v.get("f_fouls")))
                if x is not None)
        v["f_ppda"] = round(p / d, 2) if p and d else None
    return v


# ------------------------------------------------------------------------------------------------- dados do jogo
def events_vector(df: pd.DataFrame, team: str) -> Dict[str, Any]:
    """Números do jogo a partir dos LANCES (StatsBomb/OpenPlay/ESPN-Opta), no mesmo formato f_/c_ das estatísticas."""
    if df is None or df.empty or "team_name" not in df:
        return {}
    d = df[pd.to_numeric(df["period"], errors="coerce").fillna(1) < 5] if "period" in df else df
    out: Dict[str, Any] = {}
    passes_all = d[d["type_name"] == "Pass"]
    for p, side in (("f_", d["team_name"] == team), ("c_", d["team_name"] != team)):
        e = d[side]
        sh = e[e["type_name"] == "Shot"]
        ps = e[e["type_name"] == "Pass"]
        x = pd.to_numeric(sh.get("x"), errors="coerce") if "x" in sh else pd.Series(dtype=float)
        y = pd.to_numeric(sh.get("y"), errors="coerce") if "y" in sh else pd.Series(dtype=float)
        out[p + "shots_total"] = int(len(sh))
        outc = sh.get("shot_outcome_name", pd.Series(dtype=object))
        out[p + "shots_on_target"] = int(outc.isin(["Goal", "Saved", "Saved To Post"]).sum()) if len(sh) else 0
        xg = pd.to_numeric(sh.get("shot_statsbomb_xg"), errors="coerce") if "shot_statsbomb_xg" in sh else None
        out[p + "xg"] = round(float(xg.fillna(0).sum()), 2) if xg is not None and xg.notna().any() else None
        if len(x) and x.notna().any():
            ins = (x >= 102) & y.between(18, 62)
            out[p + "shots_inside_box"] = int(ins.sum())
            out[p + "shots_outside_box"] = int((~ins & x.notna()).sum())
        out[p + "passes_total"] = int(len(ps))
        po = ps.get("pass_outcome_name") if "pass_outcome_name" in ps else None
        out[p + "pass_accuracy_pct"] = round(100 * float(po.isna().mean()), 1) if po is not None and len(ps) else None
        cr = ps.get("pass_cross") if "pass_cross" in ps else None
        out[p + "crosses_total"] = int(cr.fillna(False).astype(bool).sum()) if cr is not None else None
        pt = ps.get("pass_type_name") if "pass_type_name" in ps else None
        out[p + "corners"] = int((pt == "Corner").sum()) if pt is not None else None
        out[p + "fouls"] = int((e["type_name"] == "Foul Committed").sum())
        out[p + "interceptions"] = int((e["type_name"] == "Interception").sum())
        out[p + "tackles_won"] = int(((e["type_name"] == "Duel") & (e.get("duel_type_name", pd.Series(index=e.index, dtype=object)) == "Tackle")).sum())
    out["f_possession_pct"] = round(100 * int((passes_all["team_name"] == team).sum()) / max(len(passes_all), 1), 1) \
        if len(passes_all) else None
    out["c_possession_pct"] = round(100 - out["f_possession_pct"], 1) if out["f_possession_pct"] is not None else None
    return with_ppda(out)


def _same_fixture(row: pd.Series, match_date: Any, opponent_names: Sequence[str]) -> bool:
    from src.data_lake.ids import team_core

    d0, d1 = pd.to_datetime(row.get("match_date"), errors="coerce"), pd.to_datetime(match_date, errors="coerce")
    if pd.isna(d0) or pd.isna(d1) or abs((d0.normalize() - d1.normalize()).days) > 1:
        return False
    opp = {team_core(str(n)) for n in opponent_names}
    return team_core(str(row.get("home_team_name"))) in opp or team_core(str(row.get("away_team_name"))) in opp


def previous_only(hist: pd.DataFrame, match_id: Any, match_date: Any, opponent_names: Sequence[str] = (),
                  n: int = LAST_N) -> pd.DataFrame:
    """Só jogos ANTERIORES: data < data do jogo, outro match_id e nunca a cópia do MESMO jogo de outra fonte
    (±1 dia contra o mesmo adversário). Os `n` mais recentes."""
    if hist is None or hist.empty:
        return pd.DataFrame()
    d1 = pd.to_datetime(match_date, errors="coerce")
    h = hist.copy()
    h["_d"] = pd.to_datetime(h["match_date"], errors="coerce")
    if pd.notna(d1):
        h = h[h["_d"].dt.normalize() < d1.normalize()]
    h = h[h["match_id"].astype(str) != str(match_id)]
    if opponent_names:
        h = h[[not _same_fixture(r, match_date, opponent_names) for _, r in h.iterrows()]]
    return h.sort_values("_d", ascending=False).head(n).drop(columns=["_d"])


def history_for(db, names: Sequence[str], match_id: int, match_date: Any, opponent_names: Sequence[str] = (),
                n: int = LAST_N) -> pd.DataFrame:
    from src.analytics import team_history as TH

    try:
        m = TH._matches(db, list(names), n + 3, before=str(match_date)[:10] if match_date else None)
        v = TH._vectors(db, m, list(names))
    except Exception:                                  # noqa: BLE001
        return pd.DataFrame()
    if v.empty:
        return v
    v = pd.DataFrame([with_ppda(r) for r in v.to_dict("records")])
    return previous_only(v, match_id, match_date, opponent_names, n)


def box_vector(db, match_id: int, names: Sequence[str]) -> Dict[str, Any]:
    from src.analytics import team_history as TH

    try:
        v = TH._vectors(db, TH._matches_by_id(db, int(match_id)), list(names))
    except Exception:                                  # noqa: BLE001
        return {}
    return with_ppda(v.iloc[0].to_dict()) if not v.empty else {}


# ------------------------------------------------------------------------------------------- plano registrado
def _plan_path(path: Optional[str]) -> str:
    return path or PLAN_PATH


def register_plan(team: str, rival: str, kickoff: Any, text: str, path: Optional[str] = None) -> bool:
    """Grava o plano de jogo do pré-jogo (uma vez por time × rival × dia do jogo). Só grava ANTES do jogo."""
    if not team or not rival or not text:
        return False
    from src.squad.load import reference_day

    day = reference_day(kickoff)                        # dia do jogo em Brasília
    if day is None or pd.isna(day):
        return False
    if day.date() < date.today():
        return False                                    # jogo já disputado: não é plano "antes do jogo"
    p = _plan_path(path)
    key = f"{team}|{rival}|{day:%Y-%m-%d}"
    try:
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                for line in fh:
                    if key in line:
                        try:
                            r = json.loads(line)
                        except ValueError:
                            continue
                        if r.get("chave") == key and r.get("texto") == text:
                            return False
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"chave": key, "time": team, "rival": rival, "jogo": f"{day:%Y-%m-%d}",
                                 "gravado_em": datetime.now().isoformat(timespec="seconds"), "texto": text},
                                ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False


def find_plan(team_names: Sequence[str], rival_names: Sequence[str], match_date: Any,
              path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Plano gravado ANTES deste jogo para este time × rival (dia do jogo ±1). O mais recente."""
    from src.data_lake.ids import team_core

    p = _plan_path(path)
    d = pd.to_datetime(match_date, errors="coerce")
    if not os.path.exists(p) or pd.isna(d):
        return None
    mine = {team_core(str(x)) for x in team_names}
    theirs = {team_core(str(x)) for x in rival_names}
    best = None
    with open(p, encoding="utf-8") as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if team_core(str(r.get("time"))) not in mine or team_core(str(r.get("rival"))) not in theirs:
                continue
            jd, gd = pd.to_datetime(r.get("jogo"), errors="coerce"), pd.to_datetime(r.get("gravado_em"), errors="coerce")
            if pd.isna(jd) or abs((jd.normalize() - d.normalize()).days) > 1:
                continue
            if pd.notna(gd) and gd.normalize() > d.normalize():
                continue                                 # gravado depois do jogo: não é plano prévio
            best = r
    return best


# intenção do plano → (métrica, direção esperada, rótulo)
PLAN_INTENTS = [
    (("cruzam", "cabece", "linha de fundo"), "f_crosses_total", +1, "atacar com cruzamentos"),
    (("bola longa", "costas", "profundidade", "lançamento"), "f_long_balls_accurate", +1, "atacar a profundidade com bola longa"),
    (("chute de fora", "de longe", "fora da área"), "f_shots_outside_box", +1, "finalizar de fora"),
    (("na área", "presença na área", "pivô"), "f_touches_opp_box", +1, "pisar mais na área"),
    (("pression", "pressão na saída", "pressão alta"), "f_ppda", -1, "pressionar a saída"),
    (("escanteio", "bola parada"), "f_corners", +1, "ganhar bolas paradas"),
    (("proteger", "sem a bola", "fechar"), "c_xg", -1, "proteger a defesa (ceder menos chance)"),
    (("posse", "ter a bola", "circular"), "f_possession_pct", +1, "ficar com a bola"),
]


def plan_intents(text: str) -> List[Dict[str, Any]]:
    low = str(text or "").lower()
    out, seen = [], set()
    for kws, key, sign, label in PLAN_INTENTS:
        if key in seen:
            continue
        if any(k in low for k in kws):
            out.append({"metrica": key, "direcao": sign, "intencao": label})
            seen.add(key)
    return out


def plan_vs_execution(plan: Optional[Dict[str, Any]], this: Dict[str, Any], hist: pd.DataFrame) -> Dict[str, Any]:
    if not plan:
        return {"tem_plano": False,
                "itens": [item(FATO, "Não há plano de jogo registrado antes desta partida — sem plano, não dá para "
                                     "comparar plano × execução (o plano é gravado quando o pré-jogo é aberto na Escalação).")]}
    intents = plan_intents(plan.get("texto", ""))
    its = [item(FATO, f"Plano registrado em {str(plan.get('gravado_em', ''))[:10]} para {plan.get('time')} × "
                      f"{plan.get('rival')}.")]
    if not intents:
        its.append(item(INTERP, "O plano registrado não tem intenção mensurável pelos números desta fonte "
                                "(ex.: duelos individuais e posicionamento) — execução não avaliável."))
    for it in intents:
        k, lab = it["metrica"], it["intencao"]
        x = _num(this.get(k))
        if x is None:
            its.append(item(FATO, f"Plano: {lab} — {METRICS.get(k, (k,))[0]} não medido neste jogo."))
            continue
        vals = pd.to_numeric(hist.get(k), errors="coerce").dropna() if hist is not None and k in hist else pd.Series(dtype=float)
        if len(vals) < 2:
            its.append(item(FATO, f"Plano: {lab} — {METRICS.get(k, (k,))[0]}: {_fmt(x)} (sem jogos anteriores para "
                                  "dizer se mudou)", x))
            continue
        mu = float(vals.mean())
        rel = (x - mu) / abs(mu) if mu else 0.0
        verdict = ("executado (mudou na direção do plano)" if rel * it["direcao"] >= 0.10 else
                   "não executado (foi na direção contrária)" if rel * it["direcao"] <= -0.10 else
                   "igual ao habitual (sem mudança clara)")
        its.append(item(INTERP, f"Plano: {lab} — {METRICS.get(k, (k,))[0]} {_fmt(x)} × habitual {_fmt(round(mu, 2))} "
                                f"({len(vals)} jogos anteriores): {verdict}. Associação, não prova de que o plano causou.", x))
    return {"tem_plano": True, "itens": its}


# --------------------------------------------------------------------------------------------- blocos de leitura
def compare_last(this: Dict[str, Any], hist: pd.DataFrame) -> Dict[str, Any]:
    if hist is None or hist.empty:
        return {"jogos": 0, "itens": [item(FATO, "Sem jogos anteriores do time com estatísticas na base — sem comparação.")],
                "linhas": []}
    rows, its = [], []
    for k, (lab, _) in METRICS.items():
        x = _num(this.get(k))
        vals = pd.to_numeric(hist.get(k), errors="coerce").dropna() if k in hist else pd.Series(dtype=float)
        if x is None or len(vals) < 2:
            continue
        mu = float(vals.mean())
        rows.append({"Métrica": lab, "Neste jogo": round(x, 2), f"Média dos {len(vals)} anteriores": round(mu, 2),
                     "Diferença": round(x - mu, 2)})
    n = int(len(hist))
    dates = pd.to_datetime(hist["match_date"], errors="coerce")
    its.append(item(PADRAO, f"Habitual = média dos {n} jogo(s) anteriores com estatísticas "
                            f"({dates.min():%d/%m/%Y} a {dates.max():%d/%m/%Y}).", n))
    return {"jogos": n, "itens": its, "linhas": rows}


def worked_failed(this: Dict[str, Any], hist: pd.DataFrame, goals_for: Optional[int], goals_against: Optional[int]):
    good, bad = [], []
    fx, cx = _num(this.get("f_xg")), _num(this.get("c_xg"))
    if fx is not None and cx is not None:
        if fx >= 1.25 * cx and fx - cx >= 0.3:
            good.append(item(FATO, f"Criou mais chance do que cedeu: xG {_fmt(fx)} × {_fmt(cx)}.", fx))
        elif cx >= 1.25 * fx and cx - fx >= 0.3:
            bad.append(item(FATO, f"Cedeu mais chance do que criou: xG {_fmt(fx)} × {_fmt(cx)}.", cx))
    fs, cs = _num(this.get("f_shots_on_target")), _num(this.get("c_shots_on_target"))
    if fs is not None and cs is not None and abs(fs - cs) >= 3:
        (good if fs > cs else bad).append(item(FATO, f"Finalizações no alvo: {_fmt(fs)} × {_fmt(cs)}.", fs))
    cb = _num(this.get("c_big_chances"))
    if cb is not None and cb >= 3:
        bad.append(item(FATO, f"Cedeu {_fmt(cb)} grandes chances.", cb))
    fb = _num(this.get("f_big_chances"))
    if fb is not None and fb >= 3:
        good.append(item(FATO, f"Criou {_fmt(fb)} grandes chances.", fb))
    pos = _num(this.get("f_possession_pct"))
    if pos is not None and fx is not None and cx is not None and pos >= 58 and fx < cx:
        bad.append(item(INTERP, f"Posse sem produção: {_fmt(pos)}% de posse, mas xG {_fmt(fx)} × {_fmt(cx)}.", pos))
    if goals_for is not None and fx is not None:
        dlt = goals_for - fx
        if dlt >= 1.0:
            good.append(item(INTERP, f"Eficiência acima do esperado: {goals_for} gol(s) com xG {_fmt(fx)} — "
                                     "costuma não se repetir; não conte com isso no próximo jogo.", goals_for))
        elif dlt <= -1.0:
            bad.append(item(INTERP, f"Desperdício: {goals_for} gol(s) com xG {_fmt(fx)}.", goals_for))
    if goals_against is not None and cx is not None and goals_against - cx >= 1.0:
        bad.append(item(INTERP, f"Sofreu mais do que o rival criou: {goals_against} gol(s) com xG cedido {_fmt(cx)}.",
                        goals_against))
    if hist is not None and len(hist) >= 3:
        for k, (lab, better) in METRICS.items():
            if better is None:
                continue
            x = _num(this.get(k))
            vals = pd.to_numeric(hist.get(k), errors="coerce").dropna() if k in hist else pd.Series(dtype=float)
            if x is None or len(vals) < 3:
                continue
            mu = float(vals.mean())
            if not mu or abs(x - mu) / abs(mu) < 0.30:
                continue
            up = x > mu
            txt = f"{lab[:1].upper() + lab[1:]}: {_fmt(x)} × habitual {_fmt(round(mu, 2))} ({len(vals)} jogos anteriores)."
            (good if up == better else bad).append(item(PADRAO, txt, x))
    return good[:6], bad[:6]


ADVICE = {
    "c_big_chances": "Revisar a cobertura e a proteção da entrada da área nas perdas de bola",
    "c_xg": "Ceder menos chance: encurtar a distância entre defesa e meio quando o rival avança",
    "c_shots_on_target": "Bloquear mais finalizações: pressão em quem chuta",
    "f_xg": "Gerar mais chance: mais gente chegando na área no último terço",
    "f_shots_on_target": "Qualidade da finalização: escolher melhor o chute (menos de longe, mais preparo)",
    "f_touches_opp_box": "Pisar mais na área: atacantes atacando o espaço, apoio dos meias",
    "c_shots_inside_box": "Fechar o acesso à área: menos espaço para o rival finalizar de perto",
}


def adjustments(bad: List[Dict[str, Any]], this: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for b in bad:
        t = b["texto"].lower()
        key = ("c_big_chances" if "grandes chances" in t and "cedeu" in t else
               "c_shots_inside_box" if "rival de dentro da área" in t else
               "c_xg" if "cedeu mais chance" in t or "xg cedido" in t else
               "c_shots_on_target" if "no alvo cedidas" in t else
               "f_touches_opp_box" if "toques na área rival" in t else
               "f_shots_on_target" if ("no alvo" in t or "desperdício" in t) else
               "f_xg" if "posse sem produção" in t or "xg criado" in t else None)
        if key and all(a.get("_k") != key for a in out):
            out.append({**item(INTERP, f"{ADVICE[key]} — porque: {b['texto']}", b.get("numero")), "_k": key})
    for a in out:
        a.pop("_k", None)
    return out[:4]


def individual(ratings: Optional[pd.DataFrame], team: str, top: int = 3, bottom: int = 2,
               source: str = "") -> List[Dict[str, Any]]:
    if ratings is None or ratings.empty or "nota" not in ratings:
        return [item(FATO, "A fonte desta partida não traz nota individual — sem ranking de melhores/piores (nada inventado).")]
    r = ratings.copy()
    tcol = "equipe" if "equipe" in r else "time" if "time" in r else "team_name" if "team_name" in r else None
    if tcol:
        r = r[r[tcol].astype(str) == str(team)]
    r["nota"] = pd.to_numeric(r["nota"], errors="coerce")
    if "minutos" in r:
        r = r[pd.to_numeric(r["minutos"], errors="coerce").fillna(0) >= 30]
    r = r.dropna(subset=["nota"])
    if r.empty:
        return [item(FATO, f"Sem nota individual de {team} com 30+ minutos nesta partida.")]
    r = r.sort_values("nota", ascending=False)
    lab = f" ({source})" if source else ""
    its = [item(FATO, f"Melhor: {x.jogador} — nota {_fmt(round(float(x.nota), 2))}{lab}.", float(x.nota))
           for x in r.head(top).itertuples()]
    if len(r) > top + 1:
        its += [item(FATO, f"Abaixo: {x.jogador} — nota {_fmt(round(float(x.nota), 2))}{lab}.", float(x.nota))
                for x in r.tail(bottom).itertuples()]
    return its


def reaction(events: Optional[pd.DataFrame], team: str) -> List[Dict[str, Any]]:
    """Com lances: produção por 15 min conforme o placar (match_patterns.game_state)."""
    if events is None or events.empty:
        return []
    from src.analytics.match_patterns import game_state

    try:
        gs = game_state(events, team).get("estados") or {}
    except Exception:                                  # noqa: BLE001
        return []
    its = []
    for st_, v in gs.items():
        tag = " (amostra pequena)" if v.get("amostra_pequena") else ""
        its.append(item(FATO, f"{st_.capitalize()} por {_fmt(v.get('minutos'))} min{tag}: "
                              f"{_fmt(v.get('finalizacoes_15'))} finalizações e xG {_fmt(v.get('xg_15'))} a cada 15 min; "
                              f"cedeu {_fmt(v.get('finalizacoes_sofridas_15'))}.", v.get("minutos")))
    return its


def limits(level: str) -> List[str]:
    lv = str(level or "").upper()
    if lv == "EVENTS":
        return ["Com lances: dá para ler o jogo por placar e por momento. Comparação com jogos anteriores usa as "
                "estatísticas por jogo da base — fontes diferentes podem medir xG de forma diferente (aproximado).",
                "Não há dado físico (distância, sprints) nesta fonte."]
    return ["Só estatísticas da partida (sem lances): não dá para dizer POR ONDE o time atacou ou sofreu, onde perdeu "
            "a bola, nem a altura do bloco — nada disso é afirmado aqui.",
            "Não há dado físico (distância, sprints) nesta fonte."]


def build(this: Dict[str, Any], hist: pd.DataFrame, team: str, level: str, goals_for: Optional[int] = None,
          goals_against: Optional[int] = None, ratings: Optional[pd.DataFrame] = None,
          plan: Optional[Dict[str, Any]] = None, events: Optional[pd.DataFrame] = None,
          rating_source: str = "") -> Dict[str, Any]:
    """Pós-jogo completo (função pura: recebe os números, não lê o banco)."""
    this = with_ppda(this or {})
    good, bad = worked_failed(this, hist, goals_for, goals_against)
    lv = str(level or "").upper()
    out = {"equipe": team, "nivel": lv,
           "funcionou": good or [item(FATO, "Nenhum ponto claramente acima do rival nem do habitual pelos números.")],
           "falhou": bad or [item(FATO, "Nenhum ponto claramente abaixo do rival nem do habitual pelos números.")],
           "plano": plan_vs_execution(plan, this, hist),
           "ultimos": compare_last(this, hist),
           "individual": individual(ratings, team, source=rating_source),
           "ajustes": adjustments(bad, this) or [item(INTERP, "Sem ajuste urgente apontado pelos números deste jogo.")],
           "reacao": reaction(events, team) if lv == "EVENTS" else [],
           "limites": limits(lv)}
    if not this:
        out["funcionou"] = out["falhou"] = [item(FATO, "Sem estatísticas desta partida na base — só o placar.")]
    return out


def all_claims(pm: Dict[str, Any]) -> List[str]:
    """Texto de todas as afirmações (para testes e conferência)."""
    txt = []
    for k in ("funcionou", "falhou", "individual", "ajustes", "reacao"):
        txt += [x["texto"] for x in pm.get(k) or []]
    txt += [x["texto"] for x in (pm.get("plano") or {}).get("itens") or []]
    txt += [x["texto"] for x in (pm.get("ultimos") or {}).get("itens") or []]
    return txt
