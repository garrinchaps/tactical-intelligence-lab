# Reconciliação dos PRs abertos (rodada 28p, 18/12/2026)

Pedido da Mesa (Issue #33): comparar cada PR aberto com a `main` antes de qualquer decisão. **Nenhum PR foi fechado
nem juntado às cegas.** Fechar é decisão do dono. Método: `git cherry main <ramo>` (commit equivalente já na main =
"-") e diff dos arquivos que só existem no ramo.

| PR | Ramo → base | Situação contra a main | Recomendação |
|---|---|---|---|
| #36 (Codex) | `codex/qa-hardening-2026-12-14` → main | **Integrado na rodada 28p** (merge com a autoria do Codex). Faltava um campo no teste novo, que falhava no CI (`KeyError: 'home'`); corrigido no mesmo PR da rodada | fecha sozinho quando o PR da 28p for juntado |
| #28 (ChatGPT) | `chatgpt/fix-empty-evidence-guard` → branch de trabalho | os 3 commits já estão na main (patch equivalente; trazidos na rodada 27x com a autoria dele) | pode ser fechado sem perda |
| #26 (multi-IA) | `ai-team/continuous-coordination-2026-12-03` → `infra/...` | linhagem `recovery/` com história própria. O código de `src/` e `tests/` já veio para a main na 27x (`c2a4058` = `17a6bf8`). Só ficaram documentos (`docs/ai-team/*`, `PROTOCOLO_MULTI_IA.md`, `MATRIZ_LICENCAS_DADOS_PUBLICOS.md`, `ARQUITETURA_CLOUD_CUSTO_ZERO.md`, `AUDITORIA_SUPABASE_2026-12-03.md`), a proposta `supabase/policies/*.sql` e `.github/workflows/claude-pr-review.yml` | não juntar o ramo (reverteria 30+ rodadas). Se o dono quiser os documentos, copiar só eles. O workflow de revisão **não** deve entrar: roda com permissão de escrita ao ver a menção ao robô. A SQL do Supabase não pode ser aplicada por código (regra da Mesa) |
| #25 (infra) | `infra/external-data-plan-2026-12-03` → `recovery/...` | mesma linhagem do #26, sem os documentos `ai-team` | igual ao #26 |
| #23 (Codex) | `codex/fix-scout-roster-final-precedence` → `recovery/...` | código já na main (27x) | pode ser fechado sem perda |
| #7, #6, #5, #4, #3, #2 (Codex) | cadeia `codex/*` de 17/11 sobre `codex/inteligencia-compartilhada` | história paralela de 17/11 (265–340 commits sem equivalente), anterior às rodadas 7–28. Nenhum arquivo existe só lá | não juntar (conflito com tudo). Pode ser fechado; as ideias (cache do Scout, índices, auditoria read-only) foram refeitas nas rodadas 13–27l |
| #1 (Codex) | `codex/revisao-rede-perigo` → main | 8 commits sobre uma main de novembro. Coisas únicas: validação de entrada da rede de perigo, testes de gradiente com L2 e um registro de interações sem texto (`interaction_feedback.py`) | **parte útil trazida na 28p**: a rede recusa rótulo não binário, otimizador desconhecido e tamanhos diferentes (`tests/test_r28p_neural_inputs.py`). O registro de interações não foi trazido: o app já guarda 👍/👎 em `data/learning/` e o Assistente mudou todo desde então. Depois disso pode ser fechado |

Para conferir de novo: `git fetch origin <ramo>` e `git cherry origin/main FETCH_HEAD` (linhas com "+" = commits
que só existem no ramo).
