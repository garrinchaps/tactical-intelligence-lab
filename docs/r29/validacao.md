# Rodada 29 — Agente 05 (cientista de dados / validação estatística)

## Entregue

- `src/validation/backtest.py`: holdout temporal, estado antes do corte (`state_at`), desempenho depois
  (`outcome_after`), Spearman e Kendall com IC por bootstrap de jogadores, erro de colocação, baselines (valor de
  mercado ponto no tempo, minutos, nota anterior) com diferença pareada, calibração em faixas, recortes por temporada,
  competição e função, backtest de contratações (`transfers_backtest`), drift (`distribution_drift`,
  `snapshot_drift`), relatório JSON (`data/processed/validacao.json`) e resumo markdown só com números agregados.
- `src/scout/evaluation.py`: `player_games` e `opponent_strength` aceitam `since`/`until`, com `until` exclusivo. Sem
  esses argumentos o comportamento é o mesmo de antes.
- `scripts/validacao_backtest.py` e a entrada `validacao` (sim/nao) no `site-diagnostico.yml` (não disparada).
- `tests/test_r29_validacao.py`, com base sintética e 8 testes:
  - mexer no futuro não muda o estado no corte;
  - `until` é exclusivo;
  - bootstrap determinístico pela semente e reamostrado por jogador;
  - amostra pequena dá "inconclusivo";
  - baselines calculados, e o valor de mercado posterior ao corte não vaza;
  - contratação com 0 min no clube novo entra na conta;
  - drift.
- `docs/TIL_MODEL_VALIDATION.md` (protocolo, métricas, limites, como rodar).

## Decisões

- Valida a nota de desempenho pelos jogos, não o overall oficial. O overall usa valor e reputação de hoje e âncoras
  escritas depois, então reconstruí-lo numa data passada seria vazamento. Isso está dito no documento.
- O estado das transferências é tirado no início do trimestre da transferência, que é anterior à data. O custo é 1
  avaliação por trimestre, não 1 por transferência; o preço é perder até 3 meses de informação.
- Homônimos (dois clubes com 3 dias ou menos de distância) saem e são contados.

## Não feito / pendente

- Rodar na base real: depende de o dono disparar o workflow com `validacao = sim`.
- Nenhum resultado real até lá: "aguardando execução na base real".
- `tm_valores` e `tm_transferencias` são lidos do lake. Se o pacote do site não trouxer o lake, o baseline de valor fica
  "indisponível" e as contratações são detectadas pelos jogos, com viés de sobrevivência declarado.
