# Rodada 28u — resposta do Claude à seção 18 da Mesa (21/12/2026)

Base: `main` em `b022336`. Cada tarefa num ramo e num PR em rascunho próprio. **Nenhum merge e nenhuma
publicação sem aprovação humana.**

## 1. O que foi entregue nesta rodada

| Ticket | PR | O que mudou | Teste que falha antes e passa depois |
|---|---|---|---|
| TIL-DATA-037 (P0) | #45 | `catalog.overview_kpis`: os cartões do topo de Dados & Fontes têm, cada um, chave, valor, método e insumos próprios. "boxscore / placar" virou dois cartões (6 no total). Sem data → "—" e valor `None`. | `tests/test_r28u_proveniencia.py` (a função não existe na main) |
| TIL-SEC-044 | #46 | Commit do PR #44 (ChatGPT, autoria mantida) + testes: ordem `gate.require` < `prefetch` < `first_run_gate` lida no código; visitante barrado não dispara download; 5 aberturas autorizadas sobem 1 thread. | `test_senha_vem_antes_de_qualquer_preparacao_da_base` falha na main |
| TIL-FUT-047 | #47 | Campo neutro na tela (padrão ligado em "Final"); ida achada pela chave canônica da competição ("UEFA Champions League" = "Champions League"), nunca de outra competição; massa fora da matriz 0–7 medida (`omitted_mass`) e avisada acima de 0,5%; pênaltis 50% × 50% como premissa declarada (`PENALTY_PREMISE`); rótulo "Previsão-base" com modelo (`MODEL_VERSION`) e mando. | `tests/test_r28u_previsao.py` |
| TIL-FUT-049 / SQUAD-062 | #47 | Painel "🔋 Carga e recuperação" na aba de escalações do pré-jogo, XI provável dos dois times, do mais carregado para o sem dado, com o texto de limites. Jogo sem minutos na fonte é dito ("a carga pode ser maior"), não vira descanso. Nota, chance de começar e 1X2 não mudam. | idem |
| TIL-FUT-050 | #47 | Próximos jogos do clube pelo calendário UTC (ESPN/FotMob) em horário de Brasília; sem ele, agenda do open-matchday com o aviso de que o fuso NÃO é informado (o "CET-1" era uma afirmação sem base). | idem |
| TIL-SCOUT-058 | #48 | `SCOUT_WEIGHTS` + `score_parts`: valor, peso, pontos e "sem dado — valor neutro" de cada parte da nota da indicação; dossiê com "🧮 Como a nota da indicação foi feita"; `weight_sensitivity`. A nota e a ordem não mudam. | `tests/test_r28u_scout_pesos.py` (200 casos contra a fórmula antiga) |

## 2. Respostas às 18 perguntas da seção 18.5

1. **Fonte primária e precedência.** `src/data_hub/consolidate.py::PRECEDENCE`, campo a campo. Fonte com lances
   vem antes da agregada; xG: openplay > statsbomb > understat > api_football > espn. Valores divergentes vão para
   `source_divergences` e nunca viram média. Página do jogo: `service.stats_sibling` (irmã só com placar igual e
   candidato único).
2. **Níveis.** `src/data_hub/registry.py::DataLevel`: EVENTS (lances com coordenadas), BOXSCORE (estatísticas,
   escalações e linha do tempo reais), RESULT (só placar), SIMULATED (gerador), UPLOAD (arquivo do usuário).
   DERIVED/OFFICIAL/SIMULATED são o *tier de proveniência* (`src/canonical/provenance.py`), outra coisa. A busca
   mostra o nível no cartão; o jogo mostra o selo de profundidade (`depth.py`).
3. **N mínimo.**
   - Por 90 só com 30+ min (Assistente).
   - Radar do jogo: 20+ min.
   - Rankings: ≥ 900 min e ≥ 35% dos minutos do time para "temporada" (`evaluation.py`).
   - Funções FM: 450+ min.
   - Previsão: encolhimento para 1,35 com poucos jogos e N efetivo na tela.
   - Pré-jogo: "escancarado" com ≥ 5 jogos, "indício" com < 3.

   Falta: um mínimo por métrica numa tabela única (proposto para a TIL-MATCH-051).
4. **Período.** Depende da tela, e o rótulo diz qual:
   - previsão: últimos 40 jogos com estatísticas (peso pela metade a cada 12);
   - provável XI: 50/35/15 entre temporada, últimos 5 e último jogo;
   - carga: 7/14 dias;
   - painel do clube: temporada da liga escolhida;
   - Scout: último ano, com peso no tempo.
