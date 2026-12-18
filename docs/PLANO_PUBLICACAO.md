> **Documento histórico (rodada 28p, 18/12/2026).** O guia CANÔNICO de publicação é `docs/PUBLICAR_SITE.md`: o
> site roda no Streamlit Community Cloud (branch `site`), com a base num dataset privado do Hugging Face e atualização
> diária pelo GitHub Actions. Este plano (app no PC + túnel) fica só como registro das decisões de novembro.

# Plano de publicação 100% GRATUITO — Tactical Intelligence Lab no ar para a apresentação

19/11/2026 · Substitui o plano anterior (VPS paga). Meta: **custo zero** neste mês, link público para o professor na
próxima semana, **idêntico ao app** (o mesmo `app.py`, a mesma base inteira, sem perder dado nem funcionalidade).

---

## 0. Resumo de uma página

| tema | decisão | por quê |
|---|---|---|
| Onde roda | **no próprio PC do Matheus** (já tem a base inteira, 300 mil partidas) | é o único lugar grátis com disco e memória para a base completa |
| Como vira link público | **Cloudflare Quick Tunnel** (`cloudflared`) — sem conta, sem cartão, HTTPS automático | grátis, sem abrir porta no roteador, link `https://….trycloudflare.com` em ~10 s |
| Idêntico ao app? | **sim** — é o mesmo app, com os mesmos dados, só que acessível pela internet | nada a reescrever, nada a copiar |
| Quem entra | **senha de apresentação** pedida pelo script (fica só na memória da janela) | uso acadêmico com convidados = caminho de licença mais seguro (seção 6) |
| O que o visitante pode fazer | navegar, buscar, perguntar ao Assistente, abrir jogos, comparar, escalação, Scout, rankings | tudo de leitura e análise |
| O que o visitante NÃO pode | sincronizar fontes, treinar redes, recalcular rankings, refazer réguas | protege o PC e a base (aparece "🔒 desligada na versão de apresentação") |
| Atualização automática | **desligada só enquanto o link estiver no ar** (o script define `AUTO_SYNC=0` naquela janela) | o app fica leve para quem visita; o `.env` não é tocado |
| Reserva se algo falhar | vídeo de 3–5 min da demonstração gravado antes (Win + Alt + R, grátis no Windows) | internet ou PC podem falhar no dia; o vídeo não |
| Custo | **R$ 0,00** | nenhum serviço pago, nenhum cartão cadastrado |

**O que foi descartado e por quê (conferido hoje):**
- **Hugging Face Spaces**: desde 29/09/2026, contas grátis têm cota 0 de "CPU Basic" para apps Docker/Gradio — criar
  um Space para o nosso app pede plano pago (só páginas estáticas continuam grátis). Fonte: PR oficial
  huggingface/huggingface_hub#5037 (lançado na versão 2.1.0, 01/10/2026).
- **Streamlit Community Cloud**: grátis, mas com 1–2,7 GB de memória, dorme após ~12 h sem uso e só 1 app privado — a
  base inteira não cabe. Serve no futuro para uma "versão vitrine" reduzida (seção 7).
- **Oracle Cloud Always Free / Google Cloud**: exigem cartão de crédito no cadastro (risco de cobrança) — fora do
  "nem um centavo".
- **VPS (Hetzner etc.)**: paga.

---

## 1. Como funciona (desenho)

```
 Professor (celular/notebook)
        │  https://palavras-aleatorias.trycloudflare.com   ← link grátis, HTTPS
        ▼
 Cloudflare (rede deles, grátis)
        │  túnel criptografado que SAI do PC (não abre porta no roteador, não mexe no firewall)
        ▼
 PC do Matheus ── cloudflared ──► Streamlit (app.py, porta 8501) ──► database/tactical_lab.db (base inteira)
                                   │
                                   └─ porta de entrada (src/ui/gate.py): visitante → senha; PC (localhost) → direto
```

- O Matheus continua usando `http://localhost:8501` normalmente, **sem senha e com todos os botões**.
- Qualquer acesso que chega pelo túnel é "visitante" (o app reconhece os cabeçalhos da Cloudflare, mesmo que o
  endereço pareça local).
- O link existe **só enquanto a janela do script estiver aberta**; fechou, acabou. O endereço muda a cada vez.

---

## 2. Passo a passo — preparação (fazer 2–3 dias antes)

**Passo 1 — instalar o túnel grátis (uma vez só).**
```bash
winget install --id Cloudflare.cloudflared
```
Feche e abra o terminal depois (para o Windows achar o programa).

