# Rodada 28v — segurança, autenticação e contratos da API

Base: o worktree estava na `main` (b022336). Avancei por fast-forward até `claude/r28v-integracao` (9e6e200), que é
a base que o briefing pede. Não houve rebase nem reset. Todos os testes novos estão em `tests/test_r28v_seguranca.py`.

## TIL-SEC-089 — fonte privada na API sem autenticação · **CONFIRMADA**

**Evidência (antes):**
- `apps/api/main.py`: `GET /api/v1/matches` e `GET /api/v1/sources` não tinham `dependencies=[Depends(_limit)]`. Só
  as três rotas PESADAS olhavam `TIL_API_PRIVADA`.
- `src/data_hub/license_policy.py::sql_filter()` devolve `""` quando `mode()=="todas"`.
- Cenário reproduzido: `TIL_API_FONTES=todas` e nenhuma outra variável. Um anônimo recebia todas as partidas
  fotmob/espn/statsbomb pelo `/matches` e as contagens pelo `/sources`. O antigo
  `test_owner_private_mode_sees_everything` confirmava isso: fazia o pedido sem token e esperava ver tudo.
- `_limit` aceitava qualquer papel. Uma conta comum (`usuario`) teria acesso às fontes privadas.

**Causa raiz:** a decisão de acesso estava espalhada por rota. Faltava uma regra única no nível do app.

**Mudança:**
- `apps/api/policy.py::decide(categoria)` agora é a única regra. `_guard` é uma dependência **global** do app
  (`FastAPI(dependencies=[Depends(_guard)])`): roda em toda rota, inclusive nas criadas no futuro.
- Rota fora de `ROUTE_POLICY` recebe 403 `rota_sem_politica`. O teste "rota sem decisão falha" da 28p continua lá.
- `todas` ⇒ login obrigatório em toda rota que lê a base (licenciadas e pesadas), com ou sem `TIL_API_PRIVADA`. O
  papel tem de estar em `TIL_API_PAPEIS_PRIVADOS` (padrão `admin,analista`). Os outros papéis recebem 403.
- `todas` sem `SUPABASE_URL`: `create_app` levanta `RuntimeError`, sem valor de variável na mensagem, e a API não sobe.
  Se o ambiente mudar com o processo no ar, as rotas de dados respondem 503 `configuracao_insegura` e o `/readyz`
  responde 503 com `configuracao: "insegura"`.
- `/me` usa o usuário validado pela guarda.
- A verificação do `TIL_API_PRIVADA` saiu do `_limit` e foi para a guarda. O `_limit` ficou só com o limite e a
  simultaneidade. O corpo do handler `/api/v1/ai/lab/ask` **não foi tocado**.

**Testes:** todos falhavam antes e passam depois.
- Cinco combinações de ambiente:
  1. `todas` sem autenticação: não sobe;
  2. `todas` com autenticação e sem PRIVADA: 401;
  3. `todas` com PRIVADA: 401 sem token e 200 com admin/analista;
  4. fontes públicas com PRIVADA;
  5. padrão.
- JWT: expirado, `iss` errado, `aud` errado, sem `exp`, sem `sub` e outra chave dão 401. Papel `usuario` ou
  desconhecido dá 403. As chaves RSA são geradas na hora e `_jwks_client` é trocado; nenhuma rede.
- Inferência: a mesma API sobre duas bases (só públicas × públicas + privadas). Todas as respostas que um anônimo vê
  são **idênticas**: páginas por cursor e por offset, `has_more`, `q`/`team`/`competition`, `data_source`,
  `data_level`, `/sources` e 404 de partida privada = 404 de id inexistente.
- A guarda está nas dependências do app; uma rota esquecida recebe 403.

**Não validado:** Supabase real (JWKS de verdade) e o deploy da API.

**Risco e reversão:**
- Quem roda `todas` hoje sem `SUPABASE_URL` vai ver a API recusar a subida. É de propósito.
- Para voltar ao comportamento anterior, reverter o commit `2125513`.
- Tive de ajustar três testes antigos que usavam `todas` sem login: `test_api_read_only`,
  `test_api_license_007::test_owner_private_mode_sees_everything` e `test_r27x_security` (lab/ask e a rota `/__eco`,
  que ganhou uma decisão só no teste).

