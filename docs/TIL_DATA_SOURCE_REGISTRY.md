# Registro de fontes de dados (TIL)

Rodada 29 (22/12/2026). Versão estruturada: `src/data_hub/source_registry.py` (estende `license_policy.REGISTRY`, sem duplicar). Nível de publicação = `license_policy.level` (ALLOW / ALLOW_WITH_ATTRIBUTION / HOLD / EXCLUDE; fonte desconhecida = HOLD). Licenças conferidas nas páginas oficiais e arquivos LICENSE em 22/12/2026; o que a fonte não declara aparece como "não declarada" (nunca uma licença presumida).

Status: **ativa** (conector ligado) · **manual** (só quando o dono pede ou com arquivo local) · **fechada** (a fonte recusa — não contornar) · **fora do ar** · **não integrada** (registrada para decisão) · **biblioteca** (não é fonte).

## Resumo

| Fonte (id) | Licença | Nível | Status | Custo | Tipos de dado |
|---|---|---|---|---|---|
| openfootball (football.json) (`openfootball`) | CC0 1.0 (domínio público) | ALLOW | ativa | grátis | resultados, gols, escalações (parcial) |
| International football results (martj42) (`intl`) | CC0 1.0 | ALLOW | ativa | grátis | resultados, autores dos gols |
| Wyscout Public Dataset (`wyscout`) | CC BY 4.0 (exige crédito) | ALLOW_WITH_ATTRIBUTION | manual | grátis | eventos com coordenadas |
| StatsBomb Open Data (`statsbomb`) | uso livre com crédito, termos próprios | HOLD | ativa | grátis | eventos com coordenadas, escalações, 360 (selecionados: three-sixty/) |
| API-Football (`api_football`) | termos do plano (sem redistribuição) | HOLD | manual | grátis limitado; Pro ≈ US$ 19/mês | estatísticas, escalações, números por jogador |
| football-data.org (`football_data`) | termos do serviço | HOLD | manual | grátis; €12–€199/mês; estatísticas +€15/mês | resultados, calendário, classificação; escalações/estatísticas só pagos |
| BrazilianFootball (dados da CBF) (`cbf`) | não declarada | HOLD | manual | grátis | resultados, gols, cartões, árbitro |
| FotMob (`fotmob`) | uso pessoal, não comercial; sem redistribuição | EXCLUDE | fechada | — | estatísticas, escalações, xG, notas, chutes |
| ESPN (`espn`) | uso pessoal; sem redistribuição | EXCLUDE | ativa | grátis | resultados, estatísticas, escalações, ficha Opta por jogador, chutes com xG, lances (ligas com cobertura completa) |
| Transfermarkt (via dcaribou) (`transfermarkt`) | termos do Transfermarkt | EXCLUDE | ativa | grátis | cadastro, valores de mercado, contratos, transferências, aparições |
| Understat (`understat`) | uso pessoal | EXCLUDE | fora do ar | grátis | xG por jogo e por chute |
| football-data.co.uk (`fdcouk`) | uso pessoal (pede para não redistribuir) | EXCLUDE | ativa | grátis | resultados, estatísticas de equipe (ligas principais), odds |
| open-matchday (`open_matchday`) | não declarada | EXCLUDE | ativa | grátis | resultados |
| SkillCorner Open Data (`skillcorner`) | MIT (manter o aviso; crédito pedido) | ALLOW_WITH_ATTRIBUTION | manual | grátis | tracking 10 quadros/s (jogadores + bola), escalações, minutos, eventos dinâmicos, fases |
| Metrica Sports sample-data (`metrica`) | não declarada (pede reconhecimento) | HOLD | não integrada | grátis | tracking + eventos sincronizados |
| OpenLigaDB (`openligadb`) | ODbL 1.0 (atribuição + compartilhar igual) | HOLD | não integrada | grátis | resultados, gols |
| StatsBomb 360 (parte do StatsBomb Open Data) (`statsbomb_360`) | a mesma do StatsBomb Open Data | HOLD | ativa | grátis | quadros 360 por evento |
| kloppy (PySport) (`kloppy`) | BSD-3-Clause | — | biblioteca | grátis | — |

