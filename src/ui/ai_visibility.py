"""Rodada 28f — o usuário pediu para NÃO mostrar mais as partes de IA e machine learning na tela (treino, rede neural,
matéria, "como a IA entendeu"). Elas continuam funcionando por trás (o Assistente responde igual) e voltam a aparecer
com TIL_MOSTRAR_IA=1 (variável de ambiente ou segredo do site). Só uma nota de rodapé no menu ⚙️ lembra que existem."""
from __future__ import annotations

import os

FOOTNOTE = ("ℹ️ As telas técnicas de IA e machine learning (treino, rede neural, avaliação) estão escondidas. "
            "Para mostrar de novo: TIL_MOSTRAR_IA=1.")


def show_ai() -> bool:
    v = os.getenv("TIL_MOSTRAR_IA", "")
    if not v:
        try:
            import streamlit as st

            v = str(st.secrets.get("TIL_MOSTRAR_IA", "") or "")
        except Exception:
            v = ""
    return v.strip().lower() in ("1", "true", "sim", "yes")


AI_PAGES = {"como-a-ia-aprende", "ml", "analista-tecnico"}


def menu_pages(pages: list) -> list:
    """Páginas do menu ⚙️ Bastidores que aparecem (as de IA só com TIL_MOSTRAR_IA=1)."""
    if show_ai():
        return list(pages)
    return [p for p in pages if getattr(p, "url_path", "") not in AI_PAGES]


def show_rankings() -> bool:
    """Rodada 28m: o usuário pediu (duas vezes) para tirar a aba Rankings do menu. A página continua existindo para os
    links internos; volta ao menu com TIL_MOSTRAR_RANKINGS=1."""
    v = os.getenv("TIL_MOSTRAR_RANKINGS", "")
    if not v:
        try:
            import streamlit as st

            v = str(st.secrets.get("TIL_MOSTRAR_RANKINGS", "") or "")
        except Exception:
            v = ""
    return v.strip().lower() in ("1", "true", "sim", "yes")


def main_menu(pages: list) -> list:
    if show_rankings():
        return list(pages)
    return [p for p in pages if getattr(p, "url_path", "") != "rankings"]