**Decisões do dono:**
- os papéis com acesso a fontes privadas (`TIL_API_PAPEIS_PRIVADOS`, hoje admin/analista);
- manter `TIL_API_PRIVADA=0` como padrão;
- RLS e cadastro aberto no Supabase. Se o Supabase deixar qualquer pessoa criar conta, o papel `usuario` só vê
  fontes públicas.

## TIL-SEC-090 — cadastro sem freio e com enumeração de e-mail · **CONFIRMADA** (com 1 detalhe INCORRETO na Mesa)

**Evidência:**
- `src/ui/gate.py::_accounts_gate` chamava `A.create_account` sem throttle. O login usa `_throttle_*`.
- `src/ui/accounts.py::create_account` respondia "Já existe conta com esse e-mail".
- **Descoberta:** `create_account` fazia SELECT e depois INSERT. Com 8 threads criando o mesmo e-mail, 7 estouravam
  `sqlite3.IntegrityError`, que sobe sem tratamento até a tela.
- **Incorreto na Mesa:** `src/ui/pages/accounts_view.py` não chama `create_account`. Ele só bloqueia e apaga contas.

**Mudança:**
- `accounts.signup(..., key)` usa o mesmo throttle do login (tabela `tentativas` com reserva em memória), com a chave
  `gate._tkey("cadastro")` por origem. **Toda** tentativa conta: criada, convite errado ou e-mail repetido. São 5
  por janela de 15 min; depois, espera de 1 min que dobra até 15 min.
