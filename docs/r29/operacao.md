# Rodada 29 — Operação (Agente 11: infra, autonomia e monitoramento)

## Entregue
| Item | Arquivo | Situação |
|---|---|---|
| Níveis de autonomia 1–3 + recusa de 4/5 | `src/ops/actuators.py` (`act`) | ✅ testado |
| Disjuntor por tarefa com backoff (30 min → 24 h), meio aberto, espelho em `source_state` (`disjuntor_ate`) | `actuators.record_result/is_open/close_breaker` + `sync.run_sync` | ✅ ligado na sincronização |
| Dado desatualizado → alerta (1×/24 h) | `check_freshness` (usa `freshness.report`) | ✅ no `run_checks` |
| Contrato da resposta → alerta + quarentena | `check_contract/release` | ⚠️ função pronta e testada; **não chamada pelos conectores ainda** |
| Duplicadas na mesma fonte → fila de revisão | `find_duplicate_matches/queue_duplicates` | ✅ nada apagado |
| Tela lenta / erro recorrente → diagnóstico | `diagnose_perf/diagnose_errors` (data/perf.jsonl, data/erros_tela.log) | ✅ |
| Drift das notas do Scout → selo "calibrado" suspenso | `universe_summary/record_snapshot/restore_seal` | ✅ selo exibido no painel; o Scout ainda não mostra o selo na própria tela |
| Registro append-only com "como desfazer" | `data/ops/atuacoes.jsonl` (fora do git) | ✅ |
| Verificações periódicas | thread `til-ops` no `worker.py` (6 h, tela parada) + CLI | ✅ |
| Painel central de saúde (só dono) | `src/ops/health_panel.py`, `src/ui/ops_view.py`, Bastidores › Sistema | ✅ (montado com a base de teste; não aberto no navegador nesta rodada) |
| Vigia diário | `.github/workflows/til-vigia.yml`, `scripts/vigia.py` | ✅ lógica testada sem rede; **não disparado** (proibido nesta missão) |
| Custos e cenários com fontes oficiais (22/12/2026) | `docs/TIL_AUTONOMY_AND_MONITORING.md` | ✅ |
| Testes | `tests/test_r29_ops.py` (18) | ✅ |

## Decisões
* Disjuntor pela **tarefa** (`espn_resumos`), não pela fonte: o resumo falhando não para a temporada. Quarentena vale
  para a fonte e as subtarefas (`parent_source`).
* Estado em JSON (`data/ops/*.json`, troca atômica) e espelho opcional no `source_state` do banco.
* Testes: `conftest.py` dá a cada teste um `TIL_OPS_DIR` próprio (nada vai para `data/ops` do repositório).
* Vigia usa só `actions: read` (execuções de workflow) para o CI — sem `checks: read`.
* O `site_estado.json` do robô fica no dataset privado do HF; o vigia não tem o token do HF, então lê o estado pela
  conclusão da execução e pelas etapas que falharam (o `SKIPPED_MISSING_TOKEN` já sai com código 3).

## Não feito / limitações
* Ligar `check_contract` em cada conector (escolher os campos obrigatórios por endpoint).
* Selo "calibrado" visível dentro da tela do Scout.
* Workflow do vigia nunca rodou no GitHub (só depois do merge na `main`; agendamentos só rodam no ramo padrão).
* Preço de VPS do cenário "crescimento" é faixa de mercado, não citação.
