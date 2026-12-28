# Ao chegar em casa: o passo a passo completo

Este guia deixa o PC limpo, a base atualizada, o app rápido e a atualização automática ligada. A parte C, opcional,
coloca o app no ar sem o seu PC. A parte A é quase toda feita por **um script só**.

Tempo: 15 min de mãos no teclado. Na primeira vez, o script trabalha sozinho por 1 a 4 h (baixa o que falta). Deixe
o PC ligado e na tomada.

---

## Versão curta (rodada 28p, 18/12/2026)

Se o seu PC ainda está no ramo antigo (`claude/gifted-knuth-q93cbz`) ou você nunca rodou o `deixar_perfeito.ps1`,
siga a parte A inteira, com calma. Ela guarda tudo antes de mexer.

Se você já rodou o `deixar_perfeito.ps1` uma vez, está na `main`, e só quer a versão nova, faça isto com o app fechado:

```bash
cd C:\Users\MATHEUS\TACTICAL_INTELLIGENCE_LAB
```
```bash
.\venv\Scripts\Activate.ps1
```
```bash
git pull
```
```bash
pip install -r requirements.txt
```
```bash
python -m pytest -q
```
```bash
streamlit run app.py
```

- O `pytest` deve terminar com todos os testes verdes (perto de 1.000). Se algum falhar, mande o print da última tela.
- Se o `pip install` reclamar da biblioteca de YAML, rode `pip uninstall huggingface_hub`. Desde a 28p nada no
  programa usa essa biblioteca. O download do banco usa o cliente próprio `src/tools/hf_http.py`.
- O app abre em `http://localhost:8501`. Ele só aceita conexões do próprio PC; o celular entra pelo site (parte C).

---

## A. No PC (obrigatório)

### A1. Reinicie o PC antes de começar
Isso libera a memória. Depois de reiniciar, **não abra o app** nem jogos.

### A2. Abra o PowerShell e baixe só o script (nada no seu projeto muda ainda)
Menu Iniciar → digite **PowerShell** → abra. Cole uma linha de cada vez:

```bash
cd C:\Users\MATHEUS\TACTICAL_INTELLIGENCE_LAB
```
```bash
git fetch origin main
```
```bash
git archive --output="$env:TEMP\til.zip" origin/main scripts/deixar_perfeito.ps1
```
```bash
Expand-Archive -Force "$env:TEMP\til.zip" "$env:TEMP\til"
```

### A3. Primeiro, simule (só mostra, não muda nada)
```bash
powershell -ExecutionPolicy Bypass -File "$env:TEMP\til\scripts\deixar_perfeito.ps1" -Projeto (Get-Location).Path -Simular
```
A simulação lista os seus arquivos modificados e novos, explica cada etapa e mostra o que a limpeza apagaria.

### A4. Rode de verdade
```bash
powershell -ExecutionPolicy Bypass -File "$env:TEMP\til\scripts\deixar_perfeito.ps1" -Projeto (Get-Location).Path
```
Ele pede para você digitar **CONTINUAR** e depois faz, em ordem:

