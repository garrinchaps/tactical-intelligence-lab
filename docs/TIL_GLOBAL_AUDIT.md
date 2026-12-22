# TIL — Auditoria global (rodada 29, 22/12/2026)

## Estado inicial (Fase 0, conferido no GitHub)
- `main` em b022336. PR #50 (rodada 28v) aberto em rascunho, sem conflito, com CI verde no SHA 90c6c60.
- Merge normal na `main` em c249b09. Ramo `site` refeito (38b482a). Diagnóstico com a base real ok.
- Base real (dataset privado): 456.541 partidas reais (+7 simuladas de exemplo), 34.189 com lances e
  88.877 com estatísticas. A ESPN está atualizada até 21/12/2026. A FotMob está parada em 30/11/2026, porque a
  API foi fechada e não vamos contorná-la.

## Achados por gravidade (o que foi feito)

| Gravidade | Achado | Situação |
|---|---|---|
| Crítico | Votos 👍/👎 mexiam na ordem do Scout (opinião virando nota) | Corrigido (r29) |
| Crítico | Não havia prova de que as notas antecipam o futuro | Backtest na base real: antecipam (ρ ≈ 0,29–0,33), com 2 resultados negativos registrados |
| Alto | Recrutamento era ranking por nota, sem necessidade do clube nem custo | Motor novo (src/recruitment/) |
| Alto | O Recrutamento novo premiava amostra pequena | Achado pelo auditor e corrigido |
| Alto | Não dava para saber o que existe por liga e tipo de dado | Matriz de cobertura |
| Alto | Site público impossível com as licenças atuais | Vitrine + área com login |
| Médio | Fonte quebrada só era notada pelo usuário | Atuadores + vigia diário |
| Médio | Pós-jogo disperso; "como o rival reage atrás" sem resposta | Feito |
| Médio | Partidas simuladas somadas como reais na vitrine e no rival | Corrigido |
| Médio | Backtest com seleção pelo futuro (homônimos) e 0 min falso | Corrigido |

## Ainda fraco (aberto, honesto)
1. Pesos do índice de recrutamento são editoriais; a calibração pelas 5.443 contratações medidas é o próximo passo.
2. Salário, contrato e aceitação do jogador: sem fonte aberta, ficam "indeterminados".
3. Percentis não são ajustados pelo nível da liga.
4. A pré-seleção por overall pode deixar de fora especialistas da função. Agora isso é contado, mas não resolvido.
5. Os números físicos da SkillCorner são gravados sem a marca "estimativa" junto do valor.
6. O vigia diário só roda depois do merge na `main`.
7. A tela de Recrutamento não foi medida com a base de 19 GB do PC.
8. Sem agente nesta rodada: Assistente (07) e arquitetura (09). A paridade do React continua como casca.
