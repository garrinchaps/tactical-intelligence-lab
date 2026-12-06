"""
Rodada 27x — SITE-MEASURE-002: mede no PC o que o site vai pesar ANTES de publicar (pedido do ChatGPT no PR #26).

    python -m src.tools.medir_site                 # estimativa do núcleo + memória ao abrir catálogo e Scout
    python -m src.tools.medir_site --montar        # monta o núcleo de verdade (pasta temporária) e mede o tamanho
    python -m src.tools.medir_site --anos 2        # mesmo, com 2 anos de estatísticas

Relatório em data/processed/medicao_site.json (copie o resumo no PR). Não envia nada, não altera o banco (só lê).
Memória = pico do PROCESSO (RSS) depois de cada etapa — é a medida que o limite do Streamlit Cloud (~2,7 GB) usa.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

OUT = Path("data/processed/medicao_site.json")
LIMITE_STREAMLIT_MB = 2700


def peak_rss_mb() -> float:
    """Pico de memória do processo em MB (Linux/macOS: resource; Windows: GetProcessMemoryInfo). 0 se não der."""
    try:
        import resource

        v = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(v / (1024 * 1024) if sys.platform == "darwin" else v / 1024, 1)
    except Exception:
        pass
    try:
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        k32 = ctypes.windll.kernel32
        # rodada 28: sem restype/argtypes o identificador do processo (64 bits) era cortado em 32 e a chamada falhava
        # calada (pico 0 no Windows). K32GetProcessMemoryInfo existe no kernel32 desde o Windows 7.
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        fn = getattr(k32, "K32GetProcessMemoryInfo", None) or ctypes.windll.psapi.GetProcessMemoryInfo
        fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        fn.restype = wintypes.BOOL
        if fn(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return round(pmc.PeakWorkingSetSize / 1e6, 1)
    except Exception:
        pass
    return 0.0


def _step(rep: dict, name: str, fn):
    t0 = time.time()
    try:
        info = fn()
        ok = True
    except Exception as exc:                         # noqa: BLE001 — uma etapa falhar não derruba a medição
        info, ok = f"{type(exc).__name__}: {exc}", False
    rep["etapas"].append({"etapa": name, "ok": ok, "segundos": round(time.time() - t0, 2),
                          "pico_memoria_mb": peak_rss_mb(), "info": info})
    print(f"  {name}: {'ok' if ok else 'FALHOU'} · {time.time() - t0:.1f} s · pico {peak_rss_mb():.0f} MB")


def measure(src: Path, years: int = 3, build: bool = False) -> dict:
    from src.tools import publicar_nucleo as PN

    rep = {"banco": str(src), "banco_gb": round(src.stat().st_size / 1e9, 2), "anos": years, "etapas": [],
           "medido_em": time.strftime("%Y-%m-%d %H:%M"), "limite_streamlit_mb": LIMITE_STREAMLIT_MB}
    est = PN.estimate(src, years)
    rep["estimativa"] = est
    print(f"Banco {rep['banco_gb']} GB · {est['partidas']:,} partidas · detalhes desde {est['corte']}".replace(",", "."))
    if build:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "nucleo.db"
            t0 = time.time()
            PN.build(src, out, years, progress=lambda *_: None)
            import gzip
            import shutil

            gz = out.with_suffix(".db.gz")
            with open(out, "rb") as a, gzip.open(gz, "wb", compresslevel=6) as b:
                shutil.copyfileobj(a, b, 1 << 22)
            rep["nucleo"] = {"bytes_aberto": out.stat().st_size, "bytes_gz": gz.stat().st_size, "mb_aberto": round(out.stat().st_size / 1e6, 1), "mb_gz": round(gz.stat().st_size / 1e6, 1),
                             "segundos_para_montar": round(time.time() - t0)}
            print(f"  núcleo: {rep['nucleo']['mb_aberto']} MB aberto · {rep['nucleo']['mb_gz']} MB gz")
    try:                                             # artefatos que iriam no pacote
        from src.tools.site_pacote import artifact_files

        arts = artifact_files()
        rep["artefatos"] = {"arquivos": len(arts), "mb": round(sum(p.stat().st_size for p in arts) / 1e6, 1)}
        print(f"  artefatos: {rep['artefatos']['arquivos']} arquivos · {rep['artefatos']['mb']} MB")
    except Exception as exc:                          # noqa: BLE001
        rep["artefatos"] = f"{type(exc).__name__}: {exc}"
    rep["memoria_inicial_mb"] = peak_rss_mb()

    def catalog():
        from src.data_hub.db import DataHubDB

        db = DataHubDB(str(src))
        df = db.catalog_memo(db.stable_version())
        return {"partidas": int(len(df)), "mb_df": round(float(df.memory_usage(deep=True).sum()) / 1e6, 1)}

    def scout():
        from src.scout import snapshot as S

        u = S.cached_universe()
        return {"jogadores": 0 if u is None else int(len(u)),
                "mb_df": 0 if u is None else round(float(u.memory_usage(deep=True).sum()) / 1e6, 1)}

    _step(rep, "catálogo em memória", catalog)
    _step(rep, "fotografia do Scout", scout)
    peak = peak_rss_mb()
    rep["pico_memoria_mb"] = peak
    rep["cabe_no_streamlit"] = bool(peak and peak < LIMITE_STREAMLIT_MB * 0.6)   # margem para sessões e telas
    # o que este medidor NÃO prova (revisão do ChatGPT #7430986411 item 6) — fica escrito no próprio relatório
    rep["nao_medido"] = [
        "página de uma partida e respostas do Assistente",
        "2 e 5 sessões ao mesmo tempo (concorrência)",
        "abertura a frio no servidor: p50/p95 por tela",
        "tamanho final do artefatos.tar.gz comprimido",
        "memória dentro do limite real do Streamlit Community Cloud (aqui é o PC)",
    ]
    rep["veredito"] = ("sem medida de memória neste sistema" if not peak else
                       "cabe com folga" if peak < LIMITE_STREAMLIT_MB * 0.6 else
                       "apertado: reduza --anos ou a fotografia" if peak < LIMITE_STREAMLIT_MB else "NÃO cabe")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Mede tamanho e memória do site antes de publicar (só leitura).")
    ap.add_argument("--anos", type=int, default=int(os.getenv("TIL_SITE_ANOS", "3")))
    ap.add_argument("--montar", action="store_true", help="monta o núcleo de verdade numa pasta temporária")
    ap.add_argument("--origem", default=None)
    a = ap.parse_args(argv)
    from src.data_hub.db import DEFAULT_DB

    src = Path(a.origem or os.getenv("TACTICAL_DB_PATH") or os.getenv("DATABASE_PATH") or DEFAULT_DB)
    if not src.exists():
        print(f"Não achei o banco {src}.")
        return 1
    rep = measure(src, a.anos, a.montar)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\nPico de memória: {rep['pico_memoria_mb']} MB (limite do Streamlit ~{LIMITE_STREAMLIT_MB} MB) → "
          f"{rep['veredito']}.\nAinda NÃO medido: " + "; ".join(rep["nao_medido"]) + f".\nRelatório: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
