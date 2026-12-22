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

**Aguardando execução na base real.** Até agora só a base sintética dos testes foi usada. Nela, a habilidade é
persistente e o modelo dá "antecipa", o que confirma que o mecanismo funciona. Isso não diz nada sobre os jogadores
reais.