**Passo 2 — atualizar o código.**
```bash
git pull
```

**Passo 3 — deixar a base pronta e rápida (com o app FECHADO).**
```bash
python -m src.tools.criar_indices
```
```bash
python -m src.scout.evaluation
```
(Os rankings agora calculam em segundos; antes travavam na classificação de função.)

**Passo 4 — conferência automática.**
```bash
python -m src.tools.apresentacao
```
Mostra ✅/⚠️/❌ para: banco, índices, rankings, índice de busca, fotografia do Scout, régua dos confrontos, cloudflared,
porta livre, espaço em disco e versão do código. Resolva os ❌ (os ⚠️ funcionam, só ficam mais lentos).

**Passo 4.5 — Scout completo (Série B/C e sul-americanas).**
```bash
python -m src.scout.snapshot
```

**Passo 5 — ensaio geral (recomendado).**
```bash
.\scripts\apresentar.ps1
```
Digite uma senha de teste, abra o link no **celular com 4G** (fora do Wi-Fi de casa — é o teste real), entre com a
senha e percorra o roteiro da seção 4. Isso também "aquece" os caches em disco: no dia, as telas já abrem rápido.
Aperte Enter na janela do script para desligar.

Se o Windows recusar o script ("execução de scripts desabilitada"), rode uma vez só nesta janela:
```bash
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

**Passo 6 — gravar o vídeo de reserva.** Com o app aberto, `Win + Alt + R` (Xbox Game Bar, já vem no Windows) grava a
tela; `Win + Alt + R` de novo para parar. O vídeo vai para `Vídeos\Capturas`. 3–5 minutos seguindo o roteiro.

---

## 3. Passo a passo — no dia da apresentação

1. PC na tomada, de preferência **no cabo de rede**; feche downloads/jogos.
2. Configurações do Windows › Energia: **"Suspender: Nunca"** enquanto apresenta (PC dormindo derruba o link).
3. Feche o app se estiver aberto (o script avisa se a porta estiver ocupada).
4. Rode:
   ```bash
   .\scripts\apresentar.ps1
   ```
5. Digite a senha dos visitantes (não aparece na tela).
6. O script mostra o **LINK PÚBLICO** e já copia: cole no WhatsApp/e-mail do professor junto com a senha.
7. Deixe a janela aberta durante toda a apresentação. Ao terminar, **Enter** → desliga link e app.

Se precisar de outra porta: `.\scripts\apresentar.ps1 -Porta 8502`. Se quiser manter a atualização automática ligada
(não recomendado durante a apresentação): `-ComAtualizacao`.

---

## 4. Roteiro sugerido para mostrar ao professor (10–15 min)

1. **Busca** → um time brasileiro → página do clube (estilo, formações com padrões, histórico).
2. **Jogo com lances** (final da Copa 2022) → linha do tempo, xT, redes de passe, mapa de perigo da rede neural.
3. **Assistente** → "quem mais criou perigo?" / "como anular o principal criador?" (respostas com números conferidos,
   nada inventado; lacuna aparece como lacuna).
4. **Escalação** → Próximo jogo: provável dos dois times, confrontos FORÇAR/PROTEGER/EVITAR, índice fuzzy.
5. **Rankings** → avaliações separadas (desempenho, temporada, regularidade, contra fortes, revelação) e a ficha
   explicável de um jogador.
6. **Bastidores › A matéria aplicada** → fuzzy (Mamdani × Sugeno), redes neurais (forward pass, gradiente, curva),
   algoritmo genético (torneio, mutação, convergência) — cada questão com "Onde está no app".

---

## 5. Segurança e cuidados

- A senha **nunca** vai para o `.env`, arquivo, log ou tela: o script a guarda só na memória da janela e apaga ao sair.
  A comparação é por hash com `hmac.compare_digest`; 5 erros seguidos deixam cada nova tentativa mais lenta.
- O `.env` **não é aberto nem alterado**; o script só define variáveis daquela janela (`TIL_SENHA`, `AUTO_SYNC=0`), que
  o app respeita porque o `.env` não sobrescreve o que já está definido.
- Visitante não dispara ações pesadas nem gravações de manutenção (sincronizar, treinar, recalcular, refazer réguas,
  zerar medições, gravar catálogo).
- O túnel **sai** do PC: nenhuma porta é aberta no roteador e o firewall não precisa de exceção.
- Recarregar a página (F5) abre uma sessão nova do Streamlit → a senha é pedida de novo (normal). Navegar pelo app não
  pede de novo.
- Limites do túnel grátis (documentação da Cloudflare): até 200 pedidos simultâneos, sem garantia de disponibilidade,
  feito para testes/demonstrações — de sobra para uma turma, não para "produção".
- Desligue o link quando não estiver apresentando (o PC fica exposto só enquanto a janela está aberta, e só com senha).

---

## 6. Licenças — por que "convidados com senha" é o caminho certo agora

| fonte | situação |
|---|---|
| StatsBomb Open Data, Wyscout aberto, OpenPlay, openfootball, football-data.co.uk, Wikidata | abertos com crédito — já creditados |
| **FotMob** (JSON público) | "uso pessoal e não comercial" — mostrar a um professor numa apresentação acadêmica, com senha, é uso pessoal/acadêmico; publicar aberto para qualquer um, não |
| **ESPN** (feed público) | termos restritivos para reutilização pública — mesma lógica |
| Transfermarkt (dcaribou) | base derivada pública; valores são do Transfermarkt — citar a fonte |

Por isso o link tem senha e só vive durante a apresentação. Abrir para o público geral exigiria mostrar só métricas
derivadas (notas, rankings, análises) ou contratar dados — decisão para depois.

---

## 6.5 Velocidade no celular (rodada 19)

- **Modo congelado** (o script liga `TIL_CONGELADO=1`): dados parados, nenhuma busca na internet durante a
  apresentação e o cache vai para o DISCO sem expirar — tudo que for aberto no ENSAIO abre na hora no dia, mesmo depois
  de fechar e abrir o app (desde que nenhuma sincronização rode entre o ensaio e a apresentação).
- **Pré-aquecimento ao ligar**: catálogo, Scout, Rankings, índice de jogadores e os últimos 8 jogos / 6 times abertos
  são calculados em segundo plano, com uma tela de carregamento (campinho animado + passos). Resultado em
  `data/warmup_status.json` e em Bastidores › ⏱️ Velocidade.
- **Cobertura de carregamento** em qualquer troca de tela (só aparece se passar de 0,35 s).
- **Compressão da conexão** ligada (menos dados no 4G) e o visitante fica lembrado por 12 h no aparelho (a tela do
  celular apagar não pede a senha de novo).
- **Limite honesto:** análise NUNCA aberta antes (um time novo, um jogo novo) ainda leva o tempo do cálculo no PC
  (segundos). Por isso o ensaio importa: abra no PC, antes, exatamente o que vai mostrar.

## 6.55 Link FIXO e contas (rodada 21)

**Link que não muda (grátis, sem cartão):**
- **Tailscale Funnel** (recomendado): instale (`winget install --id Tailscale.Tailscale`), entre com uma conta grátis
  (Google/Microsoft/GitHub), no painel da Tailscale ligue **HTTPS** e **Funnel** (Access controls → Funnel) e pronto:
  o link é `https://NOME-DO-PC.xxxx.ts.net` — sempre o mesmo. Plano pessoal grátis, uso não comercial, com limite de
  banda (de sobra para professor e amigos).
