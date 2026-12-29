# Rodada 35 — resposta aos apontamentos da revisão independente (29/12/2026)

Branch `claude/r34-pesos-fixos`. Nada foi juntado à `main`, publicado ou alterado em base, segredo ou configuração do site.

## Corrigido nesta entrega

| ID | Causa | Correção | Prova |
|---|---|---|---|
| OPS-001, OPS-018 | Um código de saída com vários sentidos; bloqueio e desativação viravam 3. | A sincronização grava o estado de cada fonte em JSON e o código é só o resumo: 0 dado, 3 sem novidades, 4 bloqueada, 5 desativada, 9 com erros demais, 1 falha. Cada comando tem o seu dicionário de códigos; código não declarado é falha. Token ausente passou de 3 para 8. No PC, só 0 e 3 marcam a etapa como feita. | `tests/test_robo_estado_das_etapas.py` |
| OPS-002 | "Nada mudou" bastava para `NO_NEW_DATA`, mesmo com etapa que falhou. | Estados `PARTIAL` (saída 7, vermelho) e `PUBLISHED_PARTIAL` (saída 0, com aviso no Actions). `NO_NEW_DATA` exige todas as etapas concluídas ou desativadas. | idem |
| OPS-019 | Recuperação dos dias perdidos, etapas semanais, apelidos, Rankings e manifesto não entravam no estado. | Um registro por etapa (estado, código, tempo, erros, motivo, fontes); o terminal, o resumo do Actions e o JSON saem do mesmo registro. Falha ao baixar ou montar o pacote também termina com estado. | falha simulada em cada etapa × falhou, bloqueada, tempo esgotado |
| QA-020 | Não havia matriz de estados. | Testes sem rede, segredo ou base privada. | idem |
| Achado próprio | Fotografia do Scout recusada na validação terminava com código 0: o robô anotava "ok" e tratava a antiga como nova. | Saída 6 = `REJEITADO`; os artefatos anteriores continuam publicados. | idem |
| Achado próprio | Todos os pedidos com erro de rede contavam como "sem novidades". | Sem dado e com mais erros do que respostas = falha. | idem |
| QA-003, QA-021 | Só limites mínimos de versão. | `constraints/py311.txt` e `py313.txt` com as versões exatas do CI verde de `3512381`, usadas pelo CI e pelo robô. | CI do SHA |

**Um teste antigo mudou de propósito:** `test_r28n_mesa` exigia `NO_NEW_DATA` com uma etapa que falhou — exatamente o defeito do OPS-002. Agora exige `PARTIAL`.

**O CI de `f0d24a5` ficou vermelho no Python 3.11.** A causa era o dado sintético de um teste: a ordem de um `set` muda a cada processo e, com ela, o
sorteio. Em 4 de 100 sementes o atleta do teste ficava com menos de 5 dribles, e a lacuna era a resposta certa. A ordem agora é fixa; a semente 37
falha com o dado antigo e passa com o novo. O app não tinha defeito aqui.

## Respondido com evidência

- **OPS-022:** a primeira versão da correção era `f0d24a5`, neste branch, no GitHub. Ela resolvia só parte do contrato; esta entrega a substitui.
- **Contagem de testes:** 2.375 era a suíte de `f0d24a5`, com 4 testes novos sobre os 2.371 da `main`. No CI do mesmo SHA: 2.372 + 3 pulados no 3.13 e
  2.372 + 1 falha + 2 pulados no 3.11. As três contas dão 2.375; localmente nenhum foi pulado.
- **QA-021, alcance contestado:** os dois arquivos `.joblib` só alimentam o relatório e o diagnóstico antigos; as notas do Scout e a rede de intenção do
  Chat não os usam. Medido entre scikit-learn 1.9.1 e 1.10.0 e XGBoost 3.2.0 e 3.4.1: diferença máxima 0,0 em 107 perguntas e 2.000 linhas sintéticas.
  O aviso de versão continua aparecendo no 3.13 e não foi silenciado. O ambiente do site (Streamlit Cloud) e o do PC não usam as versões fixas.
- **OPS-016:** o PR #44 muda um arquivo, `app.py`, e a mesma ordem (senha antes do preparo da base) já está na `main`. Pode ser fechado; é decisão do dono.
- **SEC-008:** confirmado e já declarado em `apps/api/policy.py`. A API não está publicada. Não publicar sem `TIL_API_PRIVADA=1` e login no React.
- **SCOUT-004:** confirmado. O núcleo continua desligado e nenhum motor é apresentado como validado.

## Em aberto

| ID | Situação |
|---|---|
| SCOUT-005 | Decisão de produto: mostrar desempenho esportivo ao lado da nota geral. Pesos 60/10/20/10 intactos. |
| SEC-009 | Confirmado: o que é gravado no site se perde quando o servidor reinicia. Exige armazenamento externo, decisão do dono. |
| LIC-007 | A API e a vitrine já têm portão por fonte. A exportação do app privado não foi conferida nesta rodada. |
| DATA-006, DATA-010, DATA-012, TACT-011, QA-013 | Pendências já registradas na R34; sem mudança nesta entrega. |
| UX-014 | Não reproduzido. Precisa da tela com a base real. |
| WEB-015 | Confirmado: o React é casca, não substituto. |
| OPS-017 | Site medido com um usuário na base de 29/12: pico de 1.726 MB. Falta medir várias sessões com a base real. |

## Segunda revisão (sobre `6e0912c`): APROVADO COM RESSALVAS

**OPS-023 — confirmado e corrigido.** O caminho era mais comum do que o parecer descrevia. Com a rede fora do ar, `live_tick` quase nunca lança exceção: captura
o erro de cada liga e devolve `errors: N`. `refresh_recent_results` descartava as duas coisas, a exceção e a contagem. Com o conector de verdade e só o
pedido HTTP simulado, rede caída e HTTP 403 saíam como SEM NOVIDADES; tudo desligado também.

- Cada fonte da recuperação devolve o próprio registro (estado, erros, 1º motivo sem segredo, contagens). O pior estado manda na etapa.
- 401/403 são contados à parte: maioria de recusas = BLOQUEADO; maioria de outros erros sem dado = FALHOU.
- A falha continua no estado final (`PUBLISHED_PARTIAL`), no JSON e no resumo quando as etapas seguintes dão certo.
- No app, a barra só diz "conferidos às…" quando a fonte respondeu, e o botão "Atualizar resultados agora" avisa a conferência incompleta.
- Um dia da FotMob com erro deixa de ser marcado como conferido (a fonte está desligada hoje).

**QA-024 — comportamento definido.** Erros são comparados com os pedidos respondidos, não com partidas ou atletas gravados.

| Situação | Estado | Código |
|---|---|---:|
| Até 5% dos pedidos com erro | o normal (com dados ou sem novidades), com o número de erros e o motivo no relatório | 0 ou 3 |
| Mais de 5% | CONCLUÍDO COM ERROS → `PUBLISHED_PARTIAL`; no PC a etapa não é marcada como feita e roda de novo | 9 |
| Nada veio e a maioria falhou | FALHOU | 1 |
| Maioria dos erros é recusa de acesso, acima dos 5% | BLOQUEADO | 4 |
| A fonte não informa quantos pedidos fez e houve erro | CONCLUÍDO COM ERROS | 9 |

O limite de 5% é uma decisão de produto (`sync.ERROR_LIMIT`), não um valor medido.

**Primeira execução real:** ainda não feita. A falha de montagem e de envio, o Scout recusado e a falha parcial estão cobertos com dados simulados; a
correspondência entre o manifesto e a versão enviada só se confere na execução real.
