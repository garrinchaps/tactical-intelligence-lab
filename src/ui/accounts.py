"""
Rodada 21 — CONTAS de quem entra pelo link (cada um com a sua senha, ou pelo Google) e painel do dono.

* Banco próprio e pequeno: data/contas.db (fora do Git, como todo *.db). Senha guardada só como hash scrypt (biblioteca
  padrão, com sal por conta) — nunca o texto. O app nunca imprime senha, sal, hash ou o segredo dos cookies.
* "Lembrar neste aparelho": cookie assinado (HMAC com um segredo local em data/contas_segredo.bin, criado uma vez).
* Código de convite (TIL_CONVITE, pedido pelo script de apresentação): sem ele ninguém cria conta — evita estranhos.
* Google: usa o login nativo do Streamlit (`st.login`) quando `.streamlit/secrets.toml` tem a seção [auth] e o pacote
  Authlib está instalado (`python -m src.tools.configurar_login`). Sem isso, só as contas com senha aparecem.
* O dono vê tudo em Bastidores › 👥 Contas (no PC, ou pelo link entrando com o e-mail de TIL_DONO_EMAIL).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path("data/contas.db")
SECRET_PATH = Path("data/contas_segredo.bin")
COOKIE = "til_conta"
COOKIE_DAYS = 30
DDL = ("CREATE TABLE IF NOT EXISTS contas (email TEXT PRIMARY KEY, nome TEXT, metodo TEXT, salt BLOB, senha_hash BLOB, "
       "criado_em TEXT, ultimo_acesso TEXT, acessos INTEGER DEFAULT 0, situacao TEXT DEFAULT 'ativa')")
EMAIL_RX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@contextmanager
def _conn(path: Optional[Path] = None):
    p = Path(path or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(p), timeout=10)
    try:
        c.execute(DDL)
        yield c
        c.commit()
    finally:
        c.close()


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def _secret(path: Optional[Path] = None) -> bytes:
    p = Path(path or SECRET_PATH)
    if p.exists():
        return p.read_bytes()
    p.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    p.write_bytes(key)
    return key


def invite_required() -> bool:
    return bool(os.getenv("TIL_CONVITE", ""))


def _invite_ok(code: str) -> bool:
    exp = os.getenv("TIL_CONVITE", "")
    if not exp:
        return True
    return hmac.compare_digest(hashlib.sha256(str(code or "").strip().encode()).digest(),
                               hashlib.sha256(exp.strip().encode()).digest())


SIGNUP_GENERIC = "Não foi possível criar a conta com esses dados. Se você já tem conta, use Entrar."
LOG = logging.getLogger("til.contas")


def _create(nome: str, email: str, senha: str, convite: str = "", path: Optional[Path] = None) -> tuple:
    """(código do motivo, mensagem). '' na mensagem = criada. O código vai para o registro; a mensagem para a tela."""
    email = str(email or "").strip().lower()
    nome = str(nome or "").strip()
    if not nome or len(nome) < 2:
        return "nome", "Escreva o seu nome."
    if not EMAIL_RX.match(email):
        return "email_invalido", "E-mail inválido."
    if len(senha or "") < 8:
        return "senha_curta", "A senha precisa de pelo menos 8 caracteres."
    if not _invite_ok(convite):
        return "convite_invalido", "Código de convite incorreto — peça ao dono do laboratório."
    salt = secrets.token_bytes(16)
    digest = _hash(senha, salt)
    try:
        with _conn(path) as c:
            # rodada 28v (TIL-SEC-090): sem "SELECT e depois INSERT" — a chave primária decide na corrida (duas abas
            # criando o mesmo e-mail: antes uma delas estourava IntegrityError na tela)
            c.execute("INSERT INTO contas (email, nome, metodo, salt, senha_hash, criado_em, ultimo_acesso, acessos, "
                      "situacao) VALUES (?,?,?,?,?,?,?,?,?)",
                      (email, nome[:80], "senha", salt, digest, _now(), _now(), 1, "ativa"))
    except sqlite3.IntegrityError:
        # rodada 28v: a mensagem não confirma que o e-mail existe (antes: "Já existe conta com esse e-mail")
        return "ja_existe", SIGNUP_GENERIC
    return "criada", ""


def create_account(nome: str, email: str, senha: str, convite: str = "", path: Optional[Path] = None) -> str:
    """'' se criou; senão a mensagem do problema (em português, sem revelar nada sensível)."""
    return _create(nome, email, senha, convite, path)[1]


SIGNUP_FREE = 5                                            # = THROTTLE_FREE: a 6ª tentativa na janela espera


def signup(nome: str, email: str, senha: str, convite: str = "", key: str = "cadastro|sem-origem",
           path: Optional[Path] = None) -> str:
    """Cadastro com o MESMO freio do login (rodada 28v, TIL-SEC-090). `key` = "cadastro|<origem>" (gate._tkey).
    TODA tentativa conta — criada, convite errado, e-mail repetido —, então ninguém cria contas em massa nem testa
    convites/e-mails sem parar: 5 por janela de 15 min por origem, depois 1 min dobrando até 15 min.
    O registro leva só o código do motivo (nunca nome, e-mail, senha, convite ou origem)."""
    try:
        wait = max(throttle_wait(key, path), mem_wait(key))
    except Exception:                                      # banco de tentativas indisponível: memória (nunca sem limite)
        wait = mem_wait(key)
    if wait:
        LOG.info("cadastro motivo=limite")
        return f"Muitas tentativas. Tente de novo em {wait} s."
    code, msg = _create(nome, email, senha, convite, path)
    try:
        throttle_fail(key, path)
    except Exception:
        mem_fail(key)
    LOG.info("cadastro motivo=%s", code)
    return msg


def verify(email: str, senha: str, path: Optional[Path] = None) -> str:
    """'' se a senha confere e a conta está ativa; senão a mensagem."""
    email = str(email or "").strip().lower()
    with _conn(path) as c:
        r = c.execute("SELECT salt, senha_hash, situacao FROM contas WHERE email = ? AND metodo = 'senha'", (email,)).fetchone()
        if not r or not hmac.compare_digest(_hash(senha or "", r[0]), r[1]):
            return "E-mail ou senha incorretos."
        if r[2] != "ativa":
            return "Conta bloqueada pelo dono do laboratório."
        c.execute("UPDATE contas SET ultimo_acesso = ?, acessos = COALESCE(acessos, 0) + 1 WHERE email = ?", (_now(), email))
    return ""


def register_google(email: str, nome: str, path: Optional[Path] = None) -> str:
    email = str(email or "").strip().lower()
    if not email:
        return "O Google não informou o e-mail."
    with _conn(path) as c:
        r = c.execute("SELECT situacao FROM contas WHERE email = ?", (email,)).fetchone()
        if r and r[0] != "ativa":
            return "Conta bloqueada pelo dono do laboratório."
        if r:
            c.execute("UPDATE contas SET ultimo_acesso = ?, acessos = COALESCE(acessos, 0) + 1 WHERE email = ?", (_now(), email))
        else:
            # rodada 27p: com convite exigido, conta NOVA pelo Google fica aguardando o dono liberar (antes entrava ativa,
            # furando o convite). O dono e os e-mails de TIL_GOOGLE_PERMITIDOS entram direto.
            allowed = {x.strip().lower() for x in os.getenv("TIL_GOOGLE_PERMITIDOS", "").split(",") if x.strip()}
            ok = (not invite_required()) or email == owner_email() or email in allowed
            c.execute("INSERT INTO contas (email, nome, metodo, criado_em, ultimo_acesso, acessos, situacao) "
                      "VALUES (?,?,?,?,?,?,?)", (email, str(nome or email)[:80], "google", _now(), _now(), 1,
                                                 "ativa" if ok else "pendente"))
            if not ok:
                return "Conta criada e aguardando liberação do dono do laboratório (Bastidores › Contas)."
    return ""


def is_active(email: str, path: Optional[Path] = None) -> bool:
    with _conn(path) as c:
        r = c.execute("SELECT situacao FROM contas WHERE email = ?", (str(email or "").lower(),)).fetchone()
    return bool(r and r[0] == "ativa")


def touch(email: str, path: Optional[Path] = None) -> None:
    with _conn(path) as c:
        c.execute("UPDATE contas SET ultimo_acesso = ?, acessos = COALESCE(acessos, 0) + 1 WHERE email = ?",
                  (_now(), str(email or "").lower()))


def list_accounts(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with _conn(path) as c:
        rows = c.execute("SELECT nome, email, metodo, criado_em, ultimo_acesso, acessos, situacao FROM contas "
                         "ORDER BY criado_em DESC").fetchall()
    return [dict(zip(("nome", "email", "metodo", "criado_em", "ultimo_acesso", "acessos", "situacao"), r)) for r in rows]


OWNER_PROTECTED = "A conta do dono do laboratório não pode ser bloqueada nem apagada por aqui."


def _is_owner_email(email: str) -> bool:
    return bool(owner_email()) and str(email or "").strip().lower() == owner_email()


def set_status(email: str, situacao: str, path: Optional[Path] = None) -> str:
    """'' se mudou; senão o motivo. Rodada 28v: a conta do dono (TIL_DONO_EMAIL) não é bloqueada nem fica pendente —
    trocar o dono é trocar TIL_DONO_EMAIL no PC (transferência explícita)."""
    if _is_owner_email(email) and situacao != "ativa":
        LOG.info("conta motivo=dono_protegido")
        return OWNER_PROTECTED
    with _conn(path) as c:
        c.execute("UPDATE contas SET situacao = ? WHERE email = ?", (situacao, str(email or "").strip().lower()))
    return ""


def delete(email: str, path: Optional[Path] = None) -> str:
    """'' se apagou; senão o motivo (a conta do dono não é apagada)."""
    if _is_owner_email(email):
        LOG.info("conta motivo=dono_protegido")
        return OWNER_PROTECTED
    em = str(email or "").strip().lower()
    with _conn(path) as c:
        c.execute("DELETE FROM contas WHERE email = ?", (em,))
        # rodada 29 (LGPD): apagar a conta apaga também as tentativas de login guardadas com o e-mail na chave
        # ("email:<e-mail>|<origem>"). instr() em vez de LIKE: o e-mail pode ter '_' ou '%'.
        _tconn(c)
        c.execute("DELETE FROM tentativas WHERE instr(chave, ?) = 1", (f"email:{em}|",))
    for k in [k for k in _MEM if k.startswith(f"email:{em}|")]:
        _MEM.pop(k, None)
    return ""


# ------------------------------------------------------------------ tentativas erradas (lado do servidor)
# Rodada 27x (auditoria multi-IA). O contador de erros ficava só na sessão do navegador — recarregar a página zerava.
# Desenho revisto após a crítica cruzada do ChatGPT (PR #28):
# * a chave é SEMPRE combinada com a ORIGEM do visitante (gate.client_origin): um estranho não tranca os outros
#   convidados (antes a senha única tinha uma chave global) nem a conta de outra pessoa (antes "email:<e-mail>");
# * os erros valem por uma janela de 15 min: 5 erros → 1 min de espera, dobrando a cada novo erro até 15 min;
# * a tabela não cresce sem limite: linhas vencidas há mais de 1 dia são apagadas e há um teto de linhas;
# * se o banco de tentativas falhar, vale um limitador em memória do processo (nunca "sem limite").
THROTTLE_DDL = ("CREATE TABLE IF NOT EXISTS tentativas (chave TEXT PRIMARY KEY, falhas INTEGER, travado_ate REAL, "
                "ultima REAL)")
THROTTLE_FREE, THROTTLE_BASE_S, THROTTLE_MAX_S = 5, 60.0, 900.0
THROTTLE_WINDOW_S, THROTTLE_KEEP_S, THROTTLE_MAX_ROWS = 900.0, 86400.0, 5000
_MEM: Dict[str, List[float]] = {}                         # chave -> [falhas, travado_ate, ultima]


def _tconn(c) -> None:
    c.execute(THROTTLE_DDL)
    cols = {r[1] for r in c.execute("PRAGMA table_info(tentativas)")}
    if "ultima" not in cols:                              # tabela criada na 1ª versão desta rodada
        c.execute("ALTER TABLE tentativas ADD COLUMN ultima REAL")


def _wait_of(falhas: int) -> float:
    return 0.0 if falhas < THROTTLE_FREE else min(THROTTLE_MAX_S, THROTTLE_BASE_S * 2 ** (falhas - THROTTLE_FREE))


def throttle_wait(key: str, path: Optional[Path] = None, now: Optional[float] = None) -> int:
    """Segundos que faltam para a chave poder tentar de novo (0 = liberada)."""
    now = time.time() if now is None else now
    with _conn(path) as c:
        _tconn(c)
        r = c.execute("SELECT travado_ate FROM tentativas WHERE chave = ?", (str(key),)).fetchone()
    return max(0, int(round((r[0] or 0) - now))) if r else 0


def throttle_fail(key: str, path: Optional[Path] = None, now: Optional[float] = None) -> int:
    """Registra um erro; devolve quantos segundos a chave fica travada (0 enquanto houver tentativas livres)."""
    now = time.time() if now is None else now
    with _conn(path) as c:
        _tconn(c)
        r = c.execute("SELECT falhas, ultima FROM tentativas WHERE chave = ?", (str(key),)).fetchone()
        n = 1 if not r or (r[1] is not None and now - r[1] > THROTTLE_WINDOW_S) else (r[0] or 0) + 1
        wait = _wait_of(n)
        c.execute("INSERT INTO tentativas (chave, falhas, travado_ate, ultima) VALUES (?,?,?,?) ON CONFLICT(chave) DO "
                  "UPDATE SET falhas = excluded.falhas, travado_ate = excluded.travado_ate, ultima = excluded.ultima",
                  (str(key), n, now + wait, now))
        c.execute("DELETE FROM tentativas WHERE COALESCE(ultima, 0) < ? AND COALESCE(travado_ate, 0) < ?",
                  (now - THROTTLE_KEEP_S, now))
        extra = c.execute("SELECT COUNT(*) FROM tentativas").fetchone()[0] - THROTTLE_MAX_ROWS
        if extra > 0:                                     # teto: some com as mais antigas que não estão travadas
            c.execute("DELETE FROM tentativas WHERE chave IN (SELECT chave FROM tentativas WHERE travado_ate < ? "
                      "ORDER BY ultima LIMIT ?)", (now, extra))
    return int(wait)


def throttle_clear(key: str, path: Optional[Path] = None) -> None:
    with _conn(path) as c:
        _tconn(c)
        c.execute("DELETE FROM tentativas WHERE chave = ?", (str(key),))


def mem_wait(key: str, now: Optional[float] = None) -> int:
    """Limitador em memória (usado quando o banco de tentativas falha)."""
    now = time.time() if now is None else now
    v = _MEM.get(str(key))
    return max(0, int(round(v[1] - now))) if v else 0


def mem_fail(key: str, now: Optional[float] = None) -> int:
    now = time.time() if now is None else now
    v = _MEM.get(str(key))
    n = 1 if not v or now - v[2] > THROTTLE_WINDOW_S else int(v[0]) + 1
    wait = _wait_of(n)
    _MEM[str(key)] = [n, now + wait, now]
    if len(_MEM) > THROTTLE_MAX_ROWS:
        for k in sorted(_MEM, key=lambda k: _MEM[k][2])[: len(_MEM) - THROTTLE_MAX_ROWS]:
            _MEM.pop(k, None)
    return int(wait)


def mem_clear(key: str) -> None:
    _MEM.pop(str(key), None)


# ------------------------------------------------------------------ cookie assinado (lembrar neste aparelho)
def make_token(email: str, days: int = COOKIE_DAYS, secret: Optional[bytes] = None) -> str:
    payload = f"{str(email).lower()}|{int(time.time()) + days * 86400}"
    sig = hmac.new(secret or _secret(), payload.encode(), hashlib.sha256).hexdigest()[:40]
    return base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=") + "." + sig


def read_token(token: str, secret: Optional[bytes] = None) -> Optional[str]:
    try:
        b64, sig = str(token).split(".", 1)
        payload = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode()
        good = hmac.new(secret or _secret(), payload.encode(), hashlib.sha256).hexdigest()[:40]
        if not hmac.compare_digest(sig, good):
            return None
        email, exp = payload.rsplit("|", 1)
        return email if int(exp) >= time.time() else None
    except Exception:
        return None


# ------------------------------------------------------------------ Google (login nativo do Streamlit)
def google_ready() -> bool:
    try:
        import streamlit as st
        from streamlit.auth_util import is_authlib_installed

        return bool(is_authlib_installed() and "auth" in st.secrets)
    except Exception:
        return False


def owner_email() -> str:
    return os.getenv("TIL_DONO_EMAIL", "").strip().lower()
