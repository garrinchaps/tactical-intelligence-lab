# ⚽ Tactical Intelligence Lab

> **Para quem chega agora (pessoa ou outra IA):** o histórico completo do projeto — o que existe, onde está cada coisa,
> regras de segurança, o que já foi baixado no PC do usuário e o estado de cada pedido, rodada a rodada — está em
> **[`CLAUDE.md`](CLAUDE.md)** (leia as seções 1–8 antes de mexer). Documentos de apoio em `docs/`:
> `PLANO_PUBLICACAO.md` (link público, contas, 24 h), `IDENTIDADE_TATICA.md` (modelo de jogo, com matriz do que existe),
> `FONTES_ANALISE.md` (cada fonte de dados), `DIAGNOSTICO_AVALIACAO.md` (avaliação de jogadores), `COBERTURA.md`.
> Rodar: `streamlit run app.py` · testes: `python -m pytest -q` · branch de trabalho: `claude/gifted-knuth-q93cbz`.
> Os dados (`data/`, `database/*.db`) e o `.env` NUNCA vão para o Git — só o código.

Plataforma de **ciência de dados aplicada ao futebol**: análise tática de partidas com redes de passes, Expected Threat (xT), machine learning, comparação contextual de atletas e um **analista de IA que responde exatamente ao recorte perguntado**, sempre auditado contra os dados.

> **Autores:** Matheus Pimenta Silva (Engenharia Elétrica, CEFET-MG) em colaboração com Pedro Magnani.

---

## 🗄️ Base de dados multi-fonte

O **Data Hub** (`src/data_hub/`) junta várias fontes num único catálogo SQLite. O **nível de dado** de cada partida fica sempre visível:

| Selo | Nível | Fontes | O que permite |
|---|---|---|---|
| ✅ **DADOS OFICIAIS REAIS — EVENTOS** | eventos com coordenadas | StatsBomb Open Data (~3.960 partidas), Wyscout Public Dataset (1.941 partidas) | tudo: redes de passes, xT, clusters, recortes espaciais |
| 📊 **DADOS REAIS — BOXSCORE** | estatísticas, escalações, linha do tempo | API-Football (chave), ESPN (opcional) | Match Center de boxscore, perguntas sobre números agregados |
| 📄 **DADOS REAIS — SOMENTE PLACAR** | placar e agenda | football-data.org (token) | catálogo e resultados recentes |
| ⚠️ **DADOS SIMULADOS** | gerados por modelo | gerador interno | só demonstração |

**Nenhum evento é inventado.** Quando a fonte não traz coordenadas, as seções espaciais avisam que estão indisponíveis, e a IA explica a limitação em vez de "reconstruir" passes.

### Fontes

