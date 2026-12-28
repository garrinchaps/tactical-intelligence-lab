# TIL — entrega final para decisão (26/12/2026)

Código final testado: `477467e`, no [PR #52](https://github.com/garrinchaps/tactical-intelligence-lab/pull/52). Nada foi juntado à `main` nem publicado.

## E. Decisão

**CONDITIONAL GO.** O TIL pode ser demonstrado, por você, em apresentação privada e com as limitações abaixo ditas em voz alta. Ainda **não** está pronto para
produção comercial. Não classifiquei como "GO PARA DEMONSTRAÇÃO" porque restam duas pendências P1 e a segunda revisão. Os motivos:

1. **Licença.** ESPN, FotMob e Transfermarkt são de uso pessoal. Cobrar por um produto com esses dados não é permitido (`docs/LICENCAS.md`).
2. **O Scout ainda não provou que acerta mais que a regra simples.** No teste com contratações reais, nenhum dos quatro motores superou "jogou mais
   minutos que o titular". A nota 60/10/20/10 é decisão de produto, não resultado de validação.
3. **Uma pendência P1 depende de você** (piso de quem não tem valor de mercado, item B) e **uma depende de dado** (goleiros).
4. **A segunda revisão independente ainda não aconteceu**, e o site publicado roda o código antigo.

## A. Auditoria

### O que foi analisado
O PR inteiro contra a `main` (código, testes, telas, SQL, HTML, dependências), a nota em todos os lugares que a usam, e a base real.

### Pesos da nota
Fixos em 60% mercado, 10% desempenho, 20% notas dos jogos e 10% nível da liga, versão `2026.12-1`, num lugar só. Detalhes e limites em
`docs/METODOLOGIA_DA_NOTA.md`.

| Pergunta da missão | Resposta |
|---|---|
| Onde são definidos? | `src/scout/note_method.py`. Havia uma segunda montagem do mercado em `src/ui/pages/scout.py`, sem uso: removida |
| Quem usa? | todas as telas leem a mesma coluna `qualidade` da fotografia do Scout |
| Mesma entrada, mesma nota? | sim, com teste |
| O mercado domina? | sim, por escolha: 60%, e 75% quando faltam as notas dos jogos. O painel mostra o peso real de cada jogador |
| Falta vira zero? | não: a parte ausente sai da conta |
| E sem valor de mercado? | a nota sai marcada como provisória |

**Efeito na base real** (45.791 atletas com par, `main` × esta versão; [execução 51864200726](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51864200726)):

- 10% das notas mudam 3 pontos ou mais, e 5% mudam 5 ou mais. Eram 17% antes de fixar os pesos.
- Continuam no topo: 9 dos 11 primeiros, 42 dos 50, 88 dos 100 e 437 dos 500.
- 962 atletas ganham nota e 87 deixam de ter.
- Dos 1.260 que descem 5 pontos ou mais, 61% não tiveram nenhum número próprio alterado: a régua, feita com todos, se moveu.

A medição das notas foi feita no `663550f`. Os commits seguintes não mexem na conta da nota.

### Problemas achados nesta missão

| Problema | Gravidade | Consequência | Correção | Prova |
|---|---|---|---|---|
| pesos trocavam sozinhos (P1-07) | P1 | corrigir um dado mudava a nota de terceiros | pesos fixos e versionados | `test_r34_metodologia.py` |
| boa fase passava por cima da sua referência (P1-03) | P1 | contrariava um pedido seu | a boa fase para na referência ou no teto | mesmo arquivo |
| porte do clube vazio (P1-04) | P1 | cinco regras de patamar caladas | soma dos valores conhecidos, com 11 atletas ou mais; não entra na nota | conhecido para 71% dos candidatos (era 0%); nas Joias, 6.403 candidatos (somados nas 64 buscas) agora saem por virem de clube muito maior ([execução 51872502646](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51872502646)) |
| sugestões sem registro (P1-02) | P1 | impossível conferir depois se acertaram | cada lista mostrada é gravada no seu computador | mesmo arquivo |
| atleta sem nota e sem explicação (P1-06) | P1 | lacuna muda | motivo gravado para todos e mostrado | `test_r34_metodologia.py` |
| a primeira correção do porte não valia para a fotografia anterior do Scout, que o app usa até a nova ficar pronta | P1 | passava nos testes e dava 0% na base real | vale para qualquer fotografia | teste que falhava antes e a medição acima |
| teste do cookie assinado falhava por acaso, 1 vez em 256 | P3 | CI vermelho sem defeito no app | a falsificação muda sempre um caractere | `test_day48_r21.py` |
| número infinito contava como o melhor da posição | P2 | nota inflada por dado defeituoso | tratado como sem dado | `test_r34_cenarios_da_nota.py` |
| cópia de segurança sem conferência | P2 | cópia estragada só apareceria na hora de usar | sha256, conferência e restauração em pasta nova | `test_r34_pendencias_p1.py` |
| no celular, o nome do app ficava atrás da barra e o menu virava uma pilha | P3 | primeira impressão ruim | espaço no topo, menu em duas linhas | mesmo arquivo e fotos de tela |

**Um deslize meu:** o commit `6be3002` foi enviado ao ramo com um teste novo falhando. O defeito era do teste, corrigido no commit seguinte.

### Riscos que permanecem

| ID | Risco | O que falta |
|---|---|---|
| TIL-34-P1-01 | titular sem valor de mercado recebe um piso que o titular com valor muito baixo não recebe | **sua decisão**; hoje a nota sai marcada como provisória |
| TIL-34-P1-05 | nota de goleiro não antecipa a temporada seguinte | mais dados; hoje há aviso na tela |
| TIL-34-P1-04 (resto) | 29% dos candidatos seguem sem porte do clube: menos de 11 atletas com valor conhecido. A meta escrita era 80% | mais cobertura de valores; sem o dado, a regra não se aplica |
| P2-01 a P2-10 e P3 | lista completa em `docs/RODADA_34_AUDITORIA_FORENSE.md`, seção H | melhorias, nenhuma bloqueia a demonstração |
| Dependência | a biblioteca de imagens Pillow 13.0.0 tem a falha CVE-2026-137940, ainda sem versão corrigida | o app não usa a função afetada (`ImageMath`); atualizar quando sair |
| Arquivos em `data/` | 59 arquivos antigos (demonstração, auditorias, figuras) já estavam no Git antes; o PR não acrescenta nenhum | limpar numa mudança à parte, se você quiser |

## PR #52

| Item | Resultado | Evidência | Pendência |
|---|---|---|---|
| CI | verde no `477467e`: Python 3.11, Python 3.13 e web | verificações no próprio commit | — |
| Python | 3.11 e 3.13 | as duas versões no CI | — |
| Testes unitários e de integração | 2.371 aprovados, 0 falhas, no 3.13 e no 3.11 | `python -m pytest -q` | — |
| Regressões | prova fixa do Assistente 232/232 | `python -m src.intelligence.lab_ai.benchmark` | — |
| Segurança | nenhum segredo, banco ou arquivo gerado no diff; dependências web sem falha | varredura do diff, `pip-audit`, `npm audit` | Pillow (acima) |
| Banco de dados | nenhuma migração destrutiva; copiar, conferir e restaurar deu 25 tabelas e 218.802 linhas idênticas | base de desenvolvimento, 65 MB | repetir no seu PC, com a base de 19 GB |
| Desempenho | início do zero 37 s, cada tela 1,5 s, clique 0,4 s, pico de memória 2,1 GB de 2,7 GB ([execução 51864245830](https://github.com/garrinchaps/tactical-intelligence-lab/actions/runs/51864245830), no `663550f`). Dez sessões ao mesmo tempo: todas abriram, mediana 3,1 s, pior 3,4 s, sem erro (dados fictícios) | base real do site e teste local | uso prolongado não foi medido |
| Interface | telas principais sem erro no PC e no celular, sem estouro de largura | navegador, com dados fictícios | aparelho real |
| Dados | linhas repetidas 1.777 → 25; minutos certos 85,8% → 99,1% | execução 51864200726 | — |
| Deploy | não feito | — | depende do seu "pode juntar" |

## B. Produto

### Telas e valor de cada uma

| Tela | Para que serve | Veredito |
|---|---|---|
| Escalação | próximo jogo, provável dos dois times, onde atacar, carga | manter |
| Scout | raio-X do elenco, reforços, busca, plano da janela | manter; é o centro do produto |
| Chat | perguntas com números conferidos | manter |
| Buscar | jogo, time, jogador, competição | manter |
| Comparar | dois jogadores, jogos ou clubes | manter |
| Bastidores | fontes, saúde da base, treino | fora do menu principal, para o dono |

Nada foi retirado do menu nesta entrega: nenhuma das cinco telas repete a função da outra. A sobreposição real está **dentro do Scout**: quatro motores
geram listas diferentes (13% a 53% de nomes iguais no top 5, com os mesmos candidatos e filtros). Eles só devem virar um quando um deles provar que acerta mais. O registro das sugestões começa a
juntar essa prova.

### Scout: as 15 dimensões pedidas

| Dimensão | Situação |
|---|---|
| 1. Qualidade técnica · 3. Desempenho estatístico | medidos pelos números da função ("qualidade esportiva medida"), separados do mercado |
| 2. Qualidade tática | **parcial**: encaixe do perfil em 42 funções. Posicionamento sem bola não é medido pelas fontes |
| 4. Regularidade | calculada nos Rankings, com faixa pela amostra |
| 5. Potencial · 6. Idade e trajetória | estimativa com motivo e confiança; histórico por temporada |
| 7. Contexto competitivo | nível da liga e força dos adversários |
| 8. Adequação posicional · 9. Modelo de jogo · 15. Necessidade do elenco | regras declaradas do Raio-X e do Recrutamento |
| 10. Disponibilidade de dados | minutos, cobertura, avisos e motivo de quem fica sem nota |
| 11. Valor econômico | "índice de mercado", à parte |
| 12. Custo-benefício | regra declarada; só para quem tem valor conhecido |
| 13. Risco esportivo | alertas de amostra, idade, fase e lesão publicada |
| 14. Risco de adaptação | **parcial**: afinidade por nacionalidade e liga. É regra, não probabilidade |

Cada indicação mostra por que foi escolhida, pontos fortes, atenções, comparação com quem ele substituiria, dados usados e confiança. Personalidade, salário e
vontade de sair aparecem como **indeterminados**.

## C. Qualidade técnica

- **Cenários obrigatórios da nota:** dado completo, parcial, sem valor, histórico curto, amostra minúscula, jovem, veterano, liga sem cobertura, sem minutos e
  estatística impossível: `tests/test_r34_cenarios_da_nota.py`.
- **Recuperação:** cópia estragada é acusada e não é restaurada; a restauração nunca escreve por cima.
- **Funciona com o PC desligado:** o site roda no Streamlit Cloud e a base é atualizada todo dia pelo GitHub. Custo atual: R$ 0.
- **Publicar, atualizar e voltar atrás:** `docs/PUBLICAR_SITE.md` e `docs/RUNBOOK_DEPLOY.md`.

## D. Preparação comercial

**Posicionamento:** apoio à decisão de contratação e preparação de jogo, com o porquê e o que não se sabe.

**O que dizer:** "cada número tem fonte", "a nota separa campo e mercado", "quando falta dado, ele avisa".

**O que não dizer:** que prevê contratações certas, que vence softwares do mercado, que cobre todas as ligas, que a nota mede só qualidade técnica.

### Demonstração de 10 minutos

| Minuto | Tela | O que mostrar |
|---|---|---|
| 0–1 | — | o problema: clube sem departamento de análise contrata no escuro |
| 1–4 | Scout › Raio-X | um clube real: carências, contratos, quem pode sair |
| 4–6 | dossiê de um nome | por que ele, "A nota por dentro", atenções e o que não se sabe |
| 6–8 | Escalação › Próximo jogo | provável dos dois times e onde atacar |
| 8–9 | Chat | "por que não o Fulano?" |
| 9–10 | — | limites: fontes, licença, o que ainda não foi provado |

| Público | Foque em |
|---|---|
| Clube, diretor de scouting | Raio-X, dossiê, plano da janela |
| Treinador, preparação física | próximo jogo, onde atacar, carga (estimada pelos minutos, sem GPS) |
| Analista | Comparar, fontes, metodologia aberta |
| Agente | página do jogador, "onde ele seria reforço" |
| Imprensa | Chat e Buscar |
| Investidor | o problema, o motor e a necessidade de dados licenciados |

**Primeiro passo pago possível sem ferir licença:** relatório por janela com os dados que o próprio clube já licencia (`docs/TIL_COMMERCIAL_STRATEGY.md`).

## Os 20 critérios

| # | Critério | Estado | Prova ou o que falta |
|---|---|---|---|
| 1 | Código consistente | ✅ | uma configuração de nota; montagem duplicada removida |
| 2 | PR integralmente revisado | ⚠️ parcial | revisão própria linha a linha nas áreas de risco e varredura automática no resto. A independente não ocorreu |
| 3 | Testes obrigatórios passaram | ✅ | tabela do PR acima |
| 4 | Sem bloqueadores conhecidos | ❌ | P1-01 e P1-05 abertas |
| 5 | Metodologia documentada e reproduzível | ✅ | `docs/METODOLOGIA_DA_NOTA.md` e testes |
| 6 | Dados rastreáveis | ⚠️ parcial | fonte por jogo e por número; conflito de número entre fontes ainda não é guardado (P2-08) |
| 7 | Ausência tratada corretamente | ✅ | sai da conta, com aviso e motivo |
| 8 | Recomendações fundamentadas | ⚠️ parcial | explicadas, mas sem prova de que acertam mais que a regra simples |
| 9 | Páginas principais funcionam | ✅ | cinco telas sem erro na base real do site; jogador e dossiê com dados fictícios |
| 10 | Interface consistente | ✅ | fotos das telas no PC e no celular |
| 11 | Funciona em celular | ⚠️ parcial | tela de iPhone 13 simulada, sem estouro; falta aparelho real |
| 12 | Infraestrutura de produção validada | ❌ | o site publicado ainda roda o código antigo; só dá para validar depois de juntar e publicar |
| 13 | Persistência comprovada | ⚠️ parcial | a base persiste no pacote diário. Votos, contas e o registro de sugestões feitos **no site** se perdem quando o servidor reinicia |
| 14 | Backup e recuperação testados | ✅ na base de desenvolvimento | repetir no PC com 19 GB |
| 15 | Custo dentro do orçamento | ✅ | R$ 0 por mês hoje |
| 16 | Segurança revisada | ✅ | varredura do PR, dependências, travas de senha da rodada 27x |
| 17 | Publicação e volta atrás documentadas | ✅ | `docs/RUNBOOK_DEPLOY.md`. O retorno da base é manual |
| 18 | Sem arquivos proibidos no Git | ⚠️ parcial | o PR não acrescenta nenhum; 59 antigos em `data/` já estavam lá |
| 19 | Demonstração com dados legítimos | ⚠️ parcial | dados reais, mas de uso pessoal: só em apresentação privada |
| 20 | Documentação para manutenção | ✅ | `CLAUDE.md`, metodologia, runbook, guia do PC |

## O que você faz agora

1. **Decidir se o PR #52 pode ser juntado à `main`.** Está pronto para essa decisão.
2. **Juntou, o site precisa ser republicado antes das 06:23 do dia seguinte.** O robô diário usa o código da `main` e passa a enviar só a fotografia nova do
   Scout (v34). O site de hoje só lê a v33 e as anteriores: sem republicar, o Scout do site fica vazio. Para republicar: GitHub › Actions ›
   `site-branch.yml` › Run workflow, com o campo vazio. Para voltar atrás, veja `docs/RUNBOOK_DEPLOY.md`, seção 5.
3. Depois de juntar, no seu PC, com o app fechado:

```powershell
git checkout main
git pull
.\scripts\atualizar_tudo.ps1
```

4. Antes ou depois, uma cópia conferida (precisa de cerca de 20 GB livres): `python -m src.tools.backup_local`
