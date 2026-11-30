"""
Rodada 27m — REDATOR do laboratório: a mesma resposta em várias redações, escolhida pelo nosso modelo de linguagem.

A resposta chega pronta (números já conferidos pelo guard). O redator:
  1. gera variações de SUPERFÍCIE (cabeçalhos, conectores, expressões de analista) a partir de um banco de paráfrases;
  2. o modelo de linguagem (lm.py) dá a nota de naturalidade de cada variação;
  3. sorteia entre as melhores com temperatura e penaliza o que já apareceu nas últimas respostas (variedade);
  4. confere que nenhum número, nome ou fato mudou (mesmos dígitos, mesma ordem) — se mudar, devolve o original.
"""

from __future__ import annotations

import math
import random
import re
from collections import deque
from typing import Dict, List, Optional, Tuple

# cada grupo: expressões intercambiáveis (a 1ª é a original do redator; todas dizem a mesma coisa)
SLOTS: List[Tuple[str, ...]] = [
    ("**Resposta direta:**", "**Direto ao ponto:**", "**Em uma frase:**", "**O essencial:**"),
    ("**Os números:**", "**O que os dados mostram:**", "**Números do jogo:**", "**Os dados:**"),
    ("**Leitura:**", "**Leitura tática:**", "**Como interpretar:**", "**O que isso quer dizer:**"),
    ("Pela teoria do desenho,", "Pela estrutura dos dois desenhos,", "Olhando os desenhos de saída,"),
    ("Ou seja,", "Na prática,", "Em outras palavras,"),
    ("Em resumo,", "Resumindo,", "No fim das contas,"),
    ("Além disso,", "Também", "Somado a isso,"),
    ("Por outro lado,", "Em compensação,", "Do outro lado,"),
    ("tende a", "costuma"),
    ("indica", "sugere", "aponta para"),
    ("Vale destacar que", "Um ponto importante:", "Repare que"),
    ("*Como explorar:*", "*Caminho para explorar:*", "*Como tirar proveito:*"),
    ("*Como se proteger:*", "*Como corrigir:*", "*Antídoto:*"),
]
_RECENT: deque = deque(maxlen=12)            # variações usadas nas últimas respostas (para não repetir)


def _digits(s: str) -> List[str]:
    return re.findall(r"\d+(?:[.,]\d+)?", s)


def _variants(text: str, slot: Tuple[str, ...]) -> List[str]:
    if slot[0] not in text:
        return []
    return [text.replace(slot[0], alt, 1) for alt in slot[1:]]


def realize(markdown: str, seed: Optional[int] = None, temperature: float = 0.6, k_slots: int = 4,
            model=None) -> Dict[str, object]:
    """Escolhe a redação. Devolve {'texto', 'trocas', 'nota_original', 'nota_escolhida'}."""
    text = str(markdown or "")
    if len(text) < 40:
        return {"texto": text, "trocas": [], "nota_original": None, "nota_escolhida": None}
    try:
        from src.intelligence.lab_ai import neural_lm as NLM

        m = model or NLM.best_scorer()          # rodada 27p: a rede neural quando ela ganhou do Kneser-Ney na validação
    except Exception:
        return {"texto": text, "trocas": [], "nota_original": None, "nota_escolhida": None}
    rng = random.Random(seed)
    present = [s for s in SLOTS if s[0] in text]
    rng.shuffle(present)
    out, trocas = text, []
    base_score = m.score_text(re.sub(r"[*_#>`|]", " ", text))
    for slot in present[:k_slots]:
        cands = [out] + _variants(out, slot)
        scored = []
        for c in cands:
            sc = m.score_text(re.sub(r"[*_#>`|]", " ", c))
            alt = next((a for a in slot if a in c), slot[0])
            if alt in _RECENT:
                sc -= 0.15                          # variedade: o que acabou de aparecer perde um pouco
            scored.append((sc, c, alt))
        mx = max(s for s, _, _ in scored)
        w = [math.exp((s - mx) / max(temperature, 1e-3)) for s, _, _ in scored]
        r, acc = rng.random() * sum(w), 0.0
        for (s, c, alt), wi in zip(scored, w):
            acc += wi
            if acc >= r:
                if c != out:
                    trocas.append((slot[0], alt))
                    _RECENT.append(alt)
                out = c
                break
    if _digits(out) != _digits(text):            # nunca muda número
        return {"texto": text, "trocas": [], "nota_original": base_score, "nota_escolhida": base_score}
    return {"texto": out, "trocas": trocas, "nota_original": round(base_score, 3),
            "nota_escolhida": round(m.score_text(re.sub(r"[*_#>`|]", " ", out)), 3)}
