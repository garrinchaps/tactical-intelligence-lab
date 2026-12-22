# TIL — Roteiro mestre (atualizado na rodada 29, 22/12/2026)

O norte: o TIL deve ser conhecido por **tomar decisões futebolísticas melhores, explicar por que e dizer quando não
sabe**, e não por ter milhares de estatísticas.

## Onde estamos (com evidência)

| Área | Estado | Evidência |
|---|---|---|
| Motor de contratações (necessidade → 4 dimensões → índice → alternativas) | **Feito, pesos editoriais** | src/recruitment/, docs/TIL_RECRUITMENT_ENGINE.md, 21 testes |
| Votos 👍/👎 fora da nota e da ordem | **Feito** | engine.apply_votes, test_r29_recrutamento.py |
| A nota antecipa o futuro? | **Sim, moderado** (ρ 0,29–0,33). A nota externa do ano anterior prevê melhor a nota futura | docs/TIL_MODEL_VALIDATION.md §6.1 (run 51034223310) |
| Cobertura mensurável (fonte × competição × temporada × tipo) | **Feito** | src/data_hub/coverage_matrix.py |
| Proveniência por número | **Feito** em 2 telas | src/data_hub/provenance.py |
| Tracking aberto | **SkillCorner (10 jogos, MIT)** | src/data_hub/sources/skillcorner.py |
| Autonomia (níveis 1–3, disjuntor, vigia diário) | **Feito; o vigia roda depois do merge** | src/ops/, til-vigia.yml |
| Vitrine pública sem login + área autenticada | **Feito; falta o dono ligar** | src/ui/vitrine.py, docs/PUBLICAR_SITE.md |
| Carga em 5 camadas, pós-jogo, perfil do rival | **Feito** | src/squad/load.py, src/analytics/postmatch.py, opponent_profile.py |
| Assistente com verificação do texto final | Feito na 28v | docs/MESA_RODADA_28V.md |

## Próximas prioridades (ordem por impacto ÷ esforço)

1. **Calibrar o recrutamento com o histórico.** O backtest já mede 5.254 contratações reais. Próximo passo: medir
   quais dimensões anteciparam "virou titular no clube novo" e trocar os pesos editoriais por pesos validados fora
   da amostra.
2. **Combinação da nota.** Testar nota do laboratório + nota externa do ano anterior no mesmo protocolo. O overall
   só muda se a combinação ganhar com IC acima de zero.
3. **Valor de mercado no pacote do robô** (`tm_valores`/`tm_transferencias`), para ter o baseline "só valor" e as
   transferências registradas, em vez das detectadas pelos jogos.
4. **Ligar a vitrine** (passos do dono em docs/PUBLICAR_SITE.md) e medir no celular real.
5. **Contratos e salários:** não há fonte aberta. Continuam "indeterminados". Integração só com licença.
6. **Modelos por posição com dados de evento:** VAEP/OBV a partir dos lances (StatsBomb/Wyscout/ESPN Opta) para
   meias e zagueiros, onde a nota atual é mais fraca. Ver os ρ por liga no backtest.
7. **Produto "traga seus dados":** importador CSV/StatsBomb do cliente (docs/TIL_COMMERCIAL_STRATEGY.md).
8. **Inovações** (Parte 16 da missão), na ordem de viabilidade:
   - Explainability Engine (a decomposição do Recrutamento já é a base);
   - Squad Future Simulator (envelhecimento + saídas, com o elenco e as idades que já existem);
   - Hidden Talent (ligas com ρ alto no backtest e preço baixo);
   - Counterfactual Engine (usa o backtest).
   Digital Twin e Compatibility Graph dependem de tracking que não temos em escala.

## O que NÃO prometemos
- Previsão de lesão: não existe método validado com os dados que temos.
- Aceitação do jogador e salário: não temos evidência; aparecem como "indeterminado".
- "Plataforma mundial com cobertura completa": a matriz de cobertura mostra a verdade de cada liga.
