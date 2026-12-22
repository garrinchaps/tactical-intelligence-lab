# Rodada 28v — Scout (avaliação de jogadores e indicação de contratações)

Ramo do worktree: `worktree-agent-a73d872bd2a1aa434`, avançado por *fast-forward* até `claude/r28v-integracao` (9e6e200),
porque o worktree tinha nascido na `main` (b022336), sem `score_parts`. Toda evidência "antes" abaixo é do 9e6e200.
Testes novos: `tests/test_r28v_scout.py` (35 casos). Antes da correção, 25 falhavam. Depois, todos passam.
Suíte inteira (`python -m pytest -q -p no:cacheprovider -x -W error::pandas.errors.Pandas4Warning`, ea136f5 + 405037c):
**1.156 passed**, 0 falhas, 54 min, com a máquina carregada por outras suítes. Área: 38 passed (r28v + r28u_pesos),
107 passed (engine/votos/integridade/afinidade/completude) e 281 passed (20 arquivos de Scout/traits/nota).

## TIL-SCOUT-076 — urgência zero virava 50 — **CONFIRMADA** (defeito latente)

- **Evidência.** `src/scout/engine.py:2811` (9e6e200), em `score_parts`, fazia `"urgencia": _num(urgency) or None`.
  Como `0.0` é falso em Python, o zero virava ausência e recebia o neutro 50. Isso somava 10 % × 50 = 5 pontos. O
  `recommend` anterior à 28u já fazia o mesmo (`float(need.get("urgencia") or 50)`, `b022336:src/scout/engine.py:2768`),
  e a tela também (`float(n.get("urgencia") or 40)` em `src/ui/pages/scout.py:1461` e `:1592`). O teste da 28u
  (`tests/test_r28u_scout_pesos.py::_old`) copiava o `u or 50`, então reproduzia o bug.
- **Mudança.** `score_parts` usa `_num(urgency)`, que já trata None, NaN, pd.NA, ±inf e texto. Só o ausente recebe o
  neutro. Na tela, `scout._urg(v, padrão)`. O teste antigo agora usa `50 if u is None else u` e sorteia zeros.
- **Quantos casos mudam e por quê.** Na prática, **nenhum**. As necessidades vêm de `diagnose_club`
  (`engine.py:1829-1856`) e todas têm piso acima de zero:
  - CB: 48 + …;
  - DM: 42 + …;
  - ST: 46 + …;
  - profundidade: `shortage + low_quality ≥ 45`, logo a urgência é ≥ 18,9.
  As prioridades da tela são 55, 40 e 50, e nenhuma outra chamada passa urgência. Só uma urgência explicitamente 0
  muda: perde exatamente 5,0 pontos (teste `test_ordem_das_sugestoes_so_muda_com_urgencia_zero`, contra o
  `engine.py` do 9e6e200 carregado do git). Com urgência 64, None, 100 e 0,5, a ordem e as notas são idênticas às da
  base. É correção de bug, não mudança de método.
- **Testes.** `test_urgencia_zero_nao_vira_neutro` cobre 0, 0.0, "0", None, NaN, pd.NA, 50 e 100. Também
  `test_urgencia_zero_no_recommend_usa_zero` e o teste de ordem.

## TIL-SCOUT-077 — status de evidência por componente — **CONFIRMADA**

- **Evidência.** `_score_breakdown` (`scout.py:924`) escrevia "medido" para tudo que não estivesse em `imputado`. E
  `imputado` só acontecia quando o número que chegava a `score_parts` era None. Só que três componentes sempre devolvem
  um número:
  - `tactical_compatibility` devolve 50 sem evidência (`engine.py:2544`);
  - `chemistry` devolve 50 sem elenco (`:2558`);
  - `transfer_realism` usa `finance = 48` sem verba ou valor (`:2404`).
  Esses três apareciam como "medido".
