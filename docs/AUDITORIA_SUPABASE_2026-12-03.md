# Auditoria do projeto Supabase — 03/12/2026

**Escopo:** inspeção de projeto, tabelas, migrações, extensões, tamanho estimado, RLS e advisors. Nenhuma migração de schema foi aplicada e nenhum dado foi importado.

## Estado observado

- Organização: plano **Free**.
- Projeto: tactical-intelligence-lab-cloud.
- Região: sa-east-1 (São Paulo).
- Foi encontrado pausado/inativo e a restauração foi solicitada.
- Estado final verificado: ACTIVE_HEALTHY.
- Uma migração existente: 20261125182113 initial_til_schema.
- Três tabelas da aplicação, todas com **0 linhas**:
  - public.matches
  - public.events
  - public.tactical_diagnostics_log
- pg_cron e pg_net aparecem disponíveis no projeto, mas não instalados (installed_version nulo).
- Nenhuma função Edge da ingestão foi criada nesta etapa.

## Alerta crítico: RLS desativado

O advisor do Supabase classificou como **critical** a ausência de Row Level Security em todas as três tabelas públicas. A auditoria informou que as tabelas estão expostas às roles anon e authenticated; com a chave pública, usuários poderiam ler ou modificar registros enquanto RLS permanecer desativado.

Ação tomada: **não importar dados e não publicar a chave pública**. Não habilitei RLS automaticamente porque, sem políticas adequadas, isso também pode bloquear as consultas pretendidas. A proposta de SQL está em supabase/policies/proposta_publicacao_read_only.sql e **não foi executada**.

## Política proposta

- As tabelas matches e events ganham metadados explícitos de fonte, licença, atribuição, hash e visibilidade.
- RLS será ligado nas três tabelas.
- anon e authenticated só terão leitura de partidas/eventos marcados como publicáveis e com licença aprovada.
- Nenhuma política de INSERT/UPDATE/DELETE para anon ou authenticated.
- tactical_diagnostics_log permanece sem política pública; acesso administrativo/servidor somente.
- Ingestão no futuro ocorre no servidor, com segredo guardado no Vault/Actions Secrets, nunca no navegador.

A proposta precisa ser revisada, aplicada em uma migration formal e testada antes de ligar qualquer frontend.

## Limites que afetam a arquitetura

O plano Supabase Free atualmente informa:
- 500 MB de banco por projeto;
- 5 GB de egress e 5 GB de cached egress;
- 1 GB de armazenamento de arquivos;
- 50 mil MAUs incluídos;
- pausa após uma semana com pouca atividade;
- sem backups automáticos no Free;
- limite de dois projetos Free ativos.

Conclusão: o Postgres gratuito serve como catálogo/metadata/usuários/estado de sincronização pequeno, não como cópia de dezenas de GB de eventos. O Data Lake pesado precisa ficar em armazenamento de objetos por partição, com medição de tamanho e licenças.

## Como repetir a auditoria

Usar apenas consultas de leitura. Depois de cada migration:
1. list_tables(verbose=true);
2. get_issues(type=all, severity=info);
3. validar políticas com papéis anon, authenticated e service_role;
4. testar consultas SELECT permitidas e operações de escrita negadas;
5. verificar que nenhuma chave de serviço chega ao cliente.

Não reverter RLS para facilitar a integração. Corrigir as policies e grants.
