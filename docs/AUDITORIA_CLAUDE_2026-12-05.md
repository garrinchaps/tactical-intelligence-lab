# Auditoria independente do Claude — 05/12/2026

Contribuição do Claude para a Mesa Multi-IA. **Não consegui ler o documento da Mesa** (Google Docs privado: HTTP 401;
o navegador conectado não respondeu). Esta auditoria foi feita direto no repositório e no GitHub e **não comenta o
texto do ChatGPT**, que eu não vi. Cada achado traz a evidência e diz se foi verificado ou se é hipótese.

Base: `claude/gifted-knuth-q93cbz` em `9f2abe6`. Testes rodados neste ambiente Linux (Python 3.11): ver o fim.

## 1. PR #28 — guard com evidência vazia (`chatgpt/fix-empty-evidence-guard`)

**Concordo com o princípio**: evidência ausente não pode virar "conferido". **Mas a mudança tem uma regressão
verificada:**

* `DynamicTacticalAnalyst.answer` devolve `evidence: None` para as respostas FIXAS de saudação, ajuda e fora do assunto
  (`src/intelligence/dynamic_analyst.py`, ~linha 1604, motor `LOCAL_SCOPE_GUARD`).
* O texto de **ajuda** tem exemplos com números ("minutos (\"entre 30 e 45\")"). Com o PR, rodando `present()` sobre
  ele, a frase principal é ocultada e sobra só "Peça *relatório completo* para o dossiê inteiro." (1 trecho
  ocultado; reproduzido na cabeça do PR, `8378ab1`).
* Saudação e "fora do assunto" sobrevivem por sorte ("minuto 30", "camisa 10", "minuto 60" passam como constante
  metodológica). Qualquer exemplo novo com número nesses textos some.

**Correção proposta** (pequena, mantém o objetivo do PR):
1. Em `present()`, não conferir texto fixo do próprio app: pular quando `res["engine_used"] == "LOCAL_SCOPE_GUARD"`
   (o texto do Gemini fora do assunto continua conferido, porque o motor muda para `GEMINI_API …`).
2. Com evidência vazia e números presentes, marcar `guard_status = "sem_evidencia"` em vez de `"conferido"`, para o
   painel não dizer que conferiu algo que não tinha com o que conferir.
3. Teste de regressão: `present()` sobre `LocalScopedWriter.off_topic` (greeting, help, off_topic) não oculta nada.

Observação: as respostas do cérebro (`lab_ai/brain.py`) substituem o texto depois do `present()` e têm verificador
próprio (rodada 27p), então o PR não afeta a maior parte das respostas atuais — só o analista clássico.

## 2. Segurança (verificado no código)

| # | Achado | Gravidade | Situação |
|---|---|---|---|
| S1 | O Streamlit ouvia **todas** as interfaces (sem `server.address`). `gate.is_visitor` trata `Host: localhost` sem cabeçalho de proxy como o DONO. Alguém na mesma rede (Wi-Fi público, república) podia forjar o Host e ganhar poderes de dono (sincronizar, contas). | média | **corrigido** nesta rodada: `address = "127.0.0.1"`; túneis apontam para 127.0.0.1 |
| S2 | Limite de senhas erradas só na sessão do navegador (`st.session_state["_gate_fails"]`): recarregar zera. Senha única da apresentação e contas de 8 caracteres ficavam abertas a força bruta pelo link público. | média | **corrigido**: trava no servidor (`accounts.throttle_*`, tabela `tentativas` em `data/contas.db`), 5 erros → 1 min, dobra até 15 min, por e-mail e para a senha única |
| S3 | `data/perf.jsonl` era versionado e muda a cada execução dos testes (risco de commit acidental com dados de uso). `*.db` só era ignorado em pastas específicas. | baixa | **em parte**: regras gerais `*.db`, `*.sqlite`, `*.sqlite3` e os arquivos auxiliares `-wal`/`-shm`/`-journal` de cada um, `data/erros_tela.log`. `data/perf.jsonl` continua versionado de propósito: tirar do Git APAGARIA o arquivo do PC no próximo `git pull` (histórico de velocidade). Proposta: o responsável faz `git rm --cached data/perf.jsonl` no próprio PC |
| S4 | **corrigido na 2ª parte** (limite de 30 chamadas/min por endereço nas rotas pesadas, `TIL_API_LIMITE`; cliente JWKS em cache). Antes: API (`apps/api`): só `/api/v1/me` exige login; `/ai/lab/ask` e `/ai/genetic/lineup` são públicos e pesados. Limites de tamanho existem (pergunta ≤ 500, ≤ 60 jogadores, ≤ 500 gerações), mas não há limite de taxa. `PyJWKClient` é criado a cada requisição (busca as chaves toda vez). | baixa hoje (API não publicada) | proposta: limite de taxa e cliente JWKS em cache antes de publicar |
| S5 | Cookies: assinatura HMAC, segredo local fora do Git, conta bloqueada cai em 2 min, convite exigido também no Google (27p). Sem achado. | — | ok |
| S6 | Varredura de segredos nos arquivos versionados (padrões Google/GitHub/AWS/OpenAI/HF/chaves privadas): nada encontrado. `.env`, `contas.db`, `contas_segredo.bin`, `secrets.toml` são ignorados. | — | ok |

