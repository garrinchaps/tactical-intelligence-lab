# TIL — Registro do trabalho dos especialistas (rodada 29, 22/12/2026)

Registro real, sem tempo inventado. Cada especialista rodou como um agente de verdade, num worktree isolado criado a
partir da `main` (c249b09). A integração foi feita no ramo `claude/r29-integracao`.

| # | Especialista (agentes da missão) | Ramo | Commit | Testes novos | Relatório |
|---|---|---|---|---|---|
| 1 | Recrutamento, scouting por posição e mercado (01, 02, 14) | worktree-agent-a4c1… | b268a74 | 21 (`test_r29_recrutamento.py`) | docs/r29/recrutamento.md · docs/TIL_RECRUITMENT_ENGINE.md |
| 2 | Cientista de dados / validação (05) | worktree-agent-af6b… | 8c51c61 | 8 (`test_r29_validacao.py`) | docs/r29/validacao.md · docs/TIL_MODEL_VALIDATION.md |
| 3 | Engenharia de dados e fontes (06) | claude/r29-fontes | 4028690 | 14 (`test_r29_fontes.py`) | docs/r29/fontes.md · docs/TIL_DATA_SOURCE_REGISTRY.md |
| 4 | Infra/DevOps, autonomia e monitoramento (11) | worktree-agent-a124… | 263976c | 18 (`test_r29_ops.py`) | docs/r29/operacao.md · docs/TIL_AUTONOMY_AND_MONITORING.md |
| 5 | UX e segurança: vitrine pública (10, 12) | worktree-agent-ae62… | 7283c89 | 55 (`test_r29_vitrine.py`) | docs/r29/vitrine_seguranca.md · docs/TIL_SECURITY_AND_PRIVACY.md |
| 6 | Tático, partidas e performance (03, 04, 08) | worktree-agent-a5d6… | 77a48ac | 19 (`test_r29_tatico_carga.py`) | docs/r29/tatico_carga.md |
| 7 | Auditor adversarial (13) | auditoria | (ver docs/r29/auditoria.md) | — | docs/r29/auditoria.md |
| 8 | Direção de integração (16) + estratégia comercial (15) | claude/r29-integracao | 23e5e6b, c4bfd46, 2eaa16a, fc2d24d… | — | este arquivo · docs/TIL_COMMERCIAL_STRATEGY.md |

Os especialistas 07 (IA/Assistente) e 09 (arquitetura) não tiveram agente próprio nesta rodada. O Assistente já
passou pela rodada 28v (verificador do texto final). A arquitetura ficou com o integrador.

## Linha do tempo real
1. **Fase 0:** estado conferido no GitHub. O PR #50 estava limpo, com CI verde no SHA 90c6c60 e a `main` como
   ancestral. Merge normal na `main` em c249b09, com autorização da missão. O ramo `site` foi refeito
   (`site-branch.yml`) e o diagnóstico com a base real passou (run 50992981163).
2. **Especialistas:** os 6 foram lançados em paralelo. Todos pararam no limite de uso de 5 h e foram retomados
   depois do reinício.
3. **Validação na base real:** pelo `site-diagnostico.yml`.
   - A 1ª execução usou a base do site e deu "inconclusivo" (run 51033532045).
   - O integrador apontou para a base cheia. A 2ª execução deu resultados (run 51034223310).
4. **Arquivo público da vitrine:** gerado na base real (run 51038681023) e conferido. Só tem contagens e 30
   resultados intl/CC0.
5. **Encerramento:** suíte inteira no ramo integrado e auditoria adversarial.

## Incidentes
- **Limite de uso:** todos os agentes pararam ao mesmo tempo e o trabalho ficou salvo nos worktrees.
- **Disputa de CPU:** com 5–6 suítes rodando juntas, um teste antigo ficou travado por mais de 10 min.
  Resolvido com `OMP_NUM_THREADS=1`.
- **Navegador:** o Playwright não achou o navegador padrão em um worktree. A captura usou o executável em
  `/opt/pw-browsers`.
