# Rodada 28v — Assistente e verificador de números (Mesa §20.3)

Área: Assistente Tático, verificador de números (guard) e a rota `/api/v1/ai/lab/ask`.
Tickets: TIL-AI-091, TIL-AI-092, TIL-GUARD-093, TIL-AI-094 (seção 20 ampliada, s20b §20.3).
Testes novos: `tests/test_r28v_assistente.py` (29 testes). Com o código anterior, 17 deles falham (rodado numa cópia
do `HEAD` original com os dois módulos novos copiados por cima, para isolar o comportamento antigo). Os outros 12
testam o próprio módulo novo ou comportamento que tinha de ser preservado (GUARD-METRIC-006, decimais BR/US, contrato
do texto fixo).

---

## TIL-AI-091 — conferir o texto final depois de Brain/Reasoner/Router/Lab/Judge/Voice/Clean — **CONFIRMADA**

**Evidência (código antes desta rodada, `src/ui/pages/assistant.py`, função `_answer`):**

| passo | linha (antes) | o que fazia com o texto |
|---|---|---|
| `DynamicTacticalAnalyst().answer` | 185 | texto do analista clássico, com evidências |
| `present(res)` | 190 | **única conferência** — sobre o texto do analista |
| `PL.match_intro` | ~196 | troca o texto (confirmação da partida) |
| `BRAIN.respond` | ~207 | troca o texto (cérebro) |
| `REASON.answer` / `ROUTER.route` / `LAB.answer` | ~246–270 | trocam o texto |
| `J.score` + 2ª leitura `BRAIN.respond(min_conf=0)` | ~287–297 | troca o texto (juiz) |
| `J.dedupe` | ~298 | tira blocos |
| `guard_status = "motor"` | 306 | **selo dado pelo próprio motor, sem conferência** |
| `_chat_text`, `VOICE.realize` | 308–322 | redação nova entrava se os algarismos fossem os mesmos (multiconjunto) |
| `_clean` | 326 | limpeza final |
| `return res` | 343 | texto exibido ≠ texto conferido |

A Mesa estava certa nas duas afirmações: o `present()` rodava antes de todas as trocas, e a redação aceitava trocar
"18 passes" por "18 finalizações" (os algarismos continuam iguais). **Achado a mais:** o "Era outra coisa? →
Responder com essa leitura" (`_intent_box`, visível com `TIL_MOSTRAR_IA=1`) mostrava outra resposta do cérebro direto
na tela, sem conferência nenhuma.

**O que mudou (causa raiz: conferência no lugar errado do encadeamento):**
- `src/guard/final_check.py` (novo). `finalize(res, extra_evidence, engine_text, reason)` é o ÚLTIMO passo. Roda
  sobre a string exata que vai para a tela e para o histórico. A evidência é a do analista mais os dados do jogo que
  o cérebro leu (`game_evidence(g)`, com o mesmo objeto `Game` do `_game_memo`, mais a visão time → métrica, para a %
  de duas contagens do mesmo time ser refeita). O resultado guarda `report_pre_final` (o texto que chegou),
  `report_final`, `report_final_sha` e `guard_motivo` (por que aprovou, degradou ou falhou). O `report_raw` do
  `present` continua com o texto do analista.
- `assistant._answer` (linhas ~190, 305, 312–323, 342): guarda o motor que o `present` conferiu; tira o selo `"motor"`;
  a redação só entra com os mesmos pares número → métrica (`same_claims`); `_finalize_answer` roda depois de dedupe,
  voice e clean e antes do `return`. Nada mexe no texto depois dele. O comentário livre da IA generativa é separado e
  já era marcado "não conferido". O histórico guarda `guard`, `guard_sha` e `guard_motivo`.
- `assistant._intent_box`: a resposta da outra leitura passa por `clean` e `finalize` antes de aparecer.
- Política para texto trocado por motor:
  - número que existe nos dados, mas noutra métrica (inteiro ou %), sai do texto;
  - inteiro sem origem sai do texto;
  - nos dois casos acima o estado fica `degradado`;
  - decimal que o verificador não sabe refazer (índice ponderado, razão, soma de xG de vários chutes) fica no texto
    com o selo `parcial`. Nunca recebe `conferido`.
  - Texto do analista clássico segue estrito: todo número sem origem sai, como no `present`.