- **ngrok** (alternativa): `winget install --id Ngrok.Ngrok`, crie conta grátis em ngrok.com e rode uma vez
  `ngrok config add-authtoken SEU_TOKEN` (o token fica na configuração do ngrok, não no projeto). A conta grátis tem um
  domínio fixo `algo.ngrok-free.app`; quem abre vê uma página de aviso do ngrok na primeira vez ("Visit Site").
- O script escolhe sozinho: Tailscale → ngrok → Cloudflare (esta muda o link a cada vez).

**Contas (cada um com a sua):** o script pede um **código de convite** (só na memória da janela). Quem abre o link cria
a própria conta (nome, e-mail, senha de 8+ caracteres) usando esse código — ou entra com o **Google**, se configurado.
A senha é guardada só como hash scrypt em `data/contas.db` (fora do Git); "lembrar neste aparelho" por 30 dias com
cookie assinado. Em **Bastidores › 👥 Contas** você vê nome, e-mail, como entra, quando criou, último acesso e quantos
acessos — e pode bloquear ou apagar. No PC você é o dono; pelo link, entre com o e-mail passado em `-Dono`.

**Entrar com Google (opcional, grátis):**
1. `pip install Authlib`
2. Google Cloud Console → APIs e serviços → Credenciais → Criar "ID do cliente OAuth" (aplicativo da Web). Em
   "URIs de redirecionamento autorizados" coloque `https://SEU-LINK-FIXO/oauth2callback`. Tela de consentimento em modo
   "Teste" com os e-mails convidados (ou publicada).
