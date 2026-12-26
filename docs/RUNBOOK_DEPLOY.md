# Runbook de publicação do site (TIL-OPS-119)

Rodada 28v. Vale para o site no Streamlit Community Cloud (branch `site`) com a base num dataset privado do Hugging
Face. Guia do primeiro uso (tokens, segredos, share.streamlit.io): `docs/PUBLICAR_SITE.md`. Este arquivo é o
checklist de TODA publicação. **Publicação só está concluída quando o item 3.4 passar com o SHA certo.**

Ferramentas e workflows citados (nomes conferidos no repositório):

| O quê | Onde |
|---|---|
| Publicar o código no site | `.github/workflows/site-branch.yml` (manual; campo `sha` vazio = ponta da `main`) — grava `SITE_VERSION` na branch `site` |
| Atualização diária da base | `.github/workflows/site-atualizar.yml` (06:23 BRT + manual, opção `semanal`) → `python -m src.tools.site_atualizar`; estados `PUBLISHED` / `NO_NEW_DATA` / `SKIPPED_MISSING_TOKEN` / `FAILED` no resumo e em `site_estado.json` |
| Medir o site com a base real | `.github/workflows/site-diagnostico.yml` (manual: `telas`, `app_ref`, `passos=sim`, `sondagem`) |
| Monitor / manter acordado | `.github/workflows/site-acordado.yml` a cada 6 h → `scripts/manter_site_acordado.py` (estado por rota + SHA publicado) |
| Montar e enviar o pacote | `scripts/publicar_site.ps1` (`-Conferir`, `-SoEnviar`, `-MaxMB`) · `src/tools/site_pacote.py` · `src/tools/publicar_nucleo.py` · `src/tools/hf_http.py` |
| Medir antes de publicar | `python -m src.tools.medir_site --montar` · `python -m src.tools.medir_imports` |
| Download e troca da base no servidor | `src/tools/baixar_nucleo.py` (`ensure_site`, `first_run_gate`, troca ao vivo `live_promote`) |

## 1. Antes de publicar

1. **Testes verdes no SHA**: `python -m pytest -q` no PC e os checks do GitHub no commit
   (`full-regression.yml`, `scout-checks.yml`). Nunca publicar com teste falhando.
2. **SHA escolhido**: o commit está na `main` (o `site-branch.yml` recusa SHA fora da `main` e do ramo de trabalho).
   Anote os 40 caracteres.
3. **As 4 conferências** do CLAUDE.md vazias (`.env`, prefixo de chave, `data/lake`, `*.db`).
4. **Segredos presentes por NOME** (nunca abrir o valor):
   - GitHub → Settings → Secrets: `HF_TOKEN` (o `site_atualizar` sai com `SKIPPED_MISSING_TOKEN`, código 3, se faltar).
   - GitHub → Variables (opcionais): `TIL_SITE_REPO`, `TIL_SITE_URL`.
   - Streamlit → Secrets do app: `TIL_SITE_REPO` (ou `TIL_SITE=1`), `HF_TOKEN`, e `TIL_SENHA` **ou** `TIL_CONTAS`
     (perfil B: sem trava o site não abre — tela "Site privado sem trava", estado `erro_config` no monitor).
5. **Mudou o esquema do banco?** (`user_version` em `src/data_hub/db.py`). Se sim, a base do dataset precisa ser
   republicada ANTES (ou junto) — o código novo com base velha roda a migração no servidor; código velho com base nova
   pode não abrir. Anote a combinação código × base que estava no ar (para o rollback).
6. **Peso**: dependências novas no `requirements.txt` passam pelo filtro da nuvem (`scripts/site_config_nuvem.py`,
   `CLOUD_DROP`). Se mexeu em import pesado, rode `python -m src.tools.medir_imports` (meta: telas < 2 s só de import).

## 2. Publicar

1. GitHub → Actions → **Site - publicar um commit aprovado no branch site** (`site-branch.yml`) → Run workflow → `sha` vazio (ponta da `main`) ou o SHA.
   O resumo do job diz "Publicando <SHA> no branch site".
2. O Streamlit Cloud reinicia sozinho ao ver o commit novo na branch `site` (1–3 min). Se não reiniciar:
   share.streamlit.io → app → ⋮ → Reboot.
3. Base nova (quando houver): `scripts/publicar_site.ps1 -Conferir` (confere token/dataset) e depois o envio; ou
   deixar o `site-atualizar.yml` do dia publicar. O servidor só troca de base no próximo início, ou ao vivo depois de
   15 min sem uso (`live_promote`).

