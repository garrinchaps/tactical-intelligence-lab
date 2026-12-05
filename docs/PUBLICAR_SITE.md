# Publicar o site (piloto privado, grátis, base atualizada todo dia)

> **RASCUNHO — proposta SITE-PUBLISH-001(b), aguardando a aprovação do ChatGPT (PR #26) e a autorização do dono.**
> Piloto privado, **sem garantia de disponibilidade** (o app hiberna; veja Limites).
> Perfil deste guia: **B — privado, só o dono** (uso pessoal, como hoje no PC). Login ou senha NÃO tornam
> redistribuível FotMob/ESPN/Transfermarkt; um perfil público (A) só com fontes de licença aberta e filtro por
> linha — trabalho separado, ainda não feito.

Rodada 27x. O site é **o próprio app** (mesmas telas, mesmas cores, mesmas melhorias), rodando no Streamlit Community
Cloud. Nada foi reescrito: o que muda é só de onde vêm os dados.

## Como funciona

| Peça | Onde fica | Custo |
|---|---|---|
| App (telas) | Streamlit Community Cloud, publicando o branch `site` | R$ 0 |
| Base do site (`nucleo.db.gz`) e prontos (`artefatos.tar.gz`: Scout, réguas, modelos da IA, lake) | dataset **privado** do Hugging Face `garrinchaps/tactical-intelligence-db`, pasta `site/` | R$ 0 |
| Atualização diária (FotMob + ESPN: jogos de ontem, estatísticas, escalações, notas) | GitHub Actions, `Site - atualizar base (diário)`, 06:23 em Brasília | R$ 0 (repositório público) |
| Base nova completa e notas do Scout | só do PC (`publicar_site.ps1`) | R$ 0 |
| Lances (StatsBomb, OpenPlay) | baixados das fontes públicas quando alguém abre o jogo | R$ 0 |

- O branch `site` **só muda quando o dono manda**: workflow `Site - publicar um commit aprovado no branch site`
  (Actions → Run workflow → SHA completo, já aprovado pelos dois revisores). O ambiente `site` pede a aprovação do
  dono antes de rodar. Cada publicação é um commit novo por cima do anterior (sem forçar); voltar atrás = publicar o
  SHA antigo de novo. A diferença para o branch de trabalho é só a configuração da nuvem (sem `address = 127.0.0.1`,
  com o Authlib).
- O app no site confere o `manifest.json` a cada 6 h e **prepara** a versão nova: baixa, confere o sha256 de cada
  arquivo, guarda a base num arquivo próprio da versão e os arquivos de apoio numa pasta de preparação. A troca só
  acontece **no próximo início do app** (depois de hibernar ou reiniciar), nunca com o app aberto. Qualquer falha antes
  da troca mantém a versão anterior; falha no meio da troca é refeita no início seguinte.
- O manifest guarda duas datas: `atualizado_em_base` (todo dia) e `atualizado_em_scout` (só quando o PC republica).
- Só entram no pacote os arquivos da lista explícita `ARTIFACTS` (`src/tools/site_pacote.py`), cada um com origem, uso
  e perfil permitido. Nenhum está liberado para um perfil público.
- **O dataset e o app têm de continuar PRIVADOS (só o dono).** FotMob e ESPN são de uso pessoal e não comercial; não
  convide outras pessoas para este perfil.

## Passo a passo (uma vez, ~10 minutos)

### 0. Medir antes (no PC, app fechado, ~5 min)
`python -m src.tools.medir_site --montar` mostra o tamanho real do núcleo e o pico de memória ao abrir o catálogo e o
Scout. Se o veredito não for "cabe com folga", rode de novo com `--anos 2` (ou 1). Cole o resumo no PR #26.
O próprio relatório lista o que ele **não** mede (partida, Assistente, várias sessões, abertura a frio no servidor).

### 1. Token do Hugging Face
1. https://huggingface.co/settings/tokens → **New token** → tipo **Write** → nome `til-site`.
2. Copie o token (ele aparece uma vez só). **Não cole em chat, arquivo ou commit.**

### 2. Guardar o token no GitHub
https://github.com/garrinchaps/tactical-intelligence-lab/settings/secrets/actions → **New repository secret** →
nome `HF_TOKEN`, valor = o token. Sem esse secret os workflows só avisam e não fazem nada.

### 3. Primeira base do site (no PC)
Antes, um teste com um dataset **descartável** e arquivo pequeno (token de escrita só naquele dataset) — nenhum byte da
base real até isso passar. Depois, com o app fechado, rode `.\scripts\publicar_site.ps1` e cole o token quando ele
pedir. O token fica só na memória daquela janela.

### 4. Publicar o app (um clique)
1. Abra: https://share.streamlit.io/deploy?repository=garrinchaps/tactical-intelligence-lab&branch=site&mainModule=app.py
   (entre com a conta do GitHub).
2. **Advanced settings** → Python **3.13**.
3. Em **Secrets**, cole o bloco abaixo, trocando os valores (crie um token **Read** separado no HF só para o site):

```toml
TIL_SITE_REPO = "garrinchaps/tactical-intelligence-db"
HF_TOKEN = "<token de LEITURA do HF>"
TIL_MODO_PUBLICO = "1"
TIL_SENHA = "<uma senha só sua>"
```

4. **Deploy**. A primeira abertura baixa a base (alguns segundos a 1 minuto). Depois disso, abre direto.
5. No app publicado: **Settings → Sharing → "Only specific people can view this app"** e deixe só o seu e-mail
   (o Streamlit permite 1 app privado por conta). A senha `TIL_SENHA` vira uma segunda trava.

### 6. (Só com o perfil público, depois) contas com Google
No PC, rode `python -m src.tools.configurar_login` com o endereço do site (`https://<nome>.streamlit.app`). Copie a
seção `[auth]` que ele gera para os Secrets do Streamlit e acrescente:

```toml
TIL_CONTAS = "1"
TIL_DONO_EMAIL = "<seu e-mail do Google>"
TIL_CONVITE = "<código de convite para criar conta com senha>"
```

## No dia a dia
- **Nada a fazer.** Todo dia, às 06:23, o GitHub baixa a base do site, busca os jogos que faltam (até 30 dias para trás),
  baixa os detalhes e reenvia. Se nenhuma tabela publicada mudou (impressão digital do conteúdo — correção de placar
  também conta), não envia. As notas do Scout NÃO são refeitas na nuvem.
- Para o Scout, as réguas e os modelos da IA ficarem iguais aos do PC, rode `.\scripts\publicar_site.ps1` quando quiser
  (por exemplo, depois do `atualizar_tudo.ps1`).
- Para trocar a senha, edite os Secrets no Streamlit (o app reinicia sozinho).

## Limites honestos
- **Relação com `docs/PLANO_PUBLICACAO.md` §6.6/§7:** aquele plano diz que a base INTEIRA não cabe de graça — continua
  verdade. Aqui vai só o núcleo (sem lances; estatísticas dos últimos N anos). O tamanho real do núcleo e a memória do
  app com o Scout real ainda **não foram medidos no PC**; se passar de ~1 GB aberto ou o app cair por memória, reduza
  `-Anos` até caber (a §7 recomenda < 1 GB).
- **Contrato do download (único):** `.gz` com sha256 dos bytes recebidos e do banco aberto, descompactado por streaming
  para um arquivo temporário, conferência rápida do SQLite (cabeçalho, partidas, versão de esquema, tamanho) e só então
  troca atômica. Conferência integral (`PRAGMA quick_check`) só na publicação. Versão mais antiga nunca é instalada
  sozinha. O caminho antigo (`TIL_NUCLEO_URL`) segue o mesmo contrato.
- **Memória:** o plano grátis do Streamlit tem ~2,7 GB. Por isso a base do site leva estatísticas e escalações só dos
  últimos 3 anos (todas as partidas continuam no catálogo). Se o app cair por memória, publique com `-Anos 2`.
- **Lances:** os jogos StatsBomb vêm do GitHub público na hora. Jogos OpenPlay dependem do release público estar no
  ar. Jogos só com lances no PC (Wyscout local) não abrem no site.
- **Contas com senha** ficam num arquivo do servidor: o Streamlit apaga esse arquivo quando reinicia o app. Com
  Google não há senha guardada, mas a lista de contas aprovadas também recomeça.
- **Atualização diária** = FotMob + ESPN (o que a nuvem consegue baixar sozinha). Transfermarkt, OpenPlay e as bases
  históricas continuam vindo do PC (`publicar_site.ps1`).
- **Não é 24 h:** o Streamlit Community Cloud hiberna o app depois de ~12 h sem tráfego; quem abrir o link acorda o
  app (alguns minutos na primeira vez). Não há garantia de disponibilidade e não usamos "pings" para driblar isso.
- O envio por Hugging Face foi testado contra um servidor de testes que imita o protocolo, não contra o HF real. Se o
  primeiro envio falhar, a mensagem diz em que etapa. Nada fica pela metade, porque o manifest só muda no fim.
