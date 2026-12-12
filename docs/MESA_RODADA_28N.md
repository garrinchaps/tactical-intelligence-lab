# Relatório para a Mesa — rodada 28n (12/12/2026)

O documento da Mesa não aceita edição pelo conector (canEdit=false). Este relatório fica no repositório.

## Achados do Issue #33 — situação
| Achado | Nível | Situação |
|---|---|---|
| FotMob deve falhar fechada por padrão | ALTO | Feito: `source_flags.fotmob_enabled` (só valores explícitos ligam), provider + autosync; testes |
| Estados do workflow diário | MÉDIO | Feito: PUBLISHED / NO_NEW_DATA / SKIPPED_MISSING_TOKEN (3) / FAILED (1) + resumo do job + `site_estado.json` |
| Testes React | MÉDIO | Não feito (o site em uso é o Streamlit; o React não é publicado) |
| Cronologia dos documentos | MÉDIO | CLAUDE.md §7 com datas por rodada |
| `/healthz` | BAIXO | Feito: "API respondeu (liveness)"; banco em `/readyz` |

## Backlog do produto (A–H)
- A (nota auditável): explicação por componente já existe (visão geral do jogador + `por_que_nota`).
- B (cobertura): elencos ESPN em 31 ligas + identidade pela ESPN (idade/país).
- E (MatchLab com/sem bola): `phase_structures` (variações do XI, bloco, escolas táticas), na identidade e no Assistente.
- Rankings continuam fora do menu, mas existem (regra da Mesa: até o Assistente ter paridade).
- C, D, F, G, H: sem mudança nesta rodada.