- **Mudança.**
  - `EVIDENCE_STATUS` = MEDIDO / ESTIMADO / NEUTRO POR AUSÊNCIA / INDISPONÍVEL / SIMULADO (este último reservado:
    nenhum pedaço é simulado).
  - `component_status(...)` devolve status, motivo, fonte, confiança e amostra de cada parte, e `score_parts(...,
    status=)` grava esses campos.
  - `tactical_compatibility` ganhou `status_evidencia`/`motivo_status`. Só é MEDIDO com 2 ou mais números, overall
    conhecido e estilo do clube identificado.
  - `transfer_realism` ganhou `fatores_neutros` (financeiro, utilização, contrato, porte, adaptação). Com qualquer um
    deles a viabilidade fica ESTIMADO.
  - Sinergia sem companheiro complementar fica NEUTRO POR AUSÊNCIA. Com companheiros fica ESTIMADO (é regra por
    posição).
  - A urgência só é MEDIDO quando vem do diagnóstico (`evidencias`/`profundidade`). Prioridade padrão da tela fica
    ESTIMADO.
  - Encaixe sem posição fica INDISPONÍVEL (0 ponto).
  - Neutro devolvido pelo subsistema também entra em `score_imputados`.
  - Nenhum número mudou. O dossiê mostra o status e o "por quê". Fotografias e planos antigos sem status aparecem
    "não informado", nunca "medido".
- **Testes.** `test_compatibilidade_sem_evidencia_nao_e_medida`, `test_sinergia_sem_elenco_nao_e_medida`,
  `test_viabilidade_com_financeiro_neutro_nao_e_medida`, `test_status_no_recommend_e_no_dossie` e
  `test_encaixe_sem_posicao_e_indisponivel`.

## TIL-SCOUT-078 — reconciliação da nota final — **CONFIRMADA**, com um ajuste a mais que a Mesa não viu

- **Evidência.** Depois dos pesos, `recommend` aplicava três ajustes (`engine.py:2771-2780`): `_feedback_adjust`, −8 e
  −20. Em seguida vinham limite e arredondamento. **Nova descoberta:** `apply_votes` (`engine.py:2998`) soma ainda
  +3 por 👍 líquido (teto ±9) **depois** do limite, e é chamada na tela (`scout.py:1480`, `:1601`). A nota exibida
  inclui os votos, e pode passar de 100 ou ficar abaixo de 0.
- **Mudança.**
  - `recommend` grava `score_subtotal` e `score_ajustes`, uma lista de {regra, valor, razão}: feedback,
    sem_qualidade, teto_patamar, limite_0_100 e arredondamento. A conta é a mesma, na mesma ordem.
  - `apply_votes` acrescenta "votos" numa cópia da lista.
  - O dossiê mostra a tabela "Soma dos pesos → cada ajuste → = Nota da indicação".
- **Testes.**
  - `_check_reconcilia` exige |subtotal + Σ ajustes − nota| < 1e-9 e, arredondado a 1 casa, igualdade exata. A
    igualdade binária exata não é garantida em ponto flutuante; o resíduo fica no item "arredondamento".
  - A conferência roda com feedback, −8, limite e votos.
  - `test_reconciliacao_nao_muda_nota_nem_ordem` e o teste contra o engine da base provam que a nota e a ordem não
    mudaram.

## TIL-SCOUT-079 — sensibilidade não ligada à tela — **CONFIRMADA**; opção escolhida: retirar a alegação e corrigir o cálculo

- **Evidência.** `weight_sensitivity` (`engine.py:2823`) não tem chamador. A busca em src/apps/scripts só acha a
  definição e o teste. A função só soma o subtotal: ignora feedback, −8, −20, limite, votos e o desempate entre
  posições. A alegação está em `CLAUDE.md` ("`weight_sensitivity`" na rodada 28u) e em `docs/MESA_RODADA_28U.md:15`.
  Nenhuma tela a mostra.
- **Decisão.** Ligar ao dossiê exigiria passar a lista ranqueada por todos os caminhos do cartão (`_card` → `_dossier`
  em 3 telas). Seria refatoração na interface, sem navegador para conferir. Por isso a alegação foi retirada e a conta
  foi corrigida:
  - `final_scores(ranked, pesos)` refaz a nota **final** com qualquer peso: mesmas partes, mesmos ajustes, limite,
    arredondamento e votos;
  - `final_weight_sensitivity(ranked, delta, top)` mede o Top N de cada posição no mesmo conjunto que o `recommend`
    devolveu. A posição de cada atleta fica fixa, porque o `drop_duplicates("_core")` já escolheu uma;
  - `docs/SCOUT.md` diz que **não há painel**;
  - a função antiga ganhou um aviso no docstring.
- **Testes.** `test_sensibilidade_usa_formula_final` mostra que, com os pesos oficiais, a conta reproduz
  `score_scout` e, com delta 0, nada muda. `test_sensibilidade_considera_ajuste_pos_peso` mostra que um ajuste
  pós-peso é respeitado, o que a função antiga ignorava.
