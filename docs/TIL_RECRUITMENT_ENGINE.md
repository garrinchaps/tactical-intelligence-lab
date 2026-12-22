# Motor de contratações (Recrutamento) — rodada 29

Pacote `src/recruitment/` · tela: Scout › aba **🎯 Recrutamento** (`src/ui/pages/recruitment_view.py`) · testes:
`tests/test_r29_recrutamento.py`.

## O que faz

O Scout antigo começava pelo ranking de nomes. O motor de recrutamento começa pela **necessidade do clube**:

1. **Diagnóstico do elenco** (`needs.py`), antes de qualquer nome: por posição, número de jogadores, qualidade média e
   do melhor, profundidade pela regra do usuário (`engine.depth_status`: profundo/raso/carente), idade média e
   dependência (minutos concentrados num jogador sem substituto à altura). Por **função**: cada atleta recebe a função
   em que mais rende pelo catálogo de `src/scout/roles.py` (42 funções). A carência pode ser de função, não de posição.
   Por exemplo, quatro laterais com o mesmo perfil defensivo e nenhum com encaixe ≥ 55 como lateral invertido indicam
   que falta a função, não um lateral a mais.
2. **Perfil de busca** (`profile.py`, `SearchProfile`): clube, posição, função, titular/reserva, idade, verba, faixa
   salarial, tipo de negociação (compra/empréstimo/fim de contrato), características obrigatórias e proibidas, risco
   aceitável e objetivo (agora/desenvolvimento/revenda). O perfil já vem preenchido pela necessidade escolhida e pode
   ser editado num formulário.
3. **Quatro dimensões independentes** (`dimensions.py`). Cada uma tem valor 0–100 ou `None`, os indicadores usados,
   a evidência em texto e uma confiança 0–1 separada do valor.
4. **Índice contextual** (`decide.py`): mostra os pontos de cada dimensão, a confiança, a análise de sensibilidade e
   o porquê de cada posição.
5. **Alternativas** (`alternatives.py`): as 5 melhores alternativas ao alvo e uma opção "mais barato com quase o
   mesmo benefício".

## Dimensões e fórmulas

| Dimensão | Fórmula | Confiança |
|---|---|---|
| A · Qualidade esportiva | 70% overall do Scout + 30% desempenho medido (`qualidade_desempenho`, a nota sem mercado; sem ela, percentil das dimensões da função na família, puxado para 50 por min/(min+900)). Sem overall = `None`. | min/(min+600) × confiança do overall (`confianca_pct`, ou 0,8); ×0,8 sem desempenho medido |
| B · Adequação tática | Com função pedida: 75% encaixe na função (`roles.fit`) + 25% encaixe da posição no desenho (`formations.fit`). Sem números para a função = `None`. Sem função: 50% melhor função natural + 50% posição. | cobertura dos pesos da função × min/(min+900) |
| C · Potencial | Projeção de `potential.py`, encolhida pela evidência: overall + (potencial − overall) × evidência. Evidência < 0,35 ou < 450 min (sem seleção de base) = **inconclusivo** (`None`, intervalo largo de overall até a projeção). Sem projeção = `None`: idade sozinha não conta como potencial. 28+ anos = nível de hoje. | evidência = `potencial_confianca_pct` (seleção de base ≥ 0,40) |
| D · Viabilidade | 60% mercado (`engine.transfer_realism`: fluxo real do mercado, patamar `star_gap`, rivalidade `affinity`, contrato, adaptação) + 40% encaixe na verba. | 1 − 0,12 × fatores neutros (mín. 0,2); ×0,7 sem preço |

**Preço ≠ valor de mercado ≠ salário.**
- O **valor de mercado** é a referência do Transfermarkt e não é preço.
- O **preço estimado** é uma ESTIMATIVA: base = valor de mercado × fator de contrato/uso (regra do
  `transfer_realism`: 0,28 com contrato ≤ 6 meses, 0,48 com ≤ 12, 0,72 com pouco uso, 1,18 no resto). A faixa vai de
  base × 0,75 (otimista) a base × 1,35 (pessimista).
- No empréstimo, a taxa é indeterminada. No fim de contrato, não há taxa só se o contrato termina em ≤ 12 meses;
  sem isso, o caso aparece como "fim de contrato não confirmado".
