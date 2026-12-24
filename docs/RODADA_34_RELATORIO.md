# Rodada 34 — Missão de excelência (24/12/2026)

Ramo isolado `claude/r34-excelencia`, criado de `5c73279` (só o documento da auditoria R32 sobre o código `57e05be`
da rodada 31). **Sem merge na `main`, sem publicação no site, sem mexer em banco, secrets ou cobrança.**

Ferramentas que eu tive de verdade nesta sessão: repositório + terminal num container Linux (testes, navegador
Chromium/Playwright com a base de DESENVOLVIMENTO pequena), `gh api` REST no repositório (disparar o
`site-diagnostico.yml`, que roda com a base REAL do site num computador do GitHub e só devolve contagens/tempos).
Não tive: o PC do usuário, a base de 19 GB local, o Google Doc da Mesa para editar (`canEdit: false`), nem revisão de
outra IA nesta rodada — a revisão independente está PENDENTE (ver item 12).

## 1. Estado do ramo
- Inicial: `5c73279` (= código `57e05be`, 1.540 testes verdes na rodada 31).
- Final: ver o último commit do ramo (este documento vai num commit SEPARADO do código testado — item 20).

## 2. Lotes (SHA de cada um)
| Lote | SHA | O quê |
|---|---|---|
| L1 | `476f8cd` | "Equipe de agentes" → "etapas de conferência"; contrato e tempo por etapa; 2 falhas caladas corrigidas |
| L2 | `5a6b9dd` | Abas do Understat só com dado guardado; `match_picker.py` removido |
| L4 medição | `53f7992` | `raio_x_clubes.py` mede leituras, etapas e o perfil da 1ª pergunta |
| L5 prova | `58f4877`, `d3f4850` | Bateria dos 4 motores do Scout na base real |
| L4 correção | `ed32299` | Âncora das notas 23–47× mais rápida, resultado idêntico |
| Chat | `af25b31` | "e para a lateral esquerda?" mantém clube e filtros; idade mínima passa a valer |
| Escalação | `191db08` | 3 leituras do rival viram 1 aba com seletor; plural do "Quem decide" |
| L5 núcleo | `9ce78bc` | Núcleo canônico experimental (`TIL_SCOUT_NUCLEO=1`) |

## 3. Arquivos alterados (código)
`src/intelligence/agents/team.py`, `src/intelligence/agents/query.py`, `src/ui/pages/assistant.py`,
`src/ui/pages/squad_xray_view.py`, `src/recruitment/opportunities.py`, `src/recruitment/core.py` (novo),
`src/ui/understat_tabs.py` (novo), `src/ui/pages/players_search.py`, `src/ui/pages/clubs.py`, `src/ui/pages/squad.py`,
`src/ui/pages/scout.py`, `src/scout/overall.py`, `src/ui/match_picker.py` (removido),
`scripts/raio_x_clubes.py`, `scripts/motores_scout.py` (novo), `.github/workflows/site-diagnostico.yml`;
testes `tests/test_r34_*.py` (7 arquivos, 30 testes).

## 4. Corrigido
- **Auditor calado**: com ganho desconhecido dava `TypeError` em `round(None)` e os vetos dele sumiam sem aviso.
- **Varredura calada**: mercado sem a coluna `potencial` derrubava a etapa Scout (`numpy.bool.fillna`) — o "Raio-X do
  Cruzeiro" da fixture devolvia 0 nomes; agora 4. (Mudança de comportamento documentada: antes era erro escondido.)
- **"e o lateral esquerdo?"** era procurado como NOME de jogador.
- **"mais de X anos"** era lido da pergunta e nenhuma etapa usava (agora o Auditor barra abaixo do mínimo).
- **Âncora das notas** (`overall.anchor_to_references`): 908 buscas varrendo o mercado inteiro com pandas — causa de
  ~10 s da 1ª pergunta. Agora índice por clube/núcleo do nome: 6.815 linhas 6,55 s → 0,28 s; 21 mil linhas
  13,5–14,2 s → 0,29–0,31 s. Tabela e auditoria IDÊNTICAS (teste guarda a regra antiga e compara 3 sementes).
- **Plural**: "1 gols e 1 assistências nos últimos 1 jogos" → "1 gol e 1 assistência no último jogo".

## 5. Consolidado
- Pré-jogo: "Leitura do rival", "Modelo de jogo do rival" e "Relatório do olheiro" → uma aba **🔍 Rival** com
  seletor (8 → 5 abas). Nenhum conteúdo removido; conferido no navegador (as 3 partes abrem sem erro;
  `docs/evidencias/r34/escalacao_aba_rival_unica.png`).
- Não consolidado (decisão de produto): os dois campinhos da Escalação (o do pré-jogo mostra o rival ao lado).

## 6. Removido
- `src/ui/match_picker.py`: sem referência em `src/`, `apps/`, `scripts/`, `tests/`, `app.py` nem import dinâmico.
  Voltar: `git revert 5a6b9dd` (ou `git checkout 57e05be -- src/ui/match_picker.py`).
- Abas do Understat VAZIAS (escondidas, não apagadas): aparecem sozinhas quando há linha guardada. Nenhum dado apagado.

## 7. Funcionalidades novas
- Chat: seguimento que troca UM filtro ("e zagueiro?", "e até 3 milhões?", "e com até 23 anos?", "e de graça?"),
  com 1ª linha dizendo o que mudou e o que ficou.
- Contrato por etapa de conferência (lê / entrega / barra quando), tempo em ms, quem barrou, erro só com o tipo —
  expander "🧾 Como esta resposta foi conferida (etapas)".
