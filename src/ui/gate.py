"""
Rodada 18 — porta de entrada para a versão PÚBLICA (apresentação).

* Quem abre no próprio PC (localhost / 127.0.0.1) entra direto, com tudo liberado — como sempre.
* Quem chega pelo LINK PÚBLICO (túnel da Cloudflare, Tailscale, Streamlit Cloud) é "visitante":
  - precisa da senha de apresentação se `TIL_SENHA` estiver definida (variável de ambiente do processo ou
    `st.secrets`) — a senha nunca é impressa, registrada nem comparada em texto puro (hash + compare_digest);
  - não dispara nada pesado (atualizações, downloads, treinos, recálculos): `visitor_blocked()` devolve True e a tela
    mostra um aviso no lugar do botão.
* `TIL_MODO_PUBLICO=1` trata TODO acesso como visitante (útil em servidor, onde não existe "o PC do dono").
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time

LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]", "::1", "0.0.0.0")


def public_mode() -> bool:
    return os.getenv("TIL_MODO_PUBLICO", "0").strip().lower() in ("1", "true", "sim", "yes")


PROXY_HEADERS = ("cf-connecting-ip", "cf-ray", "x-forwarded-for", "x-forwarded-host", "x-real-ip", "forwarded",
                 "tailscale-user-login", "tailscale-funnel-request")


def _headers() -> dict:
    try:
        import streamlit as st

        return {str(k).lower(): v for k, v in dict(st.context.headers).items()}
    except Exception:
        return {}


def is_visitor(headers: dict | None = None) -> bool:
    """True para quem chega de fora do PC (link público) ou para todos no modo público. Qualquer cabeçalho de
    intermediário (Cloudflare, Tailscale, proxy) já conta como visitante, mesmo que o Host pareça local."""
    if public_mode():
        return True
    hd = _headers() if headers is None else {str(k).lower(): v for k, v in headers.items()}
    if any(k in hd for k in PROXY_HEADERS):
        return True
    h = str(hd.get("host", "")).strip().lower()
    h = h.split("]")[0] + "]" if h.startswith("[") else h.split(":")[0]
    return bool(h) and h not in LOCAL_HOSTS


def _expected() -> str:
    v = os.getenv("TIL_SENHA", "")
    if not v:
        try:
            import streamlit as st

            v = str(st.secrets.get("TIL_SENHA", "") or "")
        except Exception:
            v = ""
    return v


def password_defined() -> bool:
    return bool(_expected())


def check(typed: str, expected: str | None = None) -> bool:
    exp = _expected() if expected is None else expected
    if not exp:
        return False
    a = hashlib.sha256(str(typed or "").encode("utf-8")).digest()
    b = hashlib.sha256(exp.encode("utf-8")).digest()
    return hmac.compare_digest(a, b)


COOKIE = "til_acesso"
COOKIE_HOURS = 12


def token(day: str | None = None, expected: str | None = None) -> str:
    """Marca de acesso do dia, DERIVADA da senha (HMAC) — a senha nunca vai para o cookie. Trocar a senha invalida."""
    exp = _expected() if expected is None else expected
    day = day or time.strftime("%Y-%m-%d")
    return hmac.new(exp.encode("utf-8"), f"til-gate|{day}".encode("utf-8"), hashlib.sha256).hexdigest()[:40]


def cookie_ok(value: str | None, expected: str | None = None) -> bool:
    """Aceita a marca de hoje ou de ontem (sessão que passou da meia-noite)."""
    exp = _expected() if expected is None else expected
    if not value or not exp:
        return False
    today = time.strftime("%Y-%m-%d")
    yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
    return any(hmac.compare_digest(str(value), token(d, exp)) for d in (today, yesterday))


def _remember_visitor() -> None:
    """Grava o cookie (mesma origem do app) para a recarga do celular não pedir a senha de novo por 12 h."""
    try:
        import streamlit.components.v1 as components

        components.html(f"<script>document.cookie='{COOKIE}={token()}; path=/; max-age={COOKIE_HOURS * 3600}; "
                        "SameSite=Lax; Secure';</script>", height=0)
    except Exception:
        pass


def _cookie_value() -> str | None:
    try:
        import streamlit as st

        return st.context.cookies.get(COOKIE)
    except Exception:
        return None


def visitor_can_train() -> bool:
    """Rodada 27r: quem entra pelo link (Tailscale/ngrok/Cloudflare) usa os Bastidores como usuário — treinar as IAs,
    rodar experimentos, ver curvas. TIL_VISITANTE_TREINA=0 volta a bloquear. Sincronizar a base, gravar no banco, zerar
    medições e contas continuam só no PC/dono."""
    return os.getenv("TIL_VISITANTE_TREINA", "1").strip().lower() not in ("0", "false", "nao", "não", "no")


def visitor_blocked(what: str = "Esta ação", training: bool = False) -> bool:
    """Chame antes de qualquer botão pesado. Visitante: mostra o aviso e devolve True (não execute).
    `training=True` = treino/experimento das IAs: liberado para visitante (rodada 27r), salvo TIL_VISITANTE_TREINA=0."""
    if not is_visitor():
        return False
    if training and visitor_can_train():
        return False
    try:
        import streamlit as st

        st.info(f"🔒 {what} fica desligada na versão de apresentação (só no PC do laboratório).")
    except Exception:
        pass
    return True


def accounts_mode() -> bool:
    """Rodada 21: TIL_CONTAS=1 (o script liga) → cada visitante entra com a PRÓPRIA conta (senha ou Google)."""
    return os.getenv("TIL_CONTAS", "0").strip().lower() in ("1", "true", "sim", "yes")


def current_user() -> dict:
    import streamlit as st

    return st.session_state.get("_til_user") or {}


def is_owner() -> bool:
    """Dono = quem usa o PC (localhost) ou quem entrou pelo link com o e-mail de TIL_DONO_EMAIL."""
    if not is_visitor():
        return True
    from src.ui.accounts import owner_email

    return bool(owner_email()) and current_user().get("email") == owner_email()


def _set_cookie(name: str, value: str, max_age: int) -> None:
    try:
        import streamlit.components.v1 as components

        components.html(f"<script>document.cookie='{name}={value}; path=/; max-age={max_age}; SameSite=Lax; Secure';</script>",
                        height=0)
    except Exception:
        pass


def logout() -> None:
    import streamlit as st

    from src.ui import accounts as A

    user = current_user()
    for k in ("_til_user", "_gate_ok"):
        st.session_state.pop(k, None)
    _set_cookie(A.COOKIE, "", 0)
    if user.get("metodo") == "google":
        try:
            st.logout()
        except Exception:
            pass


def _accounts_gate() -> None:
    """Tela de entrar / criar conta / Google. Só passa quem tem conta ativa."""
    import streamlit as st

    from src.ui import accounts as A

    if st.session_state.get("_til_user"):
        # rodada 27p: conta bloqueada no meio da sessão cai em até 2 min (antes só no próximo login)
        import time as _t

        if _t.time() - float(st.session_state.get("_til_checked") or 0) > 120:
            st.session_state["_til_checked"] = _t.time()
            em = (st.session_state.get("_til_user") or {}).get("email")
            if em and not A.is_active(em):
                logout()
                st.error("Esta conta foi bloqueada pelo dono do laboratório.")
                st.stop()
        tok = st.session_state.pop("_til_set_cookie", None)
        if tok:
            _set_cookie(A.COOKIE, tok, A.COOKIE_DAYS * 86400)
        return
    try:                                                  # já entrou neste aparelho (cookie assinado, 30 dias)
        email = A.read_token(st.context.cookies.get(A.COOKIE) or "")
    except Exception:
        email = None
    if email and A.is_active(email):
        A.touch(email)
        st.session_state["_til_user"] = {"email": email, "metodo": "cookie"}
        return
    if A.google_ready():                                  # voltou do Google com login feito
        try:
            if st.user.is_logged_in:
                msg = A.register_google(st.user.get("email"), st.user.get("name"))
                if not msg:
                    st.session_state["_til_user"] = {"email": str(st.user.get("email")).lower(), "metodo": "google"}
                    st.session_state["_til_set_cookie"] = A.make_token(st.user.get("email"))
                    st.rerun()
                st.error(msg)
        except AttributeError:
            pass
    st.markdown("<div style='max-width:460px;margin:8vh auto 0 auto'>"
                "<h2 style='color:#22D3EE;margin-bottom:0'>Tactical Intelligence Lab</h2>"
                "<p style='color:#94A3B8'>Laboratório de análise tática · entre com a sua conta</p></div>",
                unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        if A.google_ready():
            if st.button("Entrar com Google", type="primary", width="stretch", key="til_google"):
                st.login("google")
            st.caption("ou use e-mail e senha:")
        t_in, t_new = st.tabs(["Entrar", "Criar conta"])
        fails = int(st.session_state.get("_gate_fails", 0))
        with t_in:
            with st.form("til_login"):
                em = st.text_input("E-mail")
                pw = st.text_input("Senha", type="password")
                ok = st.form_submit_button("Entrar", type="primary", width="stretch")
            if ok:
                key = _tkey("email", str(em or "").strip().lower())
                wait = _throttle_wait(key)
                if wait:                                  # rodada 27x: trava no servidor (recarregar não zera)
                    st.error(f"Muitas tentativas erradas. Tente de novo em {wait} s.")
                    st.stop()
                if fails >= 5:
                    time.sleep(min(10, fails))
                time.sleep(_global_slowdown())
                msg = A.verify(em, pw)
                if not msg:
                    _throttle_clear(key)
                    st.session_state["_til_user"] = {"email": em.strip().lower(), "metodo": "senha"}
                    st.session_state["_til_set_cookie"] = A.make_token(em)
                    st.session_state.pop("_gate_fails", None)
                    st.rerun()
                _throttle_fail(key)
                _note_global_fail()
                st.session_state["_gate_fails"] = fails + 1
                st.error(msg)
        with t_new:
            with st.form("til_signup"):
                nm = st.text_input("Seu nome")
                em2 = st.text_input("E-mail", key="til_su_email")
                p1 = st.text_input("Senha (8+ caracteres)", type="password", key="til_su_p1")
                p2 = st.text_input("Repita a senha", type="password", key="til_su_p2")
                code = st.text_input("Código de convite", type="password", key="til_su_code") if A.invite_required() else ""
                go = st.form_submit_button("Criar conta", type="primary", width="stretch")
            if go:
                if p1 != p2:
                    st.error("As senhas não conferem.")
                else:
                    # rodada 28v (TIL-SEC-090): mesmo freio do login, por origem (recarregar não zera); mensagem que
                    # não confirma e-mail existente; registro só com o código do motivo
                    msg = A.signup(nm, em2, p1, code, key=_tkey("cadastro"))
                    if msg and "Muitas tentativas" not in msg:
                        _note_global_fail()
                        time.sleep(_global_slowdown())
                    if not msg:
                        st.session_state["_til_user"] = {"email": em2.strip().lower(), "metodo": "senha"}
                        st.session_state["_til_set_cookie"] = A.make_token(em2)
                        st.rerun()
                    st.error(msg)
    st.stop()


def _ip_or_none(value) -> str | None:
    """Endereço IP válido e normalizado (IPv4, IPv6, IPv4 mapeado em IPv6 → IPv4); qualquer outra coisa = None."""
    import ipaddress

    try:
        ip = ipaddress.ip_address(str(value or "").strip())
    except ValueError:
        return None
    mapped = getattr(ip, "ipv4_mapped", None)
    return str(mapped or ip)


def client_origin(headers: dict | None = None, tunnel: str | None = None) -> str:
    """Origem do visitante para o limite de tentativas — POR TÚNEL DECLARADO (GUARD-ORIGIN-005, aprovado pelo ChatGPT).

    Só vale cabeçalho que o túnel declarado em `TIL_TUNEL` ESCREVE, e só se for um IP válido:
    * cloudflare: `cf-connecting-ip` (o cloudflared sobrescreve);
    * ngrok: o ÚLTIMO endereço de `x-forwarded-for` (o ngrok acrescenta o IP real à DIREITA; o da esquerda é do
      visitante e pode ser forjado). Último malformado = sem origem (nunca recua para um endereço anterior);
    * tailscale (Funnel): sem origem — o Funnel não manda os cabeçalhos de identidade (são do Serve) e o último XFF
      só passa a valer depois de um teste observável no PC do dono;
    * ausente ou desconhecido: sem origem — nenhum cabeçalho decide a chave.
    "sem-origem" vira chave POR SESSÃO + freio geral que só atrasa (nunca uma chave única para todos)."""
    hd = _headers() if headers is None else {str(k).lower(): v for k, v in headers.items()}
    tun = (os.getenv("TIL_TUNEL", "") if tunnel is None else tunnel).strip().lower()
    if tun == "cloudflare":
        return _ip_or_none(hd.get("cf-connecting-ip")) or "sem-origem"
    if tun == "ngrok":
        parts = [x.strip() for x in str(hd.get("x-forwarded-for") or "").split(",") if x.strip()]
        return (_ip_or_none(parts[-1]) if parts else None) or "sem-origem"
    return "sem-origem"


def _session_tag() -> str:
    """Sem origem confiável, a chave usa a sessão — nunca uma chave única para todos (lockout coletivo)."""
    try:
        import secrets as _s

        import streamlit as st

        if "_til_sid" not in st.session_state:
            st.session_state["_til_sid"] = _s.token_hex(8)
        return "sessao-" + st.session_state["_til_sid"]
    except Exception:                                     # noqa: BLE001
        return "sem-origem"


def _tkey(kind: str, ident: str = "") -> str:
    o = client_origin()
    if o == "sem-origem":
        o = _session_tag()
    return f"{kind}:{ident}|{o}" if ident else f"{kind}|{o}"


_GLOBAL_FAILS: list = []


def _global_slowdown(now: float | None = None) -> float:
    """Freio GERAL que só atrasa (nunca bloqueia ninguém): quantos erros de senha houve no servidor nos últimos 15 min.
    Cobre quem troca de sessão sem origem confiável; ninguém consegue trancar os outros com isso."""
    now = time.time() if now is None else now
    while _GLOBAL_FAILS and now - _GLOBAL_FAILS[0] > 900:
        _GLOBAL_FAILS.pop(0)
    return min(8.0, len(_GLOBAL_FAILS) / 25.0)


def _note_global_fail(now: float | None = None) -> None:
    _GLOBAL_FAILS.append(time.time() if now is None else now)
    del _GLOBAL_FAILS[:-5000]


def _throttle_wait(key: str) -> int:
    from src.ui import accounts as A

    try:
        return max(A.throttle_wait(key), A.mem_wait(key))
    except Exception:                                    # banco indisponível: limitador em memória (nunca sem limite)
        return A.mem_wait(key)


def _throttle_fail(key: str) -> None:
    from src.ui import accounts as A

    try:
        A.throttle_fail(key)
    except Exception:
        A.mem_fail(key)


def _throttle_clear(key: str) -> None:
    from src.ui import accounts as A

    A.mem_clear(key)
    try:
        A.throttle_clear(key)
    except Exception:
        pass


def site_requires_lock() -> bool:
    """Rodada 27y (licenças): no SITE com o perfil privado (B) a base tem FotMob/ESPN/Transfermarkt (uso pessoal) —
    o app só abre com senha ou contas. No PC (sem `TIL_SITE_REPO`/`TIL_NUCLEO_URL`) e no perfil público (A), não."""
    try:
        from src.data_hub import license_policy as lic
        from src.tools.baixar_nucleo import _secret, site_repo

        on_site = bool(site_repo() or _secret("TIL_NUCLEO_URL"))
        return on_site and lic.site_profile() == lic.PROFILE_PRIVATE
    except Exception:
        return False


def authenticated() -> bool:
    """Rodada 29 (vitrine): a sessão JÁ passou (ou vai passar sem formulário) pelo gate? Só LÊ — não grava cookie
    nem mexe na sessão. No PC (não visitante) é sempre True. Na dúvida (erro), False: a vitrine trata como anônimo e
    as telas privadas continuam pedindo login no `require()`."""
    try:
        if not is_visitor():
            return True
        import streamlit as st

        ss = st.session_state
        if accounts_mode():
            if ss.get("_til_user"):
                return True
            from src.ui import accounts as A

            try:                                          # volta do Google com login feito: o gate precisa registrar
                if A.google_ready() and st.user.is_logged_in:
                    return True
            except Exception:                             # noqa: BLE001
                pass
            email = A.read_token(st.context.cookies.get(A.COOKIE) or "")
            return bool(email and A.is_active(email))
        if ss.get("_gate_ok"):
            return True
        return password_defined() and cookie_ok(_cookie_value())
    except Exception:                                     # noqa: BLE001
        return False


def require() -> None:
    """Chamado no topo do app. Visitante sem senha certa não passa daqui."""
    import streamlit as st

    if not is_visitor():
        return
    if accounts_mode():                                  # rodada 21: contas individuais
        _accounts_gate()
        return
    if st.session_state.get("_gate_ok"):
        if st.session_state.pop("_gate_set_cookie", False):
            _remember_visitor()
        return
    if password_defined() and cookie_ok(_cookie_value()):     # já entrou neste aparelho nas últimas 12 h
        st.session_state["_gate_ok"] = True
        return
    if not password_defined():
        if site_requires_lock():                         # rodada 27y: site PRIVADO sem trava não abre (licenças)
            st.error("Site privado sem trava: defina TIL_SENHA (ou TIL_CONTAS) nos Secrets do Streamlit. "
                     "Os dados deste perfil são de uso pessoal e não podem ficar abertos.")
            st.stop()
        if public_mode():                                # servidor sem senha configurada: aberto, mas avisa
            st.session_state["_gate_ok"] = True
        else:                                            # link do PC sem senha: não abre (protege o PC)
            st.error("Versão de apresentação sem senha configurada. Rode o script de apresentação, que pede a senha.")
            st.stop()
        return
    st.markdown("<div style='max-width:420px;margin:12vh auto 0 auto'>"
                "<h2 style='color:#22D3EE;margin-bottom:0'>Tactical Intelligence Lab</h2>"
                "<p style='color:#94A3B8'>Laboratório de análise tática · versão de apresentação</p></div>",
                unsafe_allow_html=True)
    fails = int(st.session_state.get("_gate_fails", 0))
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        with st.form("til_gate"):
            typed = st.text_input("Senha de acesso", type="password")
            ok = st.form_submit_button("Entrar", type="primary", width="stretch")
        if ok:
            gkey = _tkey("gate")
            wait = _throttle_wait(gkey)
            if wait:                                     # rodada 27x: trava no servidor (recarregar não zera)
                st.error(f"Muitas tentativas erradas. Tente de novo em {wait} s.")
                st.stop()
            if fails >= 5:
                time.sleep(min(10, fails))               # tentativa repetida fica lenta (sem bloquear o servidor todo)
            time.sleep(_global_slowdown())
            if check(typed):
                _throttle_clear(gkey)
                st.session_state["_gate_ok"] = True
                st.session_state["_gate_set_cookie"] = True
                st.session_state.pop("_gate_fails", None)
                st.rerun()
            _throttle_fail(gkey)
            _note_global_fail()
            st.session_state["_gate_fails"] = fails + 1
            st.error("Senha incorreta.")
    st.stop()
