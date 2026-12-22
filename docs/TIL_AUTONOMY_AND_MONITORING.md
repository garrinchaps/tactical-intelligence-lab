# Autonomia e monitoramento do Tactical Intelligence Lab (rodada 29)

Este documento diz **o que o laboratório pode fazer sozinho**, **o que ele vigia** e **quanto custa** mantê-lo.
Nada aqui foi contratado: o custo de hoje é **R$ 0** (fora a energia do PC).

## 1. Níveis de autonomia

| Nível | Nome | O que pode fazer sozinho | Exemplo no TIL |
|---|---|---|---|
| 1 | Observação | medir e alertar; não muda nada | fonte diária "atrasada"/"parada" (frescor) |
| 2 | Diagnóstico | juntar evidência, apontar causa provável, pôr item numa fila de revisão | tela lenta + consulta mais lenta; erro que se repete no mesmo arquivo:linha; partidas duplicadas |
| 3 | Correção reversível | mudar um estado determinístico, registrado e com "como desfazer"; nunca apaga dado | disjuntor de fonte; quarentena; selo "calibrado" suspenso |
| 4 | Mudança de dado/modelo | **nunca automático** (só o dono) | apagar partida duplicada, recalibrar notas |
| 5 | Mudança de código/deploy | **nunca automático** (só o dono, com revisão) | merge, publicar o site |

`src/ops/actuators.act()` recusa nível 4/5 e recusa qualquer atuação sem "como desfazer".

## 2. Atuadores (`src/ops/actuators.py`)

| Sinal | Nível | Ação | Como desfazer |
|---|---|---|---|
| Fonte falha 3 vezes seguidas (inclui HTTP 401/403 — `AccessDenied`) | 3 | **disjuntor**: a tarefa fica pausada 30 min; cada nova abertura dobra (1 h, 2 h… até 24 h). Passado o prazo, UMA tentativa: sucesso fecha e zera, falha reabre | `python -m src.ops.actuators --fechar <tarefa>` ou botão no painel |
| Resposta sem os campos esperados (`check_contract`) | 3 | alerta + **quarentena** da fonte (e das subtarefas dela) até alguém liberar | `--liberar <fonte>` ou botão |
| Fonte diária atrasada (4–10 dias) ou parada (> 10) | 1 | alerta (o mesmo alerta no máximo 1×/24 h) | nada a desfazer |
| Mesma fonte + mesmo dia + mesmos times com ids diferentes | 2 | **fila de revisão** `data/ops/revisao_duplicadas.jsonl` (nada é apagado; entre fontes diferentes é normal — são irmãs) | apagar a linha da fila |
| Tela com 90% das aberturas acima da meta (≥ 3 medições) | 2 | diagnóstico com a causa provável: consultas/funções mais lentas de `data/perf.jsonl` | nada a desfazer |
| Mesmo erro no mesmo arquivo:linha ≥ 3 vezes em `data/erros_tela.log` | 2 | diagnóstico (tipo do erro, onde, telas) | nada a desfazer |
| Notas do Scout mudam muito entre fotografias (mediana ou P90 > 3 pontos, universo ±30%, < 60% do top 50 em comum) | 3 | selo "calibrado" **suspenso** (as notas continuam na tela) + aviso; volta sozinho quando duas fotografias seguidas não mudam | `--restaurar-selo scout_calibrado` ou botão |

Onde roda:
* `python -m src.data_hub.sync` (e tudo que chama `run_sync`) consulta o disjuntor/quarentena antes de cada tarefa e
  registra o resultado depois (status `BLOQUEADA` com o motivo e o comando para desfazer).
* O processo de fundo do PC (`worker.py`, thread `til-ops`) roda `run_checks` a cada 6 h com a tela parada.
* À mão: `python -m src.ops.actuators --verificar` / `--estado`.

**Registro**: `data/ops/atuacoes.jsonl`, append-only (desfazer é uma linha nova), com nível, tipo, alvo, evidência,
ação e como desfazer. Todo texto passa por `scrub` (mesmos padrões de `net.redact` + tokens do GitHub/HF/JWT).
`data/ops/` está no `.gitignore`: nunca vai para o git.

**Ainda não ligado**: `check_contract` existe e é testado, mas os conectores (ESPN, Transfermarkt…) ainda não o chamam
em cada resposta — ligar fonte por fonte exige escolher os campos obrigatórios de cada endpoint (próxima rodada).

## 3. Painel central de saúde

Bastidores › ℹ️ Sistema › **🩺 Saúde do laboratório** (só o dono). Cache de 1 min. Mostra: banco (tamanho, WAL com
alerta acima de 512 MB, integridade rápida `PRAGMA quick_check` só sob demanda — na base de 19 GB leva minutos),
fontes (frescor + disjuntor + quarentena), filas, erros recentes, tempos de tela, memória/CPU do processo (`/proc` ou
`resource`; `psutil` só se já estiver instalado), disco livre e tamanho das pastas de `data/`, deploy (commit do app,
`origin/main` local e `SITE_VERSION` no site), custos e as últimas atuações. Botões só para as ações reversíveis.