- **Pendente.** Corrigir a frase em `CLAUDE.md` e em `MESA_RODADA_28U.md`, que não são arquivos meus.

## TIL-SCOUT-096 — overall descrito como "sem mercado", mas é híbrido — **CONFIRMADA**

- **Evidência.** `docs/SCOUT.md` dizia que "valor de mercado não entra na nota" e que "Qualidade … não reputação ou
  valor de mercado". No código:
  - `add_quality_scores` (`engine.py:1377-1466`) usa o percentil do valor de mercado ou do pico de 3 anos
    (`rep_pct`), o nível do clube/liga por valor dos elencos (`_level_map`) e `q = (.9−w_rep)·perf +
    w_rep·rep + .1·nível`;
  - em seguida `overall.finalize_overall` mistura reputação (wR padrão .5), desempenho, nota FotMob e liga, mais
    âncoras de referência.
  - Os pesos de viabilidade do documento também estavam velhos: diziam 30/18/16/14/12/10, e o código usa
    22/12/10/10/24/17/5.
- **Mudança.**
  - (a) `docs/SCOUT.md` reescrito para descrever a nota **híbrida** e os pesos reais.
  - (b) Coluna separada `qualidade_desempenho` em `add_quality_scores`: percentis da função puxados para 50 pelos
    minutos e pela cobertura, sem mercado, reputação ou nível. Fica vazia com 0 min no ano ou com menos de 90 min.
    A nota oficial **não mudou**.
- **Testes.**
  - `test_qualidade_desempenho_ignora_mercado`: troca só valor de mercado, pico e valor do elenco. A coluna nova fica
    idêntica e a oficial muda.
  - `test_qualidade_desempenho_lacuna_sem_minutos`.
  - `test_qualidade_oficial_nao_mudou`: todas as colunas da base saem idênticas às do engine 9e6e200; a única coluna
    nova é `qualidade_desempenho`.
- **Limitação.** O desempenho puro **não ajusta pelo nível da competição**. O único nível disponível hoje é medido por
  valor de mercado dos elencos.

## TIL-SCOUT-086 — experimento reproduzível — **FEITO** (só com fotografia sintética)

- **Entrega.** `scripts/scout_performance_only.py` mostra, por posição:
  - Top 5 e Top 20 que continuam, quem sai e quem entra;
  - Spearman oficial × desempenho e de cada nota com log do valor de mercado;
  - Spearman do valor do clube × (desempenho − oficial), para medir o viés de clube rico;
  - diferença média em quem não tem valor de mercado;
  - quem mais sobe e quem mais desce.
  O script só lê. Fotografias antigas têm o desempenho refeito de `_perf_raw`/`_conf`, com a mesma regra.
  Diferença ≤ 0,2 por arredondamento (`test_script_refaz_desempenho_de_fotografia_antiga`).
- **Uso no PC ou no Actions.**
  ```
  python scripts/scout_performance_only.py --saida relatorio.md --json r.json
  ```
  `--foto` aponta outra fotografia.
- **Rodado aqui só em fotografia SINTÉTICA** (`--sintetico`, 240 jogadores inventados; teste
  `test_script_performance_only_em_fotografia_sintetica`). Os números sintéticos não dizem nada da base real: lá o
  desempenho é aleatório e independente do mercado, por construção.

## TIL-SCOUT-097 — falso percentil de seleção de base — **CONFIRMADA**

- **Evidência.** `traits.py:172` dava a "Seleção de base" `percentil=min(99,88+n)`. Em `traits.py:176-177`, a
  "Grande promessa" recebia `min(99,85+n)` com `pd.isna(age_i) or age_i <= 21`. Não há população de comparação, e a
  idade ausente passava.
- **Mudança.**
  - Os dois itens levam `percentil=None`, `contagem=n` e `tipo="contagem"`. O porquê diz "contagem de jogos, não é
    percentil".
  - A promessa pela base exige idade **conhecida** e não estimada (`idade_estimada` vazio) ≤ 21.
  - A promessa por precocidade, que é percentil real contra a mesma idade, também passou a exigir idade conhecida.
  - Ordem: sinais de contagem primeiro, por jogos; depois os percentis.
  - Nenhum consumidor faz conta com o `percentil` das características (conferido por busca; `squad.py:603` é outro
    objeto, os `destaques`).
