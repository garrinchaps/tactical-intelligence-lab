# Ao chegar em casa: o passo a passo completo

Este guia deixa o PC limpo, a base atualizada, o app rápido e a atualização automática ligada. A parte C, opcional,
coloca o app no ar sem o seu PC. A parte A é quase toda feita por **um script só**.

Tempo: 15 min de mãos no teclado. Na primeira vez, o script trabalha sozinho por 1 a 4 h (baixa o que falta). Deixe
o PC ligado e na tomada.

---

## A. No PC (obrigatório)

### A1. Reinicie o PC antes de começar
Isso libera a memória. Depois de reiniciar, **não abra o app** nem jogos.

### A2. Abra o PowerShell na pasta do programa
Menu Iniciar → digite **PowerShell** → abra. Cole uma linha de cada vez:

```bash
cd C:\Users\MATHEUS\TACTICAL_INTELLIGENCE_LAB
```
```bash
git fetch origin main
```
```bash
git checkout main
```
```bash
git pull origin main
```

Se o `git checkout main` reclamar de "mudanças locais", rode o comando abaixo e repita o `git checkout main`. Suas
mudanças ficam guardadas, nada é perdido.
```bash
git stash push -m "antes-de-casa"
```

### A3. Rode o script que faz tudo
```bash
powershell -ExecutionPolicy Bypass -File .\scripts\deixar_perfeito.ps1
```

O que ele faz, em ordem:

| # | Etapa | Você precisa fazer algo? |
|---|---|---|
| 0 | Confere se o app está fechado e se o ambiente do Python existe | não |
| 1 | Encerra Pythons do laboratório que sobraram e pausa as tarefas automáticas | não |
| 2 | Põe o código na `main`, a versão mais nova, e instala as dependências | não |
| 3 | **Limpeza do disco:** respostas antigas já gravadas no banco, cópias repetidas do banco, caches, temporários do Windows, registros grandes | digite **SIM** para cada cópia do banco que ele oferecer apagar. O banco principal nunca é oferecido |
| 4 | Atualização completa: resultados que faltam, elencos, estatísticas, base, Rankings, IA do Assistente e Scout | não (é a parte demorada) |
| 5 | Compacta o banco, só se houver espaço. Se não houver, ele avisa e pula | não |
| 6 | Liga a atualização automática: ao ligar o PC, a cada 3 h e às 6h, sem janela | não |
| 8 | Diagnóstico de velocidade (`data\diagnostico_lentidao.txt`) | não |
| 9 | Pergunta se você quer publicar o site agora | responda **N** se ainda não fez a parte C |

No fim, ele mostra o espaço livre antes e depois.

**Pode fechar sem medo?** Pode. Se cair a luz ou você fechar a janela, rode o mesmo comando de novo. Cada etapa
continua de onde parou.

### A4. Limpeza do Windows (fora do programa, 5 min)
Menu Iniciar → **Limpeza de Disco** → escolha o disco do programa → **Limpar arquivos do sistema** → marque tudo,
**menos "Downloads"** → OK. Costuma liberar vários GB de atualizações velhas do Windows.

### A5. Reinicie o PC de novo e use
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
- **Uma vez por mês (opcional)**: rode de novo o comando do A3 (com `-SemSite` se não quiser mexer no site). Ele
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

## Se algo der errado

| O que aparece | O que fazer |
|---|---|
| "O app está aberto (porta 8501)" | Feche a janela do app e rode o A3 de novo |
| "database is locked" | Reinicie o PC e rode o A3 de novo. O script já espera o banco ficar livre |
| "sem espaço para compactar" | Normal com menos de ~40 GB livres. O banco continua funcionando igual, só não fica menor |
| O PC continua lento depois de tudo | Mande o arquivo `data\diagnostico_lentidao.txt` |
| Erro no `git pull` | Rode `git stash push -m "casa"` e depois `git pull origin main` |

## Limites honestos
- O site não fica 24 h acordado garantido: o Streamlit hiberna depois de ~12 h sem visita e acorda quando alguém abre.
- A base inteira (19 GB) não cabe em serviço grátis. O site leva um núcleo (catálogo inteiro + 3 anos de estatísticas).
- Compactar o banco precisa de ~2× o tamanho dele livre. Com pouco espaço, o script pula essa etapa sem risco.
- Sempre vão existir lacunas das fontes (jogador sem idade, liga sem estatística). Elas aparecem como lacuna, nunca
  como número inventado.
