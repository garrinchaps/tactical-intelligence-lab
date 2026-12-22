# Rodada 28v — área tática (Mesa §20, caso Barcelona × Espanyol)

Base: `claude/r28v-integracao` (9e6e200), ramo `worktree-agent-af3c0ff7de50e7b92`. Os testes novos ficam em
`tests/test_r28v_tatico.py` (29 testes). Todos foram rodados duas vezes: contra uma cópia do código da base
(`git archive 9e6e200 src`), onde os **29 falham**, e contra o código novo, onde os **29 passam**. Muitos falham na
base porque a função nova não existia (`coverage`, `by_player`, `filter_by_lineup`, `render_win_block`…). Os que
mostram o defeito de COMPORTAMENTO estão marcados abaixo com "falha por comportamento".

Nada aqui usa a base real: são bases temporárias (`tmp_path`), uma régua geral sintética injetada no teste e uma
fixture HTML com dados fictícios para os prints. A base de desenvolvimento não tem jogos FotMob com números por
jogador, então **não houve print da tela real** (ver "O que não foi validado").

## Vereditos

| Ticket | Veredito |
|---|---|
| TIL-VULN-091 cobertura por número | CONFIRMADA |
| TIL-VULN-092 universo da régua | CONFIRMADA (+ nova descoberta: a régua é de ATUAÇÕES) |
| TIL-VULN-093 identidade | CONFIRMADA |
| TIL-DATA-097 "média" que é mediana | CONFIRMADA (+ o time entrava na própria referência, duas vezes) |
| TIL-VULN-094 chão × alto | CONFIRMADA |
| TIL-VULN-095 contra-ataque ≠ linha alta | CONFIRMADA |
| TIL-VULN-096 chute de fora ≠ volante não encurta | CONFIRMADA |
| TIL-MODEL-098 composição dos gols | CONFIRMADA |
| TIL-PLAN-099 hipóteses testáveis | PARCIALMENTE CONFIRMADA (o filtro por escalação já existia; faltavam o 2×1 dependente e as 6 partes) |
| TIL-VULN-090 gravidade → prioridade | CONFIRMADA |
| TIL-VULN-089 um cartão por jogador | CONFIRMADA |
| TIL-UX-088 buraco ao lado do campo | CONFIRMADA |

---

### TIL-VULN-091 — cobertura de cada número

- **Evidência (base):** `vulnerabilities._player_season` (9e6e200, l. 56–103).
  - O denominador `mk[k]` somava só os minutos dos jogos em que o jogador TINHA a chave.
  - A FotMob omite o número que deu zero. Exemplo: um zagueiro driblado 3 vezes em 2 jogos e 0 em outros 4 aparecia
    com 3,0 por 90, quando o certo é 1,0.
  - O texto do cartão usava `jogos`/`minutos` totais: "visto nos 8 jogos, 720 min", mesmo com o número medido em só
    3 deles.
- **Mudança:**
  - O número conta como MEDIDO num jogo quando algum companheiro do mesmo time tem a chave naquele jogo. Se ele não
    tem, vale 0 (regra do projeto, `PHYSICAL_KEYS`). Se ninguém tem, o jogo sai do denominador.
  - Cada número guarda `cob` = {jogos, minutos, ações, jogos com registro}.
  - `coverage()` e `coverage_text()` escrevem "medido em 3 de 8 jogos (270 min) — cobertura parcial · 12 dribles
    sofridos" ou "medido nos 8 jogos dele (720 min)".
  - `_confidence()` dá baixa/média/alta por minutos ou ações e baixa um nível com cobertura parcial.
- **Testes:**
  - `test_091_numero_medido_em_3_de_8_jogos` (falha por comportamento);
  - `test_091_jogo_medido_sem_o_numero_dele_conta_zero` (3,0 → 1,0);
  - `test_091_sem_medicao_nao_vira_zero`.

### TIL-VULN-092 — universo da régua

- **Evidência:** `rating_box.build_reference` (9e6e200, l. 108).
  - Pega as 400 partidas FotMob mais recentes e guarda uma linha por ATUAÇÃO (um jogo de ≥ 30 min).
  - Não registra fonte, datas, competições nem N.
  - O cartão dizia "mais que 92% dos zagueiros" sem dizer de quem.
