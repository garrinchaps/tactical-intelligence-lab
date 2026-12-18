"""Rodada 28p (Mesa #33, "política de exposição por rota"): a decisão de CADA rota da API, num lugar só.

Categorias:
- PUBLICA_SAUDE: sem dado do laboratório (liveness/readiness).
- PUBLICA_LICENCIADA: lê partidas, mas só de fontes ALLOW/ATTRIB (`license_policy.sql_filter`); fonte barrada = 404.
- PUBLICA_CALCULO: só calcula sobre o que o cliente mandou (nada da base sai).
- PESADA: usa a base e CPU; limite por origem e simultaneidade sempre; com TIL_API_PRIVADA=1 exige login (token
  JWT do Supabase). O padrão continua aberto porque o painel React ainda não envia o token — decisão do dono.
- LOGIN: sempre exige token.

`docs/API_POLITICA.md` é a versão para ler; o teste `tests/test_r28p_api_policy.py` confere que toda rota da API está
aqui e que as PESADAS respeitam TIL_API_PRIVADA.
"""

ROUTE_POLICY = {
    ("GET", "/healthz"): "PUBLICA_SAUDE",
    ("GET", "/readyz"): "PUBLICA_SAUDE",
    ("GET", "/api/v1/matches"): "PUBLICA_LICENCIADA",
    ("GET", "/api/v1/sources"): "PUBLICA_LICENCIADA",
    ("GET", "/api/v1/models"): "PUBLICA_CALCULO",
    ("POST", "/api/v1/ai/fuzzy/player"): "PUBLICA_CALCULO",
    ("POST", "/api/v1/ai/fuzzy/pressure"): "PUBLICA_CALCULO",
    ("POST", "/api/v1/ai/genetic/lineup"): "PESADA",
    ("POST", "/api/v1/ai/lab/ask"): "PESADA",
    ("GET", "/api/v1/matches/{match_id}/report"): "PESADA",
    ("GET", "/api/v1/me"): "LOGIN",
}