- O registro (`til.contas`) leva só `motivo=<código>`: nada de nome, e-mail, senha, convite ou origem.
- E-mail repetido recebe `SIGNUP_GENERIC` ("Não foi possível criar a conta com esses dados. Se você já tem conta,
  use Entrar.").
- O INSERT é atômico: `IntegrityError` vira a mensagem genérica.
- Falha no cadastro alimenta o freio geral do gate.
- `set_status`/`delete` recusam a conta de `TIL_DONO_EMAIL` e devolvem o motivo; o painel mostra o erro.

**Testes:** cadastro em massa (5 criadas, depois espera; outra origem continua livre), convite inválido que trava,
e-mail repetido genérico, corrida de 8 threads (1 conta, 0 exceções), registro sem segredo, dono protegido, conta
pendente que não entra. Também cadastro em massa pela tela real (AppTest, ver 082). Ajustei
`tests/test_day48_r21.py`, que esperava "Já existe".

**Limites honestos:**
- Sem verificação de e-mail, o cadastro bem-sucedido entra na hora. Isso por si só distingue "criou" de "já existe";
  a mensagem genérica só tira a confirmação explícita. Com convite exigido (padrão do script), testar e-mails exige um
  convite válido e fica limitado a 5 tentativas.
- Sem `TIL_TUNEL` confiável, a chave é por sessão mais o freio geral (mesma regra do login).

**Não feito (decisão do dono):** verificação de e-mail, recuperação de senha (não existe no app) e persistência do
`data/contas.db` e do segredo dos cookies no deploy.

**Reversão:** reverter o commit `50e1381`.

## TIL-SEC-082 — teste do gate com função inventada · **CONFIRMADA** (só no teste; o código do gate estava certo)

**Evidência:** `tests/test_r28u_gate.py::test_visitante_barrado_nao_dispara_download` define `require()` e `Barrado`
dentro do próprio teste e não chama `src.ui.gate.require`.

**Mudança (só teste):** a fixture `app_run` roda o **app.py inteiro** com
`streamlit.testing.v1.AppTest.from_file("app.py")`.
- `gate.require`, `baixar_nucleo.prefetch` e `_boot_start` são os reais.
- Espiões só em `_boot_download` (o download), `first_run_gate` (barra de preparo), `warmup.start` e
  `loading.splash_gate` (devolve False: a base não é aberta).
- `TIL_MODO_PUBLICO=1` e `TIL_SENHA` vêm de variável de teste. `dotenv.load_dotenv` vira nada: o app.py chama
  `load_dotenv()`, que leria um `.env` das pastas acima.

**Casos:**
- visitante para na senha (também com senha errada) e nada é chamado;
- sessão autorizada: prefetch em todo clique, mas **1 download** com 2 abas e vários cliques;
- erro no preparo permite nova tentativa;
- modo contas sem conta: nada é preparado;
- cadastro em massa pela tela real é freado.

**Prova de que o teste morde:** com `return` no início de `gate.require` (mutação temporária, desfeita), os 5 testes
falharam. Leva cerca de 2 s.

**Não validado:** navegador real e Streamlit Cloud.

## TIL-API-109 + parte servidor do TIL-REACT-103/104 · **CONFIRMADA**

**Evidência:**
- `/matches` só tinha `limit`/`offset`, sem `next_cursor`/`has_more`, sem busca por texto e sem envelope de erro.
- **Descoberta:** `/readyz` com arquivo que não é SQLite dava **500**, porque `sqlite3.DatabaseError` não era tratado.
  `/matches` e `/sources` sem base também davam 500.

**Mudança:**
- **Cursor** opaco (base64 de data e id), validado: lixo, chave a mais ou mais de 200 caracteres dá 400
  `cursor_invalido`. A busca é por posição (`match_date DESC, match_id DESC`, NULL no fim, com colunas cruas, sem
  COALESCE que impediria índice).
- `has_more` vem de `limit+1`. `offset` mantido. `cursor` junto com `offset` dá 400.
- `q`, `team` e `competition`, sem acento e sem caixa (`til_fold` registrado na conexão só-leitura), com `%` e `_`
  escapados. A resposta devolve `q`/`team`/`competition`, como combinado com o cliente React.
- **Envelope:** `detail` (compatível) + `error{status, code, message, request_id}`, inclusive nos 422.
- `X-Request-ID` validado ou gerado; vai no cabeçalho, no registro `til.api` (só id, método, rota e status) e no erro.
- **/readyz:** `processo`, `base` (pronta/ausente/em_preparo/corrompida), `configuracao` e `versao_esquema`
  (`user_version`), sem caminho. O cache do `quick_check` (5 min) **já existia**: confirmado por teste, 1 execução em
  5 sondagens.

**Testes:** o cursor percorre tudo igual ao offset (limit 1, 2 e 4); fica estável com partida nova inserida no meio;
há casos de cursor inválido, filtros, envelope 404/422, `X-Request-ID`, estados do readyz e base corrompida = 503.

**Não validado:**
- desempenho com 400 mil+ partidas. `til_fold` em LIKE varre a tabela; o cursor sem filtro de texto usa a ordem.
  Recomendo `idx_matches(match_date, match_id)` no banco publicado, se não existir.
- Não há contagem total, de propósito.

**Fora do escopo:** geração de tipos pelo OpenAPI e busca de jogador/apelido (fica com o React/catálogo).

## Descobertas novas
1. A corrida no cadastro (`IntegrityError` na tela) foi corrigida.
2. `/readyz` dava 500 com base corrompida; foi corrigido.
3. `/matches` e `/sources` davam 500 sem base; agora dão 503 `base_indisponivel`.
4. Papel `usuario` (qualquer conta Supabase) teria acesso a fontes privadas; agora fica restrito.
5. O worktree nasceu na `main`, não na `claude/r28v-integracao`; avancei por fast-forward.

## Arquivos fora da lista
`tests/test_api_read_only.py`, `tests/test_api_license_007.py`, `tests/test_r27x_security.py` e
`tests/test_day48_r21.py`. São só ajustes de teste exigidos pelo comportamento novo.

## Testes rodados
- `tests/test_r28v_seguranca.py`: 45 testes (35 falhavam antes da mudança).
- Rodada focada (API, licenças, segurança 27x, política 28p, IA do lab, gate 28u, contas 21 e o arquivo novo): verde.
- Suíte inteira, uma vez, no fim: `python -m pytest -q -p no:cacheprovider -x -W error::pandas.errors.Pandas4Warning`
  → **1166 passed**, 30 avisos, 0 falhas (684,7 s).
- Prova fixa do Assistente: não rodada, porque o Assistente não foi tocado.