| Fonte | Chave | Cobertura | Observações |
|---|---|---|---|
| [StatsBomb Open Data](https://github.com/statsbomb/open-data) | não | Copas do Mundo, Euros, Champions, La Liga (era Messi), Bundesliga 23/24, Premier 15/16, ligas femininas e outras | sincronização incremental: novas temporadas publicadas entram sozinhas |
| [Wyscout Public Dataset](https://github.com/koenvo/wyscout-soccer-match-event-dataset) | não | 5 grandes ligas 2017/18, Copa 2018, Euro 2016 | CC BY 4.0. Sem eventos de pressão; xG estimado pelo modelo do laboratório; posições inferidas |
| [API-Football](https://www.api-football.com) | `API_FOOTBALL_KEY` | +1.000 ligas, inclui Brasileirão A/B, Copa do Brasil, Libertadores | grátis: 100 req/dia (controladas). A temporada atual pode exigir plano pago |
| [openfootball/football.json](https://github.com/openfootball/football.json) | não | ~84 mil jogos de dezenas de ligas desde 2010 (inclui Brasileirão 2026); arquivos completos com gols, escalações, cartões e público | CC0 (domínio público), atualizado por `git pull` |
| [international_results](https://github.com/martj42/international_results) | não | ~50 mil jogos de seleções desde 1872, com autores dos gols | CC0; lista editável em `config/open_sources.yaml` |
| [football-data.co.uk](https://www.football-data.co.uk) | não | 16 ligas europeias (placar, 1º tempo, finalizações, no alvo, escanteios, faltas, cartões) desde os anos 1990; Brasileirão, Argentina, MLS, Liga MX e outras (placar) | CSVs gratuitos para download, com crédito. `--seasons 30` baixa o histórico completo |
| [football-data.org](https://www.football-data.org) | `FOOTBALL_DATA_TOKEN` | 12 competições, inclui Brasileirão Série A | grátis: só placares, 10 req/min |
| ESPN (feed JSON público) | `ENABLE_ESPN_PUBLIC_FEED=true` | jogos atuais de muitas ligas | **não oficial e desativado por padrão**. Use só para fins pessoais/acadêmicos, com baixa frequência, e confira os termos da ESPN |

### Sincronização e atualização automática

```bash
python -m src.data_hub.sync --tudo               # BASE COMPLETA: todas as fontes, histórico inteiro (vários GB, horas)
python -m src.data_hub.sync                      # todas as fontes habilitadas
python -m src.data_hub.sync --only statsbomb wyscout
python -m src.data_hub.sync --days 7 --prefetch-events 50
python -m src.data_hub.sync --only fdcouk --seasons 33   # football-data.co.uk inteiro (22 divisões, desde 1993/94)
python -m src.data_hub.sync --only understat lake --seasons 12   # xG de todas as temporadas desde 2014/15
python -m src.data_hub.sync --only espn_historico --desde 2018   # Brasileirão A/B, Copa do Brasil, Libertadores, Sul-Americana
python -m src.data_hub.sync --only brasileirao open_matchday   # Brasileirão 2003→ com estatísticas · temporada atual + agenda
python -m src.data_hub.sync --only openplay    # eventos com coordenadas e xG (baixa sozinho a release de dados)
python -m src.data_hub.sync --only cbf         # súmulas da CBF Série A–D e Copa do Brasil (baixa sozinho, sem git)
```

Bases da comunidade (detalhes, licenças e formatos em `docs/FONTES_COMUNIDADE.md`): `brasileirao` (Adão Duque,
estatísticas por clube, gols e cartões por minuto), `open_matchday` (temporada atual em dezenas de competições,
placar do intervalo, minutos dos gols, agenda), `cbf` (súmulas oficiais 2013–2025) e `openplay` (eventos com
coordenadas e xG; o repositório declara CC BY 4.0, mas os eventos vêm de WhoScored/Opta).

`espn_historico` é uma carga pesada (milhares de jogos, 1 requisição a cada 2 s) e só roda quando pedida; pode
ser interrompida com Ctrl+C e retomada depois sem baixar de novo o que já veio.

`--prefetch-events N` baixa os eventos das N partidas mais recentes que ainda não estão no banco. Isso alimenta a base de referência de *Pontos Fortes e Fracos*. A mesma sincronização tem um botão na página **🗄️ Catálogo & Dados**.

**Base unificada (Understat, Transfermarkt, API-Futebol, Base dos Dados):** `python -m src.data_hub.sync --only transfermarkt understat lake`
monta `data/lake/` (Parquet) e as tabelas de mapeamento de IDs (`dim_teams`, `dim_players`). Detalhes em `docs/ARQUITETURA.md` (seção 4).

**Atualização automática (jogos novos entram sozinhos)**

- **App aberto:** a cada 3 h (`AUTO_SYNC_HOURS` no `.env`) o app busca em segundo plano os jogos encerrados
  dos últimos dias em todas as fontes habilitadas e já baixa o boxscore (estatísticas, escalações, gols, cartões).
  Os catálogos StatsBomb/Wyscout são conferidos uma vez por dia. A barra lateral mostra quando será a próxima.
- **App fechado:** rode uma vez `.\scripts\agendar_atualizacao.ps1` (cria duas tarefas no Agendador do Windows:
  a cada 3 h e todo dia às 6h; log em `data\sync_log.txt`).
- Jogos de amanhã (ex.: Real Madrid x Barcelona) aparecem depois de encerrados, com placar e boxscore. Coordenadas
  de cada lance (redes de passes, xT) só existem para partidas publicadas pela StatsBomb/Wyscout.

### Busca universal

Na barra lateral, a busca entende consultas como *"Argentina x França 2022"*, *"Leverkusen"*, *"Flamengo x Palmeiras ontem"*, *"Real Madrid x Barcelona da última rodada"* ou um ID. Ela procura no catálogo local e, se o jogo for recente, nas fontes online habilitadas. Quando a mesma partida existe em duas fontes, fica a mais rica (ex.: StatsBomb acima da Wyscout). Se a data pedida não existe, a busca sugere os confrontos reais entre as equipes.

### Brasileirão com estatísticas completas

Veja `docs/BRASILEIRAO.md`. Resumo: estatísticas de equipe 2015–2023 (Brasileirão Dataset), posse/passes/desarmes
2018–hoje (ESPN, `--only espn_historico`) e **xG + números por jogador** pela API-Football
(`python -m src.data_hub.sync --only estatisticas_brasil`, 20 jogos por requisição, dentro da cota diária).

### 📋 Escalação e plano de jogo

Menu **Escalação**: escolha o seu time e o adversário, a formação e quantos jogos recentes (1/3/5/10/20). O app monta o
elenco atual (Transfermarkt + atletas que você cadastrar), dá a nota do laboratório (valor de mercado relativo à
posição + minutos e participação em gols + nota externa), sugere a escalação provável, a melhor possível e a ajustada
ao adversário, e escreve o plano: o que neutralizar, o que explorar e com qual ponto forte nosso.

## 🧠 Analista IA dinâmico

1. **Entende a pergunta** (`src/intelligence/query_understanding.py`): se é sobre futebol ou não, e qual o recorte (minutos, tempo, lado do campo, terço, fase, atletas, métricas, equipe-sujeito).
2. **Recorta as evidências** (`src/intelligence/scoped_evidence.py`): calcula só os blocos pedidos e, quando há janela de tempo, compara com o resto do jogo. *"Compactação defensiva do lado esquerdo no minuto 30"* gera apenas dados do lado esquerdo entre os minutos 25 e 35.
3. **Escreve a resposta:** com `GEMINI_API_KEY`, o Gemini redige do zero em estrutura livre. Sem chave, o redator local escreve só sobre os blocos calculados. A resposta sempre termina com um **resumo executivo**.
4. **Audita (guard v2, `src/guard/`):** cada número do texto é extraído (formato BR e US), comparado com as evidências e classificado como **EXATO**, **DERIVADO** (operação simples com unidade compatível), **CONSTANTE** metodológica ou **NÃO RASTREÁVEL**. Com algum não rastreável, o Gemini recebe uma segunda chance com contexto restrito; se falhar de novo, a resposta é **degradada e declarada** (redator local). A taxa de números não rastreáveis antes e depois fica registrada na tabela `guard_metrics`.

Perguntas fora do tema (ex.: *"a coxinha é melhor que o hambúrguer?"*) recebem uma resposta curta de fora do escopo, nunca um relatório tático. O relatório completo só aparece quando pedido (*"relatório completo"*).

## 🧾 Proveniência

Toda métrica exibida carrega um `ProvenanceRecord` (fonte, conector, licença, horário de ingestão, tier
**OFICIAL / DERIVADO / SIMULADO**, método). Os componentes da interface recusam número sem origem quando
`TIL_STRICT_PROVENANCE=1`, e cada página termina com o painel de proveniência. Detalhes, schema canônico e
decisões de projeto em [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

## 🧪 Avaliação

`python -m src.evaluation.protocol` compara, com validação **por partida** (GroupKFold), uma baseline
majoritária, uma logística geométrica, o XGBoost e a rede neural própria; e testa se a betweenness ponderada
por xT supera o grau na rede de passes. Resultados e leitura honesta em [`docs/AVALIACAO.md`](docs/AVALIACAO.md);
validação com analistas humanos em [`docs/VALIDACAO_QUALITATIVA.md`](docs/VALIDACAO_QUALITATIVA.md).

## 🖥️ Interface

Tema escuro estilo Football Manager, navegação em pílulas no topo e uma única caixa de busca. Por padrão só aparecem
jogos com dados para análise (✅ todos os lances ou 📊 estatísticas); jogos só com placar podem ser ligados em
Bastidores › Dados. Funciona offline com as partidas de `data/demo/`.

| Página | Conteúdo |
|---|---|
| 💬 Assistente | chat único: a pergunta pode citar o jogo (“Argentina x França 2022: quem mais criou perigo?”) — o jogo é encontrado e aberto; respostas conferidas pelo guard |
| 🔎 Buscar | **uma caixa** no topo para jogo, time, jogador ou competição; clique abre a tela do item |
| 🏟️ Jogo (tela de foco) | só a partida + "← Voltar": resumo, redes & xT, jogadores, fortes e fracos, duas equipes |
| 🛡️ Time (tela de foco) | perfil, campanha, **todos** os jogos com dados (paginados, filtros de temporada/competição), elenco, xG |
| 👤 Jogador (tela de foco) | perfil, valor de mercado, temporada (Understat), todos os jogos com lances |
| 🏆 Competição (tela de foco) | temporadas, jogos com dados e classificação calculada dos placares |
| 🆚 Comparar | jogador × jogador (várias partidas, totais e por 90), jogo × jogo, clube × clube (forma, confronto direto, valor), equipe × ela mesma, duas equipes |
| ⚙️ Bastidores | **Como a IA aprende** (explicação para leigos, simulador de jogada, treino, versões), ML & avaliação, analista técnico (guard), dados & fontes, laboratório |

Roteiro de apresentação: [`docs/APRESENTACAO.md`](docs/APRESENTACAO.md).

## 🗂️ Estrutura

```
app.py                      # navegação (st.navigation) e contexto da partida
config/competitions.yaml    # catálogo de competições (extensível por competitions.local.yaml)
data/demo/                  # partidas e amostra de treino para uso offline
data/templates/             # modelos de arquivo de scout (xT por zona, matriz de passes, métricas)
docs/                       # arquitetura, avaliação, validação qualitativa, roteiro
src/
  canonical/                # schema canônico + registro de proveniência
  connectors/               # StatsBomb, Wyscout, API, arquivos de scout, catálogo, bootstrap empírico
  data_hub/                 # SQLite, busca universal, sync
  guard/                    # extrator, ground truth, classificador, política, métricas
  evaluation/               # protocolo de avaliação e inspeção dos modelos
  machine_learning/         # XGBoost, clusters, dataset de perigo, rede neural NumPy
  ui/                       # tema, componentes, gráficos Plotly, contexto, páginas
  intelligence/ reports/ ingestion/ preprocessing/ geometry/ metrics/ networks/ visualization/
tests/                      # pytest (Dia 1 ao Dia 19)
```

## 🚀 Instalação

Requer **Python 3.10 ou superior**.

```powershell
git clone https://github.com/garrinchaps/tactical-intelligence-lab.git
cd tactical-intelligence-lab
python -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python -m src.data_hub.sync --only statsbomb wyscout   # opcional: sem isso o app abre as partidas de data/demo
python -m src.evaluation.protocol                       # opcional: gera o relatório de avaliação e os modelos
streamlit run app.py
```

O banco `database/tactical_lab.db` é criado e preenchido localmente e **não vai para o GitHub** (ele cresce com a sincronização).

## 🧪 Testes

```bash
pytest -q
$env:TIL_STRICT_PROVENANCE="1"; streamlit run app.py   # PowerShell: qualquer número sem origem vira erro
```

## 🎯 Scout & Planejamento

A área **Scout** combina diagnóstico do clube, qualidade estatística por função, referências de mercado, realismo contextual, busca manual, oportunidades U23 e simulação de entradas/saídas. O método, as fontes, os pesos e as limitações estão descritos em [docs/SCOUT.md](docs/SCOUT.md).

## ⚠️ Limitações conhecidas

- **Sem tracking contínuo:** a "compactação" é estimada pela dispersão das ações defensivas (proxy declarada na resposta).
- **Wyscout:** não tem eventos de pressão (PPDA e retenção sob pressão ficam limitados), o xG é estimado (AUC ≈ 0,79 contra ≈ 0,83 do StatsBomb) e as posições são inferidas pela localização média.
- **Guard:** confirma que cada número tem origem nas evidências (ou numa operação simples sobre elas), mas não que foi atribuído à métrica certa.
- **Modelos:** ganho marginal do XGBoost e da rede neural sobre a logística geométrica no alvo de perigo de posse; a betweenness por xT não supera o grau (ver `docs/AVALIACAO.md`).
- **Simulado:** o gerador por perfis tem PPDA calibrado, mas ainda poucos chutes e acerto de passe acima do real; o IC mede a incerteza do gerador.
- **Jogos atuais:** dependem de fontes com chave (API-Football paga para a temporada corrente) ou do feed não oficial da ESPN.

## 📊 Dados e créditos

- **StatsBomb Open Data**: qualquer pesquisa, análise ou conteúdo publicado deve citar a StatsBomb como fonte e usar o logo do [Media Pack](https://statsbomb.com/media-pack/).

  <a href="https://github.com/statsbomb/open-data"><img src="https://raw.githubusercontent.com/statsbomb/open-data/master/img/SB%20-%20Icon%20Lockup%20-%20Colour%20positive.png" alt="StatsBomb" width="220"></a>

- **Wyscout Public Dataset**: Pappalardo, L. et al. *A public data set of spatio-temporal match events in soccer competitions*. Scientific Data 6, 236 (2019). Licença CC BY 4.0. Conversão a partir do repositório processado por koenvo.
- **API-Football**, **football-data.org** e **ESPN**: dados sujeitos aos termos de cada provedor.

## 🚀 Publicação na internet

A preparação para hospedagem pública, incluindo requisitos de armazenamento persistente e migração validada da base local, está em [`docs/DEPLOY_PUBLICO.md`](docs/DEPLOY_PUBLICO.md). Para gerar um inventário **somente de leitura** antes da migração, execute `python scripts/inventory_deploy_data.py`. O inventário não altera o SQLite nem envia dados ao GitHub.

## Migração arquitetural

O legado Streamlit/SQLite continua sendo a referência funcional durante a migração para Data Hub + API + web. O inventário, plano, status, política de fontes, segurança, operação e testes estão em:

- `docs/MAPA_COMPLETO_DE_FUNCIONALIDADES.md`
- `docs/ARQUITETURA_ALVO.md`
- `docs/PLANO_DE_MIGRACAO.md`
- `docs/STATUS_DA_MIGRACAO.md`
- `docs/TESTES_E_PARIDADE.md`

O banco local não deve ser versionado nem enviado integralmente ao Supabase. Use `PYTHONPATH=src python -m pytest -q tests` (ou o equivalente PowerShell documentado) para reproduzir a suíte principal.

## ☁️ Deploy na Oracle Cloud

A aplicação já possui arquivos de deploy com Docker para Oracle Cloud (Ubuntu ARM64/Ampere A1), persistência local do servidor, reinício automático e guia passo a passo. Consulte [`docs/ORACLE_DEPLOY.md`](docs/ORACLE_DEPLOY.md).

## 🌐 Site grátis, sem o PC ligado

O próprio app publicado no Streamlit Community Cloud, com a base num dataset privado do Hugging Face e atualização
diária pelo GitHub Actions. Passo a passo: [`docs/PUBLICAR_SITE.md`](docs/PUBLICAR_SITE.md). Preparar o PC inteiro em um comando: [`docs/CHEGAR_EM_CASA.md`](docs/CHEGAR_EM_CASA.md). O que cada fonte permite
publicar: [`docs/LICENCAS.md`](docs/LICENCAS.md).
