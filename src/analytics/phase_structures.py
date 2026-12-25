"""Rodada 28n — desenho COM e SEM a bola pelo PERFIL de cada titular (pedido do usuário + mandato E da Mesa).

Um time que defende num 4-2-3-1 pode atacar num 3-2-4-1 (lateral fica como 3º zagueiro), num 3-1-5-1 (volante baixa
entre os zagueiros), num 2-3-5 (lateral entra no meio) ou num 3-2-2-3 (meia/ponta volta para a linha de 2) — depende de
QUEM está em campo. Este módulo lê o perfil medido de cada titular (percentis contra a mesma família de posição, régua
de `src/scout/roles.py`: cruzamento, drible, criação, presença na área, distribuição, progressão, desarme, leitura,
proteção da área, volume…) e monta, para cada mecanismo conhecido, quem faria cada papel, por quê (com o número) e a
força da evidência. Sem coordenadas, NADA disto é posição medida em campo: é HIPÓTESE de estrutura sustentada pelos
perfis — o texto sempre diz isso. Com lances, a página continua mostrando as posições médias medidas.

Funções puras (testáveis): `player_traits`, `possession_variants`, `defensive_shape`, `school_match`.
Entrada do banco: `team_structures(db, names)`.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

BACK = {"CB", "LCB", "RCB"}
FB_L = {"LB", "LWB"}
FB_R = {"RB", "RWB"}
DM = {"DM", "CDM", "LDM", "RDM"}
CM = {"CM", "LCM", "RCM"}
AM = {"AM", "CAM"}
W_L = {"LW", "LM", "LAM"}
W_R = {"RW", "RM", "RAM"}
ST = {"ST", "CF", "LS", "RS", "SS"}


def _p(d: Dict[str, float], k: str) -> Optional[float]:
    v = (d or {}).get(k)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if np.isfinite(v) else None


def _avg(d: Dict[str, float], keys: Sequence[str]) -> Optional[float]:
    vals = [x for x in (_p(d, k) for k in keys) if x is not None]
    return float(np.mean(vals)) if vals else None


def player_traits(dims: Dict[str, float]) -> Dict[str, Optional[float]]:
    """Traços 0–100 (50 = típico da posição) a partir das dimensões medidas. None = sem número."""
    return {
        "amplitude": _avg(dims, ["cruzamento", "drible"]),                 # dá largura e vai à linha de fundo
        "por_dentro": _avg(dims, ["criacao", "progressao", "presenca"]),     # joga no meio-espaço
        "area": _avg(dims, ["presenca", "finalizacao"]),                     # pisa na área
        "construcao": _avg(dims, ["distribuicao", "progressao", "seguranca"]),
        "defesa": _avg(dims, ["desarme", "leitura", "protecao", "contencao"]),
        "aereo": _avg(dims, ["protecao", "referencia"]),
        "volume": _avg(dims, ["volume", "leitura"]),
        "ofensivo": _avg(dims, ["cruzamento", "criacao", "drible", "presenca"]),
    }


def _role_group(code: str) -> str:
    c = str(code or "").upper()
    for name, s in (("GK", {"GK"}), ("CB", BACK), ("LB", FB_L), ("RB", FB_R), ("DM", DM), ("CM", CM), ("AM", AM),
                    ("LW", W_L), ("RW", W_R), ("ST", ST)):
        if c in s:
            return name
    return c


def _ev(v: Optional[float]) -> str:
    return "sem número" if v is None else f"{v:.0f}/100"


def _strength(score: float, n_known: int) -> str:
    if n_known < 2:
        return "fraca (poucos números dos jogadores envolvidos)"
    return "forte" if score >= 66 else "média" if score >= 56 else "fraca"


def possession_variants(lineup: List[Tuple[str, str]], dims: Dict[str, Dict[str, float]],
                        team: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Estruturas com a bola possíveis para ESTE XI, cada uma com quem faz o quê, porquê e força da evidência.

    lineup: [(nome, código da posição na escalação)]; dims: {nome: {dimensão: percentil}}; team: perfil do time
    (posse_pct, cruzamentos, ppda_aprox relativos à liga, opcionais)."""
    g: Dict[str, List[str]] = {}
    for name, code in lineup:
        g.setdefault(_role_group(code), []).append(name)
    tr = {n: player_traits(dims.get(n) or {}) for n, _ in lineup}

    def t(n, k):
        return tr.get(n, {}).get(k)

    def val(x, default=50.0):
        return default if x is None else x

    out: List[Dict[str, Any]] = []
    lbs, rbs = g.get("LB", []), g.get("RB", [])
    cbs, dms, cms, ams = g.get("CB", []), g.get("DM", []), g.get("CM", []), g.get("AM", [])
    lws, rws, sts = g.get("LW", []), g.get("RW", []), g.get("ST", [])
    fbs = [(n, "esquerdo") for n in lbs[:1]] + [(n, "direito") for n in rbs[:1]]
    mids = dms + cms

    def wingers_text() -> Tuple[List[str], List[str]]:
        roles, ev = [], []
        for n, side in [(x, "esquerda") for x in lws[:1]] + [(x, "direita") for x in rws[:1]]:
            a, d, ar = t(n, "amplitude"), t(n, "por_dentro"), t(n, "area")
            if ar is not None and ar >= 70 and val(a) < 60:
                roles.append(f"{n} pisa na área como 2º atacante pela {side} (a bola flutua para o outro lado)")
            elif d is not None and val(d) >= val(a) + 8:
                roles.append(f"{n} fecha por dentro, no meio-espaço da {side}")
            else:
                roles.append(f"{n} fica aberto pela {side}, dando largura")
            ev.append(f"{n}: largura {_ev(a)} · por dentro {_ev(d)} · área {_ev(ar)}")
        return roles, ev

    # ---------------------------------------------------------------- A. lateral fica como 3º zagueiro (3-2-4-1)
    if len(cbs) == 2 and len(fbs) == 2:
        (f1, s1), (f2, s2) = sorted(fbs, key=lambda f: val(t(f[0], "ofensivo")) - val(t(f[0], "defesa")))
        stay, go = f1, f2
        gap = val(t(go, "ofensivo")) - val(t(stay, "ofensivo"))
        score = 50 + .45 * gap + .25 * (val(t(stay, "defesa")) - 50) + .2 * (val(t(go, "amplitude")) - 50)
        line2 = mids[:2] if len(mids) >= 2 else mids + ams[:1]
        wr, wev = wingers_text()
        both = t(stay, "ofensivo") is not None and t(go, "ofensivo") is not None        # rodada 34: sem o número dos dois, não dá para dizer quem fica
        roles = [f"{stay} (lateral {s1}) fica atrás e forma a linha de 3 com {', '.join(cbs)}",
                 f"{go} (lateral {s2}) sobe e dá a largura do lado {s2}"] if both else \
            [f"um dos laterais ({f1} ou {f2}) fica atrás e forma a linha de 3 com {', '.join(cbs)}", "o outro sobe e dá a largura do lado dele"]
        if line2:
            roles.append(f"{' e '.join(line2)} formam a linha de 2 na frente da defesa, sempre como linha de passe")
        roles += wr
        known = sum(x is not None for x in (t(stay, "ofensivo"), t(go, "ofensivo"), t(stay, "defesa")))
        out.append({"id": "3241_lateral_fixo", "com_bola": "3-2-4-1", "nome": "Saída de 3 com um lateral fixo",
                    "papeis": roles, "pontuacao": round(float(np.clip(score, 1, 99)), 1),
                    "evidencia": [f"{stay}: ofensivo {_ev(t(stay, 'ofensivo'))} · defesa {_ev(t(stay, 'defesa'))}",
                                  f"{go}: ofensivo {_ev(t(go, 'ofensivo'))} · largura {_ev(t(go, 'amplitude'))}"] + wev,
                    "forca": _strength(score, known),
                    "por_que": f"os dois laterais têm perfis {'diferentes' if gap >= 8 else 'parecidos'} (diferença ofensiva de {gap:.0f} pontos): o mais "
                               f"defensivo segura a sobra e o outro vira ala" if both else
                               "desenho possível com dois laterais; sem os números dos dois na temporada, não dá para dizer qual fica e qual sobe"})

    # ---------------------------------------------------------------- B. volante baixa entre os zagueiros (3-1-5-1)
    if len(cbs) == 2 and dms + cms:
        piv = max(mids, key=lambda n: val(t(n, "construcao")) - .5 * val(t(n, "area")))
        both_up = np.mean([val(t(n, "ofensivo")) for n, _ in fbs]) if fbs else 50.0
        score = 50 + .5 * (val(t(piv, "construcao")) - 50) + .35 * (both_up - 50)
        others = [m for m in mids if m != piv]
        wr, wev = wingers_text()
        roles = [f"{piv} baixa entre os zagueiros ({', '.join(cbs)}) e vira o 3º homem da saída"]
        if fbs:
            roles.append(f"os laterais ({', '.join(n for n, _ in fbs)}) sobem juntos até a linha do meio/ataque")
        if others:
            roles.append(f"{' e '.join(others[:2])} ficam à frente como apoio do meio (a linha de 1 ou de 2)")
        roles += wr
        known = sum(x is not None for x in (t(piv, "construcao"),) + tuple(t(n, "ofensivo") for n, _ in fbs))
        out.append({"id": "saida_lavolpiana", "com_bola": "3-1-5-1" if len(others) <= 1 else "3-1-2-3-1",
                    "nome": "Volante entre os zagueiros (saída lavolpiana)", "papeis": roles,
                    "pontuacao": round(float(np.clip(score, 1, 99)), 1),
                    "evidencia": [f"{piv}: construção {_ev(t(piv, 'construcao'))} · área {_ev(t(piv, 'area'))}"]
                    + [f"{n}: ofensivo {_ev(t(n, 'ofensivo'))}" for n, _ in fbs] + wev,
                    "forca": _strength(score, known),
                    "por_que": "o volante que mais constrói libera os DOIS laterais para atacar ao mesmo tempo"})

    # ---------------------------------------------------------------- C. lateral por dentro (2-3-5 / 3-2-5)
    for n, side in fbs:
        d, a = t(n, "construcao"), t(n, "amplitude")
        if d is None:
            continue
        score = 50 + .55 * (d - 50) - .35 * (val(a) - 50)
        other = [m for m, s in fbs if m != n]
        wr, wev = wingers_text()
        roles = [f"{n} (lateral {side}) entra no meio ao lado de {(' e '.join(dms[:1] or cms[:1])) or 'o volante'} "
                 f"(lateral invertido)", f"os pontas seguram a largura — o do lado {side} fica bem aberto"]
        if other:
            roles.append(f"{other[0]} decide a linha de trás: fica (3-2-5) ou também sobe (2-3-5)")
        roles += wr
        out.append({"id": f"lateral_invertido_{side}", "com_bola": "3-2-5" if other else "2-3-5",
                    "nome": f"Lateral {side} por dentro", "papeis": roles, "pontuacao": round(float(np.clip(score, 1, 99)), 1),
                    "evidencia": [f"{n}: construção {_ev(d)} · largura {_ev(a)}"] + wev,
                    "forca": _strength(score, 1 + (a is not None)),
                    "por_que": "lateral que distribui bem e cruza pouco rende mais no meio do que na linha de fundo"})

    # ---------------------------------------------------------------- D. meia/ponta volta para a linha de 2 (3-2-2-3)
    cands = ams + lws[:1] + rws[:1]
    if cands and len(cbs) == 2:
        back = max(cands, key=lambda n: val(t(n, "construcao")) + .5 * val(t(n, "volume")) - .6 * val(t(n, "area")))
        score = 48 + .45 * (val(t(back, "construcao")) - 50) + .25 * (val(t(back, "volume")) - 50)
        roles = [f"{back} volta para a linha de 2 e dá opção de passe na saída",
                 f"{(dms + cms)[:1][0] if (dms + cms) else 'um volante'} fica na linha de 3 ou ao lado dele",
                 f"a frente fica com 3: {', '.join([x for x in (lws[:1] + sts[:1] + rws[:1]) if x != back]) or 'pontas e centroavante'}"]
        out.append({"id": "meia_volta", "com_bola": "3-2-2-3", "nome": "Meia/ponta volta para a linha de 2",
                    "papeis": roles, "pontuacao": round(float(np.clip(score, 1, 99)), 1),
                    "evidencia": [f"{back}: construção {_ev(t(back, 'construcao'))} · volume {_ev(t(back, 'volume'))} · "
                                  f"área {_ev(t(back, 'area'))}"],
                    "forca": _strength(score, 1 + (t(back, "volume") is not None)),
                    "por_que": "quem tem perfil de construção e trabalho mais do que de área ajuda a sair sob pressão"})

    # ---------------------------------------------------------------- E. sem mudança (o desenho da escalação)
    out.append({"id": "base", "com_bola": "igual ao desenho da escalação", "nome": "Sem rotação (desenho da escalação)",
                "papeis": ["os jogadores ocupam as posições da escalação também com a bola"], "pontuacao": 50.0,
                "evidencia": [], "forca": "referência", "por_que": "linha de comparação para as outras estruturas"})

    # ajuste pelo estilo medido do time: posse alta favorece rotações; jogo direto favorece a estrutura simples
    posse = _p(team or {}, "posse_rel")
    if posse is not None:
        for v in out:
            if v["id"] != "base":
                v["pontuacao"] = round(float(np.clip(v["pontuacao"] + 10 * posse, 1, 99)), 1)
    out.sort(key=lambda v: -v["pontuacao"])
    return out


