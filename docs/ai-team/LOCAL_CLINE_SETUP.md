# Ativar a equipe persistente Cline no computador local

Este procedimento é local e opcional. Ele não instala modelos, não altera o banco, não acessa .env e não faz deploy.

## Pré-requisitos

- Windows com o repositório TIL clonado.
- Cline CLI instalado e funcional.
- Um provedor/modelo configurado no Cline que não gere cobrança. Ollama local é uma opção, desde que o modelo já esteja instalado.
- Para modelos locais, o computador precisa permanecer ligado durante a execução.

## Iniciar / retomar equipe

No PowerShell, dentro da pasta do repositório:

```powershell
cline --team-name tactical-intelligence-lab "Leia CLAUDE.md e docs/ai-team/README.md. Consulte docs/ai-team/TASK_BOARD.md. Trabalhe somente em branch de tarefa isolada. Primeiro faça inventário read-only; não abra .env, bancos, backups ou data/lake. Não faça push, merge, deploy, migração nem alteração de produção. Registre plano e riscos antes de editar."
```

O nome da equipe deve ser mantido para retomar a mesma equipe, se o recurso estiver disponível na versão instalada.

## Uso recomendado

- Uma tarefa por vez para evitar conflito de arquivos.
- Delegar revisões independentes para membros com modelos diferentes somente quando esses modelos estiverem realmente configurados.
- Não usar dois agentes para editar simultaneamente os mesmos arquivos.
- Exigir testes e evidências antes de marcar a tarefa como concluída.
- Abrir PR draft; não fazer push/merge automaticamente.

## Limitações

O recurso de equipes persistentes do Cline é documentado no SDK/CLI atual, mas a disponibilidade concreta depende da versão instalada e das capacidades do provedor. O comando não configura autenticação nem cria acesso a Claude/Gemini. Não usar chaves pagas para contornar limitações.