- Núcleo canônico do Scout (experimental, desligado).

## 8. Motor do Scout
Provado na base real (`site-diagnostico.yml` com `motores=sim`, rodadas 51686402537 e 51688565540): os 4 motores
quase não concordam (A∩B = 0 em 18 de 20 posições) e a régua do Raio-X barra a maioria dos nomes das outras abas.
Com o núcleo (linha exata do mercado):

| Aba | passa na régua do elenco | barrado | outros (ambíguo / posição fora do raio-X) |
|---|---|---|---|
| Top 5 | 19 | 66 | 13 |
| Recrutamento | 13 | 60 | 5 |
| Joias U23 | 23 | 62 | 5 |

Motivos dos barrados: abaixo do titular/nível 95 · idade 55 · posição 35 · preço 3. Barcelona: o Recrutamento não acha
nenhum lateral/zagueiro (0 nomes). `src/recruitment/core.py` é a régua única: com `TIL_SCOUT_NUCLEO=1` os cartões do
Top 5/Três melhores e a tabela das Joias mostram "Régua do elenco (experimental)". **A ordem das abas não muda e
nenhuma nota é recalculada.** Trocar a ordem/filtragem de produção pelo núcleo fica para depois da revisão.

## 9. Antes × depois
- Chat (fixtures): texto idêntico fora a troca de rótulos; recomendados e vetos idênticos (exceto a correção do item 4).
- Notas: idênticas (âncora). Núcleo: concorda 100% com a lista do Raio-X na fixture (teste).
- Raio-X na base real, 1ª pergunta do Cruzeiro: 49,2 s → 39,2 s (16 s são o download da base, uma vez por servidor;
  ~5 s o catálogo, uma vez por processo). Outros clubes: 5,7–8,3 s → 3,5–4,1 s.

## 10. Backtests
Nenhum novo nesta rodada. O de `src/validation/backtest.py` (rodada 29) continua válido; o núcleo ainda não foi
testado no tempo (prever quem virou titular depois) — é o próximo passo antes de virar produção.

## 11. Testes
- Suíte completa no `9ce78bc`: **1.570 verdes, 0 falhas** (`-W error::pandas.errors.Pandas4Warning`, 199 s).
- CI no `9ce78bc`: full-regression Python 3.11 e 3.13 + React — verde.
- Prova fixa do Assistente: 232/232.

## 12. Revisão independente
Não houve nesta rodada (nenhuma outra IA/humano revisou estes commits). Não declaro como revisado.

## 13. Desempenho
| Medida | Valor | Onde |
|---|---|---|
| Import das telas principais | ~0,5 s (centro da partida 1,6 s) | container |
| Raio-X 1ª pergunta (processo frio) | 39,2 s | base real, GitHub Actions |
| Raio-X outros clubes | 3,5–4,1 s | idem |
| Raio-X 2ª pergunta do mesmo clube | 0,5 s | idem |
| Âncora das notas, 21 mil linhas | 0,3 s (era 14 s) | sintético |
Meta "< 10 s na 1ª consulta": **atingida com o app já aberto**; NÃO atingida em processo frio (download + catálogo +
régua do elenco sobre 1.200 pares por função — cortar a régua mudaria notas, proibido).

## 14. Monitoramento
Sem mudança. Existem: vigia diário (`til-vigia.yml`, 08:41), site acordado a cada 6 h, robô diário 06:23 — todos só
rodam a partir da `main`. Não há monitoramento em tempo real nem 24 h. A bateria dos motores é manual
(`site-diagnostico.yml`, `motores=sim`). Proposta: rodar a bateria 1×/semana quando o núcleo for para a `main`.

## 15. Banco
Nenhuma alteração de esquema, nenhuma gravação, nenhum backup tocado.

## 16. Fontes e licenças
Understat continua fora do ar (conferido 24/12: "We will come back soon"). Alternativa legítima já na base: xG
Opta pela ESPN core — ainda NÃO alimenta as abas antigas do Understat (pendente). Nenhuma fonte nova.

## 17. Limitações
- Núcleo desligado; ordem das abas continua a de cada motor.
- Processo frio do Raio-X > 10 s.
- "Etapas de conferência" continuam regras fixas em sequência — não são IAs independentes (o texto diz isso).

## 18. Problemas em aberto
Os dois campinhos da Escalação; Joias sem comparação com o elenco (o núcleo mostra, desligado); Recrutamento vazio para
o Barcelona; xG da ESPN nas abas antigas do Understat; backtest temporal do núcleo; revisão independente.

## 19. Custo de operação
Sem custo novo. Cada bateria na base real: ~10 min de GitHub Actions (dentro da cota grátis).

## 20. SHA testável
Código testado: **`9ce78bc`** (suíte, CI e prova fixa). Este relatório vem num commit à parte, depois dele.

## Portões G0–G10
| Portão | Estado |
|---|---|
| G0 ramo isolado, sem merge/publicação | ✅ |
| G1 testes completos verdes | ✅ 1.570 |
| G2 CI verde no SHA | ✅ 9ce78bc |
| G3 prova fixa do Assistente | ✅ 232/232 |
| G4 segurança (4 conferências a cada commit) | ✅ |
| G5 antes × depois exato onde prometido | ✅ notas/Chat; núcleo desligado |
| G6 base real medida | ✅ 2 execuções |
| G7 desempenho na meta | ⚠️ só com o app aberto |
| G8 navegador (telas mexidas) | ✅ base de desenvolvimento |
| G9 backtest temporal do núcleo | ❌ pendente |
| G10 revisão independente | ❌ pendente |

**Não está "pronta"**: G9 e G10 faltam e G7 é parcial.
