# Arquitetura externa — TIL e ecossistema de aplicativos (R$ 0)

**Estado:** proposta técnica versionada em branch de infraestrutura. Ainda não migra o app, não copia dados e não altera produção.

## 1. Decisão central

Não tentar colocar o SQLite/Parquet inteiro dentro de um banco gratuito. A arquitetura separa quatro responsabilidades:

1. **Aplicações:** frontends independentes (TIL Pro, TIL Live, SetPieceLab e outros) hospedados como sites estáticos/PWAs.
2. **API:** camada de leitura que entrega somente os dados necessários para cada tela.
3. **Banco relacional pequeno:** usuários, favoritos, permissões, catálogo reduzido, proveniência, manifesto de dados, fila e estado de sincronização.
4. **Data Lake de objetos:** dados brutos e partições analíticas compactadas, por fonte/competição/temporada, em armazenamento de objetos.

O computador local continua sendo ambiente de desenvolvimento e pode manter uma cópia/backup de trabalho. Ele deixa de ser requisito para o produto publicado.

## 2. Infraestrutura gratuita candidata

| Camada | Serviço candidato | Uso planejado | Limite/risco conhecido |
|---|---|---|---|
| Frontend | Cloudflare Pages Free | Sites, PWAs e assets | Limites de builds, arquivos e projetos; verificar novamente antes de lançar |
| API leve | Cloudflare Workers Free | Autorização, catálogo, cache, leitura de manifestos e URLs de objetos | 100 mil requisições/dia e CPU curta por invocação; cálculo pesado não cabe aqui |
| Objetos | Cloudflare R2 Free | Parquet/JSON gzip por temporada, manifesto e arquivos estáticos | 10 GB-mês gratuitos; contar objetos, operações e tamanho antes de importar |
| PostgreSQL | Supabase Free já existente | Metadados pequenos, autenticação, favoritos e estado de sincronização | 500 MB por projeto, 5 GB de egress e pausa após 7 dias de baixa atividade; sem backup automático no Free |
| CI/agendador | GitHub Actions | Testes, inspeção de fontes, validação e atualização incremental | Cota de minutos para repositórios privados; priorizar conteúdo público e sem segredos quando possível |
| Dados esportivos | OpenFootball CC0; Wyscout CC BY 4.0 com atribuição | Fixtures/resultados CC0 e conjunto limitado de eventos CC BY | Não significa que todas as fontes atuais do TIL tenham licença comercial |

Os limites mudam; verificar os planos oficiais antes de cada lançamento. Esta arquitetura não pressupõe upgrade, cartão ou consumo pago.

## 3. O que não deve ser feito

- Não importar a base local inteira para Supabase Free: o limite de 500 MB torna isso inadequado.
- Não assumir que comprimir a base atual resolve o problema. A dimensão real e a taxa de compressão precisam ser medidas numa fotografia atual.
- Não colocar arquivos de banco, .env, tokens, backups ou data/lake em Git.
- Não tornar a chave service_role acessível ao frontend.
- Não tornar tabelas públicas antes de ligar RLS e definir políticas de leitura estritas.
- Não redistribuir FotMob, ESPN, football-data.co.uk, OpenMatchday, Transfermarkt ou outras fontes de uso pessoal/não comercial sem autorização escrita.
- Não tratar uma resposta HTTP 200 como validação da fonte. Conferir schema, licença, cobertura, duplicatas e qualidade.
- Não executar atualização pesada a partir do frontend ou em cada acesso de usuário.

## 4. Distribuição de dados

### Supabase (relacional)
Guardar apenas o necessário para a aplicação:
- IDs estáveis de partidas, equipes, jogadores e competições;
- relações entre fontes e IDs internos;
- data, temporada, status e nível do dado;
- licença, fonte, versão e texto de atribuição;
- localização/manifesto das partições no R2;
- preferências e favoritos do usuário, isolados por usuário;
- estado, tentativas e resultado das sincronizações.

Dados de eventos volumosos não devem ser armazenados duplicados em várias tabelas Postgres se puderem ser lidos por partição no R2.

