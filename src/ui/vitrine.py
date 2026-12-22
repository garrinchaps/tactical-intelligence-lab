"""Rodada 29 — VITRINE PÚBLICA + ÁREA AUTENTICADA no mesmo app.

`TIL_VITRINE=1` (variável de ambiente ou segredo do Streamlit; padrão DESLIGADA): quem chega pelo link sem login vê
SÓ as páginas públicas — Início institucional, Academia (metodologia e glossário), Cobertura (contagens agregadas)
e Demonstração (só fontes ALLOW/ATTRIB da `license_policy`). Todo o resto (Assistente, Busca, Scout, Escalação,
Comparar, jogos, Dados & Fontes, Bastidores) passa pelo gate de sempre (`gate.require`: senha ou contas).

Falha FECHADA:
* valor ausente, vazio ou que não seja um "sim" reconhecido (1/true/sim/yes/on) = vitrine desligada = tudo atrás da
  senha, exatamente como antes;
* qualquer erro ao decidir a rota = rota "app" (o gate decide);
* página pública NUNCA chama `prefetch`/`first_run_gate`/pré-aquecimento: a vitrine funciona SEM a base privada
  (lê só `public/vitrine_publica.json`, ver `src/tools/vitrine_publica.py`).
"""
from __future__ import annotations

import logging
import os

LOG = logging.getLogger("til.vitrine")

PUBLIC_PATHS = ("inicio", "academia", "cobertura", "demonstracao")
LOGIN_PATH = "entrar"
_ON = {"1", "true", "sim", "yes", "on"}
_OFF = {"", "0", "false", "nao", "não", "no", "off"}


def setting() -> str:
    v = os.getenv("TIL_VITRINE")
    if v is None:
        try:
            import streamlit as st

            v = str(st.secrets.get("TIL_VITRINE", "") or "")
        except Exception:                                 # noqa: BLE001 — sem secrets = desligada
            v = ""
    return str(v).strip().lower()


def config_state() -> str:
    """'ligada' | 'desligada' | 'invalida' (inválida comporta-se como desligada)."""
    v = setting()
    if v in _ON:
        return "ligada"
    return "desligada" if v in _OFF else "invalida"


def enabled() -> bool:
    st_ = config_state()
    if st_ == "invalida":
        LOG.warning("TIL_VITRINE com valor não reconhecido: vitrine desligada (falha fechada)")
    return st_ == "ligada"


def route(path: str, query_v, anonymous: bool, on: bool) -> str:
    """Decide o que a requisição vê: 'publica' (página da vitrine, sem base), 'login' (gate com aviso de área restrita)
    ou 'app' (fluxo normal, que passa pelo gate). Função pura — testada sem Streamlit."""
    try:
        if not on or not anonymous:
            return "app"
        path = str(path or "").strip("/")
        v = str(query_v or "").strip().lower()
        if v and v not in PUBLIC_PATHS:                   # ?v=scout, ?v=jogo… pedido de tela privada pelo endereço
            return "login"
        if path in PUBLIC_PATHS or path == "":            # "" = raiz: para o anônimo, a raiz é o Início da vitrine
            return "publica"
        return "login"
    except Exception:                                     # noqa: BLE001 — na dúvida, o gate decide
        return "app"


def public_kind(path: str, query_v=None) -> str:
    """Qual página pública mostrar. Na raiz, `?v=cobertura` (etc.) escolhe a página; senão o Início."""
    path = str(path or "").strip("/")
    if path in PUBLIC_PATHS:
        return path
    v = str(query_v or "").strip().lower()
    return v if v in PUBLIC_PATHS else "inicio"


def decide(page) -> str:
    """Rota da requisição atual (lê cabeçalhos/sessão do Streamlit). Qualquer erro = 'app' (gate)."""
    try:
        on = enabled()
        if not on:
            return "app"
        import streamlit as st

        from src.ui import gate

        anon = gate.is_visitor() and not gate.authenticated()
        return route(getattr(page, "url_path", "") or "", st.query_params.get("v"), anon, on)
    except Exception:                                     # noqa: BLE001
        return "app"
