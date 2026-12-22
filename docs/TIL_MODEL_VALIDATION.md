# Validação das notas fora da amostra (rodada 29)

Código: `src/validation/backtest.py` · testes: `tests/test_r29_validacao.py` · relatório gerado:
`data/processed/validacao.json` (não versionado).

## 1. A pergunta

A nota que o laboratório daria a um jogador numa data **D**, usando **só o que existia antes de D**, antecipa como ele
jogou **depois de D**? E nas contratações: o que se sabia antes da transferência dizia algo sobre como foi no clube
novo?

## 2. Protocolo

**Holdout temporal, sem vazamento de futuro.**

| Passo | O que acontece |
|---|---|
| Estado em D | Atuações com data em `[D − janela, D)` (`player_games(..., until=D)`: `until` é exclusivo) → mesmo preparo do Scout (`aggregate` + `evaluate` de `src/scout/evaluation.py`): percentil na função e na competição, encolhido pelos minutos, levado ao nível da liga (`geral_entre_ligas`). A força dos adversários (PageRank) e o nível das ligas também saem só dessa janela. |
| Desempenho depois | Atuações em `[D, D + horizonte)`. Há dois alvos: **nota** (média FotMob/ESPN nos jogos com 20 min ou mais, pelo menos 3 jogos) e **produção** (percentil bruto da produção por 90 na função, na competição do período). |
| Quem entra | Pelo menos 900 min antes de D (com janela de 365 d) para ter nota e pelo menos 900 min depois para medir o desempenho. Quem jogou menos depois **não some**: fica fora da correlação de desempenho, mas é contado e entra numa correlação à parte com os **minutos depois**, todos incluídos (0 min = 0, porque não jogar é um fato). |
| Cortes | O padrão é 1º de julho de cada ano que tenha a janela inteira antes e o horizonte inteiro depois. Base curta: janela e horizonte reduzidos à metade do período, dito no relatório (`aviso`). |
| Homônimos | Um nome normalizado que joga por dois clubes diferentes com 3 dias ou menos de distância conta como duas pessoas e sai da conta, que registra quantos saíram (`homonimos_fora`). |

Baselines, cada um medido nas MESMAS linhas que o modelo (comparação pareada):

- **só valor de mercado**: o último valor do `tm_valores` publicado **antes** de D. Nome com dois ou mais cadastros
  fica fora. Sem `tm_valores` no lake, o relatório diz "indisponível" e o valor nunca vira zero;
- **só minutos** antes de D;
- **só a nota do ano anterior** (média FotMob/ESPN antes de D).

## 3. Métricas e por que essas

- **Spearman (ρ) e Kendall (τ)**: o Scout serve para ORDENAR jogadores, então o que importa é a ordem, não a escala.
  Kendall é mais conservador e robusto a empates.
- **IC 95% por bootstrap reamostrando JOGADORES** (semente fixa = 29, 500 reamostragens). Com vários cortes, o mesmo
  jogador aparece várias vezes. Reamostrar linhas daria intervalos falsamente estreitos.
- **Erro médio de colocação** em pontos percentuais: |colocação prevista − colocação real|, as duas em 0–100. Ao
  acaso, esse erro fica perto de 33,3.
- **Modelo − baseline**: diferença de ρ com bootstrap pareado. "Modelo melhor" só quando o IC fica todo acima de zero.
- **Calibração em faixas**: 5 faixas da nota e, em cada uma, a colocação média do desempenho depois. Um bom modelo dá
  uma escada crescente.
- **Status**: `inconclusivo (amostra pequena)` quando n < 30; `antecipa` quando o IC fica todo acima de zero;
  `inconclusivo (IC inclui zero)`; `contrário`.
- **Recortes**: por temporada (cada corte), por competição (a de mais minutos antes de D) e por função.

### Contratações (`transfers_backtest`)

