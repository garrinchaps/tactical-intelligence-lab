# Rodada 34 — Missão de excelência (24–25/12/2026)

> **Atualizado depois das conferências do ChatGPT.** O detalhe, com os números que valem, está em
> [`RODADA_34_TERCEIRA_CONFERENCIA.md`](RODADA_34_TERCEIRA_CONFERENCIA.md). Os itens 8 a 12, 17, 18 e 20 e os portões foram corrigidos aqui.

Ramo isolado `claude/r34-excelencia`, criado de `5c73279` (só o documento da auditoria R32 sobre o código `57e05be`
da rodada 31). **Sem merge na `main`, sem publicação no site, sem mexer em banco, secrets ou cobrança.**

Ferramentas que eu tive de verdade: repositório + terminal num container Linux (testes; navegador Chromium/Playwright
com a base de DESENVOLVIMENTO pequena) e `gh api` REST no repositório — com ele disparei o `site-diagnostico.yml`, que
roda com a base REAL do site num computador do GitHub e devolve contagens e tempos (7 execuções nesta rodada). Não tive:
o PC do usuário, a base local de 19 GB, o Google Doc da Mesa para editar (`canEdit: false`), nem revisão de outra IA ou
pessoa — a revisão independente está PENDENTE (o ChatGPT revisa depois, a pedido do Matheus).

## 1. Estado do ramo
- Inicial: `5c73279` (= código `57e05be`, 1.540 testes verdes na rodada 31).
- Código da entrega inicial: `99ae07c`. Código depois das conferências: **`@@CODE@@`** (ver item 20). Os documentos vão em commit SEPARADO.

## 2. Lotes (SHA de cada um)
| Lote | SHA | O quê |
|---|---|---|
| L1 | `476f8cd` | "Equipe de agentes" → "etapas de conferência"; contrato e tempo por etapa; 2 falhas caladas corrigidas |
| L2 | `5a6b9dd` | Abas do Understat só com dado guardado; `match_picker.py` removido |
| L2b | `8e43bac` | Aba "📈 Temporada (xG)" do clube volta com o xG da ESPN/Opta e FotMob guardada |
| L4 medição | `53f7992` | `raio_x_clubes.py` mede leituras, etapas e o perfil da 1ª pergunta |
| L4 correção | `ed32299` | Âncora das notas 23–47× mais rápida, resultado idêntico |
| L5 prova | `58f4877`, `d3f4850`, `4d313d4`, `089abb3` | Bateria dos 4 motores do Scout na base real |
| L5 núcleo | `9ce78bc` | Núcleo canônico experimental (`TIL_SCOUT_NUCLEO=1`) |
| L5 backtest | `ebbd71b` | A régua do núcleo testada no tempo nas contratações reais |
| Chat 1 | `af25b31` | "e para a lateral esquerda?" mantém clube e filtros; idade mínima passa a valer |
| Chat 2 | `9811baf` | "e se eu mudar para 4-2-3-1?" refaz o raio-X no desenho novo |
| Escalação | `191db08` | 3 leituras do rival viram 1 aba com seletor; plural do "Quem decide" |
| Scout 1 | `fac58e4` | Detector de redundância (quem sobra na posição) |
| Scout 2 | `a061fe2` | Planejamento de 3 temporadas (titular que chega aos 33 e sucessor) |
| Sondagem | `99ae07c` | `sondagem=34`: de onde vem o clube atual de nomes suspeitos |

## 3. Arquivos alterados (código)
`src/intelligence/agents/team.py`, `src/intelligence/agents/query.py`, `src/ui/pages/assistant.py`,
`src/ui/pages/squad_xray_view.py`, `src/ui/pages/squad.py`, `src/ui/pages/scout.py`, `src/ui/pages/clubs.py`,
`src/ui/pages/players_search.py`, `src/recruitment/opportunities.py`, `src/recruitment/squad_intel.py`,
`src/recruitment/core.py` (novo), `src/ui/understat_tabs.py` (novo), `src/scout/overall.py`,
`src/validation/backtest.py`, `src/ui/match_picker.py` (removido); scripts `raio_x_clubes.py`,
`motores_scout.py` (novo), `sondagem_34.py` (novo); `.github/workflows/site-diagnostico.yml`;
8 arquivos `tests/test_r34_*.py` (40 testes). Total: 30 arquivos, +2.032 / −324 linhas.

