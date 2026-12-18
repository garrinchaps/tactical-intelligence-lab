# Status da migração

Atualizado em 18/12/2026 (rodada 28p). A versão de 17/11/2026 descrevia a Fase 0 e ficou velha; o histórico completo
das rodadas está em `CLAUDE.md` §7.

## Onde o produto está

| Área | Estado real | Evidência |
|---|---|---|
| App de referência | **Streamlit (`app.py`)** — é ele que o usuário usa no PC e no site | `streamlit run app.py`; site = branch `site` |
| Código oficial | `main` (desde a rodada 27y); o PC usa `git checkout main` + `git pull` | PRs #29–#37 integrados com CI verde |
| Testes | ~1.000 testes (`python -m pytest -q`) + prova fixa do Assistente (232 perguntas) | `full-regression.yml` em Python 3.11 e 3.13 |
| Data Hub | SQLite em WAL, migração uma vez por processo, catálogo em memória | `src/data_hub/db.py` |
| Fontes vivas | ESPN (site + API core Opta), Transfermarkt, bases históricas locais | FotMob fechou (HTTP 401) e fica desligada |
| Site sem o PC | Streamlit Community Cloud + dataset privado no Hugging Face + robô diário no GitHub Actions | `docs/PUBLICAR_SITE.md` (guia canônico) |
| Licenças | perfil B (privado, só o dono) por padrão; perfil A (público) só com fontes ALLOW/ATTRIB | `docs/LICENCAS.md`, `src/data_hub/license_policy.py` |
| API (FastAPI) | só leitura; licença por fonte; limite por origem; política por rota | `docs/API_POLITICA.md`, `apps/api/policy.py` |
| Painel React (`apps/web`) | **casca**: saúde da API, lista de partidas, Assistente, relatório e escalação genética de exemplo. Não tem paridade com o Streamlit | `npm run build` no CI (`web-build`) |
| Frescor/cobertura | estado de cada execução do robô + manifesto por fonte/competição | resumo do GitHub Actions, `site_estado.json` |

## O que NÃO está feito (honesto)

- Paridade do painel React com o Streamlit: não começou. Decisão registrada: um núcleo de dados e IA com telas
  modulares; o Streamlit continua sendo a referência até alguém especificar a migração tela a tela.
- Login obrigatório na API (`TIL_API_PRIVADA=1`) não é o padrão, porque o painel React ainda não envia o token.
  Mudar isso é decisão do dono.
- Supabase: só o login (JWKS). As tabelas `public.matches/events/tactical_diagnostics_log` estão vazias e o app não as
  usa. Ligar RLS é recomendação da Mesa ao dono, não feita por código.
- Estaduais além de SP/RJ/MG/RS, Série D, feminino e base dependem de fontes que não temos abertas.
