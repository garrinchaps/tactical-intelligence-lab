# Scout & Planejamento

## Objetivo

A Sala de Scout transforma o elenco e o histórico disponível do clube em um plano de mercado auditável. O módulo não tenta prever uma negociação como se tivesse acesso a conversas de agentes, salários privados ou orçamento aprovado. Ele combina evidência esportiva, referência de mercado, contexto competitivo e heurísticas explícitas.

## Dados utilizados

| Camada | Fonte local | Uso |
|---|---|---|
| Cadastro de mercado | \`tm_jogadores\` | Posição, idade, nacionalidade, clube cadastrado, contrato e valor de referência |
| Histórico de valores | \`tm_valores\` | Última avaliação disponível, média/variação dos últimos 12 meses |
| Histórico de jogos | \`match_player_stats\` + \`matches\` | Minutos, nota e estatísticas por jogo/temporada, até cinco anos |
| Escalações e treinador | \`match_lineups\` | Clube observado, posição em campo, técnico associado às partidas |
| Estatísticas de equipe | \`match_team_stats\` + \`matches\` | Diagnóstico recente do clube e referência por competição |
| Avaliações externas | tabelas \`sm_*\` aceitas por \`D.external_ratings()\` | Sinal secundário de avaliação, quando houver correspondência segura |

A cobertura depende do que já foi sincronizado. Uma base ausente não é substituída por número inventado. O dossiê mantém campos vazios e nível de confiança quando a evidência não existe.

### Reconciliação de elencos

O cadastro do Transfermarkt é cruzado com aparições recentes no banco de partidas. Se um jogador aparece por outro clube nos últimos 150 dias, o módulo pode exibir esse clube como **observado em campo**, preservando o registro do Transfermarkt em separado. Isso é um indício para auditoria, não prova documental de transferência.

O universo também pode incluir atletas que não estejam cadastrados na base de mercado quando há pelo menos quatro jogos e 450 minutos no período de 12 meses, com aparição nos últimos 180 dias e posição identificável. Para esses jogadores, idade, valor e contrato continuam desconhecidos.

Homônimos ambíguos são excluídos das recomendações automáticas em vez de receberem estatísticas de outro atleta.

## Qualidade (overall) — nota HÍBRIDA, não é desempenho puro

> Correção da rodada 28v (TIL-SCOUT-096): versões antigas deste documento diziam que o valor de mercado não entrava
> na nota. **Isso não corresponde ao código.** O texto abaixo descreve o que o programa faz hoje.

A nota oficial do Scout (`qualidade`, mostrada como **Overall 0–100**) é feita em duas etapas:

1. `engine.add_quality_scores` — por função (goleiro, zagueiro, lateral, volante, meia, ponta, centroavante), cada
   indicador por 90 minutos vira percentil entre atletas da mesma função. A média ponderada é puxada para 50 pelos
   minutos (`min/(min+900)`) e pela cobertura dos indicadores. Esse número de **desempenho** depois é misturado com:
   - **nível do clube/liga** — percentil do valor do elenco do clube (45%) e da mediana dos clubes da liga (55%), ou
     seja, um nível medido por **valor de mercado** dos elencos;
   - **reputação de mercado** — percentil do valor de mercado na função (o maior entre o valor atual e 80% do pico de
     3 anos), com peso de 30% (45% para jovem ≤ 23 no topo do mercado), proporcional aos minutos do ano.
2. `overall.finalize_overall` — reescala para a régua 0–100 tipo FC combinando reputação ajustada pela idade (R),
   desempenho (P), nota média da FotMob ajustada pela liga (T) e nível da liga (L), com pesos FIXOS (60/10/20/10, `docs/METODOLOGIA_DA_NOTA.md`), ajustes por
   liga/Brasil/idade/fase/seleção, teto pelos minutos e **âncora nas notas de referência** do usuário
   (`REFERENCE_TARGETS`, "Nome|Clube") para os jogadores listados. `python -m src.tools.por_que_nota "Nome"` mostra
   cada pedaço.

Portanto o overall é uma **nota híbrida** (desempenho + nível + mercado/reputação + referências). Isso é uma escolha de
produto já existente; a rodada 28v **não mudou** a nota nem a ordem.

### Desempenho esportivo puro (coluna separada)

Desde a rodada 28v o universo do Scout tem também a coluna **`qualidade_desempenho`**: só os percentis da função
puxados para 50 pelos minutos e pela cobertura — **sem** valor de mercado, pico de valor, reputação, nível do clube ou
da liga. Lacuna (vazio) com 0 minuto no último ano ou menos de 90 minutos. Limitação honesta: ela **não ajusta pelo
nível da competição** (o único nível disponível hoje é medido pelo valor dos elencos, isto é, mercado); números de
quem domina uma liga fraca aparecem altos. Aparece no painel "A nota por dentro" (página do jogador e dossiê).

Experimento reproduzível (TIL-SCOUT-086): `python scripts/scout_performance_only.py --saida relatorio.md --json r.json`
compara as duas ordens por posição (Top 5/Top 20 que continuam, correlação de Spearman com o valor de mercado, quem
sobe e quem desce, efeito em quem não tem valor de mercado). Só lê a fotografia; fotografias antigas têm o desempenho
refeito a partir de `_perf_raw`/`_conf`. Trocar a nota oficial pela de desempenho é **decisão do dono**.

Quando há avaliação externa correspondente e não ambígua, ela pode entrar como sinal secundário; a nota externa
isolada recebe confiança baixa e é identificada como tal.

## Diagnóstico do clube

A análise considera até 50 partidas recentes com resultado e nível de dados compatível, privilegiando a versão mais rica de um jogo duplicado. As médias a favor/contra são comparadas com jogos da mesma competição disponíveis na base, dentro de uma janela histórica aproximada de um ano.

As necessidades de posição combinam:
- produção/volume ofensivo ou defensivo abaixo/acima da referência competitiva;
- profundidade do elenco e qualidade observada por função;
- urgência calculada para priorizar as vagas.

Não é uma análise de vídeo nem de tracking. A identificação de fraquezas depende da disponibilidade e padronização de estatísticas por partida.

## Índice de Realismo da Transferência

O índice é heurístico, de 0 a 100 (`engine.transfer_realism`), e combina (pesos do código):
- 22%: capacidade financeira proxy do comprador em relação à taxa aproximada;
- 12%: uso/minutagem recente do candidato;
- 10%: diferença de porte do elenco vendedor e comprador;
- 10%: prazo de contrato;
- 24%: adaptação pela nacionalidade (quão comum é na liga do clube);
- 17%: contexto de carreira (titular no auge em clube muito maior = exceção);
- 5% × 72: fator fixo de contexto;
- depois: penalidade de estrangeiros, tetos (adaptação < 40 → 55; carreira < 30 → 45; patamar/fluxo de mercado),
  desconto por rivalidade e +6 para vendedor na 2ª divisão.

Quando falta dado, o fator entra com valor neutro (financeiro 48, uso 48, contrato 52, porte 58, adaptação 50) e o
índice passa a ser **estimado**: a lista `fatores_neutros` diz quais.

Contratos nos últimos seis ou doze meses podem reduzir a taxa aproximada. Jogadores com pouca utilização e qualidade elevada podem surgir como oportunidade de empréstimo. Ausência de informação sobre minutos não é interpretada como reserva.

A capacidade financeira é uma **faixa proxy**, estimada com taxas pagas conhecidas nos cinco anos anteriores e/ou valor do elenco titular. Não é orçamento oficial, não inclui salários, luvas, comissão, impostos, bônus ou concorrência entre clubes. A estimativa de taxa de transferência também não é uma cotação.

A nacionalidade é uma aproximação imperfeita de idioma e adaptação. Dupla nacionalidade conhecida é considerada; dados ausentes não recebem penalidade automática.

As regras de estrangeiros dependem de competição, temporada e definição regulamentar (por exemplo, atletas relacionados por partida versus inscritos). A regra brasileira configurada é identificada no código por temporada e deve ser confirmada contra o regulamento oficial de cada ano antes de uma decisão real. Outras competições permanecem sem limite presumido quando não há regra configurada.

## Compatibilidade tática e sinergia

A compatibilidade combina a qualidade do atleta com capacidades estatísticas coerentes com traços do clube (posse/construção, transição/verticalidade, amplitude/cruzamentos). Se há até cinco jogos do treinador atual no clube, o módulo procura partidas anteriores do mesmo técnico em outros clubes e mistura esses traços com o retrato observado do elenco atual.

A sinergia apresenta companheiros de setor e complementaridades posicionais/estatísticas. Sem dados de tracking, mapas de calor confiáveis ou eventos posicionais completos, ela é uma triagem explicável, não uma medição de movimentos sem bola ou química real.

## Ranking e feedback

A IA pré-filtra candidatos por função e calcula o ranking completo apenas para os candidatos mais promissores de cada
posição, reduzindo custo por atualização de tela.

### Nota da indicação (`score_scout`) — não é o overall

Soma ponderada (`SCOUT_WEIGHTS`, regra do laboratório, sem validação fora da amostra): qualidade 27%, viabilidade
32%, compatibilidade 15%, sinergia 11%, urgência 10%, encaixe na posição 5%. Qualidade ausente entra como 48 e urgência
ausente como 50. **Urgência 0 é 0** (até a rodada 28u um zero virava 50 — TIL-SCOUT-076; os diagnósticos do clube nunca
geram urgência 0, então nenhuma lista real mudou).

Cada parte traz o **status da evidência** (`component_status`, TIL-SCOUT-077):
- **medido** — calculado com as entradas observadas (ex.: viabilidade sem nenhum fator neutro; compatibilidade com 2+
  números, overall conhecido e estilo do clube identificado; urgência vinda do diagnóstico do clube);
- **estimado** — parte das entradas faltou (valor neutro dentro do cálculo), o overall é estimado (seleção de base), ou é
  aproximação por regra (sinergia por posição; urgência padrão da tela);
- **neutro por ausência** — nada observado, entrou o valor do meio (compatibilidade sem números, sinergia sem elenco);
- **indisponível** — não calculado (encaixe sem posição: 0 ponto);
- **simulado** — reservado; nenhum pedaço da nota é simulado hoje.

Depois dos pesos vêm os **ajustes**, todos registrados em `score_ajustes` (regra, valor, razão) e mostrados no dossiê
(TIL-SCOUT-078): motivo de recusa do clube (`_feedback_adjust`), −8 sem overall, −20 para estrela fora do patamar
(teto da viabilidade ≤ 20), limite 0–100, arredondamento a 1 casa e, na tela, os votos 👍/👎 (+3 por voto líquido,
teto ±9). Subtotal (`score_subtotal`) + ajustes = nota da indicação (a conta fecha; teste em
`tests/test_r28v_scout.py`).

**Sensibilidade dos pesos (TIL-SCOUT-079): não há painel na tela.** `engine.final_weight_sensitivity` refaz a nota
FINAL (pesos alternados + os mesmos ajustes + limite/arredondamento + votos) no mesmo conjunto de candidatos que o
`recommend` devolveu e diz quantos do Top 5 de cada posição continuam. É ferramenta de análise (código/script), mede a
sensibilidade da regra, não valida estatisticamente nada. A antiga `weight_sensitivity` só olha o subtotal.

Ao descartar um nome, o motivo e a rejeição são gravados localmente em `scout_feedback`. As próximas buscas usam
motivos agregados e excluem jogadores anteriormente rejeitados, com uma opção para permitir que voltem ao radar. Esse
feedback ajusta a priorização; ele não treina automaticamente os pesos de uma rede neural.

### Características (`traits.py`)

As características medidas (artilheiro, maestro, xerife…) vêm de percentis contra a mesma função com 600+ minutos.
**"Seleção de base" é contagem de jogos, não percentil** (TIL-SCOUT-097): o item leva `contagem` e percentil vazio.
"Grande promessa" pela base exige 3+ jogos e idade **conhecida** ≤ 21 (idade ausente ou estimada pela categoria não
basta); a "Grande promessa" pela precocidade (valor e minutos contra a mesma idade) é percentil de verdade e também
exige idade conhecida.

## Simulação, planejamento e exportação

A simulação executa o algoritmo de melhor XI já existente no projeto para a formação selecionada, antes e depois de adicionar um atleta ou retirar um jogador. As diferenças de médias individuais do XI são **projeções de composição**, não previsões de resultado nem garantia de que o desempenho coletivo aumentará na mesma proporção.

O plano permite marcar jogadores como ficam, saem ou são emprestados; as vendas usam deságio heurístico sobre o valor de referência. O plano pode ser salvo em \`scout_plans\` e exportado em Markdown ou PDF.

## Leituras importantes

- “Qualidade”/overall é nota híbrida (desempenho + nível + reputação de mercado + referências); o desempenho puro está em `qualidade_desempenho`.
- “Realismo” é uma estimativa explicável, não probabilidade contratual calibrada com histórico de negociações.
- “Compatibilidade” e “sinergia” são indicadores de triagem enquanto não houver tracking e eventos posicionais para todos os atletas.
- Camisas/ uniformes de temporada não são atualizados por este módulo; o repositório não dispõe de uma fonte consolidada de kits licenciados.
- A disponibilidade de fotos de atletas depende de uma fonte de imagem confiável; onde não houver, a interface usa iniciais em vez de inventar uma foto.
- Antes de uma janela real, os dados de clube, contrato, nacionalidade, valores e regulamentos devem ser conferidos nas fontes oficiais mais recentes.