## 4. Corrigido
- **Auditor calado**: com ganho desconhecido dava `TypeError` em `round(None)` e os vetos dele sumiam sem aviso.
- **Varredura calada**: mercado sem a coluna `potencial` derrubava a etapa Scout — o "Raio-X do Cruzeiro" da fixture
  devolvia 0 nomes; agora 4 (era erro escondido, documentado).
- **"e o lateral esquerdo?"** era procurado como NOME de jogador.
- **"mais de X anos"** era lido da pergunta e nenhuma etapa usava (agora o Auditor barra abaixo do mínimo).
- **Âncora das notas**: 908 buscas varrendo o mercado inteiro — 21 mil linhas 13,5–14,2 s → 0,29–0,31 s, tabela e
  auditoria IDÊNTICAS (teste guarda a regra antiga e compara 3 sementes).
- **Plural**: "1 gols e 1 assistências nos últimos 1 jogos" → "1 gol e 1 assistência no último jogo".
- **Bateria dos motores**: chamava o Recrutamento sem a idade do formulário (16–34) e trazia jogadores de 41–42 anos
  que a tela nunca mostra — corrigido para não exagerar a contradição.

## 5. Consolidado
- Pré-jogo: "Leitura do rival", "Modelo de jogo do rival" e "Relatório do olheiro" → uma aba **🔍 Rival** com seletor
  (8 → 5 abas), nenhum conteúdo removido, as 3 partes conferidas no navegador
  (`docs/evidencias/r34/escalacao_aba_rival_unica.png`).
- Não consolidado (decisão de produto): os dois campinhos da Escalação.

## 6. Removido
- `src/ui/match_picker.py` (sem referência em src/, apps/, scripts/, tests/, app.py nem import dinâmico). Voltar:
  `git revert 5a6b9dd`.
- Abas do Understat vazias: escondidas, não apagadas; nenhum dado apagado.

## 7. Funcionalidades novas
- Chat: seguimento que troca UM filtro ("e zagueiro?", "e até 3 milhões?", "e com até 23 anos?", "e de graça?") e
  "e se eu mudar para 4-2-3-1?" (raio-X do mesmo elenco no desenho novo: 2 volantes no 4-2-3-1, 2 centroavantes no
  4-4-2, 3 zagueiros no 3-5-2; posições que entram e saem; prioridade só entre as posições do desenho).
- Contrato por etapa de conferência (lê / entrega / barra quando), tempo em ms, quem barrou, erro só com o tipo.
- Raio-X: ♻️ redundância (além de titulares + 2 reservas, 25+ anos e < 900 min = pode ser liberado/emprestado) e ⏳
  planejamento de 3 temporadas (titular que chega aos 33 e se há sucessor no elenco) — regras declaradas.
- Clube: aba de xG da temporada com o xG da ESPN/Opta e FotMob guardada (mesma partida de duas fontes conta 1).
- Núcleo canônico do Scout (experimental, desligado).

## 8. Motor do Scout
A tabela que estava aqui (Top 5 19 × 66, Recrutamento 14 × 56, Joias 23 × 62 pela régua do núcleo) foi **retirada**: a bateria daquela época abria a base
reduzida do site, montava o comprador incompleto e barrava os nomes dos outros motores pela régua de um deles. Com o comprador completo, 241 dos 320
nomes do Top 5 e 197 dos 320 das Joias são outros.

