# Políticas Supabase — propostas, não aplicadas

A auditoria de 03/12/2026 encontrou três tabelas públicas sem RLS. A política SQL ao lado é somente uma proposta de preparação para a arquitetura pública read-only.

**Não executar automaticamente.** A ingestão de dados comerciais exige primeiro classificar cada fonte, preencher os metadados de proveniência/licença e revisar as permissões. A tabela de diagnósticos não deve ser pública.

O banco atualmente está vazio (0 linhas nas três tabelas); portanto, não existe benefício em publicar tabelas abertas antes da política de acesso ficar definida.

Antes da execução:
1. Rever o SQL com o proprietário.
2. Criar uma migration formal por meio do Supabase CLI (supabase migration new ...) no ambiente de desenvolvimento.
3. Aplicar primeiro em ambiente de teste e conferir advisors.
4. Só publicar as tabelas se o conteúdo estiver marcado com licença liberada e atribuição completa.
5. Confirmar que clientes anônimos não conseguem INSERT, UPDATE, DELETE nem ler diagnósticos.

O arquivo SQL não contém service-role key, publishable key, senha ou token.
