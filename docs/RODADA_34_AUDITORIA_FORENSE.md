# Rodada 34 — auditoria forense e recuperação de confiabilidade

> **Atualização de 26/12/2026 (missão final).** P1-02, P1-03, P1-04, P1-06 e P1-07 foram resolvidas; a P1-05 virou aviso na tela. Só a **P1-01** espera decisão
> sua. Os pesos agora são fixos (60/10/20/10). A situação atual, com as medições novas, está em [`MISSAO_FINAL_ENTREGA.md`](MISSAO_FINAL_ENTREGA.md). O texto abaixo
> fica como estava no dia 25.

25/12/2026. Resposta à missão "auditoria forense, recuperação de confiabilidade e evolução do Tactical Intelligence Lab". A ordem das seções é a que a missão pediu (A a I); o mapa técnico está na seção 2 do
fim, e a conferência dos critérios de aceite na seção J.

## A. Resumo executivo

**Situação: APROVADO PARA REVISÃO HUMANA.** Isso não é autorização para juntar à `main` nem para publicar. O G10 continua **não aprovado**: falta a segunda revisão independente.

### O que encontrei

1. **A regressão era real e foi causada por mim.** As linhas repetidas foram de 27 para 568, e as notas perdidas de 89 para 659. A causa é o commit `91a42d9`: ele passou a usar o país do clube atual, o que
   está certo, mas uma regra antiga lia clube em outro país como "outra pessoa". Todo jogador transferido para fora era partido em dois.
2. **Havia mais defeitos de identidade e de dados, e a maior parte já estava na `main`.** Partida contada em dobro, minutos entregues ao homônimo errado, jogadoras na régua dos homens, a segunda divisão
   inglesa lida como copa, número não medido lido como zero.
3. **Os testes verdes não pegavam nada disso.** Nenhum olhava a montagem inteira do Scout nem a base real.

### O que corrigi

| | código da `main` | código final |
|---|---|---|
| linhas repetidas do mesmo atleta | 1.888 | **24** |
| notas perdidas na comparação com a `main` | — | **82** (eram 659 no pior ponto) |
| atuações certas, conferidas com uma terceira fonte | 85,8% | **99,1%** |
| atuações contadas mais de uma vez | 13,6% | **0,7% (nenhuma é contagem dobrada do mesmo atleta)** |
| jogadoras no histórico do Scout masculino | 1.835 linhas | 4 linhas |
| atletas com 450+ minutos sem liga | 400 | 302 |

São 30 commits nesta missão, cada um em ramo próprio e com teste que falhava antes quando corrige comportamento.

### O que permanece pendente

Nenhuma P0 de código. Falta a segunda revisão independente. Há 7 pendências P1, 9 P2 e 5 P3, na seção H. As que mais pesam:

- **os pesos da nota trocam sozinhos** quando a base muda pouco (P1-07);
- **não ter valor de mercado ainda dá vantagem na nota** (P1-01);
- **ninguém registra o que cada motor sugere**, então não há como provar qual lista acerta (P1-02);
- **a nota de goleiro não antecipa a temporada seguinte** (P1-05).

### Riscos atuais

- **Se este ramo for integrado, as notas do app mudam.** 17% mudam 3 pontos ou mais, e 11 dos 50 primeiros são outros. Antony, por exemplo, vai de 80 para 88.
- **A FotMob está fechada desde dezembro.** 98% das atuações com nota externa vêm dela. A cobertura já está caindo.
- **Identidade nunca é 100%.** Medi 0,6% de ligações erradas, e o código prefere deixar sem ligar a ligar errado.

### Estado de confiabilidade

| parte | estado | por quê |
|---|---|---|
| minutos, partidas e clubes | **confiável** | conferidos com uma fonte que o cálculo não usa |
| identidade dos atletas | **confiável, com lacunas à vista** | 0,6% de erro medido; quem não tem prova fica separado |
| notas do Scout | **instáveis entre atualizações** | a calibragem escolhe pesos entre combinações quase empatadas (P1-07) |
| nota de desempenho, jogador de linha | **úteis para comparar, com margem** | antecipam o ano seguinte com força moderada; ganham de valor e de minutos, não da nota externa |
| nota de goleiro | **só descreve** | nenhuma prova de que antecipe |
| listas dos motores do Scout | **ponto de partida para olhar jogador** | nenhum motor ganhou de "quem jogou mais" em contratações reais |

## B. Estado do repositório