- **Fonte**: `tm_transferencias` do lake quando existe. Sem ela, a mudança de clube é detectada pelos jogos: pelo menos
  3 jogos pelo clube A, depois o clube B, sem voltar a A dentro do horizonte.
- **Informação antes**: o estado no início do trimestre da transferência, que é anterior ou igual à data. Nada depois
  dela entra.
- **Resultado**: minutos no clube novo durante o horizonte (sempre medido, 0 incluído), nota lá (com 450 min ou mais) e
  "virou jogador" (900 min ou mais).
- **Exclusões, só quando não dá para medir, contadas por motivo**: `censurado` (a janela passa do fim da base),
  `sem_cobertura` (o clube novo não tem jogos na base no período), `identidade_nao_confirmada` (o jogador não tem jogos
  pelo clube antigo antes da data), `homonimos` e `sem_estado_antes`.
- **Poder preditivo de cada variável** (modelo, valor, minutos, nota anterior):
  - AUC de "virar jogador", com IC por bootstrap;
  - ρ com os minutos no clube novo, todos incluídos;
  - ρ com a nota no clube novo.
- **Erro da previsão**: colocação prevista × colocação real da nota no clube novo. O relatório nomeia no máximo os 10
  maiores erros.

### Drift

`distribution_drift` compara duas distribuições de notas:

- PSI, com as faixas tiradas dos decis da distribuição antiga (menos de 0,10 = estável; de 0,10 a 0,25 = moderado; 0,25
  ou mais = forte);
- KS;
- média, mediana, desvio e quantis.

O relatório aplica a comparação em dois lugares: entre o primeiro e o último corte, e entre as duas fotografias do Scout
mais novas (`scout_universe_v*.pkl`), quando existem.

## 4. Limites (honestos)

- O que se valida é a **nota de desempenho pelos jogos**. O overall oficial do Scout mistura reputação e valor de
  mercado **atuais**, âncoras escritas depois e elencos de hoje. Ele não pode ser reconstruído numa data passada sem
  vazamento e, por isso, não é validado aqui. Se a parte de desempenho antecipa e a de reputação não, isso é argumento
  para mudar os pesos, não prova sobre o overall.
- Idade e valor não entram na nota reconstruída: o cadastro guarda o de hoje.
- Identidade pelo nome normalizado, com homônimos excluídos por regra. Ainda pode sobrar ruído de homônimos que nunca
  jogaram em datas próximas.
- A detecção de transferências pelos jogos só vê quem entrou em campo pelo clube novo, o que é viés de sobrevivência.
  O caminho pelo Transfermarkt não tem esse viés, e o relatório diz qual fonte foi usada.
- Base do site: cerca de 1 GB. Os detalhes mais antigos saem (`publicar_nucleo.shrink_to`), e o histórico pode não ter
  dois anos. Nesse caso a janela fica reduzida e o relatório avisa.
- A nota FotMob/ESPN usada como alvo é a régua de uma fonte, não a "verdade". Por isso há também o alvo de produção.
- ESPN não publica nota de jogador. Jogos só da ESPN entram no alvo de produção, não no de nota.

## 5. Como rodar

```powershell
python -m src.validation.backtest                                   # cortes automáticos
python -m src.validation.backtest --cortes 2024-07-01,2025-07-01 --horizonte 365 --janela 365
python -m src.validation.backtest --drift data\processed\scout_universe_v31.pkl data\processed\scout_universe_v32.pkl
```

Na base real (GitHub Actions): Actions → **Site - diagnóstico de memória (manual)** → `validacao = sim`. Convém usar
`passos = nao` e `telas` vazio se o objetivo for só a validação. O resumo agregado aparece na página da execução.

## 6. Resultados

### 6.1 Primeira execução na base REAL (22/12/2026, GitHub Actions run 51034223310)

- **Base:** a base cheia do robô diário (`trabalho.db`, 4,9 GB aberta, jogos de 07/12/2023 a 21/12/2026). A
  primeira tentativa, com a base reduzida do site, deu "inconclusivo" por falta de histórico (run 51033532045).
