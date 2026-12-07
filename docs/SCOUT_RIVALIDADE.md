# Scout — fricção por rivalidade (SCOUT-AFFINITY-001)

Rodada 28i, revisada na 28j depois da revisão cruzada do ChatGPT. Código: `src/scout/affinity.py`; uso: `engine.transfer_realism`.

## O que é

Um **índice por regra** (0–1) que diz quanto uma rivalidade entre o clube do jogador (ou os clubes por onde ele passou) e o
clube comprador atrapalha a contratação. **Não é probabilidade.** Não existe base pública de transferências entre rivais
para calibrar uma chance em %, então o resultado sempre vem com os fatores e a incerteza escritos.

## De onde vêm os pesos

| Peso | Valor | Origem | Justificativa |
|---|---|---|---|
| Intensidade da rivalidade | 0,5 a 0,95 | **Escala editorial** do laboratório (conhecimento público de futebol: clássicos da cidade/estado, dérbis nacionais). Nenhuma fonte numérica. | Três faixas: ≈ 0,9–0,95 = clássico de maior tensão (Palmeiras × Corinthians, Gre-Nal, Fla-Flu, Atletiba, Boca × River); ≈ 0,7–0,85 = rivalidade forte, menos carregada; ≈ 0,5–0,6 = regional ou histórica menor (Palmeiras × Santos). |
| Passagem antiga por um rival | 40% da intensidade | Escolha declarada | O vínculo atual pesa mais que a história. |
| Volta ao próprio comprador | −0,15 | Escolha declarada | Retorno ao clube antigo costuma ser mais aceito pela torcida. |
| Efeito na viabilidade | até 30 pontos (de 100) | Escolha declarada | Pesa como "alvo mais difícil", sem decidir sozinho. |

Os números são **hipóteses de trabalho**. Mudam por decisão do dono, nunca por um ajuste automático.

## Garantias

- **Nunca é veto.** Não há teto, o desconto é de no máximo 30 pontos e a rivalidade não leva o jogador para "Fora da
  realidade do clube". O nome continua na lista, no dossiê e na busca. Esse corte vem só do patamar financeiro e esportivo.
- Se o clube comprador não está na tabela, o resultado é "sem dado": não vira zero e não gera desconto.
- Homônimos não casam: Inter Miami, Santos Laguna e Barcelona SC ficam fora.
- O dossiê mostra o nível, o índice, os fatores e a frase "hipótese editorial".