| | |
|---|---|
| repositório | `garrinchaps/tactical-intelligence-lab` |
| `main` | `380cc51`, **não alterada** |
| ramo de integração | `claude/r34-excelencia` |
| SHA no início desta missão | `214772c` |
| SHA do código final | `72be1acad80ddb3feef5dec140c0f2d120c606b2` |
| PR | [#52](https://github.com/garrinchaps/tactical-intelligence-lab/pull/52), rascunho, sem merge |
| mudança contra a `main` | 186 arquivos, +20.049 −1.247 |
| mudança desde o início da missão | 77 arquivos, +3.136 −274, 30 commits |
| arquivos proibidos no PR (`data/`, `.env`, bancos) | nenhum |
| arquivo removido | `src/ui/match_picker.py`, sem uso desde antes (item L2, autorizado por você) |

Cada correção está em ramo próprio e em ordem; a lista completa, com o que cada commit faz e quantos testes falhavam antes, está em `docs/RODADA_34_TERCEIRA_CONFERENCIA.md`, item 8.

**Outros PRs:** nenhum foi fechado, juntado ou alterado nesta rodada.

**O que não fiz:** merge, publicação, mudança em segredo, alteração na base de produção. As medições rodam numa cópia descartável da base, no GitHub.

## C. A regressão: 27 → 568 linhas repetidas, 89 → 659 notas perdidas

### C.1 O que cada indicador conta

- **Linha repetida:** duas linhas do Scout com o mesmo nome (sem acento), no mesmo clube e com idade compatível. É repetição de **identidade**: não é
  partida repetida, nem temporada, nem cópia física da linha.
- **Nota perdida:** atleta que tinha nota com o código da `main` e está sem nota com o código do ramo, na mesma base.

### C.2 A sequência das medições

Todas com a mesma base (24/12, 18:39 UTC) e a mesma referência: a `main`, `380cc51`.

| commit | execução | repetidas | notas perdidas | conclusão |
|---|---|---|---|---|
| `3dda5bd` | [51801964341](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51801964341) | 27 | 89 | última medição antes das mudanças de nome |
| `225b5d1` | [51814888558](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51814888558) | 27 | 88 | as letras ı, ł, ø… não causaram |
| `4b58097` | [51814906079](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51814906079) | 27 | 88 | o nível da liga não causou |
| `5202af3` | [51814923484](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51814923484) | 27 | 81 | a ligação cadastro × jogos não causou |
| **`91a42d9`** | [51822067062](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51822067062) | **568** | **659** | **primeira versão com a regressão** |
| `214772c` | [51809537868](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51809537868) | 568 | 659 | igual: nada mudou depois |
| **`2447a60`** | [51836582037](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51836582037) | **28** | **87** | só com a correção da regressão |
| `72be1ac` | [51841752954](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841752954) | 24 | 82 | código final |

`225b5d1`, `4b58097` e `5202af3` são as três medições intermediárias que estavam em andamento. As três terminaram, e as cópias estão em `docs/evidencias/r34/execucoes/`. A primeira tentativa de medir o `2447a60` (51826959389) caiu por falha da máquina do GitHub, sem resultado; vale a repetição.

### C.3 A causa

Dois defeitos que só apareciam juntos:

1. **Uma regra antiga da `main`**, em `engine.identity_sanity`: se o país do clube não batesse com o do cadastro, a linha era tratada como mistura de dois homônimos e
   partida em duas. Uma ficava com o cadastro e sem jogos; a outra, com os jogos e sem idade nem valor. Ela quase nunca disparava, porque o país vinha errado:
   era o do clube antigo.
2. **A minha correção `91a42d9`**, que passou a dar a cada atleta o país do clube **atual**. O país ficou certo, e a regra passou a ler toda transferência
   internacional como "outra pessoa".

Contagem dentro da montagem, na mesma base:

| commit | execução | entram na etapa | saem | linhas criadas |
|---|---|---|---|---|
| `5202af3` | [51823011221](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51823011221) | 65.285 | 65.290 | 5 |
| `91a42d9` | [51823027166](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51823027166) | 65.285 | 65.963 | **678** |
| `214772c` | [51823042236](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51823042236) | 65.285 | 65.963 | 678 |
| `92ada53` (corrigido) | [51830306562](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51830306562) | 65.036 | 65.047 | **11** |

**Prova de que as separações estavam erradas** ([51824710075](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51824710075)), nas 691 feitas pelo código `7658af4`: 541 (78%) tinham a **mesma data de
nascimento** nos dois lados, nenhuma tinha data diferente, 21 eram duvidosas e 129 não davam para conferir. Em 135 o próprio cadastro registra a transferência para o clube de
hoje.

### C.4 Classificação dos 568 e dos 659

| linhas repetidas | quantas |
|---|---|
| uma com o cadastro e sem jogos, a outra com os jogos | 558 |
| as duas com minutos | 10 |

| notas perdidas | quantas | leitura |
|---|---|---|
| os jogos foram para a outra linha | 553 | regressão |
| perdeu os minutos do ano e não há outra linha | 41 | os minutos eram de um homônimo, ou a identidade não tinha prova: lacuna correta. No código final são 11 |
| tem minutos e função, mas não tem nota | 61 | legítima em quase todos: até 270 minutos, em competições que só publicam minutos e gols. A `main` lia o número ausente como zero e dava nota. No código final são 59 |
| sem minutos nos dois lados | 4 | legítima: a `main` dava nota sem jogo no ano |

Por causa, como a missão pede: mudança de identidade 553; dado ausente 4; regra de cálculo ou amostra 102 (as 41 e as 61). Associação errada de competição: nenhuma. Execuções
[51820257879](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51820257879) e [51820775029](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51820775029).

### C.5 A correção e as travas

| commit | o que faz | falhavam antes |
|---|---|---|
| `2447a60` | país diferente, sozinho, não prova que são duas pessoas: precisa de data, posição ou nome contraditório | 5 de 19 |
| `e62fb36` | "S.S. Lazio" no cadastro e "Lazio" nos jogos são o mesmo clube (142 clubes, 2.823 atletas) | 6 de 9 |
| `96b3d35` | cada etapa da identidade roda isolada e conta quantas linhas criou; a fotografia nova é recusada se a etapa criar linhas demais ou falhar | 5 de 17 |

A última é a que faltava: a regressão passou por 2.000 testes verdes porque nenhum olhava a montagem inteira. Agora há um teste de ponta a ponta, e o app recusa sozinho uma fotografia
com esse sintoma.

### C.6 Onde eu errei nesta investigação

1. **Culpei o commit errado.** O texto do commit `665d4be` atribui a regressão ao `5202af3`. As medições mostraram que é o `91a42d9`. O texto do commit não pode mais ser mudado; vale o que está aqui.
2. **A segunda hipótese também caiu:** uma exceção engolida dentro da montagem. A sondagem mostrou zero exceções.
3. **Quatro sondagens não valem** (51822271362, 51822288182, 51822304687, 51822320545): rodaram sem a base real. Refiz as quatro.

### C.7 Critério de aprovação da missão (§3.5)

| critério | situação |
|---|---|
| 1. Origem identificada | sim: `91a42d9` somado a uma regra antiga |
| 2. Correção isolada | sim: `2447a60`, ramo próprio |
| 3. Casos reproduzidos | sim, nos testes e na base real |
| 4. Testes falham antes e passam depois | sim |
| 5. Indicadores refeitos na mesma amostra | sim: mesma base, mesma referência ([51841752954](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841752954)) |
| 6. Não desfaz correções válidas | sim: o país do clube atual continua certo |
| 7. Sem aumento injustificado de repetidas | sim: 24, contra 1.888 da `main` medida do mesmo jeito |
| 8. Sem mudança injustificada de nota | **em parte.** Perder nota está explicado (82). Mas 17% das notas mudam 3 pontos ou mais, e uma fatia vem da troca automática de pesos: TIL-34-P1-07 |

## D. Identidade e dados

### D.1 Atletas

**Regra de prova.** Id da fonte e data de nascimento valem mais que nome. Nome parecido só junta com clube ou jogos em comum. Data, posição (goleiro × linha) ou id
diferentes impedem a junção. Sem prova, ficam duas linhas; quando há mais de um candidato, o atleta é marcado como `historico_ambiguo`, não recebe a nota dos Rankings nem a externa, e o Top 5 não o sugere. O nome publicado é guardado como veio; a versão
sem acento serve só para comparar.

**Quanto erra** ([51823116661](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51823116661)): escondi a data de nascimento, deixei o código ligar cadastro e jogos, e conferi depois. **15 ligações erradas em 2.672 (0,6%).** Das
pessoas com jogos, 37,5% não têm cadastro ligado (26,7% entre quem jogou 900+ minutos): o código prefere não ligar.

| caso obrigatório da missão | resultado | teste |
|---|---|---|
| Ivan Lima (2005, Piast) × Lima (1983, ex-Benfica) | duas pessoas; os minutos ficam com Ivan Lima | `test_r34_identidade_casos_obrigatorios` |
| nome completo numa fonte, apelido na outra | uma pessoa, com clube ou jogos em comum | idem e `test_r34_fix_apelido_transferido` |
| mudou de clube ou de país | uma pessoa | `test_r34_fix_transferencia_nao_e_homonimo` |
| ı ł ø ß ç ñ ğ ş ć č š ż ą ę ü ö ä | comparam sem perder a letra original | `test_r34_fix_letras*` |
| homônimos de mesma nacionalidade, de posições diferentes ou de datas incompatíveis | duas pessoas | `test_r34_identidade_casos_obrigatorios` |

**Um homônimo com os jogos do outro.** Quando dois atletas têm o mesmo nome no mesmo clube, uma etapa completava o que estava sem jogos usando o nome e o clube, sem olhar se os jogos já eram do outro.
De 45 linhas que recebiam minutos assim, **30 recebiam os de uma linha que já os tinha** ([51839232827](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51839232827)): o Pepe de 43 anos aparecia com os 3.509 minutos do Pepê do Porto. O defeito já
estava na `main`. Corrigido em `72be1ac`: agora só 6 linhas recebem minutos assim, e nenhuma recebe os jogos de outra linha ([51842116888](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51842116888)).

**O que continua aberto:** quando a ESPN muda o nome de exibição de um atleta depois do jogo, ele fica com dois nomes na mesma partida, um com a súmula e outro com os números detalhados. São 302 atuações
de 544.172 e 83 nomes, por exemplo "Carlos Eduardo", um goleiro do Palmeiras que não existe. É a pendência TIL-34-P2-10.

### D.2 Clubes, contratos e empréstimos

| problema | tamanho na base | correção |
|---|---|---|
| liga, país e valor do elenco vinham do clube **antigo** | todo atleta transferido depois da última atualização do cadastro | `91a42d9`: vale o clube dos jogos |
| nome oficial não reconhecido ("Società Sportiva Lazio S.p.A.") | 142 clubes, 2.823 atletas | `e62fb36`, `345ad27` |
| fim de contrato do clube antigo lido como "agente livre, custo zero" | 5.574 trocaram de clube e 915 seguiram jogando com a data vencida | `43a3656`: a data antiga fica separada, e o contrato atual vira "desconhecido" |
| "Championship" (segunda divisão inglesa) lida como **copa**, porque o nome contém "champions" | 612 atletas com 450+ minutos sem liga, a maior parte de Derby, Millwall, Wrexham, Preston… Na `main` eram 400, e outros apareciam com a liga do clube **antigo**: no Derby, 13 sem liga, 10 na Premier League e 3 na Bundesliga | `52306c3` e `4f92f64`: restam 302, quase todos de clubes cuja liga nacional não está na base (Celje, Omonia, Slovan Bratislava) |
| clube com um nome em cada fonte ("Athletic" × "Athletic Club MG") | os atletas que dependiam dos próprios jogos perdiam a liga, com 13 a 15 pontos a menos. **Regressão minha**, de `84bec98` | `4f92f64`: vale o nome que as mesmas partidas provaram |
| empréstimo | 1.258 em andamento; 117 com o contrato do dono conhecido | o vínculo com o dono e o de empréstimo ficam separados |

Execuções da liga: `main` [51837359641](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51837359641), antes das duas correções [51837342146](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51837342146), depois [51837323523](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51837323523).

**Lacunas:** nenhuma fonte da base traz clube formador nem data de início de vínculo para todos. Aparecem como desconhecidos.

### D.3 Partidas e competições

A mesma partida chega por até quatro fontes. No histórico que o Scout lê, 64.836 registros viram **48.130 partidas** ([51831868136](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51831868136)):

| | |
|---|---|
| registros que também estão em outra fonte | 16.695 |
| mesma partida com placar diferente nas fontes | 2 |
| mesma partida com um dia de diferença (fuso) | 5 |
| clube escrito de outro jeito | 3.686 |
| os quatro nomes de clube diferentes | 412 |
| nome da competição diferente | 4.152 |
| partidas com três registros | 11, todas do Vicenza: a FotMob publica o jogo dele duas vezes. Viram uma só |

**Como reconheço que é a mesma:** mesmo dia ou dia vizinho, mesmo placar e **atletas em comum** nos dois lados. O nome do clube sozinho nunca junta nem separa. Duas partidas de verdade contra o mesmo rival,
com o mesmo placar, em competições diferentes, continuam sendo duas.

**Quando o reconhecimento falhava** ([51833637241](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51833637241)): dois jogos de Copa do Brasil do Athletico-PR seguiam contados em dobro. A ESPN escreve "Athletico-PR" nos números e
"Athletico Paranaense" na escalação, e o time inteiro ficava **sem minutos**. Na base toda, 639 times por jogo estavam assim: Inter 98 vezes, AZ 92, Athletico-PR 86, LAFC 76
([51835333631](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51835333631)). Corrigido em `bf7be21`; o efeito só aparece quando a base passar pela atualização normal, porque aqui a base não foi alterada. Procurei outros casos: 14 pares do
mesmo dia, em fontes diferentes, têm 3 ou mais atletas de mesmo nome e não foram ligados. Dois são esses jogos do Athletico-PR; os outros 12 são partidas realmente diferentes, com nomes comuns nos dois lados.

- **Copa do Mundo, Nations League e eliminatórias** contavam duas vezes para o convocado (ESPN e FotMob). Corrigido em `3dda5bd`.
- **Feminino × masculino:** **estavam entrando no histórico do Scout masculino.** O caminho usado pela fotografia não filtrava a competição: 1.497 partidas femininas e 1.835 jogadoras no histórico. Quase todas saíam numa
  etapa posterior, mas já tinham entrado na régua que compara os homens; seis chegaram ao mercado com nota. Corrigido em `3c83673`: restam 4 linhas no histórico e **nenhuma jogadora com nota** ([51833549557](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51833549557) × [51833565348](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51833565348)). Uma
  linha marcada pela sondagem é de um homem cujo id se repete na fonte.
- **Minutos conferidos por uma terceira fonte**, que as notas não usam (126.002 aparições do Transfermarkt): 85,8% certos com a `main`, 99,1% agora.

### D.4 Zero × ausente

Li um por um os 320 `fillna(0)` de `src/` (Scout 104, inteligência 77, análises 38, telas 30, demais 71). Quase todos são contagens, pesos com máscara de presença ou cortes por
minutos em que "sem jogo na base" e "0 minuto" dão a mesma decisão: sem nota. **Estes estavam errados e foram corrigidos**, cada um com teste:

| commit | o que virava zero | efeito |
|---|---|---|
| `4c9d948` | número que aquela partida não mediu | goleiro sem nota; ESPN com "zero desarmes" |
| `d6b818d` | dribles, xG e passes nos confrontos do pré-jogo | por 90 baixo demais |
| `4d2be06`, `2e1d053` | certos e tentados de partidas diferentes; por 90 nas telas | porcentagens e médias erradas |
| `43a3656` | minutos desconhecidos | lidos como "jogou pouco" |
| `3d2a009`, `542335d` | xG e laterais sem número no Assistente | 27 frases falsas em 165 perguntas; agora 0 |
| `6ad625b` | cartões, que a FotMob não publica em nenhuma das 1.995.721 fichas | goleiro com "disciplina perfeita", 30% do atributo de segurança |
| `b0ea8a4` | desarmes ou interceptações, em 1,5% dos times por jogo | "marca atrás e espera" sem prova |
| `8e9badf` | xG de 461 das 1.817 partidas com lances (25%) | "marcou 3 com xG 0: muito acima do esperado". Agora entra a estimativa do laboratório, com aviso |
| `c4b70e5` | tudo o que veio depois dos 95' na prorrogação | "0 chutes depois da troca" quando foram 6 |

**O caso inverso, ausência que dá vantagem, continua aberto:** quem não tem valor de mercado recebe um piso de nota que o jogador barato não recebe (pendência TIL-34-P1-01).

## E. Avaliações e modelos

### E.1 O que mudou nas notas

Não editei nenhum peso. As notas mudam por dois motivos, e o segundo não é óbvio:

1. **Os dados que entram mudaram:** partida contada uma vez, posição lida certo, liga do clube atual, número não medido fora da média.
2. **O aplicativo reescolhe os pesos sozinho a cada montagem.** Ele testa 20 combinações contra a sua lista de referência e fica com a melhor. Com os dados corrigidos, a escolhida mudou:

| | reputação | desempenho | nota dos jogos | nível | erro médio contra a sua lista |
|---|---|---|---|---|---|
| código da `main` ([51834369481](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51834369481)) | 60% | 10% | 20% | 10% | 2,62 pontos |
| `3c83673` ([51834386291](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51834386291)) | 60% | 15% | 10% | 15% | 2,57 pontos |
| `72be1ac`, código final ([51841752954](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841752954)) | 40% | 15% | 30% | 15% | não registrado |

As combinações estão quase empatadas (a segunda colocada fica a 0,05 no critério de escolha, numa escala em que a última fica a 1,07). Por isso uma correção pequena nos dados pode trocar os pesos de todo mundo. É a
pendência TIL-34-P1-07. **Não ajustei peso para trazer ninguém de volta à nota antiga.**

**Este é o maior risco da rodada.** Entre `c4b70e5` e `4f92f64` entraram correções pequenas (jogadoras fora, 639 times por jogo com os minutos certos, liga de clubes) e a reputação caiu de 60% para 40% da nota.
Notas que mudam 3 pontos ou mais contra a `main`: 12% com os pesos anteriores, **17%** com estes. Com os pesos anteriores, Antony e João Pedro não estavam entre os 30 primeiros; com estes, estão, com 88.
A mesma troca pode acontecer em qualquer atualização diária, inclusive na `main`.

Do `72be1ac` contra a `main`: mediana da mudança 0, 80% entre −2 e +2; 5.637 de 32.717 mudam 3+ (17%), 1.981 mudam 5+ (6%); 1.019 ganham nota e 82 perdem; ordem ρ 0,933.

### E.2 Os três casos pedidos

A nota do Scout junta quatro ingredientes, cada um comparado com quem joga na mesma posição: reputação (valor de mercado ajustado pela idade), desempenho na função, nota dos jogos e nível da liga. O número
é o desvio em relação ao típico da posição: 0 é o típico, +1 já é bem acima. O peso é a parte daquele ingrediente na nota **daquele** jogador.

| | Kalimuendo | Teo Rodríguez Pagano | Szoboszlai |
|---|---|---|---|
| nota, `main` → agora | 81 → 74 | 67 → 58 | 88 → 90 |
| potencial | 83 → 77 | 77 → 67 | 90 → 90 |
| minutos no ano | 1.495 → 1.554 | 1.567 → 1.567 | 4.548 → 4.549 |
| reputação (peso) | 2,28 (75%) → 2,29 (40%) | 0,84 (60%) → −0,32 (39%) | 3,38 (60%) → 3,38 (40%) |
| desempenho (peso) | 0,55 (12%) → 0,79 (15%) | −0,72 (10%) → −1,52 (15%) | 2,56 (10%) → 2,31 (15%) |
| nota dos jogos (peso) | sem dado → 1,14 (30%) | 0,24 (20%) → 0,34 (30%) | 2,88 (20%) → 2,88 (30%) |
| nível (peso) | 1,88 (12%) → 1,85 (15%) | 1,05 (10%) → 1,20 (15%) | 1,98 (10%) → 1,95 (15%) |
| saída do modelo | 81 → 75 | 67 → 58 | 90 → 89 |
| camadas depois | fase recente −1 | nenhuma | referência sua 89, fase recente +1 |

- **Kalimuendo:** o "sem minutos" era a linha repetida. Agora há uma linha só, com 1.554 minutos. Cai porque a nota dos jogos, que faltava, entrou na conta e a reputação pesa menos.
- **Pagano:** o cadastro dele não estava ligado aos jogos. Ligado, a reputação passou a ser a dele. A faixa da liga, hipótese da missão, **não agiu** no caso final.
- **Szoboszlai:** o modelo dá 89. Vira 90 porque a fase recente entra depois da sua referência (TIL-34-P1-03).

### E.3 As regras que mexem na nota depois do modelo

| camada | o que faz | risco |
|---|---|---|
| teto por minutos | quem jogou pouco não passa de um limite (58 a 99) | mistura qualidade com quantidade de jogos: ver E.5 |
| ajuste do Brasil | soma de 1 a 3 pontos para Séries A e B, até 84 | escolha editorial do dono, não medida |
| faixa da liga | piso para titular **sem** valor de mercado | ausência vira vantagem: TIL-34-P1-01 |
| referência do dono | nomes da lista de consenso: 60% ou 90% da referência | nota deixa de ser só dos números; a tela marca |
| fase recente | −3 a +2 pelos últimos 5 jogos | entra depois da referência: TIL-34-P1-03 |

### E.4 Validação no tempo

O que se sabia até 01/07/2025, contra o que aconteceu depois. Dado posterior ao corte não muda nada do que o modelo vê: há teste que altera o futuro e confere que a previsão fica igual
(`test_r34_fix_invariancia`). Execução [51841776185](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841776185).

| pergunta da missão | resposta | n |
|---|---|---|
| A nota antecipa o desempenho? | sim, com força moderada: ρ 0,295. Ganha de valor de mercado (0,211) e de minutos (0,175) | 7.600 |
| Ganha da nota externa? | **não** quando o alvo é a própria nota externa (0,444); em produção por 90 não há diferença demonstrada | idem |
| Mudou de liga ou de clube? | há sinal, mais fraco; está por contexto na terceira conferência, seção 6 | seção 6 |
| Mudou de função? | sem amostra suficiente | — |
| Talentos e superavaliados? | as Joias acertam mais que o sorteio, mas boa parte é idade | seção 6 |
| Os motores acertam mais que "jogou mais minutos"? | **nenhum**: o intervalo inclui zero em todos | 2.833 contratações |
| Goleiros? | **sem evidência**: ρ 0,057 com zero no intervalo | 606 |
| Disponibilidade física? | não há dado confiável: distância e velocidade só existem em poucas ligas | — |

São associações e previsões. Nada aqui prova causa.

### E.5 As dimensões estão separadas?

| dimensão | onde aparece | separada? |
|---|---|---|
| Desempenho atual | Rankings, por 90 dentro da função e da liga | sim nos Rankings; **na nota do Scout, junto com o valor de mercado** |
| Potencial | coluna própria, com motivo e confiança | sim |
| Evolução | relatório do jogador e fase recente | em parte |
| Consistência | "regularidade" nos Rankings, com 8 jogos ou mais | sim |
| Contexto competitivo | nível da liga, desempenho contra fortes | sim |
| Adaptação tática | encaixe por função, no Recrutamento | sim |
| Disponibilidade | minutos do ano, lesão do elenco publicado | **não**: quem jogou pouco tem a nota puxada para o típico da liga |
| Risco | só no Recrutamento | em parte |
| Confiança | Rankings, potencial, Recrutamento e coluna "Confiança (%)" do Scout | sim, fora da nota |

**Conclusão:** a nota do Scout é uma nota geral, não uma medida pura de qualidade. A tela mostra os ingredientes e a confiança ao lado, mas um número só esconde a diferença entre "é mediano" e "jogou pouco".
É a pendência TIL-34-P2-07.

### E.6 Proveniência

| o que a missão pede | hoje |
|---|---|
| fonte | por partida e por número individual |
| data de atualização | por partida (`last_synced`) e por fonte |
| data de coleta de cada número | **não existe por número**, só por partida |
| transformação e regra | nas camadas da nota (`overall_calibration.json`) e em `python -m src.tools.por_que_nota` |
| confiança | ver E.5 |
| conflito entre fontes | divergências de placar e de estatística de time são guardadas e mostradas; conflito em número de **jogador** não é guardado (TIL-34-P2-08) |

## F. Testes

### F.1 O que rodei no código final

| suíte | comando | ambiente | resultado |
|---|---|---|---|
| Python completa | `python -m pytest -q` | Linux, Python 3.13, pandas 3.0.5 | 2.330 |
| Python completa | `python -m pytest -q` | Linux, Python 3.11.18, pandas 3.1.2 | 2.330 passaram, 0 falharam |
| Prova fixa do Assistente | `python -m src.intelligence.lab_ai.benchmark` | Python 3.13 | 232 de 232 |
| React | `npm test` em `apps/web` | Node, Vitest | 44 de 44 |
| CI do GitHub | `scout-engine` e `full-regression` (3.11, 3.13, React) | GitHub Actions | verde no `72be1ac` ([51841721302](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51841721302)) |

O CI usa as mesmas versões de Python em máquinas limpas. A tabela por commit está em `docs/RODADA_34_TERCEIRA_CONFERENCIA.md`, item 12.

**O que os testes não cobrem:** Windows com a base de 19 GB; navegador no celular; desempenho sob uso simultâneo; o app React ligado a uma API de verdade. As baterias 8 e 9 do
Assistente precisam de partidas da sua base e não rodam aqui.

### F.2 A lista obrigatória da missão (§14)

| tema | onde está testado |
|---|---|
| Identidade de jogadores, homônimos | `test_r34_identidade_casos_obrigatorios`, `test_r34_fix_{dois_na_mesma_lista,homonimo_*,cadastro_e_jogos}` |
| Normalização Unicode | `test_r34_fix_letras_do_nome`, `test_r34_fix_nome_html` |
| Apelidos | `test_r34_fix_{atleta_duas_grafias,apelido_transferido}` |
| Identificadores cruzados | `test_r34_medir_identidade`, `test_r34_fix_historico_scout` |
| Histórico de clubes, transferências | `test_r34_fix_{transferencia_nao_e_homonimo,liga_do_cadastro,liga_do_clube_anterior,nome_oficial_do_clube,clube_com_dois_nomes}` |
| Empréstimos | `test_r34_fix_contrato_do_clube`, `test_r34_identidade_casos_obrigatorios` |
| Competições (liga × copa) | `test_r34_fix_championship` |
| Partidas duplicadas | `test_r34_fix_{partida_repetida,xg_partida,time_no_jogo}` |
| Competições masculinas e femininas | `test_r34_fix_feminino_no_historico`, `test_day40_r10`, `test_day47_r20` |
| Minutos | `test_r34_terceira_fonte`, `test_r34_fix_{homonimo_minutos,minutos_de_outro,minutos_do_time,por90_medido}` |
| Temporadas | `test_r34_fix_{historico_scout,xg_partida}` |
| Zero × ausente | `test_r34_fix_{cobertura_partida,confrontos_medidos,cartoes_nao_medidos,ppda_medido,xg_dos_lances,xg_nao_medido,lateral_sem_numero}` |
| Proveniência | `test_r29_fontes`, `test_day19_provenance_models_guard`, `test_r34_fix_xg_dos_lances` (aviso de estimativa) |
| Notas | `test_r34_{notas_antes_depois,l4_ancora_rapida}`, `test_r27_overall_base` |
| Pisos de liga | `test_r34_fix_{nivel_da_liga,segunda_divisao}`, `test_r27q` |
| Reprodutibilidade, ranking | `test_r34_fix_{empates,backtest_reproduzivel}` |
| Scout | `test_r34_montagem_ponta_a_ponta`, `test_r34_{comparacao_motores,portas,trava_da_identidade}` |
| Assistente | `test_r34_{chat_contexto,l1_etapas}`, `test_r34_fix_{janela_na_prorrogacao,xg_nao_medido,verificador_relogio}`, prova fixa |
| Comparações externas | `test_r34_terceira_fonte`, `test_r34_backtest_cadastro` |
| Casos extremos | `test_r34_motores_entradas_extremas` |

### F.3 Falhas que aconteceram no caminho

- **CI vermelho de `d6b818d` a `96b3d35`.** Usei uma forma de texto que só o Python 3.13 aceita, e aqui eu testava só no 3.13. Corrigido em `bac78c9`, com um teste que compila todos os arquivos no
  3.11. Desde então rodo as duas versões antes de enviar.
- **CI vermelho em `0340e88`, `de5de53`, `98b4fcd` e `2849675`.** Causas e correções na tabela do item 12 da terceira conferência.

### F.4 Testes antigos que alterei

Quatro arquivos, nenhuma verificação retirada para passar:

| arquivo | o que mudou | por quê |
|---|---|---|
| `test_day47_r20`, `test_r27x_assistant` | a tabela de mentira do teste ganhou temporada, placar e fonte | o código passou a ler essas colunas, que a base real sempre teve |
| `test_r29_auditoria` | o cenário ganhou jogos com números por jogador | "o time jogou e ele não" agora exige partida com números, e não só placar |
| `test_scout_engine` | dois testes de uma função interna viraram dois sobre o resultado na tela, com uma base montada no teste | a função interna foi removida; as mesmas contas seguem conferidas |

## G. Recrutamento

Não mudei o Scout nesta missão além das correções. A ordem pedida era estabilizar antes.

| o que a missão pede | já existe | lacuna | depende de |
|---|---|---|---|
| Qualidade esportiva | nota por função e liga, por 90, consistência, contra fortes, atributos medidos | pressão, jogo sem bola, tomada de decisão | dados de rastreamento, que não existem abertos para as ligas do Scout |
| Potencial | idade, minutos, nível, seleção de base, com motivo e confiança | mudança de função e de liga ao longo da carreira | histórico mais longo |
| Encaixe tático | 42 funções, estilo do time, troca de desenho | dever, características dos companheiros | modelar combinações e validar |
| Necessidade do clube | Raio-X: situação A a D, papéis, sucessão em 3 temporadas, excesso | saída provável de atletas | informação do clube |
| Economia | faixa de preço rotulada, verba, contrato do vínculo atual | salário, custos, revenda | fonte licenciada; hoje aparece "indeterminado" |
| Disponibilidade e aceitação | empréstimo, fluxo de mercado, rivalidade | vontade do atleta e concorrência | não dá para estimar com honestidade; a tela diz isso |
| Recomendação final | quatro dimensões com confiança própria, dados ausentes, alternativas | uma lista só, validada | TIL-34-P1-02 |

**Ordem que recomendo:**

1. **Registrar as sugestões** (P1-02). Sem isso, nenhuma melhoria do Scout pode ser provada.
2. **Fechar P1-01, P1-03 e P1-04**, medindo as notas antes × depois de cada uma.
3. **Explicar antes de unificar:** mostrar, em cada nome, qual motor o indicou e por quê. Os motores fazem perguntas diferentes, e juntar tudo numa lista esconderia isso.
4. **Só depois, uma lista única**, se ela ganhar de "quem jogou mais" em contratações reais. Hoje nada ganha.

**Riscos:** ajustar pesos olhando a lista favorita; confundir idade com potencial (a vantagem das Joias é em boa parte idade); depender da FotMob, fechada desde dezembro.

## H. Pendências

### P0 — bloqueiam confiabilidade ou publicação

Nenhuma P0 de código aberta: a regressão está corrigida.

Falta, por regra sua, a **segunda revisão independente (G10)** antes de qualquer integração.

### P1 — resolver antes de evoluir o Scout

| ID | módulo | problema | evidência | impacto | causa | correção recomendada | critério de aceite | teste |
|---|---|---|---|---|---|---|---|---|
| TIL-34-P1-01 | `overall.league_band` | não ter valor de mercado dá um piso de nota | 2.042 atletas recebem o piso. Se valesse também para quem tem valor, 7.149 subiriam, mediana de 6 pontos ([51830306562](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51830306562)) | ausência de dado vira vantagem; a nota despenca quando o cadastro é achado | regra da rodada 27q, criada para a Série B | trocar o degrau por transição contínua. **Muda notas: decisão sua** | mesma nota, com até 1 ponto de diferença, com e sem valor baixo conhecido | o mesmo atleta com valor ausente e com valor mínimo |
| TIL-34-P1-02 | Scout, 4 motores | nada guarda o que cada motor sugere | a lista final não pode ser refeita no passado | não há como provar qual lista acerta | a fotografia é substituída a cada atualização | registrar data, clube, posição, lista e versão do código | um ano depois, backtest da lista real | a lista registrada é a mostrada na tela |
| TIL-34-P1-03 | `overall.form_adjust` | a fase recente entra depois da referência do dono | Szoboszlai vai de 88 para 90, e você pediu para baixá-lo | contraria um pedido seu | ordem das camadas | aplicar a referência por último. **Muda notas: decisão sua** | nome com referência termina a até 1 ponto dela | caso com referência e boa fase |
| TIL-34-P1-04 | Scout | `clube_valor_total_eur` vazio para todos | 0 de 2,8 milhões nas quatro colunas da bateria | cinco regras caladas | campo não preenchido na montagem | preencher pela soma dos inscritos e medir antes × depois | cobertura ≥ 80% e efeito medido | montagem de ponta a ponta com valor |
| TIL-34-P1-05 | nota de goleiro | não antecipa a temporada seguinte | ρ 0,057, com zero no intervalo | nota de goleiro só descreve | poucos números publicados | avisar na tela; rever o modelo com mais dados | intervalo acima de zero em dois cortes | backtest por função |
| TIL-34-P1-06 | identidade | 787 atletas com minutos e função estão sem nota: 524 jogaram até 90 minutos; dos outros 263, quase todos têm no máximo uma métrica. Com mais de 450 minutos são 11, dez deles goleiros da liga venezuelana | seção C.4 | atleta que joga aparece sem nota | a fonte só publica minutos e gols nessas competições; o 11º é o "Carlos Eduardo" da P2-10 | conferir caso a caso | nenhum atleta com 900+ minutos e função sem motivo escrito | motivo obrigatório na montagem |
| TIL-34-P1-07 | `overall.calibrate` | os pesos da nota são reescolhidos a cada montagem, entre combinações quase empatadas | reputação 60% no `c4b70e5` e 40% no `72be1ac`, com correções pequenas entre os dois; notas que mudam 3+: 12% → 17% | corrigir um dado muda a nota de quem não tem nada com ele | grade sem margem de troca | fixar os pesos, ou só trocar quando a nova combinação ganhar por uma margem; registrar a troca. **Muda notas: decisão sua** | duas montagens com dados 1% diferentes usam os mesmos pesos | montar duas vezes com uma pequena perturbação |

### P2 — melhorias importantes

| ID | módulo | problema | evidência | impacto | causa | correção recomendada | critério de aceite | teste |
|---|---|---|---|---|---|---|---|---|
| TIL-34-P2-01 | `squad/matchups.py` | jogo da ESPN nunca entra nos confrontos | exige `dribbled_past`, que ela não publica | com a FotMob fechada, a janela parou em dezembro | filtro por uma métrica só | aceitar o jogo e medir cada métrica à parte | jogos de 2027 aparecem | time só com ESPN |
| TIL-34-P2-02 | níveis de liga | copas sem nível próprio valem 0,60 | FA Cup 0,60 × Coppa Italia 0,93 | nota de quem joga copa | tabela incompleta | completar a tabela. Muda notas | toda copa europeia com nível | tabela × competições da base |
| TIL-34-P2-03 | recusas do Scout | recusar um jogador esconde o homônimo | chave pelo nome | some um candidato válido | recusa sem o id da pessoa | gravar o `pid` | homônimo continua visível | dois homônimos, um recusado |
| TIL-34-P2-04 | apelidos | a grafia não guarda de que fonte veio | `grafias` é só texto | difícil auditar uma junção | formato antigo | guardar fonte e prova | toda grafia com fonte | montagem de ponta a ponta |
| TIL-34-P2-05 | clubes homônimos | "Santos" nos jogos é Santos FC e Santos Laguna | 21 atletas | liga ou país errado para eles | a fonte escreve igual | separar pelo país da competição | nenhum elenco misturado | dois Santos na mesma base |
| TIL-34-P2-06 | validação | um corte só para as notas | a base começa em dezembro de 2023 | não dá para saber se o resultado se repete | histórico curto | repetir em julho de 2027 | mesmo sinal em dois cortes | — |
| TIL-34-P2-07 | nota do Scout | um número mistura qualidade e quantidade de jogos | `standardize` puxa quem jogou pouco para o típico da liga | "é mediano" e "jogou pouco" parecem iguais | desenho da nota | mostrar a nota com faixa pela amostra, como nos Rankings | todo nome com menos de 900 minutos traz a faixa | mesmo atleta com 200 e com 2.000 minutos |
| TIL-34-P2-08 | base de dados | conflito entre fontes em número de jogador não é guardado | `source_divergences` cobre placar e time | não dá para auditar qual fonte valeu | a consolidação escolhe a mais completa e descarta a outra | gravar as duas quando diferem além da tolerância | conflito visível na página do jogador | duas fontes, minutos diferentes |
| TIL-34-P2-10 | `sources/espn.py`, `ingest_core` | o mesmo atleta com dois nomes na mesma partida da ESPN | 302 atuações, 83 nomes, 288 jogos ([51839232827](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51839232827)) | aparece no elenco alguém que não existe, sem nota | a ESPN muda o nome de exibição entre a coleta da súmula e a dos números detalhados | na coleta, casar pelo número da camisa, que a escalação da ESPN sempre traz; o que já está gravado precisa de reparo na base, com backup e restauração testada | nenhuma atuação da ESPN com nome fora da escalação completa | súmula com um nome, ficha com outro, mesma camisa |

### P3 — melhorias futuras

| ID | módulo | problema | evidência | impacto | causa | correção recomendada | critério de aceite | teste |
|---|---|---|---|---|---|---|---|---|
| TIL-34-P3-01 | `ROLE_METRICS["GK"]` | usa métrica que nenhuma fonte publica | gols sofridos por 90 | peso morto de 0,15 | lista antiga | trocar por gols evitados. Muda notas | toda métrica existe na base | lista × chaves da base |
| TIL-34-P3-02 | sondagem de cobertura | nomes empatados mudam de ordem | [51829034597](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51829034597) × [51831942001](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51831942001) | nenhum número muda | ordenação sem desempate | usar `rank_by` | relatório idêntico em dois processadores | entrada embaralhada |
| TIL-34-P3-03 | `gender.women_only_players` | cache não distingue a base | leitura do código | só afeta quem troca de base no mesmo processo | chave do cache | incluir o caminho da base | duas bases, duas listas | duas bases no mesmo processo |
| TIL-34-P3-04 | dados | falta clube formador e início de vínculo | nenhuma fonte aberta traz | o Scout não usa | limite das fontes | mostrar "desconhecido" | — | — |
| TIL-34-P3-05 | faixas de id | ids novos da FotMob entram na faixa reservada ao SkillCorner (13 bilhões) | `13000024308` é um jogo da FotMob | nenhum hoje; risco de colisão no futuro | a FotMob passou de 1 bilhão de ids | faixa própria maior | nenhum id em duas fontes | faixa × fonte |

## I. Recomendação

**APROVADO PARA REVISÃO HUMANA**

- A regressão que motivou a missão está explicada, corrigida e com trava no próprio app.
- Os testes e o CI estão verdes, e uma fonte independente confirma os minutos.
- **Não recomendo integrar antes de duas coisas:** a segunda revisão independente e a sua decisão sobre os pesos da nota (TIL-34-P1-07).

Isto não autoriza publicar nem juntar à `main`. A decisão é sua.

## J. Critérios de aceite da missão (§15)

"Atendido" quer dizer: há prova na base real **e** teste que falhava antes. Fora disso está "parcial" ou "pendente".

| critério | situação | prova | o que falta |
|---|---|---|---|
| Regressão explicada e corrigida | **atendido** | seção C: 568 → 24 repetidas, 659 → 82 notas perdidas | — |
| Identidade protegida contra homônimos | **parcial** | 0,6% de ligações erradas; casos obrigatórios em teste; etapa quebrada recusa a fotografia | 37,5% das pessoas com jogos não têm cadastro ligado; 24 pares ainda por conferir |
| Nomes internacionais preservados | **atendido** | ı ł ø ß ç ñ ğ ş e as demais em teste; o nome publicado não é alterado | "Müller" × "Mueller" só casa no mesmo clube |
| Histórico de clube não contamina o presente | **atendido** | liga, país, valor do elenco e contrato vêm do clube dos jogos | 21 atletas do "Santos" com dois clubes (P2-05) |
| Empréstimos representados | **parcial** | 1.258 em andamento; vínculo do dono separado | data de início não existe na base |
| Partidas não contadas duas vezes | **atendido** | 64.836 registros viram 48.130 partidas; contagem dobrada na terceira fonte: 13,6% → 0,7% | os 0,7% são quase todos homônimos de outro clube |
| Feminino e masculino separados | **atendido** | 1.835 jogadoras no histórico → 4; no mercado, 6 com nota → 0 | um homem com id repetido na fonte |
| Zero e ausência diferenciados | **parcial** | seção D.4, 9 correções com teste | a ausência de valor de mercado ainda dá vantagem (P1-01) |
| Notas explicáveis | **atendido** | conta de cada ingrediente, peso e camada; os três casos na seção E.2 | — |
| Fontes rastreáveis | **parcial** | fonte e data por partida | data por número e conflito entre fontes por jogador (P2-08) |
| Resultados reproduzíveis | **atendido** | bateria dos motores idêntica num Intel e num AMD; validação idêntica em duas execuções | ordem de nomes empatados na sondagem de cobertura (P3-02) |
| Testes cobrem os defeitos | **atendido** | cada correção tem teste que falhava antes; número na seção F | — |
| Validação sem afirmação além da prova | **atendido** | intervalos em tudo; resultados negativos em E.4 | só um corte no tempo (P2-06) |
| Sem regressão conhecida sem documentação | **atendido** | seções C e H | — |
| Comportamento do Scout documentado | **atendido** | seção 2 (mapa), seção E, terceira conferência | — |

## 2. Mapa técnico

FONTE → IDENTIDADE → CONSOLIDAÇÃO → HISTÓRICO → ESTATÍSTICAS → MODELO → NOTA → RANKING → DECISÃO

| etapa | entra | o que acontece (código) | sai | onde pode perder ou errar | sem dado | testes |
|---|---|---|---|---|---|---|
| Fonte | JSON da ESPN, FotMob, StatsBomb, Wyscout, OpenPlay; parquet do Transfermarkt | conectores em `src/data_hub/sources/*`; lake em `src/data_lake/` | `matches`, `match_player_stats`, `match_lineups`, `fotmob_rosters`, `espn_rosters`, `tm_*` | FotMob fechada desde 12/2026 (HTTP 401): a base dela envelhece; a FotMob não escreve o zero; a ESPN publica menos números por jogador | chave ausente no JSON | `test_r28h_espn_core`, `test_r28i_espn_contrato`; respostas reais em `tests/fixtures/espn_core` |
| Identidade | nome publicado, clube, nascimento, país, posição, ids | nome comum: `ids.player_core/team_core`; grafias do mesmo atleta: `same_match.athlete_names` (veto de `Lists`); pessoa: `engine.assign_person_ids`; cadastro × pessoa: `engine.match_market_to_history` | `pid`, `core_nome`, `grafias`, linha do cadastro ligada | homônimo sem data dos dois lados; apelido igual ao nome de outro; as grafias não guardam de que fonte vieram | sem prova: ficam duas linhas | `test_r34_identidade_casos_obrigatorios`, `test_r34_fix_{letras,apelido,cadastro_e_jogos,dois_na_mesma_lista}*` |
| Consolidação | partidas e atuações de várias fontes | a mesma partida: `same_match.links/groups/twins`; o time de cada atleta pelo lado do jogo: `match_sides.match_sides`; uma fonte por partida: `same_match.one_source` | uma linha por atleta e partida, com a fonte que mediu mais | partidas de placar igual contra o mesmo rival no mesmo dia (raro; ficam separadas se a competição difere) | placar ausente não liga nem separa | `test_r34_fix_{partida_repetida,time_no_jogo,xg_partida}*` |
| Histórico | atuações dos últimos 5 anos, só masculino, sem seleção de base | `engine.load_player_history` | totais de carreira, do ano e por temporada | atleta só com minutos nulos não entra | minutos nulos ≠ 0 | `test_r34_fix_historico_scout*` |
| Estatísticas | JSON de cada atuação | o que a partida mediu: `measured.measured`; por 90: `measured.per90`; porcentagens: `measured.together` | por 90, %, peso no tempo | cobertura desigual por fonte e liga | taxa só com metade dos minutos medidos ou 900 min | `test_r34_fix_{por90_medido,cobertura_partida,aproveitamento,por90_nas_telas,confrontos_medidos}*` |
| Modelo dos Rankings | atuações de 400 dias | `evaluation.aggregate/evaluate/league_model` | desempenho por 90 na função, nota entre ligas | nível de liga estimado onde poucos atletas ligam as réguas | métrica não medida fica fora da nota | `test_r34_fix_{posicoes_espn,segunda_divisao,nivel_da_liga}*` |
| Nota do Scout | mercado + Rankings + valor + nota FotMob | `overall.finalize_overall`: modelo → ajuste do Brasil → faixa da liga → base → âncora das referências → fase recente | `qualidade`, `potencial`, camadas em `overall_calibration.json` | as referências do dono puxam a régua; a faixa da liga tem um degrau (só vale sem valor de mercado) | sem minutos no ano = sem nota | `test_r34_l4_ancora_rapida`, `test_r27_overall_base`, `test_player_identity_chat_overall` |
| Ranking | mercado com nota | ordem declarada no empate: `ordering.rank_by` | listas iguais em qualquer computador | — | sem nota vai para o fim | `test_r34_fix_empates*` |
| Decisão | clube comprador, elenco, verba, desejo | Raio-X (`recruitment/opportunities`), Top 5 (`engine.recommend`), Recrutamento (`recruitment/decide`), Joias (`engine.young_gems`); contrato do vínculo de hoje: `engine.own_contract` | sugestões com motivo e faixa | taxa, salário e aceitação são estimativas ou "indeterminado" | contrato, idade ou minutos desconhecidos aparecem como lacuna | `test_r34_{portas,comparacao_motores,nucleo}*`, `test_r34_fix_contrato_do_clube` |

A fotografia do Scout (`snapshot.build_universe`) passa por estas etapas em ordem fixa e fica guardada; as telas leem a fotografia. As notas dos
Rankings saem à parte (`evaluation.build`) e entram na fotografia.
