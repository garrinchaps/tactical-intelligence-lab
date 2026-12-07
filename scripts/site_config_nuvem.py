"""Rodada 27x — gera o config.toml do SITE a partir do config do PC: tira `address` (no PC o app só aceita o próprio
computador) e liga `headless`. Usado pelo workflow do branch `site`; testado em tests/test_r27x_site.py."""
import re
import sys
from pathlib import Path


def cloud_config(text: str) -> str:
    out = re.sub(r"(?m)^\s*address\s*=.*\n?", "", text)
    if "[server]" not in out:
        out += "\n[server]\n"
    if not re.search(r"(?m)^\s*headless\s*=", out):
        out = out.replace("[server]", "[server]\nheadless = true", 1)
    return out


CLOUD_EXTRA = ["Authlib>=1.3.0"]      # "Entrar com Google" (st.login): na nuvem (Python 3.13) instala sem problema


# Rodada 28f: o plano grátis do Streamlit tem ~2,7 GB de memória para TUDO (bibliotecas + base + app). O site não
# treina modelos nem serve a API: XGBoost (puxava 200 MB de pacote NVIDIA), Gemini, FastAPI/uvicorn próprios e pytest
# ficam só no PC. O código que usa o XGBoost tem import protegido (src/machine_learning/supervised.py).
CLOUD_DROP = {"xgboost", "google-genai", "pytest", "fastapi", "uvicorn"}


def _pkg(line: str) -> str:
    import re as _re

    return _re.split(r"[<>=!~\[; ]", line.strip(), maxsplit=1)[0].lower()


def cloud_requirements(text: str) -> str:
    """Acrescenta o que só a nuvem precisa (no PC o Authlib é opcional — ver o comentário do requirements.txt) e tira o
    que o site não usa (CLOUD_DROP)."""
    text = "\n".join(l for l in text.splitlines()
                     if not (l.strip() and not l.startswith("#") and _pkg(l) in CLOUD_DROP))
    have = {l.split(">")[0].split("=")[0].strip().lower() for l in text.splitlines() if l.strip() and not l.startswith("#")}
    extra = [x for x in CLOUD_EXTRA if x.split(">")[0].lower() not in have]
    return text.rstrip("\n") + ("\n" + "\n".join(extra) + "\n" if extra else "\n")


if __name__ == "__main__":
    p = Path(sys.argv[1] if len(sys.argv) > 1 else ".streamlit/config.toml")
    p.write_text(cloud_config(p.read_text(encoding="utf-8")), encoding="utf-8")
    r = p.parent.parent / "requirements.txt"
    if r.exists():
        r.write_text(cloud_requirements(r.read_text(encoding="utf-8")), encoding="utf-8")