### R2 (objetos)
Chave sugerida:
- v1/manifest.json
- v1/source=openfootball/competition=<slug>/season=<season>/matches.json.gz
- v1/source=wyscout/competition=<slug>/season=<season>/events/part-0001.parquet
- v1/source=<source>/.../metadata.json

Cada objeto tem SHA-256, tamanho, versão upstream, data de ingestão, licença, atribuição, número de registros e schema version. O manifesto só é atualizado **depois** de validar todas as partições; isso evita que os clientes vejam uma publicação incompleta.

### Consulta
- A tela carrega primeiro o catálogo pequeno do Supabase.
- Para dados agregados/pré-calculados, recebe JSON pequeno ou URL de objeto.
- Para partições maiores, o navegador pode ler Parquet por HTTP Range com DuckDB-WASM, depois de testar CORS, limites e uso de memória em celulares.
- O Worker não deve executar joins/agrupamentos grandes dentro do limite curto de CPU.
- Resultados frequentemente consultados podem ser pré-calculados e servidos como JSON cacheável.

## 5. Atualização automática sem PC

Fluxo diário/semanal em GitHub Actions ou Supabase Cron (depois de ativado e testado):

1. Obter versão/commit/ETag do upstream permitido.
2. Baixar somente arquivos novos ou alterados.
3. Validar JSON/CSV/Parquet, colunas, tipos, datas, IDs e relações.
4. Comparar checksum e contagens com o manifesto anterior.
5. Deduplicar sem fundir entidades ambíguas.
6. Registrar fonte, licença, atribuição, timestamp e tier.
7. Enviar partições novas ao R2.
8. Executar consultas de sanidade e testes de regressão.
9. Publicar o novo manifesto atomicamente.
10. Se qualquer teste crítico falhar, preservar o manifesto e os objetos da versão anterior e registrar o erro.

Não rodar raspagem de páginas ou APIs proibidas. API keys, se uma fonte comercialmente autorizada vier a ser adicionada, ficam somente em GitHub Secrets ou Supabase Vault, nunca no browser.

## 6. Compatibilidade com o código atual

O TIL ainda é Python/Streamlit e lê SQLite + data/lake localmente. A camada de banco atual usa SQLite e DataHubDB; não existe um adaptador remoto que torne o Streamlit compatível automaticamente com Supabase/R2.

A migração precisa ser gradual:
- manter o app local intacto;
- criar contratos comuns de leitura (catálogo, partida, eventos, escalação, estatísticas, proveniência);
- implementar adaptadores Supabase/R2 sem remover SQLite;
- testar as mesmas consultas contra SQLite e cloud;
- migrar uma tela/endpoint por vez;
- só mudar o app publicado depois de equivalência funcional demonstrada.

O app público não deve tentar carregar um banco inteiro na inicialização.

## 7. Fases e critérios de aceite

### C0 — Segurança e inventário
- RLS em todas as tabelas expostas;
- nenhum token no frontend ou repositório;
- inventário atual de bytes por fonte/temporada, sem abrir .env;
- matriz de licença aprovada;
- backups e restauração testados.

### C1 — Dados públicos mínimos
- catálogo CC0 de jogos e temporadas;
- proveniência e manifestos;
- importação idempotente;
- teste de atualização sem PC.

### C2 — Eventos e analytics
- ingestão somente dos dados com direito de redistribuição;
- R2 particionado e comprimido;
- índices e resumos pré-calculados;
- teste de leitura num celular de baixa memória.

### C3 — Produtos independentes
- API comum com escopos/permissões;
- frontends separados e versionados;
- cada produto com seu próprio orçamento de requisições e observabilidade.

### C4 — Produção
- testes de carga dentro das cotas gratuitas;
- prova de que o uso não ativa cobrança;
- estratégia de rollback;
- documentação e status de fontes visíveis.

**Regra de lançamento:** se a escala esperada ultrapassar as cotas gratuitas, não habilitar cobrança automaticamente. Restringir uso, cachear, reduzir dados ou pausar funcionalidades até haver autorização expressa para mudar o orçamento.
