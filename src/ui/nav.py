"""
Navegação por entidades: clicar em um jogo, time, jogador ou competição abre a tela dele; "← Voltar" volta
exatamente para onde você estava (pilha guardada na sessão).

    open_view("jogo", match_id=3869685)
    open_view("time", name="Flamengo")
    open_view("jogador", name="Lionel Messi")
    open_view("competicao", name="Premier League", season="2023/2024")
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import streamlit as st

_PAGES: Dict[str, Any] = {}          # preenchido pelo app.py: {"buscar": Page, "jogo": Page, ...}
STACK = "nav_stack"
VIEW = "nav_view"


def register(pages: Dict[str, Any]) -> None:
    _PAGES.update(pages)


def current() -> Dict[str, Any]:
    return dict(st.session_state.get(VIEW) or {})


def param(key: str, default=None):
    return current().get(key, default)


def open_view(kind: str, **params) -> None:
    """Empilha a tela atual e abre a nova."""
    here = current()
    if here and here != {"kind": kind, **params}:
        st.session_state.setdefault(STACK, []).append(here)
        st.session_state[STACK] = st.session_state[STACK][-30:]
    st.session_state[VIEW] = {"kind": kind, **params}
    try:                                                 # rodada 19: o pré-aquecimento deixa estes prontos ao ligar
        from src.ui import warmup

        if kind == "jogo":
            warmup.remember("jogo", params.get("match_id"))
        elif kind == "time":
            warmup.remember("time", params.get("name") or params.get("team"))
    except Exception:
        pass
    if kind == "jogo" and params.get("match_id"):
        if int(st.session_state.get("match_id") or 0) != int(params["match_id"]):
            st.session_state["team_focus"] = None
            st.session_state["chat_history"] = []
        st.session_state["match_id"] = int(params["match_id"])
    page = _PAGES.get(kind)
    if page is not None:
        st.switch_page(page)
    else:
        st.rerun()


def back() -> None:
    stack = st.session_state.get(STACK) or []
    prev: Optional[Dict[str, Any]] = stack.pop() if stack else None
    st.session_state[STACK] = stack
    if prev is None:
        prev = {"kind": "buscar"}
    st.session_state[VIEW] = prev
    if prev.get("kind") == "jogo" and prev.get("match_id"):
        st.session_state["match_id"] = int(prev["match_id"])
    page = _PAGES.get(prev.get("kind", "buscar")) or _PAGES.get("buscar")
    if page is not None:
        st.switch_page(page)
    else:
        st.rerun()


def _scalar(v) -> bool:
    return isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v) != ""


def sync_url(page: Any) -> None:
    """Rodada 27p: a tela aberta fica no ENDEREÇO (?v=jogo&match_id=…). Atualizar a página (F5) ou abrir o link de novo
    reabre a mesma tela, e o "voltar" do navegador volta para a tela anterior (o endereço antigo manda)."""
    try:
        qp = st.query_params
        path = getattr(page, "url_path", "") or ""
        kind_of_page = next((k for k, p in _PAGES.items() if getattr(p, "url_path", None) == path), None)
        try:                                             # rodada 28v: troca de tela (telemetria desligada por padrão)
            from src.ui import telemetry

            telemetry.route_viewed(kind_of_page or path or "inicio")
        except Exception:
            pass
        url = {k: qp.get(k) for k in qp.keys()}
        if kind_of_page and url and not url.get("v"):
            # rodada 28q: link colado à mão (/jogo?match_id=…, /time?name=…) sem o "v" abria a tela vazia
            url["v"] = kind_of_page
        here = current()
        if url.get("v") and url.get("v") == kind_of_page:
            from_url = {"kind": url["v"], **{k: v for k, v in url.items() if k != "v"}}
            if "match_id" in from_url:
                try:
                    from_url["match_id"] = int(from_url["match_id"])
                except (TypeError, ValueError):
                    from_url.pop("match_id")
            comparable = {k: (str(v) if k != "kind" else v) for k, v in here.items() if _scalar(v)}
            if {k: str(v) if k != "kind" else v for k, v in from_url.items()} != comparable:
                if here and here.get("kind") != from_url["kind"]:
                    st.session_state.setdefault(STACK, [])
                st.session_state[VIEW] = from_url
                if from_url.get("match_id"):
                    st.session_state["match_id"] = int(from_url["match_id"])
            return
        if here and kind_of_page and here.get("kind") == kind_of_page:
            want = {"v": here["kind"], **{k: str(v) for k, v in here.items() if k != "kind" and _scalar(v)}}
            if want != url:
                qp.from_dict(want)
    except Exception:
        pass


def back_button(label: str = "← Voltar", key: str = "nav_back") -> None:
    from src.ui.i18n import t

    if st.button(t(label), key=key, type="secondary"):
        back()


def link(label: str, kind: str, key: str, help: Optional[str] = None, primary: bool = False, **params) -> None:
    """Botão que abre a tela da entidade."""
    if st.button(label, key=key, help=help, width="stretch", type="primary" if primary else "secondary"):
        open_view(kind, **params)
