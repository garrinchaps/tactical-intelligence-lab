"""Rodada 28s — mantém o site acordado (o plano grátis do Streamlit põe o app para "dormir" depois de horas sem visita;
acordar leva ~1 min + preparar a base). Abre o endereço num navegador, aperta "acordar" se o app estiver dormindo e
espera a tela de entrada aparecer. Não entra no site, não lê dado nenhum; imprime só o estado e o tempo.

    python scripts/manter_site_acordado.py --url https://tactical-intelligence-lab.streamlit.app
"""
from __future__ import annotations

import argparse
import os
import sys
import time


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.getenv("TIL_SITE_URL") or "https://tactical-intelligence-lab.streamlit.app")
    ap.add_argument("--espera", type=int, default=300)
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright

    t0 = time.time()
    estado = "sem resposta"
    with sync_playwright() as pw:
        exe = os.getenv("PW_CHROMIUM")
        br = pw.chromium.launch(**({"executable_path": exe} if exe else {}))
        pg = br.new_page()
        pg.goto(a.url, wait_until="domcontentloaded", timeout=90000)
        time.sleep(5)
        try:
            btn = pg.get_by_role("button", name="get this app back up")
            if btn.count():
                btn.first.click()
                estado = "estava dormindo — acordei"
                print("o site estava dormindo: apertei para acordar", flush=True)
        except Exception:                                  # noqa: BLE001
            pass
        while time.time() - t0 < a.espera:
            texto = ""
            for fr in pg.frames:
                try:
                    texto += fr.locator("body").inner_text(timeout=3000)[:4000]
                except Exception:                          # noqa: BLE001
                    pass
            if "Tactical Intelligence Lab" in texto or "Senha de acesso" in texto:
                estado = ("acordado" if estado == "sem resposta" else estado) + " (tela de entrada no ar)"
                break
            if "Oh no" in texto or "Error running app" in texto:
                estado = "o app mostrou erro"
                break
            time.sleep(10)
        time.sleep(20)                                     # fica um pouco na página (conta como visita)
        br.close()
    msg = f"Site: {estado} · {time.time() - t0:.0f} s"
    print(msg, flush=True)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    return 0 if "tela de entrada" in estado else 1


if __name__ == "__main__":
    sys.exit(main())
