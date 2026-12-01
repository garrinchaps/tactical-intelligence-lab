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

## 2. Foco da apresentação: o Assistente

Mensagem central: apps de estatística têm números sem conversa; chats de IA genéricos têm conversa sem os dados do jogo.
O assistente junta os dois — conversa sobre o jogo a partir das estatísticas ou das coordenadas dos lances.
Falar "nos apps que pesquisamos, não encontramos" (não "não existe"): plataformas pagas de clubes não foram avaliadas.

### Números para decorar (assistente)

- Prova na final da Copa 2022, 32 perguntas NOVAS (fora do treino, rótulos definidos antes): respondeu com segurança 25;
  intenção certa 25/25; fatos conferidos 24/24 (autor e minuto dos gols, placar, pênaltis); 7 (22%) abaixo de 55% de
  confiança → não chutou; 2/2 perguntas sobre dado não medido (velocidade, distância) sem número inventado; 0,28 s mediano.
- A prova achou um erro real: os minutos dos gols saíam um a menos (o StatsBomb conta o minuto já decorrido). Corrigido.
- Entender a pergunta: rede própria 48/48 e Naive Bayes 47/48 na prova real (IC 95% para 48/48: 92,6%–100%).
- Redação: modelo de linguagem neural 49,1 × Kneser-Ney 57,5 de perplexidade.
- Cobertura: ~32 mil jogos com lances e ~64 mil com estatísticas.

### Prova extra (rodada 27q, se perguntarem)

- Croácia 1 x 1 Brasil (quartas da Copa 2022, lances StatsBomb): 297 perguntas do banco de treinador, 80,5% respondidas
  com segurança, 5/5 fatos certos (pênaltis 4 x 2, Neymar 106', Petković 117', Livaković), nenhum número físico
  inventado, 0,22 s. Banco de perguntas: rede própria acerta 44,5% do rótulo exato (60% entre os 2 primeiros) — os erros
  são temas vizinhos, e aí a resposta cobre os dois.
- Os números dos slides continuam os da prova original (limpa).

### Rede de perigo (um slide só)

- AUC: logística 0,648 · XGBoost 0,641 · rede própria 0,651 · acaso 0,500 — empate entre os modelos (IC da diferença cruza o zero).

## 3. Roteiro (≈ 7 min)

| # | Slide | Quem | Tempo |
|---|---|---|---|
| 1 | Capa | Matheus | 0:15 |
| 2 | O problema (números sem conversa × conversa sem números) | Matheus | 0:50 |
| 3 | A solução: como o assistente responde | Matheus | 0:50 |
| 4 | Uma resposta real (Mbappé, três gols) | Matheus | 0:40 |
| 5 | Resultado: entender e escrever | Pedro | 0:45 |
| 6 | Resultado: o assistente na prova | Pedro | 0:55 |
| 7 | Demonstração | Matheus | 1:15 |
| 8 | Rede de perigo (outra IA) | Pedro | 0:30 |
| 9 | Outras funcionalidades | Pedro | 0:30 |
| 10 | O que dá e o que não dá para concluir | Pedro | 0:35 |
| 11 | Conclusão | Pedro | 0:25 |

Slides 12 em diante são reserva (rede de perigo em detalhe, dados, revisão do artigo, perguntas prováveis).

## 4. Preparar a demonstração

1. No dia anterior, com o app fechado: `git pull` e `streamlit run app.py`.
2. Abrir a final da Copa 2022 (Argentina × França) uma vez, para ficar no cache.
3. Testar no Assistente: "por que o Mbappé marcou três vezes?", "onde a defesa da França mais sofreu?" e "qem fes os gols da argentina" (testadas na prova).
4. Gravar a tela (Win + Alt + R no Windows) por até 60 s fazendo os passos 2 e 3 — é o plano B.

## 5. Reproduzir o experimento

```
python scripts/seminario/1_dataset.py          # baixa a Copa 2022 do StatsBomb aberto (~2 min)
python scripts/seminario/2_validacao_cruzada.py  # 5 dobras + bootstrap (precisa de xgboost instalado)
python scripts/seminario/3_linguagem.py        # intenção e modelo de linguagem
python scripts/seminario/4_figuras.py          # figuras em docs/seminario/figuras
python scripts/seminario/5_avaliar_assistente.py  # prova do assistente na final da Copa 2022
python scripts/seminario/6_figura_assistente.py   # figura da prova
```

Resultados desta execução em `docs/seminario/resultados/`.
