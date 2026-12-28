# Rodada 32 — Auditoria, diagnóstico e plano (Fases A–C)

Data: 24/12/2026 · Autor: Claude (sessão de trabalho do ramo `claude/gifted-knuth-q93cbz`).
Escopo: **só leitura**. Nenhum código de produto foi alterado nesta etapa. Nenhum merge e nenhuma publicação.
A Mesa (Google Doc) continua sem permissão de edição para esta sessão (`canEdit: false`, conferido hoje). Por isso o
conteúdo está aqui, para ser levado à Mesa pelo Matheus ou pelo ChatGPT.

Legenda de prova: **[código]** = conferido lendo o código · **[teste]** = coberto por teste que passa ·
**[visual]** = visto no navegador · **[base real]** = rodado na base real pelo GitHub Actions · **[parcial]** ·
**[planejado]** · **[não encontrado]** · **[contraditório]** · **[não verificável daqui]**.

---

## 1. Estado real do ramo e do commit

| Item | Valor |
|---|---|
| Ramo | `claude/gifted-knuth-q93cbz`, sincronizado com o remoto |
| HEAD | `57e05be` (Rodada 31d) |
| `main` | `380cc51` (Rodada 29, PR #51) |
| Diferença | 10 commits à frente da `main`, 0 atrás · 22 arquivos, +3.871 / −35 |
| Mudanças locais | só `data/processed/reparos_feitos.json` e `data/processed/scout_cobertura.json` (gerados pelo app, pasta `data/` proibida em commit — ficam fora) |
| Rodadas 30 e 31 na `main`? | **Não.** Estão só neste ramo. O site (ramo `site`) ainda é a rodada 29. |

## 2. O que as rodadas 30 e 31 realmente entregaram

| Afirmação | Prova | Onde |
|---|---|---|
| Menu com 5 áreas (Escalação · Scout · Chat · Buscar · Comparar) | [código][teste][visual] | `app.py` `MENU_ORDER` (inclui `rankings`, mas `ai_visibility.main_menu` tira se `TIL_MOSTRAR_RANKINGS` vazio); `tests/test_r30_elenco_agentes.py` |
| Scout abre no Raio-X | [código][visual] | `src/ui/pages/scout.py:1528-1538` — `default="🩻 Raio-X e reforços"` |
| Raio-X A/B/C/D por posição com papéis e porquê | [código][teste][base real] | `src/recruitment/squad_intel.py` `xray/classify`; run 51669429143 |
| Zagueiro com 2 vagas (régua = titular mais fraco) | [código][teste][base real] | `squad_intel.STARTERS={"CB":2}`; teste `test_cb_two_slots` |
| Registro de mercado com status | [código][teste] | `market_intel.py`, tabela `til_market_notes` |
| Notas da conversa (Arana, Fagner, Vitinho…) | [código] **não conferidas em fonte** | `market_intel.SEED_NOTES` — marcadas "informado por você" |
| Reforços por faixa (sem custo/barato/jovem/pronto/acima) | [código][teste][base real] | `opportunities.scan/_band` |
| "Por que não o X?" pela mesma régua | [código][teste][visual][base real] | `opportunities.explain`, `agents/team.why_not` |
| Scout reverso | [código][teste][base real] | `recruitment/reverse.py`; Kaiki 153 clubes em ~2 s |
| Relatório do olheiro (liga, país/idade, mundo) | [código][teste] | `src/scout/player_report.py` |
| "Equipe de agentes" (8 agentes) | [código] **[contraditório com a Mesa]** | `src/intelligence/agents/team.py`: são **8 classes Python determinísticas, chamadas em sequência no mesmo processo**, sem modelo de linguagem, sem paralelismo. O quadro de mensagens é real, os vetos são reais, mas o nome "agentes" sugere mais do que existe. Ver R32-002. |
| Testes | [teste] | 1.540 verdes no HEAD (última suíte completa; nenhum código mudou depois), prova fixa 232/232; r30 = 21 testes, r31 = 14 |
| Velocidade da 1ª resposta do Raio-X | [base real] | Cruzeiro 36,6 s na 1ª pergunta (monta o mercado), demais clubes ~6 s, zagueiro ~0,8 s |
| Funciona no PC do Matheus | [não verificável daqui] | depende de ele rodar `git pull` no ramo |

## 3. Problemas encontrados

| ID | Módulo | Descrição | Evidência | Impacto | Prior. |
|---|---|---|---|---|---|
| R32-001 | Scout | **Quatro motores de recomendação convivem** e podem dar nomes diferentes para a mesma pergunta: (a) `opportunities.scan` (Raio-X, r30/31), (b) `recruitment/needs+dimensions+decide` (aba 🎯 Recrutamento, r29), (c) `_rank_candidates` + `_profile_groups` (Top 5, r21–27h), (d) Joias U23 (r11). | `scout.py:112, 1064, 1676, 1932`; 2.702 linhas em `src/recruitment/` | Contradição na tela ("Top 5 diz X, Raio-X diz que X não passa"), custo de manutenção, 3 lugares para corrigir a mesma regra | P0 |
| R32-002 | Chat | "Equipe de agentes" é uma sequência de regras determinísticas. A Mesa pediu para não simular agentes. | `agents/team.py` (classes `Elenco…Auditor`, `Coordenador.run`) | Honestidade: o usuário pode achar que há várias IAs debatendo | P0 (só texto) |
| R32-003 | Escalação | Campinho editável existe **duas vezes** (aba "🧩 Campinho" e, dentro do pré-jogo, "✏️ Editar o campinho") | `squad.py:1039, 1311` | Duas fontes de verdade para o XI | P1 |
| R32-004 | Escalação × Scout | "👥 Elenco e notas" (Escalação) e "Diagnóstico" (Scout) mostram o mesmo elenco com notas | `squad.py:1311`, `scout.py:1688` | Duplicação; risco de números diferentes | P1 |
| R32-005 | Escalação | Pré-jogo tem **três leituras do rival** em abas separadas ("🔍 Leitura do rival", "🧠 Modelo de jogo do rival", "📋 Relatório do olheiro") | `squad.py:1039-1041` | 8 abas no pré-jogo; o treinador não sabe qual abrir | P1 |
| R32-006 | Jogador / Time | Abas "📈 Temporada (Understat)" e "📈 Temporada (xG)" sempre visíveis, mas o Understat está **fora do ar desde 16/11/2026** | `players_search.py:539`, `clubs.py:452`; CLAUDE.md §6 | Aba que abre sempre vazia | P1 |
| R32-007 | Escalação | "🧪 Jogo hipotético" repete o motor do "🔭 Próximo jogo" com outro rival | `squad.py:1311` | Uma aba a mais pelo mesmo cálculo | P2 |
| R32-008 | Jogador | "💶 Perfil e valor" e "📚 Carreira (Transfermarkt)" vêm da mesma fonte | `players_search.py:426` | Duas abas para um assunto | P2 |
| R32-009 | Time | "🧬 Estilo e tendências" e "🧭 Identidade tática" se sobrepõem (estilo, desenho, consistência) | `clubs.py:359` | Duas abas para um assunto | P2 |
| R32-010 | Desempenho | Tela do jogo importa em 1,63 s (matplotlib/scipy) contra ~0,5 s das demais | `python -m src.tools.medir_imports` (hoje, container) | Abertura do jogo mais lenta | P2 |
| R32-011 | Código morto | `src/ui/match_picker.py` sem nenhuma referência no código, scripts ou testes | grep (hoje) | Peso de manutenção | P3 |
| R32-012 | Raio-X | 1ª pergunta de um clube leva ~37 s na base real (monta o mercado inteiro) | run 51669429143 | Parece travado | P1 |
| R32-013 | Raio-X | Consulta composta de zagueiro do Cruzeiro devolve 0 nomes (7 barrados) sem sugerir afrouxar | run 51669429143 | Resposta "vazia" sem saída | P2 |
| R32-014 | Dados | Notas de mercado da conversa não estão conferidas em fonte; ficam como "informado por você" | `market_intel.SEED_NOTES` | Correto, mas precisa aparecer sempre ao lado da recomendação | P2 |

## 4. Manter (A)

Buscar · Chat (com "Era outra coisa?") · Raio-X e reforços · Busca manual · Planejamento · Mercado e contratos ·
Próximo jogo · Plano de jogo · Onde atacar · Escalações e porquês · Onde sofremos · Notícias (quando há) ·
Comparar (Resumo, Aproveitamento, grupos, Funções, veredito) · Jogador: Visão geral, Jogos, Scout por 90, Carreira,
"Onde ele seria reforço" e relatório do olheiro (abrem sob demanda) · Time: Painel, Jogos, Relatório do olheiro,
Elenco e valores.

## 5. Consolidar (B)

| Elemento | Página | Para onde | Por quê |
|---|---|---|---|
| Top 5 sugeridos | Scout | vira filtro/visão dentro do Raio-X, lendo `opportunities.scan` | mesmo pedido, regra diferente (R32-001) |
| 🎯 Recrutamento (motor r29) | Scout | as 4 dimensões e a decomposição viram o **dossiê** de cada nome do Raio-X; a aba em si vai para área avançada | evita 2 notas de indicação |
| Joias U23 | Scout | faixa "🌱 jovem" do Raio-X + atalho na Busca manual | já existe a faixa |
| Diagnóstico + Elenco e notas | Scout / Escalação | um componente só, usado nas duas | R32-004 |
| Campinho + Editar o campinho | Escalação | um campinho só | R32-003 |
| Leitura do rival + Modelo de jogo do rival + Relatório do olheiro | Escalação (pré-jogo) | uma aba "Rival" com 3 seções | R32-005 |
| Jogo hipotético | Escalação | seletor "rival: próximo jogo / outro time" no Próximo jogo | R32-007 |
| Perfil e valor + Carreira | Jogador | uma aba "Carreira e valor" | R32-008 |
| Estilo e tendências + Identidade tática | Time | uma aba "Como joga" | R32-009 |

## 6. Simplificar (C)

- Chat: o quadro de "agentes" vira **"Etapas de conferência"** — mesma lógica, nome honesto, cada etapa com entrada,
  saída, evidência e tempo gasto (R32-002).
- Raio-X: mostrar progresso e "montando o mercado (só na 1ª vez)" enquanto a 1ª consulta roda (R32-012).
- Raio-X: resposta vazia diz qual regra barrou mais gente e oferece afrouxar só essa regra (R32-013).
- Tela do jogo: importar matplotlib/scipy só quando a seção que usa abrir (R32-010).

## 7. Área avançada (D)

Já escondidos (manter assim): IA do laboratório, Machine Learning, Analista técnico, Laboratório, Rankings
(`TIL_MOSTRAR_RANKINGS=1` mostra), páginas da vitrine (`TIL_VITRINE=1`).
Passar para avançado: aba 🎯 Recrutamento (depois da consolidação), "➕ Adicionar atleta" e "💾 Escalações salvas"
(Escalação), detalhe técnico do traço das etapas no Chat.

## 8. Removível com evidência (F) — nada removido ainda

| Elemento | Dependências conferidas | Proposta | Volta atrás |
|---|---|---|---|
| `src/ui/match_picker.py` | nenhuma referência em `src/`, `app.py`, `scripts/`, `tests/` | remover | `git revert` do commit |
| `src/ui/products.py` | só `tests/test_r29_vitrine.py` | **não remover** (E: fica para a vitrine) | — |
| Abas Understat (jogador e time) | lake `us_jogadores`/`us_partidas`; nenhuma rota de API | **E — esconder enquanto a fonte estiver fora**, sem apagar código nem dado | mostra de novo quando houver dado |

## 9. Desempenho (medido)

| Medida | Valor | Como |
|---|---|---|
| Import das telas principais (Scout, Escalação, Buscar, Chat, Comparar, Jogador) | 0,49–0,53 s cada | `python -m src.tools.medir_imports`, container, hoje |
| Import da tela do jogo | 1,63 s (pior) | idem |
| Raio-X 1ª pergunta / seguintes / zagueiro | 36,6 s / ~6 s / ~0,8 s | base real, run 51669429143 |
| Site (rodada 28v) | 1,6 s por tela, pico 1,75 GB | `site-diagnostico.yml` 22/12 |
| No PC (i7-4770, 16 GB) | **[não verificável daqui]** | rodar `python -m src.tools.diagnostico_lentidao` |

Meta proposta: Raio-X ≤ 10 s na 1ª pergunta (fotografia do mercado pré-filtrada pelo processo de fundo), tela do
jogo ≤ 0,8 s de import. Custo extra: zero (mesmo PC, mesmo plano grátis).

## 10. Prioridades do Scout

1. Um motor só para "quem contratar" (R32-001) — **muda recomendações → comparação antes/depois e aprovação**.
2. Dossiê único por candidato: quem ele substitui, se vira titular, redundância com o elenco, 4 dimensões do r29
   com confiança, preço em faixa, salário/cláusula "não sabemos" (nenhuma fonte aberta tem).
3. "Motor de 25 dimensões": **não construir agora**. Hoje há 15 dimensões medidas por função (`roles.DIMS`) + 4 de
   decisão (r29). Antes de chegar a 25, listar quais têm dado em ≥ 70% dos jogadores; dimensão sem dado entra como
   "não medido", nunca como média.
4. Scout reverso como lista curta (5) com o porquê de cada clube, já existe na base — falta ordenar por chance real
   (fluxo do mercado) e não só por ganho.

## 11. Prioridades do Chat

1. Nome honesto para as etapas (R32-002) e tempo por etapa no traço.
2. Perguntas encadeadas já funcionam ("e o Vitinho?", "por que?", "mais barato?") [teste][visual]; falta "e para a
   lateral esquerda?" trocar só a posição mantendo o clube.
3. Toda recomendação diz quando usa nota "informada por você" (R32-014).

## 12. Escalações, Buscar e Comparar

- Escalação: de 7 + 8 abas para 5 + 5 (R32-003/004/005/007). Muda só a arrumação, não os números.
- Buscar: sem mudança.
- Comparar: sem mudança; radar já explica a escala (28m).

## 13. Dados e fontes

- A matriz de cobertura e a proveniência já existem (`coverage_matrix.py`, `provenance.py`, rodada 29) [código][teste].
- Estados "zero / ausente / não sincronizado / indisponível / amostra pequena / estimado / simulado": existem por
  partes (Scout, Rankings, Escalação). Falta uma função única `data_state()` usada por todas as tabelas — proposta P2.
- Homônimos e times B: regras das rodadas 24–31 (Barcelona × Barcelona SC, Paris FC × PSG, Santos × Santos Laguna)
  [teste]. Sem caso novo achado nesta auditoria.
- Salário, cláusula e vontade do jogador: **nenhuma fonte aberta** — continuam "não sabemos".

## 14. Testes que faltam

- Teste de contradição: para 5 clubes de exemplo, todo nome do Top 5 também passa no Raio-X (vai falhar hoje se
  R32-001 existir de fato — é a prova do problema).
- Teste de que abas de fonte fora do ar não aparecem vazias.
- Backtest do Raio-X sem vazamento: reforços indicados com a base até a data D × quem virou titular depois de D
  (o `src/validation/backtest.py` da rodada 29 já faz isso para a nota; falta para `opportunities.scan`).

## 15. Plano (ordem proposta, um lote por vez, cada um em ramo próprio)

| Lote | Conteúdo | Muda número/recomendação? | Precisa de aprovação antes? |
|---|---|---|---|
| L1 | Nome honesto das etapas do Chat + tempo por etapa | não | não |
| L2 | Esconder abas Understat sem dado; remover `match_picker.py` | não | não |
| L3 | Escalação 7+8 → 5+5 abas (só arrumação) | não | sim (mudança de tela) |
| L4 | Progresso e pré-filtro do mercado no Raio-X | não | não |
| L5 | Motor único de contratação (Top 5/Joias/Recrutamento lendo `opportunities.scan`) | **sim** | **sim — com tabela antes/depois em 5 clubes** |
| L6 | Backtest do Raio-X | não (só mede) | não |

## 16. Riscos

- L5 muda quem aparece nas listas: um nome bom do Top 5 antigo pode sumir. Mitigação: tabela antes/depois.
- Consolidar abas quebra links internos/estado salvo (`scout_tabs`, `sq_main_tabs`). Mitigação: mapear nomes antigos.
- O PC do Matheus ainda pode estar na `main` (rodada 29): o que está aqui não aparece lá até o `git pull` no ramo.

## 17. Arquivos que mudariam

L1 `src/intelligence/agents/team.py`, `src/ui/pages/assistant.py` · L2 `players_search.py`, `clubs.py`,
`src/ui/match_picker.py` · L3 `squad.py`, `matchday_view.py` · L4 `squad_xray_view.py`, `opportunities.py` ·
L5 `scout.py`, `recruitment_view.py`, `opportunities.py` · L6 `src/validation/backtest.py`.

## 18. Resultado dos testes

Nenhum código mudou nesta rodada. Última suíte completa no HEAD: **1.540 verdes**, prova fixa **232/232**.
Medição de import refeita hoje (seção 9).

## 19. O que NÃO está provado

- Velocidade e funcionamento no PC do Matheus.
- Telas no celular (só CSS testado, nenhum aparelho real).
- Que os reforços do Raio-X viram titulares de verdade (sem backtest ainda — L6).
- Notas de mercado da conversa (informadas, não conferidas).
- A contradição Top 5 × Raio-X em números (é provável pelo código; o teste do item 14 mede).

## 20. Próxima decisão do Matheus

1. Aprovar L1, L2 e L4 (não mudam nenhum número) — posso fazer na hora.
2. Aprovar a nova arrumação da Escalação (L3)?
3. Para L5: prefere ver primeiro a tabela antes/depois dos 5 clubes (Cruzeiro, Palmeiras, Corinthians, Barcelona,
   Fiorentina) e só então decidir?
4. Juntar as rodadas 30–31 à `main` e atualizar o site continua sendo decisão sua (a regra da rodada 32 proíbe eu fazer).

## Ideias A–H (avaliadas, nenhuma implementada)

| Ideia | Dá para fazer com o dado que temos? | Recomendação |
|---|---|---|
| A Simulador de contratação | sim (troca no XI + nota da posição) | fazer depois do L5, dentro do dossiê |
| B Talentos escondidos | sim (nota alta × valor baixo × poucos minutos) | já é a faixa "barato/jovem"; não criar tela nova |
| C Planejamento de 3 temporadas | parcial (idade e contrato; sem salário) | depois; com "contrato desconhecido" explícito |
| D Compatibilidade tática | sim (`roles.py`, 42 funções) | entra no dossiê |
| E Radar de oportunidades | sim (contrato acabando + clube restrito) | já é a faixa "sem custo"; alerta semanal opcional |
| F Sinergia | fraco (entrosamento só por jogos juntos) | não agora |
| G Detector de redundância | sim (mesmo perfil que o titular) | entra no dossiê (L5) |
| H Avaliação de risco | parcial (lesões só ESPN, idade, minutos) | entra no dossiê como "risco conhecido" |