## Ficha de cada fonte

### openfootball (football.json) — `openfootball`

- **Licença:** CC0 1.0 (domínio público) · **nível de publicação:** ALLOW
- **Responsável:** comunidade openfootball (Gerald Bauer)
- **Termos:** CC0 1.0
- **Método de acesso:** cópia git local / JSON no GitHub
- **Frequência:** semanal (bases históricas)
- **Cobertura:** dezenas de ligas
- **Histórico:** várias décadas
- **Tipos de dado:** resultados, gols, escalações (parcial)
- **Limitações:** sem estatísticas
- **Custo:** grátis
- **Status operacional:** ativa
- **Endereço:** https://github.com/openfootball
- **Uso no laboratório:** resultados e calendários

### International football results (martj42) — `intl`

- **Licença:** CC0 1.0 · **nível de publicação:** ALLOW
- **Responsável:** Mart Jürisoo (martj42)
- **Termos:** CC0 1.0
- **Método de acesso:** CSV no GitHub
- **Frequência:** semanal
- **Cobertura:** seleções
- **Histórico:** desde 1872
- **Tipos de dado:** resultados, autores dos gols
- **Limitações:** só placar
- **Custo:** grátis
- **Status operacional:** ativa
- **Endereço:** https://github.com/martj42/international_results
- **Uso no laboratório:** jogos de seleções

### Wyscout Public Dataset — `wyscout`

- **Licença:** CC BY 4.0 (exige crédito) · **nível de publicação:** ALLOW_WITH_ATTRIBUTION
- **Responsável:** Pappalardo et al. / Wyscout
- **Termos:** CC BY 4.0 (citar o artigo)
- **Método de acesso:** arquivos do figshare
- **Frequência:** estática
- **Cobertura:** 5 ligas 2017/18 + Copas 2018 e Euro 2016
- **Histórico:** 2016–2018
- **Tipos de dado:** eventos com coordenadas
- **Limitações:** só esse recorte
- **Custo:** grátis
- **Status operacional:** manual
- **Endereço:** https://figshare.com/collections/Soccer_match_event_dataset/4415000
- **Uso no laboratório:** lances 2017/18 e Copas

### StatsBomb Open Data — `statsbomb`

- **Licença:** uso livre com crédito, termos próprios · **nível de publicação:** HOLD
- **Responsável:** StatsBomb (Hudl)
- **Termos:** StatsBomb Public Data User Agreement (LICENSE.pdf) — crédito 'StatsBomb' + logo do Media Pack
- **Método de acesso:** JSON no GitHub / cópia local
- **Frequência:** quando a StatsBomb publica
- **Cobertura:** competições escolhidas (Copas, ligas, femininas)
- **Histórico:** desde a década de 1970 (jogos escolhidos)
- **Tipos de dado:** eventos com coordenadas, escalações, 360 (selecionados: three-sixty/)
- **Limitações:** recorte escolhido pela StatsBomb; 360 só em parte dos jogos; termos de redistribuição pública não conferidos (HOLD)
- **Custo:** grátis
- **Status operacional:** ativa
- **Endereço:** https://github.com/statsbomb/open-data
- **Uso no laboratório:** lances com coordenadas (lidos da fonte pública)

### API-Football — `api_football`

- **Licença:** termos do plano (sem redistribuição) · **nível de publicação:** HOLD
- **Responsável:** API-Sports
- **Termos:** termos do plano
- **Método de acesso:** API com chave
- **Frequência:** manual (100 req/dia)
- **Cobertura:** muitas ligas
- **Histórico:** plano grátis: 2022–2024
- **Tipos de dado:** estatísticas, escalações, números por jogador
- **Limitações:** cota; sem ?ids= no grátis
- **Custo:** grátis limitado; Pro ≈ US$ 19/mês
- **Status operacional:** manual
- **Endereço:** https://www.api-football.com
- **Uso no laboratório:** estatísticas 2022–2024

### football-data.org — `football_data`

