# Rodada 28v — resposta às seções 19 e 20 da Mesa e ao Issue #33 (22/12/2026)

Ramo: `claude/r28v-integracao`, PR #50 em rascunho. **Nada foi juntado à `main` e nada foi publicado.**
O ramo reúne a `main` (b022336), os PRs #43–#49 e o trabalho de 8 especialistas, cada um num worktree isolado, mais um revisor crítico independente.
Os relatórios completos, com evidência arquivo:linha, teste que falha antes e passa depois, riscos e decisões do dono, estão em `docs/r28v/`:

| Área | Relatório | Tickets |
|---|---|---|
| Pré-jogo, previsão, carga | `prejogo.md` | FUT-066…075, MODEL-085, FIX-101 |
| Scout | `scout.md` | SCOUT-076…079, 086, 096, 097 |
| Assistente e verificador | `assistente.md` | AI-091, AI-092, GUARD-093, AI-094 |
| Segurança, contas, API | `seguranca.md` | SEC-089, SEC-090, SEC-082, API-109 |
| Dados | `dados.md` | DATA-095, SQUAD-098/099, ID-100, DATA-102, DATA-080/081 |
| Tático (Barcelona × Espanyol) | `tatico.md` | UX-088, VULN-089…096, DATA-097, MODEL-098, PLAN-099 |
| React | `react.md` | REACT-103…108 |
| Operação | `operacao.md` | OPS-088, OPS-110, PERF-111, POSTHOG-112/113, OPS-114, OPS-119 |
| Revisão crítica | `revisao_critica.md` | todos |

Atenção: os números da seção 20 se repetem entre as duas partes (TIL-UX-088 × TIL-OPS-088, TIL-VULN-089 × TIL-SEC-089…).
Por isso os relatórios sempre citam o prefixo completo.

## Vereditos (resumo)

**Confirmadas e corrigidas**
- FUT-066, 067, 069, 070/085, 071, 072, 073, 074; FIX-101
- SCOUT-076, 077, 078, 079, 096, 097
- AI-091, 092, 094
- SEC-089, 090, 082 (o defeito estava no teste, não no gate); API-109
- DATA-095, 102, 080/081; SQUAD-098, 099
- VULN-089…096, DATA-097, MODEL-098, UX-088
- REACT-103, 104, 106, 107, 108
- OPS-110, PERF-111, POSTHOG-112, OPS-119

**Parciais**
- FUT-068: só o rótulo; minutos pela seleção não entram.
- FUT-075: falta o diagrama por liga (047b).
- GUARD-093: ainda não confere de quem é o número (time, jogador, período).
- PLAN-099.
- REACT-105: o #43 já tinha rotulado.
- ID-100: mapa feito; só o `lab_rating` foi corrigido.
- OPS-088: monitor feito; causa do erro de 22/12 não achada.
- POSTHOG-113: painéis só propostos, sem chave.
- SCOUT-086: script pronto, rodado só em dados sintéticos.

**Não atacadas nesta rodada**
- ACCESS-087, ARCH-118
- QA-120, 121, 122
- UX-084, 115, 116, 117

## O 503 do site (TIL-OPS-088)

O diagnóstico com a base REAL no GitHub Actions (`site-diagnostico.yml`, 22/12, branch `site` = b022336) abriu todas as telas.
Assistente, Buscar, Comparar, Escalação e Scout levaram ~1,6 s cada, com pico de 1.749 MB, abaixo do limite de ~2.700 MB.

O endereço público responde 303 para `/-/login` do próprio Streamlit Cloud: o app está como PRIVADO na conta do Streamlit (o `docs/PUBLICAR_SITE.md` manda isso).
Por isso o robô que mantém o site acordado só chega ao login.
Não é defeito do código. A decisão de manter privado ou público é do dono.

## Achados do revisor crítico e o que foi feito

1. Teste do React instável (falhava em 3 de 4 execuções; o mesmo clique se perdia na tela real).
   Corrigido com a partida corrente derivada sem esperar o efeito: 6 de 6 execuções verdes.
2. Mesmo jogo duas vezes nos próximos jogos quando o rival tem outra grafia ("FC Cologne" × "1. FC Köln").
   Corrigido com os apelidos aprendidos (`team_alias`), com teste.
3. Voto 👍/👎 dava nota a quem não tinha nota (`fillna(0) + voto`).
   Corrigido: sem nota continua sem nota, com teste.
4. Telemetria não conhecia os estados `parcial`/`degradado` do verificador. Corrigido.
5. Quadro da nota da indicação quebrava com valor vazio. Corrigido: agora mostra "—".
6. Teste de boot do site instável no CI (Python 3.11): o registro do erro rodava antes de marcar "pronto".
   Corrigido: o estado é marcado primeiro e o prazo do teste ficou maior.
7. CLAUDE.md desatualizado (contagem, `weight_sensitivity`, nota 40). Corrigido.
8. (Achado no CI, existia antes da rodada.) Com o preparo da base do site em erro, a tela recomeçava o preparo sozinha a cada recarga.
   O erro virava "preparando…" e o botão "Tentar de novo" não fazia diferença. Corrigido: a tela mostra o erro e só tenta de novo pelo botão.

**Resultado final:** 1.359 testes verdes aqui; CI verde no `6ab9e11` (Python 3.11, Python 3.13 e React, duas execuções cada); prova fixa do Assistente 232/232.

Ficam abertos:
- `build_simulation` com `fillna(45)` no Scout;
- "não comparável" nunca gravado pela tela da partida;
- `drop_played` sem olhar a categoria;
- equivalências de nome de competição em `_comp_compatible`;
- testes que só conferem o texto do código (lista no relatório do revisor).

## Decisões do dono (Matheus)

1. Juntar o PR #50 à `main` e refazer o site (`site-branch.yml`).
2. Site privado ou público no Streamlit Cloud.
3. API: quais papéis veem as fontes privadas; se continua aberta por padrão (`TIL_API_PRIVADA=0`).
4. Scout: cortar a nota em 100 depois dos votos; mostrar a sensibilidade completa no dossiê.
5. Verificador: o estado "parcial" deve mostrar aviso ou passar calado.
6. FotMob: tratar omissão como zero depois de conferir com uma resposta real.
7. React: demonstrações ficam, viram simulador ou saem.