- O **salário** fica "indeterminado", porque nenhuma fonte aberta o publica. Por isso o custo total também fica
  indeterminado. Nunca entra número inventado.

**Encaixe na verba**: preço/verba ≤ 0,5 → 100 · 1,0 → 50 · 1,2 → 20. Acima de 120% da verba o jogador sai do
ranking e aparece em "Fora do perfil" com o motivo. Sem verba ou sem preço, nada é cortado e isso é dito na tela.

**Aceitação do jogador**: nunca é número. É "indeterminada" quando a base não tem indício. Quando tem, lista os
indícios favoráveis (mesmo país, mesma língua, mesma liga, já jogou no país) e os contrários (fora do patamar,
rivalidade forte).
**Disponibilidade física**: mostra só o observado, ou seja, minutos e jogos em 12 meses. Não há diagnóstico médico.

## Índice, pesos e por quê

`índice = Σ peso_d × valor_d / Σ peso_d`, somando só as dimensões que têm valor. Os pontos por dimensão somam o
índice.

| Objetivo | A | B | C | D | Por quê |
|---|---|---|---|---|---|
| agora | 40% | 25% | 5% | 30% | precisa render já; o potencial quase não importa |
| desenvolvimento | 20% | 20% | 35% | 25% | o potencial manda, mas sem um mínimo de qualidade ele não joga |
| revenda | 15% | 10% | 40% | 35% | valorizar e vender: potencial e compra barata |

Ajuste por família: no goleiro, A +10 e B −10, porque a função dele quase não é medida (só defesas e passe). No
zagueiro, A +5 e B −5, porque o posicionamento sem bola não é medido. **São pesos editoriais**, escritos à mão: a
base não tem histórico de contratações com o desfecho para calibrá-los.

**A confiança não mexe no índice.** Ela é agregada como Σ peso × confiança, e dimensão sem valor conta 0. A
confiança decide a faixa:
- recomendável (≥ 0,45);
- baixa confiança;
- sem base para recomendar: sem overall, minutagem desconhecida ou menos de 90 min. Esses jogadores ficam fora do
  ranking, numa lista própria. Um percentil alto em 120 minutos nunca chega ao topo.

**Sensibilidade**: cada peso é multiplicado por 0,75 e por 1,25 e renormalizado (8 cenários). Cada linha mostra a
melhor e a pior posição que alcança, e a tela diz se o líder e o top 5 mudam.

**Risco** (0–1) = 0,65 × (1 − confiança) + 0,35 × (1 − viabilidade/100). Tetos de risco aceitável: baixo 0,45 ·
médio 0,65 · alto sem teto.

## Votos 👍/👎

Desde esta rodada, os votos são **nota humana separada**. Ficam registrados (`scout_player_votes`) e aparecem como
"origem: você", mas não mudam a nota da indicação, a qualidade, o potencial nem a posição em nenhuma lista
(`engine.apply_votes` deixou de somar +3 por voto).

## Liga mais forte

O motor de recrutamento não dá bônus de liga. O nível da liga entra **uma vez só**, dentro do overall do Scout.
Desempenho medido e encaixe na função são percentis contra a mesma família de posição de todo o universo. Com o mesmo
overall, quem tem números piores fica atrás, mesmo jogando numa liga mais forte (teste
`test_liga_mais_forte_nao_favorece_sozinha_numeros_piores`).

Limite honesto: os percentis não são ajustados pelo nível da liga. Números de liga fraca podem parecer melhores do
que são. O overall compensa em parte, porque leva o nível da liga.

## Limites e o que falta calibrar

- Os pesos do índice, os limiares (55 de encaixe, 0,45 de confiança, 0,35 de evidência) e os fatores de preço são
  editoriais. Para calibrá-los, falta um histórico de contratações com o desfecho (minutos e nota no clube novo).
- Salário, luvas, cláusulas, vontade do jogador e lesões: nenhuma fonte aberta traz.
- Funções sem bola (posicionamento, decisões, velocidade) não são medidas. A adequação tática mede o que a bola mostra.
- O encaixe "no desenho do clube" usa a compatibilidade de posições (`formations.fit`), não o modelo de jogo inteiro.
- A dependência olha só os minutos dentro da posição. Ainda não olha a participação em gols.