- **Licença:** termos do serviço · **nível de publicação:** HOLD
- **Responsável:** Daniel Freitag (football-data.org)
- **Termos:** termos do serviço (redistribuição: consultar o autor)
- **Método de acesso:** API com chave (token grátis)
- **Frequência:** manual
- **Cobertura:** grátis: 12 competições
- **Histórico:** temporada atual (10 temporadas no ML Pack)
- **Tipos de dado:** resultados, calendário, classificação; escalações/estatísticas só pagos
- **Limitações:** placar atrasado no grátis; 10 chamadas/min
- **Custo:** grátis; €12–€199/mês; estatísticas +€15/mês
- **Status operacional:** manual
- **Endereço:** https://www.football-data.org
- **Uso no laboratório:** resultados

### BrazilianFootball (dados da CBF) — `cbf`

- **Licença:** não declarada · **nível de publicação:** HOLD
- **Responsável:** BrazilianFootball/Data (súmulas da CBF)
- **Termos:** MIT no repositório
- **Método de acesso:** arquivos locais
- **Frequência:** estática
- **Cobertura:** Série A–D e Copa do Brasil
- **Histórico:** 2013–2025
- **Tipos de dado:** resultados, gols, cartões, árbitro
- **Limitações:** sem estatísticas
- **Custo:** grátis
- **Status operacional:** manual
- **Uso no laboratório:** resultados do Brasil

### FotMob — `fotmob`

- **Licença:** uso pessoal, não comercial; sem redistribuição · **nível de publicação:** EXCLUDE
- **Responsável:** FotMob
- **Termos:** sem contrato; uso pessoal
- **Método de acesso:** JSON do site (fechado)
- **Frequência:** —
- **Cobertura:** ~100 competições (o que já está na base)
- **Histórico:** até 5 temporadas
- **Tipos de dado:** estatísticas, escalações, xG, notas, chutes
- **Limitações:** HTTP 401 desde 12/2026 — não contornar
- **Custo:** —
- **Status operacional:** fechada
- **Endereço:** https://www.fotmob.com
- **Uso no laboratório:** estatísticas, escalações, notas

### ESPN — `espn`

- **Licença:** uso pessoal; sem redistribuição · **nível de publicação:** EXCLUDE
- **Responsável:** ESPN
- **Termos:** sem contrato; uso pessoal
- **Método de acesso:** JSON público (site + API core)
- **Frequência:** diária (robô do site e PC)
- **Cobertura:** ~52 ligas
- **Histórico:** temporadas recentes
- **Tipos de dado:** resultados, estatísticas, escalações, ficha Opta por jogador, chutes com xG, lances (ligas com cobertura completa)
- **Limitações:** acerto do passe deduzido; sem físico
- **Custo:** grátis
- **Status operacional:** ativa
- **Endereço:** https://www.espn.com
- **Uso no laboratório:** resultados, resumos, elencos

### Transfermarkt (via dcaribou) — `transfermarkt`

- **Licença:** termos do Transfermarkt · **nível de publicação:** EXCLUDE
- **Responsável:** dcaribou/transfermarkt-datasets (dados do Transfermarkt)
- **Termos:** termos do Transfermarkt
- **Método de acesso:** CSV do dataset
- **Frequência:** semanal
- **Cobertura:** ligas principais
- **Histórico:** vários anos
- **Tipos de dado:** cadastro, valores de mercado, contratos, transferências, aparições
- **Limitações:** cobertura menor fora das ligas grandes
- **Custo:** grátis
- **Status operacional:** ativa
- **Endereço:** https://github.com/dcaribou/transfermarkt-datasets
- **Uso no laboratório:** cadastro e valores

### Understat — `understat`

- **Licença:** uso pessoal · **nível de publicação:** EXCLUDE
- **Responsável:** Understat
- **Termos:** uso pessoal
- **Método de acesso:** site
- **Frequência:** —
- **Cobertura:** 6 ligas
- **Histórico:** desde 2014/15
- **Tipos de dado:** xG por jogo e por chute
- **Limitações:** site fora do ar desde 16/11/2026
- **Custo:** grátis
- **Status operacional:** fora do ar
- **Endereço:** https://understat.com
- **Uso no laboratório:** xG

### football-data.co.uk — `fdcouk`

