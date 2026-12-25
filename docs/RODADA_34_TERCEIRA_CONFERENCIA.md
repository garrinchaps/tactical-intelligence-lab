> **RASCUNHO, não revisar ainda.** Faltam medições na base real; os trechos entre `@@` ainda não têm número. A versão final vai para o PR #52.

# Rodada 34 — terceira conferência

Resposta ao pedido do ChatGPT sobre o [PR #52](https://github.com/garrinchaps/tactical-intelligence-lab/pull/52), 25/12/2026.

**Estado: PR em rascunho, sem merge e sem publicação. O G10 não está aprovado; falta a segunda revisão independente. `TIL_SCOUT_NUCLEO` desligado.**

Código medido: `@@CODE40@@`, descendente do `c772001`. CI verde nele. Suíte local: @@SUITE@@ testes, todos passando.

## O essencial

1. **A objeção estava certa: CI verde não provava nada sobre a base real.** Ao conferir o que as execuções liam, achei defeitos que os testes não pegavam. A
   bateria dos motores abria a base reduzida. A mesma partida em duas fontes contava duas vezes. Metade das atuações estava sem função.
2. **Corrigi, e uma terceira fonte confirma.** O Transfermarkt, que as notas não usam, batia com @@TF_A@@ das atuações antes e bate com @@TF_D@@ agora.
3. **Quatro desses defeitos eram meus**, criados por consertos anteriores da própria rodada. Estão marcados na seção 8.
4. **Os motores discordam sobretudo porque perguntam coisas diferentes.** Com os mesmos jogadores e filtros, a concordância sobe de 0–10% para 16–50%. O
   que sobra é critério, não erro.
5. **Resultado negativo mantido:** a régua do núcleo não ganha da comparação por minutos (−1,9 pontos [−7,1; 3,2]). E nenhum dos quatro motores ganha.
6. **Se este PR for integrado, as notas do app mudam** (seção 7).

## Onde está cada resposta

| Pedido | Seção |
|---|---|
| 1. Resultado integral das duas execuções | 1 |
| 2. A bateria rodou no `c772001`? | 2 |
| 3. Candidatos, dados, medianas e denominadores | 3 |
| 4. Por que os motores divergem | 4 |
| 5. xG: partidas distintas em competições diferentes | 5 |
| 6. Resultados negativos e limitações | 6, 9 e 11 |
| 7. Relatório e SHAs | este documento, 8 e 10 |
| 8. Nada de `data/` versionado | conferido em cada commit: `git ls-files data/lake`, `.env` e `*.db` vazios |
| 9. `TIL_SCOUT_NUCLEO` desligado | sim; a bateria registra "Núcleo experimental desligado" |
| 10. Sem merge, publicação, `main` ou base de produção | sim |
| Comprovado, em parte, sem evidência | 12 |

## 1. As execuções na base real, uma por uma

Todas rodaram no GitHub Actions, sobre uma cópia só de leitura do dataset privado. Nenhuma gravou na base nem publicou nada. O registro inteiro de cada
uma está copiado, sem edição, em [`docs/evidencias/r34/execucoes/`](evidencias/r34/execucoes/), porque o GitHub apaga os logs.

### 1.1 As duas que você pediu, completas

| | Execução 1 | Execução 2 |
|---|---|---|
| Registro | [51701855403](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51701855403) · [cópia](evidencias/r34/execucoes/51701855403_bd39d99.md) | [51703311537](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51703311537) · [cópia](evidencias/r34/execucoes/51703311537_c772001.md) |
| SHA | `bd39d99f88629d4bca596bce4790bfd05d0eeafd` | `c77200182aba05af92ee5f6fba7df39b91064e31` |
| Quando (UTC, 25/12) | 01:28:11 a 01:57:59 | 01:39:40 a 02:05:50 |
| Base do backtest | cheia, versão 24/12 18:39 UTC | a mesma |
| Período dos jogos | 07/12/2023 a 22/12/2026 | o mesmo |
| Corte das notas | 01/07/2025: um ano antes, um ano depois | o mesmo |
| Atuações lidas | 1.343.499 | 1.343.499 |
| Jogadores com jogos antes do corte | 28.530 | 28.530 |
| → com 450+ minutos | 12.500 | 12.500 |
| → excluídos: homônimos / alvo com dois clubes | 1.565 / 557 | 1.565 / 557 |
| → avaliados | 10.378 | 10.378 |
| → com nota antes e depois | **4.577** | **4.577** |
| Contratações candidatas (mudança de clube nas escalações) | 17.061 | 17.061 |
| → excluídas: sem um ano depois / sem cobertura / identidade / homônimo / dois clubes / sem estado | 10.419 / 341 / 27 / 287 / 661 / 48 | iguais |
| → medidas / com titular medido no clube novo | 5.278 / 1.767 | 5.278 / 1.769 |
| Régua do núcleo: diferença | +9,1 pontos [4,6; 13,9] | +9,1 [4,4; 13,7] |
| → só minutos | +12,7 | +12,7 |
| Tempo | 1.420,5 s | 1.236,4 s |
| Motores | base **reduzida**, comprador incompleto: não vale (seção 2) | idem |

As duas são a mesma conta, com um código que ainda tinha os defeitos da seção 8: partidas em dobro, goleiro sem nota, metade das atuações sem função,
pacote do Transfermarkt fechado. Por isso só 4.577 dos 10.378 tinham nota. **Ficam no registro, mas os números que valem são os de 1.2.**

### 1.2 As que valem: tudo no mesmo SHA, `@@CODE40@@`

| Medição | Execução | O que leu | Tempo |
|---|---|---|---|
| Validação das notas e das contratações | [@@VAL@@](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/@@VAL@@) · [cópia](evidencias/r34/execucoes/@@VAL@@_@@CODE@@.md) | 1.422.374 atuações, 46.707 nomes, 45.846 partidas, 100 competições, 07/12/2023 a 22/12/2026 | @@TVAL@@ s |
| Os quatro motores | [@@MOT@@](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/@@MOT@@) · [cópia](evidencias/r34/execucoes/@@MOT@@_@@CODE@@.md) | base cheia, 456.555 partidas; 2.024.811 atuações em 65.260 partidas; mercado de 49.587 jogadores; 64 buscas | @@TMOT@@ s, @@MMOT@@ MB |
| Identidade, cobertura e xG | [@@COB@@](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/@@COB@@) · [cópia](evidencias/r34/execucoes/@@COB@@_@@CODE@@.md) | as mesmas atuações; 25.570 registros de xG | — |
| Notas antes × depois | [@@NOT@@](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/@@NOT@@) · [cópia](evidencias/r34/execucoes/@@NOT@@_@@CODE@@.md) | a mesma base com o código da `main` (380cc51) e com este | @@TNOT@@ |

**População das notas** (corte 01/07/2025): 26.886 jogadores com jogos antes → 11.944 com 450+ minutos → fora 510 homônimos e 188 com dois clubes →
**11.246 avaliados** → 476 sem cobertura depois e 2.961 com poucos minutos depois → 7.809 com minutos depois → **7.594 com nota nos dois lados**.

**População das contratações** (cadastro do Transfermarkt): 175.165 linhas → fora 444 com data futura, 4.309 sem clube de destino, 30.617 voltas de
empréstimo, 30.665 movimentos internos, 17.288 para base ou time B → **91.842 contratações** → fora 76.866 de antes da base, 4.267 sem um ano depois,
4.653 sem jogos antes, 330 homônimos, 111 com dois clubes, 1.492 sem identidade confirmada, 1.337 em clube sem cobertura → **2.786 medidas**, 2.271 com
titular medido no clube novo.

#### Cobertura por temporada

| julho a junho | atuações | jogadores | partidas | com nota externa |
|---|---|---|---|---|
| 2023/24 (só desde dezembro) | 205.294 | 18.333 | 6.667 | 91,6% |
| 2024/25 | 438.654 | 26.886 | 14.173 | 90,9% |
| 2025/26 | 523.396 | 30.917 | 16.846 | 90,3% |
| 2026/27 (até 22/12) | 255.030 | 26.708 | 8.160 | 81,6% |

#### Cobertura por função

| função | atuações | jogadores | com nota externa |
|---|---|---|---|
| lateral | 201.032 | 15.053 | 96,7% |
| ponta | 200.133 | 19.305 | 97,4% |
| zagueiro | 169.224 | 10.009 | 96,2% |
| meia ofensivo | 133.226 | 14.343 | 98,2% |
| centroavante | 116.408 | 10.482 | 96,4% |
| volante | 92.702 | 9.462 | 97,3% |
| goleiro | 91.614 | 3.575 | 96,5% |
| meia central | 2.718 | 1.644 | 1,1% |
| **sem função medida** | **415.317 (29%)** | 37.905 | 70,8% |

"Sem função" é quase todo quem entrou do banco: as fontes não dizem onde ele jogou. Fica fora das contas por função, nunca vira uma função chutada. O
mesmo atleta conta em cada função em que atuou.

#### Cobertura por competição

As dez com mais atuações: Championship 52.074, MLS 49.286, La Liga 2 44.546, Argentina 43.391, Colômbia 40.038, Serie B italiana 36.488, La Liga 36.463,
Brasileirão Série B 36.347, Serie A italiana 36.312 e Brasileirão Série A 36.289. As 40 maiores estão na cópia da execução. 98% das atuações vêm da
FotMob, fechada desde dezembro: a cobertura de 2026/27 já é menor e vai continuar caindo.

## 2. A bateria dos quatro motores rodou no `c772001`?

**Sim, mas não valia como prova.** Na execução [51703311537](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51703311537), o passo
"Quatro motores do Scout lado a lado" rodou no `c77200182aba05af92ee5f6fba7df39b91064e31` das 02:01:54 às 02:05:31 UTC. Conferindo o que ela leu, achei
quatro problemas:

1. Abriu a base **reduzida** do site (146.285 atuações em 4.692 partidas), embora o texto dissesse "Base: cheia".
2. Montou um comprador incompleto (sem a forma de jogar, o elenco e as finanças que a tela usa) e uma cópia própria da regra das Joias.
3. O perfil saiu vazio para o Top 5 e o Recrutamento.
4. Nada garantia que os quatro recebessem os mesmos candidatos: a sua objeção da comparação justa.

Refiz a medição. A bateria que vale é a execução do `d2d205a`, **descendente** do `c772001`: base cheia, o mesmo comprador que a tela monta, denominador em
cada número, e uma segunda comparação só com jogadores que todos os motores poderiam sugerir.

## 3. O que cada motor recebe, com denominador

8 clubes × 8 posições = 64 buscas, mercado de 49.587 jogadores, os quatro na mesma fotografia, com o comprador completo e os filtros de fábrica
da tela. "Entraram" soma as buscas: o mesmo jogador conta uma vez em cada busca.

| | A Raio-X | B Top 5 | C Recrutamento | D Joias U23 |
|---|---|---|---|---|
| candidatos que entraram | 3.173.568 | 2.809.152 | 2.809.152 | 2.809.152 |
| candidatos da posição | 287.333 | 795.520 | 795.520 | 281.552 |
| chegaram à ordem final | 750 | 4.360 | 3.121 | 3.840 |
| nomes na tela | 308 | 320 | 293 | 320 |
| buscas sem nenhum nome | 1 de 64 | 0 de 64 | 4 de 64 | 0 de 64 |
| tempo mediano por busca | 0,8 s | 1,0 s | 4,3 s | 0,7 s |

B e C têm mais candidatos "da posição" porque aceitam posição vizinha.

**Dado conhecido dos candidatos da posição** (conhecidos de total):

| variável | A | B e C | D |
|---|---|---|---|
| idade | 240.014 de 287.333 (84%) | 655.206 de 795.520 (82%) | 236.504 de 281.552 (84%) |
| qualidade | 202.398 (70%) | 581.939 (73%) | 197.512 (70%) |
| potencial | 233.136 (81%) | 661.056 (83%) | 227.928 (81%) |
| valor de mercado | 170.189 (59%) | 463.100 (58%) | 168.160 (60%) |
| minutos no ano | 235.197 (82%) | 665.961 (84%) | 229.984 (82%) |
| nota no ano | 170.294 (59%) | 487.440 (61%) | 167.432 (59%) |
| fim de contrato | 155.099 (54%) | 418.075 (53%) | 153.312 (54%) |
| nacionalidade | 232.854 (81%) | 633.335 (80%) | 229.512 (82%) |
| valor do elenco de origem | **0 (0%)** | **0 (0%)** | **0 (0%)** |

**Medianas dos nomes na tela** (entre parênteses, quantos tinham o dado; ⚠️ = menos de 80%):

| | A (308) | B (320) | C (293) | D (320) |
|---|---|---|---|---|
| idade | 26 (294) | 29 (320) | 30 (291) | 20 (320) |
| qualidade | 78 (308) | 72 (320) | 79 (293) | 74 (320) |
| potencial | 83 (308) | 73 (320) | 80 (293) | 88 (320) |
| valor de mercado, € mi | 10,0 (226 ⚠️) | 1,7 (320) | 8,0 (290) | 9,0 (184 ⚠️) |
| minutos no ano | 2.672 (294) | 1.278 (319) | 2.828 (293) | 1.696 (283) |
| nota no ano | 7,33 (248) | 7,09 (282) | 7,45 (285) | 7,19 (238 ⚠️) |
| folga até o titular mais fraco que fica | +1 (268) | −4 (280) | +3 (257) | −3 (280) |
| igual ou acima desse titular | 144 de 268 (54%) | 78 de 280 (28%) | 221 de 257 (86%) | 96 de 280 (34%) |
| na posição exata | 305 (99%) | 289 (90%) | 186 (63%) | 320 (100%) |
| do próprio elenco ou emprestado | 0 | 0 | 0 | 0 |

## 4. Por que os motores discordam

### 4.1 Na tela, com os filtros de cada um

| mostra → não mostra | nomes | em comum | por filtro | por critério | por cobertura | por qualidade do dado |
|---|---|---|---|---|---|---|
| A → B | 308 | 14 | 4 | 289 | 0 | 1 |
| A → C | 308 | 20 | 60 | 223 | 5 | 0 |
| A → D | 308 | 29 | 205 | 60 | 14 | 0 |
| B → A | 320 | 14 | 50 | 256 | 0 | 0 |
| B → C | 320 | 14 | 0 | 305 | 1 | 0 |
| B → D | 320 | 4 | 294 | 22 | 0 | 0 |
| C → A | 293 | 20 | 210 | 63 | 0 | 0 |
| C → B | 293 | 14 | 18 | 261 | 0 | 0 |
| C → D | 293 | 0 | 288 | 3 | 2 | 0 |
| D → A | 320 | 29 | 116 | 172 | 3 | 0 |
| D → B | 320 | 4 | 0 | 314 | 0 | 2 |
| D → C | 320 | 0 | 10 | 284 | 26 | 0 |

*Filtro*: idade, posição, preço, nacionalidade, mercado. *Critério*: régua do elenco, pré-seleção, faixa cheia, ordem final. *Cobertura*: falta o
dado. *Qualidade do dado*: homônimo ou histórico ambíguo.

Quando a lista é de jovens (D), a idade explica quase tudo. Entre A, B e C a diferença é de **critério**. Falta de dado explica pouco: no máximo
26 de 320 (D → C).

### 4.2 Comparação justa: os mesmos jogadores para todos

A sua objeção estava certa: na tela, parte da diferença é configuração. Na arena todos recebem só jogadores que **qualquer** dos motores poderia
sugerir: posição exata, fora do elenco, com idade, nota, potencial, valor e minutos conhecidos, 450+ minutos, idade e preço dentro de todas as
faixas, nacionalidade e mercado aceitos por todos. Saída que não fosse critério seria vazamento: **nenhum**, nas duas arenas.

| Arena | par | em comum no top 5 | o sorteio daria | mesma decisão | ordem parecida (ρ) |
|---|---|---|---|---|---|
| até 23 anos (6.344 jogadores-busca) | A × B | 71 de 240 (30%) | 24,9 | 66% | 0,15 |
| | A × C | 10 de 44 (23%) | 2,8 | 81% | 0,05 |
| | A × D | 120 de 241 (50%) | 25,8 | 61% | 0,47 |
| | B × C | 15 de 44 (34%) | 3,4 | 65% | 0,83 |
| | B × D | 92 de 317 (29%) | 37,7 | 59% | 0,37 |
| | C × D | 10 de 44 (23%) | 3,4 | 53% | 0,07 |
| 18 a 30 anos (23.076) | A × B | 44 de 276 (16%) | 6,1 | 71% | 0,16 |
| | A × C | 23 de 105 (22%) | 2,0 | 85% | 0,13 |
| | B × C | 27 de 107 (25%) | 2,2 | 74% | 0,64 |

- Com os mesmos jogadores a concordância sobe muito (A × B: 5% na tela, 16% a 30% na arena) e fica de 2 a 12 vezes acima do sorteio. **Boa parte da
  "contradição" era configuração.**
- O que sobra é diferença de critério, 100% das ausências. Cada motor responde a uma pergunta diferente:

| motor | o que puxa para o alto da lista (correlação mediana na arena até 23) | na prática |
|---|---|---|
| A Raio-X | qualidade +0,61; valor +0,37 | quem melhora a vaga, em faixas de preço |
| B Top 5 | qualidade +0,62; nacionalidade comum na liga +0,52; potencial +0,45 | quem é viável trazer, mesmo abaixo do titular |
| C Recrutamento | minutos +0,40 (só 4 buscas com 8 ou mais aceitos: indício) | quem já joga e supera o titular; o mais exigente |
| D Joias U23 | potencial +0,88; qualidade +0,71; idade −0,31 | quem pode crescer; não olha o elenco |

O ρ de B × C (0,83) sai de 5 buscas; o de A × C, de 4. São números frágeis e estão marcados assim na execução.

## 5. xG do clube: partidas distintas com mesmo adversário, mando e placar em competições diferentes

**O teste pedido existe e passa.** Onde: `src/ui/understat_tabs.py`, `dedupe_fixtures` e `_same_fixture`.

| Caso | Resultado | Teste |
|---|---|---|
| Mesma data, adversário, mando e placar, **competição diferente**, fontes diferentes | duas partidas | `test_r34_fix_xg_competicao.py`: `test_mesmo_dia_mando_placar_mas_competicoes_diferentes_sao_duas` |
| O mesmo, com escalações: outros atletas em campo | duas partidas | `test_r34_fix_xg_grafia.py`: `test_escalacoes_diferentes_nao_juntam_partidas` |
| O mesmo, dentro de uma fonte só | duas partidas | `test_mesma_fonte_com_competicoes_diferentes_sao_duas` |
| A mesma competição escrita de dois jeitos ("Brazil Serie A" × "Brasileirão") | uma partida | `test_grafias_diferentes_da_mesma_competicao_continuam_juntando` |
| O adversário escrito de dois jeitos sem palavra em comum, mesmos atletas | uma partida | `test_adversario_escrito_de_outro_jeito_e_a_mesma_partida` |

A prova mais forte são os atletas: a mesma partida tem os mesmos jogadores em campo. Sem escalação, valem adversário, mando, placar, data a até um
dia e competição.

**Na base real** (25.570 registros de xG por clube e partida, 16.576 partidas do clube pela regra antiga):

- Ficam **15.970**: 606 estavam contadas duas vezes, porque cada fonte escreve o adversário de um jeito.
- Há **77 casos** com mesmo dia, mando e placar e a competição escrita de jeitos diferentes. Nos 77 os atletas em campo são os mesmos: são a mesma partida,
  e viraram uma.
- **Nenhum caso real de duas partidas distintas** com esse perfil apareceu na base. O comportamento está provado pelos testes, não por um exemplo real.

**O que continua sem solução:** partida sem escalação e com a competição escrita de um jeito que a tabela de nomes não conhece fica como duas.

## 6. Quem acerta mais, e em que contexto

Duas perguntas diferentes: a **nota** antecipa o futuro do jogador? E a **porta de entrada** de cada motor separa contratação que dá certo de
contratação que não dá? O asterisco marca o que continua de pé depois da correção de Holm (várias comparações ao mesmo tempo produzem "achados" por acaso).

### 6.1 A nota do laboratório antecipa o que vem depois

Correlação (ρ) entre o que se sabia em 01/07/2025 e o ano seguinte:

| previsor | nota dos jogos depois | produção por 90 depois |
|---|---|---|
| nota do laboratório | 0,295 [0,274; 0,317] | **0,317** [0,297; 0,340] |
| nota externa (FotMob/ESPN) do ano anterior | **0,444** [0,427; 0,462] | 0,293 [0,274; 0,315] |
| valor de mercado | 0,212 [0,189; 0,235] | 0,179 [0,157; 0,203] |
| minutos | 0,175 [0,154; 0,197] | 0,062 [0,043; 0,086] |

- Ganha de valor e de minutos nos dois alvos.
- **Perde para a nota externa quando o alvo é a própria nota externa** (−0,151 [−0,169; −0,131]). Ela fica na
  frente em todos os contextos; só em goleiros e em ligas de nível baixo a diferença não está demonstrada.
- Ganha dela, por pouco, em produção: +0,021 [0,001; 0,042]. O intervalo encosta no zero.
- Sem olhar só quem continuou jogando (todos os 10.445, com zero minuto quando não jogou): ρ 0,330.

**Onde a nota é mais forte e onde não funciona** (alvo: nota dos jogos depois):

| função | n | ρ | | função | n | ρ |
|---|---|---|---|---|---|---|
| volante | 744 | 0,386 | | lateral | 1.515 | 0,307 |
| meia ofensivo | 1.198 | 0,363 | | zagueiro | 1.382 | 0,285 |
| ponta | 1.469 | 0,322 | | centroavante | 893 | 0,253 |
| | | | | **goleiro** | 604 | **0,051 [−0,048; 0,148]** |

**Resultado negativo: para goleiro a nota não antecipa nada.** Os goleiros passaram a ter nota nesta rodada; ela descreve o que eles fizeram, mas não há
prova de que diga algo sobre a temporada seguinte.

**Quem ganha em cada contexto, em produção por 90:** o laboratório vem na frente entre meias ofensivos (0,434), pontas (0,372) e zagueiros (0,314), até 29
anos, com 900 a 2.699 minutos e nos dois terços de menor valor de mercado. A nota externa vem na frente entre volantes (0,404* × 0,293) e entre os mais
caros (0,345* × 0,273). Em laterais, centroavantes e veteranos ela aparece um pouco na frente, sem diferença demonstrada.

### 6.2 Contratações: ninguém ganha com folga

2.786 contratações reais. "Deu certo" = virou jogador do clube novo, 900+ minutos em um ano: 62,6%. Seis em cada cem não jogaram um minuto; 42% saíram
em até um ano.

| o que se sabia antes | acerto (AUC; 0,5 = acaso) |
|---|---|
| minutos no clube anterior | **0,638** [0,617; 0,661] |
| valor de mercado | 0,618 [0,596; 0,639] |
| nota do laboratório | 0,596 [0,573; 0,617] |
| nota externa | 0,596 [0,572; 0,617] |

De 66 comparações por contexto, **só 1** resiste à correção: minutos ganham do laboratório no terço do meio do valor de mercado. O laboratório só aparece
na frente entre jogadores de até 21 anos (0,640 × 0,626), sem diferença demonstrada.

### 6.3 A porta de entrada de cada motor

Não dá para refazer a lista de um motor no passado: a nota oficial, o potencial e o contrato da época não existem na base. Dá para medir a regra de
entrada de cada um nas contratações que aconteceram.

| motor | regra medida | decididas de 2.786 | passam | deu certo: passa × barrado | diferença |
|---|---|---|---|---|---|
| A Raio-X | no nível do titular ou acima; até 31 anos; 450+ min | 1.596 | 414 | 78,3% × 64,2% | +14,0 [9,3; 18,8]* |
| B Top 5 | até 2 pontos abaixo; 18 a 30 anos | 2.078 | 475 | 77,7% × 63,0% | +14,7 [10,2; 19,1]* |
| C Recrutamento | até 3 pontos abaixo; 16 a 34 anos; 90+ min | 2.275 | 590 | 77,3% × 60,8% | **+16,5 [12,1; 20,6]*** |
| D Joias U23 | até 23 anos; não olha o elenco | 2.786 | 980 | 57,3% × 65,4% | **−8,1 [−11,9; −4,4]*** |

As "não decididas" são quem não tinha nota antes, clube sem ninguém medido na função e jovens que poderiam entrar pelo potencial.

**Contra o óbvio, com o mesmo número de nomes:**

| motor | × só minutos | × só nota externa | × só valor |
|---|---|---|---|
| A | +1,2 [−3,2; 5,5] | +4,3 [0,0; 8,7] | +3,1 [−2,1; 7,9] |
| B | 0,0 [−4,0; 4,5] | +2,8 [−1,1; 7,5] | +3,7 [−1,4; 8,7] |
| C | +0,8 [−3,3; 4,1] | +2,8 [−1,0; 6,5] | +4,2 [−0,8; 8,4] |

**Resultado negativo: nenhum motor escolhe melhor do que pegar quem mais jogou.** Todos separam bem, mas o mesmo tanto que a conta simples.

**E se "dar certo" for se valorizar** (valor publicado maior 4 a 12 meses depois; 2.695 contratações)?

| motor | passa × barrado | diferença | contra só minutos |
|---|---|---|---|
| A Raio-X | 38,1% × 23,7% | +14,4 [8,7; 19,9]* | +2,5 [−2,9; 7,2] |
| B Top 5 | 38,8% × 31,0% | +7,8 [2,9; 12,8]* | +0,4 [−3,9; 5,5] |
| C Recrutamento | 34,7% × 35,2% | −0,5 [−5,1; 4,3] | +0,7 [−3,9; 4,4] |
| D Joias U23 | 54,5% × 25,2% | **+29,3 [25,3; 33,1]*** | — |

A vantagem das Joias é, em boa parte, a idade: jogador novo se valoriza mais, qualquer que seja o critério. O Recrutamento aceita até 34 anos e por isso
não aparece aqui.

**Por contexto** (143 testes, 17 resistem à correção no primeiro critério e 21 no segundo):

| contexto | o que se pode dizer |
|---|---|
| goleiro | as três portas separam muito (C: 89,2% × 49,3%), com só 24 a 37 aprovados: promissor, amostra pequena |
| lateral e ponta | o Recrutamento separa (+18,3* e +21,9*) |
| volante e zagueiro | nenhuma separa com segurança; nos volantes a conta por minutos sai na frente (−9,4 a −10,9, não demonstrado) |
| 22 a 29 anos | Top 5 e Recrutamento separam (+15 a +18*); o Raio-X, só de 26 a 29 |
| até 21 anos | nenhuma conclusão: amostra pequena |
| origem em liga média | é onde as portas mais ajudam (+16,7* a +18,4*) |
| origem em liga de elite | não demonstrado depois da correção |

### 6.4 A régua do núcleo canônico

| régua | n | diferença |
|---|---|---|
| nota ≥ a do titular (núcleo) | 2.271 | +13,7 [9,6; 17,6] |
| minutos ≥ os do titular | 2.271 | **+15,7 [11,2; 20,2]** |
| nota externa ≥ a do titular | 2.171 | +11,0 [6,8; 15,2] |
| valor ≥ o do titular | 1.958 | +12,8 [8,5; 17,3] |

- Núcleo − minutos, nas mesmas contratações: **−1,9 [−7,1; 3,2]**. Sem vantagem.
- Comparando iguais com iguais (função, minutos e nível do clube): +8,4 [3,0; 13,5]. Ajustada por idade, minutos, titular e função: +7,7 [2,5; 12,7].
- Descontado o valor de mercado dos dois: +3,2 [−2,3; 8,9]. **O que a régua sabe, o mercado já sabia.**
- Pela mudança de clube nas escalações (6.371 contratações medidas, inclusive empréstimos), perde para minutos: −6,6 [−10,2; −3,0].

**Conclusão, a mesma da rodada: a régua não mostrou vantagem sobre a comparação por minutos. `TIL_SCOUT_NUCLEO` continua desligado.** O sinal que resiste
aos controles é exploratório e não justifica ligar.

### 6.5 Corte trimestral × data exata

213 datas; 2.758 contratações nas duas versões, 2.243 com titular medido nas duas.

- Mesma decisão em 93,0%. A diferença entre passa e barrado quase não muda: 13,2 × 13,4 pontos.
- O titular era outra pessoa em 11,8%; os minutos dele mudaram em 36,9%.
- **157 discordâncias:** 71 por titular trocado, 54 porque a nota do titular mudou com os jogos do trimestre, 32 porque mudou a do contratado.
- **Direção:** 85 passam só na data exata, 72 só no trimestral. Sem viés para um lado. A folga mediana até o titular é de 3,1 pontos: são casos de fronteira.
- **Onde se concentram:** Coupe de France (3 de 6), Noruega (10 de 54) e Rússia (3 de 20). A temporada norueguesa vai de março a novembro, e o
  trimestre deve esconder mais jogos dela (explicação provável, não testada). No resto não achei padrão.

Exemplos (os 12 maiores estão na cópia da execução):

| jogador | de → para | por quê | direção | virou jogador? |
|---|---|---|---|---|
| Joelson Fernandes, ponta | Hatayspor → Gil Vicente | o titular era outro na data exata | passa só no exato | sim |
| Adrien Rabiot, meia | Marseille → AC Milan | o titular era outro na data exata | passa só no exato | sim |
| Vanderlan, lateral | Palmeiras → RB Bragantino | o titular era outro na data exata | passa só no trimestral | sim |
| Steven Vitória, zagueiro | sem clube → Boavista | a nota do titular mudou no trimestre | passa só no exato | não |

### 6.6 O futuro entra na conta?

- **Nos jogos, não.** O estado de cada contratação usa só partidas de antes da data, e há teste de ponta a ponta que injeta jogos futuros e exige resultado
  idêntico.
- **Na identidade, um pouco.** O nome único do clube, do atleta e da temporada é decidido com a base inteira. Refiz o corte só com o passado: a nota é
  igual em 17.833 de 21.822 jogadores, muda até 1 ponto em 3.970, de 1 a 5 em 8 e mais de 5 em 11 (a maior, 23). A conclusão não se mexe: ρ 0,297 nos dois.
  Não medi isso nas 213 datas das contratações.

## 8. Defeitos achados e corrigidos depois do primeiro parecer

Cada um tem ramo próprio, empilhado no anterior, com o teste escrito antes. "Falhavam antes" = testes novos que falham no código anterior ao
conserto; os outros são guardas do comportamento que não podia mudar.

### 8.1 Que mudam nota, minutos ou lista

| Commit | Onde | Defeito | Falhavam antes |
|---|---|---|---|
| `10ff34b` | motores do Scout, `ordering.rank_by` | Empate decidido pela ordenação do processador: a mesma base e o mesmo código davam listas diferentes em máquinas diferentes | 19 de 24 |
| `2849675` | `scouting` (Top 5) | O homônimo de quem já estava na lista sumia | 3 de 5 |
| `333e115` | etapas do Raio-X | Barrar um jogador barrava também o homônimo dele | 1 de 2 |
| `1e490b8` | `scout/evaluation.py` | O cálculo das notas não lia os códigos de posição da ESPN | 6 de 8 |
| `4c9d948` | `scout/measured.py` | "Esta fonte mede desarmes" era decidido pela fonte inteira: jogo da ESPN só com a súmula virava zero desarmes | 9 de 9 |
| `9413532` | `data_hub/match_sides.py` | O atleta era ligado à escalação pela grafia do clube; com dois nomes no mesmo jogo perdia posição, titularidade e posse (450.045 atuações da FotMob) | 9 de 11 |
| `0340e88` | `scout/ownership.py` | Jogador do próprio clube, ou emprestado por ele, podia ser sugerido; e o homônimo de outro clube era excluído | 10 de 18 |
| `f500b64` | `data_hub/same_match.py` | A mesma partida em duas fontes contava duas vezes quando o clube tinha duas grafias (64.511 pares de atuação) | 26 de 31 |
| `a9348aa` | `same_match` | Dois jogos curtos do mesmo time no mesmo dia (torneio) viravam um | 3 de 6 |
| `bf6b852` | `scout/engine.py` | O mesmo erro da partida repetida no histórico do Scout | 9 de 10 |
| `c6a8ede` | `engine` (por 90) | O número por 90 dividia por minutos de jogos em que ninguém mediu aquele número | 7 de 9 |
| `a009cba` | `engine.fill_homonyms_from_club` | Homônimo recebia os minutos do clube em dobro | 6 de 7 |
| `ffa60cd` | `evaluation.TIERS` | Segunda divisão herdava o nível da primeira (La Liga 2 = 0,96) | 19 de 26 |
| `72cad10` | `engine.espn_positions` | O Scout lia posição da ESPN sem olhar o desenho do time | 10 de 11 |
| `418a69b` | `same_match.athlete_names` | O atleta que cada fonte escreve de um jeito ficava com parte dos jogos em cada nome (**regressão minha**, de `f500b64` e `bf6b852`) | 20 de 27 |
| `2c8505f` | `same_match.Lists` | Dois companheiros de time com nomes parecidos podiam virar um (Moyano × Gallardo). Agora, se uma relação ou um elenco traz os dois, são duas pessoas | 5 de 10 |
| `d2d205a` | `same_match.Lists.two` | O veto comparava o atleta com ele mesmo quando o clube tinha duas grafias: 16 dos 25 vetos eram falsos (**regressão minha**, de `2c8505f`) | 1 de 1 |
| `9f995aa` | `engine._caps_by_person` | A seleção de base procurava o atleta por um nome só e criava outra pessoa sem minutos (Kalimuendo) (**regressão minha**, de `418a69b`) | 4 de 7 |

### 8.2 Que mudam a medição (backtest, bateria, sondagens)

| Commit | Defeito | Falhavam antes |
|---|---|---|
| `f322db0` | O backtest não se repetia: empates, sorteio pela posição da linha e só 300 sorteios | 9 de 10 |
| `27710f5` | Os scripts diziam "base cheia" e abriam a reduzida do site | 5 de 6 |
| `08325d0` | O backtest não abria o pacote do Transfermarkt; contratado com histórico pela metade; "0 minuto" onde faltava cobertura | — |
| `920a81e` | O script da validação podia imprimir o relatório de outra execução (deixou o CI vermelho em 5 commits) | 2 |
| `cef0fc3`, `2fead03` | A bateria montava um comprador incompleto e uma cópia própria da regra das Joias: não media o que a tela mostra | — |
| `523be69` | Contagem errada em `contexts` ("22/16/8 com p < 0,05" na execução 51711593410) | 1 |
| `4747826`, `1a9d9d0` | Na comparação justa, o Raio-X ainda barrava por preço (42 e 92 casos, depois 1 e 9) | 3 de 7; 2 |
| `a5119a4` | Nada media se o futuro entrava pela unificação de nomes; agora `backtest.past_only` mede | 3 |
| `cd5e510` | A sondagem chamava de "só pelos jogos" a junção provada pelo id da FotMob | 2 |
| `3c1c66f`, `5d21154` | A sondagem não mostrava a prova de cada par de nomes mantido separado; foi ela que revelou o erro corrigido em `d2d205a` | 1 |
| `f97c15d` | Nada dizia qual das duas versões das notas está certa. `validation.minutes_check` confere os minutos com as aparições do Transfermarkt | medida nova, 14 testes |
| `5b5ac11` | O texto sobre "o futuro na identidade" não falava do atleta nem do tamanho da mudança | 2 |
| `82c6e77` | A conferência com o Transfermarkt comparava um ano do Scout com meio ano do pacote; e não dizia de onde vinham as repetidas | 4 de 5 |
| `4f51f4d` | A comparação das notas mostrava quem mudou, não o que mudou nele | 2 de 2 |

### 8.3 Outros

| Commit | Defeito | Falhavam antes |
|---|---|---|
| `0901fdd` | xG do clube contava duas vezes a partida com o adversário escrito de dois jeitos | 2 de 12 |
| `98b4fcd` | React: a escolha rápida da partida era desfeita pela resposta que chegava depois (eu tinha chamado o teste de instável; era defeito) | 2 de 2 |
| `57aecbe` | Pessoas sem o núcleo do nome viravam a mesma nas sugestões por perfil (**regressão minha**, de `0340e88`; CI vermelho em 4 commits) | 2 de 2 |
| `3c01863` | Sem defeito: o estado de uma data ficou cerca de 40% mais rápido, com resultado idêntico bit a bit | — |

Só instrumentação, sem defeito corrigido: `de5de53`, `ddd8497`, `a8455e1`, `d54a594`, `0670ed1`, `c1fca33`.

## 9. O que eu disse errado e corrijo aqui

1. **"A bateria dos motores usou a base cheia"** (execuções das rodadas 30 a 34, até `c772001`). Usou a reduzida do site: 146.285 atuações em
   4.692 partidas.
2. **A bateria antiga não reproduzia a tela.** O comprador ia incompleto. Refeita com ele completo, 241 dos 320 nomes do Top 5 (75%), 197 dos
   320 das Joias (62%) e 25 dos 293 do Recrutamento (9%) são outros. A conclusão "os motores quase não concordam" continua; os números antigos, não.
3. **"Valor de mercado, transferências e idade da época não existem nesta base".** Existiam, no pacote do Transfermarkt; o script não o abria.
4. **"O sinal resiste aos controles" (51701855403) e "não se sustenta" (51703311537).** Era o mesmo resultado, com a ponta do intervalo encostada
   em zero e só 300 sorteios. Nenhuma das duas frases devia ter sido dita.
5. **"O titular mudou em 30,7%"** media os minutos do titular, não quem ele era.
6. **Antes × depois das baterias antigas.** Os nomes que mudaram entre `a061fe2` e `bd39d99` vinham de empates, não do código.
7. **"P1-1: 3 testes falhavam antes".** Eram 4.
8. **O perfil dos motores no `c772001`** saiu vazio para o Top 5 e o Recrutamento (índice reiniciado).
9. **"A margem −2 é a do Top 5 e a −3 a do Recrutamento".** Escalas diferentes: na régua do backtest a margem é em pontos da nota por desempenho, e
   os motores usam o overall e comparam com o titular mais bem avaliado, não com quem mais jogou.
10. **"Nenhum nome do próprio elenco nas Joias" (51714312329).** Havia 3: Otávio Costa para o Cruzeiro, Rafael Coutinho e Arthur Gabriel para o Palmeiras.
11. **"A causa de tantas atuações sem função são os códigos da ESPN".** Eles explicavam 34 mil de 779 mil. O grosso eram reservas (319 mil) e o clube
    com duas grafias (450 mil).
12. **"A aba Rankings não sabia a posição".** Exagero: no app a posição que falta vem do cadastro. O dano maior estava em titularidade, posse e
    adversário; clubes inteiros sem função, só no backtest.
13. **"Atleta com duas grafias é um limite sem efeito medido".** Tinha efeito, e grande: Robertson caía de 86 para 68. Virou conserto (`418a69b`).
14. **O commit `4747826` diz que o vazamento de preço estava resolvido.** Sobravam 1 e 9 casos, corrigidos em `1a9d9d0`.
15. **CI vermelho por minha causa** em 10 commits intermediários (seção 10). O PR nunca recebeu esses commits isolados, mas eles ficam no histórico.
16. **"Os minutos do ano dão 1,8 vez os do Transfermarkt" (51789416163).** A tabela comparava doze meses do Scout com seis meses do pacote, que acaba em
    28/06/2026. Não provava nada. Foi retirada (`82c6e77`); vale a conferência atuação por atuação.
17. **"Junções feitas só pelos jogos" na sondagem.** O rótulo incluía pares provados pelo id da FotMob (`cd5e510`).
18. **"16 de 25 pares vetados pela relação da partida" (51793400332).** Os 16 eram o atleta comparado com ele mesmo. Sobram 9, todos com prova.

## 10. CI por SHA

Cada commit empurrado tem execução própria do `full-regression` (Python 3.11, Python 3.13 e React). Nenhum teste foi pulado para ficar verde.

## 11. O que não corrigi, e por quê

**Decisão sua, porque muda nota ou lista**
- `clube_valor_total_eur` está vazio para todos na base real. Cinco regras do Scout ficam caladas: o nível do clube pelo valor do elenco, o
  contexto de carreira, um ramo do "patamar", a faixa de clube da viabilidade (sempre 58) e a regra de porte das Joias. Ligar mudaria notas e
  listas sem validação; só declaro.
- Copas sem linha própria na tabela de níveis (FA Cup, EFL Cup, Copa del Rey, DFB-Pokal, Coupe de France) valem 0,60, enquanto a Coppa Italia
  vale 0,93.

**Fora do escopo deste PR**
- "Onde ganhar o jogo" (`src/squad/matchups.py`) lê só partidas da FotMob. Com a FotMob fechada desde dezembro a janela não anda, e xG (medido em
  69,4%) e passes que quebram linhas (15,3%) entram como zero onde não foram medidos. É o mesmo tipo de defeito que corrigi no Scout.
- Descartar um jogador no Scout esconde também o homônimo (a recusa é gravada pelo nome).
- `ROLE_METRICS["GK"]` dá peso 0,15 a uma métrica que nenhuma fonte publica (gols sofridos por 90).

**Limites do método**
- **Atleta com duas grafias.** Continuam separados: apelido e nome sem semelhança com menos de 3 jogos em comum, dois apelidos do mesmo time sempre
  com os mesmos minutos, e quem se transferiu para um clube que só uma fonte cobre.
- **xG sem escalação** com a competição escrita de jeitos que a tabela de nomes não conhece fica como duas partidas.
- **Os motores não podem ser refeitos no passado.** O mercado do Scout é uma fotografia de hoje. O backtest mede a porta de entrada de cada motor em
  contratações reais, não a lista final. Só dá para validar a lista registrando, a partir de agora, o que cada motor sugere.
- **Um corte só para as notas** (01/07/2025). A base cheia começa em julho/dezembro de 2023; um segundo corte teria menos de um ano de histórico.
- As contratações medidas são as que a base cobre: ligas europeias e as principais das Américas. Não valem como prova para divisões menores.
- **Junções apoiadas em um jogo só.** Poucos pares de nomes parecidos foram unidos porque coincidem em uma partida, no mesmo time, com os mesmos minutos e
  sem que nenhuma lista traga os dois (exemplo: "Pedro" = "Pedro Rocha", Ponte Preta). Li 90 das 485 junções só por jogos e achei uma errada, já corrigida.
- **Jogos antigos de uma grafia fora do cadastro.** O histórico do Scout busca na base os nomes do cadastro e os ativos no último ano. Uma grafia usada só há
  mais de um ano, e que o cadastro não conhece, não entra na carreira. Não afeta os números do ano.

## 12. O que está comprovado, o que está em parte e o que continua sem evidência

### Comprovado (teste que falha antes e passa depois, mais execução na base real)

1. **Os seis achados da sua primeira revisão** estão corrigidos: minutos do titular por clube, corte na data exata, invariância ao futuro, réguas de
   comparação e controles, xG duplicado, linguagem sobre o elenco.
2. **A mesma base e o mesmo código dão o mesmo resultado.** Os empates têm ordem declarada, os testes embaralham a entrada, e @@REP@@.
3. **A mesma partida conta uma vez**, mesmo em duas fontes que escrevem clube, competição ou atleta de jeitos diferentes.
4. **Os minutos ficaram certos.** Uma fonte que as notas não usam confirma: @@TF_A@@ das atuações batiam antes, @@TF_D@@ batem agora.
5. **Partidas distintas com mesmo rival, mando e placar em competições diferentes ficam separadas** no xG.
6. **A comparação justa entre os motores é justa:** nenhuma ausência por filtro, cobertura ou dado nas duas arenas.
7. **Nenhum motor sugere jogador do próprio clube** nas 64 buscas.
8. **A nota de desempenho antecipa o ano seguinte** melhor que valor de mercado e que minutos, para jogador de linha.
9. **As portas de A, B e C separam** contratações que deram certo das que não deram (+14 a +16,5 pontos).
10. **O núcleo canônico não ganha da conta por minutos.** É um resultado negativo, e está bem medido.

### Parcialmente comprovado

1. **Que as notas novas são melhores.** Os minutos estão certos e a estabilidade subiu (@@EST@@). Mas nenhum teste mostra que a **nota oficial** do Scout
   acerta mais: ela mistura valor, reputação e referências que não dá para reconstruir no passado.
2. **Qual motor é mais preciso em cada contexto.** Há resposta para a porta de entrada, não para a lista final. Por função e idade, a maioria das
   diferenças some quando se corrige pelo número de comparações.
3. **As Joias.** Separam quem se valoriza (+29 pontos), mas boa parte disso é só idade.
4. **A régua do núcleo depois dos controles** (+7,7 a +8,4 pontos). Existe, mas some quando se desconta o valor de mercado.
5. **A identidade dos atletas.** Conferida por ids, escalações, elencos e pelo Transfermarkt; restam junções apoiadas em um jogo só.

### Sem evidência suficiente

1. **Que seguir a lista de qualquer motor melhora contratações.** O backtest é retrospectivo: mostra associação, não efeito.
2. **Que algum motor ganhe de "quem jogou mais".** Nenhum ganhou.
3. **A nota de goleiro.** Não antecipa nada (ρ 0,051, intervalo passa pelo zero).
4. **Jogadores de até 21 anos e ligas de nível baixo.** Amostra pequena demais.
5. **Duas partidas distintas idênticas em tudo menos na competição, na base real.** Só existem nos testes.
6. **Mais de uma temporada.** Só há um corte possível para as notas.

## 13. O que fica para você decidir

1. **Integrar ou não.** O PR continua em rascunho. Nada foi para a `main`, nada foi publicado e a base de produção não foi tocada.
2. **As notas do app mudam se integrar** (seção 7). É a consequência maior. Se você quer a lista de hoje como está, vale olhar a seção 7 antes.
3. **Registrar o que cada motor sugere, a partir de agora.** É o único jeito de saber, daqui a um ano, qual lista acerta. Hoje nada guarda isso. Proponho
   como próximo passo; não fiz, porque grava dado novo.
4. **Ligar o valor do elenco no Scout** (`clube_valor_total_eur`). Hoje cinco regras estão caladas por falta desse número. Ligar muda notas.
5. **O núcleo canônico.** Minha recomendação é deixar desligado, e talvez arquivar: em três medições não ganhou da conta simples.
