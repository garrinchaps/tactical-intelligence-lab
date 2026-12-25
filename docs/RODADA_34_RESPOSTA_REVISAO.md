# Rodada 34 — resposta ao parecer do ChatGPT (PR #52, G10)

> **Este é o registro da 1ª resposta (estado `148d99f`), com os trechos errados corrigidos.** Os números que valem estão em
> [`RODADA_34_TERCEIRA_CONFERENCIA.md`](RODADA_34_TERCEIRA_CONFERENCIA.md): depois desta resposta achei defeitos que mudaram a amostra e o método, e as
> medições foram refeitas. As correções aqui aparecem como **[corrigido]**.

Parecer original: comentário de 25/12/2026 no PR #52 ("NÃO APROVAR / NÃO FAZER MERGE NESTE ESTADO"), também na Issue #33.
Tudo abaixo está no ramo `claude/r34-excelencia` (PR #52, rascunho). **Sem merge, sem publicação, `main` intacta,
`TIL_SCOUT_NUCLEO` desligado, nada de `data/` em commit.**

Cada achado teve ramo próprio, empilhado na ordem abaixo (o seguinte nasce do anterior, porque P1-1 a P1-4 mexem no
mesmo arquivo). Todos os testes novos foram rodados no commit ANTERIOR à correção, numa cópia separada do repositório,
e falharam lá. Exceção: os testes de invariância do P1-3, que são prova e não correção (ver o item).

| Achado | Veredito | Ramo | Commit |
|---|---|---|---|
| P1-1 minutos do titular de outro clube | **confirmado** | `claude/r34-fix-titular-por-clube` | `dd11828` |
| P1-2 corte no trimestre, não na data | **confirmado** | `claude/r34-fix-corte-exato` (+ `claude/r34-fix-titular-identidade`) | `2ebaf12`, `bd39d99` |
| P1-3 falta prova temporal ponta a ponta | **confirmado** (lacuna de prova; nenhum vazamento achado) | `claude/r34-fix-invariancia` | `4cde634` |
| P1-4 associação lida como eficácia | **confirmado** | `claude/r34-fix-regua-controles` | `fa8502d` |
| P2-5 deduplicação do xG | **confirmado** | `claude/r34-fix-xg-partida` | `58d18e7` |
| P2-6 heurísticas ditas como certeza | **confirmado** | `claude/r34-fix-linguagem-elenco` | `1e419f7` |

Validação:
- Suíte completa no `1e419f7`: **1.601 verdes, 0 falhas** (`-W error::pandas.errors.Pandas4Warning`); eram 1.580 antes das correções.
- CI no `1e419f7`: Python 3.11, 3.13 e React verdes.
- Testes dirigidos no `bd39d99`: verdes.
- Base real: execução `51698287637` no `fa8502d` (base CHEIA de 3 anos, corte 01/07/2025, 1.343.499 atuações).
  A execução `51701855403` no `bd39d99` refez tudo e comparou de novo os 4 motores. **[corrigido]** Nela, a bateria dos motores abriu a base reduzida do
  site, não a cheia, e com o comprador incompleto; a que vale está na terceira conferência.

## P1-1 — titular escolhido por minutos de outro clube
- **Onde:** `src/validation/backtest.py`, `state_at()` (soma `minutes` por jogador em TODOS os clubes) +
  `_starter_before()` (filtrava pelo `ultimo_time` e ordenava por esse total).
- **Reprodução:** com o atleta "a" (2.800 min no Clube W + 250 no Clube X, último clube X) e o atleta "b" (1.500 min
  no X), o código escolhia "a" como titular do X (3.050 min). O teste dizia exatamente isso:
  `{'modelo': 90.0, 'minutos': 3050.0} != {'modelo': 60.0, 'minutos': 1500.0}`.
- **Correção:** `club_minutes_at()` calcula os minutos por jogador × clube × função na janela (só jogos < corte).
  O titular passa a ser quem mais jogou PELO CLUBE NA FUNÇÃO (≥ 450 min) e cujo último clube antes do corte é esse
  (quem já tinha saído não conta). A nota comparada continua a do estado do jogador na janela (uma por jogador, na
  função em que ele mais jogou) — declarado na docstring.
- **Testes:** `tests/test_r34_fix_titular_clube.py`, com 4 casos: o defeito; minutos só na função; tabela por clube
  com transferência no meio da janela; quem saiu antes do corte. Os 4 falhavam no `f6a90a6`.
- **Efeito na base real:** contratações medidas 1.997 → 1.767; resultado bruto 68,9% × 60,2% → 69,9% × 60,8%
  (+9,1 pontos [4,6; 13,9]). O defeito existia, mas não era ele que produzia o sinal.

## P1-2 — corte no início do trimestre
- **Onde:** `transfers_backtest()` usava `q = _quarter_start(t)`.
- **Correção:**
  - `cut_for(t, mode)` com `mode="exato"` (jogos com data < t) e `"trimestre"`; `_transfer_rows()` aceita os dois.
  - Cada reconstrução custa ~20 s na base real, então corte exato em todas as datas passaria de 1 hora. Por isso o
    relatório completo segue no trimestre, DECLARADO no campo `corte`. **[corrigido em `08325d0`]** Agora todas as contratações usam o corte exato.
  - `cut_sensitivity()` mede, nas MESMAS transferências de 20 datas sorteadas (semente fixa), o que muda.
- **Testes:** `tests/test_r34_fix_corte_exato.py`:
  - modo exato conta os jogos entre o início do trimestre e t, mas não os da própria data t;
  - a sensibilidade mede as mesmas transferências;
  - "titular mudou" compara o jogador.
- **Base real (`51698287637`):** 345 transferências nas duas versões, 133 com titular medido nas duas.
  - **decisão passa/barrado igual em 94,7%** (passa 39 no trimestral × 42 no exato);
  - nota do contratado muda pouco: mediana 0,3, 90% até 1,92;
  - no corte exato a separação persiste (virou jogador 79,1% × 67,4%).
- **Correção da minha própria métrica (`bd39d99`):** o "titular mudou 30,7%" desta execução comparava os MINUTOS do
  titular, não quem ele é — no corte exato os minutos crescem mesmo sem troca de titular, então o número estava
  inflado. Agora compara o jogador e mostra os minutos à parte. Na medição final o jogador titular muda em cerca de 12% dos casos.

## P1-3 — invariância temporal ponta a ponta
- **Teste novo** (`tests/test_r34_fix_invariancia.py`): banco → `load_games` → `state_at`/`club_minutes_at` (cache)
  → `_transfer_rows` → `starter_rule`, nos dois cortes. A partir da data da transferência (inclusive) o teste:
  - põe notas e números absurdos;
  - insere partidas novas na data e depois;
  - insere atletas novos nos clubes de destino.

  Resultado: nota do contratado, minutos, titular, nota do titular, corte usado e passa/barrado ficam **idênticos**.
  Os jogos da PRÓPRIA data de corte, alterados, não entram no estado exato.
- **O que o teste revelou:**
  1. Uma partida nova inserida na data é juntada à existente pelo carregamento (`EV.player_games`). O teste com
     inserção não provava nada e foi trocado por alterar os jogos que já existem na data.
  2. **A composição da amostra depende de dados posteriores**, por dois critérios de exclusão: "homônimo depois" e
     "clube novo sem jogos no horizonte". É seleção pela possibilidade de medir o resultado, não vazamento na nota.
     Um teste garante que só esses motivos mudam e que quem fica tem os números de antes idênticos. Ainda assim é um
     viés de seleção, que entra nas limitações.
- **Veredito:** a lacuna de prova era real. Os testes passam no código atual (são prova, não correção); o único defeito
  temporal que existia era o do P1-1, que não é vazamento de futuro.

## P1-4 — associação retrospectiva, não eficácia
- **Correção:** `starter_rule()` ganha `controles` e `conclusao`:
  1. **Réguas simples nas mesmas contratações**, com o que já se sabia antes: "minutos antes ≥ os do titular" e
     "nota FotMob/ESPN antes ≥ a do titular". Para cada uma: diferença, IC por jogador e AUC.
  2. **Diferença dentro de grupos parecidos**: função × minutos antes (tercis) × nível do clube novo (tercis da nota do
     titular), com peso de Cochran–Mantel–Haenszel.
  3. **Efeito médio numa regressão logística** com os mesmos fatores.

  O status bruto virou "associação retrospectiva…". A conclusão diz "não prova que USAR a régua melhora contratações"
  e vira "exploratório" quando os controles apagam o sinal ou quando uma régua simples separa tanto quanto ela.
  **[corrigido]** Aqui eu dizia que a idade da época não existe na base. Existe, no pacote do Transfermarkt, que o script não abria (`08325d0`).
- **Testes** (`tests/test_r34_fix_regua_controles.py`):
  - confusão fabricada (virar jogador depende só dos minutos): o bruto "separa", os controles derrubam e a conclusão
    diz "NÃO se sustenta";
  - sinal próprio da régua: resiste aos controles;
  - régua simples que separa mais: aparece;
  - colunas faltando ou amostra pequena: inconclusivo.
- **Base real (`51698287637`), 1.767 contratações:**

  | Régua (informação de antes) | n | diferença "virou jogador" (IC 95%) | AUC |
  |---|---|---|---|
  | nota do laboratório ≥ a do titular (**a régua**) | 1.767 | 9,1 [4,5; 13,3] | 0,567 |
  | minutos antes ≥ os do titular | 1.767 | **12,7 [6,7; 17,7]** | 0,570 |
  | nota FotMob/ESPN antes ≥ a do titular | 1.651 | 9,7 [5,0; 14,9] | 0,558 |

  - Nas 1.651 contratações com as três medidas: régua 9,7 · minutos 11,2 · nota externa 9,7.
  - **Dentro de grupos parecidos: +5,0 pontos [0,2; 10,1]** (1.300 de 1.767 em grupos comparáveis).
  - **Ajustada: +5,7 pontos [0,5; 10,8].**
  - **Conclusão do próprio relatório:** "O sinal resiste aos controles, mas uma régua simples (minutos ou nota externa)
    separa tanto quanto ela: a régua não mostrou valor ACIMA do óbvio — exploratório."
  **[corrigido]** "Resiste aos controles" era frágil: com 300 sorteios a ponta do intervalo encostava em zero, e na execução seguinte passou para o
  outro lado. Desde `f322db0` são 5.000 sorteios e a conclusão não depende de qual lado do zero a ponta caiu.
- **O que isso muda:** a frase da rodada 34 ("a régua separa, +8,7 [4,2; 13,4]") **não sustenta** usar o núcleo como
  filtro. Mais da metade da separação some com os controles, e "quem jogou mais que o titular" separa ao menos tanto.

## P2-5 — deduplicação do xG
- **Onde:** `src/ui/understat_tabs.py`, `club_xg_base()`: juntava só por adversário + 1 dia, ENCADEANDO as datas, e
  ficava com a 1ª fonte da ordenação.
- **Correção:** `dedupe_fixtures()` usa como chave da partida adversário + mando + placar + data a até 1 dia da 1ª
  cópia (sem encadear). A fonte segue uma prioridade explícita (ESPN/Opta > FotMob > OpenPlay > …) e as fontes juntadas
  ficam na coluna `fontes`.
- **Testes:** `tests/test_r34_fix_xg_partida.py`, com 4 casos: mando trocado; mesmo mando e outro placar; mesma
  partida de duas fontes, com a prioridade e a procedência; três jogos seguidos sem encadear. Os 4 falhavam antes.
- **O que não foi usado:** a competição não entrou na chave porque as fontes escrevem o mesmo torneio de jeitos
  diferentes ("Brazil Serie A" × "Brasileirão") e isso separaria cópias da mesma partida. O placar faz esse papel.
  **[corrigido em `a02ead9` e `0901fdd`]** Agora a competição entra, com o nome unificado, e os atletas das duas escalações decidem os casos que sobram.

## P2-6 — heurísticas de elenco
- **Correção:**
  - Saem "pode ser liberado", "fim de ciclo" e "sucessor no elenco".
  - Entram "possível excedente" (com o critério e o aviso de que ele não vê lesão, contrato nem o que o técnico pensa),
    "Alerta de planejamento" e "opção interna com nota parecida".
  - O cartão do Raio-X mostra o critério e que "a idade sozinha não prevê queda".
- **Testes:** `tests/test_r34_fix_linguagem_elenco.py` falhava antes e passa.

## O que fica pendente / limitações
- **[corrigido]** Aqui estava: relatório no corte trimestral, exato só em 20 datas. Agora o exato vale em tudo e o trimestral é a comparação.
- Viés de sobrevivência (só quem jogou no clube novo) e seleção da amostra pelo horizonte (P1-3).
- Nota por desempenho, não a oficial. **[corrigido]** Idade e valor de mercado da época existem e entram na conta.
- **Núcleo continua desligado.** Com o resultado do P1-4, a minha recomendação é NÃO ligar o núcleo como filtro das
  abas; no máximo como informação ("régua do elenco"), ao lado de "jogou mais que o titular", que é tão bom quanto.
- G10: depende da nova conferência do ChatGPT sobre estes commits.