- **Licença:** uso pessoal (pede para não redistribuir) · **nível de publicação:** EXCLUDE
- **Responsável:** football-data.co.uk
- **Termos:** uso pessoal (pede para não redistribuir)
- **Método de acesso:** CSV
- **Frequência:** diária/semanal
- **Cobertura:** 22 divisões + extras
- **Histórico:** 1993–hoje
- **Tipos de dado:** resultados, estatísticas de equipe (ligas principais), odds
- **Limitações:** ligas extras só placar
- **Custo:** grátis
- **Status operacional:** ativa
- **Endereço:** https://www.football-data.co.uk
- **Uso no laboratório:** resultados e odds históricas

### open-matchday — `open_matchday`

- **Licença:** não declarada · **nível de publicação:** EXCLUDE
- **Responsável:** oladeeayo/open-matchday
- **Termos:** não declarada
- **Método de acesso:** JSON no GitHub
- **Frequência:** semanal
- **Cobertura:** dezenas de competições
- **Histórico:** temporada atual
- **Tipos de dado:** resultados
- **Limitações:** compilação de outras fontes
- **Custo:** grátis
- **Status operacional:** ativa
- **Uso no laboratório:** resultados

### SkillCorner Open Data — `skillcorner`

- **Licença:** MIT (manter o aviso; crédito pedido) · **nível de publicação:** ALLOW_WITH_ATTRIBUTION
- **Responsável:** SkillCorner
- **Termos:** MIT (Copyright (c) 2020 SkillCorner): manter o aviso; o README pede crédito
- **Método de acesso:** JSON/JSONL no GitHub (tracking em Git LFS, ~90 MB por jogo)
- **Frequência:** estática (a SkillCorner troca o pacote de vez em quando)
- **Cobertura:** 10 jogos da A-League (Austrália) 2024/25
- **Histórico:** 2024/25
- **Tipos de dado:** tracking 10 quadros/s (jogadores + bola), escalações, minutos, eventos dinâmicos, fases
- **Limitações:** tracking por transmissão (posição extrapolada fora da imagem); ~97% das identidades corretas; só 10 jogos
- **Custo:** grátis
- **Status operacional:** manual
- **Endereço:** https://github.com/SkillCorner/opendata
- **Uso no laboratório:** tracking de 10 jogos da A-League 2024/25

### Metrica Sports sample-data — `metrica`

- **Licença:** não declarada (pede reconhecimento) · **nível de publicação:** HOLD
- **Responsável:** Metrica Sports
- **Termos:** sem licença declarada (GitHub license = null); README: uso responsável e reconhecimento da fonte em uso público
- **Método de acesso:** CSV/JSON/EPTS no GitHub
- **Frequência:** estática
- **Cobertura:** 3 jogos ANÔNIMOS (sem times/jogadores/competição)
- **Histórico:** —
- **Tipos de dado:** tracking + eventos sincronizados
- **Limitações:** sem licença explícita; anônimos (não ligam a nenhum jogo real)
- **Custo:** grátis
- **Status operacional:** não integrada
- **Endereço:** https://github.com/metrica-sports/sample-data
- **Uso no laboratório:** 3 jogos anônimos com tracking e eventos (não integrada)

### OpenLigaDB — `openligadb`

- **Licença:** ODbL 1.0 (atribuição + compartilhar igual) · **nível de publicação:** HOLD
- **Responsável:** OpenLigaDB (projeto comunitário)
- **Termos:** ODbL 1.0 (openligadb.de/lizenz)
- **Método de acesso:** API JSON sem chave
- **Frequência:** —
- **Cobertura:** Alemanha (Bundesliga e outras)
- **Histórico:** várias temporadas
- **Tipos de dado:** resultados, gols
- **Limitações:** ODbL exige atribuição e que a base derivada publicada siga a mesma licença
- **Custo:** grátis
- **Status operacional:** não integrada
- **Endereço:** https://www.openligadb.de
- **Uso no laboratório:** resultados da Alemanha (não integrada)

### StatsBomb 360 (parte do StatsBomb Open Data) — `statsbomb_360`