3. `python -m src.tools.configurar_login` — pede o link fixo, o ID e o segredo (sem mostrar na tela) e grava
   `.streamlit/secrets.toml` (fora do Git).

## 6.6 "E sem o meu PC ligado, 24 h, de graça?"

Resposta honesta: **com a base inteira (11,4 GB) e tudo funcionando igual, não existe opção grátis sem cartão hoje.**
O que existe:

| opção | custo | como fica | o que você perde |
|---|---|---|---|
| **A. Versão vitrine no Streamlit Community Cloud** (recomendada para depois da apresentação) | R$ 0, sem cartão | link fixo 24 h; o PC publica uma "fotografia" reduzida da base (competições escolhidas, < 1 GB) quando você quiser | base menor; dorme após ~12 h sem visita (acorda em ~30–60 s); treino e edição continuam só no PC |
| B. Notebook velho / mini PC em casa como servidor | só a luz (~R$ 5–15/mês) | idêntico ao app, 24 h | exige uma máquina dedicada ligada |
| C. Oracle Cloud "Always Free" (4 núcleos, 24 GB, 200 GB) | R$ 0 se ficar no plano grátis | idêntico, 24 h | **pede cartão no cadastro** (risco de cobrança por engano) |

Você **continua editando, treinando a IA e atualizando tudo no PC** em qualquer opção: o PC é o "laboratório"; o link
público só mostra. Na opção A, depois de treinar/atualizar, um comando no PC publica a fotografia nova.

## 6.7 Rodada 22 — pesquisa completa: "a base pública, link fixo, 24 h, atualizada, com contas"

**Pergunta:** dá para pôr a base num lugar público, com link fixo, sempre atualizada, rápida, com contas, rodando sem o
meu PC — e eu continuar editando tudo? **Sim, com uma divisão da base em partes.** Ninguém dá de graça um servidor com
11 GB em disco + 3–4 GB de memória ligado 24 h; mas cada PARTE cabe num serviço grátis diferente:

| parte | o que é | onde fica (grátis) | tamanho |
|---|---|---|---|
| 1. **App** (o código) | este repositório | **Streamlit Community Cloud** (até ~2,7 GB de memória, 50 GB de disco, dorme após 12 h sem visita e acorda em ~1 min) | — |
| 2. **Base núcleo** | todas as partidas + estatísticas/escalações/jogadores dos últimos 3 anos + elencos + Scout, SEM lances | **Hugging Face Datasets, repositório PRIVADO** (cabe fácil; baixado pelo app na 1ª abertura) | ~1–2 GB (estimativa; `--tamanho` mostra o seu) |
| 3. **Lances** (StatsBomb, OpenPlay) | eventos com coordenadas | **as próprias fontes públicas** (GitHub do StatsBomb, release do OpenPlay) — o app já baixa quando abrem o jogo | 0 no servidor |
| 4. **Histórico antigo** (opcional) | estatísticas de antes de 3 anos | arquivos parquet no mesmo repositório do Hugging Face, lidos pelo DuckDB sob demanda (só quando alguém pedir temporadas antigas) | o resto |
| 5. **Atualização diária** | resultados e estatísticas novos | **GitHub Actions** (agenda grátis): baixa o núcleo, roda a atualização rápida, envia de volta | — |
| 6. **Contas** | quem entra | **Entrar com Google** (`st.login`, configurado nos *Secrets* do Streamlit) — a lista de contas com senha do PC (`data/contas.db`) NÃO sobrevive a reinícios na nuvem | — |

**Você continua editando tudo:** o código vive no GitHub — cada `git push` republica o app sozinho; os dados vivem no PC e
no Hugging Face — `python -m src.tools.publicar_nucleo` gera a base nova e um comando a envia. Treinar a IA continua no
PC (na nuvem o disco é apagado quando o app reinicia).

**Pagamento ÚNICO (sem mensalidade), se quiser a base INTEIRA e tudo igual ao PC:** um **mini PC usado** (Intel N100 ou
similar, 8–16 GB de RAM, SSD de 256 GB+) ligado em casa 24 h com o **Tailscale Funnel** (link fixo grátis) — custo só
da compra e da luz (~R$ 5–10/mês). É a única forma de ter 100% (lances, treino, atualização automática) sem depender do
seu PC e sem pagar mês a mês. Um Raspberry Pi 5 de 8 GB também roda, porém mais lento com a base grande.

