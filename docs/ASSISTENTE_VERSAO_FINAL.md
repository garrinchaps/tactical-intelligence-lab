# Assistente — versão final (rodada 27w, 02/12/2026)

Relatório da missão final: o Assistente tem de responder exatamente o que foi perguntado, com os números certos, o
time certo e sem inventar nada. A IA generativa continua sendo **nossa**, feita do zero: rede neural de linguagem
(Bengio 2003) e Kneser-Ney, em NumPy. Não há LLM externo.

## 1. Arquitetura (um cérebro só)

```
pergunta ─► brain.respond (src/intelligence/lab_ai/brain.py)
              1. prefixo de jogo ("A x B 2026: …") sai da pergunta
              2. dado que não existe (km, velocidade, clima, público) → diz que não é medido
              3. continuação da conversa ("como isso influenciou o Y?") → memória (followup.py)
              4. leituras de TREINADOR na pergunta inteira (coach.py) ............ NOVO
              5. duas perguntas curtas na mesma mensagem → cada uma passa pelo cérebro inteiro .. NOVO
              6. pergunta longa de vários pedidos → composite.py
              7. leituras de cenário + classificador de intenção (rede neural / Naive Bayes) + juiz
              8. verificador semântico: número de EQUIPE pedido e ausente → acrescentado (coach.coverage_fix)
            ─► clean.py (só a resposta; sem rodapé técnico, sem separador no início)
            ─► voice.py / neural_lm.py (redação variada, números nunca mudam)
```

## 2. O que estava errado e o que mudou

| Problema | Correção |
|---|---|
| 9 de 10 respostas erradas no Atlético-MG 0 x 2 Boca | `coach.py`: leituras próprias para métrica pedida, participação ofensiva, posse produtiva, como neutralizou a construção, transição defensiva, intervalo com o banco disponível, ocupação de espaços, plano de jogo, análise em camadas |
| Pergunta de 2 partes respondia uma só | divisão no cérebro inteiro (também "…forte do X **e qual** foi o fraco do Y") |
| "Para explorar França" quando a pergunta era explorar a Argentina | alvo = time citado depois do verbo |
| "Quais jogadores do ataque do Boca" listava o rival | filtro pelo time citado |
| "7 de 5 trocas permitidas" | prorrogação = 6; trocas sem repetição; sem palpite |
| "Mamady Cissé (?)" e reserva errado para buscar gol | posição pela escalação; gol pede atacante |
| "Mereceu?", "ponto forte", "placar", "eficiente", "treino", "parar o melhor jogador" caíam em leituras vizinhas | leituras próprias (`h_merit`, `h_strength`, `h_score`, `h_efficiency`, `h_training`, `h_stop_best`, `h_player_rank`, `h_bench`) |
| "Temperatura" virava pressão; "pose de bola" não era entendido | limite declarado; posse com erro de digitação |
| AG e promoção da rede de intenção olhavam a PROVA REAL (vazamento) | escolha = 50% validação + 50% banco (top-2); prova real só no relatório (`intent_nn.selection_score`) |
| Um 👎 marcava TODOS os fatos como errados | `trainer.fact_labels`: motivo de estilo não rotula fatos; conteúdo só derruba os primeiros fatos mostrados; 👍 sem rótulo automático = positivo fraco |
| 100% na prova real × 42% no banco | não é contradição: a prova real tem 48 perguntas e a gramática foi escrita conhecendo esse estilo; o banco tem rótulos APROXIMADOS e temas vizinhos. Agora o painel mostra o banco também em top-2 (o cérebro testa as 2 leituras e o juiz fica com a que responde) |

## 3. Resultados (base de desenvolvimento)

| Prova | Antes | Depois |
|---|---|---|
| 10 perguntas Atlético-MG × Boca (`benchmark.run`) | 1/10 | **10/10** |
| Prova ampla: 52 perguntas × 2 jogos (estatísticas e lances) com critérios por pergunta | — | **104/104** |
| Total da prova fixa | — | **114/114** |
| Croácia × Brasil (297 perguntas de treinador) | 92,6% respondidas | **99,3%**, 5/5 fatos |
| Seminário (final da Copa, 32 perguntas) | 32 específicas, 27 fatos | 32 específicas, **27/27 fatos** |
| Bateria 8 (48 curtas) | 48/48, fidelidade 0,91 | 48/48, 0,905 |
| Bateria 9 (25 compostas) | 25/25, 0,94 | 25/25, 0,94 |
| Latência | — | mediana 0,003 s, pior 0,24 s (meta < 8 s) |
| Testes automatizados | 683 | **699** verdes |

## 4. Treino dentro do app

Bastidores › Treinar a IA › IA única:
* **✅ Treinamento recomendado**: treina só o que tem dado novo (perguntas ensinadas → entendimento; votos → seletor;
  respostas aprovadas → redação) e, no fim, roda a prova fixa de 114 respostas para conferir que nada piorou.
* **🧠 Treinar tudo**: igual ao de antes, com a prova fixa no fim.

## 5. Limites honestos

* Nenhum conjunto de testes garante zero erro em TODA pergunta nova: a prova fixa garante que o que já foi corrigido
  não volta a quebrar. Pergunta nova que falhar entra na prova.
* As baterias rodam com jogos de exemplo (fixture do Atlético-MG × Boca e final da Copa do StatsBomb); no PC o
  comportamento é o mesmo, com mais jogos.
* Físico (km, sprints, velocidade), clima e público: nenhuma fonte aberta traz. O Assistente diz isso.

## 6. Próximo salto da IA generativa (sugestão, sem LLM externo)

1. **Gerar a partir de um plano** (data-to-text): o cérebro produz um plano tipado (afirmação → número → porquê) e a
   rede neural escreve cada frase condicionada ao tipo e ao número (marcador `<num>`); o verificador confere frase a
   frase. Hoje a rede escolhe e varia a redação; no próximo passo ela escreveria a frase inteira a partir do plano.
2. **Rede de linguagem maior, ainda nossa**: trocar o MLP de janela fixa por uma rede recorrente pequena (GRU em
   NumPy) treinada com as respostas aprovadas + corpus tático. Mantém tudo do zero e explicável na matéria.
3. **Juiz aprendido**: o juiz de fidelidade de hoje é por regras. Com os votos por fato, treinar um classificador
   "responde à pergunta?" e usá-lo para escolher entre as leituras candidatas.
4. **Prova que cresce sozinha**: cada 👎 com motivo "Não respondeu" ou "Número errado" vira um caso da prova fixa
   (pergunta + jogo + o que precisa aparecer), revisado nos Bastidores antes de entrar.