## 3. Depois de publicar (o que conta como "concluído")

1. **SHA publicado** = SHA escolhido: rode o `site-acordado.yml` à mão — o resumo mostra
   "SHA publicado (SITE_VERSION da branch `site`)" e avisa se o site não está na ponta da `main`.
2. **Estado do endereço** no mesmo resumo, por rota (`/`, `/buscar`, `/assistente`, `/comparar`, `/escalacao`,
   `/scout`): hora UTC, código HTTP, duração, estado.
   - `ok` / `senha_til` → no ar. `base_em_preparo` → normal por 1–3 min no primeiro início; rode de novo.
   - `login_streamlit` (HTTP 303 → `/-/login`) → o app está **privado nas configurações do Streamlit** — o robô não
     consegue ver nada além disso. É configuração do dono (share.streamlit.io → app → Settings → Sharing), não defeito.
   - `dormindo` → o robô aperta "acordar"; `erro_app` / `erro_http` / `sem_resposta` / `base_indisponivel` → item 4.
3. **Memória e tempos com a base real**: `site-diagnostico.yml` com `telas` = Buscar, Assistente, Comparar, Escalação,
   Scout e `passos=sim`. Referência medida na rodada 28l/28s: pico ~2,1 GB (limite do plano grátis ~2,7 GB), abertura do
   zero ~34 s, telas 1,5–4 s. Pico acima de ~2,5 GB = risco de queda.
4. **Fumaça manual com senha** (só o dono): entrar, abrir Buscar (uma busca), Assistente (uma pergunta num jogo),
   Scout e Escalação; o cabeçalho mostra "versão do site: main · <7 caracteres>" — tem de ser o SHA do item 3.1.
5. **Base**: Bastidores › Sistema › "🕒 Os dados estão em dia?" (datas da base e do Scout). O registro do servidor
   (share.streamlit.io → Manage app → logs) mostra as linhas `[site] … memória … disco livre` de cada passo e
   `base pronta (…)`.
6. Registrar o resultado (SHA, estado, pico de memória) na Mesa / Issue #33.

## 4. Quando o site cai

1. Monitor: qual estado, em quais rotas, desde quando (histórico do `site-acordado.yml`). Indisponibilidade confirmada
   ≠ causa diagnosticada: a causa só vem do registro do servidor.
2. Registro do servidor (Manage app → logs): último `[site] …` antes da queda (memória/disco daquele passo);
   `falha no preparo da base [incidente XXXXXXXX]` — o mesmo código que a tela mostra ao visitante.
3. Memória: `site-diagnostico.yml` com `passos=sim` reproduz o início e mostra o passo que estoura.
4. Base: `site-atualizar.yml` da noite terminou `FAILED`? (o resumo diz a etapa). O pacote no dataset tem `manifest.json`
   com sha256 de cada arquivo; o servidor confere o sha256 ao baixar e recusa arquivo diferente.

## 5. Rollback

- **Fotografia do Scout:** quando a versão dela muda (`SNAP_PATH`), a `main` e o site mudam juntos. O robô diário só envia a versão da `main`; site com código
  antigo fica sem Scout. Ao voltar o código do site, volte também o pacote de dados. Caso atual: v33 → v34.
- **Código**: rode `site-branch.yml` com o SHA completo da última versão boa (o anterior aparece no `SITE_VERSION` dos
  commits antigos da branch `site` e no resumo dos runs anteriores). É um commit novo por cima — nada é forçado.
- **Base (pacote de dados)**: não há rollback automático. Caminhos: (a) no Hugging Face, o dataset tem histórico de
  commits — reverter o commit do envio ruim na página do dataset (Files → History); (b) remontar e reenviar o pacote
  bom pelo PC (`publicar_site.ps1`). Depois, Reboot do app para baixar de novo.
- **Esquema**: código antigo + base nova só é seguro se o `user_version` não mudou entre eles; se mudou, volte os dois
  juntos (item 1.5).

## Não automatizado / decisão do dono

- O monitor não entra com senha; com o app privado no Streamlit ele só vê o login do Streamlit.
- Alerta além do e-mail de falha do GitHub Actions (ex.: Telegram, Sentry) não existe — ver proposta TIL-OPS-114 em
  `docs/r28v/operacao.md`.
- Tornar o app público no Streamlit ou mantê-lo privado.
