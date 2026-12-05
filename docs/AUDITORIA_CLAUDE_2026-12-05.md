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
| S3 | `data/perf.jsonl` era versionado e muda a cada execução dos testes (risco de commit acidental com dados de uso). `*.db` só era ignorado em pastas específicas. | baixa | **em parte**: regras gerais `*.db`, `*.sqlite*`, `data/erros_tela.log`. `data/perf.jsonl` continua versionado de propósito: tirar do Git APAGARIA o arquivo do PC no próximo `git pull` (histórico de velocidade). Proposta: o responsável faz `git rm --cached data/perf.jsonl` no próprio PC |
| S4 | API (`apps/api`): só `/api/v1/me` exige login; `/ai/lab/ask` e `/ai/genetic/lineup` são públicos e pesados. Limites de tamanho existem (pergunta ≤ 500, ≤ 60 jogadores, ≤ 500 gerações), mas não há limite de taxa. `PyJWKClient` é criado a cada requisição (busca as chaves toda vez). | baixa hoje (API não publicada) | proposta: limite de taxa e cliente JWKS em cache antes de publicar |
| S5 | Cookies: assinatura HMAC, segredo local fora do Git, conta bloqueada cai em 2 min, convite exigido também no Google (27p). Sem achado. | — | ok |
| S6 | Varredura de segredos nos arquivos versionados (padrões Google/GitHub/AWS/OpenAI/HF/chaves privadas): nada encontrado. `.env`, `contas.db`, `contas_segredo.bin`, `secrets.toml` são ignorados. | — | ok |

## 3. Linhagens de branch (verificado)

* PRs #23, #25 e #26 têm base em `recovery/til-cloud-full-2026-11-25`, que se separou do branch de trabalho na
  rodada 27j (`77d7e88`). O branch de trabalho tem as rodadas 27k–27w (Assistente final, prova fixa 114/114) que
  essa linhagem não tem, e ela tem mudanças em `scout/engine.py`, `snapshot.py`, `assistant.py`, `squad.py` que o
  branch de trabalho não tem. **Juntar qualquer lado sem cuidado apaga trabalho do outro.** Proposta: escolher um
  branch-base único (sugiro `claude/gifted-knuth-q93cbz`, que é o que roda no PC) e trazer o que falta da outra
  linhagem commit a commit, com a prova fixa e o pytest a cada passo.
* PRs #1–#7 (Codex, 16–17/11) estão encadeados uns nos outros e muito atrás. Proposta: fechar como substituídos depois
  de conferir que nada único ficou para trás (decisão do responsável).
* O workflow proposto `claude-pr-review.yml` (PR #26) está seguro no essencial: `pull_request` (não
  `pull_request_target`), só PR do dono e do mesmo repositório, permissões mínimas. `--max-turns 4` é pouco para uma
  revisão que precisa ler arquivos.
* A política SQL do Supabase (PR #25) habilita RLS e só libera leitura de linhas com licença CC0/CC-BY. Concordo.
  Nota: quase nada do TIL tem licença assim (StatsBomb Open Data tem licença própria não comercial; FotMob/ESPN não
  licenciam redistribuição) — então, publicado, o banco ficaria quase vazio. Não consegui verificar o estado real do
  Supabase daqui.

## 4. O que NÃO verifiquei

* O documento da Mesa e a análise do ChatGPT (sem acesso).
* As "11 alterações locais" do PC citadas no PR #28 e o banco SQLite do PC (não tenho acesso ao computador).
* Comportamento real no Windows do `address = "127.0.0.1"` com Tailscale Funnel (pela documentação o Funnel encaminha
  para 127.0.0.1; precisa ser conferido no PC rodando `scripts/apresentar.ps1`).

## 5. Testes

* `python -m pytest -q`: **704 passed** (699 + 5 novos de segurança).
* Prova fixa do Assistente: **114/114**.