- Medição nas 74 perguntas da prova ampla × 2 jogos (estatísticas e lances): 135 `conferido`, 13 `parcial`,
  0 `degradado`, 0 frases retiradas. Custo ≈ 5 ms por resposta no jogo só com estatísticas e ≈ 25–45 ms no jogo com
  lances, nesta máquina sob carga.

**Testes (falhavam antes, passam agora):**
- `test_engine_text_with_number_of_another_metric_is_degraded`: o cérebro troca "18 passes" por "18 finalizações" e
  o estado fica `degradado`.
- `test_engine_adds_count_that_is_not_in_the_evidence`: Reasoner/Router/Lab acrescentam um número que não está nos
  dados, e a frase sai.
- `test_voice_keeps_digits_but_swaps_metric_is_rejected`: a redação mantém os números e troca a métrica, e a troca é
  recusada.
- `test_judge_alternative_is_checked_again`: o juiz escolhe a 2ª leitura e o verificador roda de novo (motivo
  registrado).
- `test_clean_only_formatting_keeps_conferido_and_identical_text`: o texto aprovado é idêntico ao exibido (o
  `_chat_text` da tela é idempotente) e o hash confere.
- `test_assistant_finalizes_last_and_never_self_stamps`, `test_other_reading_answer_is_also_checked`: estrutura do
  `_answer` e do `_intent_box`.
- `test_finalize_answer_uses_the_game_the_brain_read` e `test_brain_answers_on_the_box_game_pass_the_final_check`:
  resposta real do cérebro passa sem perder frase; com o rótulo trocado de métrica, fica `degradado`.

**Não validado:** a tela do Streamlit num navegador (o encadeamento foi testado por função e pela estrutura do
código). Base real do PC: as respostas de jogos reais com muitos números calculados podem cair mais vezes em
`parcial`.

**Riscos e reversão:**
- O verificador pode tirar uma frase legítima de motor quando ela traz um inteiro calculado que não é soma ou
  diferença de dois fatos.
- Reverter = `git revert 884ead6`. O selo `motor` volta e a conferência final some.

**Decisões do dono (não tomadas):**
- Se o `parcial` (decimal calculado mantido, com selo) é aceitável, ou se esses números também devem sair do texto.
- Se o selo `parcial` deve aparecer sempre, ou só quando o painel técnico estiver ligado. Hoje aparece sempre.

---

## TIL-AI-092 — falha do guard não pode mostrar número não conferido — **CONFIRMADA**

**Evidência:**
- `src/guard/present.py:130–141` (antes): no `except`, marcava `guard_status="falhou"` e devolvia o `res` com o
  `report_markdown` ORIGINAL, com todos os números.
- `src/ui/pages/ai_analyst.py:126–127` renderizava o texto logo depois, sem selo.
- No Assistente, o selo de `falhou` existia, mas o texto com números continuava na tela.

**O que mudou:**
- `present()` em exceção: `report_raw` guarda o texto original. Na tela entram só as frases sem algarismo, mais o aviso
  `FAIL_NOTICE` ("as frases com números foram retiradas — veja os números na página do jogo").
- `finalize()` faz o mesmo quando ele próprio quebra.
- O registro em `data/erros_tela.log` grava só o tipo e a mensagem do erro, nunca a pergunta.
- Estados explícitos: `nao_aplicavel · sem_evidencia · conferido · parcial · degradado · falhou` (`STATES`), cada um
  com um aviso visível (`CAPTIONS`) no Assistente, no Analista e na outra leitura.
- O contrato antigo de 4 estados foi preservado (os testes `test_r27x_guard_contracts` continuam verdes). Os nomes da
  Mesa (PENDENTE, APROVADO_COM_REGENERAÇÃO) não foram copiados: a regeneração do Gemini já tem o próprio registro
  (`GuardPolicy`: APROVADO_1A / APROVADO_REGENERADO / DEGRADADO).
- A API recebe a mesma política (ver 094).

**Testes:**
- `test_guard_failure_hides_numbers_in_present`, `test_guard_failure_hides_numbers_in_final_check`: monkeypatch do
  classificador lançando exceção; nenhum algarismo sobra, o aviso aparece e a tabela some.
- `test_api_applies_the_same_fail_closed_policy`.
- `test_states_are_explicit_and_have_visible_captions`, `test_fixed_scope_contract_is_preserved_in_final_check`.

**Não validado:** a aparência do aviso na tela.

