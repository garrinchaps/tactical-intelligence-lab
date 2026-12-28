"""API read-only inicial, desacoplada da interface Streamlit."""

from __future__ import annotations

import ipaddress
import os
import sqlite3
from pathlib import Path
from typing import Any

import threading
import time
from collections import deque

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware

from apps.api.auth import current_user
from apps.api import policy as route_policy
from src.machine_learning.model_catalog import model_cards
from src.intelligence.fuzzy import mamdani_player_rating, sugeno_pressure
from pydantic import BaseModel, Field, field_validator


class FuzzyPlayerRequest(BaseModel):
    defensive_intensity: float = Field(ge=0, le=100)
    pass_accuracy: float = Field(ge=0, le=100)


class SugenoPressureRequest(BaseModel):
    possession_pct: float = Field(ge=0, le=100)
    territorial_entries: float = Field(ge=0, le=100)
    shots: float = Field(ge=0, le=100)
    minute: float = Field(default=0, ge=0, le=120)


class LabAskRequest(BaseModel):
    match_id: int = Field(ge=0, le=10**13)
    question: str = Field(min_length=2, max_length=500)
    focus: str | None = Field(default=None, max_length=80)


class GeneticPlayer(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    papel: str = Field(min_length=1, max_length=12)
    nota: float = Field(default=50, ge=0, le=100)
    drible: float | None = Field(default=None, ge=0, le=1)
    cruzamento: float | None = Field(default=None, ge=0, le=1)
    aereo: float | None = Field(default=None, ge=0, le=1)
    finalizacao: float | None = Field(default=None, ge=0, le=1)
    pressao: float | None = Field(default=None, ge=0, le=1)
    altura_cm: float | None = Field(default=None, ge=140, le=215)
    lesao: str | None = Field(default=None, max_length=120)


class GeneticRequest(BaseModel):
    players: list[GeneticPlayer] = Field(min_length=11, max_length=60)
    formation: str = Field(default="4-3-3", max_length=12)
    findings: list[dict[str, Any]] = Field(default_factory=list, max_length=30)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    generations: int = Field(default=150, ge=10, le=500)

    @field_validator("findings")
    @classmethod
    def _small_findings(cls, v):
        """Cada achado é pequeno e raso: até 20 campos, texto até 300 caracteres, sem listas/dicionários aninhados."""
        for f in v:
            if len(f) > 20:
                raise ValueError("achado com campos demais")
            for k, x in f.items():
                if len(str(k)) > 40 or isinstance(x, (dict, list)) or len(str(x)) > 300:
                    raise ValueError("achado grande ou aninhado demais")
        return v


class _ReadOnlyDB:
    """O mínimo que a IA do laboratório precisa do banco, sempre em modo somente leitura."""

    def __init__(self, path: Path):
        self.path = path

    def connect(self):
        return _connect_read_only(self.path)

    def load_events(self, match_id: int):
        import pandas as pd

        conn = self.connect()
        try:
            return pd.read_sql_query("SELECT * FROM events WHERE match_id = ? ORDER BY period, index_num", conn,
                                     params=(int(match_id),))
        finally:
            conn.close()

    def load_boxscore(self, match_id: int):
        import json as _json

        import pandas as pd

        conn = self.connect()
        try:
            stats = pd.read_sql_query("SELECT * FROM match_team_stats WHERE match_id = ?", conn, params=(int(match_id),))
            players = pd.read_sql_query("SELECT * FROM match_player_stats WHERE match_id = ?", conn, params=(int(match_id),))
        finally:
            conn.close()
        if not players.empty:
            players["stats"] = players["stats_json"].apply(lambda x: _json.loads(x) if x else {})
        return {"team_stats": stats, "player_stats": players}


DEFAULT_DB = Path("database/tactical_lab.db")


class _RateLimiter:
    """Limite de chamadas por endereço nas rotas pesadas (IA, relatório, genético). Rodada 27x (crítica cruzada):
    janela deslizante de 60 s em memória, TIL_API_LIMITE chamadas por minuto (padrão 30; 0 desliga) e TETO REAL de
    endereços acompanhados: quando passa do teto e nenhum está vencido, endereço NOVO recebe 429 (um balde ativo nunca
    é apagado — apagar zeraria a contagem de quem está abusando)."""

    def __init__(self, per_minute: int | None = None, max_keys: int = 5000):
        self.per_minute = int(os.getenv("TIL_API_LIMITE", "30")) if per_minute is None else int(per_minute)
        self.max_keys = max_keys
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def check(self, key: str, now: float | None = None) -> None:
        if self.per_minute <= 0:
            return
        now = time.monotonic() if now is None else now
        with self._lock:
            if key not in self._hits and len(self._hits) >= self.max_keys:
                for k in [k for k, v in self._hits.items() if not v or now - v[-1] > 60]:
                    self._hits.pop(k, None)
                if len(self._hits) >= self.max_keys:
                    raise HTTPException(status_code=429, detail="Servidor ocupado — tente de novo em um minuto.")
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.per_minute:
                raise HTTPException(status_code=429, detail="Muitas chamadas seguidas — tente de novo em um minuto.")
            q.append(now)


DEFAULT_PROXY_IPS = "127.0.0.1/32,::1/128"


def _norm_ip(value) -> str | None:
    """IP válido e normalizado (IPv4 mapeado em IPv6 → IPv4); qualquer outra coisa = None."""
    try:
        ip = ipaddress.ip_address(str(value or "").strip())
    except ValueError:
        return None
    mapped = getattr(ip, "ipv4_mapped", None)
    return str(mapped or ip)


def trusted_proxies(raw: str | None = None) -> list:
    """Proxies em que a API confia (TIL_API_PROXY_IPS, IPs ou CIDR separados por vírgula; padrão: loopback).
    Lista vazia ou com QUALQUER item inválido = nenhum proxy confiável (falha fechada: vale o par TCP)."""
    raw = os.getenv("TIL_API_PROXY_IPS", DEFAULT_PROXY_IPS) if raw is None else raw
    nets = []
    for item in str(raw).split(","):
        item = item.strip()
        if not item:
            continue
        try:
            net = ipaddress.ip_network(item, strict=False)
        except ValueError:
            return []
        mapped = getattr(net.network_address, "ipv4_mapped", None)
        if mapped is not None and net.prefixlen >= 96:              # ::ffff:10.0.0.0/104 → 10.0.0.0/8
            net = ipaddress.ip_network(f"{mapped}/{net.prefixlen - 96}", strict=False)
        nets.append(net)
    return nets


def client_key(request: "Request", topology: str | None = None, trusted: list | None = None) -> str:
    """Endereço do cliente para o limite, conforme a TOPOLOGIA DECLARADA em TIL_API_PROXY (GUARD-ORIGIN-005):
    * "nenhum" (padrão) ou valor desconhecido: o par TCP (request.client.host);
    * "ultimo-xff": o ÚLTIMO endereço do x-forwarded-for — só se o par TCP for um proxy confiável;
    * "cloudflare": cf-connecting-ip — só se o par TCP for um proxy confiável.
    Par TCP fora de TIL_API_PROXY_IPS = o cabeçalho é ignorado (alguém chegou direto e pode tê-lo forjado).
    Nunca o primeiro endereço do x-forwarded-for."""
    topo = (os.getenv("TIL_API_PROXY", "nenhum") if topology is None else topology).strip().lower()
    raw_peer = request.client.host if request.client else ""
    peer = _norm_ip(raw_peer)
    fallback = peer or (str(raw_peer)[:80] or "desconhecido")
    if topo not in ("cloudflare", "ultimo-xff") or peer is None:
        return fallback
    nets = trusted_proxies() if trusted is None else trusted
    peer_ip = ipaddress.ip_address(peer)
    if not any(peer_ip.version == n.version and peer_ip in n for n in nets):
        return fallback
    if topo == "cloudflare":
        return _norm_ip(request.headers.get("cf-connecting-ip")) or fallback
    parts = [x.strip() for x in str(request.headers.get("x-forwarded-for") or "").split(",") if x.strip()]
    return (_norm_ip(parts[-1]) if parts else None) or fallback


class _Concurrency:
    """Limite de tarefas pesadas AO MESMO TEMPO (rodada 27x): o limite por minuto controla volume, não simultaneidade.
    TIL_API_CONCORRENCIA (padrão 4); acima disso a resposta é 503 imediata, sem enfileirar."""

    def __init__(self, n: int | None = None):
        self.n = max(1, int(os.getenv("TIL_API_CONCORRENCIA", "4")) if n is None else int(n))
        self._sem = threading.BoundedSemaphore(self.n)

    def __enter__(self):
        if not self._sem.acquire(blocking=False):
            raise HTTPException(status_code=503, detail="Muitas análises ao mesmo tempo — tente de novo em instantes.")
        return self

    def __exit__(self, *exc):
        self._sem.release()
        return False


MAX_BODY_BYTES = int(os.getenv("TIL_API_MAX_CORPO", "65536"))


class _BodyTooLarge(HTTPException):
    """413 levantado DENTRO da leitura do corpo: o FastAPI repassa HTTPException (não vira 400) e a rota não roda."""

    def __init__(self) -> None:
        super().__init__(status_code=413, detail="Corpo da requisição grande demais.")


class BodyLimitMiddleware:
    """Limite de corpo de verdade (GUARD-ORIGIN-005): conta os bytes LIDOS, com ou sem Content-Length.
    * Content-Length acima do limite, negativo ou inválido → 413 sem ler nada;
    * sem Content-Length (envio em pedaços): soma cada pedaço ao ser lido e corta ao passar do limite — no máximo
      limite + 1 pedaço passa pela memória, nunca o corpo inteiro;
    * limite exato passa; limite + 1 byte → 413. Desconexão do cliente segue normal."""

    def __init__(self, app, max_bytes: int | None = None) -> None:
        self.app, self.max_bytes = app, max_bytes

    @staticmethod
    async def _reject(send) -> None:
        body = b'{"detail":"Corpo da requisi\\u00e7\\u00e3o grande demais."}'
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        limit = MAX_BODY_BYTES if self.max_bytes is None else self.max_bytes
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None:
            try:
                size = int(declared)
            except ValueError:
                size = -1
            if size < 0 or size > limit:
                await self._reject(send)
                return
        seen, started = 0, False

        async def limited_receive():
            nonlocal seen
            message = await receive()
            if message.get("type") == "http.request":
                seen += len(message.get("body") or b"")
                if seen > limit:
                    raise _BodyTooLarge()
            return message

        async def tracking_send(message):
            nonlocal started
            if message.get("type") == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if not started:
                await self._reject(send)


def _db_path(explicit: Path | str | None = None) -> Path:
    return Path(explicit or os.getenv("TACTICAL_DB_PATH") or os.getenv("DATABASE_PATH") or DEFAULT_DB)


def _connect_read_only(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(path)
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)


def _rows(conn: sqlite3.Connection, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    cursor = conn.execute(query, params)
    columns = [description[0] for description in cursor.description or ()]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


# ------------------------------------------------------------------ rodada 28v (TIL-API-109): contrato estável
ERROR_CODES = {400: "pedido_invalido", 401: "nao_autenticado", 403: "sem_permissao", 404: "nao_encontrado",
               413: "corpo_grande_demais", 422: "entrada_invalida", 429: "muitas_chamadas", 503: "indisponivel"}


class ApiError(HTTPException):
    """HTTPException com código estável (o cliente decide pelo código, não pelo texto)."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(status_code=status_code, detail=message)
        self.code = code


def _error_body(status: int, detail: Any, code: str | None = None, request_id: str | None = None) -> dict[str, Any]:
    message = detail if isinstance(detail, str) else ERROR_CODES.get(status, "erro")
    err = {"status": status, "code": code or ERROR_CODES.get(status, "erro"), "message": message}
    if request_id:
        err["request_id"] = request_id
    return {"detail": detail, "error": err}


REQUEST_ID_RX = __import__("re").compile(r"^[A-Za-z0-9._:-]{1,64}$")
API_LOG = __import__("logging").getLogger("til.api")


class RequestIdMiddleware:
    """Rodada 28v (combinado com o cliente React): `X-Request-ID` do cliente (só letras, números, . _ : -, até 64)
    ou um novo; vai para o registro do servidor, para o cabeçalho da resposta e para `error.request_id`.
    O registro leva só id, método, rota e status — nunca a consulta, o corpo ou o token."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        import uuid

        raw = dict(scope.get("headers") or []).get(b"x-request-id", b"").decode("latin-1").strip()
        rid = raw if REQUEST_ID_RX.match(raw) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = rid
        status = {"v": None}

        async def send_with_id(message):
            if message.get("type") == "http.response.start":
                status["v"] = message.get("status")
                message = dict(message)
                message["headers"] = list(message.get("headers") or []) + [(b"x-request-id", rid.encode("ascii"))]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            route = scope.get("route")
            API_LOG.info("requisicao id=%s metodo=%s rota=%s status=%s", rid, scope.get("method"),
                         getattr(route, "path", None) or "?", status["v"])


def _fold(value: Any) -> str:
    """Texto sem acento e em minúsculas, para a busca ("São Paulo" = "sao paulo")."""
    import unicodedata

    if value is None:
        return ""
    return unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii").lower()


def _like(text: str) -> str:
    """Padrão LIKE com os curingas do usuário escapados (\\): "%" procura o caractere, não "tudo"."""
    t = _fold(text).strip()
    t = t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{t}%"


def encode_cursor(match_date: Any, match_id: Any) -> str:
    import base64
    import json as _json

    raw = _json.dumps({"d": match_date, "i": int(match_id)}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[str | None, int]:
    """Cursor opaco = (data, id) da última partida da página. Qualquer coisa estranha = 400 (nunca 500)."""
    import base64
    import json as _json
    import re as _re

    bad = ApiError(400, "cursor_invalido", "Cursor inválido — recomece a lista sem o cursor.")
    if not isinstance(cursor, str) or len(cursor) > 200 or not _re.fullmatch(r"[A-Za-z0-9_-]+", cursor):
        raise bad
    try:
        obj = _json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode("utf-8"))
    except Exception as exc:                              # noqa: BLE001
        raise bad from exc
    if not isinstance(obj, dict) or set(obj) != {"d", "i"}:
        raise bad
    d, i = obj["d"], obj["i"]
    if (d is not None and (not isinstance(d, str) or len(d) > 40)) or not isinstance(i, int) or isinstance(i, bool):
        raise bad
    return d, i


def create_app(db_path: Path | str | None = None) -> FastAPI:
    path = _db_path(db_path)
    problem = route_policy.config_problem()               # rodada 28v (TIL-SEC-089): configuração insegura não sobe
    if problem:
        raise RuntimeError(problem)
    bearer = HTTPBearer(auto_error=False)

    def _guard(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        """Rodada 28v (TIL-SEC-089): a ÚNICA porta de toda rota. Rota sem decisão = 403; `TIL_API_FONTES=todas` =
        login com papel privado em tudo que lê a base; sem autenticação configurada = 503 (falha fechada)."""
        route = request.scope.get("route")
        category = route_policy.ROUTE_POLICY.get((request.method.upper(), getattr(route, "path", "")))
        if category is None:
            raise ApiError(403, "rota_sem_politica", "Rota sem decisão de exposição.")
        need_login, roles = route_policy.decide(category)
        if not need_login:
            return None
        if category != "LOGIN" and route_policy.config_problem():
            raise ApiError(503, "configuracao_insegura", "API em configuração insegura — dados fechados.")
        user = current_user(credentials)
        if roles is not None and user.get("role") not in roles:
            raise ApiError(403, "papel_sem_acesso", "Esta conta não tem acesso a estes dados.")
        request.state.user = user
        return user

    app = FastAPI(
        title="Tactical Intelligence Lab API",
        version="0.2.0",
        description="Contratos read-only para dados compartilhados do Data Hub.",
        dependencies=[Depends(_guard)],
    )

    from fastapi.exceptions import RequestValidationError
    from fastapi.responses import JSONResponse
    from starlette.exceptions import HTTPException as StarletteHTTPException

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        rid = getattr(request.state, "request_id", None)
        return JSONResponse(_error_body(exc.status_code, exc.detail, getattr(exc, "code", None), rid),
                            status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        from fastapi.encoders import jsonable_encoder

        rid = getattr(request.state, "request_id", None)
        return JSONResponse(_error_body(422, jsonable_encoder(exc.errors()), None, rid), status_code=422)
    allowed_origins = [
        origin.strip()
        for origin in os.getenv(
            "TIL_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    limiter = _RateLimiter()
    busy = _Concurrency()
    app.state.limiter, app.state.busy = limiter, busy

    app.add_middleware(BodyLimitMiddleware)   # depois do CORS = camada de fora: corta antes de qualquer rota
    app.add_middleware(RequestIdMiddleware)   # a mais de fora: até o 413 do limite de corpo leva o X-Request-ID

    def _limit(request: Request):
        # rodada 27x: com TIL_API_PRIVADA=1 as rotas pesadas exigem login. Rodada 28v: essa decisão saiu daqui e
        # passou para a guarda central (`_guard` + `policy.decide`), que roda ANTES; aqui ficam limite e simultaneidade.
        limiter.check(client_key(request))
        with busy:
            yield

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        # rodada 28n (Issue #33, achado BAIXO): só LIVENESS — o processo respondeu HTTP. Não abre o banco nem testa
        # dependências; para isso existe /readyz. O rótulo diz exatamente isso.
        return {"status": "ok", "significado": "API respondeu (liveness); banco e dependências: veja /readyz"}

    ready_cache: dict[str, Any] = {"t": 0.0, "ok": None}
    READY_TTL = float(os.getenv("TIL_API_READY_TTL", "300"))

    def _base_state() -> tuple[str, int | None]:
        """Estado da base SEM revelar caminho: pronta / ausente / em_preparo / corrompida (+ versão do esquema)."""
        import time as _t

        if not path.is_file():
            preparing = any(path.with_name(path.name + suf).exists() for suf in (".partial", ".gz", ".tmp"))
            return ("em_preparo" if preparing else "ausente"), None
        try:
            conn = _connect_read_only(path)
            try:
                # rodada 27x (ChatGPT): quick_check lê o banco inteiro (vários GB) — roda no máximo a cada 5 min;
                # nas outras sondagens só confere que o arquivo abre e responde (versão do esquema)
                if ready_cache["ok"] is None or _t.monotonic() - ready_cache["t"] > READY_TTL:
                    result = conn.execute("PRAGMA quick_check").fetchone()
                    ready_cache.update(t=_t.monotonic(), ok=bool(result and result[0] == "ok"))
                row = conn.execute("PRAGMA user_version").fetchone()
            finally:
                conn.close()
        except FileNotFoundError:
            return "ausente", None
        except sqlite3.DatabaseError:                     # rodada 28v: arquivo que não é SQLite = 503, nunca 500
            ready_cache.update(t=_t.monotonic(), ok=False)
            return "corrompida", None
        if not ready_cache["ok"]:
            return "corrompida", None
        return "pronta", (int(row[0]) if row and row[0] is not None else None)

    @app.get("/readyz")
    def readyz(request: Request):
        """Rodada 28v (parte servidor do TIL-REACT-104): processo × base × configuração, sem caminho nem segredo.
        200 só com base pronta e configuração segura; o resto = 503 com o estado (o painel mostra o motivo)."""
        from fastapi.responses import JSONResponse

        base, version = _base_state()
        config = "insegura" if route_policy.config_problem() else "ok"
        ready = base == "pronta" and config == "ok"
        detail = ("ready" if ready else "database_unavailable" if base in ("ausente", "em_preparo")
                  else "database_not_ready" if base == "corrompida" else "insecure_configuration")
        body = {"status": "ready" if ready else "not_ready", "processo": "vivo", "base": base,
                "configuracao": config, "versao_esquema": version}
        if not ready:
            body.update(_error_body(503, detail, None, getattr(request.state, "request_id", None)))
        return JSONResponse(body, status_code=200 if ready else 503)

    @app.get("/api/v1/matches")
    def matches(
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1_000_000),
        data_level: str | None = Query(None, pattern=r"^[A-Z_]{3,20}$"),
        data_source: str | None = Query(None, min_length=1, max_length=40),
        cursor: str | None = Query(None, max_length=400),
        q: str | None = Query(None, min_length=1, max_length=80),
        team: str | None = Query(None, min_length=1, max_length=80),
        competition: str | None = Query(None, min_length=1, max_length=80),
    ) -> dict[str, Any]:
        """Partidas das fontes que podem sair, da mais recente para a mais antiga (data, depois id; sem data no fim).
        Rodada 28v (TIL-API-109): `cursor` (opaco, devolvido em `next_cursor`) pagina por posição — estável quando
        entram partidas novas; `offset` continua aceito para compatibilidade. `q`/`team`/`competition` filtram por
        texto sem acento e sem caixa. A licença entra ANTES de tudo: fonte barrada não ocupa vaga nem muda contagem."""
        from src.data_hub import license_policy as lic

        clauses: list[str] = []
        params: list[Any] = []
        lic_sql, lic_params = lic.sql_filter()          # licença ANTES de ordenar e paginar
        if lic_sql:
            clauses.append(lic_sql)
            params.extend(lic_params)
        if data_level:
            clauses.append("data_level = ?")
            params.append(data_level)
        if data_source:
            clauses.append("data_source = ?")
            params.append(data_source)
        if q:
            clauses.append("(til_fold(home_team_name) LIKE ? ESCAPE '\\' OR til_fold(away_team_name) LIKE ? ESCAPE '\\' "
                           "OR til_fold(competition_name) LIKE ? ESCAPE '\\')")
            params.extend([_like(q)] * 3)
        if team:
            clauses.append("(til_fold(home_team_name) LIKE ? ESCAPE '\\' OR til_fold(away_team_name) LIKE ? ESCAPE '\\')")
            params.extend([_like(team)] * 2)
        if competition:
            clauses.append("til_fold(competition_name) LIKE ? ESCAPE '\\'")
            params.append(_like(competition))
        if cursor is not None:
            if offset:
                raise ApiError(400, "cursor_com_offset", "Use cursor OU offset, não os dois.")
            c_date, c_id = decode_cursor(cursor)
            if c_date is None:                            # já estamos nas partidas sem data (ficam no fim)
                clauses.append("(match_date IS NULL AND match_id < ?)")
                params.append(c_id)
            else:                                         # mesma ordem do ORDER BY (NULL fica por último no DESC)
                clauses.append("(match_date < ? OR match_date IS NULL OR (match_date = ? AND match_id < ?))")
                params.extend([c_date, c_date, c_id])
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        try:
            conn = _connect_read_only(path)
        except FileNotFoundError as exc:
            raise ApiError(503, "base_indisponivel", "Base de dados indisponível.") from exc
        try:
            conn.create_function("til_fold", 1, _fold, deterministic=True)
            items = _rows(
                conn,
                "SELECT match_id, competition_name, season_name, match_date, "
                "home_team_name, away_team_name, home_score, away_score, data_level, data_source "
                f"FROM matches{where} ORDER BY match_date DESC, match_id DESC LIMIT ? OFFSET ?",
                tuple(params + [limit + 1, 0 if cursor is not None else offset]),
            )
        finally:
            conn.close()
        has_more = len(items) > limit
        items = items[:limit]
        for it in items:
            note = lic.ATTRIBUTION.get(str(it.get("data_source") or "").lower())
            if note:
                it["attribution"] = note
        nxt = encode_cursor(items[-1]["match_date"], items[-1]["match_id"]) if has_more and items else None
        # rodada 28v: os filtros de texto voltam na resposta (o cliente só dá a busca por aplicada se `q` voltar igual)
        return {"items": items, "limit": limit, "offset": offset, "license_mode": lic.mode(),
                "next_cursor": nxt, "has_more": has_more, "q": q, "team": team, "competition": competition}

    @app.get("/api/v1/sources")
    def sources() -> dict[str, list[dict[str, Any]]]:
        from src.data_hub import license_policy as lic

        lic_sql, lic_params = lic.sql_filter()          # fonte barrada não aparece nem na contagem
        where = f" WHERE {lic_sql}" if lic_sql else ""
        try:
            conn = _connect_read_only(path)
        except FileNotFoundError as exc:
            raise ApiError(503, "base_indisponivel", "Base de dados indisponível.") from exc
        try:
            items = _rows(
                conn,
                "SELECT COALESCE(data_source, 'unknown') AS source, "
                "COUNT(*) AS matches, MAX(match_date) AS latest_match "
                f"FROM matches{where} GROUP BY COALESCE(data_source, 'unknown') ORDER BY source",
                lic_params,
            )
        finally:
            conn.close()
        for it in items:
            it["license"] = lic.level(it["source"])
            if it["source"] in lic.ATTRIBUTION:
                it["attribution"] = lic.ATTRIBUTION[it["source"]]
        return {"items": items}

    @app.get("/api/v1/me")
    def me(request: Request) -> dict[str, Any]:
        """Retorna somente claims mínimos do usuário autenticado (a guarda central já validou o token)."""
        return request.state.user

    @app.get("/api/v1/models")
    def models() -> dict[str, list[dict[str, Any]]]:
        """Catálogo de modelos e limitações; não expõe pesos ou dados privados."""
        return {"items": model_cards()}

    @app.post("/api/v1/ai/fuzzy/player")
    def fuzzy_player(payload: FuzzyPlayerRequest) -> dict[str, Any]:
        return mamdani_player_rating(payload.defensive_intensity, payload.pass_accuracy)

    @app.post("/api/v1/ai/fuzzy/pressure")
    def fuzzy_pressure(payload: SugenoPressureRequest) -> dict[str, Any]:
        return sugeno_pressure(
            payload.possession_pct, payload.territorial_entries, payload.shots, minute=payload.minute
        )

    def _match_inputs(match_id: int):
        try:
            conn = _connect_read_only(path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail="Banco de dados indisponível.") from exc
        try:
            rows = _rows(conn, "SELECT match_id, home_team_name, away_team_name, data_level, data_source, "
                               "competition_name, match_date FROM matches WHERE match_id = ?", (int(match_id),))
        finally:
            conn.close()
        from src.data_hub import license_policy as lic, xg

        if not rows or not lic.is_public(rows[0].get("data_source")):   # fonte barrada = mesma resposta de inexistente
            raise HTTPException(status_code=404, detail="Partida não encontrada.")
        meta = rows[0]
        db = _ReadOnlyDB(path)
        df = db.load_events(match_id) if meta.get("data_level") == "EVENTS" else None
        known = xg.fill_unmeasured(df)
        meta, df = xg.noted(meta, meta.get("data_source"), df, known)[0], known
        box = db.load_boxscore(match_id)
        return meta, (df if df is not None and not df.empty else None), box, db

    @app.post("/api/v1/ai/lab/ask", dependencies=[Depends(_limit)])
    def lab_ask(payload: LabAskRequest) -> dict[str, Any]:
        """IA do laboratório: responde pelo MESMO cérebro do Assistente do app (rodada 27x; antes era o motor antigo).
        Sem resposta do cérebro, cai no motor anterior. Não registra nada pela API."""
        from src.data_hub import xg
        from src.intelligence.lab_ai import brain
        from src.intelligence.lab_ai import engine as lab
        from src.intelligence.lab_ai.clean import clean

        meta, df, box, db = _match_inputs(payload.match_id)
        try:
            b = brain.respond(payload.question, meta, df, box, payload.focus, db=db)
        except Exception:                                 # noqa: BLE001 — nunca derruba a rota
            b = None
        def _checked(markdown: str) -> dict[str, Any]:
            """TIL-AI-091/092: a API confere o texto FINAL como o Assistente (mesma política e mesmos estados)."""
            from src.guard.final_check import finalize, game_evidence

            extra = None
            try:
                extra = game_evidence(brain._game_memo(meta, df, box, db, lambda t: t))
            except Exception:                             # noqa: BLE001 — sem os dados do jogo, confere só o texto
                pass
            r = finalize({"report_markdown": markdown}, extra, engine_text=True)
            return {"markdown": r["report_markdown"], "guard_status": r["guard_status"],
                    "guard_motivo": r.get("guard_motivo")}

        if b and b.get("markdown"):
            # TIL-AI-094: o cérebro ainda não devolve a lista de fatos que leu — null + "nao_instrumentado", nunca
            # um 0 que pareça "leu zero fatos"
            return {"match": meta, **_checked(xg.label(clean(b["markdown"], payload.question), meta)),
                    "engine": "lab_brain:" + str(b.get("intent") or ""), "n_facts": None, "facts": None,
                    "facts_status": "nao_instrumentado", "intent": b.get("intent"), "confianca": b.get("confianca")}
        r = lab.answer(payload.question, meta, df, box, payload.focus, db=db)
        facts = [{k: f[k] for k in ("key", "team", "player", "score")} for f in r["facts"]]
        return {"match": meta, **_checked(xg.label(r["markdown"], meta)), "engine": r["engine"], "n_facts": len(facts),
                "facts": facts, "facts_status": "instrumentado"}

    @app.get("/api/v1/matches/{match_id}/report", dependencies=[Depends(_limit)])
    def lab_report(match_id: int, focus: str | None = None) -> dict[str, Any]:
        """Relatório completo da IA do laboratório para a partida."""
        from src.intelligence.lab_ai import engine as lab

        meta, df, box, db = _match_inputs(match_id)
        return {"match": meta, **lab.report(meta, df, box, focus, db=db)}

    @app.post("/api/v1/ai/genetic/lineup", dependencies=[Depends(_limit)])
    def genetic_lineup(payload: GeneticRequest) -> dict[str, Any]:
        """Algoritmo genético de escalação contra as fraquezas informadas (comparado com o melhor XI húngaro)."""
        import pandas as pd

        from src.squad.formations import FORMATIONS
        from src.squad.genetic import LineupGA

        if payload.formation not in FORMATIONS:
            raise HTTPException(status_code=422, detail=f"Formação desconhecida. Opções: {', '.join(FORMATIONS)}")
        sq = pd.DataFrame([p.model_dump() for p in payload.players])
        r = LineupGA(sq, payload.formation, payload.findings, seed=payload.seed, generations=payload.generations).run()
        r["historico"] = r["historico"][-50:]
        return r

    return app


app = create_app()
