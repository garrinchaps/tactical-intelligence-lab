"""
Rodada 27u — PERGUNTA COMPOSTA ("storytelling" de treinador).

Uma pergunta longa ("Imagine que você é o auxiliar… explique quem controlou a bola, quem controlou os espaços, quem chegou
mais à área… O resultado foi coerente? … Separe controle territorial, ofensivo, defensivo, eficiência e gestão do placar.
Termine dizendo…") traz cinco, dez pedidos. Antes ela caía num tema só (ou em nenhum) e a resposta repetia blocos de
outras perguntas. Aqui:

1. `parts`: separa os PEDIDOS (frases com "?" e frases imperativas — explique, separe, compare, defina, termine…),
   abre as enumerações ("quem controlou a bola, quem controlou os espaços…"; "separe A, B, C e D") e ignora o cenário de
   contexto ("Imagine que…", "Seu elenco tem…") e as restrições ("Não invente…", que viram limites no fim).
2. Cada pedido vai para a leitura que responde aquilo (as dezenas de leituras que já existem: controle, área, eficiência,
   gestão do placar, pressão, transição, goleiro, bola parada, substituições…), recebendo O PRÓPRIO PEDIDO como pergunta.
   Uma leitura não se repete dentro da resposta e um número já dito não é dito de novo.
3. Fecha com o que vale para ESTA pergunta: o que os dados não mostram (só os limites dos pedidos feitos — espaço,
   pressão, período, físico), intervenção prática (quando pedida) e a confiança pela cobertura do jogo.

Nada é inventado: cada linha vem de uma leitura que usa os números do jogo; sem número, o pedido aparece como lacuna.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from src.intelligence.lab_ai import reasoning as R
from src.intelligence.lab_ai.reasoning import Game, _fold, fmt

IMPERATIVE = (r"explique|separe|termine|identifique|compare|defina|diga|decida|apresente|formule|conte|calcule|mostre|"
              r"avalie|divida|procure|responda|audite|diferencie|indique|use|cruze|recuse|aponte|escolha|liste|descreva")
CONTEXT = re.compile(r"^(imagine|voce (enfrenta|prepara|precisa|percebe|abre|tem|nao quer|considera)|seu (elenco|time|meio)|"
                     r"o (adversario|rival|treinador|relatorio|banco|titular|jogo esta|meia)|um goleiro|o outro|"
                     r"quando seu|antes de publicar|nao (basta|ofereca|conclua|confunda|invente|transforme|diga|trate|"
                     r"use|recomende|apresente|substitua))")
WH = r"(?:quem|qual|quais|onde|como|quando|quanto|que|o que|se|houve|ha|existe|a equipe|o time)"


EVENT_ONLY = (r"perd\w* .{0,15}bolas?|perdas? .{0,25}(regi|onde|ocorre)|recebe pressionado|receber de frente|"
              r"entre lateral e zagueiro|sobrecarga|inversao|espaco entre (linhas|meio)|terceiro homem|recebe entre linhas|"
              r"conecta os corredores|linha de passe|linha subiu|direcao da saida|que passe deve ser bloqueado|"
              r"que passe ou conducao precedeu|participaram das sequencias")


def is_composite(question: str) -> bool:
    q = question or ""
    words = len(q.split())
    asks = q.count("?") + len(re.findall(r"(?:^|[.?!]\s+)(?:" + IMPERATIVE + r")\b", _fold(q)))
    if words >= 45 and asks >= 2:
        return True
    return words >= 6 and len(parts(q)) >= 2          # rodada 27v: "quem circulou, quem rompeu linhas e quem…?"


def _is_long(question: str) -> bool:
    q = question or ""
    asks = q.count("?") + len(re.findall(r"(?:^|[.?!]\s+)(?:" + IMPERATIVE + r")\b", _fold(q)))
    return len(q.split()) >= 45 and asks >= 2


def _sentences(q: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[?.!])\s+", q.strip()) if s.strip()]


def parts(question: str) -> List[str]:
    """Pedidos da pergunta composta, na ordem em que aparecem."""
    out: List[str] = []
    for s in _sentences(re.sub(r"\s+[—–]\s+", ", ", question or "")):
        fs = _fold(s)
        is_q = s.endswith("?")
        imp = re.match(r"^(" + IMPERATIVE + r")\b", fs)
        if not is_q and not imp:
            continue
        if CONTEXT.match(fs) and not is_q:
            continue
        body = s.rstrip("?.! ")
        # "explique quem A, quem B e quem C" → 3 pedidos
        pieces = re.split(r",\s+(?=" + WH + r"\b)|\s+e\s+(?=(?:quem|qual|quais|onde|quando|como|que|o que)\b)|;\s*|"
                          r",\s+(?:e\s+)?(?=(?:" + IMPERATIVE + r")\b)", body, flags=re.I)
        if len(pieces) == 1 and imp and re.match(r"^(separe|compare|diferencie|defina|divida|cruze)\b", fs) and "," in body:
            head = re.match(r"^\s*(\S+)\s+", body).group(1)
            items = re.split(r",\s+|\s+e\s+(?=[^,]+$)", body[len(head):].strip())
            pieces = [f"{head} {it.strip()}" for it in items if it.strip()]
        for p in pieces:
            p = p.strip(" ,")
            if len(p.split()) >= 2:
                out.append(p + ("?" if is_q else ""))
    return out[:14]


# --------------------------------------------------------------------------------------------- leituras por pedido
def _h(mod: str, fn: str) -> Callable:
    def call(g: Game, q: str, team: str, memory) -> Optional[str]:
        import importlib

        m = importlib.import_module("src.intelligence.lab_ai." + mod)
        f = getattr(m, fn)
        if mod == "reasoning":
            return f(g, q, team)
        return f(g, q, team, memory)
    call.__name__ = f"{mod}.{fn}"
    return call


def _a_repeat(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Quem repetiria o desempenho: a produção (xG, área, grandes chances) se repete mais que a eficiência."""
    if not g.has("xg"):
        return None
    a, b = g.teams
    pa = (g.v("xg", a) or 0) + .02 * (g.v("touches_opp_box", a) or 0) + .1 * (g.v("big_chances", a) or 0)
    pb = (g.v("xg", b) or 0) + .02 * (g.v("touches_opp_box", b) or 0) + .1 * (g.v("big_chances", b) or 0)
    best = a if pa >= pb else b
    o = g.other(best)
    gap_eff = {t: (g.goals(t) or 0) - (g.v("xg", t) or 0) for t in g.teams}
    lines = [f"xG {g.pt(best)} {fmt(g.v('xg', best))} × {fmt(g.v('xg', o))} {g.pt(o)}"]
    if g.has("touches_opp_box"):
        lines.append(f"toques na área {fmt(g.v('touches_opp_box', best), 0)} × {fmt(g.v('touches_opp_box', o), 0)}")
    lucky = [t for t in g.teams if gap_eff[t] >= .6]
    note = (f" {g.pt(lucky[0])} marcou {fmt(gap_eff[lucky[0]], 1)} gol(s) acima do xG — isso costuma não se repetir."
            if lucky else "")
    return (f"**Resposta direta:** {g.pt(best)} — a produção de chances se repete mais de um jogo para o outro do que "
            f"a eficiência na finalização.{note}\n\n**Os números:**\n- " + "\n- ".join(lines) +
            "\n\n**Leitura:**\n- Um jogo só é amostra pequena: a conclusão vale como tendência a conferir nos próximos jogos.")


