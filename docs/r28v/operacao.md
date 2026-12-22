# Rodada 28v — Operação, desempenho e observabilidade

Área: operação (SRE). Tickets da seção 20 ampliada da Mesa: TIL-OPS-088, TIL-OPS-110, TIL-PERF-111, TIL-POSTHOG-112,
TIL-POSTHOG-113, TIL-OPS-114, TIL-OPS-119. Ramo base: `claude/r28v-integracao` (9e6e200; o worktree começou na `main`
b022336 e foi avançado por fast-forward). Testes novos: `tests/test_r28v_operacao.py` (42 testes, sem rede externa).
Suíte inteira (`python -m pytest -q -p no:cacheprovider -x -W error::pandas.errors.Pandas4Warning`, uma vez, sobre
29811ae): **1.163 passed, 0 failed**, 30 avisos (InconsistentVersionWarning do sklearn), 49 min 19 s. O Assistente não
foi tocado, então a prova fixa (232/232) não foi refeita.

---

## TIL-OPS-088 — disponibilidade do site

**Veredito: PARCIALMENTE CONFIRMADA.**

Evidência:
- Histórico do `site-acordado.yml` (lido pela API do GitHub): verde até 21/12 15:38 UTC ("acordado (tela de entrada no ar)
  · 27 s"); **22/12 00:44 UTC: "Site: o app mostrou erro · 27 s"**, código 1. O script antigo só procurava "Oh no" /
  "Error running app" no texto, sem guardar código HTTP, rota, nem versão: não há como saber, só por ele, o que deu erro.
- Hoje (conferido daqui, 22/12 01:28 UTC, só HTTP sem seguir redirecionamento): `/` e `/buscar` → **HTTP 303 para
  `/-/login`** do próprio Streamlit Cloud. Isso é o app marcado como privado nas configurações do Streamlit.
- O 503 que a Mesa descreve **não foi reproduzido** daqui (não há acesso aos registros do servidor nem ao painel do
  Streamlit). A causa do erro de 22/12 00:44 segue **não diagnosticada** — o monitor agora separa indisponibilidade
  confirmada de causa.
- **Contradição de configuração (nova descoberta, ver abaixo):** `docs/PUBLICAR_SITE.md`, passo 5, manda o dono escolher
  "Only specific people can view this app". Com isso, nenhum robô consegue visitar o app — o `site-acordado.yml`
  (rodada 28s) deixa de cumprir a função de "manter acordado".

O que mudou:
- `scripts/manter_site_acordado.py` virou monitor:
  - função pura `classify(status, location, text)` com 12 estados: `ok`, `senha_til`, `base_em_preparo`,
    `base_indisponivel`, `dormindo`, `login_streamlit`, `erro_config`, `erro_app`, `erro_http`, `sem_resposta`,
    `carregando`, `respondeu`;
  - `http_probe` (biblioteca padrão, NÃO segue redirecionamento: o destino 303 é a pista do login);
  - `browser_probe` (Playwright, como antes; acorda o app dentro do laço);
  - por rota (`/`, `/buscar`, `/assistente`, `/comparar`, `/escalacao`, `/scout`), registra hora UTC, código HTTP,
    duração, estado e SHA publicado.
  - O navegador abre só a 1ª rota (as páginas do Streamlit são as mesmas por HTTP). Login, 4xx/5xx e sem resposta já
    decidem pelo HTTP, sem navegador.
- Resumo em tabela no `GITHUB_STEP_SUMMARY`, uma linha JSON por rota no log e anotação `::warning::`/`::error::`.
  - Falha o workflow: erro do app, 4xx/5xx, sem resposta, base indisponível, site sem trava.
  - Só avisa: login do Streamlit, dormindo, base em preparo, carregando.
  - Nada de senha, cookie, IP ou texto da página vai para o resumo.
- `.github/workflows/site-acordado.yml`: passo novo lê `SITE_VERSION` da branch `site` (`git fetch --depth=1 origin site`,
  só hexadecimal) e passa em `TIL_SITE_SHA`. O resumo compara com a ponta da `main` (`GITHUB_SHA`) e avisa se o site
  está atrás.
- Tela da base (`src/tools/baixar_nucleo.py`):
  - rótulos fixos `BASE_PREPARING` ("⏳ Base em preparação") e `BASE_UNAVAILABLE` ("⚠️ Base indisponível no momento");
  - `boot_error_text()`.
  - Defeito confirmado: na falha, a tela mostrava `f"{type(exc).__name__}: {exc}"`. A mensagem de exceção pode ter
    caminho local (ex.: `FileNotFoundError: '/mount/src/.../data/...db'`), mostrado a qualquer visitante já logado.
  - Agora a tela mostra o tipo do erro e um **código de incidente** de 8 caracteres. A mensagem completa vai só para o
    registro do servidor (`boot_log`), com o mesmo código.
- `src/ui/loading.py`: sem mudança. A tela de carregamento já tem limite de 25 s e o botão "Entrar agora"; passo que
  falha aparece como "pulado" (`warmup.py:169`).

Testes (falhavam no código anterior e passam agora — conferido rodando o arquivo novo contra uma cópia de HEAD):
- `test_monitor_classifica_paginas_de_exemplo[6 páginas]` usa fixtures HTML em `tests/fixtures/site_monitor/`.
- `test_monitor_separa_login_do_streamlit_erro_http_e_sem_resposta`
- `test_monitor_http_nao_segue_redirecionamento` usa um servidor local em 127.0.0.1 (303, 503, 200, porta fechada).
- `test_monitor_resumo_tem_rota_hora_codigo_duracao_e_sha`
- `test_monitor_erro_do_app_falha_o_workflow`
- `test_workflow_passa_o_sha_publicado`
- `test_base_em_preparo_aparece_como_estado_claro`
- `test_falha_da_base_mostra_incidente_sem_caminho_local`

Não validado:
- o workflow novo rodando no GitHub Actions;
- o Playwright contra o site real (o site está privado);
- os textos reais da página de login e da página de "dormindo" do Streamlit (as fixtures reproduzem os textos
  conhecidos; o 303 → `/-/login` foi visto ao vivo);
- a correlação de um 503 com os registros do servidor (não há como ler esses registros daqui).

Riscos e reversão:
- O monitor faz até 6 pedidos HTTP a mais a cada 6 h (leves).
- Para voltar: `git revert b83a261`.

Decisões do dono (não tomadas):
- Manter o app **privado no Streamlit** (o monitor só vê o login; o app volta a dormir, porque o robô não conta como
  visita) **ou** deixá-lo público no Streamlit, protegido pela trava do próprio TIL (`TIL_SENHA`/`TIL_CONTAS`, perfil B,
  que já impede abrir sem senha).
- Os itens 2 e 3 da correção proposta pela Mesa (tempo de cada passo do início; estado de cada dependência) já existem
  em parte: linhas `[site] …` com memória e disco no registro do servidor (rodada 28f) e `site-diagnostico.yml
  passos=sim`. Não foram ampliados nesta rodada.

## TIL-OPS-110 — estado durável dos trabalhos

**Veredito: CONFIRMADA.**

Evidência:
- `src/data_hub/health.py::start_job` guardava o trabalho só em `_jobs` (dicionário do processo). `jobs()` devolvia uma
  cópia dele.
- Reiniciar o servidor fazia o trabalho sumir, sem registro de que tinha sido interrompido.
- Usado por `src/ui/pages/catalog.py:317,322,324` (painel de fontes).

O que mudou:
- Cada trabalho ganha `id` e `status` (`rodando` / `ok` / `erro`) e grava um registro mínimo em JSON:
  `id, nome, tipo, processo, inicio, fim, estado, erro`. Ficam os 50 últimos; a gravação é atômica, com nova tentativa
  no Windows.
- Caminho: `health.JOBS_PATH` (os testes usam `tmp_path`) → variável `TIL_JOBS_PATH` → `data/processed/jobs_status.json`.
  Em testes (`TIL_TESTES`) sem caminho explícito **nada é gravado**: `tests/test_day36_v36.py` chama `start_job` e
  escreveria em `data/`.
- `recover_jobs()` corre na 1ª leitura: registro `rodando` de OUTRO processo vira `interrompido`, com
  `erro = "interrompido: o servidor reiniciou antes do fim"`. `jobs()` junta os registros anteriores no mesmo formato
  que o painel já usa (`running`, `error`, `log`, `started`, `result`), sem mudar `catalog.py`: interrompido aparece como
  "⚠️ erro: interrompido…".
- Erro curto (`_short_error`): classe + mensagem com caminhos trocados por `<caminho>`, sequências com cara de chave
  (32+ caracteres) trocadas por `<omitido>`, no máximo 200 caracteres. O log e o resultado nunca são gravados.

Testes (falhavam antes):
- `test_trabalho_fica_gravado_com_estado_e_erro_curto`
- `test_reinicio_marca_trabalho_rodando_como_interrompido`
- `test_sem_caminho_em_testes_nada_e_gravado`

Não feito (o ticket pede mais e cada item é uma decisão de desenho):
- contagem de linhas lidas/gravadas;
- checkpoint, idempotência por fonte/temporada e trava entre processos;
- alertas de heartbeat;
- unificação com `sync_runs` e com `worker_status.json`.

O registro cobre o critério "reinício não vira sucesso".

Riscos: um arquivo pequeno a mais em `data/processed/` (fora do git, como o resto de `data/`). Para voltar:
`git revert 56872ac`.

## TIL-PERF-111 — custo de `block_transition`

**Veredito: CONFIRMADA** (custo real e crescendo como perdas × lances).

Evidência: `src/intelligence/scoped_evidence.py::block_transition`. Para cada perda (`itertuples`), o laço filtrava o
DataFrame inteiro, `d[(period == …) & (time > t) & (time <= t+15)]`.

Medição — `python scripts/bench_block_transition.py --repeticoes 3`. As partidas são sintéticas, com 4 períodos +
pênaltis, tempos com décimos (há empates) e 0,2% dos lances sem tempo. Os números foram tirados neste container; o PC
do usuário (i7-4770) deve ser mais lento nos dois casos.

| lances | perdas | antes (s) | depois (s) | ganho | resultado igual? |
|---:|---:|---:|---:|---:|:---:|
| 2.000 | 51 | 0,044 | 0,0038 | 12× | sim |
| 10.000 | 235 | 0,206 | 0,0057 | 36× | sim |
| 50.000 | 1.165 | 1,133 | 0,0133 | 85× | sim |
| 100.000 | 2.427 | 3,027 | 0,0209 | 145× | sim |

Uma partida real tem ~3.500–4.400 lances no StatsBomb (as 3 de demonstração) e ~1.300–1.900 na ESPN core. Por pergunta
o custo antigo era ~0,05–0,1 s: pequeno, mas quadrático.

O que mudou:
- Os tempos das finalizações do rival e das recuperações do time ficam ordenados por período, e cada perda faz uma busca
  binária (`np.searchsorted`).
- Mesma definição de antes:
  - mesmo período;
  - finalização em (t, t+15];
  - recuperação em (t, t+5];
  - perda ou lance sem tempo/período não casa;
  - o recorte de tempo continua aplicado só às perdas, como antes.

Testes de equivalência, comparando com `reference()`, a cópia fiel do laço antigo que fica em
`scripts/bench_block_transition.py`:
- `test_block_transition_igual_a_versao_antiga_em_partidas_sinteticas`: 4 partidas × 5 recortes (lado, tempo, minutos)
  × 2 lados;
- `test_block_transition_casos_de_borda`: mesmo instante, 15 s exatos, 15,1 s, outro período, tempo vazio, partida vazia;
- `test_block_transition_igual_nas_partidas_statsbomb_de_demonstracao`: as 3 partidas de `data/demo`;
- `test_block_transition_nao_cresce_como_perdas_vezes_lances`: 60 mil lances em menos de 0,5 s. Este falhava antes
  (~1,4 s).

Não feito:
- medir cada um dos outros blocos;
- memória, cache quente/frio e concorrência;
- limite de tempo com resposta parcial.

O ticket pede tudo isso; é trabalho de outra rodada.

Riscos: nenhum na definição (equivalência testada). Para voltar: `git revert 5f8eb1f`.

## TIL-POSTHOG-112 — eventos de produto privacy-safe

**Veredito: CONFIRMADA** (não havia nenhuma telemetria; `grep posthog` vazio no repositório).

O que mudou:
- Novo `src/ui/telemetry.py`:
  - **desligado por padrão**: só liga com `TIL_POSTHOG_KEY` em `os.environ` (o `.env` nunca é lido aqui); mesmo com a
    chave, desligado com `TIL_TESTES`, `CI` ou `GITHUB_ACTIONS`;
  - catálogo FECHADO de 6 eventos, cada um com as suas propriedades e validadores (lista fechada ou id curto);
  - `FORBIDDEN` documentado e testado: e-mail, nome, IP, token, senha, cookie, convite, pergunta, texto, `match_id`…;
  - latência e contagens viram faixas;
  - `distinct_id` é um uuid4 aleatório por sessão;
  - `$process_person_profile: false`;
  - fila limitada com envio numa thread; `capture` nunca lança exceção nem espera.
- Ganchos mínimos:
  - `src/ui/nav.py::sync_url` → `route_viewed`, um evento por troca de tela; `app_session_started` na primeira;
  - `src/ui/components.py::error_state` → `client_error`, só com o nome da classe do erro e a tela.
- **Assistente: gancho NÃO aplicado.** Outro agente está em `src/ui/pages/assistant.py`. A linha está em
  `docs/TELEMETRIA.md`. `assistant_answer(res, latency_s)` está pronto e testado: o texto da pergunta e da resposta não
  vazam.
- `app.py` não precisou de mudança: `nav.sync_url` já é chamado em toda tela.

Testes (o módulo não existia, então todos falhavam antes):
- `test_telemetria_desligada_por_padrao`
- `test_telemetria_recusa_campos_proibidos[12 campos]`
- `test_telemetria_recusa_valor_livre_e_evento_fora_do_catalogo`
- `test_telemetria_assistente_sem_texto_da_pergunta`
- `test_telemetria_troca_de_tela_e_erro`
- `test_telemetria_nunca_trava_nem_lanca`
- `test_ganchos_minimos_nas_telas`

Não validado:
- envio real para o PostHog (não há chave e não deve haver em teste);
- o comportamento de `$ip: null` no servidor do PostHog. A garantia de verdade é a opção "Discard client IP data" do
  projeto, que é configuração do dono;
- React: nada foi instrumentado.

Decisões do dono:
- ligar ou não;
- região do servidor;
- retenção e acesso;
- consentimento;
- gravação de sessão — recomendado: não.

Para voltar: `git revert ff329d8` (os ganchos ficam inertes sem a chave).

## TIL-POSTHOG-113 — painéis

**Veredito: PARCIALMENTE CONFIRMADA.**

Os painéis estão definidos em `docs/TELEMETRIA.md` (ativação, descoberta, saúde por tela, Assistente, busca), com os
denominadores escritos e **sem nenhum número**: não há dado de uso.

Painéis de Scout, Escalação, retenção e experimentos dependem de eventos ainda fora do catálogo.

## TIL-OPS-114 — Sentry / OpenTelemetry (proposta, nada instalado)

**Veredito: CONFIRMADA** como lacuna. Hoje os erros vão para:
- `data/erros_tela.log` (`components.error_state`);
- `data/perf.jsonl` (`src/ui/perf.py`);
- o registro do servidor do Streamlit (`boot_log`).

Não há agrupamento, alerta nem ligação com a versão publicada.

Proposta (ordem de custo crescente):
1. **Sem dependência nova (primeiro passo):** o código de incidente desta rodada estendido a `error_state`. Ele grava a
   mesma chave no `erros_tela.log` e no evento `client_error`, e junto com `app_version` permite achar o rastro sem
   reproduzir a pergunta. O `site-acordado.yml` já falha e manda e-mail do GitHub quando o site cai.
2. **Sentry (SDK `sentry-sdk`, plano grátis):** só com `TIL_SENTRY_DSN` definido, como a telemetria.
   - `release` = `SITE_VERSION`; `environment` = pc/site;
   - `send_default_pii=False`; `before_send` apagando `request`, `cookies`, `user` e variáveis locais;
   - `max_request_body_size="never"`;
   - sem breadcrumbs de log que possam ter texto da pergunta;
   - tags só de baixa cardinalidade: `route_id`, `error_code`;
   - integração com o Streamlit pelo próprio `error_state` (`capture_exception`), não pelo `sys.excepthook`.
   - Exige uma dependência nova: decisão do dono.
3. **OpenTelemetry:** só se a API FastAPI for publicada. Spans de rota, consulta SQL (texto normalizado, sem
   parâmetros) e carga do modelo, exportados para um coletor. Para o Streamlit de um usuário só, o custo é maior que o
   ganho; `perf.jsonl` + `site-diagnostico.yml` já cobrem o desempenho.

Alertas que valem a pena:
- site caiu: já existe, pelo monitor;
- memória perto do limite: `site-diagnostico.yml`;
- `site-atualizar.yml` em `FAILED`: já existe.

## TIL-OPS-119 — runbook

**Veredito: CONFIRMADA** (não havia checklist único).

Feito: `docs/RUNBOOK_DEPLOY.md`, com os nomes conferidos no repositório. Cobre:
- antes de publicar: testes, SHA na `main`, as 4 conferências, segredos por nome, esquema (`user_version`) e peso;
- publicar: `site-branch.yml`, Reboot, base nova;
- depois de publicar: SHA × `SITE_VERSION` pelo monitor, estado por rota, memória pelo `site-diagnostico.yml` (referência
  ~2,1 GB × limite ~2,7 GB), fumaça manual com senha, frescor dos dados, registro na Mesa;
- quando o site cai;
- rollback de código (`site-branch.yml` com o SHA anterior) e de base: não há rollback automático; histórico do dataset
  no HF ou reenviar pelo PC.

Não validado: os passos não foram executados de ponta a ponta nesta sessão.

---

## Descobertas novas

1. **Guia × robô em conflito.** `docs/PUBLICAR_SITE.md` §6 passo 5 manda deixar o app "Only specific people can view
   this app". O `site-acordado.yml` (28s) foi feito para visitas anônimas. Com o app privado, o robô para no login do
   Streamlit e o app volta a dormir. O monitor agora diz isso como `login_streamlit` (aviso, não falha). A decisão é
   do dono (ver TIL-OPS-088).
2. **Caminho local na tela de erro da base** — corrigido (TIL-OPS-088, acima).
3. `site-acordado.yml` usa `actions/checkout@v4` e `setup-python@v5`, que geram o aviso "Node.js 20 is deprecated" no
   log de 22/12. Funciona; atualizar as versões fica para quem cuidar dos workflows (não mexido).
4. `tests/test_day36_v36.py` chama `health.start_job` de verdade. Com a persistência, ele gravaria em `data/processed/`.
   Por isso, em testes, a persistência só liga com caminho explícito.

## Arquivos tocados

- Da minha lista:
  - `scripts/manter_site_acordado.py`
  - `.github/workflows/site-acordado.yml`
  - `src/data_hub/health.py`
  - `src/intelligence/scoped_evidence.py`
  - `scripts/bench_block_transition.py` (novo)
  - `src/ui/telemetry.py` (novo)
  - `src/ui/nav.py` (gancho de 6 linhas)
  - `src/ui/components.py` (gancho de 6 linhas)
  - `src/tools/baixar_nucleo.py` (só estados e textos)
  - `docs/TELEMETRIA.md`
  - `docs/RUNBOOK_DEPLOY.md`
  - `tests/test_r28v_operacao.py`
- Fora da lista: `tests/fixtures/site_monitor/*.html`, as páginas de exemplo que o ticket pede.
- Não tocados: `app.py`, `src/ui/loading.py` (não precisaram) e `src/ui/pages/assistant.py`.
