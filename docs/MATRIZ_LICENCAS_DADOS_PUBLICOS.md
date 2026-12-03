# Matriz de licenças para produtos públicos/comerciais

**Objetivo:** impedir que dados disponíveis gratuitamente para pesquisa sejam publicados como se fossem dados livres para revenda ou uso em SaaS.

> "Disponível na internet", "sem API key" e "gratuito para uso acadêmico" não significam autorização para redistribuição comercial.

## Lista inicial

| Fonte | O que o projeto usa | Situação para produto comercial público | Decisão operacional |
|---|---|---|---|
| OpenFootball / football.json | Fixtures, resultados e placares em JSON | Repositório declara CC0 1.0; licença permite reutilização e redistribuição, inclusive comercial | **ALLOW** com registro da versão, checksum e link da licença |
| Wyscout Soccer Match Event Dataset (Pappalardo et al.) | Eventos de partidas históricas, cerca de 1.941 jogos | A fonte/coleção declara CC BY 4.0; uso comercial é possível com atribuição, link da licença e indicação de alterações | **ALLOW WITH ATTRIBUTION**, depois de verificar a licença de cada item da coleção e conservar as citações do artigo |
| StatsBomb Open Data | Eventos, lineups e 360 selecionados | Os termos públicos incentivam pesquisa e interesse genuíno em análise de futebol e exigem crédito + logo; não afirmam claramente direito de redistribuição num SaaS comercial | **HOLD** para distribuição comercial até obter autorização expressa. Continuar usando em pesquisa/avaliação interna conforme os termos |
| football-data.co.uk | Resultados e estatísticas CSV | Termos descrevem uso para indivíduos/pesquisa acadêmica e não autorizam projeto comercial ou treinamento de IA | **EXCLUDE** da base comercial pública |
| FotMob | Estatísticas, escalações, xG, mapas de chutes e elenco | Conteúdo/endpoint destinado a uso pessoal/não comercial; não presumir autorização para scraping, republicação ou SaaS | **EXCLUDE** até autorização escrita do titular |
| ESPN feeds | Resultados, fixtures, lesões, notícias e lineups | Feed não oficial e termos de terceiros/reutilização restritivos | **EXCLUDE** da redistribuição pública |
| Open-Matchday | Resultados e calendário comunitários | Documentação local da integração indica conteúdo informativo, não comercial e sem revenda | **EXCLUDE** até licença comercial verificável |
| CBF / BrazilianFootball | Súmulas/arquivos históricos | Licença MIT do código do repositório não prova, sozinha, licença comercial de todos os dados subjacentes | **HOLD** até confirmar direitos dos dados e condições da CBF |
| Brasileirão Dataset (adaoduque) | Estatísticas históricas brasileiras | Licença indicada em fonte secundária como GPL-2; origem/licença dos dados ainda precisa ser confirmada no upstream | **HOLD** até confirmação primária |
| Transfermarkt / dcaribou | Jogadores, valores, transferências, aparições | Dados derivados de fonte de terceiros; a licença do código de ingestão não resolve os direitos sobre dados de origem | **EXCLUDE** até autorização expressa |
| Understat | xG e finalizações | Disponibilidade técnica e termos atuais não demonstram direito de redistribuição comercial; serviço já esteve indisponível | **EXCLUDE** até verificação e permissão |
| API-Football / football-data.org | Resultados e agregados por API | Cotas grátis não equivalem a licença de republicação/uso comercial; contratos e limites variam por plano | **HOLD** até confirmar por escrito os direitos do plano específico |
| Dados enviados pelo cliente | Arquivos que clube/analista possui direito de usar | Direitos variam por arquivo e contrato do cliente | **TENANT-ONLY**: não compartilhar entre clientes nem usar para treinar modelos globais sem autorização separada |

## Atribuições mínimas

### OpenFootball
- Fonte: OpenFootball, football.json.
- Licença: CC0 1.0.
- Conservar a URL do repositório e o commit/versão da ingestão como proveniência, mesmo que a licença não exija atribuição.

### Wyscout / Soccer Match Event Dataset
- Autores: Luca Pappalardo e Emanuele Massucco.
- Citação: Pappalardo et al., *A public data set of spatio-temporal match events in soccer competitions*, Scientific Data 6, 236 (2019), DOI 10.6084/m9.figshare.c.4415000.
- Licença: CC BY 4.0.
- Informar se os dados foram normalizados, convertidos de coordenadas ou enriquecidos.

### StatsBomb
- Exibir crédito à StatsBomb e usar o logo indicado pelo Media Pack quando a publicação de pesquisa/insight ocorrer conforme os termos.
- Não colocar os arquivos brutos no bucket público comercial enquanto a autorização de redistribuição comercial não estiver confirmada.

## Regras técnicas da ingestão

Cada registro/partição precisa carregar:
- source_key;
- source_url;
- source_version ou commit/ETag upstream;
- license_id;
- attribution_text;
- ingested_at;
- content_sha256;
- is_public;
- redistribution_status (allow, allow_with_attribution, hold, exclude, tenant_only).

Apenas allow e allow_with_attribution podem entrar no manifesto público. A regra é deny-by-default: um conector novo começa em hold.

## Revisão periódica

Rever termos antes de cada novo conector e sempre que a fonte alterar termos, estrutura, proprietário ou modelo comercial. O painel de fontes deve mostrar licença e status de redistribuição, não apenas status HTTP.
