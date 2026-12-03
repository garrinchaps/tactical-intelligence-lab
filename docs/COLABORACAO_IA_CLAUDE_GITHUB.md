# Colaboração com Claude Code pelo GitHub

## O que já foi verificado

- Claude GitHub App está instalado na conta GitHub garrinchaps.
- O projeto precisa possuir um workflow GitHub Actions em .github/workflows/.
- A autenticação de assinatura Pro/Max pode usar CLAUDE_CODE_OAUTH_TOKEN, gerado localmente com claude setup-token.
- Não usar ANTHROPIC_API_KEY: API é cobrança separada e contraria o limite de custo adicional R$ 0.
- A Action deve ser acionada somente por comentários do proprietário com @claude, limite baixo de turnos e sem permissões de deploy/produção.

## Estado desta configuração

O token OAuth não foi concluído nesta sessão. O terminal mostrou o início do fluxo de claude setup-token, mas não houve confirmação de login/geração. O segredo CLAUDE_CODE_OAUTH_TOKEN também não foi cadastrado no GitHub.

Por isso, até a autenticação e o segredo existirem, a Action não executará Claude. Não declarar review/implementação de Claude sem comentários ou commits do bot verificáveis.

## Ativar com conta Pro autorizada

1. Autenticar Claude Code com a conta Pro cujo titular autorizou a utilização.
2. Executar claude setup-token localmente e terminar a autorização no browser.
3. Guardar o valor como GitHub Actions Secret CLAUDE_CODE_OAUTH_TOKEN no repositório que receberá o workflow.
4. Não colocar o token em chat, Issue, PR, commit ou .env do TIL.
5. Comentar @claude em uma Issue/PR para solicitar tarefa/revisão.

O workflow deve pular execução e mostrar aviso quando o segredo não existir. Não há fallback para API paga, compra de créditos ou overage.

## Processo de trabalho

- ChatGPT: requisitos, pesquisa de fontes/licenças, arquitetura, revisão independente e testes de aceitação.
- Claude Code: implementação e correção no branch acionado.
- Gemini/Antigravity/OpenCode: revisões e tarefas paralelas somente quando a sessão/autenticação correspondente estiver ativa.
- Cada agente deve registrar o que de fato fez. Revisão de IA não substitui testes, segurança nem avaliação do proprietário.
- Nenhum agente pode alterar main, fazer deploy de produção, migrar dados ou ativar custos sem aprovação específica.