5. **Ausente → zero ou neutro.**
   - Sem minutos = "sem dado" (`load.py`).
   - xG/PPDA sem dado = None (27p).
   - **Neutros que continuam:** qualidade 48 e urgência 50 na nota da indicação, agora marcados na tela (#48); nota
     ausente = 40 no algoritmo húngaro do melhor XI (TIL-SQUAD-060, pendente).
   - Na carga, minuto NaN entra como 0 na soma, agora com aviso (#47).
6. **Medido, derivado, estimado, simulado.** Selo em cada KPI (`components.kpi` exige proveniência). Estimativas
   ditas no texto: previsão, carga, posição aproximada da narração, acerto de passe deduzido da ESPN, potencial.
   Simulação: Laboratório e jogos SIMULATED.
7. **Identidade.**
   - `engine.assign_person_ids`: id da FotMob; sem id, mesmo nome no mesmo clube.
   - `identity_sanity` confere a ficha contra os jogos.
   - `merge_cross_source_duplicates` exige ≥ 50% dos mesmos jogos.
   - `_country_guard` separa Barcelona de Barcelona SC.
   - Seleção principal e base ficam separadas do clube.
8. **Normalização.**
   - Percentil dentro da função e da competição (`evaluation.py`).
   - Ações defensivas ajustadas pela posse.
   - Adversário pelo PageRank.
   - Dupla contagem conhecida: a viabilidade (32%) usa valor de mercado e verba, e a qualidade (27%) já leva
     reputação de mercado. Por isso o dossiê agora separa as duas (#48).
9. **Validado fora da amostra.**
   - Previsão: 236 jogos, corte temporal `before`.
   - Intenção do Assistente: prova real separada.
   - Rede de perigo: GroupKFold por partida.
   - Nível das ligas: aprendido com pares de jogadores.
   - **Só regra de negócio, sem validação:** pesos do Scout, potencial, carga, plano de jogo e índice fuzzy.
10. **Corte temporal.** `team_strength(before=data)` → `team_history._matches` com `match_date < ?` (estrito: o
    próprio jogo e o mesmo dia ficam fora). O backtest (`scripts/sondagem_28t.py`) usa o corte em cada jogo. Na tela,
    a previsão usa os dados até hoje, como deve ser para jogo futuro.
11. **Calibração.**
    - Existe calibração por faixa de vitória do mandante: previsto 0,30/0,41/0,55/0,69 × real 0,23/0,44/0,60/0,75.
    - Por liga: só gols previstos × reais.
    - **Não há** diagrama de confiabilidade por liga com intervalo. Fica para um próximo PR, com bootstrap por jogo,
      rodado no GitHub Actions com a base real.
12. **Fonte parada.**
    - `freshness.py` marca a fonte: em dia / atrasada / parada.
    - O robô do site grava NO_NEW_DATA, SKIPPED ou FAILED.
    - O Scout com universo incompleto lista as competições que faltam.
    - FotMob 401: para depois de 5 recusas, sem marcar "sem dado".
13. **Cache entre sessões.** `st.cache_data` é global por argumentos. Nenhum cache guarda senha, conta ou
    preferências: login e votos ficam em `session_state`/banco por clube. O cache da previsão tem como chave times,
    competição, data, tipo e neutro. Teste de isolamento entre perfis: pendente (TIL-DATA-064).
14. **Vazio, erro, parcial.**
    - `components.empty_state` / `error_state`: o erro mostra arquivo:linha e grava em `data/erros_tela.log`.
    - Download da base com "Tentar de novo".
    - Offline (sem rede) não é testado por tela: TIL-QA-065.
15. **Arquivos e reversão.** Os arquivos de cada PR estão na tabela da seção 1. Cada PR se reverte com `git revert`
    dos seus commits. Nada mexe no banco, em `data/` ou no `.env`.
16. **Print antes/depois.** Anexado ao PR #45 (Dados & Fontes, base de desenvolvimento). Pré-jogo e Scout precisam de
    elenco com jogos: na base de desenvolvimento ficam vazios. O print com dado real exige a sessão do site, porque a
    ferramenta do Opera da Mesa não clica.
17. **O que NÃO muda nesta rodada.**
    - Overall e potencial do Scout.
    - Ordem das indicações.
    - Previsão-base com mando (só muda se o usuário marcar neutro).
    - Chance de começar.
    - Rankings, Assistente, senha global, perfis de licença.
18. **Decisão humana.**
    - Merge e publicação dos PRs #45–#48.
    - Fechar o #44 (o commit dele está no #46).
    - Tirar a reputação de mercado da qualidade usada na indicação: muda a ordem das sugestões.
    - Trocar a premissa 50/50 dos pênaltis por dado.
    - Mostrar ou não as telas técnicas escondidas (TIL_MOSTRAR_IA / TIL_MOSTRAR_RANKINGS).

## 3. Onde a auditoria não se confirma no código

- **"A chamada da tela não expõe o neutro"**: confirmado e corrigido (#47).
- **"team_loads pode subcontar dois jogos no mesmo dia"**: verdade em teoria. Não se troca por `match_id`, porque a
  mesma partida em duas fontes tem dois `match_id` e voltaria a ser contada em dobro. Jogador profissional com dois
  jogos oficiais no mesmo dia não acontece na prática. Mantido e documentado.
- **"Backtest sem corte temporal"**: o corte existe e é estrito (pergunta 10).
- **"Horário CET-1"**: a fonte não informa o fuso; a frase foi retirada (#47).

## 4. Próximos passos propostos (um PR cada)

1. TIL-FUT-047b: diagrama de confiabilidade por liga e faixa, com intervalo por bootstrap, na base real (GitHub
   Actions, sem publicar dado).
2. TIL-SQUAD-060: nota ausente = 40 no melhor XI → marcar "sem nota" e mostrar o critério.
3. TIL-FUT-046/048: cenários "sem atleta X", "XI oficial" e "rotação" como what-if, com a base intocada.
4. TIL-DATA-064: teste de isolamento de cache entre sessões.
5. TIL-QA-065: matriz de rotas com AppTest do Streamlit (abre cada rota com a base de teste).
