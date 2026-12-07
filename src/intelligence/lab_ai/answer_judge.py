"""
Rodada 27t — o JUIZ da resposta: "esta resposta responde ao que foi perguntado?"

Uma resposta numericamente certa que não responde à pergunta é uma resposta ERRADA. O juiz extrai da pergunta os
conceitos de futebol que ela pede (desarmes, banco, empate, pontas × por dentro, eficiência…), os jogadores e times
citados, e mede quanto a resposta cobre disso (fidelidade 0–1). Penaliza dado fora do assunto (valor de mercado numa
pergunta de erro, tabela genérica) e bônus para resposta direta com evidência.

Usos: (1) escolher entre várias interpretações da mesma pergunta (cenários + intenções do classificador) — a de maior
fidelidade responde; (2) depois de todos os motores, se a resposta final cobre mal a pergunta, o cérebro tenta de novo
sem limite de confiança; (3) blocos já mostrados nesta conversa não se repetem (`dedupe`); (4) nota de qualidade
gravada junto com a resposta (vira sinal de treino: respostas de baixa fidelidade = exemplos negativos).
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Tuple

from src.intelligence.lab_ai.reasoning import _fold

CONCEPTS: List[Tuple[str, str, float]] = [   # (padrão na pergunta, o que a resposta precisa ter, peso)
    (r"desarm", r"desarm", 1.0), (r"intercept", r"intercept", 1.0),
    (r"(rasg|quebr)\w* (as |a )?linhas?", r"quebram linhas|rasg", 1.0),
    (r"substitu|trocas?\b|quem entrou|entrar|mexid|mexeu", r"entr|troca|substitu|no lugar", 1.0),
    (r"banco|reserva", r"banco|reserva|não entr", 1.0), (r"empat", r"empat", .8),
    (r"escanteio", r"escanteio", 1.0), (r"goleir", r"goleir", .8), (r"\bposse\b", r"posse", .6),
    (r"\bxg\b", r"xg", .6), (r"toques na area", r"toques", .8), (r"finaliz|chut", r"finaliz|chute", .6),
    (r"eficien", r"eficien|por chute|conversão|produção", 1.0),
    (r"\berr(o|os|ou|ar)\b", r"erro|errou|errad|perd|falh|chance perdida", 1.0),
    (r"acoes defensivas|defensivamente|eficiencia defensiva", r"desarm|intercept|corte|recupera", 1.0),
    (r"cada posicao|por posicao|setor", r"zaga|meio|ataque|lateral|setor|defesa", 1.0),
    (r"padrao|se repetiu", r"padrão|repet", .8), (r"marcado primeiro|marcasse primeiro|saido na frente", r"primeiro|hipótese", 1.0),
    (r"pontas|pelos lados", r"ponta|lado", .8), (r"triangula|tabela", r"triangula|tabela|combina", .8),
    (r"por dentro|pelo meio", r"dentro|meio", .6), (r"de fora", r"de fora", .8), (r"tocando", r"dentro|tocando|entrar", .6),
    (r"construcao|saida de bola", r"constru|saída|passa", 1.0), (r"ritmo", r"ritmo|pressão|antes", .8),
    (r"proxim[oa] (adversario|rival|jogo)", r"próximo", 1.0), (r"control|domin", r"control|domin", .8),
    (r"sem a bola", r"sem a bola|cedid", .8), (r"cruzament", r"cruzament", .8), (r"bola parada", r"bola parada|escanteio", .8),
    (r"passes?\b", r"passe", .5), (r"criac|criar|oportunidades|chances", r"chance|cria|xg", .6),
    (r"transic|contra-?ataque", r"transi|contra-ataque", .8), (r"pressao|pression", r"press", .8),
    (r"melhorar|onde deveria", r"melhor", .5), (r"mudar|mudanca", r"mud|ajust", .6),
    (r"estilo|plano de jogo", r"estilo|plano", .6), (r"placar", r"placar|resultado|x \d", .5),
    (r"rede neural", r"rede neural|lances", 1.0), (r"perig|amea[cs]", r"xg|chute|finaliz|cri|perig", 1.0), (r"buraco|brecha", r"setor|espaço|buraco|miolo", 1.0),
    (r"efici", r"efici", .8), (r"lado|corredor", r"lado|corredor|esquerda|direita", .6),
]
OFF_TOPIC = [(r"valor de mercado|€ ", r"valor|mercado|caro|preço|custa"),     # (marca na resposta, o que liberaria)
             (r"estatística\s+\|?\s*\w", r"tabela|estatística")]
GENERIC = re.compile(r"Lances no recorte:|Para análises espaciais, escolha uma partida", re.I)


def required(question: str) -> List[Tuple[str, float]]:
    fq = _fold(question)
    return [(ans, w) for qp, ans, w in CONCEPTS if re.search(qp, fq)]


def missing(question: str, answer: str) -> List[str]:
    """r28i (ASSIST-COVERAGE-AND-INFERENCE-001): o que a pergunta pediu e a resposta NÃO tratou — com as palavras da
    própria pergunta (ex.: "desarmes", "escanteio"), para a resposta dizer isso no corpo, não só num painel."""
    fq, fa = _fold(question), _fold(answer or "")
    out: List[str] = []
    for qp, ans, w in CONCEPTS:
        m = re.search(qp, fq)
        if m and w >= .8 and not re.search(ans, fa):
            word = m.group(0).strip()
            if word and word not in out:
                out.append(word)
    return out


def score(question: str, answer: str, names: Iterable[str] = ()) -> float:
    """Fidelidade 0–1 da resposta à pergunta."""
    if not answer:
        return 0.0
    fa = _fold(answer)
    req = required(question)
    names = [n for n in names if n]
    tot = sum(w for _, w in req) + .8 * len(names)
    got = sum(w for ans, w in req if re.search(ans, fa)) + sum(.8 for n in names if _fold(n) in fa)
    s = (got / tot) if tot else .6
    fq = _fold(question)
    for mark, allow in OFF_TOPIC:
        if re.search(mark, answer, re.I) and not re.search(allow, fq):
            s -= .5
    if GENERIC.search(answer):
        s -= .3
    if re.search(r"resposta direta|em uma frase|o essencial|direto ao ponto", fa):
        s += .05
    if len(answer) > 3500:                                 # muito texto = provavelmente blocos colados
        s -= .1
    return max(0.0, min(1.0, s))


def cited_names(question: str, g) -> List[str]:
    try:
        from src.intelligence.lab_ai.brain import players_in, named_teams

        return list(players_in(g, question)) + [g.pt(t) for t in named_teams(g, question)]
    except Exception:                                       # noqa: BLE001
        return []


def best(question: str, cands: List[Tuple[str, str]], names: Iterable[str] = ()) -> Optional[Tuple[str, str, float]]:
    """(rótulo, markdown, nota) da candidata mais fiel; empate fica com a primeira (a regra mais específica)."""
    out = None
    names = list(names)
    for lab, md in cands:
        s = score(question, md, names)
        if out is None or s > out[2] + 1e-9:
            out = (lab, md, s)
    return out


def _blocks(md: str) -> List[str]:
    return [b for b in re.split(r"\n\s*\n", md or "") if b.strip()]


def dedupe(md: str, previous: Iterable[str], min_len: int = 90) -> str:
    """Tira parágrafos IDÊNTICOS a respostas anteriores da mesma conversa (mantém a resposta direta)."""
    seen = set()
    for p in previous:
        for b in _blocks(p):
            if len(b) >= min_len:
                seen.add(re.sub(r"\s+", " ", b.strip()))
    blocks = _blocks(md)
    if not blocks:
        return md
    keep, cut = [blocks[0]], 0
    for b in blocks[1:]:
        k = re.sub(r"\s+", " ", b.strip())
        if k in seen and not k.startswith("_Fonte"):
            cut += 1
            continue
        keep.append(b)
    if cut:
        keep.append(f"_({cut} bloco(s) iguais aos de uma resposta anterior desta conversa foram omitidos.)_")
    return "\n\n".join(keep)