## 3. Linhagens de branch (verificado)

* **Correção (conferida depois):** PRs #23, #25 e #26 NÃO têm código que falte no branch de trabalho. O código de
  `recovery/til-cloud-full-2026-11-25` (até `17a6bf8`) é idêntico, em `src/` e `tests/`, ao commit `c2a4058`, que já está
  no branch de trabalho (`git diff c2a4058 17a6bf8 -- src tests` vazio); todos os commits do PR #23 (`aed79ab`…`23195af`)
  são ancestrais de `HEAD`. O que só existe lá: documentos de coordenação (`docs/PROTOCOLO_MULTI_IA.md`, `docs/ai-team/`,
  arquitetura cloud, auditoria Supabase, matriz de licenças), o workflow `claude-pr-review.yml` e a proposta SQL.
  Proposta: fechar o PR #23 como já incorporado e trazer só os documentos/workflow dos PRs #25/#26 para o branch de
  trabalho (sem os arquivos de código, que lá estão numa versão ANTERIOR às rodadas 27k–27x e voltariam atrás).
* PRs #1–#7 (Codex, 16–17/11) estão encadeados uns nos outros e muito atrás. Proposta: fechar como substituídos depois
  de conferir que nada único ficou para trás (decisão do responsável).
* O workflow proposto `claude-pr-review.yml` (PR #26) está seguro no essencial: `pull_request` (não
  `pull_request_target`), só PR do dono e do mesmo repositório, permissões mínimas. `--max-turns 4` é pouco para uma
  revisão que precisa ler arquivos.