- **Licença:** a mesma do StatsBomb Open Data · **nível de publicação:** HOLD
- **Responsável:** StatsBomb (Hudl)
- **Termos:** StatsBomb Public Data User Agreement
- **Método de acesso:** JSON no GitHub (three-sixty/)
- **Frequência:** estática
- **Cobertura:** jogos escolhidos (ex.: Copa 2022, Euro 2020/2024)
- **Histórico:** 2020–
- **Tipos de dado:** quadros 360 por evento
- **Limitações:** não é tracking contínuo (só o quadro do evento); já lido pelo conector StatsBomb (has_360_data)
- **Custo:** grátis
- **Status operacional:** ativa
- **Endereço:** https://github.com/statsbomb/open-data/tree/master/data/three-sixty
- **Uso no laboratório:** posição dos jogadores visíveis no quadro de cada evento

### kloppy (PySport) — `kloppy`

- **Licença:** BSD-3-Clause · **nível de publicação:** —
- **Responsável:** PySport
- **Termos:** BSD-3-Clause
- **Método de acesso:** pacote Python
- **Frequência:** —
- **Cobertura:** —
- **Histórico:** —
- **Tipos de dado:** —
- **Limitações:** não traz dados; adicionaria dependência — NÃO adotada (leitura própria em sources/skillcorner.py basta)
- **Custo:** grátis
- **Status operacional:** biblioteca
- **Endereço:** https://github.com/PySport/kloppy
- **Uso no laboratório:** biblioteca que lê tracking/eventos de vários provedores

## Fontes novas avaliadas na rodada 29

| Fonte | Licença exata | Pode | Não pode / cuidado | Custo | Decisão |
|---|---|---|---|---|---|
| **SkillCorner Open Data** (github.com/SkillCorner/opendata) | MIT — "Copyright (c) 2020 SkillCorner" (arquivo LICENSE); README pede crédito | usar, copiar, modificar, publicar, redistribuir | manter o aviso de copyright/licença; dado "AS IS" (sem garantia); ~97% das identidades corretas; tracking por transmissão (posição extrapolada fora da imagem) | grátis | **INTEGRADA** como tracking (`sources/skillcorner.py`, faixa 13B), ALLOW_WITH_ATTRIBUTION |
| **Metrica Sports sample-data** (github.com/metrica-sports/sample-data) | **nenhuma declarada** (API do GitHub: `license: null`); README: "be responsible" e "acknowledge the source" em uso público | estudar localmente | sem licença explícita não há permissão de redistribuir; jogos ANÔNIMOS (não ligam a jogo real) | grátis | **HOLD**, não integrada |
| **kloppy** (PySport) | BSD-3-Clause | ler formatos de vários provedores | é biblioteca (não traz dado); seria dependência nova | grátis | **não adotada**: a leitura própria (json/jsonl) basta para a SkillCorner |
| **football-data.org** | termos do serviço; redistribuição: consultar o autor | resultados/calendário/tabela no grátis (12 competições, 10 chamadas/min, placar com atraso) | escalações/estatísticas só nos planos pagos | grátis; €12–€199/mês; estatísticas +€15/mês | conector já existe (precisa `FOOTBALL_DATA_TOKEN`); HOLD |
| **OpenLigaDB** (openligadb.de) | ODbL 1.0 (openligadb.de/lizenz) | usar e publicar com atribuição | base derivada publicada precisa seguir a ODbL (compartilhar igual) | grátis, sem chave | registrada, não integrada (só Alemanha; já temos as ligas alemãs por outras fontes) |
| **StatsBomb 360** (open-data/three-sixty) | mesma do StatsBomb Open Data (Public Data User Agreement, LICENSE.pdf; crédito "StatsBomb" + logo) | pesquisa/análise com crédito | redistribuição pública não conferida (HOLD); não é tracking contínuo (só o quadro de cada evento) | grátis | já lido pelo conector StatsBomb (`has_360_data`) |

Nenhuma fonte paga foi integrada. FBref, Sofascore, zerozero/ogol e worldfootball bloqueiam robôs e a FotMob fechou a
API (HTTP 401): **não contornar**.
