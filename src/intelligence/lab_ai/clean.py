"""
Rodada 27v — apresentação das respostas do Assistente: só a resposta.

Tira o que é rodapé técnico ("Limite:", "Fonte:", aviso de blocos omitidos, "Leitura do cenário" colada antes de outra
resposta) e o rótulo da resposta direta. Pergunta de NÚMERO ("quem mais…", "quantos…") fica com a resposta e a lista
dos números; pergunta de ANÁLISE fica completa. Nenhum número é criado ou trocado aqui — só se remove texto.
"""

from __future__ import annotations

import re

from src.intelligence.lab_ai.reasoning import _fold

LEAD = re.compile(r"^\*\*(Resposta direta|Direto ao ponto|Em uma frase|O essencial|Em poucas palavras|Resumo|"
                  r"Resposta curta|Na lata)\s*:\*\*\s*", re.I)
NUMBER_Q = re.compile(r"^(quem|qual jogador|que jogador|quantos|quantas|qual (foi )?o (numero|total)|qual a posse|"
                      r"quanto)\b")
ANALYSIS_Q = re.compile(r"\b(por ?que|como|analis|explique|explica|leitura|influenci|plano|estrateg|melhorar|deveria|"
                        r"ajuste|diagnost|controlou|dominou|merec)\b")
READING = re.compile(r"^\*\*(Leitura|Leitura tática|Como interpretar|O que isso quer dizer|Interpretação)\s*:\*\*", re.I)


def is_number_question(question: str) -> bool:
    fq = _fold(question or "").strip(" ¿?")
    return bool(NUMBER_Q.search(fq)) and not ANALYSIS_Q.search(fq)


def clean(md: str, question: str = "") -> str:
    if not md:
        return md
    blocks = [b for b in re.split(r"\n\s*\n", md.strip()) if b.strip()]
    out = []
    for b in blocks:
        s = b.strip()
        if re.match(r"^_?(Limite|Fonte)\s*:", s) or re.match(r"^_\(\d+ bloco", s):
            continue
        s = "\n".join(ln for ln in s.splitlines() if not re.match(r"^\s*_?(Limite|Fonte)\s*:", ln.strip()))
        if not s.strip():
            continue
        out.append(s)
    while out and (out[0].strip() in ("---", "***") or (len(out) > 1 and out[0].startswith("**Leitura do cenário:**"))):
        out = out[1:]                                      # rodada 27w: nem separador nem cenário colado no começo
    out = [LEAD.sub("", s) if i and out[i - 1].strip() == "---" else s for i, s in enumerate(out)]
    if out:
        m = re.match(r"^(Sobre \*\*[^*]+\*\*:\s*)(.*)$", out[0], flags=re.S)
        if m:                                              # "Sobre **X**: **Resposta direta:** …"
            rest = LEAD.sub("", m.group(2).strip())
            out[0] = m.group(1) + (rest[:1].lower() + rest[1:] if rest[:2] != "**" else rest)
        out[0] = LEAD.sub("", out[0])
        if out[0][:1].islower():                       # a resposta começa com maiúscula
            out[0] = out[0][0].upper() + out[0][1:]
    if is_number_question(question):                       # número pedido → resposta + números, sem a leitura longa
        if "---" in out and not re.search(r"\?\s+\S", (question or "").strip()):
            out = out[:out.index("---")]                     # 1 pergunta de número = 1 bloco (sem o tema vizinho)
        keep, skip = [], False
        for s in out:
            if READING.match(s):
                skip = True
                continue
            if skip and s.startswith("- "):
                continue
            skip = False
            keep.append(s)
        out = keep or out
    return "\n\n".join(out)
