# Rodada 29 — Auditoria adversarial (Agente 13)

Ramo auditado: `origin/claude/r29-integracao` (fc2d24d). Correções no ramo local `auditoria` (commits f1e8342,
be4e4c4, o da vitrine, 27f44c6 e o do corte da pré-seleção). Testes de regressão em `tests/test_r29_auditoria.py`.
Cada um deles **falhou no código anterior** à correção: conferido trocando o arquivo pela versão do pai e rodando de
novo. Testes rodados: `tests/test_r29_*.py`, `test_r27y_site_licenses.py`, `test_r28v_scout.py`, `test_scout_votes.py`
e `test_day47_r20.py`, todos verdes (212 + 10 novos). A suíte inteira não foi rodada aqui: outra execução cuida dela.

Legenda: **OK** = conferido, sem falha · **FALHA corrigida** · **FALHA aberta** · **NÃO VERIFICÁVEL** daqui.

## Recrutamento (`src/recruitment/`)

| Pergunta | Veredito | Evidência |
|---|---|---|
| Recomenda jogador sem dados? | OK | Sem overall ou com menos de 90 min = "sem base" e fora do ranking (`decide.py:247`). Teste: `test_sem_estatisticas_nao_e_recomendado`. |
| O índice sobe quando a amostra diminui? | **FALHA corrigida** | Um atacante com números ruins e overall 75, de 3.000 para 150 min: Qualidade foi de 56,5 para 65,5, Tática de 50,5 para 70,0 e o índice de 58,9 para 72,2. No objetivo "desenvolvimento" ele subiu do 40º para o 9º lugar e continuou "recomendável" com 150 min. Duas causas. (1) O encolhimento para 50 premiava quem vai mal. Agora é assimétrico: `dimensions.py:107` e `_conservative_fit` em `:127` (vale o menor entre o encaixe encolhido e o encaixe sem encolhimento). (2) No potencial de quem tem 28+ anos, a confiança ignorava os minutos (`:200`). Testes: `test_menos_minutos_nao_melhoram_qualidade_nem_encaixe_de_quem_vai_mal` e `test_veterano_com_150_minutos_nao_e_recomendavel…`. Ainda sobe: a Viabilidade, que vai de 69 para 83 abaixo de 450 min. É a regra de preço do Scout ("desconto por pouco uso"): efeito de preço, não de qualidade, e está escrita na `regra_preco`. |
| Liga forte favorece sozinha? | OK | `test_liga_mais_forte_nao_favorece_sozinha_numeros_piores`. O percentil medido não é ajustado pela liga, o que é pendência declarada em `recrutamento.md`. |
| Ausência de dado vira penalidade ou zero? | OK | Dimensão sem valor sai da conta e baixa só a confiança (`decide.py:63–66`; `test_dimensao_ausente_nao_vira_zero…`). |
| Ausência de idade passa calada pelo filtro? | **FALHA corrigida** | Com idade máxima 23, um jogador sem idade ficava em 1º lugar sem nenhum aviso. Agora ele continua no ranking, com aviso na coluna Lacuna (`decide.py:261`; `recruitment_view.py`). |
| Valor de mercado confundido com preço/custo? | OK | Rótulos separados: "Valor de mercado (referência do Transfermarkt, não é preço)" e "Preço estimado (ESTIMATIVA)" (`dimensions.py:223`). Teste: `test_valor_de_mercado_diferente_de_preco…`. |
| Estimativa aparece como fato? | OK | Preço, potencial e recuperação têm "ESTIMATIVA"/"estimado" e status por dimensão. |
| Aceitação/salário viram número sem evidência? | OK | `acceptance` → `"numero": None` (`dimensions.py:340`); salário "indeterminado" (`:226`). |
| Disponível sem evidência? | OK | `availability` (`:344`) só diz minutos e jogos e afirma que lesão não é medida. |
| Recomenda caro com alternativa melhor e mais barata sem dizer? | **FALHA corrigida (parcial)** | O dossiê mostra a alternativa mais barata. Ela podia ser um nome de **baixa confiança**, e quando o benefício era maior o texto ainda dizia "quase o mesmo benefício". Agora só entram nomes da faixa "recomendável" e o texto diz "benefício igual ou MAIOR" (`alternatives.py:77,83`). A tabela do ranking continua sem esse aviso por linha. |
| Ignora a necessidade tática (função)? | OK, com ressalva | A dimensão B usa a função pedida (`roles.fit`). A pré-seleção, porém, corta os 300 melhores por overall/potencial **antes** de medir o encaixe. Agora esse corte é contado na tela (`fora_pre_selecao`, `decide.py:196`); o critério em si não mudou. |
| Mesma pessoa duas vezes? | **FALHA corrigida** | Duas linhas com o mesmo id da FotMob e pids diferentes ("fm999" × "tm:5") apareciam duas vezes. Agora o id da FotMob vem antes do pid, e "fm<id>" é tratado como o mesmo id (`decide.py:78`). |
| Votos ainda mexem na ordem? | OK | Todos os usos foram conferidos. `engine.apply_votes` só registra e ordena pela nota, de forma estável (`engine.py:3147–3167`). `_profile_groups` usa `score_scout`. O Recrutamento só mostra o texto (`_human_note`). `lab_brain.feedback("scout", …)` grava, mas o único leitor de `weight()` é `matchups.py:268` (módulo "confrontos"). Testes: `test_voto_nao_muda_a_ordem_*`. |

