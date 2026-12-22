# Segurança e privacidade do TIL (rodada 29)

Referência: **OWASP ASVS 5.0**, nível 1 (com itens do nível 2 onde se aplica a um app pessoal com poucos usuários).
O app é Streamlit: parte dos controles (cabeçalhos HTTP, cookies HttpOnly) fica fora do nosso alcance. Isso aparece
abaixo como "não cumpre" ou "parcial", com o motivo. Evidência = arquivo:linha ou teste.

## 1. Público × privado (o que mudou nesta rodada)

| Camada | Quem vê | Onde está |
|---|---|---|
| Vitrine (`TIL_VITRINE=1`): Início, Academia, Cobertura, Demonstração | qualquer pessoa | `src/ui/vitrine.py`, `src/ui/pages/vitrine.py` |
| Área autenticada: todo o resto | senha (`TIL_SENHA`) ou contas (`TIL_CONTAS`) | `src/ui/gate.py` (`require`) |
| Base privada (ESPN/FotMob/Transfermarkt) | só depois do login | `app.py` (rota antes do `gate.require`, `prefetch` depois) |

Regras de falha fechada (todas com teste em `tests/test_r29_vitrine.py`):
- `TIL_VITRINE` ausente, vazio, `0` ou valor não reconhecido (`talvez`, `2`) → vitrine desligada, tudo atrás da senha
  (`vitrine.config_state`, `test_configuracao_falha_fechada`, `test_configuracao_invalida_fica_fechada`).
- Erro ao decidir a rota → rota `app`, que passa pelo gate (`vitrine.route`/`decide`).
- Tela privada pedida pelo endereço (`?v=scout`, `/scout`, `/entrar`) sem login → formulário de login
  (`test_tela_privada_pelo_endereco_pede_login`).
- Anônimo NUNCA dispara `prefetch`/`first_run_gate`/pré-aquecimento (`test_anonimo_com_vitrine_ve_so_paginas_publicas`,
  espiões nas funções reais); só depois do login a base é preparada (`test_depois_do_login_o_app_completo_volta`).
- As páginas públicas não importam `context`, `db`, `service`, `baixar_nucleo` nem `warmup`
  (`test_pagina_publica_nao_importa_a_base`).
- Dado de fonte HOLD/EXCLUDE/desconhecida não entra na demonstração — nem ao gerar (`vitrine_publica.build`), nem ao ler
  um arquivo editado à mão (`sanitize`), nem ao desenhar (2ª barreira em `render_demo`)
  (`test_gerar_so_contagens_e_fontes_abertas`, `test_ler_saneia_arquivo_editado_a_mao`,
  `test_paginas_publicas_sem_dado_barrado`). Independe de `TIL_API_FONTES=todas` (`test_vitrine_independe_do_modo_da_api`).
- Contagens por fonte (ex.: "ESPN: 25 mil registros") aparecem na Cobertura: são fatos sobre a nossa base, não
  redistribuição. Nenhum time, placar, jogador ou número de jogo de fonte barrada aparece.

## 2. Checklist ASVS 5.0 aplicado

| Capítulo / requisito (resumo) | Situação | Evidência |
|---|---|---|
| V1 Codificação: saída escapada contra injeção de HTML | cumpre (vitrine) | `src/ui/pages/vitrine.py` `_e()` = `html.escape` em todo dado; `sanitize` tira `<`, `>` e controles |
| V2 Validação: entrada externa com tipo e tamanho | cumpre (vitrine) | `vitrine_publica.sanitize` (lista branca de campos, inteiros ≥ 0, datas AAAA-MM-DD, 2 MB máx.) |
| V4 API: rotas pesadas com login opcional, fontes privadas exigem JWT | cumpre | `apps/api/policy.py`, `tests/test_r28v_seguranca.py` (TIL-SEC-089) |
| V6 Autenticação: senha ≥ 8 caracteres | cumpre (contas) | `src/ui/accounts.py` `_create` |
| V6 Senha guardada com função lenta e sal | cumpre | `accounts.py:54` scrypt n=2^14, sal de 16 bytes por conta |
| V6 Comparação em tempo constante | cumpre | `gate.py:69` (`check`), `accounts.py:141` (`verify`) com `hmac.compare_digest` |
| V6 Limite de tentativas no servidor | cumpre | `accounts.py:241` (5 erros → 1 min, dobra até 15 min, janela 15 min), `gate.py:303` chave por origem confiável, `gate.py:348` freio geral |
| V6 Mensagens genéricas (sem enumerar contas) | cumpre | login "E-mail ou senha incorretos." (`accounts.py:141`); cadastro `SIGNUP_GENERIC` (`accounts.py:80`) |
| V6 Cadastro com freio e convite | cumpre | `accounts.py:119` (`signup`), `TIL_CONVITE`; Google novo fica "pendente" com convite (`accounts.py:154`) |
| V6 MFA | **não cumpre** | fora do escopo; o login Google (`st.login`) herda o MFA da conta Google |
| V7 Sessão: token assinado com segredo do servidor e validade | cumpre | `accounts.py:316/322` HMAC-SHA256, 30 dias; senha única: `gate.py:82` HMAC do dia |
| V7 Cookie `Secure` e `SameSite` | cumpre | `gate.py:105`, `gate.py:166` (`Secure; SameSite=Lax`) |
| V7 Cookie `HttpOnly` | **não cumpre** | o Streamlit não permite gravar cabeçalho `Set-Cookie`; o cookie é gravado por JavaScript. Mitigação: o valor é um HMAC (nunca a senha) |
| V7 Revogação de sessão | parcial | conta bloqueada cai em até 2 min (`gate.py:188`); "Sair" apaga o cookie só neste aparelho; trocar `TIL_SENHA` invalida as marcas da senha única; não há lista de sessões |
| V8 Autorização: área privada só com login, falha fechada | cumpre | `app.py` (rota → `gate.require`), `vitrine.route`, testes da seção 1 |
| V8 Ações pesadas bloqueadas para visitante | cumpre | `gate.visitor_blocked` |
| V11 Criptografia: segredos gerados com `secrets` | cumpre | `accounts.py` `_secret` (32 bytes), `secrets.token_hex` |
| V12/V13 Configuração: app só em 127.0.0.1 no PC | cumpre | `.streamlit/config.toml:18` |
| V13 Cabeçalhos de segurança (CSP, HSTS, X-Frame-Options) | **não controlável** | o servidor do Streamlit / Streamlit Cloud define os cabeçalhos; o app não tem como acrescentar |
| V13 Proteção CSRF | cumpre (padrão) | `server.enableXsrfProtection` do Streamlit fica no padrão (ligado) |
| V14 Dados sensíveis fora do Git | cumpre | `.gitignore` (`*.db`, `data/`, `.env`); conferências do CLAUDE.md §3 antes de cada commit |
| V16 Registro sem dado pessoal | cumpre | `accounts.signup` registra só o código do motivo; nenhuma senha/e-mail/origem no log |