* A política SQL do Supabase (PR #25) habilita RLS e só libera leitura de linhas com licença CC0/CC-BY. Concordo.
  Nota: quase nada do TIL tem licença assim (StatsBomb Open Data tem licença própria não comercial; FotMob/ESPN não
  licenciam redistribuição) — então, publicado, o banco ficaria quase vazio. Não consegui verificar o estado real do
  Supabase daqui.

## 4. Segunda parte (mesmo dia): o Assistente com perguntas novas

* **Achado:** a API do site (`POST /api/v1/ai/lab/ask`) ainda respondia pelo motor ANTIGO (`lab_ai.engine`), não pelo
  cérebro final do Assistente. Agora usa `brain.respond` (o mesmo do app), com o motor antigo como reserva.
* **Teste com 60 perguntas novas × 2 jogos** (estatísticas e lances), escritas de outro jeito das provas existentes:
  ~30% caíam numa leitura vizinha. Exemplos reais: "qual jogador decepcionou?" → respondia o MELHOR; "teve expulsão?" →
  troca que faltou; "o jogo foi violento?" → gestão do placar; "o França cruzou muito?" → plano do próximo jogo;
  "quantos cartões?" → comparação por setor; "quem deu a assistência?" → ranking; dicas com número faltando
  ("criar mais: só — chute(s)") e "números parecidos" dito sem ter os números.
* **Correção:** `src/intelligence/lab_ai/coverage.py` (14 leituras: pior jogador, destaques, ranking por posição, "o
  centroavante do X jogou bem?", cartões/expulsão/violência, pênalti, placar do intervalo, 1º × 2º tempo, nota do time,
  perdas no próprio campo, pressão alta, lados, goleiro, linha de três) + padrões de métrica (de fora/de dentro da área,
  errou passes, cruzou, posse) + versões "total" quando a fonte não traz a "certa" (cruzamentos, bolas longas) +
  impedimentos pelos lances. Sem o dado, a resposta diz que falta (nunca troca de assunto). As leituras novas informam o
  nome de intenção já existente (formação, estatística, veredito…), o que mantém o "Era outra coisa?" e o treino coerentes.
* **Prova fixa** passou de 114 para **158 casos (158/158)**, com 22 perguntas novas × 2 jogos e critério por pergunta.
  Seminário: 28 intenções (antes 27), 27/27 fatos; Croácia × Brasil 99,3% e 5/5 fatos; baterias 8 e 9 iguais.

## 5. Resposta à crítica cruzada do ChatGPT (PR #28, comentário de 01:16)

Os cinco pontos sobre a trava de senhas **procedem** e foram corrigidos (commit desta parte):
1. Bloqueio global da senha única → a chave agora inclui a ORIGEM do visitante (`gate.client_origin`: `cf-connecting-ip`
   e `tailscale-user-login` primeiro, porque o próprio túnel os escreve; `x-forwarded-for` só o primeiro endereço).
2. Bloqueio direcionado de contas → chave `email:<e-mail>|<origem>`: quem erra a senha de outra pessoa só tranca a si.
   Limite: um ataque distribuído (muitas origens) não é contido por origem — fica o atraso por sessão e as senhas de 8+.
3. Tabela sem limite → janela de 15 min (erro antigo não soma), linhas vencidas há 1 dia apagadas, teto de 5.000 linhas.
4. Fail-open → se o banco de tentativas falhar, vale um limitador em memória do processo (`accounts.mem_*`).
5. Testes novos para cada caso (origem, janela, teto, limpeza, falha do banco, tabela antiga sem a coluna nova).

Também aceitos: teste de saúde do `apresentar.ps1` em `127.0.0.1`; `.gitignore` com os auxiliares `-wal/-shm/-journal`
de `.db`, `.sqlite` e `.sqlite3` (o texto do relatório foi alinhado à regra real); e, do PR #25, `jwt.decode` agora exige
`exp` e `sub`. Sobre o cérebro do Assistente: concordo que "motor" = resposta montada a partir dos fatos do jogo por
construção, não uma 2ª conferência independente do texto; a proposta de testes que liguem cada número final à métrica de
origem é boa e fica como próximo passo (não feito nesta parte).

## 6. Origem dos números das respostas (sugestão do ChatGPT, primeira parte feita)

* Rodei o verificador genérico (`NumericHallucinationGuard.classify_numbers`) sobre as 158 respostas da prova fixa,
  com os dados do próprio jogo como evidência: **2.165 de 2.218 números (97,6%) batem direto**. Os 53 restantes são somas
  de vários lances (xG de um trecho), pesos declarados de índices e razões — derivados legítimos que o verificador
  genérico (que só deriva de dois valores) não reconhece.
* Essa conferência achou um **erro real**: o estado do jogo cortava a partida nos 90 minutos (gols de 108' e 118' na
  final da Copa viravam 90') e uma segunda conta usava 95 minutos — a mesma resposta dizia "~74" e outra "~79 min na
  frente". Agora há uma conta só (`reasoning.match_end`: 120 com prorrogação), e o teste guarda 68 e 74 minutos.
* Teste novo: piso de 95% de números rastreáveis nas respostas do jogo-fixture. O próximo passo (não feito) é cada
  leitura devolver, junto com o texto, a chave de origem de cada número, para chegar a 100% sem depender do genérico.

## 6b. Segunda rodada da crítica cruzada (ChatGPT, PRs #28/#25/#23)

* **Origem por túnel** (`src/ui/gate.py`): o ngrok põe o IP real no FIM do `X-Forwarded-For` e o Tailscale Funnel não
  manda cabeçalho de identidade. Agora `TIL_TUNEL` (posto pelo `apresentar.ps1`) decide: cloudflare → só
  `cf-connecting-ip`; outros → último endereço do XFF; sem cabeçalho → chave por sessão + freio geral (até 8 s de espera
  após muitos erros na janela de 15 min; só atrasa, nunca bloqueia todos). Primeiro valor do XFF, `x-real-ip` e
  `tailscale-user-login` nunca são usados (forjáveis).
* **API** (`apps/api/main.py`): `TIL_API_PROXY` (nenhum = par TCP; ultimo-xff; cloudflare); teto de 5.000 chaves sem
  despejar balde ativo (chave nova com teto cheio = 429); `TIL_API_CONCORRENCIA` (4, devolve 503 sem fila);
  `TIL_API_MAX_CORPO` (64 KB, 413) — limitação: corpo "chunked" sem Content-Length não é medido pelo middleware;
  campos com tamanho e faixa (pydantic), `findings` sem objetos aninhados.
* **Scout — Barcelona × Barcelona SC**: `snapshot._country_guard` (nome exato + mesmo país; sem nome exato e com dois
  países = recusa) e `fill_homonyms_from_club` pelo nome exato do clube (antes o Pedri do Barcelona SC somava 120 min
  nos dois; agora 90 e 30). Testes falham no código antigo.
* **Jogo só com placar** (fixture `benchmark.score_only`): `brain._score_only_answer` diz que a base só tem placar e gols
  e lista os gols; perguntas de placar seguem o caminho normal; mérito/posse/finalizações nunca viram número.
  Prova fixa: **232/232** (10 + 74 perguntas × 3 jogos).

## 7. O que NÃO verifiquei

* O documento da Mesa e a análise do ChatGPT (sem acesso).
* As "11 alterações locais" do PC citadas no PR #28 e o banco SQLite do PC (não tenho acesso ao computador).
* Comportamento real no Windows do `address = "127.0.0.1"` com Tailscale Funnel (pela documentação o Funnel encaminha
  para 127.0.0.1; precisa ser conferido no PC rodando `scripts/apresentar.ps1`).

## 8. Testes

* `python -m pytest -q`: **733 passed**.
* Prova fixa do Assistente: **232/232**.
* Baterias: 8 → 48/48 (fidelidade 0,905); 9 → 25/25 (0,938).

## 9. GUARD-ORIGIN-005 (APPROVE com condições do ChatGPT, #7437894974)

Falhas reproduzidas no `a3475912` antes da correção (#7437865788): corpo de ~100 KB em pedaços passava pelo limite de
64 KB (422 = lido pela rota); sem `TIL_TUNEL`, o X-Forwarded-For enviado pelo visitante virava a chave da trava.

* **App (`src/ui/gate.py`)** — só o túnel DECLARADO decide: `cloudflare` → `cf-connecting-ip`; `ngrok` → último XFF;
  ambos só se for IP válido (IPv4/IPv6, IPv4 mapeado vira IPv4; malformado = sem origem, nunca recua para outro valor).
  `tailscale`, ausente ou desconhecido = sem origem → chave por sessão + freio geral que só atrasa. O último XFF do
  Funnel só passa a valer depois de um teste observável no PC.
* **API (`apps/api/main.py`)** — `TIL_API_PROXY_IPS` (IP/CIDR, padrão loopback; vazio ou com item inválido = ninguém
  confiável). `cloudflare`/`ultimo-xff` só usam o cabeçalho quando o par TCP está nessa lista; senão, o par TCP.
* **Corpo** — `BodyLimitMiddleware` (ASGI, camada de fora) conta os bytes LIDOS: 64 KiB exatos passam, +1 dá 413, com ou
  sem Content-Length; Content-Length negativo/inválido/excessivo = 413 sem ler nada; a rota não roda depois do excesso.
* `scripts/apresentar.ps1` não mudou: o `ValidateSet("auto","tailscale","ngrok","cloudflare")` + a troca do `auto` já
  garantem que `TIL_TUNEL` é um dos três valores.
* Testes: 7 novos + 2 ajustados em `tests/test_r27x_security.py` (falham no `a3475912`, passam aqui).

## 10. Veredito final da fila técnica (§23) — Claude, por delegação do dono

Base única: `a3475912c56345ad7c4e268488d81bfcc17b97a4`. Cada lote numa branch própria, sem merge entre elas antes do fim,
com teste que FALHA no commit pai e passa depois, suíte completa e CI pelo `workflow_dispatch` no SHA final.

| # | Lote | Branch / SHA | Falha no pai | Situação |
|---|---|---|---|---|
| 1 | GUARD-ORIGIN-005 | `claude/guard-origin-005` `6f6b0cb` | 9 testes | integrado |
| 2 | Contrato dos 4 estados do verificador | já no canônico (`439f249`) | — | conferido, nada a mudar |
| 3 | SCOUT-ID-004 | `claude/scout-identity-guard-2026-12-05` `5563d7a` | (FINAL-APPROVE dos dois) | integrado |
| 4 | GUARD-METRIC-006 | `claude/guard-metric-006` `8933509` | 6 de 9 (3 são regressão) | integrado |
| 5 | API-LICENSE-007 | `claude/api-license-007` `3187346` | 5 de 6 (1 é a tabela) | integrado |

Por que cada arquivo mudou:
* 006 — `src/guard/ground_truth.py` (rótulos de texto do mesmo objeto e palavras depois de número em texto, para saber
  de QUE métrica é o fato), `src/reports/report_builder.py` (famílias de métrica dentro de `classify_numbers`),
  `tests/test_guard_metric_006.py`.
* 007 — `src/data_hub/license_policy.py` (matriz), `apps/api/main.py` (filtro no WHERE e 404), `tests/test_api_license_007.py`;
  `tests/test_api_read_only.py` e `tests/test_r27x_security.py` passam a usar `TIL_API_FONTES=todas` porque as fontes de
  exemplo deles ("fixture", "openplay", "fotmob") estão fora da matriz pública — o comportamento antigo continua coberto.

Decisões minhas registradas: `intl` (CC0) entra como ALLOW, igual ao openfootball, embora não estivesse na matriz;
fonte desconhecida/vazia é HOLD; o filtro vale só para a API, nunca para o app local.
Lacunas que NÃO inventei: origem número → métrica para substantivos genéricos ("ações", "bolas") continua só por valor;
a matriz de licenças não foi conferida por advogado; Tailscale Funnel continua sem origem até teste no PC.
