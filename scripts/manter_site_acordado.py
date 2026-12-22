"""Rodada 28s — mantém o site acordado (o plano grátis do Streamlit põe o app para "dormir" depois de horas sem visita;
acordar leva ~1 min + preparar a base). Abre o endereço num navegador, aperta "acordar" se o app estiver dormindo e
espera a tela de entrada aparecer. Não entra no site, não lê dado nenhum.

Rodada 28v (TIL-OPS-088) — virou também MONITOR: para cada rota registra hora (UTC), código HTTP, duração, o SHA
publicado (arquivo SITE_VERSION da branch `site`, passado por --sha-publicado) e um ESTADO que separa:

    ok                  tela do laboratório no ar
    senha_til           tela de senha/contas do TIL (o site está de pé; o robô não entra)
    base_em_preparo     o servidor está baixando/preparando a base (1–3 min na 1ª abertura)
    base_indisponivel   o preparo da base falhou (a tela mostra o código do incidente)
    dormindo            o Streamlit pôs o app para dormir (o robô aperta "acordar")
    login_streamlit     o endereço manda para o LOGIN DO STREAMLIT (app marcado como privado nas configurações do
                        Streamlit Cloud — decisão/configuração do dono, não defeito do código)
    erro_config         o site está sem trava (sem TIL_SENHA/TIL_CONTAS)
    erro_app            o Streamlit mostrou "Oh no" / "Error running app"
    erro_http           resposta 4xx/5xx
    respondeu           só HTTP (rotas além da 1ª): 2xx, a tela não foi aberta
    sem_resposta        sem conexão / tempo esgotado
    carregando          respondeu, mas nenhuma tela conhecida apareceu dentro do tempo

Nada de senha, cookie, IP ou texto da página vai para o resumo: só rota, hora, código, duração, estado e o SHA.

    python scripts/manter_site_acordado.py --url https://tactical-intelligence-lab.streamlit.app --sha-publicado abc1234
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

DEFAULT_URL = "https://tactical-intelligence-lab.streamlit.app"
ROUTES = ["/", "/buscar", "/assistente", "/comparar", "/escalacao", "/scout"]

# estado -> (falha o workflow?, anotação do GitHub)
STATES: Dict[str, Tuple[bool, str]] = {
    "ok": (False, ""), "senha_til": (False, ""), "base_em_preparo": (False, "warning"),
    "dormindo": (False, "warning"), "login_streamlit": (False, "warning"), "carregando": (False, "warning"),
    "respondeu": (False, ""),
    "base_indisponivel": (True, "error"), "erro_config": (True, "error"), "erro_app": (True, "error"),
    "erro_http": (True, "error"), "sem_resposta": (True, "error"),
}
DETAILS = {
    "ok": "tela do laboratório no ar",
    "senha_til": "tela de entrada do TIL (senha/contas) — o site está de pé",
    "base_em_preparo": "o servidor está preparando a base (normal na 1ª abertura, 1–3 min)",
    "base_indisponivel": "o preparo da base falhou — ver o código do incidente nos registros do servidor",
    "dormindo": "o Streamlit pôs o app para dormir",
    "login_streamlit": "o endereço exige login do Streamlit: o app está PRIVADO nas configurações do Streamlit Cloud "
                       "(configuração do dono; o robô não consegue visitar)",
    "erro_config": "site privado sem trava (TIL_SENHA/TIL_CONTAS ausentes nos Secrets)",
    "erro_app": "o Streamlit mostrou erro ao rodar o app",
    "erro_http": "o servidor respondeu com erro (4xx/5xx)",
    "respondeu": "respondeu (só HTTP: nesta rota a tela não é aberta no navegador)",
    "sem_resposta": "sem conexão ou tempo esgotado",
    "carregando": "respondeu, mas nenhuma tela conhecida apareceu no tempo",
}

_LOGIN_MARKS = ("/-/login", "share.streamlit.io/-/auth", "/-/auth/")
_LOGIN_TEXT = ("You do not have access to this app", "Sign in to Streamlit", "Continue with Google\nContinue with GitHub")


def classify(status: Optional[int], location: str = "", text: str = "") -> str:
    """Estado a partir do que se VÊ (código HTTP, para onde redireciona, texto da página). Função pura."""
    loc = (location or "").lower()
    if status is None and not text:
        return "sem_resposta"
    if any(m in loc for m in _LOGIN_MARKS) or any(m in (text or "") for m in _LOGIN_TEXT):
        return "login_streamlit"
    if status is not None and status >= 400:
        return "erro_http"
    t = text or ""
    if "Oh no" in t or "Error running app" in t:
        return "erro_app"
    if "get this app back up" in t or "gone to sleep" in t:
        return "dormindo"
    if "Base indisponível" in t:
        return "base_indisponivel"
    if "Base em preparação" in t or "Preparando a base de dados" in t:
        return "base_em_preparo"
    if "Site privado sem trava" in t:
        return "erro_config"
    if "Senha de acesso" in t or "Entrar com Google" in t or "Criar conta" in t:
        return "senha_til"
    if "Tactical Intelligence Lab" in t:
        return "ok"
    return "carregando"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):                   # noqa: D401 — não segue: o destino é a pista
        return None


def http_probe(url: str, timeout: float = 30.0) -> Dict[str, Any]:
    """GET sem seguir redirecionamento: código, destino do redirecionamento e duração (não guarda o corpo)."""
    t0 = time.time()
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "til-monitor/1"})
    status: Optional[int] = None
    location = ""
    try:
        with opener.open(req, timeout=timeout) as r:
            status = r.status
    except urllib.error.HTTPError as e:                     # 3xx (não seguido), 4xx e 5xx caem aqui
        status = e.code
        location = e.headers.get("Location", "") if e.headers else ""
    except Exception:                                       # noqa: BLE001 — conexão recusada, DNS, tempo esgotado
        status = None
    return {"http": status, "location": urljoin(url, location) if location else "", "s": round(time.time() - t0, 1)}


def browser_probe(url: str, espera: int) -> Dict[str, Any]:
    """Abre num navegador de verdade, acorda o app se precisar e espera uma tela conhecida."""
    from playwright.sync_api import sync_playwright

    t0 = time.time()
    estado, acordou, status, final_url = "sem_resposta", False, None, ""
    with sync_playwright() as pw:
        exe = os.getenv("PW_CHROMIUM")
        br = pw.chromium.launch(**({"executable_path": exe} if exe else {}))
        pg = br.new_page()
        try:
            resp = pg.goto(url, wait_until="domcontentloaded", timeout=90000)
            status = resp.status if resp is not None else None
        except Exception:                                   # noqa: BLE001
            status = None
        time.sleep(5)
        while time.time() - t0 < espera:
            final_url = pg.url or ""
            texto = ""
            for fr in pg.frames:
                try:
                    texto += fr.locator("body").inner_text(timeout=3000)[:4000]
                except Exception:                           # noqa: BLE001
                    pass
            estado = classify(status, final_url, texto)
            if estado == "dormindo" and not acordou:
                try:
                    btn = pg.get_by_role("button", name="get this app back up")
                    if btn.count():
                        btn.first.click()
                        acordou = True
                        print("o site estava dormindo: apertei para acordar", flush=True)
                except Exception:                           # noqa: BLE001
                    pass
            elif estado not in ("carregando", "dormindo", "base_em_preparo", "sem_resposta"):
                break
            time.sleep(10)
        time.sleep(20)                                      # fica um pouco na página (conta como visita)
        br.close()
    return {"estado": estado, "acordou": acordou, "http": status, "s": round(time.time() - t0, 1),
            "login": any(m in final_url.lower() for m in _LOGIN_MARKS)}


def row(rota: str, http: Optional[int], s: float, estado: str, sha: str, extra: str = "") -> Dict[str, Any]:
    return {"rota": rota, "hora_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "http": http,
            "duracao_s": s, "estado": estado, "detalhe": DETAILS.get(estado, "") + extra,
            "sha_publicado": sha or "desconhecido"}


def summary_markdown(rows: List[Dict[str, Any]], sha: str, sha_main: str = "") -> str:
    lines = ["### Site — monitor de disponibilidade", "",
             f"SHA publicado (SITE_VERSION da branch `site`): `{sha or 'desconhecido'}`"
             + (f" · ponta da `main`: `{sha_main[:7]}`" if sha_main else ""), ""]
    if sha and sha_main and not sha_main.startswith(sha[:7]):
        lines += ["⚠️ O site NÃO está na ponta da `main` (rodar `site-branch.yml` se a versão nova já foi aprovada).", ""]
    lines += ["| Rota | Hora (UTC) | HTTP | Duração | Estado | O que significa |", "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| `{r['rota']}` | {r['hora_utc']} | {r['http'] if r['http'] is not None else '—'} | "
                     f"{r['duracao_s']:.1f} s | {r['estado']} | {r['detalhe']} |")
    lines += ["", "_Causa de um erro só fica confirmada com os registros do servidor (Manage app → logs); este monitor "
              "confirma a indisponibilidade, não o diagnóstico._", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.getenv("TIL_SITE_URL") or DEFAULT_URL)
    ap.add_argument("--espera", type=int, default=300)
    ap.add_argument("--rotas", nargs="*", default=ROUTES, help="rotas para o teste HTTP (o navegador abre só a 1ª)")
    ap.add_argument("--sha-publicado", default=os.getenv("TIL_SITE_SHA", ""))
    ap.add_argument("--sha-main", default=os.getenv("GITHUB_SHA", ""))
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args(argv)
    sha = (a.sha_publicado or "").strip()[:12]
    base = a.url.rstrip("/")
    rows: List[Dict[str, Any]] = []
    first = True
    for rota in a.rotas or ["/"]:
        url = base + (rota if rota.startswith("/") else "/" + rota)
        h = http_probe(url)
        estado = classify(h["http"], h["location"])
        if estado in ("login_streamlit", "erro_http", "sem_resposta") or a.sem_navegador or not first:
            # HTTP já decide (ou não há navegador): 2xx sem navegador = "respondeu", a tela não foi conferida
            rows.append(row(rota, h["http"], h["s"], "respondeu" if estado == "carregando" else estado, sha))
        else:
            b = browser_probe(url, a.espera)
            extra = " (estava dormindo — apertei acordar)" if b["acordou"] else ""
            rows.append(row(rota, b["http"] if b["http"] is not None else h["http"], b["s"], b["estado"], sha, extra))
        first = False
    for r in rows:
        print(json.dumps(r, ensure_ascii=False), flush=True)
        fail, level = STATES.get(r["estado"], (True, "error"))
        if level and os.environ.get("GITHUB_ACTIONS"):
            print(f"::{level}::Site {r['rota']}: {r['estado']} — {r['detalhe']}", flush=True)
    md = summary_markdown(rows, sha, a.sha_main)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as f:
            f.write(md + "\n")
    else:
        print(md)
    return 1 if any(STATES.get(r["estado"], (True, ""))[0] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