def defensive_shape(lineup: List[Tuple[str, str]], dims: Dict[str, Dict[str, float]],
                    team: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Desenho SEM a bola: quem acompanha o lateral, quem sobe para pressionar, bloco alto/médio/baixo."""
    g: Dict[str, List[str]] = {}
    for name, code in lineup:
        g.setdefault(_role_group(code), []).append(name)
    tr = {n: player_traits(dims.get(n) or {}) for n, _ in lineup}
    ppda = _p(team or {}, "ppda_rel")           # >0 = deixa trocar passes (marca atrás)
    posse = _p(team or {}, "posse_rel")
    wings = [(n, "esquerda") for n in g.get("LW", [])[:1]] + [(n, "direita") for n in g.get("RW", [])[:1]]
    roles, ev = [], []
    for n, side in wings:
        w = tr[n].get("volume")
        d = tr[n].get("defesa")
        if (w is not None and w >= 55) or (d is not None and d >= 55):
            roles.append(f"{n} recompõe pela {side} e fecha a linha de 4 do meio (acompanha o lateral)")
        else:
            roles.append(f"{n} fica mais alto pela {side} para o contra-ataque (o lateral do lado fica mais exposto)")
        ev.append(f"{n}: volume {_ev(w)} · defesa {_ev(d)}")
    press = [n for n in g.get("AM", []) + g.get("CM", []) if (tr[n].get("volume") or 0) >= 60]
    sts = g.get("ST", [])
    if press and sts:
        shape = "4-4-2"
        roles.append(f"{press[0]} sobe ao lado de {sts[0]} na primeira linha de pressão")
    else:
        shape = "4-5-1" if len(g.get("DM", []) + g.get("CM", [])) >= 2 else "4-4-1-1"
    block = "médio"
    if ppda is not None:
        block = "alto (pressiona a saída)" if ppda <= -.15 else "baixo (espera atrás)" if ppda >= .15 else "médio"
    if block.startswith("baixo") and posse is not None and posse <= -.1:
        tracks = [n for n, _ in wings if (tr[n].get("defesa") or 0) >= 60]
        if tracks:
            shape = "5-4-1"
            roles.append(f"{tracks[0]} vira o 5º defensor quando o time recua")
    return {"desenho": shape, "bloco": block, "papeis": roles, "evidencia": ev,
            "aviso": "estimativa pelo perfil dos jogadores e pelo PPDA aproximado — altura real do bloco não é medida "
                     "sem coordenadas"}


# ------------------------------------------------------------------------------------------- escolas táticas
# Assinaturas em números que as fontes abertas medem (relativos à média da liga: +0,10 = 10% acima). Escrito por nós a
# partir da literatura tática geral; serve para APROXIMAR o time de uma escola, nunca para dizer o que o treinador pensa.
SCHOOLS: List[Dict[str, Any]] = [
    {"id": "posicional", "nome": "Jogo de posição (escola Cruyff/Guardiola)",
     "assinatura": {"posse_rel": .15, "bolas_longas_rel": -.25, "ppda_rel": -.15, "cruzamentos_rel": -.10},
     "ideia": "ocupar as cinco faixas, criar superioridade atrás de cada linha e circular até o homem livre",
     "estruturas": ["3-2-5", "2-3-5", "3-2-4-1"], "fraqueza": "espaço nas costas quando perde a bola com muita gente à frente"},
    {"id": "gegenpressing", "nome": "Pressão pós-perda (escola alemã: Klopp, Rangnick)",
     "assinatura": {"ppda_rel": -.30, "posse_rel": .0, "bolas_longas_rel": .10},
     "ideia": "recuperar a bola em até 5–8 s depois de perder, atacar rápido o rival desorganizado",
     "estruturas": ["4-3-3", "4-2-2-2"], "fraqueza": "bola longa e cansaço no fim; sofre quando a pressão é furada"},
    {"id": "relacional", "nome": "Jogo relacional / funcional (tradição sul-americana)",
     "assinatura": {"posse_rel": .05, "cruzamentos_rel": -.15, "bolas_longas_rel": -.10},
     "ideia": "jogadores se aproximam da bola, tabelas curtas e liberdade de posição em vez de faixas fixas",
     "estruturas": ["sem desenho fixo", "4-2-2-2"], "fraqueza": "lado oposto vazio — virada de jogo rápida castiga"},
    {"id": "reativo", "nome": "Bloco baixo e transição (escola Simeone / italiana clássica)",
     "assinatura": {"posse_rel": -.15, "ppda_rel": .25, "bolas_longas_rel": .15},
     "ideia": "proteger o centro e a área, conceder a bola e atacar os espaços na transição",
     "estruturas": ["4-4-2", "5-4-1"], "fraqueza": "sofre contra bola parada e chute de média distância repetidos"},
    {"id": "direto", "nome": "Jogo direto e segunda bola (escola britânica)",
     "assinatura": {"bolas_longas_rel": .30, "cruzamentos_rel": .25, "posse_rel": -.10},
     "ideia": "bola rápida para o centroavante ou para as costas, ganhar a segunda bola e cruzar muito",
     "estruturas": ["4-4-2", "4-2-3-1"], "fraqueza": "sem a segunda bola, devolve a posse muito rápido"},
    {"id": "build_bait", "nome": "Atrair a pressão na saída (escola De Zerbi)",
     "assinatura": {"posse_rel": .12, "bolas_longas_rel": -.30, "ppda_rel": -.05},
     "ideia": "saída curta com o goleiro, atrair o rival para cima e explorar o espaço que ele deixa",
     "estruturas": ["3-2-5", "4-2-4 com bola"], "fraqueza": "erro na saída vira chance clara do rival"},
]


def school_match(profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Proximidade do perfil do time (relativo à liga) com cada escola — distância nos números que existem."""
    out = []
    for s in SCHOOLS:
        diffs, used = [], []
        for k, target in s["assinatura"].items():
            v = _p(profile, k)
            if v is None:
                continue
            diffs.append((v - target) ** 2)
            used.append(k)
        if len(used) < 2:
            continue
        dist = float(np.sqrt(np.mean(diffs)))
        out.append({"id": s["id"], "nome": s["nome"], "proximidade": round(float(np.clip(100 * (1 - dist / .45), 0, 100))),
                    "ideia": s["ideia"], "estruturas": s["estruturas"], "fraqueza": s["fraqueza"], "numeros": used})
    out.sort(key=lambda d: -d["proximidade"])
    return out


# ------------------------------------------------------------------------------------------------- banco
def _team_rel(st: Optional[Dict[str, Any]]) -> Dict[str, float]:
    prof = (st or {}).get("perfil") or {}
    ref = (st or {}).get("referencia") or {}
    out = {}
    for k, dst in (("posse_pct", "posse_rel"), ("ppda_aprox", "ppda_rel"), ("cruzamentos", "cruzamentos_rel"),
                   ("pct_bolas_longas", "bolas_longas_rel")):
        try:
            a, b = float(prof[k]), float(ref[k])
            if np.isfinite(a) and np.isfinite(b) and b:
                out[dst] = (a - b) / abs(b)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _player_dims(names: Sequence[str], club: str) -> Dict[str, Dict[str, float]]:
    """Percentis das dimensões de cada titular pela fotografia do Scout (régua da mesma família de posição)."""
    out: Dict[str, Dict[str, float]] = {}
    try:
        from src.scout import roles as R
        from src.scout import snapshot as S

        u = S.cached_universe()
        if u is None or getattr(u, "empty", True):
            return out
        refs = R.reference(u)
        for n in names:
            try:
                row = S.find_player(n, names=[n], club=club)
            except Exception:
                row = None
            if row is None:
                continue
            row = row if isinstance(row, dict) else (row.to_dict() if hasattr(row, "to_dict") else {})
            fam = R.family(row.get("papel") or row.get("posicao"))
            ref = refs.get(fam) or {}
            if not ref:
                continue
            ds = R.dim_scores(R.metrics_from_row(row), ref)
            out[n] = {d: v["pct"] for d, v in ds.items()}
    except Exception:                                   # noqa: BLE001 — sem Scout, as estruturas ficam sem número
        return out
    return out


def team_structures(db, names: Sequence[str], st: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Estruturas com e sem a bola do XI mais recente do time + escola tática mais próxima."""
    names = list(dict.fromkeys(names))
    if not names:
        return None
    ph = ",".join("?" * len(names))
    try:
        from src.data_hub.gender import comp_sql

        gsql = comp_sql(list(names), "m")
    except Exception:
        gsql = ""
    with db.connect() as conn:
        last = conn.execute(
            f"SELECT l.match_id, MAX(l.formation), MAX(m.match_date), MAX(l.team_name) FROM match_lineups l "
            f"JOIN matches m ON m.match_id = l.match_id WHERE l.team_name IN ({ph}) AND l.is_starter = 1{gsql} "
            f"GROUP BY l.match_id HAVING COUNT(*) >= 10 ORDER BY MAX(m.match_date) DESC LIMIT 1", names).fetchone()
        if not last:
            return None
        rows = conn.execute("SELECT player_name, position FROM match_lineups WHERE match_id = ? AND team_name = ? "
                            "AND is_starter = 1", (int(last[0]), str(last[3]))).fetchall()
    try:
        from src.squad.formations import natural_role
    except Exception:                                   # noqa: BLE001
        natural_role = None
    lineup = [(str(n), (natural_role("", p) if natural_role else "") or str(p or "").upper()) for n, p in rows]
    if st is None:
        try:
            from src.analytics.tactical_identity import stats_identity

            st = stats_identity(db, names, 20)
        except Exception:                               # noqa: BLE001
            st = {}
    rel = _team_rel(st)
    dims = _player_dims([n for n, _ in lineup], str(last[3]))
    return {"jogo": str(last[2])[:10], "desenho_escalacao": str(last[1] or ""), "titulares": lineup,
            "com_bola": possession_variants(lineup, dims, rel), "sem_bola": defensive_shape(lineup, dims, rel),
            "escolas": school_match(rel), "perfil_relativo": {k: round(v, 2) for k, v in rel.items()},
            "jogadores_com_numeros": len(dims),
            "aviso": "Hipóteses de estrutura pelo perfil medido de cada titular (percentil na posição) e pelo estilo do "
                     "time (posse, PPDA aproximado, bolas longas, cruzamentos). Sem coordenadas não há posição medida "
                     "em campo — confirmar no vídeo."}