| # | Etapa | Você precisa fazer algo? |
|---|---|---|
| 0 | Confere se o app está fechado e mostra seus arquivos modificados/novos | não |
| 1 | **Guarda tudo antes de mexer:** copia os arquivos modificados e novos para `backups\antes_main_<data>\`, salva as alterações em `alteracoes.patch` e cria o ramo `backup/antes-main-<data>` | não |
| 2 | Encerra só os Python deste laboratório e pausa as tarefas automáticas do laboratório | não |
| 3 | Troca para a `main`. As modificações vão para o "stash", os arquivos novos ficam no disco onde estão. Se algo esbarrar, o script **para sem forçar** | não |
| 4 | Limpeza do disco: caches, temporários, registros grandes, respostas antigas já gravadas | digite **SIM** só para cópias do banco que você quer apagar. Na dúvida, aperte Enter |
| 5 | Atualização completa: resultados, elencos, estatísticas, base, Rankings, IA e Scout | não (é a parte demorada) |
| 6 | Compacta o banco, só se houver espaço; senão avisa e pula | não |
| 7 | Religa a atualização automática | não |
| 8 | Diagnóstico de velocidade (`data\diagnostico_lentidao.txt`) | não |
| 9 | Pergunta se você quer publicar o site agora | responda **N** se ainda não fez a parte C |

O que **nunca** é apagado nem alterado pelo git: o banco principal, o `.env`, `data\lake`, os backups.

Se cair a luz ou você fechar a janela, rode o A4 de novo: cada etapa continua de onde parou.

### A5. Limpeza do Windows (fora do programa, 5 min)
Menu Iniciar → **Limpeza de Disco** → escolha o disco do programa → **Limpar arquivos do sistema** → marque tudo,
**menos "Downloads"** → OK. Costuma liberar vários GB de atualizações velhas do Windows.

### A6. Reinicie o PC de novo e use
```bash
cd C:\Users\MATHEUS\TACTICAL_INTELLIGENCE_LAB
```
```bash
.\venv\Scripts\Activate.ps1
```
```bash
streamlit run app.py
```

---

## B. Dia a dia: nada a fazer

- **A base se atualiza sozinha**: ao ligar o PC, a cada 3 h e às 6h (acorda o PC da suspensão). Com o app aberto, o
  próprio app atualiza em segundo plano.
- **A limpeza roda sozinha**: o `atualizar_tudo.ps1` limpa 1×/dia quando você o roda.
- **Uma vez por mês (opcional)**: rode de novo `powershell -ExecutionPolicy Bypass -File .\scripts\deixar_perfeito.ps1` (com `-SemSite` se não quiser mexer no site). Ele
  traz as melhorias novas da `main` e refaz o que venceu.
- **Para não deixar o PC lento**: não deixe o app aberto junto com jogos pesados. O app e o processo de fundo usam
  memória.

---

## C. Site: o app sem o seu PC (opcional, uma vez, ~20 min)

O passo a passo detalhado está em `docs/PUBLICAR_SITE.md`. Resumo do que só você pode fazer, porque exige as suas
contas:

1. **Hugging Face**: em https://huggingface.co/settings/tokens, crie dois tokens:
   - `til-escrita`, do tipo **Write**;
   - `til-leitura`, do tipo **Read**.

   Se o dataset ainda não existir, crie em https://huggingface.co/new-dataset → nome `tactical-intelligence-db` →
   **Private**.
2. **GitHub**: em https://github.com/garrinchaps/tactical-intelligence-lab/settings/secrets/actions → **New repository
   secret** → nome `HF_TOKEN`, valor = o token `til-escrita`.
3. **PC (app fechado)**: o comando abaixo pede o token `til-escrita` e não o guarda.
   ```bash
   powershell -ExecutionPolicy Bypass -File .\scripts\publicar_site.ps1
   ```
4. **GitHub**: em https://github.com/garrinchaps/tactical-intelligence-lab/actions/workflows/site-branch.yml →
   **Run workflow** → campo vazio → **Run workflow**.
5. **Streamlit**: abra
   https://share.streamlit.io/deploy?repository=garrinchaps/tactical-intelligence-lab&branch=site&mainModule=app.py.
   - Em **Advanced settings**, escolha Python **3.13**.
   - Em **Secrets**, cole o bloco abaixo trocando os valores, depois clique em **Deploy**.
   - Depois, em **Settings → Sharing**, deixe só o seu e-mail.
   ```toml
   TIL_SITE_REPO = "garrinchaps/tactical-intelligence-db"
   HF_TOKEN = "<token til-leitura>"
   TIL_MODO_PUBLICO = "1"
   TIL_SENHA = "<uma senha só sua>"
   ```

Depois disso o GitHub atualiza o site todo dia às 06:23. O Scout do site só muda quando você roda o comando do
item 3 de novo.

---

## Cópia de segurança conferida

Com o app fechado e espaço livre para uma cópia da base (cerca de 20 GB):

```powershell
python -m src.tools.backup_local
```

Ela cria uma pasta em `backups\` com a conferência de cada arquivo (`CONFERENCIA.json`). Para conferir e para restaurar, troque `<pasta>` pela pasta criada:

```powershell
python -m src.tools.backup_local --conferir backups\<pasta>
python -m src.tools.backup_local --restaurar backups\<pasta> --destino C:\til_restaurado
```

A restauração sempre vai para uma pasta nova e nunca escreve por cima da base em uso. Cópia estragada é recusada.

---

## D. Como desfazer cada etapa

| Etapa | Como desfazer |
|---|---|
| Troca para a `main` | `git checkout backup/antes-main-<data>` volta exatamente à versão de antes |
| Modificações guardadas no stash | `git stash list` mostra; `git stash pop` devolve |
| Qualquer arquivo seu | está copiado em `backups\antes_main_<data>\` |
| Tarefas automáticas | `powershell -ExecutionPolicy Bypass -File .\scripts\agendar_atualizacao.ps1 -Remover` (tira) ou sem `-Remover` (põe) |
| Limpeza | caches e temporários se recriam sozinhos. Cópias do banco apagadas com SIM **não voltam**; por isso, na dúvida, não digite SIM |
| Compactação do banco | não precisa desfazer: são os mesmos dados num arquivo menor |
| Atualização da base | só acrescenta jogos e estatísticas; não apaga nada |

## Se algo der errado

| O que aparece | O que fazer |
|---|---|
| "O app está aberto (porta 8501)" | Feche a janela do app e rode o A4 de novo |
| "database is locked" | Reinicie o PC e rode o A4 de novo. O script já espera o banco ficar livre |
| "A troca para a main parou" | Nada foi forçado. Mande a tela para o Claude |
| "sem espaço para compactar" | Normal com menos de ~40 GB livres. O banco continua funcionando igual, só não fica menor |
| O PC continua lento depois de tudo | Mande o arquivo `data\diagnostico_lentidao.txt` |

## Limites honestos
- O site não fica 24 h acordado garantido: o Streamlit hiberna depois de ~12 h sem visita e acorda quando alguém abre.
- A base inteira (19 GB) não cabe em serviço grátis. O site leva um núcleo (catálogo inteiro + 3 anos de estatísticas).
- Compactar o banco precisa de ~2× o tamanho dele livre. Com pouco espaço, o script pula essa etapa sem risco.
- Sempre vão existir lacunas das fontes (jogador sem idade, liga sem estatística). Elas aparecem como lacuna, nunca
  como número inventado.
