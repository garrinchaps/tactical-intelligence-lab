"""Rodada 28l — reproduz o SITE no GitHub Actions e mede a memória tela a tela (o Streamlit Cloud não mostra os registros
daqui). Roda o branch `site` como o Streamlit Cloud roda (mesmos requisitos, mesma base do dataset privado), entra com uma
senha descartável, abre cada tela num navegador de verdade e anota o pico de memória do processo e os erros do registro.

    python scripts/diagnostico_site.py --app ./app --telas scout,rankings,assistente

Nada de dado é impresso: só memória, tempo, se a tela mostrou erro e as linhas de erro (Traceback) do registro.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

LIMITE_MB = 2700        # memória do plano grátis do Streamlit Community Cloud (aprox.)


class RSS(threading.Thread):
    """Soma a memória (RSS) do processo do Streamlit e dos filhos a cada 0,5 s."""

    def __init__(self, pid: int):
        super().__init__(daemon=True)
        import psutil

        self.p = psutil.Process(pid)
        self.now = 0.0
        self.peak = 0.0
        self.stop = False

    def run(self):
        while not self.stop:
            try:
                tot = self.p.memory_info().rss
                for c in self.p.children(recursive=True):
                    try:
                        tot += c.memory_info().rss
                    except Exception:
                        pass
                self.now = tot / 1e6
                self.peak = max(self.peak, self.now)
            except Exception:
                pass
            time.sleep(0.5)


def _page_state(page) -> str:
    txt = page.inner_text("body")[:20000]
    if re.search(r"Error running app|Oh no\.|Traceback|Exception:|Erro na tela", txt):
        m = re.search(r"(Error running app|Oh no\.|[A-Za-z]+Error[^\n]{0,160}|Erro na tela[^\n]{0,160})", txt)
        return "ERRO: " + (m.group(1) if m else "?")
    return "ok"


def _wait_idle(page, max_s: int) -> float:
    """Espera o Streamlit parar de rodar e devolve o tempo REAL até isso (rodada 28s: antes o mínimo era 5 s).
    Conta como pronto: sem o indicador 'Running', sem a tela de carregamento e sem a barra de preparo, estável por 1 s."""
    t0 = time.time()
    time.sleep(0.4)
    quiet_since = None
    while time.time() - t0 < max_s:
        try:
            busy = page.locator("[data-testid='stStatusWidget']").count() or \
                page.locator("text=Entrar agora").count() or page.locator("[data-testid='stProgress']").count()
        except Exception:
            busy = 1
        now = time.time()
        if busy:
            quiet_since = None
        elif quiet_since is None:
            quiet_since = now
        elif now - quiet_since >= 1.0:
            return quiet_since - t0
        time.sleep(0.25)
    return time.time() - t0


def _rerun(page, max_s: int) -> float:
    """Tempo de um clique qualquer na tela já aberta (a tecla R refaz a tela no Streamlit, como um clique)."""
    try:
        page.locator("body").press("r")
    except Exception:
        return float("nan")
    return _wait_idle(page, max_s)


def _choose_team(page, team: str, max_s: int) -> None:
    """Digita o time no primeiro campo de texto (ex.: 'Meu time'), aperta Enter e escolhe a 1ª opção da lista."""
    box = page.locator("input[type='text']").first
    box.fill(team)
    box.press("Enter")
    _wait_idle(page, max_s)
    sel = page.locator("[data-testid='stSelectbox']").first
    if sel.count():
        sel.click()
        time.sleep(1)
        opt = page.locator("li[role='option']").first
        if opt.count():
            print("   escolhido:", opt.inner_text()[:60], flush=True)
            opt.click()
            _wait_idle(page, max_s)


def _perf_summary(path: Path, top: int = 25) -> list:
    """Só nomes de telas/funções/consultas e segundos (nada de dado)."""
    import json

    rows = []
    try:
        for ln in path.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            nm = str(d.get("name") or d.get("nome") or "?")[:90].replace("|", "/")
            rows.append((float(d.get("seconds") or d.get("s") or 0), str(d.get("kind") or d.get("tipo") or "?"), nm))
    except OSError:
        return ["(sem registro)"]
    rows.sort(reverse=True)
    return ["| Tipo | Nome | Segundos |", "|---|---|---|"] + [f"| {k} | {n} | {s_:.1f} |" for s_, k, n in rows[:top]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default=".")
    ap.add_argument("--telas", default="scout,rankings,assistente,buscar,escalacao,comparar")
    ap.add_argument("--espera", type=int, default=240)
    a = ap.parse_args(argv)
    senha = os.environ["TIL_SENHA"]
    log = open("streamlit.log", "w")
    env = dict(os.environ)
    env.pop("GITHUB_ACTIONS", None)                  # como no site: modo de pouca memória ligado
    env.pop("CI", None)
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless", "true",
                             "--server.port", "8501", "--browser.gatherUsageStats", "false"],
                            cwd=a.app, env=env, stdout=log, stderr=subprocess.STDOUT)
    mon = RSS(proc.pid)
    mon.start()
    linhas = []
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as pw:
            exe = os.getenv("PW_CHROMIUM")
            br = pw.chromium.launch(**({"executable_path": exe} if exe else {}))
            pg = br.new_page(viewport={"width": 1400, "height": 1000})
            t0 = time.time()
            for _ in range(60):
                try:
                    pg.goto("http://localhost:8501/", timeout=30000)
                    break
                except Exception:
                    time.sleep(2)
            # início: download da base + tela de carregamento (pode levar minutos)
            el = _wait_idle(pg, a.espera * 3)
            if pg.locator("input[type='password']").count():
                pg.locator("input[type='password']").first.fill(senha)
                pg.get_by_role("button", name="Entrar").first.click()
                el += _wait_idle(pg, a.espera * 3)
            linhas.append(("início (base + login)", time.time() - t0, float("nan"), mon.now, mon.peak, _page_state(pg)))
            print(f"início: {time.time() - t0:.1f} s · agora {mon.now:.0f} MB · pico {mon.peak:.0f} MB", flush=True)
            for tela in [t.strip() for t in a.telas.split(",") if t.strip()]:
                t1 = time.time()
                clique = float("nan")
                try:
                    alvo, _, time_q = tela.partition(">")   # rodada 28m: "escalacao>Barcelona" escolhe o time
                    pg.goto(f"http://localhost:8501/{alvo}", timeout=60000)
                    _wait_idle(pg, a.espera)
                    if time_q:
                        _choose_team(pg, time_q, a.espera)
                    abrir = time.time() - t1
                    clique = _rerun(pg, a.espera)
                    est = _page_state(pg)
                except Exception as exc:              # noqa: BLE001
                    abrir = time.time() - t1
                    est = f"ERRO: {type(exc).__name__}"
                if proc.poll() is not None:
                    est = f"PROCESSO CAIU (código {proc.returncode})"
                linhas.append((tela, abrir, clique, mon.now, mon.peak, est))
                print(f"{tela}: abrir {abrir:.1f} s · clique {clique:.1f} s · agora {mon.now:.0f} MB · "
                      f"pico {mon.peak:.0f} MB · {est}", flush=True)
                if proc.poll() is not None:
                    break
            br.close()
    finally:
        mon.stop = True
        proc.terminate()
        log.close()
    out = ["## Diagnóstico do site (branch `site`, base real do dataset)", "",
           f"Limite aproximado do Streamlit Community Cloud: {LIMITE_MB} MB", "",
           "| Tela | Abrir (s) | Clique na tela aberta (s) | Memória depois (MB) | Pico até aqui (MB) | Estado |",
           "|---|---|---|---|---|---|"]
    out += [f"| {n} | {s:.1f} | {c:.1f} | {m:.0f} | {p:.0f} | {e} |" for n, s, c, m, p, e in linhas]
    out += ["", "Partes mais lentas medidas pelo próprio app (data/perf.jsonl: telas, análises e consultas ≥ 0,5 s):",
            "", *_perf_summary(Path(a.app) / "data" / "perf.jsonl")]
    errs = [ln.rstrip() for ln in Path("streamlit.log").read_text(errors="replace").splitlines()
            if re.search(r"Traceback|Error|Killed|MemoryError|\[site\]", ln)]
    out += ["", "Linhas de erro / [site] do registro (até 60):", "```", *errs[-60:], "```"]
    rep = "\n".join(out)
    print(rep)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as f:
            f.write(rep + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
