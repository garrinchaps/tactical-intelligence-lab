"""
Rodada 27r — perguntas de treinador sobre CENÁRIOS (pelos lances do jogo):

* quem sofreu/quem mais marcou um jogador ("quem foi o jogador que mais sofreu para marcar o Messi?");
* substituto pelas características ("se o Messi não jogasse / se o Mbappé se machucasse, quem entraria?");
* marcação individual hipotética ("e se o Camavinga perseguisse o Messi pelo campo todo?");
* quem poderia entrar para mudar o jogo (pela deficiência de um titular).

Tudo sai dos lances (StatsBomb: coordenadas, ataque para a direita de cada time). O que depende de movimento sem bola,
cansaço ou instrução do técnico é dito como hipótese — nunca vira número.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.intelligence.lab_ai.reasoning import Game, _block, _f, _fold, fmt

WHO_MARKED = re.compile(r"(sofreu|penou|teve dificuldade|se complicou|apanhou)\w* (para|pra|em|com|ao) marca|"
                        r"quem (mais )?(marcava|pegava|parou|segurou|cuidou d|anulou|travou)\w* (o |a )?(?!gol|jogo|time|placar)\w+|"
                        r"quem marcou (o |a )(?!gol|primeiro|segundo|terceiro|ultimo|penalti)\w+$|"
                        r"quem (ficou|estava) (na marcacao|marcando)|marcador d")
REPLACE = re.compile(r"(se|caso) (o |a )?\w+ (nao jogasse|nao jogar|se machucasse|se machucar|se lesionasse|ficasse fora|"
                     r"fosse expulso|estivesse suspenso|desfalcasse)|substitut[oa] (d|para|pro)|melhor substitut|"
                     r"(colocaria|colocar|poria|botaria|escalaria|entraria) (em|no) (seu|o) lugar|no lugar d")
MAN_MARK = re.compile(r"marca\w* individual|perseguind|perseguir|colad[oa] (no|em)|homem a homem|individualmente|"
                      r"encaixad[oa] (no|em)|cola(r|sse) (no|em)")
BENCH = re.compile(r"(poderia|podia|deveria|devia) entrar|entrar (em campo|no jogo|e mudar)|quem (colocar|entra|eu colocaria)|"
                   r"(jogador|atleta) .* (entrar|mudar o jogo)|mudar o jogo .* (entrar|jogador)")


def _ev(g: Game) -> Optional[pd.DataFrame]:
    df = g.events
    if df is None or getattr(df, "empty", True) or "type_name" not in df:
        return None
    per = pd.to_numeric(df.get("period"), errors="coerce")
    d = df[per.fillna(1) < 5].copy()
    d["_t"] = (pd.to_numeric(d["period"], errors="coerce").fillna(1) * 10000
               + pd.to_numeric(d["minute"], errors="coerce").fillna(0) * 60
               + pd.to_numeric(d["second"], errors="coerce").fillna(0))
    return d


def _near(a: pd.DataFrame, b: pd.DataFrame, secs: float = 2.0) -> List[Tuple[int, int]]:
    """Pares (linha de a, linha de b) com o mesmo período e até `secs` segundos de diferença."""
    out = []
    if a.empty or b.empty:
        return out
    bt = b["_t"].values
    for i, t in zip(a.index, a["_t"].values):
        j = np.where(np.abs(bt - t) <= secs)[0]
        if len(j):
            out.append((i, b.index[j[np.argmin(np.abs(bt[j] - t))]]))
    return out


def _corridor_share(e: pd.DataFrame) -> Dict[str, float]:
    y = pd.to_numeric(e.get("y"), errors="coerce").dropna()
    if y.empty:
        return {}
    return {"esquerda": float((y < 80 / 3).mean()), "meio": float(y.between(80 / 3, 160 / 3).mean()),
            "direita": float((y > 160 / 3).mean())}


MIRROR = {"esquerda": "direita", "direita": "esquerda", "meio": "meio"}
LADO = {"esquerda": "lado esquerdo", "direita": "lado direito", "meio": "centro"}


def _main_side(sh: Dict[str, float]) -> str:
    return max(sh, key=sh.get) if sh else ""


def _side_txt(sh: Dict[str, float]) -> str:
    return " · ".join(f"{k} {100 * v:.0f}%" for k, v in sh.items())


# ------------------------------------------------------------------------------------------------- quem marcou
def h_who_marked(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _pteam, players_in

    ev = _ev(g)
    names = players_in(g, q)
    if ev is None or not names:
        return None
    target = names[0]
    tteam = _pteam(g, target)
    if not tteam:
        return None
    opp = g.other(tteam)
    me = ev[(ev["player_name"] == target)]
    them = ev[ev["team_name"] == opp]
    score: Dict[str, Dict[str, int]] = {}

    def add(name, key, n=1):
        if not isinstance(name, str) or not name:
            return
        score.setdefault(name, {"driblado": 0, "falta": 0, "roubou": 0, "pressao": 0})[key] += n

    for i, j in _near(me[me["type_name"] == "Dribble"], them[them["type_name"] == "Dribbled Past"]):
        add(them.at[j, "player_name"], "driblado")
    for i, j in _near(me[me["type_name"] == "Foul Won"], them[them["type_name"] == "Foul Committed"]):
        add(them.at[j, "player_name"], "falta")
    lost = me[me["type_name"].isin(["Dispossessed", "Miscontrol"]) |
              ((me["type_name"] == "Duel") & me["duel_outcome_name"].astype(str).str.contains("Lost", na=False))]
    won = them[them["type_name"].isin(["Duel", "Interception", "Ball Recovery"])]
    for i, j in _near(lost, won, 3):
        add(them.at[j, "player_name"], "roubou")
    onball = me[me["type_name"].isin(["Ball Receipt*", "Carry", "Pass", "Dribble"])]
    for i, j in _near(onball, them[them["type_name"] == "Pressure"], 2):
        add(them.at[j, "player_name"], "pressao")
    if not score:
        return (f"**Resposta direta:** os lances não ligam nenhum adversário a {target} (dribles, faltas, roubadas ou "
                f"pressões no mesmo segundo). Marcação sem bola não é registrada.")
    tab = pd.DataFrame(score).T
    # sofreu = enfrentou muito (pressões) e perdeu (driblado, falta) sem conseguir roubar
    tab["sofreu"] = .3 * tab["pressao"] + 2 * tab["driblado"] + 1.5 * tab["falta"] - tab["roubou"]
    tab["parou"] = 2 * tab["roubou"] + .25 * tab["pressao"]
    suff = tab.sort_values(["sofreu", "pressao"], ascending=False)
    stop = tab.sort_values(["parou", "pressao"], ascending=False)
    rows = [f"{n} — pressionou {int(r['pressao'])}x, foi driblado {int(r['driblado'])}x, fez {int(r['falta'])} falta(s), "
            f"roubou {int(r['roubou'])} bola(s)" for n, r in suff.head(5).iterrows()]
    top_s, top_p = suff.index[0], stop.index[0]
    sh = _corridor_share(me[me["type_name"].isin(["Ball Receipt*", "Carry", "Pass", "Dribble", "Shot"])])
    reading = []
    if sh:
        reading.append(f"{target} recebeu mais pela {_main_side(sh)} ({_side_txt(sh)}) — no campo de {g.pt(opp)}, é o "
                       f"{LADO[MIRROR[_main_side(sh)]]} da defesa: é ali que estava o duelo.")
    if top_p != top_s and stop.loc[top_p, "parou"] > 0:
        reading.append(f"Quem mais conseguiu parar {target}: {top_p} ({int(stop.loc[top_p, 'roubou'])} bola(s) roubada(s) "
                       f"logo após ele dominar).")
    reading.append("Corrigir: quem sofre no 1 contra 1 precisa de dobra (volante do lado) e de não dar o bote — "
                   "fechar a linha de passe antes da recepção.")
    return _block(f"quem mais sofreu para marcar **{target}** foi **{top_s}** — enfrentou-o "
                  f"{int(suff.loc[top_s, 'pressao'])} vez(es) na pressão, foi driblado {int(suff.loc[top_s, 'driblado'])}x, "
                  f"fez {int(suff.loc[top_s, 'falta'])} falta(s) e roubou {int(suff.loc[top_s, 'roubou'])} bola(s).",
                  rows, reading, "o adversário de cada lance é achado pelo mesmo segundo do lance (drible × driblado, "
                  "falta sofrida × cometida, perda × roubada, pressão); a marcação sem bola não é medida.")


# ------------------------------------------------------------------------------------------------- substituto
FEATS = [("totalShots", "finalizações"), ("xg", "xG"), ("chances_created", "passes para finalização"),
         ("passes_progressivos", "passes progressivos"), ("quebras_de_linha", "passes que quebram linhas"),
         ("dribbles_succeeded", "dribles"), ("conducoes", "conduções"), ("cruzamentos", "cruzamentos"),
         ("matchstats.headers.tackles", "desarmes"), ("interceptions", "interceptações"), ("recoveries", "recuperações"),
         ("pressoes", "pressões"), ("accurate_passes", "passes certos"), ("xt", "ameaça (xT)")]


SETOR_FEATS = {  # o que conta como fraqueza em cada setor (zagueiro não é cobrado por chute)
    "defesa": ["matchstats.headers.tackles", "interceptions", "recoveries", "passes_progressivos", "accurate_passes"],
    "meio": ["passes_progressivos", "quebras_de_linha", "chances_created", "recoveries", "matchstats.headers.tackles",
             "accurate_passes", "conducoes"],
    "ataque": ["totalShots", "xg", "chances_created", "dribbles_succeeded", "xt", "conducoes"],
}


def _profile(p: pd.DataFrame) -> pd.DataFrame:
    m = pd.to_numeric(p["minutes"], errors="coerce").clip(lower=15)
    out = pd.DataFrame(index=p.index)
    for k, _ in FEATS:
        if k in p:
            out[k] = pd.to_numeric(p[k], errors="coerce").fillna(0) * 90 / m
    return out


def _similar(p: pd.DataFrame, target_idx, pool) -> List[Tuple[str, float, List[str]]]:
    prof = _profile(p)
    z = (prof - prof.mean()) / prof.std(ddof=0).replace(0, 1)
    t = z.loc[target_idx]
    res = []
    for i in pool:
        v = z.loc[i]
        sim = float(np.dot(t, v) / ((np.linalg.norm(t) * np.linalg.norm(v)) or 1))
        shared = [lab for k, lab in FEATS if k in z and t[k] > .5 and v[k] > .3]
        res.append((p.at[i, "player"], sim, shared))
    return sorted(res, key=lambda x: -x[1])


def h_replacement(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _players, players_in

    names = players_in(g, q)
    p = _players(g)
    if not names or p.empty:
        return None
    target = names[0]
    hit = p[p["player"] == target]
    if hit.empty:
        return None
    ti = hit.index[0]
    tteam = p.at[ti, "team"]
    pool = [i for i in p.index if p.at[i, "team"] == tteam and i != ti and (_f(p.at[i, "minutes"]) or 0) >= 10]
    if not pool:
        return None
    sims = _similar(p, ti, pool)
    prof = _profile(p)
    top_t = [lab for k, lab in FEATS if k in prof and prof.loc[ti, k] >= prof[k].quantile(.8)][:4]
    rows = []
    for name, sim, shared in sims[:4]:
        r = p[p["player"] == name].iloc[0]
        rows.append(f"{name} ({r.get('position') or '—'}) — parecido {100 * max(sim, 0):.0f}% · {fmt(r['minutes'], 0)} min · "
                    f"nota {fmt(r['rating'], 1)}" + (f" · também forte em: {', '.join(shared[:3])}" if shared else ""))
    best = sims[0]
    reading = [f"O que {target} dava ao time neste jogo: {', '.join(top_t) if top_t else 'volume equilibrado'} (acima de 80% "
               f"dos jogadores em campo, por 90 min)."]
    if best[1] < .45:
        reading.append(f"Ninguém de {g.pt(tteam)} que jogou tem perfil parecido (maior semelhança {100 * max(best[1], 0):.0f}%): "
                       f"sem ele, o time teria de mudar o jeito de jogar — dividir a função entre dois (um criador e um "
                       f"finalizador) em vez de trocar peça por peça.")
    else:
        reading.append(f"{best[0]} é quem mais reproduz o que {target} fazia; o resto da função precisaria ser dividido.")
    return _block(f"pelos números deste jogo, o substituto mais parecido com **{target}** em {g.pt(tteam)} é "
                  f"**{best[0]}**.", rows, reading,
                  "só entram os jogadores que JOGARAM esta partida (quem ficou no banco sem entrar não tem lance); "
                  "para o elenco inteiro, use o Scout ou o Comparar com o recorte da temporada.")


# ------------------------------------------------------------------------------------------------- marcação individual
def h_man_marking(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _players, _pteam, players_in

    ev = _ev(g)
    names = players_in(g, q)
    if ev is None or len(names) < 2:
        return None
    a, b = names[0], names[1]
    ta, tb = _pteam(g, a), _pteam(g, b)
    if not ta or not tb or ta == tb:
        return None
    # quem marca é o do time que defende o outro; na pergunta normalmente vem primeiro o marcador
    marker, target = (a, b)
    tm, tt = ta, tb
    mk = ev[ev["player_name"] == marker]
    tg = ev[ev["player_name"] == target]
    sh_t = _corridor_share(tg[tg["type_name"].isin(["Ball Receipt*", "Carry", "Pass", "Dribble", "Shot"])])
    sh_m = _corridor_share(mk)
    t_side, m_side = _main_side(sh_t), _main_side(sh_m)
    x_t = pd.to_numeric(tg["x"], errors="coerce")
    y_t = pd.to_numeric(tg["y"], errors="coerce")
    z14 = int(((x_t >= 80) & (x_t < 102) & y_t.between(80 / 3, 160 / 3)).sum())
    final3 = int((x_t >= 80).sum())
    p = _players(g)
    rm = p[p["player"] == marker].iloc[0] if (p["player"] == marker).any() else None
    nums = [f"{target}: atua mais pela {t_side} ({_side_txt(sh_t)}) — no campo de {g.pt(tm)} isso é o "
            f"{LADO.get(MIRROR.get(t_side, t_side), t_side)}; {final3} ações no terço final, {z14} na entrada da área (zona 14)",
            f"{marker}: atua mais pela {m_side} ({_side_txt(sh_m)})"]
    if rm is not None:
        nums.append(f"{marker} sem bola neste jogo: {fmt(rm.get('matchstats.headers.tackles'), 0)} desarmes, "
                    f"{fmt(rm.get('interceptions'), 0)} interceptações, {fmt(rm.get('recoveries'), 0)} recuperações, "
                    f"{fmt(rm.get('pressoes'), 0)} pressões")
    natural = MIRROR.get(t_side) == m_side
    # quem do time do alvo explora o espaço que o marcador deixa: o jogador do alvo mais ativo no lado do marcador
    m_zone_for_t = MIRROR.get(m_side, m_side)
    t_team = ev[(ev["team_name"] == tt) & (ev["player_name"] != target)]
    yy = pd.to_numeric(t_team["y"], errors="coerce")
    zone_mask = (yy < 80 / 3) if m_zone_for_t == "esquerda" else ((yy > 160 / 3) if m_zone_for_t == "direita" else yy.between(80 / 3, 160 / 3))
    exploit = t_team[zone_mask & (pd.to_numeric(t_team["x"], errors="coerce") >= 60)]["player_name"].value_counts()
    reading = []
    if natural:
        reading.append(f"Encaixe natural: o lado de {target} é o lado de {marker} — a perseguição não arrasta {marker} para "
                       f"longe da posição dele, então o risco estrutural é menor.")
    else:
        reading.append(f"{marker} teria de sair da {m_side} para perseguir {target} no {LADO.get(MIRROR.get(t_side, t_side), t_side)} da "
                       f"defesa: o lado de {marker} fica sem dono e alguém precisa fechar ali.")
    if len(exploit):
        reading.append(f"Quem de {g.pt(tt)} mais apareceu nesse espaço que ficaria livre: {exploit.index[0]} "
                       f"({int(exploit.iloc[0])} ações) — é ele quem ganha com a perseguição.")
    if z14 >= 10:
        reading.append(f"{target} vive na zona 14 ({z14} ações): perseguição individual ali puxa o volante/zagueiro e abre "
                       f"o corredor central — melhor marcar por zona com o volante fixo e o marcador encurtando só quando ele "
                       f"recebe de costas.")
    reading.append("Efeito esperado: menos bolas para o alvo, mas o time fica com 10 contra 9 na construção e perde um "
                   "homem na saída rápida — vale se o alvo decide o jogo sozinho.")
    return _block(f"colocar **{marker}** perseguindo **{target}** "
                  + ("encaixa bem pelo lado em que os dois jogam" if natural else "obriga a uma cobertura no lado que ele abandona")
                  + ".", nums, reading,
                  "hipótese tática montada pelos lances deste jogo (lado, zonas e números sem bola); velocidade, fôlego e o "
                  "movimento sem bola do marcador não são medidos.")


# ------------------------------------------------------------------------------------------------- quem poderia entrar
def h_bench(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import _players, named_teams

    p = _players(g)
    if p.empty:
        return None
    teams = named_teams(g, q) or list(g.teams)
    # rodada 27s: setor pela POSIÇÃO da escalação (jogo só com estatísticas não traz 'setor'); goleiro fora
    from src.intelligence.lab_ai.situations import positions, setor_of

    pos = positions(g)
    sect = [str(r.get("setor") or "") or setor_of(pos.get((r["team"], r["player"]), "")) for _, r in p.iterrows()]
    p = p.assign(setor=sect)
    prof = _profile(p)
    blocks = []
    for t in teams:
        tp = p[p["team"] == t]
        mins = pd.to_numeric(tp["minutes"], errors="coerce")
        starters = tp[(mins >= 60) & tp["setor"].astype(str).ne("goleiro")].sort_values("rating").head(2)
        subs = tp[(mins > 0) & (mins < 60) & tp["setor"].astype(str).ne("goleiro")]
        if starters.empty or subs.empty:
            continue
        lines, used = [], set()
        for i, r in starters.iterrows():
            setor = str(r.get("setor") or "")
            rel = SETOR_FEATS.get(setor, [k for k, _ in FEATS])
            weak = [lab for k, lab in FEATS if k in rel and k in prof and prof.loc[i, k] <= prof[k].quantile(.25)][:2]
            same = [j for j in subs.index if str(p.at[j, "setor"]) == setor and p.at[j, "player"] not in used] or \
                [j for j in subs.index if p.at[j, "player"] not in used]
            if not same:
                continue
            sims = _similar(p, i, same)
            # melhor alternativa: parecido na função E melhor no ponto fraco
            best = None
            for name, sim, _ in sims:
                j = p.index[p["player"] == name][0]
                gain = sum(1 for k, lab in FEATS if lab in weak and k in prof and prof.loc[j, k] > prof.loc[i, k])
                sc = sim + .3 * gain
                if best is None or sc > best[1]:
                    best = (name, sc, gain)
            if best:
                used.add(best[0])
                lines.append(f"{r['player']} (nota {fmt(r['rating'], 1)}; fraco em {', '.join(weak) or '—'}) → "
                             f"**{best[0]}**" + (" — melhor justamente no que faltava" if best[2] else " — perfil mais próximo"))
        if lines:
            blocks.append(f"**{g.pt(t)}:**\n" + "\n".join(f"- {x}" for x in lines))
    if not blocks:
        return None
    return ("**Resposta direta:** pelas características medidas neste jogo, as trocas que mais faziam sentido:\n\n"
            + "\n\n".join(blocks)
            + "\n\n_Limite: só quem entrou em campo tem lances (reservas que não jogaram não aparecem); cansaço e "
              "instrução do técnico não são medidos._")


from src.intelligence.lab_ai.danger import DANGER, h_danger   # noqa: E402 — r28i: perigo em várias dimensões


# rodada 28n: estruturas com e sem a bola (variações do XI pelo perfil medido de cada titular) + escola tática
PHASES = re.compile(r"com (a )?bola|sem (a )?bola|saida de (bola|tres|3)|linha de (tres|3|dois|2)|3-2-4-1|3-1-5-1|"
                    r"2-3-5|lateral (invertido|por dentro)|escola tatica|estrutura (ofensiva|defensiva|com|sem)|"
                    r"como (ele |o time |a equipe )?(se )?(organiza|estrutura|monta)|terceiro zagueiro|lavolpiana|"
                    r"desenho (atacando|defendendo|ofensivo|defensivo)|jogo de posicao|relacional|gegenpress")


def _starters(g: Game, team: str) -> List[Tuple[str, str]]:
    lu = g.lineups
    if lu is None or lu.empty or "team_name" not in lu:
        return []
    t = lu[lu["team_name"] == team]
    if "is_starter" in t:
        t = t[pd.to_numeric(t["is_starter"], errors="coerce").fillna(1) == 1]
    try:
        from src.squad.formations import natural_role
    except Exception:                                   # noqa: BLE001
        natural_role = None
    out = []
    for r in t.itertuples():
        pos = str(getattr(r, "position", "") or "")
        code = (natural_role("", pos) if natural_role else "") or pos.upper()
        out.append((str(r.player_name), code))
    return out[:11]


def h_phase_shapes(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.analytics import phase_structures as PS

    xi = _starters(g, team)
    if len(xi) < 10:
        return None
    dims = PS._player_dims([n for n, _ in xi], team)
    var = PS.possession_variants(xi, dims, {})
    dfs = PS.defensive_shape(xi, dims, {})
    if not var:
        return None
    best = var[0]
    fm = None
    try:
        from src.intelligence.lab_ai.reasoning import formation_of

        fm = formation_of(g, team)
    except Exception:                                   # noqa: BLE001
        pass
    direct = (f"{g.pt(team)} saiu no papel {('em ' + fm) if fm else ''} e, pelo perfil medido dos titulares, a estrutura "
              f"com a bola mais provável é **{best.get('com_bola')}** ({best.get('nome')}).").replace("papel  e", "papel e")
    nums = [f"{len(dims)} de {len(xi)} titulares com números na temporada (percentil na própria posição)"]
    reading = []
    for v in var[:3]:
        pp = v.get("papeis") or []
        pap = "; ".join(pp) if isinstance(pp, list) else str(pp)
        reading.append(f"**{v.get('nome')} → {v.get('com_bola')}** (evidência {v.get('forca')}): {v.get('por_que') or ''}"
                       + (f" Papéis: {pap}." if pap else ""))
    if dfs:
        reading.append(f"**Sem a bola:** {dfs.get('desenho')} · bloco {dfs.get('bloco')}. " + "; ".join(dfs.get("papeis") or []))
    reading.append("São hipóteses pelo perfil de cada jogador; sem coordenadas não há posição medida em campo — "
                   "confirmar no vídeo.")
    return _block(direct, nums, reading)


OVERRIDES = [(DANGER, h_danger), (WHO_MARKED, h_who_marked), (MAN_MARK, h_man_marking), (REPLACE, h_replacement),
             (BENCH, h_bench), (PHASES, h_phase_shapes)]


def routes(question: str) -> List[Tuple[str, object]]:
    """Rodada 27s: TODAS as leituras de cenário que casam com a pergunta (a primeira que tiver números responde)."""
    from src.intelligence.lab_ai import analyst_plus as AP
    from src.intelligence.lab_ai import situations as ST

    fq = _fold(question)
    out, seen = [], set()
    for rx, fn in ST.OVERRIDES + OVERRIDES + AP.OVERRIDES:      # rodada 27t: + leituras da auditoria
        if fn.__name__ not in seen and rx.search(fq):
            seen.add(fn.__name__)
            out.append((fn.__name__, fn))
    return out


def route(question: str) -> Optional[Tuple[str, object]]:
    r = routes(question)
    return r[0] if r else None


# rodada 27t: nome legível de cada leitura (para "Era outra coisa?") e acesso por nome (resposta forçada)
SCENARIO_LABELS = {
    "h_danger": "Quem criou mais perigo (finalizou, criou, chegou à área)",
    "h_who_marked": "Quem marcou / parou um jogador", "h_man_marking": "Marcação individual hipotética",
    "h_replacement": "Substituto de um jogador pelas características", "h_bench": "Quem deveria entrar (troca por perfil)",
    "h_neural": "O que a rede neural de perigo diz deste jogo", "h_outside_team": "Plano para um time que não jogou esta partida",
    "h_goal_hole": "Como saiu cada gol sofrido (o buraco da defesa)", "h_def_influence": "Mais influente / eficiente na defesa",
    "h_hypo_swap": "E se outro jogador fosse titular? (troca hipotética)", "h_tradeoff": "O que o time faz bem e o preço disso",
    "h_corner_rec": "Quem deveria explorar mais os escanteios", "h_finish_hard": "Como finalizar em situação difícil para o goleiro",
    "h_stat_rank": "Ranking por jogador de um número", "h_first_goal_cf": "E se o outro time marcasse primeiro?",
    "h_next_opponent": "Plano para o próximo adversário", "h_bench_unused": "Reservas que não entraram e quem poderia mudar o jogo",
    "h_sub_earlier": "Troca que eu faria antes", "h_subs_intent": "Trocas para melhorar × administrar o resultado",
    "h_subs_impact": "Quem entrou e mudou o ritmo", "h_equalizer": "Plano para empatar / reagir",
    "h_shoot_or_combine": "Chutar de fora × entrar tocando", "h_three_ways": "Pontas × triangulações × por dentro",
    "h_poss_to_chances": "Como transformar posse em chances", "h_fair_result": "O placar representa o jogo?",
    "h_plan_exec": "Quem executou melhor o plano de jogo", "h_build_up": "Como neutralizar a construção do rival",
    "h_costly_error": "O erro mais caro da partida", "h_numbers_vs_output": "Números × o que realmente produziu",
    "h_pattern": "Padrão que se repetiu no jogo", "h_hidden_problem": "Problema tático não óbvio",
    "h_change_more": "Qual time deveria mudar mais", "h_good_bad": "Onde foi bem e onde melhorar",
    "h_pass_creation": "Relação passes × criação", "h_off_eff": "Eficiência ofensiva (produção, qualidade, conversão)",
    "h_position_compare": "Comparação posição por posição", "h_sector_difficulty": "Setor com mais dificuldade sem a bola",
    "h_player_diff": "Jogador × jogador: o que cada um trouxe", "h_control": "Quem controlou o jogo (por dimensões)",
    "h_phase_shapes": "Estrutura com e sem a bola (variações do XI)",
    "h_subs_at": "Que trocas eu faria num minuto do jogo",
    "h_missed_chance": "A chance mais clara desperdiçada (maior xG sem gol)",
}


def handler_by_name(name: str):
    from src.intelligence.lab_ai import analyst_plus as AP
    from src.intelligence.lab_ai import situations as ST

    name = name.replace("cenario:", "")
    for _, fn in ST.OVERRIDES + AP.OVERRIDES + OVERRIDES:
        if fn.__name__ == name:
            return fn
    return None