## Backtest (`src/validation/backtest.py`)

| Pergunta | Veredito | Evidência |
|---|---|---|
| Há vazamento de futuro nos previsores? | OK | O estado em D usa `_window(games, D−janela, D)`. O nível das ligas vem da própria janela (`league_factors`, com tabela prévia estática) e o valor de mercado é o último antes de D. Testes: `test_estado_no_corte_nao_muda_com_dados_do_futuro` e `test_player_games_until_e_exclusivo`. |
| Seleção pelo futuro? | FALHA corrigida (integração) — homônimo decidido só pela janela ANTES do corte; ambíguo só depois = `alvo_ambiguo_depois`, contado à parte (`test_backtest_homonimo_decidido_so_pelo_passado`). Antes: | `ambiguous_cores` usa a janela até D+horizonte (`:436`) e a base inteira nas contratações (`:567`). A exclusão de homônimos olha o futuro. Ela afeta todos os previsores igualmente, mas é seleção feita com dados posteriores ao corte. |
| Ausente vira zero no alvo "minutos depois (todos)"? | **FALHA corrigida** | Quem sumia da base depois do corte entrava como 0 min, mesmo quando o **time** dele também sumia (liga fora da cobertura). Agora isso só vale quando o último time tem jogo na base no horizonte. O resto fica desconhecido e é contado em `sem_cobertura_depois` (`:453`). Teste: `test_backtest_minutos_depois_desconhecidos…`. Os números da seção 6.1 do documento são de antes da correção e precisam ser refeitos. |
| Baselines justos? | OK | Comparação pareada nas mesmas linhas (`paired_delta`); valor de mercado com ponto no tempo; nota do ano anterior pela mesma régua. |
| O texto do documento exagera? | **FALHA corrigida** | (1) "Melhor que só minutos" se apoiava em ρ de amostras diferentes (4.632 × 7.094) sem citar a diferença pareada; foi qualificado. (2) "57,8% viraram jogador" é um **teto**: a detecção pelos jogos só vê quem entrou em campo. O relatório dizia "inclui quem jogou pouco ou nada", o que é falso nesse caminho; agora o texto declara o viés (`:558`; `test_backtest_contratacoes_pelos_jogos_declaram_vies…`). (3) Foi reforçado que o que se valida é a nota do laboratório, não o overall do Scout. |

## Vitrine (`src/ui/vitrine.py`, `pages/vitrine.py`, `app.py`)

| Pergunta | Veredito | Evidência |
|---|---|---|
| URL ou estado deixa o anônimo ver tela privada? | OK | `route` é uma função pura: `?v=` privado vai para "login", caminho privado vai para "login", e qualquer erro dá "app", que passa pelo gate (`vitrine.py:55–69`). `app.py:367–377`: a rota pública retorna antes de tudo e o resto passa por `gate.require()`. Testes AppTest com `?v=scout/escalacao/jogo/dados/assistente`. |
| Dado de fonte EXCLUDE/HOLD aparece? | OK, com ressalva | A demonstração filtra duas vezes (`build` + `sanitize` + `is_public_source` na tela). A Cobertura mostra nomes de competições e contagens de **todas** as fontes: é metadado agregado, mas ainda assim deriva de fontes EXCLUDE (decisão de produto, não defeito). |
| Falha fechada com config inválida? | OK | `config_state` "invalida" → desligada; testes `test_configuracao_*`. |
| O anônimo dispara prefetch? | OK | `test_*_nao_prepara` / `_nothing_prepared` (prefetch, download, first_run_gate e warmup em 0). |
| `public/vitrine_publica.json` só tem contagens + CC0/CC BY? | **FALHA corrigida** | Os resultados eram só de `intl` (OK), mas a contagem pública somava **7 partidas `simulated`** (exemplos internos) ao total de 456.548. `build` e `sanitize` agora tiram `simulated`/`upload` (`vitrine_publica.py:64`). O arquivo foi corrigido para 456.541, que é a soma dos três níveis. A contagem do Brasileirão pode ainda incluir até 7 exemplos, até o arquivo ser gerado de novo. |

## Vigia e atuadores

