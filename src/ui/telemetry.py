"""Rodada 28v (TIL-POSTHOG-112) — eventos de produto SEM dado pessoal, DESLIGADOS por padrão.

Só liga quando a variável de ambiente `TIL_POSTHOG_KEY` existe (lida com `os.environ`; o `.env` nunca é aberto aqui).
Mesmo ligada, fica desligada em testes (`TIL_TESTES`) e em robôs do GitHub Actions (`CI`/`GITHUB_ACTIONS`), para que
tráfego automático não entre na conta.

Regras (dicionário completo em docs/TELEMETRIA.md):
- CATÁLOGO FECHADO: só os eventos de `EVENTS` e, em cada um, só as propriedades listadas. Qualquer outro nome é recusado
  (`build_event` levanta ValueError; `capture` descarta e devolve False — a tela nunca quebra por causa disso).
- Cada valor passa por um validador (lista fechada ou padrão curto). Texto livre — pergunta, nome de jogador, e-mail,
  IP, token — não tem onde entrar.
- Latência e contagens viram FAIXAS ("1-3s", "11-50"), nunca o número exato.
- `distinct_id` é um id ALEATÓRIO por sessão do navegador (uuid4), sem ligação com conta, e-mail ou IP; o PostHog é
  avisado para não criar perfil de pessoa (`$process_person_profile: false`) e não guardar IP (`$ip: null`).
- Envio numa thread de fundo com fila limitada (o excesso é descartado), tempo-limite curto e nenhuma exceção sobe.
"""
from __future__ import annotations

import os
import queue
import re
import threading
import time
import uuid
from typing import Any, Callable, Dict, Optional

SCHEMA_VERSION = "1"

_ID = re.compile(r"^[a-z][a-z0-9_\-]{0,31}$")           # ids lógicos (rota, motor, intenção): curtos, sem espaço
_CODE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")       # nome de classe de erro (ex.: KeyError)
_VERSION = re.compile(r"^[0-9a-f]{7,12}$|^[a-z0-9._\-]{1,24}$")

LATENCY_BANDS = ((1.0, "<1s"), (3.0, "1-3s"), (8.0, "3-8s"), (15.0, "8-15s"))
COUNT_BANDS = ((0, "0"), (1, "1"), (10, "2-10"), (50, "11-50"))
LENGTH_BANDS = ((0, "vazia"), (15, "curta"), (60, "media"))

GUARD_STATUS = {"conferido", "parcial", "degradado", "motor", "falhou", "sem_evidencia", "nao_aplicavel", "desconhecido"}
ENTITY_TYPES = {"jogo", "time", "jogador", "competicao", "misto", "desconhecido"}
DATA_LEVELS = {"EVENTS", "BOXSCORE", "RESULT", "SIMULATED", "UPLOAD", "desconhecido"}
RESULTS = {"ok", "vazio", "erro", "cancelado"}
ENVIRONMENTS = {"pc", "site", "dev"}


def _enum(allowed):
    return lambda v: isinstance(v, str) and v in allowed


def _match(rx):
    return lambda v: isinstance(v, str) and bool(rx.match(v))


_PROP_RULES: Dict[str, Callable[[Any], bool]] = {
    "route_id": _match(_ID),
    "entity_type": _enum(ENTITY_TYPES),
    "query_length_band": _enum({b for _, b in LENGTH_BANDS} | {"longa"}),
    "result_band": _enum({b for _, b in COUNT_BANDS} | {"50+"}),
    "result": _enum(RESULTS),
    "data_level": _enum(DATA_LEVELS),
    "guard_status": _enum(GUARD_STATUS),
    "engine_family": _match(_ID),
    "intent": _match(_ID),
    "latency_band": _enum({b for _, b in LATENCY_BANDS} | {">15s"}),
    "error_code": _match(_CODE),
}

# evento -> propriedades permitidas (além das comuns, que o próprio módulo põe)
EVENTS: Dict[str, frozenset] = {
    "app_session_started": frozenset(),
    "route_viewed": frozenset({"route_id"}),
    "search_submitted": frozenset({"entity_type", "query_length_band", "result_band"}),
    "match_opened": frozenset({"data_level"}),
    "assistant_answer_completed": frozenset({"engine_family", "guard_status", "intent", "latency_band", "result",
                                             "data_level"}),
    "client_error": frozenset({"route_id", "error_code"}),
}
COMMON = frozenset({"schema_version", "app_version", "environment"})