**Licenças (importante):** FotMob e ESPN são fontes para uso pessoal/não comercial. Publicar a base como dataset PÚBLICO
pode violar os termos — por isso o repositório do Hugging Face deve ser **privado** (o app usa um token nos *Secrets*) e o
link do app fica com login (convidados). StatsBomb Open Data e openfootball permitem redistribuição com crédito.

### Passo a passo da versão 24 h (quando decidir)

1. No PC, com o app fechado:

```bash
python -m src.tools.publicar_nucleo --tamanho
```

```bash
python -m src.tools.publicar_nucleo --anos 3
```

2. Criar conta grátis no Hugging Face → *New dataset* → **Private** → enviar `data/publicacao/nucleo.db` (pela página, em
   "Add file › Upload", ou pelo comando `huggingface-cli upload` depois de `pip install huggingface_hub`).
3. Criar um token de LEITURA no Hugging Face (Settings › Access Tokens).
4. Em share.streamlit.io → *New app* → este repositório, branch `claude/gifted-knuth-q93cbz`, arquivo `app.py`.
   Em *Secrets*: `TIL_NUCLEO_URL = "https://huggingface.co/datasets/SEU_USUARIO/SEU_DATASET/resolve/main/nucleo.db"`,
   `HF_TOKEN = "..."` (o token de leitura), `TIL_MODO_PUBLICO = "1"` e, para contas, a seção `[auth]` do Google
   (a mesma que `python -m src.tools.configurar_login` gera, trocando o endereço pelo do Streamlit).
5. Na 1ª abertura o app baixa o núcleo sozinho (`src/tools/baixar_nucleo.py`) e mostra uma barra de progresso.
6. Atualização: rode os passos 1–2 de novo quando quiser (ou automatize com GitHub Actions — exige guardar o token do
   Hugging Face nos *Secrets* do GitHub; desenho pronto para quando decidir).

Fontes da pesquisa: limites do Streamlit Community Cloud (docs.streamlit.io/knowledge-base/deploy/resource-limits),
armazenamento do Hugging Face (huggingface.co/docs/hub/storage-limits), leitura remota parcial do DuckDB
(duckdb.org/docs/current/core_extensions/httpfs/https), limites de Releases do GitHub (2 GiB por arquivo,
docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

## 7. Depois deste mês (opcional, ainda grátis quando possível)

1. **Link fixo grátis com Tailscale Funnel** (conta grátis do plano Personal, uso não comercial): o endereço
   `https://<nome-do-pc>.<rede>.ts.net` não muda entre execuções. Exige instalar o Tailscale e liberar o "Funnel" na
   política da conta — conferir na documentação deles antes; a porta de entrada do app já trata esse acesso como visitante.
2. **Versão vitrine 24 h no Streamlit Community Cloud** (grátis): um "pacote de demonstração" com poucas competições
   (ex.: Copa 2022 com lances + Brasileirão atual com estatísticas), banco reduzido (< 1 GB) baixado na inicialização,
   `TIL_MODO_PUBLICO=1` (todos são visitantes, atualização desligada) e `TIL_SENHA` nos "Secrets" do Streamlit. Não é
   idêntico (base menor) e dorme sem uso — por isso não é o plano da apresentação.
3. **Servidor 24 h idêntico** (pago, só se um dia fizer sentido): o desenho da versão anterior deste documento — VPS com
   SQLite WAL + Litestream, worker como serviço, Caddy/Cloudflare — continua válido como referência.

---

## 8. O que já está pronto no código (rodada 18)

| peça | arquivo |
|---|---|
| Porta de entrada (senha para visitante, PC entra direto, cabeçalhos de túnel = visitante) | `src/ui/gate.py`, chamada em `app.py` |
| Botões pesados bloqueados para visitante | `neural.py`, `catalog.py`, `rankings.py` (`visitor_blocked`) |
| Modo público (todos visitantes, sem atualização automática) | `TIL_MODO_PUBLICO=1` (`gate.public_mode`, `autosync.enabled`) |
| Conferência antes de apresentar | `python -m src.tools.apresentacao` |
| Liga app + túnel, mostra e copia o link, desliga com Enter | `scripts/apresentar.ps1` |
| Rankings sem travar na base grande | `src/scout/evaluation.py` (`_strict_pct` + `_classify`) |