def _a_hypothesis(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Hipótese principal × alternativa × dado que refuta."""
    from src.intelligence.lab_ai.analyst_plus import control_profile

    prof = control_profile(g)
    st = R.game_state(g)
    if not prof:
        return None
    best = prof["best"]
    w = g.winner
    main = (f"{g.pt(best)} foi superior no que decide jogo (chances, área) e o placar confirmou" if w == best else
            f"{g.pt(best)} produziu mais, mas {g.pt(w)} foi mais eficiente nos momentos decisivos" if w else
            f"o empate reflete um jogo em que {g.pt(best)} produziu um pouco mais sem converter")
    alt = "o placar mudou o comportamento dos times"
    if st["first"] is not None and (R._f(st["first"]["minute"]) or 99) <= 30:
        f = st["first"]
        alt = (f"o gol cedo ({R.minute(f['minute'])}, {g.pt(f['team'])}) obrigou o outro time a ter a bola e o líder a "
               f"proteger — parte dos números é efeito do placar, não do plano")
    elif st["reds"]:
        alt = f"a expulsão ({g.pt(st['reds'][0].get('team') or '')}) mudou a relação de forças"
    refute = ("ver se as chances vieram de poucos lances isolados (um pênalti, uma bola parada) ou de produção espalhada "
              "pelo jogo" + (" — o mapa de chutes deste jogo permite conferir" if not g.shots.empty else
                             " — sem mapa de chutes isso fica em aberto"))
    return (f"**Resposta direta:** hipótese principal — {main}.\n\n**Os números:**\n- {prof['linha']}\n\n"
            f"**Leitura:**\n- Hipótese alternativa: {alt}.\n- O que poderia refutar a principal: {refute}.")


def _a_shot_zones(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Onde estão as finalizações de maior xG — pelo mapa de chutes (local registrado pela fonte)."""
    s = g.shots
    if s is None or s.empty or "x" not in s or "xg" not in s:
        return None
    from src.intelligence.lab_ai.brain import _lane

    s = s.assign(xg=pd.to_numeric(s["xg"], errors="coerce"), x=pd.to_numeric(s["x"], errors="coerce"),
                 y=pd.to_numeric(s["y"], errors="coerce")).dropna(subset=["xg", "x", "y"])
    if s.empty:
        return None
    rows = []
    for t in g.teams:
        d = s[s["team_name"] == t]
        if d.empty:
            continue
        inside = d[(d["x"] >= 102) & (d["y"].between(18, 62))]
        lanes = d.groupby(d["y"].map(_lane))["xg"].sum().sort_values(ascending=False)
        top = d.sort_values("xg", ascending=False).iloc[0]
        rows.append(f"{g.pt(t)}: {len(inside)} de {len(d)} chutes de dentro da área (xG {fmt(inside['xg'].sum())} de "
                    f"{fmt(d['xg'].sum())}); mais xG pelo {lanes.index[0]} ({fmt(lanes.iloc[0])}); maior chance: "
                    f"{top.get('player_name') or '—'} aos {R.minute(top.get('minute'))} (xG {fmt(top['xg'])})")
    if not rows:
        return None
    best = max(g.teams, key=lambda t: float(s.loc[(s["team_name"] == t) & (s["x"] >= 102), "xg"].sum()))
    return (f"**Resposta direta:** as finalizações de maior xG nasceram dentro da área — e quem mais chegou lá com perigo "
            f"foi {g.pt(best)}.\n\n**Os números:**\n" + "\n".join(f"- {r}" for r in rows) +
            "\n\n**Leitura:**\n- Local do CHUTE é registrado pela fonte; de onde veio o passe e a jogada anterior, não.")


def _a_sample(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Amostra para chamar alguém de finalizador acima da média: um jogo nunca basta."""
    s = g.shots
    if s is None or s.empty or "xg" not in s:
        return None
    d = s.assign(xg=pd.to_numeric(s["xg"], errors="coerce"), gol=(s["outcome"].astype(str) == "Goal").astype(int))
    t = d.groupby(["player_name", "team_name"]).agg(chutes=("xg", "size"), xg=("xg", lambda v: v.sum(min_count=1)), gols=("gol", "sum"))
    t = t.sort_values(["chutes", "xg"], ascending=False).head(3)
    rows = [f"{pl} ({g.pt(tm)}): {int(r.chutes)} chute(s), {int(r.gols)} gol(s){R.xgp(r.xg, pre=', xG ', post='')}" for (pl, tm), r in t.iterrows()]
    return ("**Resposta direta:** não — num jogo, o atacante que mais chutou teve " + str(int(t.iloc[0].chutes)) +
            " finalizações; para separar talento de sorte é preciso uma temporada (dezenas de chutes, de preferência 50+)."
            "\n\n**Os números:**\n" + "\n".join(f"- {r}" for r in rows) +
            "\n\n**Leitura:**\n- Gol acima do xG neste jogo é sinal a acompanhar, não prova de finalizador acima da média.")


NEEDED = [  # (palavra do pedido, dado que falta)
    (r"corredor|lado|zona|espac", "coordenadas de início e fim de cada passe, condução e perda (lances com x/y)"),
    (r"jogador vulneravel|individ|quem (marcava|perdeu)", "duelos com local e quem marcava quem (lances ou vídeo)"),
    (r"press|ppda|recupera", "eventos de pressão e local da recuperação"),
    (r"fisic|veloc|distanc", "tracking (velocidade, distância, sprints)"),
    (r"linha|altura|bloco", "posição dos jogadores sem bola (tracking ou dados 360)"),
    (r"meio|segundas|entre", "lances com coordenadas e, de preferência, posição de todos (360)"),
]


def _a_needed(g: Game, q: str, team: str, memory) -> Optional[str]:
    fq = _fold(q)
    need = [txt for pat, txt in NEEDED if re.search(pat, fq)] or [NEEDED[0][1]]
    have = "este jogo tem lances com coordenadas" if g.has_events else "este jogo só tem totais (e o local dos chutes)"
    return (f"**Resposta direta:** para responder isso com segurança faltaria: {'; '.join(need)}.\n\n**Os números:**\n"
            f"- Hoje: {have}.")


def _a_losses(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Onde cada time perdeu a bola (desarmado, domínio errado, passe errado) — só com lances."""
    df = g.events
    if not g.has_events or df is None or df.empty:
        return None
    from src.intelligence.lab_ai.brain import _lane

    d = df[df["period"].fillna(1) <= 4]
    lost = d[d["type_name"].isin(["Dispossessed", "Miscontrol"]) |
             ((d["type_name"] == "Pass") & d["pass_outcome_name"].isin(["Incomplete", "Out", "Pass Offside"]))]
    lost = lost.dropna(subset=["x", "y"])
    if lost.empty:
        return None
    rows = []
    worst = None
    owns = {}
    for t in g.teams:
        part = lost[lost["team_name"] == t]
        if part.empty:
            continue
        lanes = part["y"].astype(float).map(_lane).value_counts()
        own = int((part["x"].astype(float) < 40).sum())
        rows.append(f"{g.pt(t)}: {len(part)} perdas — " + " · ".join(f"{k} {v}" for k, v in lanes.items()) +
                    f"; {own} no terço de defesa (as mais perigosas)")
        owns[t] = own
        if worst is None or own > worst[1]:
            worst = (t, own, lanes.index[0])
    who = (f"os dois times perderam {worst[1]} bolas no próprio terço de defesa" if len(set(owns.values())) == 1 and
           len(owns) == 2 else f"{g.pt(worst[0])} perdeu mais bolas no próprio terço de defesa ({worst[1]})")
    return (f"**Resposta direta:** {who}; o corredor com mais perdas de {g.pt(worst[0])} foi o {worst[2]}.\n\n**Os números:**\n" + "\n".join(f"- {r}" for r in rows) +
            "\n\n**Leitura:**\n- Perda = desarmado, domínio errado ou passe errado (lances). Corredor visto do lado de "
            "quem ataca.")


TRAINING = [  # (palavra do ponto fraco, comportamento, exercício, indicador)
    (r"xg|grandes chances|dentro da area", "chegar à área com passe, não só cruzar",
     "jogo 8×8 + 3 coringas em campo reduzido; gol só vale após passe recebido dentro da área",
     "toques na área e xG por chute nos próximos jogos"),
    (r"campo de ataque|precisao", "progredir pelas linhas sem perder a bola",
     "saída 6×4 em três faixas: só avança de faixa com passe vertical ou condução",
     "passes no campo de ataque ÷ passes totais"),
    (r"duelos|aereos", "ganhar o duelo e a segunda bola",
     "duelos 1×1/2×2 em corredor + bola longa com disputa e rebote", "% de duelos e aéreos ganhos"),
    (r"desarmes|intercepta", "recuperar perto da perda", "rondo 5×2 com contrapressão de 5 s após perder",
     "recuperações e chutes cedidos após perda"),
    (r"faltas|amarelos", "defender sem cometer falta", "jogo reduzido em que falta perto da área vale pênalti",
     "faltas cometidas e amarelos"),
    (r"escanteios|chutes no gol", "transformar ataque em finalização limpa",
     "finalização após combinação de 3 passes, com goleiro e 1 defensor", "chutes no alvo ÷ chutes"),
]


def _a_training(g: Game, q: str, team: str, memory) -> Optional[str]:
    from src.intelligence.lab_ai.brain import deficits

    d = deficits(g, team)
    if not d:
        return None
    rows = []
    used = set()
    for _, lab in d:
        for pat, beh, ex, ind in TRAINING:
            if pat in used or not re.search(pat, _fold(lab)):
                continue
            used.add(pat)
            rows.append(f"{lab} → comportamento: {beh}; exercício: {ex}; indicador: {ind}")
            break
        if len(rows) == 2:
            break
    if not rows:
        return None
    return (f"**Resposta direta:** o problema de {g.pt(team)} que vira treino primeiro é "
            f"{d[0][1].split(':')[0]}.\n\n**Os números:**\n- " + "\n- ".join(rows) +
            "\n\n**Leitura:**\n- Só vira tendência se aparecer em pelo menos 3 dos próximos 5 jogos; um jogo isolado é sinal, "
            "não diagnóstico.")


def _a_audit(g: Game, q: str, team: str, memory) -> Optional[str]:
    """Auditoria: de onde vem cada número e onde as contagens não batem (divergência mostrada, nunca média)."""
    src = g.meta.get("data_source") or ("lances (StatsBomb)" if g.has_events else "fonte da partida")
    rows = [f"Fonte das estatísticas e do xG: {src} — o xG dos dois times vem do MESMO provedor."]
    if not g.shots.empty and g.has("shots_total"):
        for t in g.teams:
            n_map = int((g.shots["team_name"] == t).sum())
            n_tot = int(g.v("shots_total", t) or 0)
            if n_map != n_tot:
                rows.append(f"{g.pt(t)}: {n_tot} finalizações no total × {n_map} no mapa de chutes — contagens diferentes, "
                            "mostradas lado a lado (sem média).")
    p = g.players
    if p is not None and not p.empty and "minutes" in p:
        m = pd.to_numeric(p["minutes"], errors="coerce")
        rows.append(f"{int((m >= 30).sum())} jogadores com 30+ min (por 90 só para eles); {int((m < 30).sum())} com menos "
                    "aparecem só em totais.")
    fm = [R.formation_of(g, t) for t in g.teams]
    if any(fm):
        rows.append("Desenho: " + " × ".join(f"{g.pt(t)} {f or '—'}" for t, f in zip(g.teams, fm)) +
                    (" (com mudanças registradas nos lances)" if g.has_events else " (o inicial — a fonte não registra mudanças)"))
    return ("**Resposta direta:** os números vêm de uma fonte só por jogo; onde duas contagens não batem, as duas aparecem."
            "\n\n**Os números:**\n- " + "\n- ".join(rows))


# (padrão no PEDIDO, leituras em ordem de preferência)
ASPECTS: List[Tuple[str, List[Callable]]] = [
    (r"hipotese (tatica )?principal|explicacao alternativa|refut", [_a_hypothesis]),
    (r"coordenad|mostre como usar|nao podemos avaliar|nao da para avaliar|nao pode(mos)? ser avaliad",
     [_h("themes", "h_data_limits")]),
    (r"mudanca .{0,20}(alterou|mudou)|alterou a funcao|qual troca", [_h("analyst_plus", "h_subs_impact"),
                                                                     _h("analyst_plus", "h_subs_intent")]),
    (r"vantagem repetivel|numeros soltos|repetivel", [_a_repeat]),
    (r"necessidade tatica|melhor resposta para", [_h("themes", "h_player_choice")]),
    (r"quem (protegeu|protege|cobriu|cobre)\b", [_h("situations", "h_def_influence"), _h("reasoning", "r_defensive")]),
    (r"amostra suficiente|finalizador acima", [_a_sample]),
    (r"perd\w* .{0,15}bolas?|perdas? .{0,25}(regi|onde|ocorre|perigos)", [_a_losses, _h("brain", "h_errors_to_chances")]),
    (r"indispensave|dado adicional|que dado|seria necessari|exigem dados", [_a_needed]),
    (r"finalizacoes de maior xg|rotas de finaliza|onde .{0,20}(chut|finaliz)|escolheu melhores posicoes",
     [_a_shot_zones]),
    (r"rompe\w* linhas|quebra\w* linhas|rasga", [_h("brain", "h_stat_rank")]),
    (r"audit|origem de cada|provedor|duplicad|divergem|mudam por fonte|minutos de cada", [_a_audit]),
    (r"exercicio|treino|indicador de sucesso|comportamento, o exercicio", [_a_training]),
    (r"repetir o desempenho|outro jogo|sustentavel|se repet|tendencia", [_a_repeat, _h("analyst_plus", "h_pattern")]),
    (r"efeito real das trocas|trocas feitas|depois da entrada", [_h("analyst_plus", "h_subs_impact")]),
    (r"controlou a bola|controle da bola|circula", [_h("reasoning", "r_control"), _h("themes", "h_possession")]),
    (r"controlou os espacos|controle territorial|territor", [_h("analyst_plus", "h_control")]),
    (r"chegou mais a area|entradas? .{0,12}area|toques na area|presenca na area", [_h("reasoning", "r_area")]),
    (r"maior qualidade|qualidade da (entrega|finaliza)|xg por chute|melhores posicoes|controle ofensivo",
     [_h("analyst_plus", "h_off_eff"), _h("themes", "h_finishing")]),
    (r"proprio ritmo|impor|estilo", [_h("analyst_plus", "h_plan_exec")]),
    (r"coerente|representa|justo|merec", [_h("analyst_plus", "h_fair_result"), _h("reasoning", "r_deserved")]),
    (r"menos posse|volume estatistico|dominio real|engana|contradic|intuitiva|mascarad",
     [_h("reasoning", "r_contradictions"), _h("analyst_plus", "h_numbers_vs_output"), _h("reasoning", "r_misreadings"),
      _h("analyst_plus", "h_hidden_problem")]),
    (r"controle defensivo|sem a bola|sem bola|protecao da area|exposto", [_h("reasoning", "r_defensive"),
                                                                          _h("situations", "h_def_influence")]),
    (r"gestao do placar|depois do gol|apos o gol|estado do placar|fechar o jogo|vencendo|vantagem|75",
     [_h("themes", "h_score_management"), _h("reasoning", "r_state")]),
    (r"efici|conver|acima do esperado|desperdic|grandes chances", [_h("reasoning", "r_efficiency"),
                                                                   _h("reasoning", "r_big_chances")]),
    (r"falhas? individ|problemas? colet|setor", [_h("analyst_plus", "h_sector_difficulty")]),
    (r"sofreu por dentro|pelos lados|tipo de ataque|entradas repetidas|corredor e o jogador vulneravel",
     [_h("brain", "h_weak_defense"), _h("situations", "h_goal_hole")]),
    (r"proximo adversario|deveria ser repetido|provocad|atacar o lateral|atraido", [_h("brain", "h_explore"),
                                                                                   _h("themes", "h_target_player")]),
    (r"organizador|iniciar curto|goleiro, procurar|progress|rompe|construc|saida|passes seguros|precisao alta|"
     r"proprio campo", [_h("analyst_plus", "h_build_up"), _h("themes", "h_possession"),
                        _h("analyst_plus", "h_pass_creation")]),
    (r"press|gatilho|saltar|bloco medio|ppda|recuperar a bola mais alto", [_h("themes", "h_press")]),
    (r"perdas .{0,30}(perigos|regio)|perda .{0,20}chute", [_h("brain", "h_errors_to_chances"), _h("themes", "h_transition")]),
    (r"transic|recupera|contra-?ataq|reorganiz|acelerar|pausar|primeira bola", [_h("themes", "h_transition")]),
    (r"criador|neutraliz|menos tempo e espaco", [_h("themes", "h_target_player"), _h("scenarios", "h_man_marking")]),
    (r"duelo|faltas?|trabalho invisivel|cart", [_h("situations", "h_def_influence"), _h("reasoning", "r_fouls"),
                                                _h("analyst_plus", "h_position_compare")]),
    (r"conecta|desequilibrio|terceiro homem|entre linhas|meio|volante|segundas bolas|isolado|sobrecarreg|interiores",
     [_h("themes", "h_midfield"), _h("analyst_plus", "h_position_compare")]),
    (r"um ou dois atacantes|escal|largura|mudar de funcao|perfil|funcao|organiza a primeira",
     [_h("themes", "h_player_choice"), _h("reasoning", "r_formation")]),
    (r"entraria|sairia|pudesse fazer|faria (antes|a troca)|uma substituicao|reserva oferece",
     [_h("scenarios", "h_bench"), _h("analyst_plus", "h_bench_unused"), _h("analyst_plus", "h_sub_earlier")]),
    (r"gestao de resultado|administrar|impacto individual", [_h("analyst_plus", "h_subs_intent")]),
    (r"discorda|jogamos melhor", [_h("analyst_plus", "h_good_bad"), _h("analyst_plus", "h_fair_result")]),
    (r"investigaria no video|hipotese voce", [_a_hypothesis]),
    (r"do banco|no banco|reservas? (que|teria|poderia)", [_h("analyst_plus", "h_bench_unused"), _h("scenarios", "h_bench")]),
    (r"reserva|banco|substitu|troca|entrada", [_h("analyst_plus", "h_subs_impact"),
                                                        _h("analyst_plus", "h_subs_intent"), _h("scenarios", "h_bench"),
                                                        _h("analyst_plus", "h_bench_unused")]),
    (r"goleir|defesas|xgot|evitad", [_h("themes", "h_goalkeeper")]),
    (r"escanteio|bola parada|bolas levantadas|cobranc|poste|aere|fisic", [_h("themes", "h_set_pieces"),
                                                                          _h("situations", "h_corner_rec"),
                                                                          _h("reasoning", "r_aerial")]),
    (r"chute|finaliz|xg|de fora|cruzament", [_h("themes", "h_finishing"), _h("situations", "h_finish_hard"),
                                             _h("reasoning", "r_crosses")]),
    (r"plano a|plano b|gatilho para mudar|superioridade por fora|cinco defensores|bloco baixo",
     [_h("analyst_plus", "h_equalizer"), _h("brain", "h_adjust")]),
    (r"marca primeiro|jogador a menos|hipotetic|vencendo por dois|placar mudar|aos 15", [_h("analyst_plus", "h_first_goal_cf"),
                                                                                        _h("reasoning", "r_risk")]),
    (r"risco|prudente|cobertura|interromper|quantos jogadores", [_h("reasoning", "r_risk")]),
    (r"blocos|inicio|intervalo|primeiro gol|minutos finais|passou a dominar|mudou|linha subiu|chances cresceram",
     [_h("reasoning", "r_story"), _h("brain", "h_halftime")]),
    (r"padrao|sequenc|uma vez ou|merito proprio", [_h("analyst_plus", "h_pattern")]),
    (r"corredor|mapa|zona|lado|inversao|sobrecarga|entre lateral e zagueiro|superioridade", [_h("themes", "h_creation"),
                                                                                              _h("analyst_plus", "h_three_ways")]),
    (r"compar|jogador a|jogador b|seguranca sob pressao|quem cria mais|combina melhor",
     [_h("analyst_plus", "h_position_compare"), _h("themes", "h_compare_teams")]),
    (r"cruzamento|passe rasteiro|conducao|passe vertical|posse em chance", [_h("analyst_plus", "h_poss_to_chances"),
                                                                           _h("analyst_plus", "h_three_ways")]),
    (r"intervenc|maior retorno|muda primeiro|alternativa|bloquear seu primeiro", [_h("analyst_plus", "h_change_more"),
                                                                                  _h("brain", "h_next_plan")]),
    (r"comprova|apenas hipotese|indispensave|exigem dados|exigiria|o que (os dados|nao pode)|sem ppda|dados espaciais|"
     r"pode ser avaliado|fatos|ressalv|conclusao definitiva", [_h("themes", "h_data_limits")]),
    (r"superior|melhor|domin|perigos", [_h("analyst_plus", "h_control"), _h("brain", "h_verdict")]),
]

LIMITS = [  # (padrão na PERGUNTA, chave de disponibilidade, texto quando falta)
    (r"corredor|entre linhas|coordenad|mapa|zona|espaco entre|onde (o|a|perdeu|recebe)|inversao|regioes",
     "events", "sem lances com coordenadas não dá para apontar corredor da perda, espaço entre linhas ou distância entre "
               "setores{shots}"),
    (r"press|gatilho|ppda|altura de recupera|linha subiu|bloco", "events",
     "pressão, altura do bloco e gatilhos não são medidos por esta fonte — o PPDA, quando aparece, é aproximado pelos totais"),
    (r"bloco|periodo|momentum|inicio|minutos finais|intervalo|apos o gol|curva", "time",
     "não há estatísticas por período nesta fonte: só a linha do tempo (gols, trocas, cartões) e, quando existe, os chutes "
     "com minuto"),
    (r"fisic|velocidade|veloz|cansad|intensidade|tracking", "physical",
     "velocidade, distância e desgaste não são medidos — nenhum número físico aparece aqui"),
    (r"video|intencao|deliberad|recua tarde", "video",
     "intenção do treinador, recuo deliberado e posicionamento da última linha só se confirmam no vídeo"),
]


def _title(p: str) -> str:
    """Pedido sem o verbo de comando ("Separe controle territorial" → "Controle territorial")."""
    t = re.sub(r"^(termine (dizendo|com)|separe|compare(-os)?( e diga)?|divida( em)?|defina( se)?|identifique( se)?|diga|"
               r"explique|calcule|apresente|formule|conte|mostre|avalie|procure|responda|audite|diferencie|indique|cruze|"
               r"use|decida( se)?|ele pergunta:)\s+", "", (p or "").strip(), flags=re.I)
    t = t or p
    return t[0].upper() + t[1:] if t else t


def _digest(md: str, used: set, n_bullets: int = 3) -> Tuple[Optional[str], List[str]]:
    """Resposta direta + até n tópicos ainda não ditos nesta resposta."""
    if not md:
        return None, []
    md = re.sub(r"\n\n_Fonte:[^\n]*_\s*$", "", md)
    m = re.search(r"\*\*Resposta direta:\*\*\s*(.+)", md)
    direct = m.group(1).strip() if m else None
    if direct is None:
        first = next((ln.strip() for ln in md.splitlines() if ln.strip() and not ln.startswith(("#", "|", "-", "_"))), "")
        direct = re.sub(r"^\*\*[^*]+\*\*\s*", "", first) or None
    bullets = []
    for ln in md.splitlines():
        s = ln.strip()
        if not s.startswith("- "):
            continue
        key = re.sub(r"\W+", "", _fold(s))[:120]
        if key in used:
            continue
        bullets.append(s[2:])
        used.add(key)
        if len(bullets) >= n_bullets:
            break
    if direct:
        dk = re.sub(r"\W+", "", _fold(direct))[:120]
        if dk in used:
            direct = None
        else:
            used.add(dk)
    return direct, bullets


def _coverage(g: Game) -> Dict[str, bool]:
    return {"events": bool(g.has_events), "shots": g.shots is not None and not g.shots.empty,
            "players": g.players is not None and not g.players.empty,
            "time": bool(g.has_events or (g.shots is not None and not g.shots.empty) or (g.extra or {}).get("momentum")),
            "physical": False, "video": False}


def answer(g: Game, question: str, team: str, memory=None) -> Optional[Dict[str, Any]]:
    ps = parts(question)
    if len(ps) < 2:
        return None
    used_fn: set = set()
    used_at: Dict[str, int] = {}
    used_txt: set = set()
    items: List[Tuple[str, Optional[str], List[str]]] = []
    gaps: List[str] = []
    ev_gaps: List[str] = []
    for p in ps:
        fp = _fold(p)
        done = False
        if not g.has_events and re.search(EVENT_ONLY, fp) and not re.search(r"chut|finaliz|xg", fp):
            ev_gaps.append(p)                       # pedido de onde/como cada ação aconteceu: sem lances = lacuna
            continue
        for pat, fns in ASPECTS:
            if not re.search(pat, fp):
                continue
            names = [getattr(fn, "__name__", repr(fn)) for fn in fns]
            if all(nm in used_fn for nm in names):     # o assunto já foi respondido: aponta o item, não cai em outro tema
                k = min(used_at[nm] for nm in names)
                items.append((p, f"está no item {k} acima (mesma leitura, mesmos números).", []))
                done = True
                break
            for fn, name in zip(fns, names):
                if name in used_fn:
                    continue
                try:
                    md = fn(g, p, team, memory)
                except Exception as exc:                    # noqa: BLE001
                    R._log_error("composta_" + name, exc)
                    md = None
                if not md:
                    continue
                d, b = _digest(md, used_txt)
                if not d and not b:
                    continue
                used_fn.add(name)
                used_at[name] = len(items) + 1
                items.append((p, d, b))
                done = True
                break
            if done:
                break
        if not done:
            gaps.append(p)
    if len(items) < 2 and not (items and ev_gaps):
        return None
    short = not _is_long(question)
    if short:                                       # pergunta curta: só as partes com leitura própria
        items = [it for it in items if not (it[1] or "").startswith("está no item")]
        if gaps or len(items) < 2:
            return None
    cov = _coverage(g)
    fq = _fold(question)
    out = []
    p0, d0, b0 = items[0]
    out.append(f"**Resposta direta:** {d0 or (b0[0] if b0 else '')}")
    for i, (p, d, b) in enumerate(items, 1):
        head = _title(p)
        head = head if len(head) <= 140 else head[:137].rsplit(" ", 1)[0] + "…"
        body = []
        if d and i > 1:
            body.append(d)
        body += [f"- {x}" for x in b]
        out.append(f"**{i}. {head[0].upper() + head[1:]}**\n" + ("\n".join(body) if body else "_(ver resposta direta)_"))
    if ev_gaps:
        out.append("**Pedem lances com coordenadas (este jogo não tem):** " + "; ".join(_title(x).rstrip("?") for x in ev_gaps[:5])
                   + " — para isso é preciso saber onde começou e terminou cada passe, condução, perda e recuperação. "
                   "Não vou chutar um corredor.")
    if gaps:
        out.append("**Sem número para responder:** " + "; ".join(gp.rstrip("?") for gp in gaps[:4]) +
                   " — a fonte deste jogo não traz o dado que essas partes pedem.")
    if short:
        return {"markdown": "\n\n".join(out), "n_items": len(items), "n_parts": len(ps), "gaps": gaps}
    lim = []
    for pat, key, txt in LIMITS:
        if re.search(pat, fq) and not cov.get(key):
            shots = ("; os CHUTES têm local registrado, então o lugar das finalizações aparece" if cov["shots"] else "")
            who = next((x for x in ps if re.search(pat, _fold(x))), None)
            cite = f"“{_title(who)[:90].rstrip(' ,')}” — " if who else ""
            lim.append(cite + txt.format(shots=shots))
    if lim:
        out.append("**O que estes dados não mostram:**\n" + "\n".join(f"- {x}" for x in dict.fromkeys(lim)))
    if re.search(r"intervenc|plano|o que muda|o que fazer|recomend|treino|exercicio|ajuste", fq):
        from src.intelligence.lab_ai.brain import deficits

        d = deficits(g, team)[:4]
        if d:
            words = set(re.findall(r"\w{4,}", fq))
            rel = [len(words & set(re.findall(r"\w{4,}", _fold(lab)))) for _, lab in d]
            k = max(range(len(d)), key=lambda i: (rel[i], -i)) if max(rel) > 0 else \
                sum(map(ord, question)) % len(d)
            lab = d[k][1]
            beh = next((f" — {b}: {ex}" for pat, b, ex, _ in TRAINING if re.search(pat, _fold(lab))), "")
            out.append(f"**Intervenção prática para {g.pt(team)} (ligada a esta pergunta):** corrigir "
                       f"{lab.split(':')[0]} ({lab.split(':', 1)[1].strip()}){beh}. Indicador: o mesmo número no próximo "
                       "jogo.")
    level = sum([cov["events"] * 2, cov["shots"], cov["players"], bool((g.extra or {}).get("momentum"))])
    conf = "alta" if level >= 4 else "média" if level >= 2 else "baixa"
    why = []
    why.append(f"{len(items)} de {len(ps)} pedidos respondidos com número")
    if ev_gaps:
        why.append(f"{len(ev_gaps)} exigem lances com coordenadas")
    why.append("lances com coordenadas" if cov["events"] else "só totais da partida (sem lances)")
    if cov["shots"]:
        why.append("mapa de chutes com xG")
    weakest = (ev_gaps + gaps)[0] if (ev_gaps or gaps) else items[-1][0]
    why.append(f"base mais fraca: “{_title(weakest)[:70].rstrip(' ,')}”")
    why.append("um jogo é amostra pequena para tendência")
    out.append(f"**Confiança: {conf}** — " + "; ".join(why) + ".")
    return {"markdown": "\n\n".join(out), "n_items": len(items), "n_parts": len(ps), "gaps": gaps}


def single(g: Game, question: str, team: str, memory=None) -> Optional[Tuple[str, str]]:
    """Rodada 27v: pergunta curta de um tema só ("quem deve ser provocado, neutralizado ou protegido?") → a leitura do
    tema, direto (usada quando o cérebro não respondeu ou respondeu com pouca confiança)."""
    fq = _fold(question)
    for pat, fns in ASPECTS[:-1]:                # o último padrão ("melhor/superior") é genérico demais sozinho
        if not re.search(pat, fq):
            continue
        for fn in fns:
            try:
                md = fn(g, question, team, memory)
            except Exception as exc:              # noqa: BLE001
                R._log_error("tema_direto_" + getattr(fn, "__name__", "?"), exc)
                md = None
            if md:
                return getattr(fn, "__name__", "tema"), md
    return None
