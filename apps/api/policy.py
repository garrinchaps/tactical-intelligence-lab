"""Rodada 28p (Mesa #33, "política de exposição por rota"): a decisão de CADA rota da API, num lugar só.

Categorias:
- PUBLICA_SAUDE: sem dado do laboratório (liveness/readiness).
- PUBLICA_LICENCIADA: lê partidas, mas só de fontes ALLOW/ATTRIB (`license_policy.sql_filter`); fonte barrada = 404.
- PUBLICA_CALCULO: só calcula sobre o que o cliente mandou (nada da base sai).
- PESADA: usa a base e CPU; limite por origem e simultaneidade sempre; com TIL_API_PRIVADA=1 exige login (token
  JWT do Supabase). O padrão continua aberto porque o painel React ainda não envia o token — decisão do dono.
- LOGIN: sempre exige token.

Rodada 28v (TIL-SEC-089): a política deixou de ser só uma tabela — `decide()` é a ÚNICA regra que diz se a rota pede
login e qual papel, e o app aplica `decide()` em TODA rota por uma dependência global (`apps/api/main.py::_guard`).
* `TIL_API_FONTES=todas` (fontes privadas na resposta) ⇒ login OBRIGATÓRIO em toda rota que lê a base
  (PUBLICA_LICENCIADA e PESADA), com papel em `PRIVATE_ROLES` (dono/analista), com ou sem TIL_API_PRIVADA.
* `todas` sem autenticação configurada (SUPABASE_URL vazio) ⇒ a API NÃO SOBE (`create_app` levanta erro) e, se a
  configuração mudar com o processo no ar, /readyz responde 503 e as rotas de dados respondem 503 — nunca abertas.
* Rota que não está em ROUTE_POLICY ⇒ recusada (403) — falha fechada também para rota nova esquecida.

`docs/API_POLITICA.md` é a versão para ler; o teste `tests/test_r28p_api_policy.py` confere que toda rota da API está
aqui e que as PESADAS respeitam TIL_API_PRIVADA; `tests/test_r28v_seguranca.py` confere as combinações de ambiente.
"""
from __future__ import annotations

import os
from typing import FrozenSet, Optional, Tuple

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

# Categorias que leem a base do laboratório (podem revelar existência, placar, metadado ou derivado de uma fonte).
READS_DATA = frozenset({"PUBLICA_LICENCIADA", "PESADA"})
ALL_ROLES: FrozenSet[str] = frozenset({"admin", "analista", "usuario"})


def _on(name: str) -> bool:
    return os.getenv(name, "0").strip().lower() in ("1", "true", "sim", "yes")


def private_roles() -> FrozenSet[str]:
    """Papéis (app_metadata.role do Supabase, que só o servidor grava) que podem ver fontes PRIVADAS.
    Padrão: admin e analista. `usuario` (qualquer conta criada) nunca vê fonte privada. Valor inválido = padrão."""
    raw = {x.strip().lower() for x in os.getenv("TIL_API_PAPEIS_PRIVADOS", "admin,analista").split(",") if x.strip()}
    roles = frozenset(raw & ALL_ROLES)
    return roles or frozenset({"admin", "analista"})


def auth_configured() -> bool:
    """A API sabe validar um token? (endereço do Supabase para buscar as chaves públicas)."""
    return bool(os.getenv("SUPABASE_URL", "").strip())


def _sources_all() -> bool:
    from src.data_hub import license_policy as lic

    return lic.mode() == "todas"


def config_problem() -> Optional[str]:
    """Combinação insegura do ambiente (texto curto, sem valor de variável nenhuma) ou None."""
    if _sources_all() and not auth_configured():
        return ("TIL_API_FONTES=todas expõe fontes privadas e a autenticação não está configurada "
                "(SUPABASE_URL vazio): a API não abre assim.")
    return None


def decide(category: Optional[str]) -> Tuple[bool, Optional[FrozenSet[str]]]:
    """(exige login?, papéis aceitos ou None = qualquer papel autenticado). Categoria desconhecida → ValueError."""
    if category not in set(ROUTE_POLICY.values()):
        raise ValueError("rota sem decisão de exposição")
    if category == "LOGIN":
        return True, None
    if category in READS_DATA and _sources_all():
        return True, private_roles()
    if category == "PESADA" and _on("TIL_API_PRIVADA"):
        return True, None
    return False, None
