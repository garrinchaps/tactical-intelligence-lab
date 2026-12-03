# Equipe multi-IA contínua — Tactical Intelligence Lab

**Estado:** estrutura documental e automação de revisão preparadas em branch isolada. Nenhuma integração externa foi autenticada nesta alteração; nenhum segredo foi criado; nenhuma produção foi modificada.

## 1. Objetivo

Coordenar ChatGPT, Cline e Claude como agentes independentes, com espaço para Gemini, Adapta, Perplexity, Cursor, OpenCode e outros quando houver integração real, acesso autorizado e custo adicional zero.

A equipe deve produzir discordância útil, evidência verificável e decisões reproduzíveis. Não deve fabricar consenso nem fingir que um agente executou uma tarefa.

## 2. Arquitetura

- **GitHub é a memória compartilhada:** Issues, PRs, commits, relatórios, decisões e artefatos de CI.
- **Cline é o executor local preferencial:** pode trabalhar no repositório e usar equipes persistentes do Cline quando a versão/instalação e o provedor configurado oferecerem esse recurso.
- **Claude Code é o revisor automático de PR:** o workflow deste diretório executa apenas quando o proprietário abre/atualiza um PR não-draft e o segredo CLAUDE_CODE_OAUTH_TOKEN está configurado.
- **ChatGPT é o arquiteto/revisor independente:** usa o GitHub conectado nesta sessão para inspecionar branches, comparar diffs, criar propostas e registrar revisões. Não fica rodando em segundo plano entre conversas.
- **CI é o árbitro determinístico:** testes, lint, verificações e evidências prevalecem sobre opiniões de modelos.

## 3. Fluxo automático

1. Uma tarefa é registrada em Issue ou no quadro de tarefas.
2. O Cline recebe a tarefa no ambiente local, em branch própria, e implementa/testa.
3. O PR é aberto como draft, com resumo, arquivos, testes, riscos e limitações.
4. Quando o PR deixa de ser draft ou recebe atualização, o workflow solicita revisão independente ao Claude, se OAuth estiver configurado.
5. O CI executa as verificações determinísticas.
6. ChatGPT pode revisar o diff independentemente quando a sessão estiver ativa; divergências são registradas no PR.
7. O autor corrige os achados, publica evidências e mantém o PR draft até os critérios serem atendidos.
8. Merge, deploy, migração, alteração de dados, publicação externa ou ativação de cobrança continuam exigindo autorização explícita do proprietário.

## 4. O que significa “automático e contínuo”

A coordenação do repositório e os gatilhos de CI podem funcionar automaticamente. Os modelos não ficam todos executando 24/7 gratuitamente por mágica:

- Cline com Ollama depende do PC ligado e do modelo local carregado.
- Claude Code depende de uma autenticação de assinatura elegível; sem o segredo OAuth, o workflow deve pular sem fallback pago.
- ChatGPT nesta configuração não é um daemon externo e não envia mensagens para outras contas por conta própria.
- Gemini, Adapta, Antigravity, Perplexity, Cursor e OpenCode só entram no ciclo quando sua ponte real estiver configurada e testada.

Não usar API paga, créditos, overage, trials que possam cobrar ou serviços que exijam cartão para este fluxo.

## 5. Segurança e isolamento

- Agentes só trabalham em branches de tarefa; nunca em main ou branch de produção.
- Nenhum agente recebe permissão de deploy, merge, migração ou publicação.
- Nunca abrir, imprimir, copiar ou transmitir .env, tokens, credenciais, bancos, backups, dados privados ou datasets sem licença para terceiros.
- Não adicionar *.db, .env, data/, data/lake/ ou backups ao Git.
- Não fazer alterações em Supabase, Cloudflare, R2 ou qualquer serviço de produção como parte de uma revisão.
- O workflow Claude tem permissões de leitura do conteúdo e escrita limitada a comentários/revisões do PR; não recebe permissão de escrita de conteúdo.
- Um revisor sem resposta verificável permanece **pendente**; nunca é contado como aprovado.

## 6. Critérios para encerrar uma tarefa

- [ ] Requisitos do usuário preservados; nenhuma funcionalidade existente removida sem autorização.
- [ ] Diff limitado ao escopo e em branch isolada.
- [ ] Testes relevantes executados e resultado registrado.
- [ ] Revisão independente concluída ou explicitamente marcada como pendente.
- [ ] Discordâncias, limitações e riscos registrados.
- [ ] Verificação de segredos/licenças/dados concluída.
- [ ] Nenhum deploy, merge, migração ou alteração de produção ocorreu sem autorização.

## 7. Referências

- Protocolo multi-IA existente: docs/PROTOCOLO_MULTI_IA.md.
- Integração Claude existente e pré-requisito OAuth: docs/COLABORACAO_IA_CLAUDE_GITHUB.md.
- Equipes persistentes Cline: https://github.com/cline/cline/blob/main/.agents/skills/cline-sdk/references/multi-agent/REFERENCE.md
- CLI Cline: https://github.com/cline/cline/blob/main/docs/cli/cli-reference.mdx