- **Mudança:**
  1. `build_reference` grava `rating_box_reference.meta.json` ao lado (fonte, unidade "atuação", mínimo de minutos,
     N por função, datas, competições). Também foram criados `describe_reference` e `reference_meta`. Uma régua
     antiga sem ficha recebe a ficha pelo conteúdo e o aviso "refaça com `python -m src.analytics.rating_box
     --referencia 400`".
  2. A régua nova é a régua DA COMPETIÇÃO (`context_cohort`):
     - temporadas de jogadores de OUTROS times das mesmas competições dos jogos do rival;
     - janela que começa 120 dias antes do 1º jogo do recorte;
     - ≥ 270 min por jogador e ≥ 15 jogadores na função.
     Faltando amostra, usa a régua geral **rotulada** ("régua geral: N atuações de zagueiros (um jogo de ≥ 30 min
     cada) da FotMob, K competições misturadas, datas…").
  3. `reference_label`, `regua_caption` e o rodapé "Comparado com: …" em cada cartão mostram a régua usada.
- **Testes:** `test_092_regua_da_mesma_competicao_com_15_jogadores`, `test_092_regua_geral_rotulada_quando_falta_amostra`
  e `test_092_ficha_da_regua_geral`.
- **Comparação por nível** (régua da competição × régua geral): feita quando há 15+ jogadores na função. Com menos,
  vale a régua geral, e o cartão diz isso.

### TIL-VULN-093 — identidade

- **Evidência:** `ps.groupby("player_name")` (9e6e200, l. 79). Dois "Gabriel" do mesmo elenco viravam uma linha, e um
  atleta transferido ficava misturado.
- **Mudança:** a identidade agora é:
  - `fm:<id da FotMob>`;
  - para quem não tem id, o id único do mesmo nome no mesmo clube;
  - senão `nm:<clube>|<nome>`.
  A escalação (posição) é ligada pela identidade: (jogo, time, nome) ou candidato único. Homônimos ficam marcados
  (`homonimo`). As fichas consolidadas usam `pid` (`test_089_homonimos_nao_viram_a_mesma_ficha`).
- **Testes:**
  - `test_093_homonimos_do_mesmo_clube_ficam_separados`;
  - `test_093_homonimos_de_times_diferentes_e_atleta_transferido` (mesmo id em dois clubes = 1 pessoa com 6 jogos;
    "Pedro" de dois times = 2 linhas).

### TIL-DATA-097 — mediana escrita como "média"

- **Evidência:** `team_report.strengths_weaknesses` (9e6e200, l. 86–92).
  - Calculava `np.median(list(others) + [x])` e escrevia "(média …)".
  - `others` vinha de `_team_avgs`, que INCLUI o próprio time. Ele entrava duas vezes: a média dele na competição e o
    recorte.
  - Não dizia quantos times nem de quando.
- **Mudança:**
  - O próprio time sai da referência, que fica limitada à janela de datas do recorte (120 dias antes do 1º jogo até o
    último).
  - O texto diz "mediana dos outros N times", e o item traz `mediana`, `n_times` e `referencia: "mediana"`. O campo
    `media` continua, com o mesmo valor, por compatibilidade.
  - O retorno ganha `referencia` (N, jogos, datas, temporadas) e `recorte`.
  - `team_report_view.reference_note` mostra isso, e a legenda da página trocou "média" por "mediana".
- **Teste:** `test_097_referencia_e_mediana_sem_o_proprio_time`, com distribuição assimétrica (um time com xG 4,0),
  confere a mediana sem o próprio time, "8 outros times" e "de 9".

### TIL-VULN-094 — duelo no chão × no alto

- **Evidência:**
  - `matchups.DIMENSIONS` (9e6e200, l. 52) tinha o título "Duelo físico no chão", mas usava `duel_pct`, que é o total
    de duelos.
  - `advice.DEF_FLAWS["duel_pct"]` dizia "perde duelos no chão".
  - Em `vuln_view.READING`, "duelos" virava "perde no corpo a corpo".
  - A FotMob publica `ground_duels_won(_total)`, que `matchups.KEYS` já lia como `gd_w`/`gd_t` sem usar.
- **Mudança:**
  - `gd_pct` só com ≥ 10 disputas no chão (`matchups._ground`).
  - O confronto "Duelo no chão" usa `gd_pct`; sem esse número, vira "Duelos (chão e alto somados)" com a dica de
    conferir no vídeo (`DUEL_TOTAL`).
  - No diagnóstico do rival: com ≥ 15 disputas no chão aparece "perde muitos duelos no chão"; senão, "perde muitos
    duelos (chão e alto somados)".
  - `advice` separa as duas falhas e não repete o total quando há o número do chão.
  - O chão nunca é calculado como total − alto.
- **Testes:** `test_094_duelo_no_chao_so_com_o_numero_do_chao` (os dois sentidos: perde no alto e ganha no chão;
  perde no chão e ganha no alto) e `test_094_confronto_sem_numero_do_chao_nao_diz_no_chao`.

### TIL-VULN-095 — contra-ataque não prova "linha alta / sem cobertura"

- **Evidência:**
  - `vuln_view.READING` (9e6e200, l. 123): "a linha fica alta e sem cobertura depois da perda".
  - `vulnerabilities` (l. 282–285): "atacar a linha adiantada" e `fb["xg"].sum()`, que dá 0,00 quando a fonte não tem
    xG (narração ESPN).
- **Mudança:**
  - A evidência agora é: chutes classificados pela fonte como contra-ataque, % do total, xG total e por chute (ou "xG
    não medido"), no alvo, bloqueados (ou "bloqueios não separados pela fonte") e gols (`_shot_bits`).
  - Leitura: "o rival finalizou depois de roubar a bola deles — o mapa não mostra a altura da linha nem quem faltou na
    cobertura".
  - No vídeo: onde recuperou, quantos defensores ficaram atrás e qual corredor ficou livre.
- **Testes:** `test_095_contra_ataque_nao_afirma_linha_alta` e `test_095_sem_xg_na_fonte_e_nao_medido_nunca_zero`.

### TIL-VULN-096 — chute de fora não prova "volante não encurta"

- **Evidência:** `vulnerabilities` (9e6e200, l. 292) dizia "o volante deles não encurta", e `vuln_view` (l. 125)
  repetia.
- **Mudança:**
  - Título "Deixa chutar de fora da área", com evidência de volume, %, xG total e por chute, no alvo, bloqueados e
    gols.
  - Ideia: chute de média distância como OPÇÃO com o receptor livre e de frente.
  - "Se o volante encurta" passou a ser o que se confere no vídeo.
  - No confronto de estilo, "Chute de fora" ganhou a mesma condição.
- **Teste:** `test_096_chute_de_fora_nao_culpa_o_volante`.

### TIL-MODEL-098 — composição dos gols ≠ fragilidade

- **Evidência:** `matchups.shot_findings` (9e6e200, l. 504–560). "60% dos gols sofridos foram de contra-ataque"
  virava "claro"/"FORÇAR", sem saber quantas chances houve naquela situação.
- **Mudança:**
  - A base de gols (`_goal_base`, cache `goal_base_v2.pkl`) ganhou o DENOMINADOR: chutes e xG por situação por
    time-jogo, numa consulta agregada.
  - `situation_rates` calcula chutes e xG cedidos por jogo na situação contra o normal.
  - Só vira "claro"/FORÇAR quando chutes ≥ 6, chutes por jogo ≥ 1,3× o normal e xG por jogo ≥ 1,3× o normal (quando
    há xG).
  - Fora disso, o título é "Gols sofridos: composição (…)", o nível é "indício (composição dos gols)" e a ação começa
    com "OBSERVAR".
  - A composição vai para o fim da lista e NÃO entra no plano de jogo (`game_plan`). Os "gols deles" também viraram
    composição.
- **Testes:**
  - `test_098_composicao_dos_gols_sem_mais_chances_e_so_indicio`;
  - `test_098_com_mais_chances_e_xg_cedidos_vira_claro`;
  - `test_098_composicao_nao_vira_ordem_no_plano`.
- Cabeceio fica sempre descritivo: não há denominador agregado de cabeceios por situação.

### TIL-PLAN-099 — cada ideia como hipótese testável

- **Evidência:** os cartões tinham evidência + "como explorar" + uma frase de vídeo (só algumas). O filtro por
  escalação já existia (`vuln_view.render(lineup=, out=)`, rodada 14), mas o 2×1 que dependia de um jogador fora
  continuava no outro cartão.
- **Mudança:**
  - `vulnerabilities.PLAYBOOK` dá a cada tipo de sinal: leitura, quando usar (a condição), risco e o que conferir no
    vídeo.
  - O cartão mostra 6 linhas: o que os números mostram, leitura, ideia para o jogo (a testar), quando usar, risco e
    vídeo.
  - `filter_by_lineup` tira o sinal de quem não está na provável/oficial e apaga o plano combinado que dependia dele
    (`depende_de`).
  - O "zagueiro baixo" depende do NOSSO atacante.
  - `game_plan.plan_text` ganhou "🔍 Antes de seguir o plano" (condição "se X não começar, esta parte cai", risco e
    vídeo), e as "3 ordens" viraram "3 ideias (a testar)".
  - Em `patterns`: risco de transição em "encher a área" e a nota "preventivo pelo estilo médio" na pressão na saída.
- **Testes:**
  - `test_099_cada_sinal_tem_leitura_condicao_risco_video`;
  - `test_099_recomendacao_some_sem_o_alvo_no_xi`;
  - `test_099_plano_diz_condicao_risco_e_video`.

### TIL-VULN-090 — "gravidade" → "prioridade do sinal"

- **Mudança:**
  - O campo `prioridade` vem com o alias `gravidade`, porque `genetic._rules` e o desenho do campo usam esse nome.
  - O cartão diz "prioridade do sinal N", com dica no mouse "índice para ordenar a lista; não é probabilidade".
  - A confiança aparece em cada linha de evidência, e a amostra fica entre parênteses.
  - Nota fixa (`PRIORITY_NOTE`) ao lado do campo.
  - A ordem entre categorias é só pela prioridade (`by_player`).
- **Testes:** `test_090_prioridade_nao_e_gravidade_e_confianca_separada` e `test_090_ordem_pela_prioridade_entre_categorias`.

### TIL-VULN-089 — um cartão por jogador

- **Evidência:** `personalize` (9e6e200, l. 160–170) somava +6 de gravidade por combinação e colava "Ele também…" em
  cada cartão. O mesmo zagueiro ocupava 3 cartões com prioridades infladas, contando os mesmos lances como falhas
  independentes.
- **Mudança:**
  - `personalize` não mexe mais na prioridade nem escreve "Ele também".
  - `by_player` (função pura, só na tela) junta os sinais do mesmo `pid` numa ficha: título "Nome (função)", uma linha
    por evidência (cada uma com amostra e confiança), prioridade = a MAIOR (nunca a soma), um plano só e a nota "podem
    estar ligados… contam como um alvo".
  - A lista `achados` continua plana na saída de `team_vulnerabilities`, porque o algoritmo genético depende dela.
- **Teste:** `test_089_uma_ficha_por_jogador_sem_somar_prioridade`.

### TIL-UX-088 — buraco ao lado do campo

- **Evidência:**
  - `pages/squad.py` (9e6e200, l. 892): `st.columns([1.05, 1])` com o campo de 640 px à esquerda e até 6 cartões +
    3 de estilo empilhados à direita. Com 1 cartão sobrava um buraco do tamanho do campo; com 8, um buraco embaixo do
    campo.
  - `vuln_view.render`: o mesmo, com `st.columns([1, 1.25])`.
- **Mudança** (`matchday_view.render_win_block`, `grid_rows`, `per_row_for`; `vuln_view.render`, `cards_html`,
  `grid_html`, `index_html`):
  - 1ª faixa: o campo COMPACTO (380 px, margem lateral maior para o nome da ponta não ser cortado) com o plano de jogo
    ou o resumo numerado ao lado.
  - Depois, os cartões em grade de largura inteira: 1 por linha com 1 cartão, 2 com 2 ou 4, 3 nos demais casos.
  - No "Onde atacar", grade CSS `auto-fit minmax(min(100%,340px),1fr)` (1 cartão ocupa a largura).
  - No celular, uma coluna.
- **Testes:** `test_088_cartoes_fora_da_coluna_do_campo[1|3|6|8]` (nenhum cartão dentro da coluna do campo) e
  `test_088_grade_html_responsiva`.
- **Prints** (fixture HTML com dados fictícios; antes = código de 9e6e200, depois = este ramo), em
  `docs/evidencias/r28v/tatico_{antes|depois}_{1,3,6,8}cartoes_{largura}px.png`:
  - 1440 e 390 px para 1, 3 e 8 cartões;
  - 1440, 1024, 768, 390 e 360 px para 6 cartões.
  - Nenhuma largura teve rolagem horizontal (scrollWidth = largura da janela).
  - No "antes", o campo do "Onde atacar" aparece com o mesmo desenho HTML do pré-jogo, no lugar do gráfico plotly: a
    fixture não sobe o Streamlit.

---

## Testes rodados (números reais)

- `tests/test_r28v_tatico.py`: **29 passaram** neste ramo; **29 falharam** na cópia do código de 9e6e200 (mesmo
  arquivo de testes).
- Área (18 arquivos que tocam vulnerabilidades, confrontos, plano, relatório do time, campinho, identidade):
  **299 passaram** (a 1ª rodada achou 2 falhas no MEU teste — o `chdir` vinha antes de abrir a base temporária;
  corrigido, 29/29 de novo).
- Suíte inteira, uma vez: `python -m pytest -q -p no:cacheprovider -x -W error::pandas.errors.Pandas4Warning` →
  **1.134 passed, 30 warnings em 1.023,89 s (17 min 03 s)** — mais lenta que o normal porque outras 2 suítes de
  outros agentes rodavam ao mesmo tempo na máquina.
- Assistente não foi tocado; mesmo assim `python -m src.intelligence.lab_ai.benchmark` → **232/232**.
- As 4 conferências de segurança voltaram vazias antes de cada commit; nada foi gravado em `data/` (o arquivo de cache
  que um teste meu criou em `data/processed/` na 1ª versão foi apagado e o teste passou a rodar em `tmp_path`).
- pyflakes: os 5 avisos dos arquivos tocados já existiam em 9e6e200.

## Commits

| SHA | Tickets |
|---|---|
| e411ee1 | TIL-DATA-097 |
| 14868b0 | TIL-VULN-089/090/091/092/093/095/096/099 (leitura do rival; inclui a grade do "Onde atacar", parte do 088) |
| 90fa070 | TIL-VULN-094, TIL-MODEL-098, TIL-PLAN-099 (confrontos, advice, padrões, plano) |
| 4f3d569 | TIL-UX-088 ("Onde ganhar o jogo" + prints) |
| 570173f | testes (29) |
| (este) | relatório |

## Arquivo fora da minha lista

`src/ui/pages/squad.py` (mínimo):
- As ~30 linhas do bloco "Onde ganhar o jogo" viraram uma chamada a `MV.render_win_block`.
- O texto do plano continua calculado ali.
- Os 👍/👎 (`_brain_buttons`) são passados como função.
- Nada mais mudou na página.

## Riscos e como reverter

- `team_vulnerabilities` mudou o formato do achado. Entram `tipo`, `pid`, `prioridade`, `confianca`, `regua`,
  `leitura`, `quando`, `risco` e `video`. `gravidade` continua, igual à prioridade.
- O cache em disco de `_findings` ganhou a chave `schema="r28v"`, então os achados antigos não são reaproveitados.
- A régua da competição faz uma consulta a mais (até 400 jogos das mesmas competições) por rival. No PC, medir o
  tempo do "Onde atacar".
- `_goal_base` faz uma consulta agregada em `match_shots` inteira (GROUP BY situação), uma vez por versão do
  catálogo, com cache em disco `data/processed/goal_base_v2.pkl`.
- Títulos mudaram. O genético procura trechos de texto, e todos foram mantidos: "driblado", "desarma pouco", "perde
  muitos duelos", "quase não defende", "aéreo", "cruzamentos", "contra-ataque", "chutar de fora", "saída de bola",
  "chutes pelo lado".
- Reverter: `git revert` dos commits deste ramo. Os arquivos dos tickets são independentes; o de layout (088) pode
  ser revertido sozinho.

## Decisões para o Matheus

1. **`merge_same_defender`** (rodada 25) junta os duelos contra o MESMO defensor e PROMOVE a "escancarado" (+0,5 ×
   score). É o mesmo problema do 089 nos confrontos: números correlacionados somados. Não mexi, porque um teste antigo
   (`test_day52_r25`) exige esse comportamento. Sugestão: manter a junção e tirar a promoção.
2. **A régua geral do `rating_box`** é de atuações, e `indicators` devolve vazio quando a chave falta. Os zeros
   omitidos saem da régua, que fica mais "exigente". Não mudei porque mexe nas notas do app inteiro. Sugestão: medir o
   efeito antes.
3. **Cortes da régua da competição** (15 jogadores, 270 min, 120 dias antes) e **de composição** (≥ 6 chutes, 1,3×):
   são regras declaradas, não calibradas.
4. **Saída de bola:** os cortes de 80% (zagueiro) e 70% (goleiro) continuam. O título agora é "a observar", porque a
   pressão não é medida.

## O que não foi validado

- A tela real com jogos FotMob: a base de desenvolvimento não tem números por jogador. Os prints são da fixture HTML.
- O tempo das consultas novas numa base de 19 GB.
- O caso Barcelona × Espanyol em si (Hartman, Raphinha): não há esses jogos aqui.

## Respostas às 8 perguntas da §20.8

1. **Jogos e minutos de cada métrica:** cada número tem jogos, minutos e ações em que foi MEDIDO (jogo medido = algum
   companheiro tem a chave). A tela escreve "medido em X de Y jogos (M min) — cobertura parcial · N ações".
2. **Universo do percentil:**
   - 1º: temporadas de jogadores de outros times das mesmas competições, na mesma janela, ≥ 270 min, ≥ 15 na função.
   - Senão: a régua geral (atuações FotMob de ≥ 30 min, competições misturadas), rotulada no cartão e no rodapé, com
     datas e N da ficha `.meta.json`.
3. **Identidade canônica:** id da FotMob → id único do mesmo nome no clube → "clube|nome". Homônimos nunca se juntam
   pelo nome.
4. **Chão × alto:** chão só com `ground_duels_won(_total)` (≥ 10–15 disputas); sem ele, "chão e alto somados". O alto
   vem de `aerials_won(_total)`. Nunca total − alto.
5. **Linha alta:** nenhuma fonte aberta mede (precisa de tracking ou coordenadas de todos). O sistema diz o que mede —
   chutes de contra-ataque, xG, no alvo, gols — e manda conferir no vídeo.
6. **Média ou mediana:** mediana das médias por jogo dos OUTROS times, mesma(s) competição(ões) e janela; o texto diz
   "mediana" e o N.
7. **Plano quando falta dado:**
   - sinal de quem não joga sai, e o 2×1 que dependia dele cai;
   - xG ausente = "não medido";
   - composição de gols = "observar", fora do plano;
   - sem o número do chão = duelo dito como total;
   - régua sem amostra = régua geral rotulada.
8. **Testes e prints do layout:** `test_088_*` com 1, 3, 6 e 8 cartões; prints em `docs/evidencias/r28v/` em 5
   larguras, sem rolagem horizontal.

## Descobertas novas

- **NOVA DESCOBERTA — a régua geral é de ATUAÇÕES**, não de temporadas: "mais que 92% dos zagueiros" comparava a
  temporada do jogador com jogos avulsos de zagueiros de competições misturadas (a dispersão de um jogo é bem maior).
- **NOVA DESCOBERTA — viés do zero omitido na régua:** `rating_box.indicators` devolve vazio quando a chave falta, e
  na FotMob isso quer dizer 0. Os zeros saem da régua (decisão 2).
- **NOVA DESCOBERTA — xG somado como 0,00** quando o mapa vem da narração da ESPN (sem xG): o cartão de contra-ataque
  mostrava "xG 0,00". Agora diz "xG não medido".
- **NOVA DESCOBERTA — o time na própria referência** (097), contado duas vezes.
- **NOVA DESCOBERTA — `personalize` inflava a prioridade** (+6 por combinação) de números do mesmo atleta.
- O algoritmo genético depende de trechos dos títulos dos achados: mudanças de texto precisam manter esses trechos.
- Testes de `shot_findings` gravavam o cache em `data/processed/` da pasta corrente. O teste novo roda em `tmp_path`;
  os antigos não chamam essa função.
