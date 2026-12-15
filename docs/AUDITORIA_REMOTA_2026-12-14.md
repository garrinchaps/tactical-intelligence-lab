# Auditoria remota e hardening — 14/12/2026

## Escopo e limites

Auditoria realizada por leitura do repositório GitHub conectado. Não houve acesso ao Windows local, ao SSD, à pasta `C:\\Users\\MATHEUS\\TACTICAL_INTELLIGENCE_LAB`, ao ambiente virtual, ao arquivo `.env`, aos bancos SQLite locais, a backups ou às credenciais de hospedagem. Nenhum dado local foi apagado, movido ou regravado. Nenhum deploy de produção foi iniciado.

Baseline observado: `main` em `5f5e0f953e094e960127272cfdfdda9e876f7ac6` (merge da Rodada 28n / PR #35; commit em 12/12/2026).

## Confirmações sobre a auditoria anterior (Issue #33)

- **FotMob opt-in: resolvido na main.** `src/data_hub/source_flags.py` só habilita a fonte com valor explicitamente verdadeiro em `ENABLE_FOTMOB`; `src/data_hub/autosync.py` delega ao interruptor central. O teste `tests/test_r28n_mesa.py::test_fotmob_falha_fechada` cobre variável ausente, vazia, falsa, inválida e verdadeira. Histórico existente não é removido.
- **Estados do robô diário: resolvido na main.** O relatório da Rodada 28n documenta `PUBLISHED`, `NO_NEW_DATA`, `SKIPPED_MISSING_TOKEN` e `FAILED`.
- **Health endpoints: resolvido na API.** `/healthz` é liveness (confirma que a API respondeu); `/readyz` verifica o banco. A interface não deve interpretar liveness como prova de integridade do banco.
- **Cobertura e migração: documentação desatualizada.** `docs/COBERTURA.md` ainda declara geração em 17/11/2026 e `docs/STATUS_DA_MIGRACAO.md` começa com atualização de 17/11/2026. Não foram regenerados porque isso exigiria consultar o banco real e os artefatos locais autorizados; inferir números atuais pelo histórico do README seria incorreto.
- **Paridade React/Streamlit: incompleta por decisão/documentação existente.** O próprio `docs/MESA_RODADA_28N.md` informa que o Streamlit continua sendo a aplicação de referência e que o shell React ainda não possui testes funcionais. O build do frontend também não era executado pelo workflow de regressão.

## Alterações propostas nesta branch

### 1. CI do frontend e execução em pushes para main

Arquivo: `.github/workflows/full-regression.yml`.

- Incluído `main` nos gatilhos de push; os padrões de branches de trabalho Codex, Claude, ChatGPT e equipe multi-IA também são cobertos.
- Adicionado job independente de build web com Node.js 24, `npm ci` (lockfile versionado) e `npm run build`.
- Atualizadas as actions de checkout, setup-python e setup-node para a linha v7, compatível com runtime Node 24, evitando manter neste workflow as versões antigas que geravam avisos de runtime Node 20.
- Mantida a suíte Python e o inventário não destrutivo existentes; não se declarou teste Python executado localmente nesta sessão.

### 2. Estado de conectividade real no shell

Arquivos: `apps/web/src/api.ts`, `apps/web/src/App.tsx`, `apps/web/src/styles.css`.

- O indicador deixou de afirmar permanentemente “Data Hub online”. Agora consulta `/healthz`, trata sucesso/falha e repete a verificação a cada 30 segundos, com timeout de 5 segundos.
- O texto diferencia “Verificando API…”, “API online” e “API indisponível”. Isso indica liveness da API, não integridade do banco; o endpoint `/readyz` continua sendo a referência para readiness.
- Uma nova tentativa de busca limpa o erro da tentativa anterior.
- O catálogo diferencia carregamento, erro e resultado vazio.
- Estados assíncronos ganharam regiões acessíveis `role=status` / `role=alert`; foi adicionado foco visível por teclado.

### 3. Segurança e preservação

- Alterações feitas somente em branch derivada da `main`; nenhuma modificação direta na `main`.
- Nenhum arquivo de dados, banco, backup ou segredo foi incluído ou alterado.
- Não foram alterados filtros de licença, fontes históricas, cálculo de Scout, ratings ou metodologia analítica.

### 4. Gargalo observado na atualização automática do Scout

Evidência: os logs do workflow diário de 14/12/2026 (run 49189468429) registram 80.758 combinações jogador–competição avaliadas em 60,1 s e vários `pandas.errors.PerformanceWarning` por fragmentação em `src/scout/evaluation.py`, especialmente no cálculo de coberturas e métricas.

Alteração proposta nesta branch:
- Substituir a inserção repetida de colunas temporárias e métricas por construção em blocos e concatenação única.
- Manter a regra de cobertura específica por fonte: minutos de uma fonte que não mede a métrica não entram no denominador daquela métrica.
- Adicionar teste sintético que mistura uma fonte com passes e outra sem passes, verificando total, cobertura, por-90 e percentual.

A otimização só deve ser aceita se o teste focado e a regressão completa passarem. A redução efetiva de tempo e de avisos deve ser medida em execução real; ainda não foi comprovada.

## Pendências que exigem ambiente local ou outra evidência

1. Executar e observar a suíte Python completa no ambiente suportado do projeto; conferir também a compatibilidade entre Python local e Python do CI.
2. Executar `npm ci && npm run build` e validar o shell com API real; o job de CI adicionado deve fornecer a primeira validação automatizada da branch.
3. Inspecionar e medir o banco SQLite real para regenerar `docs/COBERTURA.md`, conferir tamanho/índices/duplicidades e projetar limpeza sem perda de dados.
4. Fazer inventário de arquivos locais com tamanho, última utilização, referências estáticas/dinâmicas e classificação keep/archive/delete. Não excluir módulos apenas por não aparecerem em busca textual.
5. Reconciliar PRs antigos antes de fechar qualquer um: #28, #26, #25, #23 e a cadeia histórica #7–#1 possuem bases que não coincidem com a main atual. Nenhum foi fechado ou mesclado nesta auditoria.
6. Validar a política de exposição da API, JWT/RLS e licenças no ambiente de teste antes de qualquer publicação pública.
7. Verificar o Streamlit/React publicados e logs de produção. A leitura do código remoto não comprova que uma versão específica está servida no domínio.

## Critério de conclusão desta etapa

Esta etapa só pode ser chamada de concluída após os checks do Pull Request ficarem verdes. Mesmo com CI verde, isso comprova compilação e testes do repositório no runner, não saúde do banco local, paridade funcional integral ou sucesso do deploy de produção.