A medição que vale (64 buscas, base cheia, 49.587 jogadores, os quatro com o mesmo comprador):
- na tela os motores têm de 0 a 29 nomes em comum em cerca de 300;
- com os **mesmos jogadores e os mesmos filtros**, de 16% a 50% do top 5 é comum, 2 a 12 vezes o que o sorteio daria;
- o que sobra é critério: cada motor responde a uma pergunta diferente. Nenhum está "certo" no lugar dos outros.

`src/recruitment/core.py` é a régua única, experimental. **`TIL_SCOUT_NUCLEO` continua desligado** e a ordem das abas não muda.

Suspeita conferida e descartada (`sondagem=34`): o mercado põe Ferran Torres no Paris Saint-Germain e Álex Jiménez na
Fiorentina — a ESPN tem 8 e 9 jogos seguidos deles por esses clubes em nov–dez/2026 (Jiménez também na FotMob). São
transferências que estão na base, não erro de identidade.

## 9. Antes × depois
- Chat (fixtures): texto idêntico fora a troca de rótulos; recomendados e vetos idênticos (exceto as correções do 4).
- Raio-X sem formação: igual ao de antes (teste).
- Notas: idênticas na troca da âncora. **As correções posteriores mudam notas** (posição, minutos, homônimos, nível das segundas divisões): o antes ×
  depois medido na base real está na terceira conferência, item 7.
- Raio-X na base real, 1ª pergunta do Cruzeiro: 49,2 s → 35,5 s (16 s são o download da base, uma vez por servidor;
  ~5 s o catálogo, uma vez por processo). Outros clubes: 5,7–8,3 s → 4,7–5,1 s; 2ª pergunta do mesmo clube 0,6–0,7 s.

## 10. Backtest (no tempo, sem vazamento)
Resultado da medição final (base cheia, corte em 01/07/2025 para as notas e a data exata de cada uma das 2.786 contratações medidas):

| régua (com o que se sabia antes) | contratações | virou jogador: passa − barrado |
|---|---|---|
| nota do laboratório ≥ a do titular (o núcleo) | 2.271 | +13,7 pontos [9,6; 17,6] |
| **minutos ≥ os do titular** | 2.271 | **+15,7 [11,2; 20,2]** |
| nota externa ≥ a do titular | 2.171 | +11,0 [6,8; 15,2] |
| valor de mercado ≥ o do titular | 1.958 | +12,8 [8,5; 17,3] |

Núcleo − minutos, nas mesmas contratações: −1,9 [−7,1; 3,2]. Descontado o valor de mercado dos dois jogadores: +3,2 [−2,3; 8,9].

**Leitura:** associação retrospectiva e **exploratória**. A régua do núcleo **não mostrou vantagem** sobre "jogou mais minutos que o titular", e o que ela
acrescenta ao valor de mercado não se distingue de zero. Isso **não** justifica ligar o núcleo. As versões anteriores deste item ("+8,7", depois "+9,1" e
"resiste aos controles") foram feitas com cadastro errado, 300 sorteios e defeitos já corrigidos.

## 11. Testes
- Suíte completa no `a061fe2` (mesmo código de `99ae07c` fora o script de sondagem e o workflow): **1.580 verdes,
  0 falhas** (`-W error::pandas.errors.Pandas4Warning`).
- CI no `a061fe2`: full-regression Python 3.11 e 3.13 + React — verde.
- Depois das conferências: **@@SUITE@@ verdes, 0 falhas** no `@@CODE@@`; React 44/44.
- Prova fixa do Assistente: 232/232.