# nomes que NUNCA podem aparecer — o catálogo fechado já impede, isto documenta e é conferido nos testes
FORBIDDEN = frozenset({"email", "e_mail", "nome", "name", "telefone", "phone", "ip", "ip_address", "senha", "password",
                       "token", "api_key", "cookie", "session_cookie", "convite", "invite_code", "pergunta",
                       "question", "texto", "text", "query", "prompt", "resposta", "answer", "report", "jogador",
                       "player", "player_name", "clube", "team", "match_id", "user_id", "conta"})


def latency_band(seconds: Optional[float]) -> str:
    try:
        s = float(seconds)
    except (TypeError, ValueError):
        return ">15s"
    for lim, band in LATENCY_BANDS:
        if s < lim:
            return band
    return ">15s"


def count_band(n: Optional[int]) -> str:
    try:
        k = int(n)
    except (TypeError, ValueError):
        return "0"
    for lim, band in COUNT_BANDS:
        if k <= lim:
            return band
    return "50+"


def length_band(text: Any) -> str:
    """Só o TAMANHO do texto vira faixa; o texto em si é descartado aqui mesmo."""
    k = len(str(text or "").strip())
    for lim, band in LENGTH_BANDS:
        if k <= lim:
            return band
    return "longa"


def safe_id(value: Any, default: str = "desconhecido") -> str:
    """Reduz um rótulo interno (ex.: 'IA DO LABORATÓRIO (cérebro: gols)') a um id curto sem acento nem espaço."""
    import unicodedata

    s = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*", "", s).strip()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:32]
    return s if s and _ID.match(s) else default


def enabled() -> bool:
    if not os.environ.get("TIL_POSTHOG_KEY"):
        return False
    if os.environ.get("TIL_TESTES") or os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        return False
    return True


def _environment() -> str:
    if os.environ.get("TIL_TESTES"):
        return "dev"
    if os.environ.get("TIL_SITE") or os.environ.get("TIL_SITE_REPO"):
        return "site"
    return "pc"


def _app_version() -> str:
    try:
        from pathlib import Path

        sv = Path("SITE_VERSION")
        if sv.exists():
            v = sv.read_text(encoding="utf-8").strip()[:7].lower()
            if _VERSION.match(v):
                return v
    except Exception:
        pass
    return "local"


def build_event(event: str, props: Optional[Dict[str, Any]] = None, distinct_id: str = "") -> Dict[str, Any]:
    """Monta o evento JÁ FILTRADO. Levanta ValueError para evento fora do catálogo, propriedade não permitida (inclui
    todas as de `FORBIDDEN`) ou valor fora da regra. Função pura: não envia nada."""
    if event not in EVENTS:
        raise ValueError(f"evento fora do catálogo: {event!r}")
    props = dict(props or {})
    allowed = EVENTS[event]
    for k, v in props.items():
        if k in FORBIDDEN or k not in allowed:
            raise ValueError(f"propriedade não permitida em {event}: {k!r}")
        rule = _PROP_RULES.get(k)
        if rule is None or not rule(v):
            raise ValueError(f"valor fora da regra em {event}.{k}")
    if not re.match(r"^[0-9a-f]{32}$", distinct_id or ""):
        raise ValueError("distinct_id precisa ser o id aleatório da sessão (uuid4 hex)")
    out = {"schema_version": SCHEMA_VERSION, "app_version": _app_version(), "environment": _environment(), **props,
           "$process_person_profile": False, "$ip": None}
    return {"event": event, "distinct_id": distinct_id, "properties": out}


# --------------------------------------------------------------------------------------------- envio em segundo plano
_Q: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=200)
_WORKER: Dict[str, Any] = {"thread": None}
_PROCESS_ID = uuid.uuid4().hex
STATS = {"enviados": 0, "descartados": 0, "recusados": 0, "falhas": 0}


