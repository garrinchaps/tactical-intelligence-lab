# TIL — Prontidão para publicar (rodada 29, 22/12/2026)

> A decisão mais recente (26/12/2026) está em [`MISSAO_FINAL_ENTREGA.md`](MISSAO_FINAL_ENTREGA.md). Este arquivo é da rodada 29.

Critérios da Parte 15.3 da missão, conferidos um por um. "Comprovado" = tem evidência que dá para repetir.

| Critério | Estado | Evidência |
|---|---|---|
| Sem falha crítica conhecida | ✅ | auditoria adversarial: 7 falhas achadas e corrigidas (docs/r29/auditoria.md) |
| CI verde | ✅ | PR #51: full-regression 3.11/3.13 + Build web |
| Suíte local | ✅ | 1.505 passed (`-W error::pandas.errors.Pandas4Warning`) |
| Prova fixa do Assistente | ✅ | 232/232 |
| React | ✅ | 42/42 |
| Base carrega no site | ✅ | site-diagnostico: runs 50992981163 (c249b09) e 51042274938 |
| Não expõe dado privado | ✅ no perfil atual | site privado (perfil B, senha). A vitrine só lê `public/vitrine_publica.json`: contagens + 30 resultados intl/CC0 (conferido) |
| Dado fictício como real | ✅ | a vitrine e o perfil do rival tiram as partidas simuladas (auditoria r29) |
| Autenticação | ✅ | test_r29_vitrine.py roda o app.py real pelo AppTest (55 testes) |
| Navegação principal | ✅ | diagnóstico abre buscar/scout sem erro |

## Site público: o que falta e QUEM faz

O código está pronto. A vitrine vem desligada por padrão, e ligá-la é uma decisão do dono:

1. Em share.streamlit.io › app › Settings › Secrets, acrescentar `TIL_VITRINE = "1"` e manter `TIL_SENHA`
   (ou `TIL_CONTAS`).
2. Em Settings › Sharing, marcar "This app is public". Hoje o endereço responde 303 para o login do Streamlit,
   ou seja, o app é privado na conta.
3. Opcional: `TIL_VITRINE_CONTATO = "seu e-mail ou formulário"` para o botão "pedir acesso".

O site só deve ser chamado de "público" depois que um visitante sem conta abrir o endereço e vir a página
Início. Isso não foi comprovado daqui.

## O que NÃO pode ir para a parte pública (licenças)
ESPN, FotMob e Transfermarkt (EXCLUDE). StatsBomb e football-data (HOLD) só com revisão.
Detalhes em docs/LICENCAS.md e docs/TIL_DATA_SOURCE_REGISTRY.md.
