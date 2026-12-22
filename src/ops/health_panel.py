"""
Rodada 29 — PAINEL CENTRAL DE SAÚDE (Bastidores › Sistema, só dono). Junta, numa leitura só e barata:

  banco (tamanho, WAL, integridade rápida sob demanda) · fontes (situação, disjuntor, quarentena, frescor) · filas ·
  erros recentes · tempos de tela · memória/CPU do processo · armazenamento · deploy (SHA do app × main × site) ·
  custos (R$ 0 hoje; serviços e limites grátis) · atuações recentes.

Tudo aqui SÓ LÊ (a integridade rápida grava o resultado em data/ops/integridade.json). Cada parte é isolada: um erro
vira uma frase na parte, não derruba o painel. Sem dependência nova (memória por /proc ou `resource`).
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.ops import actuators as OPS

# Serviços usados e o limite grátis (consultado em 22/12/2026 nas páginas oficiais — ver docs/TIL_AUTONOMY_AND_MONITORING.md)
SERVICES: List[Dict[str, str]] = [
    {"servico": "Streamlit Community Cloud", "uso": "o site (app Streamlit)", "custo": "R$ 0",
     "limite_gratis": "até 2,7 GB de memória, 2 núcleos, 50 GB de disco; dorme após 12 h sem visita"},
    {"servico": "Hugging Face (dataset privado)", "uso": "base do site + artefatos do Scout", "custo": "R$ 0",
     "limite_gratis": "100 GB de armazenamento privado na conta grátis"},
    {"servico": "GitHub Actions", "uso": "robô diário, CI, vigia, manter acordado", "custo": "R$ 0",
     "limite_gratis": "repositório público: runners padrão grátis; artefatos 500 MB"},
    {"servico": "Supabase (Free)", "uso": "login da API (JWKS) — tabelas não usadas", "custo": "R$ 0",
     "limite_gratis": "500 MB de banco, 50 mil usuários/mês, 5 GB de saída; pausa após 1 semana parado"},
    {"servico": "PC do usuário", "uso": "base completa (19 GB) e atualização local", "custo": "energia elétrica",
     "limite_gratis": "—"},
]


def _safe(fn, *a, **k) -> Any:
    try:
        return fn(*a, **k)
    except Exception as exc:                                   # noqa: BLE001
        return {"erro": OPS.scrub(f"{type(exc).__name__}: {exc}")}


def _mb(n: float) -> float:
    return round(float(n) / 1_048_576, 1)


# ------------------------------------------------------------------------------------------------ banco
def database(db_path: Path) -> Dict[str, Any]:
    p = Path(db_path)
    wal = p.with_name(p.name + "-wal")
    out = {"arquivo": str(p), "existe": p.exists(), "tamanho_mb": _mb(p.stat().st_size) if p.exists() else None,
           "wal_mb": _mb(wal.stat().st_size) if wal.exists() else 0.0}
    out["wal_alerta"] = bool(out["wal_mb"] and out["wal_mb"] > 512)
    out["integridade"] = OPS._read_json("integridade.json", {}) or None
    return out


def run_quick_check(db_path: Path, timeout_s: float = 120) -> Dict[str, Any]:
    """PRAGMA quick_check(1) só de leitura; pode levar minutos na base de 19 GB — por isso só sob demanda."""
    t0 = time.time()
    c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        c.execute(f"PRAGMA busy_timeout = {int(timeout_s * 1000)}")
        r = c.execute("PRAGMA quick_check(1)").fetchone()
    finally:
        c.close()
    res = {"resultado": str(r[0]) if r else "?", "ok": bool(r and r[0] == "ok"), "s": round(time.time() - t0, 1),
           "em": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    OPS._write_json("integridade.json", res)
    return res


# ------------------------------------------------------------------------------------------------ fontes
def sources(db) -> List[Dict[str, Any]]:
    from src.data_hub.freshness import report
    from src.data_hub.health import parent_source

    with db.connect() as c:
        fresh = {r["fonte"]: r for r in report(c)}
    br, q = OPS.breakers(), OPS.quarantined()
    names = sorted(set(fresh) | {parent_source(s) for s in br} | set(q))
    rows = []
    for s in names:
        f = fresh.get(s) or {}
        open_jobs = [j for j in br if parent_source(j) == s and OPS.is_open(j)]
        rows.append({"fonte": s, "situacao": f.get("situacao", "—"), "ultimo_jogo": f.get("ultimo_jogo"),
                     "partidas": f.get("partidas"),
                     "disjuntor": ("aberto: " + ", ".join(open_jobs)) if open_jobs else "fechado",
                     "quarentena": "sim" if s in q else "não"})
    return rows


# ------------------------------------------------------------------------------------------------ processo
def process() -> Dict[str, Any]:
    out: Dict[str, Any] = {"pid": os.getpid()}
    try:                                                       # Linux (site, GitHub Actions)
        for ln in Path("/proc/self/status").read_text().splitlines():
            if ln.startswith(("VmRSS:", "VmHWM:")):
                out[{"VmRSS:": "memoria_mb", "VmHWM:": "pico_mb"}[ln.split()[0]]] = round(int(ln.split()[1]) / 1024, 1)
    except OSError:
        pass
    try:
        import resource

        ru = resource.getrusage(resource.RUSAGE_SELF)
        out["cpu_s"] = round(ru.ru_utime + ru.ru_stime, 1)
        out.setdefault("pico_mb", round(ru.ru_maxrss / 1024, 1))
    except Exception:                                          # noqa: BLE001 — Windows não tem `resource`
        try:
            import psutil                                      # opcional (não está no requirements)

            pr = psutil.Process()
            out["memoria_mb"] = _mb(pr.memory_info().rss)
            t = pr.cpu_times()
            out["cpu_s"] = round(t.user + t.system, 1)
        except Exception:                                      # noqa: BLE001
            out["obs"] = "memória/CPU não disponíveis neste sistema sem dependência extra"
    try:
        out["carga_1min"] = round(os.getloadavg()[0], 2)
    except (OSError, AttributeError):
        pass
    return out


def storage(root: Path = Path("."), data_dir: Path = Path("data"), max_files: int = 60_000) -> Dict[str, Any]:
    du = shutil.disk_usage(root)
    out: Dict[str, Any] = {"disco_livre_gb": round(du.free / 1e9, 1), "disco_total_gb": round(du.total / 1e9, 1)}
    sizes: Dict[str, int] = {}
    seen = 0
    if data_dir.exists():
        for entry in os.scandir(data_dir):
            total = 0
            stack = [entry.path] if entry.is_dir(follow_symlinks=False) else []
            if entry.is_file(follow_symlinks=False):
                total = entry.stat().st_size
            while stack and seen < max_files:
                d = stack.pop()
                try:
                    for e in os.scandir(d):
                        seen += 1
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            total += e.stat().st_size
                except OSError:
                    continue
            sizes[entry.name] = total
    out["pastas_data_mb"] = {k: _mb(v) for k, v in sorted(sizes.items(), key=lambda kv: -kv[1])[:8]}
    out["contagem_parcial"] = seen >= max_files
    out["alerta"] = out["disco_livre_gb"] < 10
    return out


# ------------------------------------------------------------------------------------------------ deploy
def _git_ref(ref: str, git: Path = Path(".git")) -> Optional[str]:
    try:
        if git.is_file():                                      # worktree: ".git" aponta para o diretório real
            line = git.read_text(encoding="utf-8").strip()
            git = Path(line.split(":", 1)[1].strip())
            common = git / "commondir"
            if common.exists():
                git = (git / common.read_text(encoding="utf-8").strip()).resolve()
        f = git / ref
        if f.exists():
            return f.read_text(encoding="utf-8").strip()[:7]
        pk = git / "packed-refs"
        for ln in (pk.read_text(encoding="utf-8").splitlines() if pk.exists() else []):
            if ln.endswith(" " + ref):
                return ln.split(" ", 1)[0][:7]
    except OSError:
        return None
    return None


def deploy() -> Dict[str, Any]:
    from src.ui import perf

    site = None
    sv = Path("SITE_VERSION")
    if sv.exists():
        site = "".join(ch for ch in sv.read_text(encoding="utf-8")[:40] if ch in "0123456789abcdef")[:7] or None
    main_ = _git_ref("refs/remotes/origin/main")
    out = {"app": perf.app_version() or None, "main_local": main_, "site_publicado": site}
    if site and main_:
        out["site_em_dia"] = site == main_
    out["obs"] = ("o SHA da branch site e o CI da main são conferidos 1×/dia pelo vigia do GitHub "
                  "(issue '🚨 Vigia TIL: …' quando algo falha)")
    return out


# ------------------------------------------------------------------------------------------------ juntar
def queues() -> Dict[str, Any]:
    out: Dict[str, Any] = {"duplicadas_a_revisar": sum(1 for r in OPS.review_queue() if r.get("situacao") == "a revisar")}
    try:
        from src.data_hub.worker import read_status

        st = read_status()
        out["processo_de_fundo"] = "parado" if st is None else "vivo"
    except Exception:                                          # noqa: BLE001
        out["processo_de_fundo"] = "?"
    return out


def recent_errors(path: Path = Path("data/erros_tela.log"), n: int = 5) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("rb") as fh:
        fh.seek(max(0, path.stat().st_size - 60_000))
        text = fh.read().decode("utf-8", errors="replace")
    return [OPS.scrub(b) for b in OPS.parse_error_log(text)[-n:]][::-1]


def screen_times(n: int = 8) -> List[Dict[str, Any]]:
    from src.ui import perf

    df = perf.summary(perf.read(current_only=True))
    if df is None or getattr(df, "empty", True):
        return []
    return df.sort_values("p90_s", ascending=False).head(n).to_dict("records")


def collect(db=None) -> Dict[str, Any]:
    if db is None:
        from src.data_hub.db import DataHubDB

        db = DataHubDB()
    t0 = time.time()
    out = {"banco": _safe(database, db.db_path), "fontes": _safe(sources, db), "filas": _safe(queues),
           "erros": _safe(recent_errors), "tempos": _safe(screen_times), "processo": _safe(process),
           "armazenamento": _safe(storage), "deploy": _safe(deploy), "custos": SERVICES,
           "selos": OPS.seals(), "atuacoes": OPS.read_log(15)[::-1]}
    out["montado_em_s"] = round(time.time() - t0, 2)
    return out


def headline(h: Dict[str, Any]) -> List[str]:
    """Frases curtas com o que precisa de atenção (vazio = tudo certo)."""
    w: List[str] = []
    b = h.get("banco") or {}
    if b.get("wal_alerta"):
        w.append(f"arquivo de escrita do banco (WAL) com {b['wal_mb']} MB — feche o app e rode a limpeza")
    if (b.get("integridade") or {}).get("ok") is False:
        w.append("a integridade rápida do banco NÃO deu ok — faça backup antes de qualquer coisa")
    for r in h.get("fontes") if isinstance(h.get("fontes"), list) else []:
        if r["situacao"] in ("parada", "atrasada"):
            w.append(f"{r['fonte']}: {r['situacao']} (último jogo {r['ultimo_jogo'] or '—'})")
        if r["disjuntor"] != "fechado":
            w.append(f"{r['fonte']}: disjuntor {r['disjuntor']}")
        if r["quarentena"] == "sim":
            w.append(f"{r['fonte']}: em quarentena (formato da resposta mudou)")
    if (h.get("armazenamento") or {}).get("alerta"):
        w.append(f"disco com só {h['armazenamento']['disco_livre_gb']} GB livres")
    if (h.get("deploy") or {}).get("site_em_dia") is False:
        w.append("o site está numa versão diferente da main")
    if not OPS.seal_ok():
        w.append("selo 'calibrado' das notas do Scout suspenso (as notas mudaram muito entre fotografias)")
    return w
