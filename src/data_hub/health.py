"""
Saúde das fontes (v36, itens G1/G2): status, última sincronização, partidas coletadas por profundidade, cota do dia,
erros recentes — e ações manuais que rodam em SEGUNDO PLANO (a interface nunca trava esperando).
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

QUOTAS = {"api_football": 100}          # cota diária conhecida (plano grátis)
LOG_PATH = Path("data/sync_log.txt")
_jobs: Dict[str, Dict[str, Any]] = {}
_lock = threading.Lock()


def _parse(ts) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def source_health(db, now: Optional[datetime] = None) -> pd.DataFrame:
    now = now or datetime.now(timezone.utc)
    with db.connect() as conn:
        runs = pd.read_sql_query("SELECT source, started_at, finished_at, status, matches_added, matches_updated, message "
                                 "FROM sync_runs ORDER BY id DESC LIMIT 2000", conn)
        lv = pd.read_sql_query("SELECT data_source AS source, data_level, COUNT(*) AS n FROM matches "
                               "GROUP BY data_source, data_level", conn)
        try:
            use = pd.read_sql_query("SELECT provider AS source, requests FROM api_usage WHERE usage_date = ?", conn,
                                    params=(now.date().isoformat(),))
        except Exception:
            use = pd.DataFrame(columns=["source", "requests"])
    # rodada 28m: subtarefas (espn_resumos, espn_narracao, espn_detalhes, espn_elencos, fotmob_jogos…) entram na FONTE
    # delas — antes cada uma aparecia sozinha e as semanais ficavam "desatualizadas" com a ESPN funcionando.
    runs = runs.assign(source=runs["source"].map(parent_source))
    sources = sorted(set(runs["source"]) | set(lv["source"].dropna().map(parent_source)))
    rows = []
    for s in sources:
        r = runs[runs["source"] == s]
        if r.empty and s in JOBS_OF:                     # rodada 19: partidas gravadas por tarefas de outro nome
            r = runs[runs["source"].isin(JOBS_OF[s])]
        last = r.iloc[0] if not r.empty else None
        when = _parse(last["finished_at"] or last["started_at"]) if last is not None else None
        ok_recent = r.head(10)["status"].eq("OK").sum() if not r.empty else 0
        st = (last["status"] if last is not None else None) or ""
        if s == "simulated":
            status = "🧪 exemplos internos (fora das análises reais)"
        elif s in CLOSED_SOURCES:
            status = CLOSED_SOURCES[s]
        elif last is None and int(lv.loc[lv["source"].map(parent_source) == s, "n"].sum()) > 0:
            # rodada 28q: base com partidas gravadas por cópia/pacote (sem registro de sincronização) não é "nunca"
            status = "📦 dados na base (sem registro de sincronização)"
        elif last is None:
            status = "— nunca sincronizada"
        elif st == "DESATIVADA":
            status = "⏸ desativada"
        elif st == "OK" and when and now - when <= timedelta(days=3):
            status = "✅ funcionando"
        elif st == "OK":
            status = "🕒 desatualizada"
        else:
            status = "⚠️ com falhas"
        l = lv[lv["source"].map(parent_source) == s].groupby("data_level")["n"].sum()
        used = int(use.loc[use["source"] == s, "requests"].sum()) if not use.empty else 0
        quota = QUOTAS.get(s)
        errs = r[~r["status"].isin(["OK", "DESATIVADA"])].head(1)
        rows.append({"fonte": s, "status": status,
                     "última sincronização": when.astimezone().strftime("%d/%m %H:%M") if when else "—",
                     "partidas": int(l.sum()), "com lances": int(l.get("EVENTS", 0)),
                     "com estatísticas": int(l.get("BOXSCORE", 0)), "só placar": int(l.get("RESULT", 0)),
                     "cota hoje": f"{used}/{quota}" if quota else (str(used) if used else "—"),
                     "sucessos (últimas 10)": f"{ok_recent}/{min(len(r), 10)}" if not r.empty else "—",
                     "erro mais recente": _err_text(errs, st)})
    return pd.DataFrame(rows)


CLOSED_SOURCES = {"fotmob": "🔒 fechada pela fonte (API recusa pedidos desde 12/2026; os dados já baixados continuam)",
                  "understat": "🔒 site fora do ar (os dados já baixados continuam)"}
_PARENTS = ("espn", "fotmob", "transfermarkt", "openplay", "statsbomb", "wikidata")


def parent_source(name) -> str:
    """'espn_resumos' → 'espn'; 'fotmob_tudo' → 'fotmob'; o resto fica igual."""
    s = str(name or "")
    for p in _PARENTS:
        if s == p or s.startswith(p + "_"):
            return p
    return s


# rodada 19: fonte das PARTIDAS → tarefas de sincronização que as gravam
JOBS_OF = {"fotmob": ["fotmob_jogos", "fotmob_temporada", "fotmob_recentes", "fotmob_tudo"],
           "intl": ["open_sources"]}


def _err_text(errs: pd.DataFrame, last_status: str) -> str:
    """Erro com a data; se a última execução deu certo, avisa que é antigo (já resolvido)."""
    if errs.empty:
        return ""
    e = errs.iloc[0]
    when = _parse(e.get("finished_at") or e.get("started_at"))
    tag = when.astimezone().strftime("%d/%m %H:%M") if when else "?"
    msg = str(e.get("message") or "").replace("\n", " ")[:140]
    return (f"[antigo, {tag} — depois funcionou] " if last_status == "OK" else f"[{tag}] ") + msg


# ---------------------------------------------------------------- rodada 28v (TIL-OPS-110): estado DURÁVEL dos trabalhos
# Antes, `_jobs` vivia só na memória: se o servidor reiniciasse no meio, o trabalho sumia (e um painel que só olhasse o
# último estado conhecido podia tomá-lo por concluído). Agora cada trabalho grava um registro mínimo num JSON — id,
# tipo, nome, início, fim, estado e erro curto; nunca o log, o resultado, segredo ou dado pessoal. Ao reabrir, todo
# registro "rodando" de OUTRO processo vira "interrompido".
# Caminho: `JOBS_PATH` (testes trocam) → variável `TIL_JOBS_PATH` → data/processed/jobs_status.json. Em testes
# (`TIL_TESTES`) sem caminho explícito nada é gravado.
JOBS_PATH: Optional[Path] = None
JOBS_KEEP = 50
_PROC = __import__("uuid").uuid4().hex                      # identifica ESTE processo nos registros
_loaded: Dict[str, bool] = {}
INTERRUPTED_MSG = "interrompido: o servidor reiniciou antes do fim"


def _jobs_path() -> Optional[Path]:
    import os

    if JOBS_PATH is not None:
        return Path(JOBS_PATH)
    env = os.environ.get("TIL_JOBS_PATH")
    if env:
        return Path(env)
    if os.environ.get("TIL_TESTES"):
        return None
    return Path("data/processed/jobs_status.json")


def _short_error(exc: BaseException) -> str:
    """Classe + começo da mensagem, sem caminhos locais nem nada com cara de chave."""
    import re

    msg = str(exc).replace("\\", "/")
    msg = re.sub(r"(?:[A-Za-z]:)?/[^\s'\"]+", "<caminho>", msg)
    msg = re.sub(r"[A-Za-z0-9_\-]{32,}", "<omitido>", msg)
    return f"{type(exc).__name__}: {msg}"[:200]


def _read_records(path: Path) -> List[Dict[str, Any]]:
    import json

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [r for r in data.get("trabalhos", []) if isinstance(r, dict) and r.get("id")]
    except Exception:
        return []


def _write_records(path: Path, recs: List[Dict[str, Any]]) -> None:
    import json
    import os

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"versao": 1, "trabalhos": recs[-JOBS_KEEP:]}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        for _ in range(3):                                   # Windows: o arquivo pode estar aberto por um instante
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                import time as _t

                _t.sleep(0.05)
        tmp.unlink(missing_ok=True)
    except Exception:
        pass


def _persist(job: Dict[str, Any]) -> None:
    """Grava/atualiza o registro mínimo do trabalho (chamado com `_lock`)."""
    path = _jobs_path()
    if path is None:
        return
    rec = {"id": job["id"], "nome": job["name"], "tipo": job["name"].split(":", 1)[0], "processo": _PROC,
           "inicio": job["started"].isoformat(), "fim": job["finished"].isoformat() if job.get("finished") else None,
           "estado": job["status"], "erro": job.get("error")}
    recs = [r for r in _read_records(path) if r.get("id") != rec["id"]]
    _write_records(path, recs + [rec])


def recover_jobs() -> List[Dict[str, Any]]:
    """Ao reabrir: registros "rodando" deixados por outro processo viram "interrompido" (com a hora em que isso foi
    notado). Devolve os registros já corrigidos. Seguro chamar várias vezes."""
    path = _jobs_path()
    if path is None:
        return []
    with _lock:
        recs = _read_records(path)
        changed = False
        now = datetime.now(timezone.utc).isoformat()
        for r in recs:
            if r.get("estado") == "rodando" and r.get("processo") != _PROC:
                r.update(estado="interrompido", erro=INTERRUPTED_MSG, fim=r.get("fim") or now, notado=now)
                changed = True
        if changed:
            _write_records(path, recs)
        _loaded[str(path)] = True
        return recs


def start_job(name: str, fn: Callable[[Callable[[str], None]], Any]) -> bool:
    """Roda `fn(say)` numa thread; devolve False se já houver um trabalho com esse nome rodando."""
    import uuid

    with _lock:
        if _jobs.get(name, {}).get("running"):
            return False
        job = {"id": uuid.uuid4().hex[:12], "name": name, "running": True, "status": "rodando", "log": [],
               "started": datetime.now(timezone.utc), "result": None, "error": None}
        _jobs[name] = job
        _persist(job)

    def run():
        try:
            job["result"] = fn(job["log"].append)
            job["status"] = "ok"
        except Exception as exc:
            job["error"] = _short_error(exc)
            job["status"] = "erro"
        finally:
            job["running"] = False
            job["finished"] = datetime.now(timezone.utc)
            with _lock:
                _persist(job)
    threading.Thread(target=run, daemon=True, name=f"til-job-{name}").start()
    return True


def jobs() -> Dict[str, Dict[str, Any]]:
    """Trabalhos deste processo + os registrados antes do último reinício (interrompidos, concluídos ou com erro),
    no mesmo formato que o painel usa (`running`, `error`, `log`, `started`, `result`)."""
    out: Dict[str, Dict[str, Any]] = {}
    path = _jobs_path()
    if path is not None:
        recs = recover_jobs() if not _loaded.get(str(path)) else _read_records(path)
        mine = {j.get("id") for j in _jobs.values()}
        for r in recs:
            if r.get("id") in mine or r.get("processo") == _PROC:
                continue
            started = _parse(r.get("inicio")) or datetime.fromtimestamp(0, timezone.utc)
            nome = str(r.get("nome") or r.get("tipo") or "trabalho")
            prev = out.get(nome)
            if prev is not None and prev["started"] >= started:
                continue
            out[nome] = {"id": r.get("id"), "name": nome, "running": False, "status": r.get("estado"),
                         "log": [], "started": started, "finished": _parse(r.get("fim")), "result": None,
                         "error": r.get("erro") if r.get("estado") in ("erro", "interrompido") else None,
                         "anterior": True}
    out.update(_jobs)
    return out


def tail_log(n: int = 60, path: Path = LOG_PATH) -> List[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
    except Exception:
        return []