| Pergunta | Veredito | Evidência |
|---|---|---|
| O workflow pode vazar segredo? | OK | `clean` mascara padrões de token (`vigia.py:44`); o token só vai no cabeçalho. |
| Issues em loop? | OK | Títulos fixos (sem número variável), uma issue por título, `urlopen` lança erro em falha HTTP (a lista nunca volta vazia por engano), uma execução por dia e `concurrency`. |
| Escreve "arroba-claude"? | OK | `re.sub(r"@(?=…)")` (`vigia.py:49`); `test_vigia_texto_sem_credencial_e_sem_mencao`. Além disso, eventos feitos com o GITHUB_TOKEN não disparam outros workflows. |
| Permissões mínimas? | OK | `contents: read`, `actions: read`, `issues: write` (`til-vigia.yml:11–14`). |
| Atuador de nível 3 apaga dado? | OK | `act` recusa nível > 3 (`actuators.py:133`). O nível 3 só grava JSON em `data/ops` e a chave `disjuntor_ate` no `source_state`. As duplicadas vão para uma fila e não são apagadas (`test_duplicadas_vao_para_fila_sem_apagar`). |

## Carga, pós-jogo e rival

| Pergunta | Veredito | Evidência |
|---|---|---|
| Alguma frase promete lesão? | OK | `FORBIDDEN` (`load.py:352`) + `test_nenhum_texto_promete_lesao`. |
| Minuto ausente vira zero? | OK | Jogo sem minutos = "inconclusivo"/piso (`load.py` 160–230); `test_minutos_faltando_inconclusivo`. "Fora da súmula" conta 0, porque o clube jogou e ele não estava. |
| Pós-jogo BOXSCORE fala de espaço/coordenadas? | OK, com ressalva | `limits` diz que não há espaço (`postmatch.py:439`) e `test_boxscore_nao_fala_de_coordenadas`. `SPATIAL_WORDS` não inclui "espaço"/"costas", e os **ajustes** usam "atacando o espaço", mas como recomendação, não como observação. |
| Perfil do rival com jogo inventado? | **FALHA corrigida** | `behind_from_db` contava partidas SIMULATED/UPLOAD como jogos do rival (`opponent_profile.py:136`); `test_reacao_do_rival_ignora_partidas_simuladas`. |

## SkillCorner

| Pergunta | Veredito | Evidência |
|---|---|---|
| A licença é realmente MIT? | OK | O LICENSE do repositório SkillCorner/opendata foi lido daqui: "The MIT License · Copyright (c) 2020 SkillCorner". O README pede crédito. |
| O crédito aparece? | OK | `license_policy.ATTRIBUTION["skillcorner"]` (`:42`) aparece na Academia, na API (`attribution`) e em `match_tracking`. |
| Metros misturados com 120×80? | OK | `match_tracking_frames` fica em metros e não tem nenhum leitor fora do conector (grep). A conversão para 120×80 está marcada como lacuna. |

## Integração

| Pergunta | Veredito | Evidência |
|---|---|---|
| Menu por produtos × aba Recrutamento | OK | O Recrutamento é uma aba do Scout (`scout.py:1527`) e `products.py` diz isso. Não existe rota própria em conflito. |
| conftest alterado por dois agentes | OK | Só um acréscimo (`_ops_isolado`, Agente 11). |
| `test_r27y_site_licenses` | OK | Passou a esperar `skillcorner` entre as fontes públicas, coerente com `POLICY`. `test_api_license_007` continua verde. |

## O que ainda está fraco

1. **Backtest**: a exclusão de homônimos usa dados do futuro. Os números reais da seção 6.1 precisam ser refeitos depois
   da correção de cobertura. O baseline de valor de mercado continua indisponível na base real (o pacote não leva
   `tm_valores`).
2. **Recrutamento**:
   - a Viabilidade sobe com menos minutos por causa do desconto de preço;
   - a pré-seleção por overall pode tirar especialistas da função antes de medir o encaixe (agora contado, não resolvido);
   - os pesos são editoriais, sem calibração;
   - o percentil não é ajustado pelo nível da liga.
3. **Ranking do Recrutamento**: a tabela não marca por linha que existe uma alternativa mais barata e melhor (só o dossiê diz).
4. **Vitrine**: a Cobertura mostra contagens e nomes de competição de fontes EXCLUDE. Isso é agregado, mas precisa de
   decisão explícita do dono.
5. **SkillCorner**: o físico vai para `match_player_stats` sem a marca de "estimativa" junto do número (o método fica só
   em `match_tracking`). Não foi conferido se o Comparar o mostra como medido.
6. **Pós-jogo**: `SPATIAL_WORDS` é uma lista curta. Uma frase espacial nova sem essas palavras passaria pelo teste.
7. **Não verificável daqui**: o tempo da aba Recrutamento e se as funções detectadas batem com o olho do treinador na
   base real do PC.
