# Publicar o site: o app funcionando sem o seu PC (grátis)

O site é **o próprio app**, com as mesmas telas e melhorias, rodando no Streamlit Community Cloud. O que muda é só
de onde vêm os dados.

| Peça | Onde fica | Custo |
|---|---|---|
| App (telas) | Streamlit Community Cloud, branch `site` | R$ 0 |
| Base do site + prontos (Scout, réguas, modelos da IA) | dataset **privado** do Hugging Face `garrinchaps/tactical-intelligence-db`, pasta `site/` | R$ 0 |
| Atualização diária (FotMob + ESPN: jogos de ontem, estatísticas, escalações) | GitHub Actions, todo dia às 06:23 (Brasília) | R$ 0 (repositório público) |
| Lances (StatsBomb, OpenPlay) | baixados das fontes públicas quando alguém abre o jogo | R$ 0 |

**Perfil:** por padrão o site é **privado (B)**, só seu e com senha, porque leva FotMob, ESPN e Transfermarkt (uso
pessoal). Um site aberto ao público (perfil A) leva só fontes de licença aberta. Veja `docs/LICENCAS.md`.

## Passo a passo (uma vez, ~20 minutos)

### 1. Atualizar o PC e medir (app FECHADO)
```powershell
git checkout main
git pull
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m src.tools.medir_site --montar
```
O último comando mostra o tamanho da base do site e a memória que o app vai usar. Se o veredito não for "cabe com
folga", use `-Anos 2` no passo 4.

### 2. Dois tokens do Hugging Face
Em https://huggingface.co/settings/tokens, crie:
- `til-escrita`, do tipo **Write**, para o PC e o GitHub enviarem a base;
- `til-leitura`, do tipo **Read**, para o site baixar a base.

Cada token aparece uma vez só. Não cole em chat, arquivo ou commit.

Se o dataset `garrinchaps/tactical-intelligence-db` ainda não existir: https://huggingface.co/new-dataset → nome
`tactical-intelligence-db` → **Private**.

### 3. Guardar o token de escrita no GitHub
https://github.com/garrinchaps/tactical-intelligence-lab/settings/secrets/actions → **New repository secret** →
nome `HF_TOKEN`, valor = o token `til-escrita`.

### 4. Primeira base do site (no PC, app fechado)
```powershell
.\scripts\publicar_site.ps1
```
Ele pede o token `til-escrita`. O token fica só na memória daquela janela. Para uma base menor, rode
`.\scripts\publicar_site.ps1 -Anos 2`.

### 5. Criar o branch `site` (no GitHub, 1 clique)
https://github.com/garrinchaps/tactical-intelligence-lab/actions/workflows/site-branch.yml → **Run workflow** →
deixe o campo vazio (vazio = versão mais nova da `main`) → **Run workflow**. Se o GitHub pedir aprovação do ambiente
`site`, aprove.

### 6. Publicar o app (no Streamlit)
1. Abra https://share.streamlit.io/deploy?repository=garrinchaps/tactical-intelligence-lab&branch=site&mainModule=app.py
   e entre com a conta do GitHub.
2. Em **Advanced settings**, escolha Python **3.13**.
3. Em **Secrets**, cole o bloco abaixo, trocando os valores:

```toml
TIL_SITE_REPO = "garrinchaps/tactical-intelligence-db"
HF_TOKEN = "<token til-leitura>"
TIL_MODO_PUBLICO = "1"
TIL_SENHA = "<uma senha só sua>"
```

4. Clique em **Deploy**. A primeira abertura baixa a base (de segundos a alguns minutos).
5. No app publicado, abra **Settings → Sharing**, escolha **Only specific people can view this app** e deixe só o seu
   e-mail.

### 7. Conferir
Abra o link, entre com a senha e vá em **Bastidores › Sistema**:
- **"🕒 Os dados estão em dia?"** mostra a data da base do site e se FotMob/ESPN estão em dia;
- **"📜 Fontes e licenças"** mostra o perfil "🔒 privado".

## No dia a dia: nada a fazer
- Todo dia às 06:23 o GitHub baixa a base CHEIA (3 anos de detalhes, só ele usa), busca os jogos novos na ESPN
  (resultados, estatísticas, escalações, números por jogador; às segundas também elencos/lesões e Transfermarkt),
  **refaz Rankings e o Scout (notas e potencial)** e reenvia. Se nada mudou e o Scout tem menos de 20 h, não envia.
- A FotMob fechou a API em 12/2026 (responde HTTP 401 a tudo) e não é contornada: jogos novos vêm sem xG/xGOT e sem a
  nota da FotMob. O que já foi baixado continua no site.
- O site confere a versão nova a cada 6 h e troca na próxima vez que o app reiniciar (ou no "Reboot app").
- **Telas novas do app** (depois de uma rodada de melhorias na `main`): rode de novo o passo 5 e dê "Reboot app".
- Para trocar a senha, edite os Secrets no Streamlit. O app reinicia sozinho.
- Para forçar a atualização na hora: GitHub → Actions → "Site - atualizar base (diario)" → **Run workflow**.