def _post(payload: Dict[str, Any]) -> None:
    import httpx

    host = (os.environ.get("TIL_POSTHOG_HOST") or "https://us.i.posthog.com").rstrip("/")
    body = {"api_key": os.environ.get("TIL_POSTHOG_KEY", ""), **payload}
    httpx.post(f"{host}/i/v0/e/", json=body, timeout=3.0)


_SENDER: Callable[[Dict[str, Any]], None] = _post


def _loop() -> None:
    while True:
        item = _Q.get()
        try:
            _SENDER(item)
            STATS["enviados"] += 1
        except Exception:                                  # noqa: BLE001 — rede fora não pode afetar nada
            STATS["falhas"] += 1
            time.sleep(1.0)


def _ensure_worker() -> None:
    t = _WORKER.get("thread")
    if t is None or not t.is_alive():
        t = threading.Thread(target=_loop, name="til-telemetria", daemon=True)
        _WORKER["thread"] = t
        t.start()


def session_id() -> str:
    """Id aleatório da sessão do navegador (guardado em st.session_state); fora do Streamlit, um por processo."""
    try:
        import streamlit as st

        sid = st.session_state.get("_til_tel_id")
        if not sid:
            sid = uuid.uuid4().hex
            st.session_state["_til_tel_id"] = sid
        return str(sid)
    except Exception:
        return _PROCESS_ID


def capture(event: str, **props: Any) -> bool:
    """Põe o evento na fila. NUNCA levanta exceção e nunca espera a rede. True = entrou na fila."""
    try:
        if not enabled():
            return False
        try:
            payload = build_event(event, props, session_id())
        except ValueError:
            STATS["recusados"] += 1
            return False
        try:
            _Q.put_nowait(payload)
        except queue.Full:
            STATS["descartados"] += 1
            return False
        _ensure_worker()
        return True
    except Exception:                                      # noqa: BLE001
        return False


# --------------------------------------------------------------------------------------------- ganchos das telas
def route_viewed(route: Any) -> bool:
    """Gancho da navegação: um evento por TROCA de tela na sessão (rerun da mesma tela não conta)."""
    try:
        if not enabled():
            return False
        rid = safe_id(route, default="")
        if not rid:
            return False
        import streamlit as st

        if st.session_state.get("_til_tel_route") == rid:
            return False
        st.session_state["_til_tel_route"] = rid
        if not st.session_state.get("_til_tel_started"):
            st.session_state["_til_tel_started"] = True
            capture("app_session_started")
        return capture("route_viewed", route_id=rid)
    except Exception:                                      # noqa: BLE001
        return False


def client_error(exc: BaseException) -> bool:
    """Gancho de `components.error_state`: só o NOME da classe do erro e a tela (nunca a mensagem, que pode ter
    caminho, nome de time ou SQL)."""
    try:
        if not enabled():
            return False
        props: Dict[str, Any] = {"error_code": type(exc).__name__ if _CODE.match(type(exc).__name__) else "Erro"}
        try:
            import streamlit as st

            rid = st.session_state.get("_til_tel_route")
            if rid:
                props["route_id"] = rid
        except Exception:
            pass
        return capture("client_error", **props)
    except Exception:                                      # noqa: BLE001
        return False


def assistant_answer(res: Dict[str, Any], latency_s: Optional[float] = None) -> bool:
    """Gancho do Assistente (uma linha em src/ui/pages/assistant.py, ver docs/TELEMETRIA.md). Lê só rótulos do
    resultado — motor, verificador, intenção — e a faixa de tempo; o texto da pergunta e da resposta não entram."""
    try:
        if not enabled():
            return False
        res = res or {}
        guard = str(res.get("guard_status") or "desconhecido")
        brain = res.get("brain") if isinstance(res.get("brain"), dict) else {}
        props: Dict[str, Any] = {
            "engine_family": safe_id(res.get("engine_used")),
            "guard_status": guard if guard in GUARD_STATUS else "desconhecido",
            "intent": safe_id(brain.get("intent")),
            "result": "ok" if (res.get("report_markdown") or "").strip() else "vazio",
        }
        if latency_s is not None:
            props["latency_band"] = latency_band(latency_s)
        return capture("assistant_answer_completed", **props)
    except Exception:                                      # noqa: BLE001
        return False
