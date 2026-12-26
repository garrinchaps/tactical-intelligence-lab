# Rodada 34 — terceira conferência

Resposta ao pedido do ChatGPT sobre o [PR #52](https://github.com/garrinchaps/tactical-intelligence-lab/pull/52), 25/12/2026.

**Estado: PR em rascunho, sem merge e sem publicação. O G10 não está aprovado; falta a segunda revisão independente. `TIL_SCOUT_NUCLEO` desligado.**

Código medido: `72be1acad80ddb3feef5dec140c0f2d120c606b2`, descendente do `c772001`. CI verde nele. Suíte local: 2.330 testes, todos passando.

## O essencial

1. **A objeção estava certa: CI verde não provava nada sobre a base real.** Ao conferir o que as execuções liam, achei defeitos que os testes não pegavam. A
   bateria dos motores abria a base reduzida. A mesma partida em duas fontes contava duas vezes. Metade das atuações estava sem função.
2. **Corrigi, e uma terceira fonte confirma.** O Transfermarkt, que as notas não usam, batia com 85,8% das atuações antes e bate com 99,1% agora.
3. **Dez desses defeitos eram meus**, criados por consertos anteriores da própria rodada. Estão marcados na seção 8 como "regressão minha".
4. **Os motores discordam sobretudo porque perguntam coisas diferentes.** Com os mesmos jogadores e filtros, a concordância sobe de 0–14% para 19–53%. O
   que sobra é critério, não erro.
5. **Resultado negativo mantido:** a régua do núcleo não ganha da comparação por minutos (−1,8 pontos [−7,1; 3,6]). E nenhum dos quatro motores ganha.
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

### 1.2 As que valem: tudo no mesmo SHA, `72be1acad80ddb3feef5dec140c0f2d120c606b2`

| Medição | Execução | O que leu | Tempo |
|---|---|---|---|
| Validação das notas e das contratações | [51841776185](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841776185) · [cópia](evidencias/r34/execucoes/51841776185_72be1ac.md) | 1.422.374 atuações, 46.639 nomes, 45.846 partidas, 100 competições, 07/12/2023 a 22/12/2026 | 1.074,2 s |
| Os quatro motores | [51841799434](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841799434) · [cópia](evidencias/r34/execucoes/51841799434_72be1ac.md) | base cheia, 456.555 partidas; 2.024.811 atuações em 65.260 partidas; mercado de 49.587 jogadores; 64 buscas | 1.249 s, 5.702 MB |
| Identidade, cobertura e xG | [51841821027](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841821027) · [cópia](evidencias/r34/execucoes/51841821027_72be1ac.md) | as mesmas atuações; 25.570 registros de xG | — |
| Notas antes × depois | [51841752954](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841752954) · [cópia](evidencias/r34/execucoes/51841752954_72be1ac.md) | a mesma base com o código da `main` (380cc51) e com este | ≈ 21 min |

**População das notas** (corte 01/07/2025): 26.881 jogadores com jogos antes → 11.944 com 450+ minutos → fora 510 homônimos e 188 com dois clubes →
**11.246 avaliados** → 475 sem cobertura depois e 2.955 com poucos minutos depois → 7.816 com minutos depois → **7.600 com nota nos dois lados**.

**População das contratações** (cadastro do Transfermarkt): 175.165 linhas → fora 444 com data futura, 4.309 sem clube de destino, 30.617 voltas de
empréstimo, 30.667 movimentos internos, 17.285 para base ou time B → **91.843 contratações** → fora 76.866 de antes da base, 4.267 sem um ano depois,
4.624 sem jogos antes, 330 homônimos, 111 com dois clubes, 1.468 sem identidade confirmada, 1.344 em clube sem cobertura → **2.833 medidas**, 2.306 com
titular medido no clube novo.

#### Cobertura por temporada

| julho a junho | atuações | jogadores | partidas | com nota externa |
|---|---|---|---|---|
| 2023/24 (só desde dezembro) | 205.294 | 18.332 | 6.667 | 91,6% |
| 2024/25 | 438.654 | 26.881 | 14.173 | 90,9% |
| 2025/26 | 523.396 | 30.908 | 16.846 | 90,3% |
| 2026/27 (até 22/12) | 255.030 | 26.704 | 8.160 | 81,6% |

#### Cobertura por função

| função | atuações | jogadores | com nota externa |
|---|---|---|---|
| lateral | 201.032 | 15.035 | 96,7% |
| ponta | 200.133 | 19.292 | 97,4% |
| zagueiro | 169.224 | 9.998 | 96,2% |
| meia ofensivo | 133.226 | 14.337 | 98,2% |
| centroavante | 116.408 | 10.474 | 96,4% |
| volante | 92.702 | 9.456 | 97,3% |
| goleiro | 91.614 | 3.566 | 96,5% |
| meia central | 2.718 | 1.644 | 1,1% |
| **sem função medida** | **415.317 (29%)** | 37.856 | 70,8% |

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

Refiz a medição. A bateria que vale é a [51841799434](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841799434), no SHA `72be1acad80ddb3feef5dec140c0f2d120c606b2`, **descendente** do `c772001`: base cheia, o mesmo comprador que a tela monta, denominador em
cada número, e uma segunda comparação só com jogadores que todos os motores poderiam sugerir.

## 3. O que cada motor recebe, com denominador

8 clubes × 8 posições = 64 buscas, mercado de 49.587 linhas (49.582 pessoas), os quatro na mesma fotografia, com o comprador completo e os filtros de fábrica
da tela. A fotografia é a que veio na base, montada com o código da `main`; o efeito das notas novas nas listas está na seção 7.5. "Entraram" soma as buscas: o mesmo jogador
conta uma vez em cada busca.

| | A Raio-X | B Top 5 | C Recrutamento | D Joias U23 |
|---|---|---|---|---|
| candidatos que entraram | 3.173.568 | 2.809.152 | 2.809.152 | 2.809.152 |
| candidatos da posição | 287.333 | 795.520 | 795.520 | 281.552 |
| chegaram à ordem final | 760 | 4.247 | 2.872 | 3.840 |
| nomes na tela | 302 | 320 | 293 | 320 |
| buscas sem nenhum nome | 1 de 64 | 0 de 64 | 4 de 64 | 0 de 64 |
| tempo mediano por busca | 1,2 s | 0,8 s | 3,6 s | 0,6 s |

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
| fim de contrato | 103.378 (36%) | 274.415 (34%) | 102.192 (36%) |
| nacionalidade | 232.854 (81%) | 633.335 (80%) | 229.512 (82%) |
| valor do elenco de origem | **0 (0%)** | **0 (0%)** | **0 (0%)** |

O fim de contrato conhecido **caiu** de 54% para 36% nesta rodada, e está certo assim: a diferença eram contratos do clube antigo ou já vencidos, lidos como se valessem (`43a3656`).

**Medianas dos nomes na tela** (entre parênteses, quantos tinham o dado; ⚠️ = menos de 80%):

| | A (302) | B (320) | C (293) | D (320) |
|---|---|---|---|---|
| idade | 24 (292) | 29 (320) | 31 (279) | 20 (320) |
| qualidade | 77 (302) | 75 (320) | 79 (293) | 74 (320) |
| potencial | 83 (302) | 75 (320) | 79 (293) | 88 (320) |
| valor de mercado, € mi | 10,0 (203 ⚠️) | 2,5 (317) | 8,0 (268) | 9,0 (184 ⚠️) |
| minutos no ano | 2.593 (283) | 1.296 (318) | 2.904 (293) | 1.696 (283) |
| nota no ano | 7,32 (227 ⚠️) | 7,08 (262) | 7,45 (286) | 7,19 (238 ⚠️) |
| folga até o titular mais fraco que fica | 0 (272) | −2 (290) | +3 (267) | −3 (290) |
| igual ou acima desse titular | 148 de 272 (54%) | 106 de 290 (37%) | 229 de 267 (86%) | 99 de 290 (34%) |
| na posição exata | 298 (99%) | 265 (83%) | 198 (68%) | 320 (100%) |
| do próprio elenco ou emprestado | 0 | 0 | 0 | 0 |

## 4. Por que os motores discordam

### 4.1 Na tela, com os filtros de cada um

| mostra → não mostra | nomes | em comum | por filtro | por critério | por cobertura | por qualidade do dado |
|---|---|---|---|---|---|---|
| A → B | 302 | 23 | 4 | 274 | 0 | 1 |
| A → C | 302 | 14 | 48 | 228 | 12 | 0 |
| A → D | 302 | 43 | 182 | 67 | 10 | 0 |
| B → A | 320 | 23 | 78 | 219 | 0 | 0 |
| B → C | 320 | 14 | 0 | 305 | 1 | 0 |
| B → D | 320 | 7 | 293 | 20 | 0 | 0 |
| C → A | 293 | 14 | 201 | 78 | 0 | 0 |
| C → B | 293 | 14 | 19 | 260 | 0 | 0 |
| C → D | 293 | 0 | 277 | 4 | 12 | 0 |
| D → A | 320 | 43 | 117 | 160 | 0 | 0 |
| D → B | 320 | 7 | 2 | 309 | 0 | 2 |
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
| até 23 anos (6.344 jogadores-busca) | A × B | 74 de 227 (33%) | 19,9 | 74% | 0,14 |
| | A × C | 10 de 42 (24%) | 2,5 | 79% | 0,01 |
| | A × D | 125 de 234 (53%) | 24,6 | 60% | 0,55 |
| | B × C | 17 de 44 (39%) | 3,2 | 77% | 0,77 |
| | B × D | 111 de 299 (37%) | 30,4 | 62% | 0,42 |
| | C × D | 10 de 44 (23%) | 3,4 | 53% | 0,08 |
| 18 a 30 anos (22.985) | A × B | 55 de 271 (20%) | 6,1 | 76% | 0,13 |
| | A × C | 19 de 98 (19%) | 1,9 | 84% | 0,07 |
| | B × C | 26 de 102 (25%) | 2,1 | 81% | 0,60 |

- Com os mesmos jogadores a concordância sobe (A × B: 8% na tela, 20% a 33% na arena) e fica de 3 a 12 vezes acima do sorteio. **Boa parte da
  "contradição" era configuração.**
- O que sobra é diferença de critério, 100% das ausências. Cada motor responde a uma pergunta diferente:

| motor | o que puxa para o alto da lista (correlação mediana na arena até 23) | na prática |
|---|---|---|
| A Raio-X | qualidade +0,68; valor +0,45 | quem melhora a vaga, em faixas de preço |
| B Top 5 | nacionalidade comum na liga +0,60; qualidade +0,52; potencial +0,39 | quem é viável trazer, mesmo abaixo do titular |
| C Recrutamento | minutos +0,40 (só 4 buscas com 8 ou mais aceitos: indício) | quem já joga e supera o titular; o mais exigente |
| D Joias U23 | potencial +0,88; qualidade +0,71; idade −0,31 | quem pode crescer; não olha o elenco |

O ρ de B × C (0,77) sai de 5 buscas; o de A × C, de 4. São números frágeis e estão marcados assim na execução.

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

**Na base real** (25.570 registros de xG por clube e partida, 16.570 partidas do clube pela regra antiga):

- Ficam **15.970**: 600 estavam contadas duas vezes, porque cada fonte escreve o adversário de um jeito.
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
| nota do laboratório | 0,295 [0,277; 0,317] | **0,317** [0,294; 0,337] |
| nota externa (FotMob/ESPN) do ano anterior | **0,444** [0,423; 0,464] | 0,293 [0,273; 0,311] |
| valor de mercado | 0,211 [0,190; 0,233] | 0,178 [0,155; 0,203] |
| minutos | 0,175 [0,153; 0,194] | 0,062 [0,040; 0,083] |

- Ganha de valor e de minutos nos dois alvos.
- **Perde para a nota externa quando o alvo é a própria nota externa** (−0,151 [−0,170; −0,131]). Ela fica na
  frente em todos os contextos; só em goleiros e em ligas de nível baixo a diferença não está demonstrada.
- Em produção fica à frente dela por +0,021, mas **sem diferença demonstrada** [−0,001; 0,043]. Na medição anterior (`82c6e77`) o intervalo ia de 0,001 a 0,042 e eu escrevia
  "ganha por pouco": bastou acertar o nome de alguns atletas para o zero entrar. Era um resultado no limite, e não vale como vitória.
- Sem olhar só quem continuou jogando (todos os 10.445, com zero minuto quando não jogou): ρ 0,329.

**Onde a nota é mais forte e onde não funciona** (alvo: nota dos jogos depois):

| função | n | ρ | | função | n | ρ |
|---|---|---|---|---|---|---|
| volante | 744 | 0,386 | | lateral | 1.520 | 0,305 |
| meia ofensivo | 1.198 | 0,364 | | zagueiro | 1.382 | 0,285 |
| ponta | 1.470 | 0,323 | | centroavante | 892 | 0,255 |
| | | | | **goleiro** | 606 | **0,057 [−0,041; 0,145]** |

**Resultado negativo: para goleiro não há prova de que a nota antecipe a temporada seguinte.** Os goleiros passaram a ter nota nesta rodada; ela descreve o que
eles fizeram. Na produção por 90 o sinal é fraco e encosta no zero (0,101 [0,005; 0,190], 507 goleiros).

**Quem ganha em cada contexto, em produção por 90:** o laboratório ganha da nota externa, com diferença demonstrada, entre pontas (0,373 × 0,291*), em quem jogou de
900 a 1.799 minutos (0,329 × 0,221*), em quem vem de liga média (0,339 × 0,286*) e no terço de menor valor de mercado (0,303 × 0,192*). A nota externa ganha entre os mais
caros (0,345* × 0,275). Entre meias ofensivos e zagueiros o laboratório aparece na frente; entre volantes (0,404 × 0,293), laterais, centroavantes e veteranos, a nota externa.
Nesses a diferença não está demonstrada.

### 6.2 Contratações: ninguém ganha com folga

2.833 contratações reais. "Deu certo" = virou jogador do clube novo, 900+ minutos em um ano: 62,7%. Seis em cada cem não jogaram um minuto; 42% saíram
em até um ano.

| o que se sabia antes | acerto (AUC; 0,5 = acaso) |
|---|---|
| minutos no clube anterior | **0,640** [0,618; 0,661] |
| valor de mercado | 0,619 [0,598; 0,640] |
| nota do laboratório | 0,595 [0,572; 0,617] |
| nota externa | 0,596 [0,574; 0,617] |

De 66 comparações por contexto, **só 2** resistem à correção, e nas duas os minutos ganham do laboratório: no terço do meio do valor de mercado e em quem vem de liga
forte. O laboratório só aparece na frente entre jogadores de até 21 anos (0,637 × 0,631 da nota externa), sem diferença demonstrada.

### 6.3 A porta de entrada de cada motor

Não dá para refazer a lista de um motor no passado: a nota oficial, o potencial e o contrato da época não existem na base. Dá para medir a regra de
entrada de cada um nas contratações que aconteceram.

| motor | regra medida | decididas de 2.833 | passam | deu certo: passa × barrado | diferença |
|---|---|---|---|---|---|
| A Raio-X | no nível do titular ou acima; até 31 anos; 450+ min | 1.619 | 426 | 78,6% × 64,2% | +14,4 [9,7; 19,1]* |
| B Top 5 | até 2 pontos abaixo; 18 a 30 anos | 2.109 | 486 | 78,2% × 63,1% | +15,1 [10,4; 19,4]* |
| C Recrutamento | até 3 pontos abaixo; 16 a 34 anos; 90+ min | 2.310 | 603 | 77,6% × 60,9% | **+16,7 [12,5; 20,7]*** |
| D Joias U23 | até 23 anos; não olha o elenco | 2.833 | 1.003 | 57,6% × 65,5% | **−7,9 [−11,7; −4,1]*** |

As "não decididas" são quem não tinha nota antes, clube sem ninguém medido na função e jovens que poderiam entrar pelo potencial.

**Contra o óbvio, com o mesmo número de nomes:**

| motor | × só minutos | × só nota externa | × só valor |
|---|---|---|---|
| A | +1,9 [−2,6; 5,8] | +4,7 [0,2; 8,7] | +3,3 [−1,4; 8,0] |
| B | +0,4 [−3,6; 4,5] | +3,4 [−0,6; 7,6] | +4,1 [−0,9; 9,0] |
| C | +0,8 [−3,3; 4,1] | +3,2 [−0,8; 7,0] | +4,5 [−0,2; 8,5] |

**Resultado negativo: nenhum motor escolhe melhor do que pegar quem mais jogou.** A, B e C separam bem, mas o mesmo tanto que a conta simples. A única
ponta de intervalo acima do zero (A contra a nota externa, +0,2) não resiste à correção.

**E se "dar certo" for se valorizar** (valor publicado maior 4 a 12 meses depois; 2.741 contratações)?

| motor | passa × barrado | diferença | contra só minutos |
|---|---|---|---|
| A Raio-X | 38,2% × 24,0% | +14,2 [8,9; 19,8]* | +2,9 [−2,4; 7,3] |
| B Top 5 | 38,9% × 31,1% | +7,9 [2,6; 12,9]* | +0,6 [−3,6; 5,6] |
| C Recrutamento | 35,1% × 35,3% | −0,1 [−4,9; 4,3] | +1,0 [−3,4; 4,5] |
| D Joias U23 | 54,6% × 25,3% | **+29,3 [25,3; 33,5]*** | — |

A vantagem das Joias é, em boa parte, a idade: jogador novo se valoriza mais, qualquer que seja o critério. O Recrutamento aceita até 34 anos e por isso
não aparece aqui.

**Por contexto** (144 testes, 18 resistem à correção no primeiro critério e 21 no segundo):

| contexto | o que se pode dizer |
|---|---|
| goleiro | as três portas separam muito (C: 87,2% dos aprovados deram certo; +39,1*), com só 25 a 39 aprovados: promissor, amostra pequena |
| lateral e ponta | o Recrutamento separa nos dois (+18,8* e +21,9*); o Top 5, nos laterais (+18,4*) |
| volante e zagueiro | nenhuma separa com segurança; nos volantes a conta por minutos sai na frente (−9,4 a −10,9, não demonstrado) |
| 22 a 29 anos | Top 5 e Recrutamento separam (+15 a +18*); o Raio-X, só de 26 a 29 |
| até 21 anos | nenhuma conclusão: amostra pequena |
| origem em liga média | é onde as portas mais ajudam (+17,1* a +18,5*); em liga forte, só o Recrutamento (+15,1*) |
| origem em liga de elite | não demonstrado depois da correção |

### 6.4 A régua do núcleo canônico

| régua | n | diferença |
|---|---|---|
| nota ≥ a do titular (núcleo) | 2.306 | +13,9 [9,9; 17,9] |
| minutos ≥ os do titular | 2.306 | **+15,7 [11,1; 20,2]** |
| nota externa ≥ a do titular | 2.207 | +10,9 [6,9; 15,1] |
| valor ≥ o do titular | 2.002 | +12,8 [8,6; 17,1] |

- Núcleo − minutos, nas mesmas contratações: **−1,8 [−7,1; 3,6]**. Sem vantagem.
- Comparando iguais com iguais (função, minutos e nível do clube): +8,4 [3,2; 13,3]. Ajustada por idade, minutos, titular e função: +7,8 [2,8; 12,7].
- Descontado o valor de mercado dos dois: +3,5 [−2,1; 9,2]. **O que a régua sabe, o mercado já sabia.**
- Pela mudança de clube nas escalações (6.387 contratações medidas, inclusive empréstimos), perde para minutos: −6,7 [−10,3; −3,2].

**Conclusão, a mesma da rodada: a régua não mostrou vantagem sobre a comparação por minutos. `TIL_SCOUT_NUCLEO` continua desligado.** O sinal que resiste
aos controles é exploratório e não justifica ligar.

### 6.5 Corte trimestral × data exata

213 datas; 2.805 contratações nas duas versões, 2.277 com titular medido nas duas.

- Mesma decisão em 93,1%. A diferença entre passa e barrado quase não muda: 13,5 × 13,6 pontos.
- O titular era outra pessoa em 11,7%; os minutos dele mudaram em 36,8%.
- **158 discordâncias:** 71 por titular trocado, 55 porque a nota do titular mudou com os jogos do trimestre, 32 porque mudou a do contratado.
- **Direção:** 85 passam só na data exata, 73 só no trimestral. Sem viés para um lado. A folga mediana até o titular é de 3,1 pontos: são casos de fronteira.
- **Onde se concentram:** Coupe de France (3 de 6), Noruega (10 de 57) e Rússia (3 de 20). A temporada norueguesa vai de março a novembro, e o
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
  igual em 17.834 de 21.828 jogadores, muda até 1 ponto em 3.975, de 1 a 5 em 8 e mais de 5 em 11 (a maior, 23). A conclusão não se mexe: ρ 0,297 nos dois.
  Não medi isso nas 213 datas das contratações.

## 7. As notas do app mudam se este ramo entrar

As correções mexem na entrada das notas, não na fórmula. Mas o app reescolhe os pesos a cada montagem, e eles mudaram (seção E.1 da auditoria forense). Mesmo assim o resultado na tela muda. Medi o app da `main` contra o deste ramo, montando Rankings e
mercado do Scout do zero, na mesma base (execução 51841752954).

### 7.1 Os minutos ficaram certos?

Conferência com uma terceira fonte, que nenhuma das duas versões usa para contar minutos: 126.002 aparições de 6.579 atletas em 4.397 jogos do Transfermarkt.

| | antes | depois |
|---|---|---|
| uma vez, com os mesmos minutos (± 5) | 108.082 (85,8%) | 124.844 (**99,1%**) |
| contada mais de uma vez | 17.136 (13,6%) | 939 (0,7%) |
| não achada no nome dele | 744 (0,6%) | 172 (0,1%) |
| uma vez, com outros minutos | 40 | 47 |

Denominador: 126.002 nos dois lados. Ficaram de fora 103 atletas com homônimo no pacote e 79 cujo nome só uma das versões conhece (21 só a antiga, 58 só a nova). A conferência alcança as ligas
que o Transfermarkt cobre; nas outras não há terceira fonte.

Linhas repetidas da mesma pessoa no mercado do Scout: 1.888 antes, 24 depois. Das 939 atuações que ainda aparecem duas vezes, nenhuma é contagem dobrada: 806 são de um homônimo de outro clube e 133 de clube que o nome não deixou reconhecer.

### 7.2 Rankings

| | antes | depois |
|---|---|---|
| partidas | 27.448 | 18.530 |
| linhas (atleta × competição × clube) | 89.820 | 76.278 |
| linhas com a nota geral entre ligas | 13.605 | 14.919 |
| goleiros com nota | **0** | 1.113 |
| estabilidade entre metades da temporada (ρ) | 0,483 (n = 17.339) | 0,511 (n = 17.744) |

- As 8.918 partidas a menos são a mesma partida vista em duas fontes. Nenhuma foi apagada da base.
- A nota ficou mais estável nas sete funções que têm número dos dois lados. É sinal de menos ruído, não prova de que acerta mais.
- Goleiro continua fraco: estabilidade 0,166. A nota dele existe agora, mas quase não se repete.
- "Meia central" sumiu dos Rankings (162 → 0): com a posição lida certo, viraram volante ou meia ofensivo.
- Cinco segundas divisões tinham o nível da primeira. O nível usado caiu: La Liga 2 0,72 → 0,686; México Expansión 0,667 → 0,587; Turquia 1. Lig 0,662 → 0,626;
  Bélgica Challenger 0,636 → 0,575; Sérvia 0,647 → 0,601.

### 7.3 Mercado do Scout

| | |
|---|---|
| linhas repetidas da mesma pessoa | 1.888 → 24 |
| nota: mediana da mudança | 0, com 80% entre −2 e +2 (32.717 pares) |
| nota: mudou 3 pontos ou mais | 5.637 de 32.717 (17%) |
| nota: mudou 5 pontos ou mais | 1.981 de 32.717 (6%) |
| ganhou nota / perdeu | 1.019 / 82 |
| ordem dos jogadores | ρ 0,933 |
| continuam no topo | 10 dos 11 primeiros · 39 dos 50 · 88 dos 100 · 416 dos 500 |

**A lista dos melhores do mundo muda.** Mbappé segue em 1º, de 93 para 92. Vinicius Junior e Haaland ficam em 91; Kane e Yamal vão de 91 para 90. Szoboszlai, Julián Alvarez e Wirtz sobem de 88 para 90.
Raphinha e Olise caem de 90 para 89; Rúben Dias e Dani Olmo, de 88 para 85. **Três saltos pedem o seu olho:** Matheus Cunha 82 → 88, João Pedro 83 → 88 e Antony 80 → 88. O dono tinha aprovado a lista
antiga e pedido Szoboszlai mais baixo: ele precisa ver isso antes de integrar.

### 7.4 O que mudou em quem mais mudou

Entre os que mudaram 5 pontos ou mais (991 descem, 990 sobem), o que mais pesou foi o nível do clube e da liga (72% e 68%), o desempenho na função (59% e 60%) e os minutos (32% e 56%). Um atleta pode contar em mais de um. Em 78 que descem e 32 que sobem, **nada dele mudou**: foi a régua.

### 7.5 Efeito nas listas

Mesma busca, mesmo código, só as notas trocadas, 64 buscas por motor:

| motor | nomes antes | em comum |
|---|---|---|
| A Raio-X | 302 | 138 (46%) |
| B Top 5 | 320 | 182 (57%) |
| C Recrutamento | 293 | 96 (33%) |
| D Joias U23 | 320 | 226 (71%) |

As listas de cinco nomes são sensíveis: 1 ou 2 pontos trocam quem passa no corte. **Não há prova de que a lista nova indique melhor.** Há prova de que os minutos e a
identidade por trás dela estão mais certos.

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
| `3dda5bd` | `engine.senior_caps` | Jogo de seleção principal contava duas vezes (Copa do Mundo, Liga das Nações e eliminatórias estão na ESPN e na FotMob) e levantava o piso do potencial do convocado de até 23 anos. Na mesma função: atletas de mesmo nome em seleções diferentes eram somados, a Eurocopa não contava e a Copa do Mundo Feminina podia contar | 6 de 11 |
| `225b5d1` | `data_lake/ids.py`, `letters` | A limpeza de nomes trocava ı, ł, ø, đ, ð, ß, æ, œ, þ e ə por espaço ("Yılmaz" virava "y lmaz", "Ødegaard" virava "degaard"): o mesmo atleta ou clube não casava entre as fontes. Çınar perdia 1.104 minutos | 29 de 40 |
| `84bec98` | `engine._for_the_club` | Quem joga num clube sem liga na base recebia a liga da competição que mais jogou, mesmo pelo clube de onde saiu | 7 de 12 |
| `4b58097` | `evaluation.known_level` | Quem tem homônimo no mercado ficava sem o nível da competição, e o vazio virava 0,45 mesmo com a liga conhecida (54,5 na Série B, 72,5 na Premier League) | 4 de 7 |
| `5202af3` | `engine.match_market_to_history` | Uma grafia secundária dos jogos valia tanto quanto o nome: os 845 minutos de Ivan Lima (Piast) iam para outro "Lima", de 1983; e Jhon Alex Palacios (Orenburg) ficava sem os 2.296 dele (**regressão minha**, de `418a69b`). No mesmo ponto: nascimento que só a ESPN publica separava o nome exato do mesmo clube, e ela repete a data entre homônimos | 9 de 11 |
| `91a42d9` | `snapshot.attach_club_metadata` | Quem mudou de clube recebia a liga, o país e o valor do elenco do clube do cadastro (Ádám Nagy no Ferencváros com a "Serie A" do Bologna) | 3 de 6 |
| `214772c` | `data_lake/ids.py`, `letters` | Nome publicado com código de página ("&#304;smail" = "İsmail") virava outro nome | 5 de 5 |
| `665d4be` | `engine._weak_names` | Quem mudou de clube e tem duas grafias virava duas linhas (Nypan) (**regressão minha**, de `5202af3`) | 5 de 13 |
| `43a3656` | `engine.own_contract` | O fim de contrato do clube antigo valia para o atual ("agente livre, custo zero"); minutos desconhecidos viravam "jogou pouco" | 14 de 14 |
| `d6b818d` | `squad/matchups.py` | Os confrontos do pré-jogo dividiam por minutos de jogos que não mediram o número (**quebrou o Python 3.11**; corrigido em `bac78c9`) | 4 de 4 |
| `3491e9d` | `engine.match_market_to_history` | Cadastro parado há anos levava os jogos de quem passou depois pelo mesmo clube | 1 de 37 |
| `f267ae1` | os quatro motores | Com entradas de resposta conhecida: jovem pronto no fim da fila, a mesma pessoa duas vezes, erro com mercado vazio | 11 de 33 |
| **`2447a60`** | `engine.identity_sanity` | **P0.** País diferente bastava para partir o atleta em dois: 568 repetidas, 659 sem nota (**regressão minha**: a regra é antiga, `91a42d9` a fez disparar) | 5 de 19 |
| `e62fb36` | `engine.played_club_names` | "Società Sportiva Lazio S.p.A." não era a Lazio dos jogos: 142 clubes, 2.823 atletas (parte é **regressão minha**, de `91a42d9`) | 6 de 9 |
| `345ad27` | `market_club` | O comprador Lazio não achava o próprio cadastro | 4 de 4 |
| `96b3d35` | `snapshot.join_identities`, `validate_candidate` | Nada recusava uma fotografia com separação em massa. Agora recusa | 5 de 17 |
| `60142af` | `engine`, `overall` | Cinco pontos que o pandas 4 vai recusar | aviso, sem teste próprio |
| `6ad625b` | `rating_engine.derived` | Cartão não medido valia "nenhum cartão" na segurança do goleiro | 2 de 3 |
| `b0ea8a4` | `tactical_identity`, `postmatch`, `engine` | PPDA aproximado com ação não medida valendo zero | 4 de 5 |
| `3c83673` | `engine.load_player_history` | O caminho usado pela fotografia lia partidas femininas e de base: 1.835 jogadoras na régua dos homens, 6 no mercado com nota | 7 de 7 |
| `bf7be21` | `minutes.fill_from_timeline` | Time escrito de dois jeitos no mesmo jogo da ESPN ficava sem minutos: 639 times por jogo (Inter 98, AZ 92, Athletico-PR 86). Efeito só na próxima atualização da base | 2 de 4 |
| `52306c3` | `comp_names.is_championship` | "Championship" contém "champions" e era lida como copa: clubes da segunda divisão inglesa sem liga no Scout, no país, na previsão do jogo e no painel | 10 de 17 |
| `72be1ac` | `engine.fill_homonyms_from_club` | O homônimo sem histórico recebia os jogos de outra pessoa do mesmo clube: 30 linhas (o Pepe de 43 anos com os 3.509 minutos do Pepê do Porto). Já estava na `main` | 4 de 5 |
| `4f92f64` | `engine._club_names` | Clube com um nome em cada fonte ("Athletic" × "Athletic Club MG") perdia a liga (**regressão minha**, de `84bec98`) | 4 de 6 |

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
| `7f4c00f`, `e03c39b`, `90ac87f`, `92ada53` | A comparação das notas não classificava as repetidas nem as perdas, e não mostrava a conta de cada nota | 6 de 34; 2 de 26; 2 de 28; — |
| `7658af4` | Nada media quantas ligações entre cadastro e jogos estão erradas | medida nova |

### 8.3 Outros

| Commit | Defeito | Falhavam antes |
|---|---|---|
| `0901fdd` | xG do clube contava duas vezes a partida com o adversário escrito de dois jeitos | 2 de 12 |
| `98b4fcd` | React: a escolha rápida da partida era desfeita pela resposta que chegava depois (eu tinha chamado o teste de instável; era defeito) | 2 de 2 |
| `57aecbe` | Pessoas sem o núcleo do nome viravam a mesma nas sugestões por perfil (**regressão minha**, de `0340e88`; CI vermelho em 4 commits) | 2 de 2 |
| `8970cdb` | O verificador de números lia a hora em que o relatório foi gerado como dado da partida: às 15:29:17, "58,62%" inventado passava como 17/29. Achado porque um teste antigo falhou na suíte e passou ao repetir | 5 de 5 |
| `4d2be06`, `2e1d053` | Página do jogador e Comparar: porcentagem com certos e tentados de partidas diferentes; por 90 com jogos sem medição | 3 de 6; 3 de 3 |
| `bac78c9` | Python 3.11: aspas repetidas numa f-string de `d6b818d` (**regressão minha**; CI vermelho em 9 commits). Um teste acusa isso também no 3.13 | 1 de 13 |
| `3d2a009`, `542335d` | Assistente e telas: xG não medido virava "xG 0"; laterais sem número viravam "diferença de 0 pontos" | 7 de 7; 4 de 11 |
| `8e9badf` | Jogo com lances e sem xG (461 de 1.817): agora usa a estimativa do laboratório, com aviso | 9 de 9 |
| `453c6cf` | Página do jogador contava a disputa de pênaltis como gol (Mbappé com 4 na final de 2022) | 3 de 3 |
| `c4b70e5` | Leituras do Assistente paravam nos 95' e davam zero na prorrogação | 5 de 5 |
| `3c01863` | Sem defeito: o estado de uma data ficou cerca de 40% mais rápido, com resultado idêntico bit a bit | — |

Só instrumentação, sem defeito corrigido: `de5de53`, `ddd8497`, `a8455e1`, `d54a594`, `0670ed1`, `c1fca33`.

## 9. O que eu disse errado e corrijo aqui

1. **"A bateria dos motores usou a base cheia"** (execuções das rodadas 30 a 34, até `c772001`). Usou a reduzida do site: 146.285 atuações em
   4.692 partidas.
2. **A bateria antiga não reproduzia a tela.** O comprador ia incompleto. Refeita com ele completo, 241 dos 320 nomes do Top 5 (75%), 197 dos
   320 das Joias (62%) e 23 dos 293 do Recrutamento (8%) são outros. A conclusão "os motores quase não concordam" continua; os números antigos, não.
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
19. **A causa da "Serie A" de Ádám Nagy no commit `84bec98`.** Culpei a competição que ele mais jogou. A sondagem
    [51806797579](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51806797579) mostrou que vinha do clube do cadastro. O defeito de `84bec98` existe; o dele está em `91a42d9`.
20. **O commit `665d4be` culpa o `5202af3` pelas 568 repetidas e 659 notas perdidas.** Errado: foi o `91a42d9`. A segunda explicação que dei, uma exceção engolida, também estava errada.
    A sequência das medições está em `RODADA_34_AUDITORIA_FORENSE.md`, seção C.
21. **Quatro sondagens sem valor** (51822271362, 51822288182, 51822304687, 51822320545): rodaram sem a base real. Foram refeitas.
22. **"A suíte está verde" entre `d6b818d` e `96b3d35`** valia só para o Python 3.13, o da minha máquina. No 3.11 o código nem compilava, e o CI acusava.
23. **A primeira sondagem das partidas** (51830306562) leu só jogos de seleção: 543 registros. A parte das partidas foi refeita; a da identidade e a do valor de mercado valem.
24. **"Fim de contrato do clube antigo: não apaguei".** Era o que eu dizia até `214772c`. Está corrigido em `43a3656`, com o empréstimo separado.
25. **O commit `52306c3` diz que na `main` o defeito da "Championship" ficava escondido.** Não ficava: das 30 linhas do Derby, 13 estavam sem liga e 13 com a liga do clube antigo. O "590 atletas" dele foi medido com Rankings
    do pacote; com os Rankings refeitos são 612.

## 10. CI por SHA

Cada commit empurrado tem execução própria do `full-regression` (Python 3.11, Python 3.13 e React). Nenhum teste foi pulado para ficar verde.

| Commit | Assunto | CI (Python 3.11, 3.13 e React) |
|---|---|---|
| `dd11828` | R34-fix P1-1: titular do clube novo pelos minutos NAQUELE clube e função (revisão do PR #52) | verde [51697499588](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51697499588) |
| `2ebaf12` | R34-fix P1-2: corte exato na data da transferência + sensibilidade trimestral × exato (revisão do PR #52) | verde [51697728318](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51697728318) |
| `4cde634` | R34-fix P1-3: teste de invariância temporal ponta a ponta do backtest (revisão do PR #52) | verde [51697915338](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51697915338) |
| `fa8502d` | R34-fix P1-4: régua do núcleo contra réguas simples e com controles; conclusão como associação (revisão do PR #52) | verde [51698276288](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51698276288) |
| `58d18e7` | R34-fix P2-5: xG do clube deduplicado pela PARTIDA (adversário + mando + placar + ±1 dia), fonte por prioridade (revisão do PR #52) | verde [51698429669](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51698429669) |
| `1e419f7` | R34-fix P2-6: redundância e sucessão como 'possível excedente' e 'alerta de planejamento', com o critério visível (revisão do PR #52) | verde [51700672448](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51700672448), [51700666929](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51700666929), [51698531877](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51698531877) |
| `bd39d99` | R34-fix P1-2b: 'titular mudou' compara o JOGADOR, não os minutos dele | verde [51701863347](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51701863347), [51701852362](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51701852362) |
| `148d99f` | R34: resposta ao parecer do ChatGPT (PR #52) e relatório da rodada revisado | cancelado pelo push seguinte (51702572761, 51702568598) |
| `a02ead9` | R34-fix P2-5b: competições diferentes separam partidas no xG do clube (2ª conferência do PR #52) | verde [51702984925](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51702984925) |
| `e635802` | R34-fix P1-2c: casos em que o corte trimestral e o exato discordam, com motivo, direção e concentração (2ª conferência do PR #52) | verde [51703099194](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51703099194) |
| `c772001` | R34: bateria dos motores mostra o PERFIL de cada lista (2ª conferência do PR #52) | verde [51703281429](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51703281429), [51703277547](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51703277547) |
| `10ff34b` | desempate declarado nos motores do Scout (a mesma base dava nomes diferentes por máquina) | verde [51708099970](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51708099970) |
| `f322db0` | backtest reproduzível e conclusão que não vira com o sorteio | verde [51708104891](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51708104891) |
| `27710f5` | os scripts da base real abrem a base e o cadastro que dizem abrir | verde [51708420368](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51708420368) |
| `3c01863` | estado de uma data 40% mais rápido, com o mesmo resultado bit a bit | **vermelho** [51709795950](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51709795950) — teste do React; era defeito real, corrigido em `98b4fcd` |
| `08325d0` | o backtest usa o cadastro real, corte exato em tudo e nenhum zero falso | não rodou (enviado junto com o seguinte) |
| `de5de53` | registro agregado da validação (intervalos por contexto, sem nome de atleta) | **vermelho** [51711595564](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51711595564) — regressão minha |
| `98b4fcd` | a escolha rápida da partida não é mais desfeita (React) | **vermelho** [51711806912](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51711806912) — regressão minha |
| `2849675` | homônimo não some mais do Top 5 do Scout | **vermelho** [51712212573](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51712212573) — regressão minha |
| `cef0fc3` | um comprador só, uma regra só para as Joias e o registro dos motores do Scout | **vermelho** [51712862963](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51712862963) — regressão minha |
| `333e115` | no Raio-X, barrar um jogador não barra mais o homônimo dele | **vermelho** [51713023966](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51713023966) — regressão minha, corrigida em `920a81e` |
| `920a81e` | o script da validação só imprime o relatório da própria execução | verde [51713137879](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51713137879) |
| `2fead03` | comparação justa dos 4 motores do Scout, com denominador em tudo e causa em cada ausência | verde [51714303221](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51714303221) |
| `523be69` | a porta de entrada de cada motor medida em contratações reais, por contexto | verde [51715803059](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51715803059) |
| `ddd8497` | sondagem do que cada fonte publica por jogador (métricas e posições) | verde [51716066106](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51716066106) |
| `1e490b8` | as notas leem as posições da ESPN com o mesmo leitor da Escalação | verde [51717083949](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51717083949), [51717083816](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51717083816) |
| `4c9d948` | a cobertura de cada número é da partida, não da fonte inteira | verde [51717734702](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51717734702) |
| `a8455e1` | sondagem mostra o mesmo time com dois nomes no mesmo jogo e o lado lido | verde [51717900411](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51717900411) |
| `9413532` | o atleta é ligado à escalação pelo lado do jogo, não pela grafia do time | verde [51719042500](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51719042500) |
| `0340e88` | quem já é do clube nunca é sugerido, e o homônimo de outro clube não some | **vermelho** [51719624450](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51719624450) — regressão minha |
| `4747826` | na arena justa ninguém sai por preço, nem quando o clube tem finanças restritas | **vermelho** [51719768126](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51719768126) — regressão minha |
| `f500b64` | a mesma partida em duas fontes conta uma vez, reconhecida pelos atletas e não pela grafia do clube | **vermelho** [51721388688](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51721388688) — regressão minha |
| `0901fdd` | no xG do clube, a mesma partida conta uma vez mesmo com o adversário escrito de outro jeito | não rodou (enviado junto com o seguinte) |
| `d54a594` | a sondagem conta o nome do time em cada tabela e as partidas de xG contadas duas vezes | **vermelho** [51721836656](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51721836656) — regressão minha, corrigida em `57aecbe` |
| `57aecbe` | sem o núcleo do nome, pessoas diferentes não viram a mesma | verde [51722482655](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51722482655) |
| `a9348aa` | dois jogos curtos do mesmo time no mesmo dia não viram um só | verde [51724042329](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51724042329) |
| `bf6b852` | no histórico do Scout, a mesma partida em duas fontes conta uma vez, com a nota e a pessoa certas | verde [51724042423](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51724042423) |
| `c6a8ede` | o por 90 do Scout divide só pelos minutos dos jogos em que o número foi medido | verde [51725141246](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51725141246) |
| `a009cba` | homônimo recebe os minutos do próprio clube uma vez por partida | verde [51725709625](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51725709625) |
| `0670ed1` | mede quanto as correções mudam as notas do app (antes × depois na mesma base) | verde [51782126776](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51782126776) |
| `ffa60cd` | a segunda divisão não herda mais o nível da primeira | verde [51782622141](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51782622141) |
| `72cad10` | o Scout lê a posição da ESPN pelo desenho do time, como os Rankings e a Escalação | verde [51783375444](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51783375444) |
| `a5119a4` | mede se o futuro entra no backtest pela identidade dos clubes | verde [51783860197](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51783860197) |
| `c1fca33` | a sondagem diz o destino das partidas de mesmo dia, mando e placar com competições diferentes | verde [51785108346](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51785108346) |
| `1a9d9d0` | no registro do Raio-X, quem não entraria nem de graça não sai mais "por preço" | verde [51786408566](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51786408566) |
| `418a69b` | o atleta que cada fonte escreve de um jeito é uma pessoa só | verde [51788654005](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51788654005) |
| `f97c15d` | os minutos do app conferidos com uma terceira fonte, antes e depois das correções | verde [51789130270](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51789130270) |
| `cd5e510` | a sondagem diz qual foi a prova de cada junção de nomes | verde [51789939461](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51789939461) |
| `2c8505f` | dois nomes na mesma lista são duas pessoas (banco da partida e elenco do clube) | verde [51791744701](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51791744701) |
| `3c1c66f` | a sondagem diz qual lista separou cada par de nomes | cancelado pelo push seguinte (51792488464) |
| `5d21154` | a sondagem anota a decisão do próprio veto | verde [51793401714](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51793401714) |
| `d2d205a` | o veto não compara o atleta com ele mesmo | verde [51794589403](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51794589403) |
| `5b5ac11` | o relatório diz de quanto o nome único do atleta muda as notas do corte | verde [51795600857](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51795600857) |
| `9f995aa` | a seleção de base e a principal acham o atleta por qualquer das grafias dele | verde [51798192228](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51798192228) |
| `82c6e77` | a conferência com o Transfermarkt diz de onde vêm as repetidas, e não compara um ano com meio ano | verde [51798273995](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51798273995) |
| `4f51f4d` | a comparação das notas diz o que mudou em cada caso | verde [51799243166](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51799243166) |
| `3dda5bd` | jogos pela seleção principal contam uma vez, por atleta e por seleção | verde [51801965887](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51801965887) |
| `225b5d1` | "Çınar", "Ødegaard" e "Stanisław" têm o mesmo nome com e sem as letras da língua | verde [51807725177](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51807725177) |
| `8970cdb` | a hora em que o relatório foi gerado não confirma número nenhum | verde [51807724610](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51807724610) |
| `84bec98` | a liga do clube do atleta não é mais a do clube de onde ele saiu | verde [51807932103](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51807932103) |
| `4b58097` | nível da competição desconhecido, com a liga conhecida, é o da liga e não 0,45 | verde [51808175770](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51808175770) |
| `5202af3` | a linha do cadastro fica com os jogos dela, não com os de quem tem o mesmo apelido | verde [51809540358](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51809540358) |
| `91a42d9` | a liga, o país e o valor do elenco são do clube de hoje, não do clube do cadastro | verde [51809539501](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51809539501) |
| `214772c` | nome publicado com código de página é o mesmo nome | verde [51809539344](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51809539344) |
| `665d4be` | quem mudou de clube e tem duas grafias volta a ter uma linha só no Scout | verde [51819968348](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51819968348) |
| `7f4c00f` | a comparação das notas diz o que é cada linha repetida e por que cada nota sumiu, e mede de novo na mesma base | verde [51820255009](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51820255009) |
| `e03c39b` | a ficha de cada atleta pedido mostra os dados, as lacunas e a nota depois de cada camada | verde [51820775495](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51820775495) |
| `43a3656` | a data do contrato é do clube do cadastro, e minutos desconhecidos não são "jogou pouco" | verde [51821374150](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51821374150) |
| `d6b818d` | confrontos do pré-jogo dividem só pelo que a partida mediu | **vermelho** [51821663135](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51821663135) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `4d2be06` | aproveitamento (%) com certos e tentados das mesmas partidas | **vermelho** [51822358244](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51822358244) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `2e1d053` | por 90 da página do jogador e do Comparar conta os jogos em que ele não teve o número | **vermelho** [51822722161](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51822722161) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `7658af4` | mede a precisão da ligação entre o cadastro e os jogos | **vermelho** [51823118211](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51823118211) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `3491e9d` | cadastro parado há anos não leva os jogos de quem passou depois pelo mesmo clube | não rodou (enviado junto com o seguinte) |
| `f267ae1` | auditoria dos 4 motores com a resposta conhecida: jovem pronto no fim da fila, pessoa repetida, mercado vazio | **vermelho** [51825344830](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51825344830) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `90ac87f` | a ficha das notas mostra a conta inteira: peso e valor de cada ingrediente, régua, correção e colocação | não rodou (enviado junto com o seguinte) |
| `2447a60` | trocar de país é transferência, não outra pessoa (P0: 568 atletas partidos em dois, 659 sem nota) | **vermelho** [51826952970](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51826952970) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `e62fb36` | "Società Sportiva Lazio S.p.A." é a Lazio dos jogos: o nome do clube é aprendido com os inscritos | **vermelho** [51826960601](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51826960601) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `345ad27` | o Scout da Lazio acha o cadastro da Lazio: o comprador também é procurado pelo nome dos jogos | **vermelho** [51827640968](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51827640968) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `96b3d35` | duas travas contra outra regressão de identidade: teste da montagem inteira e recusa de separação em massa | **vermelho** [51827640173](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51827640173) — não compilava no Python 3.11 desde `d6b818d`; corrigido em `bac78c9` |
| `bac78c9` | o código volta a compilar no Python 3.11 (CI vermelho desde d6b818d) e um teste acusa isso também no 3.13 | verde [51827838875](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51827838875) |
| `60142af` | cinco pontos do Scout que o pandas 4 vai recusar (aviso novo do pandas 3.1) | verde [51828848632](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51828848632) |
| `92ada53` | a ficha das notas ganha os casos que jogaram e ficaram sem nota, e diz de onde vem o clube e se há homônimo sem prova | verde [51828989473](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51828989473) |
| `3d2a009` | xG que a fonte não mede deixa de virar "xG 0" no Assistente e nas telas | verde [51830124206](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51830124206) |
| `542335d` | mais duas lacunas que o Assistente contava como zero | verde [51830123890](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51830123890) |
| `6ad625b` | cartão não medido deixa de contar como "nenhum cartão" na segurança do goleiro | verde [51830548934](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51830548934) |
| `b0ea8a4` | PPDA aproximado só com desarmes, interceptações e faltas medidos | verde [51830809929](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51830809929) |
| `8e9badf` | jogo com lances e sem xG usa o xG estimado do laboratório, com aviso, em vez de zero | verde [51831439865](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51831439865) |
| `453c6cf` | a disputa de pênaltis não é mais contada como gol na página do jogador | verde [51831464121](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51831464121) |
| `c4b70e5` | leituras do Assistente que paravam nos 95' e davam zero falso na prorrogação | verde [51831848991](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51831848991) |
| `3c83673` | o histórico do Scout não lê mais partidas femininas nem de base | verde [51833530762](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51833530762) |
| `bf7be21` | o time que a ESPN escreve de dois jeitos no mesmo jogo deixa de ficar sem minutos | verde [51835294650](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51835294650) |
| `52306c3` | a "Championship" volta a ser liga, não copa | verde [51836325992](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51836325992) |
| `4f92f64` | o clube escrito de dois jeitos volta a dar a liga ao atleta | verde [51836523853](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51836523853) |
| `72be1ac` | Scout: os jogos de um atleta não vão mais para outro homônimo do mesmo clube | verde [51841721302](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841721302) |

## 11. O que não corrigi, e por quê

**Decisão sua, porque muda nota ou lista**
- `clube_valor_total_eur` está vazio para todos na base real. Cinco regras do Scout ficam caladas: o nível do clube pelo valor do elenco, o
  contexto de carreira, um ramo do "patamar", a faixa de clube da viabilidade (sempre 58) e a regra de porte das Joias. Ligar mudaria notas e
  listas sem validação; só declaro.
- **Degrau do valor de mercado.** O piso da nota de quem é titular na liga só vale para quem **não tem** valor de mercado conhecido. Quando a correção liga o atleta
  ao cadastro dele e o valor é baixo, ele perde o piso e a nota cai de uma vez (Cédric, Kaan Arslan, Santa Cruz). Hoje 2.042 atletas recebem o piso; se valesse para quem tem valor
  conhecido, 7.149 subiriam, com mediana de 6 pontos. A regra é da rodada 27q e foi pedida para a Série B; mudar mexe em muita nota.
- **Szoboszlai sobe de 88 para 90.** O ajuste da fase recente (até +2) entra depois da referência que você deu. Na rodada 27v você pediu para baixá-lo.
- Copas sem linha própria na tabela de níveis (FA Cup, EFL Cup, Copa del Rey, DFB-Pokal, Coupe de France) valem 0,60, enquanto a Coppa Italia
  vale 0,93.

**Fora do escopo deste PR**
- "Onde ganhar o jogo" (`src/squad/matchups.py`) só usa partidas com "vezes driblado", número que a ESPN não publica. Com a FotMob fechada desde dezembro, a janela não anda.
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
  sem que nenhuma lista traga os dois (exemplo: "Pedro" = "Pedro Rocha", Ponte Preta). Li 90 das junções só por jogos (hoje são 459) e achei uma errada, já corrigida.
- **Jogos antigos de uma grafia fora do cadastro.** O histórico do Scout busca na base os nomes do cadastro e os ativos no último ano. Uma grafia usada só há
  mais de um ano, e que o cadastro não conhece, não entra na carreira. Não afeta os números do ano.

## 12. O que está comprovado, o que está em parte e o que continua sem evidência

### Comprovado (teste que falha antes e passa depois, mais execução na base real)

1. **Os seis achados da sua primeira revisão** estão corrigidos: minutos do titular por clube, corte na data exata, invariância ao futuro, réguas de
   comparação e controles, xG duplicado, linguagem sobre o elenco.
2. **A mesma base e o mesmo código dão o mesmo resultado.** Os empates têm ordem declarada, os testes embaralham a entrada, e a validação e a bateria dos motores saíram iguais em três commits seguidos, em Intel e em AMD.
3. **A mesma partida conta uma vez**, mesmo em duas fontes que escrevem clube, competição ou atleta de jeitos diferentes.
4. **Os minutos ficaram certos.** Uma fonte que as notas não usam confirma: 85,8% das atuações batiam antes, 99,1% batem agora.
5. **Partidas distintas com mesmo rival, mando e placar em competições diferentes ficam separadas** no xG.
6. **A comparação justa entre os motores é justa:** nenhuma ausência por filtro, cobertura ou dado nas duas arenas.
7. **Nenhum motor sugere jogador do próprio clube** nas 64 buscas.
8. **A nota de desempenho antecipa o ano seguinte** melhor que valor de mercado e que minutos, para jogador de linha.
9. **As portas de A, B e C separam** contratações que deram certo das que não deram (+14 a +17 pontos).
10. **O núcleo canônico não ganha da conta por minutos.** É um resultado negativo, e está bem medido.

### Parcialmente comprovado

1. **Que as notas novas são melhores.** Os minutos estão certos e a estabilidade subiu (0,483 → 0,511). Mas nenhum teste mostra que a **nota oficial** do Scout
   acerta mais: ela mistura valor, reputação e referências que não dá para reconstruir no passado.
2. **Qual motor é mais preciso em cada contexto.** Há resposta para a porta de entrada, não para a lista final. Por função e idade, a maioria das
   diferenças some quando se corrige pelo número de comparações.
3. **As Joias.** Separam quem se valoriza (+29 pontos), mas boa parte disso é só idade.
4. **A régua do núcleo depois dos controles** (+7,8 a +8,4 pontos). Existe, mas some quando se desconta o valor de mercado.
5. **A identidade dos atletas.** Conferida por ids, escalações, elencos e pelo Transfermarkt; restam junções apoiadas em um jogo só.

### Sem evidência suficiente

1. **Que seguir a lista de qualquer motor melhora contratações.** O backtest é retrospectivo: mostra associação, não efeito.
2. **Que algum motor ganhe de "quem jogou mais".** Nenhum ganhou.
3. **A nota de goleiro.** Não há prova de que antecipe a temporada seguinte (ρ 0,057, intervalo passa pelo zero).
4. **Que a nota do laboratório ganhe da nota externa em produção por 90.** A diferença é +0,021, com o zero dentro do intervalo.
5. **Jogadores de até 21 anos e ligas de nível baixo.** Amostra pequena demais.
6. **Duas partidas distintas idênticas em tudo menos na competição, na base real.** Só existem nos testes.
7. **Mais de uma temporada.** Só há um corte possível para as notas.

## 13. O que fica para você decidir

1. **Integrar ou não.** O PR continua em rascunho. Nada foi para a `main`, nada foi publicado e a base de produção não foi tocada.
2. **As notas do app mudam se integrar** (seção 7). É a consequência maior. Se você quer a lista de hoje como está, vale olhar a seção 7 antes.
3. **Registrar o que cada motor sugere, a partir de agora.** É o único jeito de saber, daqui a um ano, qual lista acerta. Hoje nada guarda isso. Proponho
   como próximo passo; não fiz, porque grava dado novo.
4. **Ligar o valor do elenco no Scout** (`clube_valor_total_eur`). Hoje cinco regras estão caladas por falta desse número. Ligar muda notas.
5. **O núcleo canônico.** Minha recomendação é deixar desligado, e talvez arquivar: em três medições não ganhou da conta simples.
6. **O piso de quem não tem valor de mercado** (seção 11): manter o degrau, ou suavizar para quem tem valor conhecido e baixo.