- **Desenho:** um corte em 01/07/2025, 365 dias antes e 365 depois, bootstrap 300× reamostrando JOGADORES
  (semente 29). Ao todo 10.619 jogadores; 1.316.902 atuações lidas.

**Alvo 1: nota média FotMob/ESPN no ano seguinte** (jogos ≥ 20 min)

| previsor | ρ de Spearman [IC 95%] | n |
|---|---|---|
| nota do laboratório (só jogos antes do corte) | **0,288 [0,261; 0,312]** | 4.632 |
| só minutos antes | 0,175 [0,154; 0,196] | 7.094 |
| só a nota FotMob/ESPN do ano anterior | **0,447 [0,427; 0,468]** | 7.073 |
| só valor de mercado | indisponível (o pacote não leva `tm_valores`) | 0 |

**Alvo 2: produção por 90 na função no ano seguinte**

| previsor | ρ [IC 95%] | n |
|---|---|---|
| nota do laboratório | **0,332 [0,307; 0,360]** | 4.260 |
| só minutos antes | 0,067 [0,036; 0,094] | 5.036 |
| só a nota do ano anterior | 0,282 [0,254; 0,309] | 4.933 |

**Contratações** (mudança de clube detectada pelas escalações; o Transfermarkt não estava no pacote):
- 17.410 candidatas e 5.254 medidas. As exclusões estão contadas: 10.706 censuradas (janela além do fim da base),
  1.015 homônimos, 362 sem cobertura, 45 sem estado antes e 28 com identidade não confirmada.
- 57,8% viraram jogador no clube novo (900+ min); a mediana foi de 1.121 min. **Isto é um TETO, não a taxa real**: detectadas pelos jogos, as transferências só incluem quem entrou em campo pelo clube novo (viés de sobrevivência — auditoria r29; o relatório agora diz isso na `regra`).
- Erro de colocação da previsão: 28,7 pontos percentuais. O acaso daria 33,3.

**Leitura honesta:**
1. A nota do laboratório **antecipa** o futuro, com o IC 95% acima de zero nos dois alvos e em quase todas as
   ligas. Ela também parece **melhor que só minutos**, mas os ρ da tabela vêm de amostras diferentes (4.632 × 7.094);
   a afirmação só vale pela diferença PAREADA (`modelo_menos_baseline` no relatório), que não foi transcrita aqui
   (auditoria r29). Atenção: a nota do laboratório é a parte medida pelos jogos, NÃO o overall do Scout.
2. Para prever a **nota futura**, a própria **nota FotMob/ESPN do ano anterior é MELHOR** (diferença −0,16, com
   IC abaixo de zero). Isso é esperado, porque o alvo é medido na mesma régua. Mesmo assim, é um resultado
   negativo que precisa ficar registrado.
3. Para prever a **produção na função**, a nota do laboratório ganha por pouco (+0,04, IC [0,007; 0,069]).
4. Algumas ligas ficam com IC que inclui zero na nota: Bélgica, Suécia, Série B, Eredivisie e Noruega.
   Nelas a nota não está provada.
5. **Próximo passo, já indicado:** testar uma combinação (nota do laboratório + nota externa do ano anterior),
   validada no mesmo protocolo, antes de mexer no overall. Até lá o overall não muda.
6. Auditoria r29: a correlação "com os minutos depois, todos incluídos" contava como 0 min quem sumiu da base porque
   o TIME dele saiu da cobertura; agora esses ficam desconhecidos (`sem_cobertura_depois`). Os números desta seção
   são de antes da correção e precisam ser refeitos.
7. Também faltam: o baseline de valor de mercado (levar `tm_valores` ao pacote do robô), mais de um corte
   (01/01/2025 e 01/01/2026) e o drift entre fotografias, que pede duas fotografias guardadas.
