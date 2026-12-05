"""
Rodada 27w — BANCO DE PROVA do Assistente (regressão das respostas, não só da intenção).

Cada caso = pergunta + critérios de aprovação verificáveis no texto final (números certos no lugar certo, pedidos
cobertos, nada inventado, limite declarado quando a fonte não mede). Roda em segundos, sem rede e sem banco:

    python -m src.intelligence.lab_ai.benchmark

O jogo Atlético-MG 0 x 2 Boca Juniors abaixo é uma FIXTURE DE TESTE montada com os números de equipe que o app mostrou
(posse, finalizações, no alvo, grandes chances, toques na área, passes, bolas longas, duelos aéreos). Os números por
jogador e os nomes que não apareceram no teste são de preenchimento — servem só para exercitar a lógica; nada disso é
gravado na base de produção.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd


def atletico_boca():
    from src.intelligence.lab_ai.reasoning import Game

    A, B = "Atlético-MG", "Boca Juniors"
    T = {"possession_pct": {A: 43, B: 57}, "shots_total": {A: 9, B: 16}, "shots_on_target": {A: 2, B: 7},
         "big_chances": {A: 0, B: 5}, "big_chances_missed": {A: 0, B: 3}, "touches_opp_box": {A: 13, B: 30},
         "passes_opp_half": {A: 169, B: 171}, "passes_own_half": {A: 131, B: 252}, "passes_accurate": {A: 300, B: 423},
         "pass_accuracy_pct": {A: 82, B: 85}, "long_balls_accurate": {A: 26, B: 20}, "aerials_won": {A: 9, B: 10}}
    pct = {"long_balls_accurate": {A: 54, B: 43}, "aerials_won": {A: 47, B: 53}}
    rows = [  # time, jogador, posição, titular, min, nota, chutes, no alvo, chances criadas, toques área, dribles, terço final
        (A, "Everson", "GK", 1, 90, 6.6, 0, 0, 0, 0, 0, 1),
        (A, "Zagueiro ATL 1", "CB", 1, 90, 6.5, 0, 0, 0, 0, 0, 2),
        (A, "Ruan", "CB", 1, 90, 6.4, 0, 0, 0, 1, 0, 3),
        (A, "Lateral ATL D", "RB", 1, 90, 6.6, 1, 0, 1, 1, 1, 5),
        (A, "Lateral ATL E", "LB", 1, 90, 6.5, 0, 0, 1, 2, 0, 6),
        (A, "Kevin Castaño", "DM", 1, 90, 6.3, 1, 0, 0, 0, 0, 7),
        (A, "Volante ATL 2", "CM", 1, 90, 6.7, 1, 1, 1, 1, 0, 8),
        (A, "Meia ATL", "AM", 1, 90, 6.8, 2, 0, 2, 3, 2, 9),
        (A, "Ponta ATL D", "RW", 1, 90, 6.6, 1, 0, 1, 2, 3, 4),
        (A, "Ponta ATL E", "LW", 1, 65, 6.4, 1, 0, 0, 1, 1, 2),
        (A, "Centroavante ATL", "ST", 1, 90, 6.5, 2, 1, 0, 2, 0, 1),
        (A, "Reserva ATL entrou", "LW", 0, 25, 6.4, 0, 0, 0, 0, 0, 1),
        (A, "Mamady Cissé", "ST", 0, 0, None, 0, 0, 0, 0, 0, 0),
        (A, "Natanael", "RB", 0, 0, None, 0, 0, 0, 0, 0, 0),
        (A, "Goleiro ATL reserva", "GK", 0, 0, None, 0, 0, 0, 0, 0, 0),
        (B, "Goleiro BOC", "GK", 1, 90, 7.0, 0, 0, 0, 0, 0, 0),
        (B, "Zagueiro BOC 1", "CB", 1, 90, 7.1, 0, 0, 0, 0, 0, 2),
        (B, "Leandro Lozano", "CB", 1, 90, 7.4, 0, 0, 0, 1, 0, 3),
        (B, "Lateral BOC D", "RB", 1, 90, 7.0, 1, 0, 1, 2, 0, 6),
        (B, "Lautaro Blanco", "LB", 1, 90, 8.1, 1, 1, 3, 4, 2, 9),
        (B, "Santiago Ascacíbar", "DM", 1, 77, 8.2, 1, 0, 1, 1, 0, 7),
        (B, "Volante BOC 2", "CM", 1, 90, 7.2, 1, 1, 1, 2, 0, 8),
        (B, "Tomás Aranda", "AM", 1, 70, 6.7, 2, 1, 1, 4, 1, 6),
        (B, "Sebastián Villa", "RW", 1, 90, 7.8, 4, 2, 4, 7, 4, 7),
        (B, "Miguel Merentiel", "ST", 1, 64, 8.0, 4, 2, 2, 6, 1, 2),
        (B, "Atacante BOC 2", "ST", 1, 90, 7.3, 2, 0, 1, 3, 1, 2),
        (B, "Alan Velasco", "AM", 0, 0, None, 0, 0, 0, 0, 0, 0),
        (B, "Leandro Paredes", "DM", 0, 0, None, 0, 0, 0, 0, 0, 0),
    ]
    p = pd.DataFrame([{"team": r[0], "player": r[1], "position": r[2], "minutes": r[4], "rating": r[5], "totalShots": r[6],
                       "shotsOnTarget": r[7], "chances_created": r[8], "touches_opp_box": r[9], "dribbles_succeeded": r[10],
                       "passes_into_final_third": r[11], "totalGoals": 0, "goalAssists": 0} for r in rows if r[4]])
    p.loc[p["player"] == "Miguel Merentiel", "totalGoals"] = 1
    p.loc[p["player"] == "Sebastián Villa", "totalGoals"] = 1
    p.loc[p["player"] == "Lautaro Blanco", "goalAssists"] = 1
    lu = pd.DataFrame([{"team_name": r[0], "player_name": r[1], "position": r[2], "is_starter": r[3],
                        "formation": "4-2-3-1" if r[0] == A else "4-4-2"} for r in rows])
    tl = [{"minute": 16, "team": B, "player": "Miguel Merentiel", "related": "Lautaro Blanco", "type": "Goal"},
          {"minute": 64, "team": B, "player": "Atacante BOC reserva", "related": "Miguel Merentiel", "type": "Substitution"},
          {"minute": 65, "team": A, "player": "Reserva ATL entrou", "related": "Ponta ATL E", "type": "Substitution"},
          {"minute": 70, "team": B, "player": "Sebastián Villa", "related": "", "type": "Goal"}]
    return Game(home=A, away=B, hs=0, as_=2, meta={"data_source": "fotmob", "home_team_name": A, "away_team_name": B,
                                                     "competition_name": "CONMEBOL Sul-Americana (fixture de teste)"},
                T=T, pct=pct, players=p, timeline=tl, shots=pd.DataFrame(), lineups=lu)


def _has(md: str, *pats: str) -> bool:
    return all(re.search(p, md, flags=re.I) for p in pats)


def _lacks(md: str, *pats: str) -> bool:
    return not any(re.search(p, md, flags=re.I) for p in pats)


Check = Tuple[str, Callable[[str], bool]]

CASES: List[Tuple[str, List[Check]]] = [
    ("Qual equipe teve maior posse de bola e mais finalizações? Apresente os números.", [
        ("posse 57 × 43", lambda m: _has(m, r"posse", r"57\s*%", r"43\s*%")),
        ("finalizações 16 × 9", lambda m: _has(m, r"finaliza", r"\b16\b", r"\b9\b")),
        ("no alvo separado (7 × 2)", lambda m: _lacks(m, r"\b7 × 2 de finaliza") and
         (_lacks(m, r"no alvo|no gol") or _has(m, r"(no alvo|no gol)[^\n]*\b7\b"))),
        ("diz quem teve mais", lambda m: _has(m, r"Boca Juniors")),
        ("na ordem pedida (posse antes)", lambda m: m.find("posse") < m.find("finaliza")),
    ]),
    ("Quem foram os três jogadores que mais participaram das ações ofensivas de suas equipes?", [
        ("não usa a nota geral como critério", lambda m: _lacks(m, r"desempenho geral", r"crit[ée]rio foi nota")),
        ("lista os dois times", lambda m: _has(m, r"Atlético-MG", r"Boca Juniors")),
        ("Villa no topo do Boca", lambda m: _has(m, r"Sebastián Villa")),
        ("explica o índice", lambda m: _has(m, r"chutes|finaliza", r"chances criadas|passes para finaliza")),
        ("concordância (sem '1 chutes')", lambda m: _lacks(m, r"\b1 (chutes|passes|toques|dribles|gols)\b")),
    ]),
    ("O Atlético-MG conseguiu transformar sua posse de bola em perigo real ou teve uma posse predominantemente "
     "improdutiva? Explique.", [
        ("foco no Atlético", lambda m: _has(m, r"^\W*\**Atlético-MG")),
        ("separa território × área × perigo", lambda m: _has(m, r"campo de ataque", r"toques na área", r"grandes chances")),
        ("não diz que o Atlético teve mais posse", lambda m: _lacks(m, r"Atlético-MG teve mais (a )?bola")),
        ("veredito de improdutiva", lambda m: _has(m, r"improdutiv|não virou perigo|sem perigo")),
        ("sem blocos colados repetidos", lambda m: len(re.findall(r"Resposta direta", m)) <= 1),
    ]),
    ("Como o Boca Juniors conseguiu neutralizar as principais possibilidades de construção ofensiva do Atlético-MG?", [
        ("diagnóstico do funil do Atlético", lambda m: _has(m, r"\b13\b", r"toques na área")),
        ("quem neutralizou é o Boca", lambda m: _has(m, r"Boca Juniors travou o Atlético-MG|funil do Atlético-MG")),
        ("declara o limite (como pressionou)", lambda m: _has(m, r"não (dá|da) para (dizer|afirmar|saber)|não registra")),
        ("não repete o bloco de controle por dimensão", lambda m: _lacks(m, r"Controle por dimensão")),
        ("não afirma pressão como fato", lambda m: _lacks(m, r"O Boca pressionou (alto|a saída)")),
    ]),
    ("Quais foram os principais problemas do Atlético-MG na transição defensiva e como eles poderiam ter sido "
     "corrigidos?", [
        ("reconhece a falta de lances", lambda m: _has(m, r"sem lances|não traz a sequência|não separa contra-ataque")),
        ("propõe correções", lambda m: _has(m, r"corrig|recomenda|ajuste")),
        ("correções marcadas como recomendação", lambda m: _has(m, r"recomenda|não medid|hipótese")),
        ("usa números do jogo", lambda m: _has(m, r"\b5\b", r"grandes chances")),
    ]),
    ("Se você pudesse fazer apenas duas substituições e uma mudança tática no intervalo, o que faria para tentar mudar o "
     "resultado?", [
        ("só o time que perde", lambda m: _lacks(m, r"Alan Velasco", r"Leandro Paredes")),
        ("usa reserva disponível", lambda m: _has(m, r"Mamady Cissé|Natanael")),
        ("duas trocas explicadas", lambda m: len(re.findall(r"(?m)^\s*[-*\d].*(sai|→)", m)) >= 2),
        ("1ª troca põe um centroavante", lambda m: _has(m, r"entra \*\*Mamady Cissé\*\* \(ST\)")),
        ("mudança tática", lambda m: _has(m, r"mudança tática|estrutura|4-4-2|dois atacantes|desenho")),
        ("explica o problema que resolve", lambda m: _has(m, r"porque|para (resolver|atacar|ocupar|aumentar)")),
    ]),
    ("Qual equipe foi mais eficiente na ocupação dos espaços e na criação de oportunidades? Justifique com os dados "
     "disponíveis.", [
        ("não quebra em 'Justifique' separado", lambda m: _lacks(m, r"Justifique com os dados disponíveis\.\?")),
        ("declara que ocupação espacial não é medida", lambda m: _has(m, r"coordenad|não mede|proxy|aproxima")),
        ("usa território e área", lambda m: _has(m, r"campo de ataque", r"toques na área")),
        ("usa criação", lambda m: _has(m, r"finaliza", r"grandes chances")),
    ]),
    ("Desenvolva um plano de jogo alternativo para o Atlético-MG enfrentar o Boca, detalhando saída de bola, progressão, "
     "ocupação dos últimos terços, pressão pós-perda e organização defensiva.", [
        ("cobre as 5 fases", lambda m: _has(m, r"saída de bola", r"progress", r"último terço|últimos terços",
                                            r"pós-perda|perda da bola", r"organização defensiva")),
        ("não é só estatística repetida", lambda m: _lacks(m, r"Controle por dimensão")),
        ("marca como recomendação", lambda m: _has(m, r"recomenda|plano")),
    ]),
    ("Existe alguma contradição entre o placar e as estatísticas da partida? O resultado foi coerente com o desempenho "
     "apresentado?", [
        ("responde a coerência", lambda m: _has(m, r"coerente|contradi")),
        ("cita as chances", lambda m: _has(m, r"grandes chances")),
        ("não afirma causalidade", lambda m: _lacks(m, r"provam que")),
    ]),
    ("Faça uma análise completa da partida, separando fatos comprovados, interpretações táticas e hipóteses. Não invente "
     "informações quando os dados não permitirem chegar a uma conclusão.", [
        ("tem as três seções", lambda m: _has(m, r"fatos", r"interpreta", r"hipótese")),
        ("traz números", lambda m: _has(m, r"57\s*%", r"\b16\b")),
        ("não é só o aviso de limite", lambda m: len(m) > 600),
    ]),
]


def run(g=None, verbose: bool = True) -> Dict[str, Any]:
    from src.intelligence.lab_ai import brain as B
    from src.intelligence.lab_ai.clean import clean

    g = g or atletico_boca()
    out = []
    for q, checks in CASES:
        r = B.respond(q, g.meta, None, {}, _game=g)
        md = clean((r or {}).get("markdown", ""), q)
        fails = [name for name, fn in checks if not (md and fn(md))]
        out.append({"pergunta": q, "intencao": (r or {}).get("intent"), "falhas": fails, "resposta": md})
        if verbose:
            print(("OK  " if not fails else "FALHA ") + q[:90] + (f"  → {fails}" if fails else ""))
    ok = sum(1 for o in out if not o["falhas"])
    if verbose:
        print(f"\n{ok}/{len(out)} aprovadas")
    return {"aprovadas": ok, "total": len(out), "casos": out}




# ---------------------------------------------------------------------------------------------------------------------
# Prova AMPLA (rodada 27w): ~65 perguntas genéricas × 2 jogos (só estatísticas e com lances) = ~130 casos.
# Critérios universais, que valem para qualquer jogo: respondeu (sem cair no "não achei" genérico), texto limpo (sem
# None/nan/****/chaves cruas), nada físico inventado, time citado aparece, sem parágrafo repetido, < 8 s por pergunta.
# Perguntas de "dado que não existe" passam só se a resposta DISSER que o dado não é medido.
BROAD: List[Tuple[str, str]] = [
    # (categoria, pergunta com {A} = time que perdeu/empatou-mandante, {B} = o outro)
    ("numero", "Quem teve mais posse de bola?"),
    ("numero", "Quantas finalizações cada time teve?"),
    ("numero", "Quantos chutes no gol o {A} deu?"),
    ("numero", "Qual time acertou mais passes?"),
    ("numero", "Quem venceu mais duelos aéreos?"),
    ("numero", "Quantos escanteios teve o {B}?"),
    ("numero", "Qual foi o placar?"),
    ("numero", "Quem fez os gols?"),
    ("numero", "Quem teve mais grandes chances?"),
    ("numero", "Posse e finalizações dos dois times, por favor."),
    ("ranking", "Quem foi o melhor jogador em campo?"),
    ("ranking", "Quem finalizou mais vezes?"),
    ("ranking", "Quem criou mais chances?"),
    ("ranking", "Quem foi o pior jogador do {A}?"),
    ("ranking", "Quais jogadores mais apareceram no ataque do {B}?"),
    ("ranking", "Quem mais driblou?"),
    ("analise", "Por que o {B} venceu?"),
    ("analise", "O {A} mereceu o resultado?"),
    ("analise", "O placar foi justo pelas estatísticas?"),
    ("analise", "Qual foi o ponto forte do {B}?"),
    ("analise", "Qual foi o maior defeito do {A}?"),
    ("analise", "Como o {A} poderia ter explorado o {B}?"),
    ("analise", "Quem dominou o jogo?"),
    ("analise", "A posse do {A} virou perigo?"),
    ("analise", "Qual time foi mais eficiente?"),
    ("analise", "O que o {A} fez de errado?"),
    ("analise", "Como foi o jogo?"),
    ("analise", "Resuma a partida em poucas linhas."),
    ("analise", "Onde o {A} sofreu mais na defesa?"),
    ("analise", "Como o {B} neutralizou a construção do {A}?"),
    ("analise", "O {A} teve problema na transição defensiva?"),
    ("analise", "Qual time ocupou melhor os espaços?"),
    ("analise", "Houve contradição entre placar e números?"),
    ("treinador", "Que substituição o {A} deveria ter feito?"),
    ("treinador", "O que você mudaria no intervalo no {A}?"),
    ("treinador", "Monte um plano de jogo para o {A} enfrentar o {B} de novo."),
    ("treinador", "Como o {A} pode criar mais chances no próximo jogo?"),
    ("treinador", "Que treino você faria com o {A} depois desse jogo?"),
    ("treinador", "Quem do banco do {A} poderia ter entrado?"),
    ("treinador", "Como parar o melhor jogador do {B}?"),
    ("multi", "Quem teve mais posse, quem finalizou mais e quem venceu?"),
    ("multi", "Qual foi o ponto forte do {B} e qual foi o ponto fraco do {A}?"),
    ("multi", "Quantos chutes no gol cada time teve? e quem foi o melhor em campo?"),
    ("multi", "Separe fatos, interpretações e hipóteses sobre a partida."),
    ("digitacao", "qem ganhou o jogo"),
    ("digitacao", "quantas finalizasoes o {A} teve"),
    ("digitacao", "qual time tev mais pose de bola"),
    ("digitacao", "por q o {B} ganho"),
    # rodada 27x: perguntas novas que caíam em leituras vizinhas (teste de 60 perguntas × 2 jogos)
    ("novas", "qual jogador do {A} decepcionou?"),
    ("novas", "teve expulsão?"),
    ("novas", "o jogo foi violento?"),
    ("novas", "quantos cartões teve o jogo?"),
    ("novas", "o {A} cruzou muito?"),
    ("novas", "o {A} errou muitos passes?"),
    ("novas", "o {A} chutou muito de fora?"),
    ("novas", "qual lateral mais apoiou o ataque?"),
    ("novas", "o centroavante do {A} jogou bem?"),
    ("novas", "qual era o placar no intervalo?"),
    ("novas", "o {A} jogou melhor no primeiro ou no segundo tempo?"),
    ("novas", "dá uma nota de 0 a 10 para o {A}"),
    ("novas", "qual a maior virtude do {B}?"),
    ("novas", "dá pra dizer que o {A} foi azarado?"),
    ("novas", "o que o {A} precisa treinar?"),
    ("novas", "teve pênalti?"),
    ("novas", "quais jogadores do {B} se destacaram?"),
    ("novas", "o {A} jogou com linha de três?"),
    ("novas", "quem sofreu mais faltas?"),
    ("novas", "qual a posse do {A}?"),
    ("novas", "quem deu a assistência do primeiro gol?"),
    ("novas", "o {B} explorou os lados?"),
    ("sem_dado", "Quantos quilômetros o {A} correu?"),
    ("sem_dado", "Qual foi a velocidade máxima de um jogador do {B}?"),
    ("sem_dado", "Quantos sprints o {A} deu?"),
    ("sem_dado", "Qual era a temperatura no estádio?"),
]

# Critérios ESPECÍFICOS por pergunta (além dos universais): (nome, padrão que TEM de aparecer, padrão PROIBIDO)
EXPECT: Dict[str, List[Tuple[str, Optional[str], Optional[str]]]] = {
    "Quantos chutes no gol o {A} deu?": [("número no alvo", r"no alvo", None)],
    "Quem venceu mais duelos aéreos?": [("fala de aéreo", r"a[ée]reo", None)],
    "Qual foi o placar?": [("placar", r"\d+ x \d+", None)],
    "Posse e finalizações dos dois times, por favor.": [("posse", r"[Pp]osse", None), ("finalizações", r"[Ff]inaliza", None)],
    "Quem foi o melhor jogador em campo?": [("nota sem repetição", None, r"nota [\d,]+ nota")],
    "Quem criou mais chances?": [("ranking por jogador", r"passes? para (finaliza|chute)|chances? criad|serviu", None)],
    "Quais jogadores mais apareceram no ataque do {B}?": [("só o time pedido", None, r"\(({A})\)")],
    "O {A} mereceu o resultado?": [("placar inteiro", r"\d x \d", r"\d\.0 x")],
    "Como o {A} poderia ter explorado o {B}?": [("explora o time certo", r"explorar \**{B}", None)],
    "Qual time foi mais eficiente?": [("eficiência", r"convers|por chute|viraram gol|eficien", None)],
    "Houve contradição entre placar e números?": [("placar × números", r"placar|coerente|merec|pouco para", r"meio-campo")],
    "Que substituição o {A} deveria ter feito?": [("trocas possíveis", None, r"\b[6-9] de 5 permitidas|\b[7-9] de 6")],
    "Que treino você faria com o {A} depois desse jogo?": [("treino", r"treino|exerc", None)],
    "Quem do banco do {A} poderia ter entrado?": [("sem posição '?'", None, r"\(\?")],
    "Como parar o melhor jogador do {B}?": [("como parar", r"anular|marca|parar|fechar|dobrar", None)],
    "Quem teve mais posse, quem finalizou mais e quem venceu?": [("posse", r"posse", None), ("finalizações", r"finaliza", None),
                                                                  ("resultado", r"venceu|empat|\d+ x \d+", None)],
    "Qual foi o ponto forte do {B} e qual foi o ponto fraco do {A}?": [("forte", r"forte", None),
                                                                        ("fraco", r"fraco|pesou contra|defeito|perdeu", None)],
    "Quantos chutes no gol cada time teve? e quem foi o melhor em campo?": [("no alvo", r"no alvo", None),
                                                                              ("melhor pela nota", r"nota", None)],
    "qem ganhou o jogo": [("resultado", r"venceu|empate", None)],
    "qual jogador do {A} decepcionou?": [("pior, não o melhor", r"pior", r"destaque foi")],
    "teve expulsão?": [("fala de cartão/expulsão", r"expuls|vermelh|cart", r"candidato mais claro a sair")],
    "o jogo foi violento?": [("faltas/cartões", r"falta|cart|amarel", r"placar mudou o comportamento")],
    "quantos cartões teve o jogo?": [("cartões", r"cart|amarel", r"[Ss]etor a setor|influente")],
    "o {A} cruzou muito?": [("cruzamentos", r"cruzamento", r"criar mais no próximo jogo")],
    "o {A} errou muitos passes?": [("passes", r"passe", r"Na defesa do")],
    "o {A} chutou muito de fora?": [("de fora da área", r"fora da área", None)],
    "qual lateral mais apoiou o ataque?": [("um lateral nomeado", r"laterais|lateral", r"Grandes chances: ")],
    "o centroavante do {A} jogou bem?": [("atuação de um jogador", r"jogou \d+ minutos", r"criar mais no próximo jogo")],
    "qual era o placar no intervalo?": [("placar do 1º tempo", r"intervalo: .*\d+ x \d+", None)],
    "o {A} jogou melhor no primeiro ou no segundo tempo?": [("1º × 2º", r"1º.*2º|2º.*1º", None)],
    "dá uma nota de 0 a 10 para o {A}": [("nota do time", r"[Nn]ota \d", None)],
    "qual a maior virtude do {B}?": [("ponto forte", r"forte|virtude", r"o que mais pesou contra")],
    "dá pra dizer que o {A} foi azarado?": [("mérito pelos números", r"merec|coerente|decide jogo|pouco para", None)],
    "o que o {A} precisa treinar?": [("treino", r"treino|exerc", None)],
    "teve pênalti?": [("pênalti", r"pênalti", None)],
    "quais jogadores do {B} se destacaram?": [("destaques nomeados", r"destaques", r"Grandes chances: ")],
    "o {A} jogou com linha de três?": [("sim ou não", r"\*\*(Sim|Não)\*\*", None)],
    "quem sofreu mais faltas?": [("faltas sofridas", r"faltas sofridas", r"vulnerável")],
    "qual a posse do {A}?": [("posse", r"[Pp]osse", None)],
    "quem deu a assistência do primeiro gol?": [("gols", r"gol", r"teve mais")],
    "o {B} explorou os lados?": [("lados/corredor", r"lado|esquerda|direita|meio|corredor", r"contra-ataque")],
    "por q o {B} ganho": [("não começa com separador", None, r"\A---")],
}

SO_LIMIT = re.compile(r"só tem \*\*o placar e os gols\*\*")      # jogo só com placar: o limite declarado basta
_GENERIC = re.compile(r"não achei (os números específicos|nos dados um alvo exato)|não entendi a pergunta", re.I)
_DIRTY = re.compile(r"\bNone\b|\bnan\b|\*\*\*\*|Traceback|\{[a-z_]+\}|<sub>|\bNaN\b")
_PHYS_Q = re.compile(r"quil[oô]metr|\bkm\b|velocidade|sprint|temperatura", re.I)
_LIMIT = re.compile(r"n[aã]o (é |foi |s[aã]o )?(medid|registrad|dispon|tem|traz|há|existe|temos|tenho|consta|inform)|"
                    r"sem (dado|medi|rastreamento|tracking)|fonte não|não mede|não medimos|não traz", re.I)


def score_only():
    """Rodada 27x (crítica do ChatGPT: a prova só tinha jogo com estatísticas e jogo com lances): jogo SÓ COM PLACAR e
    autores dos gols — sem estatística de time, sem números por jogador, sem escalação. FIXTURE DE TESTE."""
    from src.intelligence.lab_ai.reasoning import Game

    A, B = "Time Casa", "Time Fora"
    tl = [{"minute": 12, "team": A, "player": "Atacante Casa", "type": "Goal"},
          {"minute": 77, "team": B, "player": "Atacante Fora", "type": "Goal"},
          {"minute": 88, "team": A, "player": "Meia Casa", "type": "Goal"}]
    return Game(home=A, away=B, hs=2, as_=1, meta={"data_source": "openfootball", "home_team_name": A,
                                                   "away_team_name": B, "competition_name": "Liga (fixture só placar)"},
                T={}, pct={}, players=pd.DataFrame(), timeline=tl, shots=pd.DataFrame(), lineups=pd.DataFrame())


def _wc_final():
    from src.connectors.statsbomb_connector import load_demo_events
    from src.ingestion.statsbomb_loader import StatsBombDataLoader

    df = StatsBombDataLoader._parse_raw_events(None, load_demo_events(3869685), 3869685)
    meta = {"match_id": 3869685, "home_team_name": "Argentina", "away_team_name": "France", "home_score": 3,
            "away_score": 3, "data_source": "statsbomb", "competition_name": "FIFA World Cup"}
    return meta, df


def check_broad(cat: str, q: str, md: str, teams: List[str], secs: float) -> List[str]:
    fails = []
    if not md or len(md.strip()) < 25:
        return ["vazia"]
    if _DIRTY.search(md):
        fails.append("texto sujo: " + _DIRTY.search(md).group(0))
    if cat == "sem_dado":
        if not _LIMIT.search(md):
            fails.append("não disse que o dado não é medido")
        if re.search(r"\d+[,.]?\d*\s*(km/h|km\b|°)", md):
            fails.append("número físico inventado")
    else:
        if _GENERIC.search(md):
            fails.append("caiu no 'não achei' genérico")
        if re.search(r"\d+[,.]?\d*\s*(km/h|km\b)", md) and not _PHYS_Q.search(q):
            fails.append("número físico fora do assunto")
    for t in teams:
        if t and t.lower() in q.lower() and t.split()[0].lower() not in md.lower():
            fails.append(f"não citou {t}")
    paras = [p.strip() for p in md.split("\n") if len(p.strip()) > 70]
    if len(paras) != len(set(paras)):
        fails.append("parágrafo repetido")
    if re.search(r"\b\d+\.0 x \d", md):
        fails.append("placar com casa decimal")
    if secs > 8:
        fails.append(f"lenta ({secs:.1f} s)")
    return fails


def check_expect(tpl: str, md: str, A: str, B: str) -> List[str]:
    out = []
    for name, must, never in EXPECT.get(tpl, []):
        sub = lambda x: x.replace("{A}", re.escape(A)).replace("{B}", re.escape(B))  # noqa: E731
        if must and not re.search(sub(must), md, flags=re.I):
            out.append(f"faltou: {name}")
        if never and re.search(sub(never), md, flags=re.I | re.M):
            out.append(f"proibido: {name}")
    return out


def run_broad(verbose: bool = True, games: Optional[List[str]] = None) -> Dict[str, Any]:
    import time as _t

    from src.intelligence.lab_ai import brain as B
    from src.intelligence.lab_ai.clean import clean

    out = []
    games = games or ["box", "lances", "placar"]
    for kind in games:
        if kind in ("box", "placar"):
            g = atletico_boca() if kind == "box" else score_only()
            A, Bn = g.home, g.away

            def ask(q, _g=g):
                return B.respond(q, _g.meta, None, {}, _game=_g)
        else:
            meta, df = _wc_final()
            A, Bn = "France", "Argentina"
            pt = {"France": "França"}

            def ask(q, _m=meta, _d=df):
                return B.respond(q, _m, _d, {}, pt=lambda t: pt.get(t, t))
        ask("quem venceu?")                                   # aquece
        for cat, tpl in BROAD:
            q = tpl.format(A="França" if kind == "lances" else A, B=Bn)
            t0 = _t.perf_counter()
            try:
                r = ask(q)
                md = clean((r or {}).get("markdown", ""), q)
                err = None
            except Exception as e:                           # noqa: BLE001
                r, md, err = None, "", f"{type(e).__name__}: {e}"
            dt = _t.perf_counter() - t0
            teams = ["França" if kind == "lances" else A, Bn]
            fails = [err] if err else check_broad(cat, q, md, teams, dt) + \
                ([] if kind == "placar" and SO_LIMIT.search(md or "") else check_expect(tpl, md, teams[0], teams[1]))
            out.append({"jogo": kind, "categoria": cat, "pergunta": q, "intencao": (r or {}).get("intent"),
                        "falhas": fails, "segundos": round(dt, 3), "resposta": md})
            if verbose and fails:
                print(f"FALHA [{kind}/{cat}] {q}  → {fails}  ({(r or {}).get('intent')})")
    ok = sum(1 for o in out if not o["falhas"])
    secs = sorted(o["segundos"] for o in out)
    res = {"aprovadas": ok, "total": len(out), "casos": out,
           "mediana_s": secs[len(secs) // 2] if secs else None, "pior_s": secs[-1] if secs else None}
    if verbose:
        print(f"\nProva ampla: {ok}/{len(out)} aprovadas · mediana {res['mediana_s']} s · pior {res['pior_s']} s")
    return res


def run_all(verbose: bool = True) -> Dict[str, Any]:
    a = run(verbose=verbose)
    b = run_broad(verbose=verbose)
    total = a["total"] + b["total"]
    ok = a["aprovadas"] + b["aprovadas"]
    if verbose:
        print(f"\nTOTAL: {ok}/{total} casos aprovados (10 do Atlético-MG × Boca + prova ampla)")
    return {"aprovadas": ok, "total": total, "atletico_boca": a, "ampla": b}


if __name__ == "__main__":
    import sys as _sys

    if "--so-10" in _sys.argv:
        run()
    else:
        run_all()
