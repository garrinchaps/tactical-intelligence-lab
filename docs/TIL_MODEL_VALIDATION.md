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

### 6.1 Execução na base REAL depois das correções da auditoria (22/12/2026, run 51042274938)

> **Superada pela 6.2.** Esta execução é de antes dos consertos da rodada 34: contava partidas de duas fontes em dobro, perdia a posição de metade das
> atuações, não abria o cadastro do Transfermarkt e usava só 300 sorteios. Fica como histórico.

- **Base:** a base cheia do robô diário (`trabalho.db`, 4,9 GB aberta, jogos de 07/12/2023 a 21/12/2026). A base
  reduzida do site deu "inconclusivo" por falta de histórico (run 51033532045).
- **Desenho:** um corte em 01/07/2025, 365 dias antes e 365 depois, bootstrap 300× reamostrando JOGADORES
  (semente 29). Ao todo 10.619 jogadores.
- **Correções aplicadas:** homônimos decididos SÓ pela janela antes do corte (1.241 fora). Quem ficou ambíguo só
  depois (549) saiu por "alvo não medível". Quem sumiu porque o time saiu da cobertura (279) ficou desconhecido,
  nunca 0 min.
- **Estabilidade:** a 1ª execução, antes das correções (run 51034223310), deu os mesmos ρ na 3ª casa. O resultado é
  estável.

Diferenças (modelo − baseline) são PAREADAS, nas mesmas linhas, com IC 95% por bootstrap.

**Alvo 1: nota média FotMob/ESPN no ano seguinte** (jogos ≥ 20 min)

| previsor | ρ de Spearman [IC 95%] | n | modelo − baseline (pareado) |
|---|---|---|---|
| nota do laboratório (só jogos antes do corte) | **0,288 [0,265; 0,313]** | 4.632 | — |
| só minutos antes | 0,175 [0,155; 0,198] | 7.094 | **+0,112 [0,086; 0,140]** modelo melhor |
| só a nota FotMob/ESPN do ano anterior | 0,447 [0,427; 0,467] | 7.073 | **−0,162 [−0,190; −0,137]** baseline melhor |
| só valor de mercado | indisponível nesta execução (o script não abria o cadastro, que estava no pacote; corrigido na rodada 34) | 0 | — |

**Alvo 2: produção por 90 na função no ano seguinte**

| previsor | ρ [IC 95%] | n | modelo − baseline (pareado) |
|---|---|---|---|
| nota do laboratório | **0,332 [0,302; 0,360]** | 4.258 | — |
| só minutos antes | 0,066 [0,037; 0,093] | 5.034 | **+0,273 [0,244; 0,303]** modelo melhor |
| só a nota do ano anterior | 0,282 [0,258; 0,309] | 4.931 | **+0,041 [0,012; 0,065]** modelo melhor |

**Contratações** (mudança de clube detectada pelas escalações; o cadastro do Transfermarkt não era aberto pelo script)
- 17.410 candidatas e 5.443 medidas.
- Exclusões contadas: 10.706 censuradas, 557 com alvo ambíguo depois, 378 sem cobertura, 252 homônimos antes,
  46 sem estado antes e 28 com identidade não confirmada.
- 58,1% "viraram jogador" (900+ min no clube novo). **É um TETO**, por viés de sobrevivência: pelos jogos só
  aparece quem entrou em campo.

| previsor | AUC "virou titular" (900+ min) [IC] | ρ minutos no clube novo | ρ nota no clube novo |
|---|---|---|---|
| nota do laboratório | 0,594 [0,575; 0,615] | 0,219 | 0,225 |
| só minutos antes | **0,639 [0,624; 0,653]** | **0,286** | 0,163 |
| só a nota do ano anterior | 0,591 [0,575; 0,607] | 0,210 | **0,299** |

Erro de colocação da previsão no clube novo: 28,7 pontos percentuais. O acaso daria 33,3.

**Leitura honesta**
1. A nota do laboratório **antecipa** o futuro: IC 95% acima de zero nos dois alvos e na maioria das ligas. Ela é
   a parte medida pelos jogos, NÃO o overall do Scout.
2. Ganha de "só minutos" com folga, e ganha por pouco da nota do ano anterior para prever a **produção na função**.
3. **Resultado negativo 1:** para prever a **nota futura**, a nota FotMob/ESPN do ano anterior é melhor. Isso é
   esperado, porque o alvo é medido na mesma régua, mas fica registrado.
4. **Resultado negativo 2:** para prever se o contratado **vira titular** no clube novo, os **minutos de antes**
   acertam mais (AUC 0,64) que a nota (0,59). Para o motor de contratações, isso pede que o hábito de ser titular
   entre como sinal próprio na viabilidade/risco. Fica na fila de calibração (roteiro mestre, item 1).
5. Em algumas ligas o IC da nota inclui zero: Bélgica, Suécia, Série B, Eredivisie e Noruega. Nelas a nota não
   está provada.
6. **Próximos passos:**
   - combinação nota do laboratório + nota externa do ano anterior, no mesmo protocolo (o overall não muda antes);
   - ~~baseline de valor de mercado~~ (feito na 6.2);
   - mais cortes (01/01/2025, 01/01/2026);
   - drift entre fotografias (pede duas fotografias guardadas).

### 6.2 Medição da rodada 34: base inteira, cadastro real e data exata (25/12/2026, run 51841776185, código `72be1ac`)

O detalhe (exclusões, contextos, portas dos motores, exemplos) está em [`RODADA_34_TERCEIRA_CONFERENCIA.md`](RODADA_34_TERCEIRA_CONFERENCIA.md), itens 1 e 6.

- **O que mudou no método:** a mesma partida em duas fontes conta uma vez; posições da ESPN lidas; contratações do cadastro do Transfermarkt, na data exata de
  cada uma; valor de mercado e idade da época na conta; intervalos da régua com 5.000 sorteios; correção de Holm nos contextos.
- **População:** 11.246 jogadores avaliados no corte de 01/07/2025; 7.600 com nota dos dois lados (eram 4.632 na 6.1).

| previsor | ρ com a nota dos jogos depois | ρ com a produção por 90 depois |
|---|---|---|
| nota do laboratório | 0,295 [0,277; 0,317] | **0,317** [0,294; 0,337] |
| nota externa do ano anterior | **0,444** [0,423; 0,464] | 0,293 [0,273; 0,311] |
| valor de mercado | 0,211 [0,190; 0,233] | 0,178 [0,155; 0,203] |
| minutos | 0,175 [0,153; 0,194] | 0,062 [0,040; 0,083] |

**Contratações reais** (2.833 medidas de 91.843; 62,7% viraram jogador do clube novo):

| previsor | AUC "virou jogador" |
|---|---|
| minutos | **0,640** [0,618; 0,661] |
| valor de mercado | 0,619 [0,598; 0,640] |
| nota do laboratório | 0,595 [0,572; 0,617] |
| nota externa | 0,596 [0,574; 0,617] |

**Resultados negativos, que continuam valendo:** a nota externa prevê melhor a nota futura e empata em produção por 90 (+0,021 [−0,001; 0,043]); minutos preveem melhor quem vira jogador; para goleiro não há prova de que a
nota antecipe a temporada seguinte (ρ 0,057 [−0,041; 0,145]); a régua do núcleo canônico não ganha da comparação por minutos (−1,8 pontos [−7,1; 3,6]).
