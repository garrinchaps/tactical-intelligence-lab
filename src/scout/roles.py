"""
Rodada 27r — FUNÇÕES TÁTICAS (inspiradas no Football Manager) medidas pelos números reais (FotMob/ESPN).

O FM escolhe o jogador pelo quanto ele executa as exigências de uma FUNÇÃO, não só pela posição. Aqui cada função é
um conjunto de DIMENSÕES com pesos (finalização, criação, progressão, desarme, leitura, proteção da área…), e cada
dimensão é feita de números que a fonte mede de fato (por 90 min e aproveitamentos). O jogador recebe:

* ENCAIXE na função (0–100): percentil de cada número contra jogadores da MESMA família de posição (com 450+ min no
  ano), média ponderada pelos pesos da função, puxada para 50 quando a amostra é pequena (min/(min+900));
* RENDIMENTO ESTIMADO na função: o overall do Scout (a nota, que fica como está) ± até 5 pelo encaixe — é estimativa;
* COBERTURA: quanto dos pesos da função tem número medido (sem número, a dimensão não entra — não vira zero);
* as 3 funções em que ele mais rende (inclusive de posições vizinhas: um lateral pode render como ponta defensivo,
  um zagueiro como volante âncora), com penalidade por jogar fora da posição de origem.

Não medido pelas fontes abertas (e dito em cada função quando pesa): posicionamento sem bola, decisões, velocidade
pura, movimento sem bola, comunicação. Nada disso vira número.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

# número → (rótulo, +1 maior é melhor / −1 menor é melhor)
METRICS: Dict[str, Tuple[str, int]] = {
    "xg_p90": ("xG", 1), "shots_p90": ("finalizações", 1), "shots_on_target_p90": ("no alvo", 1),
    "goals_p90": ("gols", 1), "shot_acc_pct": ("% no alvo", 1), "touches_opp_box_p90": ("toques na área", 1),
    "xa_p90": ("xA", 1), "chances_created_p90": ("passes para finalização", 1), "assists_p90": ("assistências", 1),
    "final_third_passes_p90": ("passes no terço final", 1), "line_breaking_p90": ("passes que quebram linhas", 1),
    "long_balls_p90": ("bolas longas certas", 1), "long_ball_pct": ("% bolas longas", 1),
    "pass_accuracy_pct": ("% de passe", 1), "touches_p90": ("participação (toques)", 1),
    "dribbles_p90": ("dribles certos", 1), "dribble_pct": ("% de drible", 1),
    "crosses_acc_p90": ("cruzamentos certos", 1), "cross_pct": ("% de cruzamento", 1),
    "tackles_p90": ("desarmes", 1), "interceptions_p90": ("interceptações", 1), "recoveries_p90": ("recuperações", 1),
    "clearances_p90": ("cortes", 1), "def_actions_p90": ("ações defensivas", 1), "aerials_won_p90": ("aéreos ganhos", 1),
    "aerial_pct": ("% aéreo", 1), "duels_won_pct": ("% duelos", 1), "dribbled_past_p90": ("vezes driblado", -1),
    "dispossessed_p90": ("perdas de posse", -1), "errors_p90": ("erros que viraram chance", -1),
    "fouls_p90": ("faltas cometidas", -1), "was_fouled_p90": ("faltas sofridas", 1),
    "saves_p90": ("defesas", 1), "sprints_p90": ("sprints (só ligas que medem)", 1),
}

DIMS: Dict[str, Tuple[str, List[str]]] = {
    "finalizacao": ("Finalização", ["xg_p90", "shots_on_target_p90", "goals_p90", "shot_acc_pct"]),
    "presenca": ("Presença na área / sem bola", ["touches_opp_box_p90", "xg_p90", "shots_p90"]),
    "criacao": ("Criação (visão)", ["xa_p90", "chances_created_p90", "assists_p90"]),
    "progressao": ("Progressão por passe", ["final_third_passes_p90", "line_breaking_p90"]),
    "distribuicao": ("Distribuição / circulação", ["pass_accuracy_pct", "touches_p90", "long_balls_p90", "long_ball_pct"]),
    "drible": ("Drible / condução", ["dribbles_p90", "dribble_pct", "was_fouled_p90"]),
    "cruzamento": ("Cruzamento", ["crosses_acc_p90", "cross_pct"]),
    "desarme": ("Desarme / duelo", ["tackles_p90", "duels_won_pct"]),
    "leitura": ("Leitura / antecipação", ["interceptions_p90", "recoveries_p90"]),
    "protecao": ("Proteção da área / jogo aéreo", ["clearances_p90", "aerials_won_p90", "aerial_pct"]),
    "contencao": ("Contenção no 1 contra 1", ["dribbled_past_p90", "duels_won_pct"]),
    "seguranca": ("Segurança com a bola", ["dispossessed_p90", "errors_p90", "pass_accuracy_pct"]),
    "referencia": ("Referência / pivô", ["aerials_won_p90", "was_fouled_p90", "duels_won_pct"]),
    "volume": ("Volume / índice de trabalho", ["touches_p90", "def_actions_p90", "recoveries_p90"]),
    "goleiro": ("Defesa de chutes", ["saves_p90"]),
}

NOT_MEASURED = "posicionamento sem bola, decisões, velocidade pura e movimento sem bola não são medidos pelas fontes abertas"

# função → família, nome em português, nome do FM, missão, pesos por dimensão
ROLES: Dict[str, Dict[str, Any]] = {}


def _r(rid, fam, nome, fm, missao, **w):
    ROLES[rid] = {"familia": fam, "nome": nome, "fm": fm, "missao": missao, "pesos": w}


_r("gk", "GK", "Goleiro", "Goalkeeper", "defender a baliza sem riscos", goleiro=.6, seguranca=.2, distribuicao=.2)
_r("sk", "GK", "Goleiro líbero", "Sweeper Keeper", "defender a profundidade e participar da saída",
   goleiro=.4, distribuicao=.35, leitura=.15, seguranca=.1)
_r("fb", "FB", "Lateral", "Full Back", "equilibrar defesa e apoio pelo lado",
   desarme=.2, contencao=.2, leitura=.15, cruzamento=.15, progressao=.15, seguranca=.15)
_r("wb", "FB", "Lateral ofensivo", "Wing Back", "amplitude, chegada e criação pelo lado",
   cruzamento=.25, criacao=.2, drible=.2, progressao=.15, desarme=.1, leitura=.1)
_r("iwb", "FB", "Lateral invertido", "Inverted Wing Back", "fechar por dentro e construir como meio-campista",
   distribuicao=.25, progressao=.25, leitura=.2, desarme=.15, seguranca=.15)
_r("cwb", "FB", "Ala completo", "Complete Wing Back", "dominar o corredor inteiro, ida e volta",
   cruzamento=.2, drible=.2, criacao=.2, progressao=.15, desarme=.15, volume=.1)
_r("nnfb", "FB", "Lateral defensivo", "No-Nonsense Full Back", "defender primeiro, sem riscos",
   desarme=.3, contencao=.3, protecao=.25, leitura=.15)
_r("cd", "CB", "Zagueiro", "Central Defender", "proteger a área e a linha", desarme=.25, protecao=.3, leitura=.25, contencao=.2)
_r("bpd", "CB", "Zagueiro construtor", "Ball Playing Defender", "defender e quebrar linhas com o passe",
   distribuicao=.25, progressao=.25, protecao=.2, desarme=.15, leitura=.15)
_r("lib", "CB", "Líbero", "Libero", "cobrir espaços e sair conduzindo", leitura=.3, progressao=.25, distribuicao=.25, contencao=.2)
_r("stp", "CB", "Zagueiro de antecipação", "Stopper", "sair da linha e atacar o portador",
   desarme=.35, contencao=.25, protecao=.2, leitura=.2)
_r("cov", "CB", "Zagueiro de cobertura", "Cover", "controlar a profundidade e cobrir a linha",
   leitura=.4, contencao=.35, protecao=.25)
_r("dm", "MID", "Volante", "Defensive Midfielder", "proteger a defesa e distribuir simples",
   leitura=.3, desarme=.3, distribuicao=.2, seguranca=.2)
_r("anc", "MID", "Volante âncora", "Anchor", "ficar na posição e fechar o meio",
   leitura=.35, desarme=.25, protecao=.2, seguranca=.2)
_r("hb", "MID", "Volante que recua entre os zagueiros", "Half Back", "formar a linha de 3 na saída",
   distribuicao=.3, leitura=.25, desarme=.2, seguranca=.15, protecao=.1)
_r("reg", "MID", "Regista", "Regista", "ditar o ritmo de trás", progressao=.35, distribuicao=.3, criacao=.25, seguranca=.1)
_r("vol2", "MID", "Segundo volante", "Segundo Volante", "sair de trás e chegar à frente",
   progressao=.2, desarme=.2, finalizacao=.15, volume=.2, leitura=.15, presenca=.1)
_r("b2b", "MID", "Box-to-box", "Box-to-Box Midfielder", "contribuir nas duas áreas",
   volume=.25, desarme=.2, progressao=.2, finalizacao=.15, presenca=.1, leitura=.1)
_r("bwm", "MID", "Recuperador de bolas", "Ball Winning Midfielder", "pressionar e roubar",
   desarme=.4, leitura=.3, volume=.2, contencao=.1)
_r("mez", "MID", "Mezzala", "Mezzala", "atacar o meio-espaço e combinar", drible=.2, progressao=.25, criacao=.25,
   presenca=.15, finalizacao=.15)
_r("car", "MID", "Carrilero", "Carrilero", "cobrir o corredor desde o meio", volume=.25, desarme=.2, leitura=.2,
   progressao=.2, cruzamento=.15)
_r("dlp", "MID", "Armador recuado", "Deep-Lying Playmaker", "organizar de trás", distribuicao=.3, progressao=.35,
   criacao=.2, seguranca=.15)
_r("rpm", "MID", "Armador móvel", "Roaming Playmaker", "aparecer em todo lugar e levar a bola",
   progressao=.3, drible=.2, criacao=.25, volume=.25)
_r("am", "AM", "Meia ofensivo", "Attacking Midfielder", "criar entre linhas e atacar a área",
   criacao=.3, finalizacao=.2, presenca=.2, drible=.15, progressao=.15)
_r("ap", "AM", "Armador avançado", "Advanced Playmaker", "criar a última bola", criacao=.4, progressao=.3, drible=.15,
   seguranca=.15)
_r("treq", "AM", "Trequartista", "Trequartista", "liberdade criativa e imprevisível", criacao=.3, drible=.25,
   finalizacao=.25, presenca=.2)
_r("ss", "AM", "Atacante sombra", "Shadow Striker", "chegar de trás para finalizar", finalizacao=.35, presenca=.35,
   drible=.15, criacao=.15)
_r("eng", "AM", "Enganche", "Enganche", "ser o cérebro parado entre as linhas", criacao=.45, progressao=.3, seguranca=.25)
_r("w", "WIDE", "Ponta", "Winger", "abrir o campo, driblar e cruzar", drible=.3, cruzamento=.3, criacao=.25, progressao=.15)
_r("iw", "WIDE", "Ponta invertido", "Inverted Winger", "cortar para dentro e combinar", drible=.25, criacao=.3,
   progressao=.25, finalizacao=.2)
_r("if", "WIDE", "Atacante pelo lado", "Inside Forward", "atacar a área como 2º atacante", finalizacao=.35, presenca=.25,
   drible=.25, criacao=.15)
_r("wp", "WIDE", "Armador aberto", "Wide Playmaker", "organizar a partir do lado", criacao=.35, progressao=.35,
   distribuicao=.15, drible=.15)
_r("raum", "WIDE", "Raumdeuter", "Raumdeuter", "achar o espaço vazio na área", presenca=.4, finalizacao=.45, criacao=.15)
_r("cw", "WIDE", "Ponta completo", "Complete Winger", "drible, cruzamento, gol e volta", drible=.2, cruzamento=.2,
   criacao=.2, finalizacao=.2, volume=.1, desarme=.1)
_r("dw", "WIDE", "Ponta defensivo", "Defensive Winger", "fechar o lado e sair no contra-ataque",
   desarme=.3, leitura=.2, volume=.2, cruzamento=.15, criacao=.15)
_r("af", "ST", "Atacante de profundidade", "Advanced Forward", "atacar as costas e finalizar",
   finalizacao=.45, presenca=.3, drible=.15, criacao=.1)
_r("pf", "ST", "Atacante pressionador", "Pressing Forward", "pressionar a saída e finalizar",
   volume=.25, desarme=.2, leitura=.2, finalizacao=.25, presenca=.1)
_r("tf", "ST", "Homem-alvo", "Target Forward", "segurar de costas e ganhar pelo alto",
   referencia=.5, presenca=.2, finalizacao=.2, criacao=.1)
_r("f9", "ST", "Falso 9", "False Nine", "recuar para criar superioridade", criacao=.35, progressao=.3, drible=.2,
   finalizacao=.15)
_r("dlf", "ST", "Atacante recuado", "Deep-Lying Forward", "ligar o meio ao ataque", criacao=.3, referencia=.2,
   progressao=.25, finalizacao=.25)
_r("cf", "ST", "Atacante completo", "Complete Forward", "fazer tudo no ataque", finalizacao=.3, criacao=.2, drible=.15,
   referencia=.15, presenca=.2)
_r("p", "ST", "Finalizador", "Poacher", "viver na área e finalizar", finalizacao=.55, presenca=.45)

FAMILY_OF = {"GK": "GK", "CB": "CB", "LB": "FB", "RB": "FB", "LWB": "FB", "RWB": "FB", "DM": "MID", "CM": "MID",
             "AM": "AM", "LM": "WIDE", "RM": "WIDE", "LW": "WIDE", "RW": "WIDE", "ST": "ST"}
FAMILY_LABEL = {"GK": "goleiro", "CB": "zagueiro", "FB": "lateral/ala", "MID": "volante/meia central",
                "AM": "meia ofensivo", "WIDE": "ponta/meia aberto", "ST": "centroavante"}
# posições vizinhas onde ele pode render (penalidade por jogar fora da origem)
ADJ = {"CB": ["FB", "MID"], "FB": ["CB", "WIDE", "MID"], "MID": ["CB", "AM", "FB"], "AM": ["MID", "WIDE", "ST"],
       "WIDE": ["AM", "FB", "ST"], "ST": ["AM", "WIDE"], "GK": []}
OUT_OF_POSITION = 6.0


def family(papel: Any) -> str:
    return FAMILY_OF.get(str(papel or "").upper(), "")


def roles_of(fam: str) -> List[str]:
    return [k for k, v in ROLES.items() if v["familia"] == fam]


# ---------------------------------------------------------------------------------------------- régua por família
_REF: Dict[Any, Dict[str, Dict[str, np.ndarray]]] = {}


def reference(u: pd.DataFrame, min_minutes: int = 450) -> Dict[str, Dict[str, np.ndarray]]:
    """família → número → valores ordenados (jogadores com 450+ min no ano). Memorizado por fotografia."""
    key = (id(u), len(u))
    if key in _REF:
        return _REF[key]
    out: Dict[str, Dict[str, np.ndarray]] = {}
    if u is None or u.empty or "papel" not in u:
        return out
    m = pd.to_numeric(u.get("minutos_12m"), errors="coerce").fillna(0)
    fam = u["papel"].map(family)
    for f in set(fam) - {""}:
        sub = u[(fam == f) & (m >= min_minutes)]
        out[f] = {}
        for k in METRICS:
            if k in sub:
                v = pd.to_numeric(sub[k], errors="coerce").dropna().values
                if len(v) >= 20:
                    out[f][k] = np.sort(v)
    # família com pouca gente (base pequena / posição rara): o número que faltar usa a régua de todos de linha
    allo = u[(fam != "") & (fam != "GK") & (m >= min_minutes)]
    base = {k: np.sort(pd.to_numeric(allo[k], errors="coerce").dropna().values) for k in METRICS if k in allo}
    base = {k: v for k, v in base.items() if len(v) >= 20}
    for f in set(FAMILY_OF.values()):
        merged = dict(base) if f != "GK" else {}
        merged.update(out.get(f, {}))
        out[f] = merged
    if len(_REF) > 4:
        _REF.clear()
    _REF[key] = out
    return out


def _pct(arr: np.ndarray, v: float, sign: int) -> float:
    p = 100.0 * np.searchsorted(arr, v, side="right") / len(arr)
    return p if sign > 0 else 100.0 - p


def metrics_from_row(row: Dict[str, Any]) -> Dict[str, float]:
    out = {}
    for k in METRICS:
        v = pd.to_numeric(row.get(k), errors="coerce") if hasattr(row, "get") else np.nan
        if pd.notna(v):
            out[k] = float(v)
    return out


FOTMOB_TO = {"xg": "xg_p90", "totalShots": "shots_p90", "shotsOnTarget": "shots_on_target_p90", "totalGoals": "goals_p90",
             "touches_opp_box": "touches_opp_box_p90", "xa": "xa_p90", "chances_created": "chances_created_p90",
             "goalAssists": "assists_p90", "passes_into_final_third": "final_third_passes_p90",
             "line_breaking_passes": "line_breaking_p90", "long_balls_accurate": "long_balls_p90", "touches": "touches_p90",
             "dribbles_succeeded": "dribbles_p90", "successful_dribbles": "dribbles_p90", "accurate_crosses": "crosses_acc_p90",
             "matchstats.headers.tackles": "tackles_p90", "tackles": "tackles_p90", "interceptions": "interceptions_p90",
             "recoveries": "recoveries_p90", "clearances": "clearances_p90", "defensive_actions": "def_actions_p90",
             "aerials_won": "aerials_won_p90", "dribbled_past": "dribbled_past_p90", "dispossessed": "dispossessed_p90",
             "errors_led_to_goal": "errors_p90", "foulsCommitted": "fouls_p90", "was_fouled": "was_fouled_p90",
             "saves": "saves_p90", "sprints": "sprints_p90"}


def metrics_from_fotmob(per90: Dict[str, Any], totals: Dict[str, Any]) -> Dict[str, float]:
    """Números do Comparar (FotMob, por 90 no recorte escolhido) → as mesmas chaves da régua."""
    out: Dict[str, float] = {}
    for k, dst in FOTMOB_TO.items():
        v = pd.to_numeric((per90 or {}).get(k), errors="coerce")
        if pd.notna(v) and dst not in out:
            out[dst] = float(v)
    T = totals or {}

    def rate(ok, tot, dst):
        a, b = pd.to_numeric(T.get(ok), errors="coerce"), pd.to_numeric(T.get(tot), errors="coerce")
        if pd.notna(a) and pd.notna(b) and b >= 6:
            out[dst] = float(100 * a / b)
    rate("accurate_passes", "accurate_passes_total", "pass_accuracy_pct")
    rate("aerials_won", "aerials_won_total", "aerial_pct")
    rate("dribbles_succeeded", "dribbles_succeeded_total", "dribble_pct")
    rate("accurate_crosses", "accurate_crosses_total", "cross_pct")
    rate("long_balls_accurate", "long_balls_accurate_total", "long_ball_pct")
    rate("shotsOnTarget", "totalShots", "shot_acc_pct")
    dw, dl = pd.to_numeric(T.get("duel_won"), errors="coerce"), pd.to_numeric(T.get("duel_lost"), errors="coerce")
    if pd.notna(dw) and pd.notna(dl) and dw + dl >= 6:
        out["duels_won_pct"] = float(100 * dw / (dw + dl))
    return out


# ---------------------------------------------------------------------------------------------- encaixe
def dim_scores(metrics: Dict[str, float], ref_fam: Dict[str, np.ndarray]) -> Dict[str, Dict[str, Any]]:
    out = {}
    for d, (lab, keys) in DIMS.items():
        parts = [(k, _pct(ref_fam[k], metrics[k], METRICS[k][1])) for k in keys if k in metrics and k in ref_fam]
        if parts:
            out[d] = {"rotulo": lab, "pct": float(np.mean([p for _, p in parts])), "numeros": parts}
    return out


def fit(metrics: Dict[str, float], ref_fam: Dict[str, np.ndarray], role: str, minutes: float = 900,
        ovr: Optional[float] = None, natural: bool = True) -> Dict[str, Any]:
    spec = ROLES[role]
    ds = dim_scores(metrics, ref_fam)
    w = spec["pesos"]
    have = {d: wt for d, wt in w.items() if d in ds}
    cov = sum(have.values()) / sum(w.values())
    if not have:
        return {"funcao": role, "nome": spec["nome"], "fm": spec["fm"], "encaixe": None, "cobertura": 0.0}
    raw = sum(ds[d]["pct"] * wt for d, wt in have.items()) / sum(have.values())
    shrink = minutes / (minutes + 900) if minutes else .3
    # rodada 28m: a média de percentis puxa todo mundo para o meio (P90 em finalização e P65 no resto dá ~72) — um
    # atacante de profundidade claro (Kaio Jorge) ficava em 74. Escala esticada (×1,5) e a cobertura só pesa abaixo de 50%.
    score = float(np.clip(50 + (raw - 50) * 1.5 * shrink * min(1.0, .5 + cov), 1, 99))
    if not natural:
        score -= OUT_OF_POSITION
    strengths = sorted([(ds[d]["rotulo"], ds[d]["pct"]) for d in have if ds[d]["pct"] >= 70], key=lambda x: -x[1])
    limits = sorted([(ds[d]["rotulo"], ds[d]["pct"]) for d in have if ds[d]["pct"] <= 35], key=lambda x: x[1])
    missing = [DIMS[d][0] for d in w if d not in ds]
    est = None if ovr is None or pd.isna(ovr) else float(np.clip(ovr + .12 * (score - 50), ovr - 5, ovr + 5))
    return {"funcao": role, "nome": spec["nome"], "fm": spec["fm"], "missao": spec["missao"],
            "encaixe": round(float(score), 1), "cobertura": round(cov, 2), "rendimento_estimado": None if est is None else round(est),
            "fortes": strengths, "limites": limits, "sem_numero": missing, "dimensoes": ds, "natural": natural,
            "minutos": minutes}


def best_roles(metrics: Dict[str, float], fam: str, refs: Dict[str, Dict[str, np.ndarray]], minutes: float = 900,
               ovr: Optional[float] = None, k: int = 3, neighbors: bool = True) -> List[Dict[str, Any]]:
    """As funções em que ele mais rende: as da posição de origem + as das vizinhas (com penalidade)."""
    out = []
    fams = [fam] + (ADJ.get(fam, []) if neighbors else [])
    for f in fams:
        ref = refs.get(f) or {}
        if not ref:
            continue
        for rid in roles_of(f):
            r = fit(metrics, ref, rid, minutes, ovr, natural=(f == fam))
            if r.get("encaixe") is not None and r["cobertura"] >= .5:
                r["familia"] = f
                out.append(r)
    out.sort(key=lambda x: -x["encaixe"])
    return out[:k]


def explain(r: Dict[str, Any], who: str) -> str:
    """Leitura em linguagem de futebol do encaixe numa função."""
    if r.get("encaixe") is None:
        return f"{who}: sem números suficientes para a função {r.get('nome')}."
    lvl = ("encaixe muito bom" if r["encaixe"] >= 70 else "bom encaixe" if r["encaixe"] >= 60 else
           "encaixe razoável" if r["encaixe"] >= 48 else "encaixe fraco")
    txt = f"{who} como **{r['nome']}** ({r['fm']}): {lvl} ({r['encaixe']:.0f}/100"
    if r.get("rendimento_estimado") is not None:
        txt += f", rendimento estimado {r['rendimento_estimado']}"
    txt += ")."
    if r.get("fortes"):
        txt += " Sustenta: " + ", ".join(f"{a.lower()} (melhor que {p:.0f}%)" for a, p in r["fortes"][:3]) + "."
    if r.get("limites"):
        txt += " Pesa contra: " + ", ".join(f"{a.lower()} (melhor que só {p:.0f}%)" for a, p in r["limites"][:2]) + "."
    if not r.get("natural", True):
        txt += " Fora da posição de origem (já descontado)."
    return txt