- **Testes.** `test_selecao_de_base_e_contagem_nao_percentil` cobre 1, 3 e 10 jogos com 17 anos, 22 anos e idade
  desconhecida. Também `test_promessa_base_exige_idade_confiavel` e `test_traits_html_aguenta_item_sem_percentil`.
- **Não feito.** Titular × entrou × relacionado na base. A fonte só traz `selecao_base_jogos`, `_comp`, `_pct` e
  `_nota`.

## Respostas às perguntas 11–14 (s19 §19.10)

11. **Por que urgency=0 virava 50 e qual teste prova o zero?** O código fazia `_num(urgency) or None`: `0.0 or None`
    dá None, que vira o neutro 50. O teste é `tests/test_r28v_scout.py::test_urgencia_zero_nao_vira_neutro[0-…]`
    (valor 0, contribuição 0, não imputado). `test_urgencia_zero_no_recommend_usa_zero` mostra, no `recommend`, a
    diferença de exatamente 5,0 pontos contra o caso ausente.
12. **O que tornava o tático e a sinergia sem evidência "medido"?** O dossiê marcava "medido" tudo que não fosse
    `imputado`, e `imputado` só valia quando `score_parts` recebia None. `tactical_compatibility` e `chemistry`
    devolvem 50, nunca None. Agora o status vem do próprio subsistema (`status_evidencia`, `companheiros`,
    `fatores_neutros`) via `component_status`.
13. **Onde a sensibilidade é chamada e se inclui os descontos pós-peso.**
    - Antes: em lugar nenhum, só no teste, e não incluía os descontos.
    - Agora: `final_weight_sensitivity`/`final_scores` incluem feedback, −8, −20, limite, arredondamento e votos.
    - Continua sem chamada na tela, e o documento diz isso.
14. **A decomposição explica a nota final inteira?** Sim: `score_subtotal` + `score_ajustes` = `score_scout`, inclusive
    os votos, que a Mesa não listou. A igualdade é exata arredondada a 1 casa e < 1e-9 em ponto flutuante. Está no
    dossiê e é testada com todos os tipos de ajuste.

## Descobertas novas

1. **`apply_votes` mexe em `score_scout` depois do limite 0–100.** A nota exibida pode passar de 100 ou cair abaixo
   de 0. Agora fica registrado; o limite não foi aplicado, para não mudar a ordem.
2. Os pesos da viabilidade em `docs/SCOUT.md` estavam desatualizados. Corrigido.
3. O bug do zero é anterior à 28u: `recommend` da `main` usava `or 50`.
4. O overall de quem está em `REFERENCE_TARGETS` é ancorado nas notas de referência do usuário (60–90 %). Isso está
   no código e no CLAUDE.md, mas não constava de `docs/SCOUT.md`. Agora consta.

## O que NÃO foi validado

- Base real e fotografia real do Scout: não li `data/`. O experimento 086 não foi rodado com dados reais.
- Navegador: a tabela nova do dossiê ("Como a nota da indicação foi feita") não foi vista na tela. Ela usa
  `comparison_table`, como antes.
- Os planos de janela gravados antes desta rodada não têm `score_ajustes`/status. A tela mostra "não informado" e
  não monta a tabela de ajustes.

## Riscos e reversão

- Pode haver chamadores externos que dependam de `score_parts` sem `status`. Eles continuam funcionando: o status
  padrão de número presente é ESTIMADO, "origem não informada".
- A ordem de exibição das características mudou: contagem de base primeiro. O "top 3" de alguns jovens pode trocar.
- Reverter:
  ```
  git revert ea136f5 ab0e14b
  ```
  Os campos novos são aditivos. Nenhuma fotografia precisa ser refeita, mas `qualidade_desempenho` só aparece na
  próxima fotografia; até lá o script refaz a coluna de `_perf_raw`/`_conf`.

## Decisões do dono (não tomadas)

- Trocar o overall oficial (híbrido) pela nota de desempenho, ou dar peso menor ao mercado. Decidir depois de rodar o
  086 na base real.
- Mostrar a sensibilidade na tela, num painel por posição.
- Aplicar o limite 0–100 também depois dos votos (mudaria a ordem nas pontas).
- Ajustar o nível da competição sem usar mercado (exigiria fonte de força de liga independente do valor dos elencos).

## Arquivos tocados fora da lista

- `tests/test_r28u_scout_pesos.py`: a fórmula de referência copiava o bug (`u or 50`) e agora sorteia zeros.
