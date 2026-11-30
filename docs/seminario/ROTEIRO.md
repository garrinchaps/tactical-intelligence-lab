# Seminário Final — Introdução à IA (CEFET-MG 2026/2)

Apresentação em 02/12/2026 · 5 a 7 minutos + 3 de arguição · Matheus Pimenta Silva e Pedro Lucas Magnani.

## 1. O que o enunciado pede × o que temos

| Exigência | Situação |
|---|---|
| Protótipo funcional, problema concreto (classificação etc.) | ✅ Perigo da posse (binária) + intenção da pergunta (23 classes) + geração de texto |
| Ciclo completo: problema, dados, modelo, avaliação, análise crítica | ✅ no repositório; ⚠️ no artigo faltou a divisão dos dados e os hiperparâmetros |
| Abordagem I (implementação própria) / II (bibliotecas) | ✅ as duas: redes em NumPy + scikit-learn/XGBoost |
| Artigo IEEE 4–6 páginas | conferir no PDF entregue |
| Resumo, Introdução, Materiais e métodos, Resultados, Discussão, Referências | ✅ seções presentes |
| Divisão treino/validação/teste e parâmetros | ⚠️ o artigo diz "não discriminados"; na verdade: GroupKFold por partida, k = 5, hiperparâmetros fixos (slide 5) |
| Métricas adequadas + ≥ 2 figuras/tabelas (matriz de confusão, curva, referência) | ⚠️ o artigo tem 2 tabelas, mas nenhuma figura de resultado; os slides trazem ROC, IC, matriz de confusão e curvas |
| ≥ 5 referências, ≥ 2 artigos científicos | ✅ 6 referências, 4 científicas |
| Código em repositório com link aberto | ⚠️ o link no fim da Introdução está quebrado ("github.garrinchaps…"); confirmar que o repositório está público |
| Formatação pedida no enunciado: 1ª tabela intitulada "Quadro comparativo de desempenho" e Discussão terminando com "Análise revisada pelos autores." | ❌ o artigo entregue não segue (a 1ª tabela é "TABELA I — Desempenho dos Modelos…" e a Discussão termina de outro jeito) |
| Slides em PDF no SIGAA até 24/11 | conferir se foram enviados; se não, falar com o professor |
| Demonstração ao vivo ou vídeo | gravar vídeo de 60 s como plano B |

### Pontos do artigo que mudaram com a conferência

1. **A linha "XGBoost 0,644" não era XGBoost.** O relatório do próprio repositório (`models/evaluation/protocol_report.md`) registra "substituto (xgboost indisponível no ambiente)". Refeito com XGBoost 3.4.1: **0,641 ± 0,004**.
2. **"Superaram com margem estatística"** vale contra o acaso. Entre os modelos é **empate**: a diferença rede − logística é +0,0045 com IC 95% [−0,003; +0,012].
3. **"Elimina com eficácia as alucinações"** não foi medido. O Guard confere a origem de cada número, não se ele foi atribuído à métrica certa.
4. **Gemini** hoje é opcional (desligado por padrão); o texto padrão sai do motor próprio.
5. **NLP "TF-IDF + MLP"** hoje é Naive Bayes + rede própria em NumPy (hashing de palavras e letras), com prova real de 48 perguntas.

Os slides usam os números revisados; o slide de reserva "O que conferimos e corrigimos" explica a diferença se o professor comparar com o artigo.

## 2. Números para decorar

- 64 jogos · 116.771 ações · 13,8% positivas · 15 variáveis · GroupKFold por partida, k = 5.
- AUC (média ± desvio das dobras): logística 0,648 ± 0,012 · XGBoost 0,641 ± 0,004 · rede própria 0,651 ± 0,007 · acaso 0,500.
- Rede − logística: +0,0045, IC 95% [−0,003; +0,012] → empate. Bootstrap de 1.000 reamostragens dos jogos.
- Matriz de confusão da rede (limiar 13,8%): sensibilidade 57%, precisão 21%, acurácia 64% × 86% de "sempre não".
- Intenção: rede própria 48/48 e Naive Bayes 47/48 na prova real (IC de Wilson 95% para 48/48: 92,6%–100%).
- Linguagem neural: perplexidade 49,1 × Kneser-Ney 57,5 (validação, mesmo corte).

## 3. Roteiro (≈ 7 min)

| # | Slide | Quem | Tempo | Fundamento a falar |
|---|---|---|---|---|
| 1 | Capa | Matheus | 0:15 | — |
| 2 | O problema | Matheus | 0:40 | Classificação binária × multiclasse; limitação de LLM sem ancoragem |
| 3 | Dados | Matheus | 0:40 | Dado aberto, rótulo por posse, classes desbalanceadas |
| 4 | Arquitetura | Matheus | 0:35 | Pipeline em 5 etapas; Guard |
| 5 | Modelos e protocolo | Pedro | 0:45 | Referências (acaso e logística), MLP, validação por grupo (vazamento) |
| 6 | ROC | Pedro | 0:40 | AUC = probabilidade de ordenar certo um positivo acima de um negativo |
| 7 | Teste estatístico | Pedro | 0:40 | Bootstrap pareado por partida; IC cruzando zero = empate |
| 8 | Matriz de confusão | Pedro | 0:40 | Paradoxo da acurácia; sensibilidade × precisão; erro típico |
| 9 | Linguagem | Matheus | 0:45 | Prova separada do treino; perplexidade |
| 10 | Demonstração | Matheus | 1:30 | Ao vivo ou vídeo |
| 11 | Limitações | Pedro | 0:40 | O que dá e o que não dá para concluir |
| 12 | Conclusão | Pedro | 0:30 | Ciclo completo; próximos passos |

As falas completas estão nas notas de cada slide. Slides 13–15 são reserva para a arguição.

## 4. Preparar a demonstração

1. No dia anterior, com o app fechado: `git pull` e `streamlit run app.py`.
2. Abrir a final da Copa 2022 (Argentina × França) uma vez, para ficar no cache.
3. Testar no Assistente: "por que a Argentina foi campeã?" e "quem criou mais perigo?".
4. Gravar a tela (Win + Alt + R no Windows) por até 60 s fazendo os passos 2 e 3 — é o plano B.

## 5. Reproduzir o experimento

```
python scripts/seminario/1_dataset.py          # baixa a Copa 2022 do StatsBomb aberto (~2 min)
python scripts/seminario/2_validacao_cruzada.py  # 5 dobras + bootstrap (precisa de xgboost instalado)
python scripts/seminario/3_linguagem.py        # intenção e modelo de linguagem
python scripts/seminario/4_figuras.py          # figuras em docs/seminario/figuras
```

Resultados desta execução em `docs/seminario/resultados/`.