## 12. Revisão independente
1ª revisão do ChatGPT (PR #52, 25/12): não aprovar; 4 achados P1 e 2 P2, todos confirmados e corrigidos em ramos
próprios (`docs/RODADA_34_RESPOSTA_REVISAO.md`). Na 2ª e na 3ª conferências vieram mais exigências, respondidas em
`docs/RODADA_34_TERCEIRA_CONFERENCIA.md`. A **2ª revisão independente do código está pendente**; não declaro como aprovado.

## 13. Desempenho
| Medida | Valor | Onde |
|---|---|---|
| Import das telas principais | ~0,5 s (centro da partida 1,6 s) | container |
| Início do site (base + login) | 6,7 s · 1.461 MB (pico 1.573 MB, limite ~2.700) | base real |
| Raio-X 1ª pergunta (processo frio) | 35,5 s | base real |
| Raio-X outros clubes / 2ª pergunta | 4,7–5,1 s / 0,6–0,7 s | base real |
| Âncora das notas, 21 mil linhas | 0,3 s (era 14 s) | sintético |
Meta "< 10 s na 1ª consulta": atingida com o app já aberto; NÃO em processo frio (download + catálogo + régua do
elenco sobre 1.200 pares por função — cortar a régua mudaria notas, proibido). Maior custo restante medido:
`squad._squad` 25,9 s na 1ª vez, depois 2–4 s.

## 14. Monitoramento
Sem mudança. Existem: vigia diário (`til-vigia.yml`, 08:41), site acordado a cada 6 h, robô diário 06:23 — todos só
rodam a partir da `main`. Não há monitoramento em tempo real nem 24 h. Bateria dos motores, backtest e sondagens são
manuais (`site-diagnostico.yml`). Proposta: bateria + backtest 1×/semana quando o núcleo for para a `main`.

## 15. Banco
Nenhuma alteração de esquema, nenhuma gravação, nenhum backup tocado.

## 16. Fontes e licenças
Understat continua fora do ar (24/12: "We will come back soon"); o xG da aba do clube agora vem da ESPN/Opta e da
FotMob guardada. Nenhuma fonte nova.

## 17. Limitações
- Núcleo desligado; ordem das abas continua a de cada motor. As listas dos motores não podem ser refeitas no passado: só dá para validar a porta de
  entrada de cada um. As demais limitações estão na terceira conferência, itens 7 e 11.
- Processo frio do Raio-X > 10 s.
- "Etapas de conferência" são regras fixas em sequência — não IAs independentes (o texto diz isso).
- Formação no Chat muda titulares e posições, não mede encaixe tático de cada jogador.

## 18. Problemas em aberto
Os dois campinhos da Escalação; Recrutamento com posição vizinha e vazio para o Barcelona; decidir se o núcleo passa a
filtrar as abas (**o backtest não sustenta**; aqui estava escrito o contrário); revisão independente.

## 19. Custo de operação
Sem custo novo. Cada execução na base real: 5–40 min de GitHub Actions (dentro da cota grátis).

## 20. SHA testável
Código: **`@@CODE@@`** (suíte e CI completos nele). Os documentos vêm num commit à parte, sem mudar código.

## Portões G0–G10
| Portão | Estado |
|---|---|
| G0 ramo isolado, sem merge/publicação | ✅ |
| G1 testes completos verdes | ✅ @@SUITE@@ no `@@CODE@@` |
| G2 CI verde no SHA | ✅ `@@CODE@@`; a lista por SHA, com 10 commits intermediários vermelhos, está na terceira conferência, item 10 |
| G3 prova fixa do Assistente | ✅ 232/232 |
| G4 segurança (4 conferências a cada commit) | ✅ |
| G5 antes × depois exato onde prometido | ✅ na âncora; as correções posteriores mudam notas, com o tamanho medido |
| G6 base real medida | ✅ base cheia; as baterias até `c772001` usaram a reduzida e foram refeitas |
| G7 desempenho na meta | ⚠️ só com o app aberto |
| G8 navegador (telas mexidas) | ✅ base de desenvolvimento |
| G9 backtest temporal do núcleo | ⚠️ feito: associação exploratória, **não supera** a régua por minutos; o núcleo fica desligado |
| G10 revisão independente | ❌ pendente: a 1ª revisão do ChatGPT foi "não aprovar"; os achados foram corrigidos e a 2ª revisão foi pedida |

**Não está "pronta"**: falta a revisão independente (G10) e G7 é parcial.