**Risco:** numa falha do verificador a resposta fica bem mais curta. Isso é intencional: falha fechada.

---

## TIL-GUARD-093 — famílias de métrica e unidades — **PARCIALMENTE CONFIRMADA**

**Correção da Mesa conferida:** as contagens com substantivo já eram conferidas por família
(`NumericHallucinationGuard.METRIC_FAMILIES`, `report_builder.py:465–480`; `tests/test_guard_metric_006.py`).

**Lacunas confirmadas (`classify_numbers`, `report_builder.py:598–625` antes):** só os inteiros com substantivo
DEPOIS do número eram conferidos por família. Ficavam só pelo valor:
- percentuais (`70%` de passe validava `70% de posse`);
- decimais (`1,4 xG` validado por `xT = 1,4`);
- nota × probabilidade;
- por 90;
- métrica escrita ANTES do número ("- Finalizações: 9 × 16").

Defeitos a mais no classificador:
- `np.unique` nos grupos juntava dois fatos iguais: "6 gols" num 3 x 3 não era derivável.
- O classificador da família aceitava constante metodológica como se fosse fato ("10%" de chance passava como
  constante 10).

**O que mudou:**
- Novo `src/guard/families.py`, com regex no texto em volta do número e no contexto do fato. Famílias novas:
  - percentual ligado por preposição: posse, acerto de passe, conversão, duelos, probabilidade. "% dos passes" é fatia
    e fica sem família.
  - xG, xGOT, xA e xT, pela unidade antes ou depois do número.
  - nota/índice.
  - por 90 (`per90_derivation`: contagem × 90 ÷ minutos do mesmo jogador).
  - métrica pelo rótulo da linha.
- `report_builder.classify_numbers`:
  - usa as famílias novas e o rótulo da linha;
  - "por 100 passes" e "por 10% de posse" são denominador de taxa;
  - % sai da família de contagem;
  - a família só aceita dados (sem constantes);
  - cada item informa `familia` e `conflito_familia`.
- `classifier._related_groups` mantém os valores repetidos; a diagonal continua proibida.
- Regra 006 intacta: `test_metric_006_behaviour_is_untouched` e o arquivo original continuam verdes.

**Testes (positivos e negativos por família):**

| teste | o que confere |
|---|---|
| `test_percent_of_pass_never_validates_possession` | posse × passe; o mesmo valor em campos distintos |
| `test_share_of_passes_is_not_pass_accuracy` | "% dos passes" é fatia, não acerto |
| `test_expected_metrics_do_not_validate_each_other` | xG × xT × xGOT × xA, com vírgula e com ponto |
| `test_index_is_not_probability_and_vice_versa` | nota × probabilidade; o xG do chute é a chance dele |
| `test_per_90_is_count_times_90_over_minutes` | por 90 = contagem × 90 ÷ minutos |
| `test_percentage_points_versus_percent` | pp × % |
| `test_rate_denominator_is_not_a_game_count` | denominador de taxa não é número do jogo |
| `test_equal_values_on_both_sides_add_up` | 3 x 3 soma 6 |
| `test_missing_value_never_validates_zero` | valor ausente não valida zero |
| `test_brazilian_and_american_decimals` | vírgula × ponto; arredondamento |

**O que NÃO foi feito (por isso "parcialmente"):**
- A Mesa pede que cada evidência declare `metric_key/unit/team/period/competition/source/data_level/sample_size/
  calculation/confidence/cutoff`. Isso exige mudar todos os produtores de evidência (analista, cérebro e blocos) e fica
  fora da minha lista. Aqui a família é inferida do caminho e dos rótulos do dado.
- Minutos de jogo seguem por valor + constantes, sem família.
- Taxas por posse, por chute e por jogo, e metros/jardas/km, não ganharam família.
- Time, jogador e período não são conferidos: um número do time A atribuído ao time B ainda passa.

**Risco:** mais números passam a cair como não rastreáveis em textos antigos do analista (política estrita). Nas
suítes de guard, Assistente e API, 237 testes continuam verdes.

**Reversão:** `git revert 8463719`.

---

## TIL-AI-094 — `n_facts=0` e `facts=[]` fixos na API — **CONFIRMADA**

**Evidência:** `apps/api/main.py:486–488` (antes): a resposta do cérebro voltava com `"n_facts": 0, "facts": []`.
`apps/web/src/LabPanels.tsx:64` mostrava "0 fatos lidos". No Assistente, `res["lab_ai"]["n_facts"] = 0` também é
fixo, mas só entra no registro interno, não na tela.

