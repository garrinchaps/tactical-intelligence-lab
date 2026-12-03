# Quadro de tarefas da equipe multi-IA

Atualizar este arquivo junto com Issues/PRs. O GitHub é a fonte de verdade para estado, autoria e evidências.

| ID | Tarefa | Responsável | Estado | Evidência / bloqueio |
|---|---|---|---|---|
| TEAM-001 | Publicar protocolo de operação e isolamento | ChatGPT | Em revisão | PR desta branch |
| TEAM-002 | Ativar revisão automática Claude em PRs | Claude Code / proprietário | Bloqueado | Requer CLAUDE_CODE_OAUTH_TOKEN cadastrado como Actions Secret |
| TEAM-003 | Ativar equipe persistente Cline no PC | Cline / proprietário | Pendente | Requer Cline CLI, modelo/provedor gratuito configurado e PC ligado durante a execução |
| TEAM-004 | Fazer primeira revisão cruzada real | ChatGPT + Claude + Cline | Pendente | Só marcar concluída após pareceres/logs/commits verificáveis |
| TEAM-005 | Avaliar integração de Gemini/Adapta/Perplexity/OpenCode | Proprietário + ChatGPT | Pendente | Só integrar se houver acesso autorizado, sem API paga e sem enviar dados privados |
| TEAM-006 | Definir CI mínimo obrigatório para PRs | Cline | Pendente | Inventariar workflows e testes existentes antes de alterar |

## Regras de atualização

- Estados permitidos: Pendente, Em andamento, Bloqueado, Em revisão, Concluído, Descartado.
- Toda conclusão precisa de link de PR/commit, log ou resultado verificável.
- Não marcar agente como responsável por execução até existir evidência de que recebeu e executou a tarefa.
- Se uma integração exigir cobrança, cartão, segredo indisponível ou acesso não autorizado, manter bloqueada e propor alternativa.