## Se o site cair ao abrir ("Error running app")
Rodada 28f: o plano grátis tem ~2,7 GB de memória para tudo. A base do site agora tem teto de **1.000 MB** aberta
(os detalhes dos jogos mais antigos saem até caber; os placares de todas as partidas ficam) e é baixada já
descompactada, sem cópia extra. No registro do Streamlit (Manage app → logs) aparecem linhas `[site] … memória … disco
livre` a cada passo: se cair, a última linha diz onde. Se ainda cair, republique com um teto menor:
`.\scripts\publicar_site.ps1 -MaxMB 700`.

## Site público (perfil A), opcional
Faça um **segundo** app no Streamlit com `TIL_SITE_PERFIL = "A"` nos Secrets e publique a base pública com
`.\scripts\publicar_site.ps1 -Perfil A -Repo <outro dataset>`. Ele mostra só os jogos de fontes abertas
(openfootball, seleções e Wyscout com crédito): placares e algumas estatísticas, **sem Scout e sem FotMob/ESPN**.
Um site configurado como A recusa instalar a base privada. O site público não tem atualização automática: para
atualizá-lo, republique do PC.

## Site público com vitrine (rodada 29), opcional
Um app só, duas partes: a **vitrine** abre sem login para qualquer pessoa; o resto continua atrás da senha/contas.

| Parte | Quem vê | O que mostra |
|---|---|---|
| Vitrine (Início, Academia, Cobertura, Demonstração) | qualquer pessoa, sem login | textos, metodologia, glossário, CONTAGENS da base por fonte/competição e resultados só de fontes abertas (openfootball, seleções, Wyscout com crédito) |
| Área autenticada (Assistente, Busca, Scout, Escalação, Comparar, jogos, Dados & Fontes, Bastidores) | só quem tem a senha ou conta | tudo, como hoje |

Quem abre sem login **nunca** baixa a base privada: a vitrine lê só `public/vitrine_publica.json`.

Passos (no PC, app fechado):
1. Gerar o arquivo público (só contagens e fontes abertas; nenhuma partida da ESPN/FotMob/Transfermarkt entra):
   ```powershell
   python -m src.tools.vitrine_publica
   ```
2. Conferir o arquivo (abra `public\vitrine_publica.json` e veja que só há números, nomes de competição e partidas de
   openfootball/intl/wyscout) e fazer o commit dele na `main`:
   ```powershell
   git add public/vitrine_publica.json
   git commit -m "Vitrine: contagens públicas"
   git push
   ```
3. Atualizar o branch `site`: GitHub → Actions → `site-branch.yml` → **Run workflow** (campo vazio).
4. No Streamlit (share.streamlit.io) → o app → **Settings → Secrets**, acrescentar uma linha e manter a trava:
   ```toml
   TIL_VITRINE = "1"
   TIL_SENHA = "<a sua senha>"          # ou TIL_CONTAS = "1" + TIL_CONVITE (contas individuais)
   # TIL_VITRINE_CONTATO = "texto de contato mostrado em 'Como pedir acesso'"  (opcional; não ponha e-mail pessoal sem querer)
   ```
5. **Settings → Sharing → "This app is public"** (só o dono pode mudar isso). Sem esse passo o Streamlit continua
   pedindo login da conta Streamlit antes de chegar à vitrine.
6. Conferir num navegador anônimo/celular: abre o Início da vitrine; `?v=scout` ou "Entrar" pedem a senha.

Desligar: apague `TIL_VITRINE` (ou ponha `0`) — tudo volta para trás da senha. Valor errado (ex.: `talvez`) também
deixa a vitrine DESLIGADA (falha fechada). Para atualizar as contagens, repita os passos 1–3.

## Limites honestos
- **Não é 24 h garantido.** O Streamlit hiberna o app depois de ~12 h sem visita. Quem abrir o link acorda o app (até
  alguns minutos na primeira vez). Não usamos "pings" para driblar isso.
- **Não é a base inteira.** O site leva o catálogo inteiro de partidas, mas estatísticas e escalações só dos meses
  mais recentes que cabem no teto (o Scout é montado pelo robô com 3 anos). Lances vêm das fontes públicas na hora. Jogos com lances só no seu PC (Wyscout local) não abrem no site. A
  base inteira (19 GB) não cabe em nenhum serviço grátis sem cartão.
- **Memória:** ~2,7 GB no plano grátis. Se o app cair por memória, republique com `-MaxMB 700`.
- **Contas com senha** (`TIL_CONTAS`) ficam num arquivo do servidor que o Streamlit apaga ao reiniciar. A senha única
  `TIL_SENHA` não tem esse problema.
- O envio ao Hugging Face foi testado contra um servidor que imita o protocolo, não contra o HF real. Se o primeiro
  envio falhar, a mensagem diz em que etapa, e nada fica pela metade (o manifest só muda no fim).