## 3. LGPD — dados pessoais das contas

**O que guardamos** (só com `TIL_CONTAS=1`), no arquivo `data/contas.db` do servidor onde o app roda (PC do dono ou
disco do Streamlit Cloud, que é apagado quando o app reinicia):
- tabela `contas`: nome, e-mail, método (senha/google), sal e hash scrypt da senha (nunca a senha), data de criação,
  último acesso, número de acessos, situação (ativa/pendente/bloqueada);
- tabela `tentativas`: chave da tentativa de login (`email:<e-mail>|<origem>` — a origem é o IP quando o túnel é
  conhecido) por até 1 dia, para o limite de tentativas;
- cookie no navegador da pessoa: `til_conta` (e-mail + validade, assinado) por 30 dias, ou `til_acesso` (marca do dia)
  por 12 h.

**Finalidade:** só controlar o acesso. Não há e-mail marketing, venda ou compartilhamento. A telemetria (PostHog) é
desligada por padrão e não envia e-mail nem texto digitado (`docs/TELEMETRIA.md`).

**Como apagar:** o dono abre Bastidores › Sistema › 👥 Contas e apaga a conta (`accounts.delete`). Desde esta rodada,
apagar a conta apaga também as tentativas de login guardadas com aquele e-mail (`accounts.py:214`,
`test_apagar_conta_apaga_tentativas_do_email`). A pessoa pode pedir a exclusão ao dono pelo contato da vitrine; o cookie
some com "Sair da conta" ou limpando o navegador. Tentativas antigas somem sozinhas depois de 1 dia.

**Não guardamos** dados pessoais de visitantes anônimos da vitrine (nenhum formulário, nenhum cookie de acesso).

## 4. O que só o dono pode fazer
1. Tornar o app público no Streamlit: share.streamlit.io → o app → **Settings → Sharing → "This app is public"**
   (com `TIL_VITRINE=1` e `TIL_SENHA`/`TIL_CONTAS` nos Secrets — passos em `docs/PUBLICAR_SITE.md`, seção "Site público
   com vitrine").
2. Gerar e publicar o arquivo da vitrine (`python -m src.tools.vitrine_publica` + commit de `public/vitrine_publica.json`).
3. Ligar o RLS no Supabase (`tactical-intelligence-lab-cloud`): em `public.matches`, `public.events` e
   `public.tactical_diagnostics_log`, **Enable RLS** sem políticas (bloqueia `anon`/`authenticated`; o app só usa o
   Supabase para o login por JWKS).
4. Trocar as chaves do Gemini e da API-Football que vazaram num chat antigo (pendência antiga).
5. Escolher um `TIL_VITRINE_CONTATO` que não exponha um e-mail pessoal sem querer.

## 5. Riscos que continuam
- Cookie sem `HttpOnly` (acima): um script injetado leria o cookie. As páginas escapam todo dado externo, mas outras
  telas antigas usam `unsafe_allow_html` com dados das fontes — revisão completa ainda não feita.
- No Streamlit Cloud, contas com senha somem quando o app reinicia (o disco é temporário). Para o site, a senha única
  ou o login Google é mais estável.
- O limite de tentativas sem origem confiável (Tailscale Funnel, Streamlit Cloud sem `TIL_TUNEL`) é por sessão + freio
  geral de até 8 s: atrasa um robô, não o bloqueia de vez.