## 4. Vigia diário no GitHub (`.github/workflows/til-vigia.yml` + `scripts/vigia.py`)

1×/dia (08:41 em Brasília, depois do robô das 06:23) e manual. Permissões: `contents: read`, `actions: read`,
`issues: write`. Confere:

1. o site — visita HTTP à rota "/" (mesma classificação do `manter_site_acordado.py`: login do Streamlit = app
   privado, **não** é crítico) e a última execução do "Site - manter acordado" (navegador de verdade);
2. o robô diário (`site-atualizar.yml`) — última execução falhou? (o `SKIPPED_MISSING_TOKEN` sai com código 3 e conta
   como falha) e último sucesso há mais de 50 h?
3. o CI da main (`full-regression.yml`, eventos push/manual).

Crítico → UMA issue `🚨 Vigia TIL: <problema>` (procura pelo título; se já existe, só atualiza o corpo — sem comentário
diário). Normalizou → comentário "Voltou ao normal" e fecha. Todo texto termina com o rodapé
`_Generated by [Claude Code](https://claude.ai/code)_`, sem credenciais e sem arroba antes de nomes (uma menção ao
robô dispararia o workflow de escrita). O vigia não fica vermelho por achar problema: o aviso é a issue.

## 5. Custos

Consulta às páginas oficiais em **22/12/2026** (valores em dólar; câmbio de referência ~R$ 5,50 — estimativa).

| Serviço | Uso no TIL | Limite grátis (fonte oficial) | Primeiro degrau pago |
|---|---|---|---|
| Streamlit Community Cloud | site | CPU 0,078–2 núcleos, memória 690 MB–2,7 GB, disco até 50 GB; dorme após 12 h sem tráfego ([docs](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)) | não há plano pago do Community Cloud |
| Hugging Face (dataset privado) | base do site (~1 GB) + base cheia (~650 MB compactada) + artefatos | conta grátis: **100 GB** privados ([storage limits](https://huggingface.co/docs/hub/storage-limits)) | PRO US$ 9/mês com 1 TB privado ([pricing](https://huggingface.co/pricing)) |
| GitHub Actions | robô diário (~2 h 30/dia), CI, manter acordado (4×/dia), vigia, diagnóstico | **repositório público: runners padrão grátis**; artefatos 500 MB, cache 10 GB/repo ([billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)) | se o repositório virar privado: US$ 12/mês incluídos no Free, depois US$ 0,006/min (Linux 2 núcleos) |
| Supabase Free | só o login da API (JWKS) | 500 MB de banco, 50 mil usuários ativos/mês, 5 GB de saída, 2 projetos, pausa após 1 semana parado ([pricing](https://supabase.com/pricing)) | Pro a partir de US$ 25/mês |

### Custo por atualização e armazenamento (estimativas)
* **Robô diário**: ~150 min/dia ≈ 4.500 min/mês. Público = R$ 0. Se o repositório fosse privado: 4.500 × US$ 0,006 ≈
  US$ 27/mês (≈ R$ 150), menos os US$ 12 incluídos ≈ US$ 15 (≈ R$ 83). **Por atualização: ≈ US$ 0,90 privado / R$ 0 público.**
* **Outros workflows**: manter acordado ~4 × 5 min/dia, vigia ~1 min/dia, CI por push ~10–20 min — irrelevante no público.
* **Armazenamento HF**: ~2–3 GB com versões antigas dos arquivos (o histórico conta) — 2–3% dos 100 GB grátis.
* **Streamlit**: R$ 0; o limite é memória (2,7 GB), não dinheiro — medido 22/12: pico 1,75 GB.

### Cenários
| Cenário | O que muda | Custo/mês |
|---|---|---|
| **Grátis (hoje)** | repositório público, site no Streamlit Cloud, base no HF grátis, Supabase Free | **R$ 0** |
| **Econômico (< R$ 100)** | repositório privado (Actions pago ≈ R$ 83) **ou** HF PRO (US$ 9 ≈ R$ 50) para mais folga/velocidade | R$ 50–100 |
| **Crescimento** | servidor próprio (VPS 4 GB, ~US$ 10–25) para sair do limite de 2,7 GB + HF PRO + Supabase Pro só se a API ganhar usuários | ~R$ 150–400 |

Preço de VPS não foi consultado nesta rodada (faixa de mercado, não citação). Nada foi contratado.

## 6. Comandos

```
python -m src.ops.actuators --estado            # disjuntores, quarentenas, selos, últimas atuações
python -m src.ops.actuators --verificar         # roda as verificações de nível 1–3 agora
python -m src.ops.actuators --fechar espn_resumos
python -m src.ops.actuators --liberar espn
python -m src.ops.actuators --restaurar-selo scout_calibrado
python scripts/vigia.py --simular               # (com GITHUB_REPOSITORY/GITHUB_TOKEN) mostra o que faria
```