**O que mudou:**
- Resposta do cérebro: `n_facts: null`, `facts: null`, `facts_status: "nao_instrumentado"`, mais `intent` e `confianca`.
- Motor antigo: `n_facts = len(facts)` e `facts_status: "instrumentado"`.
- As duas passam pelo `finalize` (`guard_status`, `guard_motivo`), com os dados do jogo que o cérebro leu.
- React (mudança mínima): o tipo `LabAnswer` aceita `number | null` e a tela mostra "contagem de fatos não
  instrumentada". Conferido com `tsc -b` numa cópia de `apps/web` com as dependências instaladas fora do repositório.

**Testes:** `test_api_brain_answer_says_facts_not_instrumented`, `test_api_applies_the_same_fail_closed_policy`,
`test_web_type_accepts_null_fact_count`. Os testes antigos da rota (`test_r27x_security`, `test_api_license_007`,
`test_r28p_api_policy`) continuam verdes.

**Não feito:**
- A lista real de fatos que o cérebro leu (IDs estáveis), que exige instrumentar o cérebro inteiro.
- A proveniência completa da Mesa (versão, fontes, corte, itens ausentes).

**Decisão do dono:** se a API deve passar a expor os fatos lidos depois que o cérebro for instrumentado.

---

## Descobertas novas

1. **NOVA DESCOBERTA — `brain.py` (perfil "como parar o melhor jogador") escrevia "xG 0" e "0 toques" com a métrica
   AUSENTE na fonte.**
   - Causa: `n(k)` devolvia `_f(...) or 0` (`brain.py:1270–1276` antes). Ausência virava zero, contra a premissa do
     projeto.
   - Quem achou foi o próprio verificador final: o "xG 0" caía em conflito de família.
   - Corrigido: cada pedaço só aparece se a fonte traz o número.
   - Teste: `test_brain_never_prints_xg_zero_when_the_source_has_no_xg`.
   - Arquivo fora da minha lista, com mudança de 4 linhas.
2. **NOVA DESCOBERTA — "Era outra coisa? → Responder com essa leitura" mostrava resposta do cérebro sem conferência e
   sem `clean`.** Corrigido (ver 091).
3. **Limitação conhecida, não corrigida:** o verificador não confere a QUEM o número pertence (time, jogador, período).
   "Atlético-MG 16 × 9 Boca" com os lados trocados passa. Fica como próximo passo do 093.
4. **Regressão achada pela suíte inteira e corrigida:** "Bolas na Zona 14 /90: 1.03" (Fortes e fracos) fazia o 14
   (nome do lugar do campo) cair na família "por 90" e ser marcado sem origem. `families.detect` ignora número logo
   depois de "zona". Teste: `test_zona_14_nao_vira_por90`; `tests/test_day17_audit_and_strengths.py` voltou a passar.
5. **Segunda regressão achada pela suíte e corrigida:** o ranking clássico já chega pronto por 90
   (`{"metrica": "Ações defensivas por 90 min", "lideres": [{"valor": 12.96}]}`), e o "12,96 por 90" era marcado sem
   origem porque o rótulo da métrica fica na lista, não no líder. `families.per90_derivation` aceita o valor quando a
   lista que o contém diz "por 90". Lista de outra métrica continua bloqueada. Teste:
   `test_ranking_pronto_por_90_vale_so_quando_a_lista_e_por_90`; `tests/test_day36_v36.py` volta a passar.

## Arquivos tocados fora da lista

- `src/reports/report_builder.py`: só `classify_numbers`, que é onde o guard classifica.
- `src/intelligence/lab_ai/brain.py`: só o perfil do jogador (descoberta 1).
- `apps/web/src/api.ts` e `apps/web/src/LabPanels.tsx`: tipo e rótulo do `n_facts`.

## Provas rodadas

- `python -m src.intelligence.lab_ai.benchmark`: **232/232**.
- Suítes de guard, Assistente e API (19 arquivos): 237 testes verdes.
- `tests/test_r28v_assistente.py`: 31 testes verdes (17 falhavam no código original).
- Suíte inteira (`python -m pytest -q -p no:cacheprovider -x -W error::pandas.errors.Pandas4Warning`): **1.134 passaram**, 0 falhas (17 min, máquina dividida com outros agentes).
