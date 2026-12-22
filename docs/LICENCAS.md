# Fontes e licenças — o que pode ir para onde (rodada 27y)

O laboratório junta várias fontes abertas de futebol. Elas **não** têm a mesma licença. Por isso há três lugares e
duas regras.

| Onde | Quem vê | O que leva |
|---|---|---|
| App no PC | só você | todas as fontes (uso pessoal, não comercial) |
| Site **privado** (perfil **B**, padrão) | só você, com senha | todas as fontes — o mesmo uso pessoal do PC, em outro computador |
| Site **público** (perfil **A**) | qualquer pessoa | só fontes de licença aberta, filtradas jogo a jogo |

**Regra 1.** O perfil B nunca fica aberto. O app no site se recusa a abrir sem `TIL_SENHA` (ou `TIL_CONTAS`) nos
Secrets. Além disso, o Streamlit deixa o app visível só para o seu e-mail. Senha não torna os dados redistribuíveis:
ela só garante que o uso continua pessoal.

**Regra 2.** O perfil A leva só fontes ALLOW ou ATTRIB:
- a base é cortada jogo a jogo pela fonte (`publicar_nucleo --perfil A`);
- nenhum arquivo derivado (Scout, réguas, lake) entra, porque eles misturam FotMob, ESPN e Transfermarkt;
- não há atualização diária pela FotMob/ESPN;
- um site configurado como público recusa instalar um pacote do perfil privado.

**Regra 3 (rodada 29, vitrine).** Com `TIL_VITRINE=1` o site B pode ficar aberto no Streamlit, mas só as páginas
públicas abrem sem login (Início, Academia, Cobertura, Demonstração). Elas não leem a base privada: leem
`public/vitrine_publica.json`, que leva CONTAGENS agregadas (fatos sobre a base, sem dado das partidas) e resultados
apenas de fontes ALLOW/ATTRIB. O arquivo é saneado ao gerar e ao ler (`src/tools/vitrine_publica.py`). Todo o resto
continua atrás da senha/contas. Valor inválido ou ausente de `TIL_VITRINE` = vitrine desligada.

## Tabela das fontes (`src/data_hub/license_policy.py`)

| Fonte | Licença | Nível | Site público? |
|---|---|---|---|
| openfootball | CC0 1.0 | ALLOW | sim |
| martj42 international results (`intl`) | CC0 1.0 | ALLOW | sim |
| Wyscout Public Dataset | CC BY 4.0 | ATTRIB | sim, com o crédito abaixo |
| StatsBomb Open Data | uso livre com crédito, termos próprios | HOLD | ainda não (falta conferir os termos para site) |
| API-Football | termos do plano | HOLD | não |
| football-data.org | termos do serviço | HOLD | não |
| BrazilianFootball / CBF | não declarada | HOLD | não |
| FotMob | uso pessoal, sem redistribuição | EXCLUDE | nunca |
| ESPN | uso pessoal, sem redistribuição | EXCLUDE | nunca |
| Transfermarkt (dcaribou) | termos do Transfermarkt | EXCLUDE | nunca |
| Understat | uso pessoal | EXCLUDE | nunca |
| football-data.co.uk | uso pessoal | EXCLUDE | nunca |
| open-matchday | não declarada | EXCLUDE | nunca |
| SkillCorner Open Data (rodada 29) | MIT (Copyright (c) 2020 SkillCorner) | ATTRIB | sim, com o crédito abaixo |
| Metrica Sports sample-data (não integrada) | não declarada | HOLD | não |
| OpenLigaDB (não integrada) | ODbL 1.0 | HOLD (fora da tabela) | não |

Uma fonte nova ou desconhecida entra como **HOLD**: fica de fora até alguém conferir os termos.

Crédito obrigatório do Wyscout: *Wyscout Public Dataset — Pappalardo et al., Scientific Data 6:236 (2019),
CC BY 4.0.* Crédito da SkillCorner (MIT exige manter o aviso): *Tracking: SkillCorner Open Data
(github.com/SkillCorner/opendata), MIT — Copyright (c) 2020 SkillCorner.* Os dois aparecem em Bastidores › Sistema › Fontes e licenças e na API (`attribution`).

## Onde cada regra está no código
- API: `/matches` e `/sources` filtram no `WHERE` e `/ai/*` devolve 404 para jogo de fonte barrada.
  `TIL_API_FONTES=todas` libera tudo, só para a API privada do dono.
- Base do site: `src/tools/publicar_nucleo.py` (`profile="A"`) e `src/tools/site_pacote.py` (`--perfil`, `perfil` no
  manifest, lista de artefatos vazia no A).
- Instalação no site: `src/tools/baixar_nucleo.py` recusa pacote B num site A.
- Trava: `src/ui/gate.py` (`site_requires_lock`).
- Tela: Bastidores › Sistema › "📜 Fontes e licenças".

## Para mudar uma fonte de HOLD para ALLOW
Leia os termos da fonte e registre o link e a data neste arquivo. Depois mude o nível em `POLICY` e rode
`python -m pytest -q tests/test_r27y_site_licenses.py tests/test_api_license_007.py`.
