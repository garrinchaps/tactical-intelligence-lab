"""
Rodada 29 — AUTONOMIA EM NÍVEIS e ATUADORES do laboratório.

Níveis (o que o programa pode fazer sozinho):

  1 Observação          — mede e mostra (alerta). Não muda nada.
  2 Diagnóstico         — junta evidências e aponta a causa provável; põe itens numa FILA DE REVISÃO. Não muda nada.
  3 Correção reversível — muda um estado DETERMINÍSTICO, registrado e com "como desfazer" (disjuntor de fonte,
                          quarentena de fonte, selo "calibrado" suspenso). Nunca apaga dado.
  4 / 5                 — mudanças de dado, de modelo ou de código: NUNCA automáticas aqui (`act` recusa).

Atuadores:
  * fonte instável (3 falhas seguidas)  → disjuntor temporário com backoff (30 min, 1 h, 2 h… até 24 h); passado o
    prazo, deixa UMA tentativa ("meio aberto"): sucesso fecha, falha reabre com o dobro;
  * dado desatualizado (freshness)     → alerta (nível 1);
  * resposta com formato diferente     → alerta + fonte em QUARENTENA até alguém liberar (nível 3);
  * partidas duplicadas na mesma fonte → fila de revisão (nível 2; nada é apagado);
  * tela lenta / erro que se repete    → diagnóstico com causa provável (nível 2);
  * notas do Scout mudando muito entre fotografias (drift) → selo "calibrado" suspenso + aviso (nível 3).

Cada atuação vira UMA linha em data/ops/atuacoes.jsonl (append-only, fora do git): nível, tipo, alvo, evidência, ação e
como desfazer. Desfazer também é uma linha nova (nada é reescrito). Texto passa por `scrub` (sem credenciais).

    python -m src.ops.actuators --verificar          # roda as verificações (frescor, duplicadas, telas, erros)
    python -m src.ops.actuators --estado             # disjuntores, quarentenas, selos e últimas atuações
    python -m src.ops.actuators --fechar espn_resumos     # desfaz um disjuntor
    python -m src.ops.actuators --liberar espn            # tira uma fonte da quarentena
    python -m src.ops.actuators --restaurar-selo scout_calibrado
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

OBSERVACAO, DIAGNOSTICO, CORRECAO = 1, 2, 3
MAX_AUTO_LEVEL = CORRECAO
LEVEL_NAMES = {1: "Observação", 2: "Diagnóstico", 3: "Correção reversível", 4: "Mudança de dado/modelo (manual)",
               5: "Mudança de código (manual)"}

FAIL_THRESHOLD = 3                 # falhas seguidas que abrem o disjuntor
BACKOFF_BASE_MIN = 30
BACKOFF_MAX_MIN = 24 * 60
ALERT_REPEAT_H = 24                # o mesmo alerta não se repete no registro antes disso

DRIFT_P50, DRIFT_P90 = 3.0, 3.0    # pontos de overall (0–100)
DRIFT_N_FRAC = 0.30                # universo 30% maior/menor
DRIFT_TOP_OVERLAP = 0.60           # menos de 60% do top 50 em comum
SEAL = "scout_calibrado"

_LOCK = threading.Lock()


# --------------------------------------------------------------------------------------------------------- base
def ops_dir() -> Path:
    return Path(os.getenv("TIL_OPS_DIR") or "data/ops")


def _now(now: Optional[datetime] = None) -> datetime:
    return now or datetime.now(timezone.utc)


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(s: Any) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


_EXTRA_SECRETS = [
    re.compile(r"\bhf_[A-Za-z0-9]{20,}"), re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),        # JWT
    re.compile(r"(?i)(password|senha|secret)\s*[=:]\s*\S+"),
]


def scrub(value: Any) -> Any:
    """Tira credenciais de qualquer texto (recursivo em dict/list) antes de gravar ou publicar."""
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    if not isinstance(value, str):
        return value
    try:
        from src.data_hub.net import redact

        s = redact(value)
    except Exception:                                  # noqa: BLE001
        s = value
    for pat in _EXTRA_SECRETS:
        s = pat.sub("***", s)
    return s


def _read_json(name: str, default: Any) -> Any:
    try:
        return json.loads((ops_dir() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(name: str, data: Any) -> None:
    p = ops_dir() / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


# ------------------------------------------------------------------------------------------------- registro
def log_path() -> Path:
    return ops_dir() / "atuacoes.jsonl"


def act(level: int, kind: str, target: str, evidence: Dict[str, Any], action: str, undo: str,
        now: Optional[datetime] = None) -> Dict[str, Any]:
    """Grava UMA atuação (append-only). Nível 4/5 é recusado: nunca automático."""
    if int(level) > MAX_AUTO_LEVEL or int(level) < 1:
        raise ValueError(f"nível {level} ({LEVEL_NAMES.get(int(level), '?')}) nunca é automático")
    if not undo:
        raise ValueError("toda atuação precisa dizer como desfazer (ou 'nada a desfazer')")
    row = scrub({"id": uuid.uuid4().hex[:12], "em": _iso(_now(now)), "nivel": int(level),
                 "nivel_nome": LEVEL_NAMES[int(level)], "tipo": kind, "alvo": str(target),
                 "evidencia": evidence or {}, "acao": action, "como_desfazer": undo})
    with _LOCK:
        p = log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    return row


def read_log(last: int = 200) -> List[Dict[str, Any]]:
    try:
        lines = log_path().read_text(encoding="utf-8").splitlines()[-last:]
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def _alert_once(level: int, kind: str, target: str, key: str, evidence: Dict[str, Any], action: str, undo: str,
                now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """Alerta/diagnóstico sem encher o registro: o mesmo (tipo, alvo, chave) só a cada ALERT_REPEAT_H horas."""
    now = _now(now)
    seen = _read_json("alertas.json", {})
    k = f"{kind}|{target}|{key}"
    last = _parse(seen.get(k))
    if last and now - last < timedelta(hours=ALERT_REPEAT_H):
        return None
    seen[k] = _iso(now)
    if len(seen) > 2000:                                     # mantém o índice pequeno
        seen = dict(sorted(seen.items(), key=lambda kv: kv[1])[-1000:])
    _write_json("alertas.json", seen)
    return act(level, kind, target, evidence, action, undo, now)


# ------------------------------------------------------------------------------------------------- disjuntor
def breakers() -> Dict[str, Dict[str, Any]]:
    return _read_json("disjuntores.json", {})


def _mirror_db(db, source: str, until: Optional[str]) -> None:
    if db is None:
        return
    try:
        db.set_state(source, "disjuntor_ate", until or "")
    except Exception:                                        # noqa: BLE001 — o espelho no banco é opcional
        pass


def is_open(source: str, now: Optional[datetime] = None) -> bool:
    st = breakers().get(source) or {}
    until = _parse(st.get("aberto_ate"))
    return bool(until and _now(now) < until)


def record_result(source: str, ok: bool, reason: str = "", now: Optional[datetime] = None, db=None) -> Dict[str, Any]:
    """Resultado de uma execução da fonte. Abre/fecha o disjuntor e registra a atuação."""
    now = _now(now)
    with _LOCK:
        allb = breakers()
        st = dict(allb.get(source) or {"falhas": 0, "aberturas": 0, "aberto_ate": None})
    opened_now = closed_now = False
    if ok:
        if st.get("aberturas", 0) > 0:
            closed_now = True
        st.update(falhas=0, aberturas=0, aberto_ate=None, motivo="")
    else:
        st["falhas"] = int(st.get("falhas", 0)) + 1
        st["motivo"] = scrub(str(reason))[:300]
        until = _parse(st.get("aberto_ate"))
        if st["falhas"] >= FAIL_THRESHOLD and not (until and now < until):
            mins = min(BACKOFF_BASE_MIN * (2 ** int(st.get("aberturas", 0))), BACKOFF_MAX_MIN)
            st["aberturas"] = int(st.get("aberturas", 0)) + 1
            st["aberto_ate"] = _iso(now + timedelta(minutes=mins))
            st["prazo_min"] = mins
            opened_now = True
    st["atualizado"] = _iso(now)
    with _LOCK:
        allb = breakers()
        allb[source] = st
        _write_json("disjuntores.json", allb)
    if opened_now:
        _mirror_db(db, source, st["aberto_ate"])
        act(CORRECAO, "disjuntor_aberto", source,
            {"falhas_seguidas": st["falhas"], "ultimo_erro": st["motivo"], "abertura_n": st["aberturas"]},
            f"fonte pausada por {st['prazo_min']} min (até {st['aberto_ate']}); depois disso, uma tentativa",
            f"python -m src.ops.actuators --fechar {source}", now)
    elif closed_now:
        _mirror_db(db, source, None)
        act(CORRECAO, "disjuntor_fechado", source, {"motivo": "a fonte voltou a responder"},
            "fonte liberada (contadores zerados)", "nada a desfazer (estado normal)", now)
    return st


def close_breaker(source: str, now: Optional[datetime] = None, db=None) -> bool:
    """Desfaz: fecha o disjuntor na mão."""
    with _LOCK:
        allb = breakers()
        if source not in allb:
            return False
        allb[source] = {"falhas": 0, "aberturas": 0, "aberto_ate": None, "motivo": "", "atualizado": _iso(_now(now))}
        _write_json("disjuntores.json", allb)
    _mirror_db(db, source, None)
    act(CORRECAO, "disjuntor_fechado_manual", source, {}, "disjuntor fechado à mão",
        "o disjuntor reabre sozinho se a fonte falhar 3 vezes seguidas", now)
    return True


# ------------------------------------------------------------------------------------------------ quarentena
def quarantined() -> Dict[str, Dict[str, Any]]:
    return _read_json("quarentena.json", {})


def _get_path(payload: Any, path: str) -> Any:
    cur = payload
    for part in path.split("."):
        if isinstance(cur, dict):
            if part not in cur:
                return KeyError
            cur = cur[part]
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return KeyError
        else:
            return KeyError
    return cur


def check_contract(source: str, payload: Any, required: Iterable[str], now: Optional[datetime] = None) -> List[str]:
    """Confere se a resposta ainda tem os campos esperados (caminhos com ponto, ex.: 'header.competitions.0').
    Faltou algum → alerta + fonte em quarentena (até alguém liberar). Devolve o que faltou."""
    missing = [p for p in required if _get_path(payload, p) is KeyError]
    if not missing:
        return []
    with _LOCK:
        q = quarantined()
        was = source in q
        q[source] = {"desde": (q.get(source) or {}).get("desde") or _iso(_now(now)), "faltando": missing,
                     "motivo": "a resposta da fonte mudou de formato"}
        _write_json("quarentena.json", q)
    if not was:
        act(CORRECAO, "quarentena", source, {"campos_faltando": missing},
            "fonte em quarentena: nada novo dela é usado até a conferência do formato",
            f"python -m src.ops.actuators --liberar {source}", now)
    return missing


def release(source: str, now: Optional[datetime] = None) -> bool:
    with _LOCK:
        q = quarantined()
        if source not in q:
            return False
        q.pop(source)
        _write_json("quarentena.json", q)
    act(CORRECAO, "quarentena_liberada", source, {}, "fonte liberada da quarentena",
        "a quarentena volta sozinha se o formato continuar diferente", now)
    return True


def blocked_reason(source: str, now: Optional[datetime] = None) -> Optional[str]:
    """Motivo para NÃO rodar a fonte agora (disjuntor aberto ou quarentena); None = pode rodar."""
    q = quarantined()
    for key in (source, _parent(source)):
        if key in q:
            return f"em quarentena desde {q[key].get('desde')} (formato da resposta mudou)"
    if is_open(source, now):
        return f"disjuntor aberto até {breakers()[source].get('aberto_ate')} (falhas seguidas)"
    return None


def _parent(source: str) -> str:
    try:
        from src.data_hub.health import parent_source

        return parent_source(source)
    except Exception:                                        # noqa: BLE001
        return source


# ---------------------------------------------------------------------------------------------- frescor
def check_freshness(rows: List[Dict[str, Any]], now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Linhas de `freshness.report`: fonte diária 'atrasada'/'parada' vira alerta (nível 1)."""
    out = []
    for r in rows or []:
        if r.get("situacao") in ("atrasada", "parada"):
            a = _alert_once(OBSERVACAO, "dado_desatualizado", r.get("fonte", "?"), r["situacao"],
                            {"ultimo_jogo": r.get("ultimo_jogo"), "dias_sem_jogo": r.get("dias_sem_jogo")},
                            "alerta: rodar a atualização (PC: atualizar_tudo.ps1 -Rapido; site: robô diário)",
                            "nada a desfazer (só alerta)", now)
            if a:
                out.append(a)
    return out


# -------------------------------------------------------------------------------------------- duplicadas
def find_duplicate_matches(conn, limit: int = 500) -> List[Dict[str, Any]]:
    """Mesma FONTE, mesmo dia e mesmos times com ids diferentes (entre fontes é normal: são irmãs)."""
    q = ("SELECT COALESCE(data_source,'?'), substr(match_date,1,10), LOWER(home_team_name), LOWER(away_team_name), "
         "GROUP_CONCAT(match_id), COUNT(DISTINCT match_id) FROM matches "
         "WHERE match_date IS NOT NULL AND home_team_name IS NOT NULL AND away_team_name IS NOT NULL "
         "GROUP BY 1, 2, 3, 4 HAVING COUNT(DISTINCT match_id) > 1 LIMIT ?")
    out = []
    for src, d, h, a, ids, n in conn.execute(q, (int(limit),)):
        out.append({"chave": f"{src}|{d}|{h}|{a}", "fonte": src, "data": d, "mandante": h, "visitante": a,
                    "ids": sorted(int(x) for x in str(ids).split(",") if x.strip().lstrip("-").isdigit()),
                    "n": int(n)})
    return out


def review_queue() -> List[Dict[str, Any]]:
    try:
        lines = (ops_dir() / "revisao_duplicadas.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [json.loads(x) for x in lines if x.strip()]


def queue_duplicates(dups: List[Dict[str, Any]], now: Optional[datetime] = None) -> int:
    """Põe na fila de revisão só o que ainda não está lá. Nada é apagado do banco."""
    have = {r.get("chave") for r in review_queue()}
    new = [d for d in dups if d["chave"] not in have]
    if not new:
        return 0
    p = ops_dir() / "revisao_duplicadas.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        for d in new:
            fh.write(json.dumps({**d, "na_fila_desde": _iso(_now(now)), "situacao": "a revisar"},
                                ensure_ascii=False) + "\n")
    act(DIAGNOSTICO, "duplicadas_na_fila", "matches", {"novas": len(new), "exemplo": new[0]["chave"]},
        f"{len(new)} partida(s) possivelmente duplicadas na fila de revisão (nada apagado)",
        "apagar a linha correspondente de data/ops/revisao_duplicadas.jsonl", now)
    return len(new)


# --------------------------------------------------------------------------------------- telas e erros
def diagnose_perf(rows: List[Dict[str, Any]], goal_page_s: float = 2.0, goal_func_s: float = 1.0,
                  min_n: int = 3, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Tela com 90% acima da meta (≥ min_n medições) → diagnóstico com a causa provável: as consultas/funções
    mais lentas registradas (data/perf.jsonl); sem nenhuma, a causa provável é a montagem da própria tela."""
    by: Dict[tuple, List[float]] = {}
    for r in rows or []:
        try:
            by.setdefault((r.get("tipo"), r.get("nome")), []).append(float(r.get("s")))
        except (TypeError, ValueError):
            continue

    def p90(v):
        v = sorted(v)
        return v[min(len(v) - 1, int(round(0.9 * (len(v) - 1))))]

    slow_parts = sorted(((p90(v), t, n) for (t, n), v in by.items()
                         if t in ("sql", "funcao") and len(v) >= 1 and p90(v) > goal_func_s), reverse=True)[:3]
    out = []
    for (t, n), v in by.items():
        if t != "tela" or len(v) < min_n or p90(v) <= goal_page_s:
            continue
        cause = ("; ".join(f"{k} '{str(nm)[:60]}' (90% em {s:.1f} s)" for s, k, nm in slow_parts)
                 if slow_parts else "a montagem da própria tela (nenhuma consulta/função lenta registrada)")
        d = _alert_once(DIAGNOSTICO, "tela_lenta", str(n), "p90", {"medicoes": len(v), "p90_s": round(p90(v), 2),
                        "meta_s": goal_page_s}, f"causa provável: {cause}", "nada a desfazer (só diagnóstico)", now)
        if d:
            out.append(d)
    return out


_FRAME = re.compile(r'File "([^"]+)", line (\d+)')


def parse_error_log(text: str) -> List[Dict[str, str]]:
    """Blocos de data/erros_tela.log ('--- título' + rastro) → [{'titulo', 'erro', 'onde'}]."""
    out = []
    for block in re.split(r"(?m)^--- ", text or ""):
        if not block.strip():
            continue
        lines = [ln for ln in block.splitlines() if ln.strip()]
        title = lines[0].strip() if lines else "?"
        err = next((ln.strip() for ln in reversed(lines) if re.match(r"^[A-Za-z_.]+(Error|Exception|Warning)\b",
                                                                       ln.strip())), lines[-1].strip() if lines else "")
        frames = [(f, ln) for f, ln in _FRAME.findall(block)]
        own = [f"{Path(f).name}:{ln}" for f, ln in frames if "site-packages" not in f]
        out.append({"titulo": title, "erro": err[:200], "onde": own[-1] if own else (
            f"{Path(frames[-1][0]).name}:{frames[-1][1]}" if frames else "?")})
    return out


def diagnose_errors(text: str, min_repeat: int = 3, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Erro que se repete (mesmo tipo no mesmo arquivo:linha ≥ min_repeat vezes) → diagnóstico."""
    blocks = parse_error_log(text)
    cnt = Counter((b["erro"].split(":")[0], b["onde"]) for b in blocks)
    out = []
    for (etype, where), n in cnt.most_common():
        if n < min_repeat:
            break
        titles = sorted({b["titulo"] for b in blocks if b["onde"] == where})[:3]
        d = _alert_once(DIAGNOSTICO, "erro_recorrente", where, etype, {"vezes": n, "telas": titles},
                        f"causa provável: {etype} em {where} (o mesmo ponto do código falhou {n} vezes)",
                        "nada a desfazer (só diagnóstico)", now)
        if d:
            out.append(d)
    return out


# ------------------------------------------------------------------------------------------- drift do Scout
def universe_summary(df, col: str = "qualidade", id_col: str = "pid", top: int = 50) -> Dict[str, Any]:
    import pandas as pd

    s = pd.to_numeric(df[col], errors="coerce") if col in getattr(df, "columns", []) else pd.Series(dtype=float)
    s = s.dropna()
    out: Dict[str, Any] = {"n": int(len(s))}
    if len(s):
        out.update(p50=float(s.quantile(.5)), p90=float(s.quantile(.9)), p99=float(s.quantile(.99)),
                   media=round(float(s.mean()), 2))
        if id_col in df.columns:
            ranked = df.assign(_q=pd.to_numeric(df[col], errors="coerce")).dropna(subset=["_q"])
            out["top"] = [str(x) for x in ranked.sort_values("_q", ascending=False)[id_col].head(top)]
    return out


def drift_reasons(prev: Dict[str, Any], cur: Dict[str, Any]) -> List[str]:
    if not prev or not cur or not prev.get("n") or not cur.get("n"):
        return []
    r = []
    for k, lim in (("p50", DRIFT_P50), ("p90", DRIFT_P90)):
        if prev.get(k) is not None and cur.get(k) is not None and abs(cur[k] - prev[k]) > lim:
            r.append(f"{k} mudou {cur[k] - prev[k]:+.1f} pontos ({prev[k]:.0f} → {cur[k]:.0f})")
    if abs(cur["n"] - prev["n"]) / max(prev["n"], 1) > DRIFT_N_FRAC:
        r.append(f"universo mudou de {prev['n']} para {cur['n']} jogadores")
    a, b = set(prev.get("top") or []), set(cur.get("top") or [])
    if a and b:
        ov = len(a & b) / max(len(a), 1)
        if ov < DRIFT_TOP_OVERLAP:
            r.append(f"só {ov:.0%} do top {len(a)} continua no top")
    return r


def seals() -> Dict[str, Dict[str, Any]]:
    return _read_json("selos.json", {})


def seal_ok(name: str = SEAL) -> bool:
    return not (seals().get(name) or {}).get("suspenso")


def record_snapshot(summary: Dict[str, Any], version: str, now: Optional[datetime] = None) -> List[str]:
    """Guarda o resumo da fotografia e compara com a anterior. Drift → selo suspenso; sem drift → selo volta."""
    now = _now(now)
    hist = _read_json("scout_resumos.json", [])
    if hist and hist[-1].get("versao") == version:
        return []                                             # mesma fotografia: nada a comparar
    prev = hist[-1]["resumo"] if hist else None
    hist = (hist + [{"versao": version, "em": _iso(now), "resumo": summary}])[-10:]
    _write_json("scout_resumos.json", hist)
    reasons = drift_reasons(prev or {}, summary)
    s = seals()
    if reasons and seal_ok():
        s[SEAL] = {"suspenso": True, "desde": _iso(now), "motivos": reasons, "fotografia": version}
        _write_json("selos.json", s)
        act(CORRECAO, "selo_suspenso", SEAL, {"motivos": reasons, "fotografia": version},
            "selo 'calibrado' das notas do Scout suspenso até a conferência (as notas continuam na tela)",
            f"python -m src.ops.actuators --restaurar-selo {SEAL}", now)
    elif prev and not reasons and not seal_ok() and (s.get(SEAL) or {}).get("auto", True):
        restore_seal(SEAL, now, why="duas fotografias seguidas sem drift")
    return reasons


def restore_seal(name: str = SEAL, now: Optional[datetime] = None, why: str = "restaurado à mão") -> bool:
    s = seals()
    if not (s.get(name) or {}).get("suspenso"):
        return False
    s[name] = {"suspenso": False, "desde": _iso(_now(now)), "motivo": why}
    _write_json("selos.json", s)
    act(CORRECAO, "selo_restaurado", name, {"motivo": why}, "selo 'calibrado' de volta",
        "o selo é suspenso de novo se a próxima fotografia mudar muito", now)
    return True


# ------------------------------------------------------------------------------------------------- tudo junto
def run_checks(db=None, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Verificações de nível 1–2 (e o drift, nível 3). Cada parte isolada: uma falha não derruba as outras."""
    res: Dict[str, Any] = {}
    try:
        if db is None:
            from src.data_hub.db import DataHubDB

            db = DataHubDB()
        from src.data_hub.freshness import report

        with db.connect() as c:
            res["frescor"] = len(check_freshness(report(c), now))
            res["duplicadas_novas"] = queue_duplicates(find_duplicate_matches(c), now)
    except Exception as exc:                                  # noqa: BLE001
        res["banco_erro"] = scrub(f"{type(exc).__name__}: {exc}")
    try:
        from src.ui import perf

        res["telas_lentas"] = len(diagnose_perf(perf.read(current_only=True), perf.GOAL_PAGE_S, perf.GOAL_FUNC_S,
                                                now=now))
    except Exception as exc:                                  # noqa: BLE001
        res["perf_erro"] = scrub(f"{type(exc).__name__}: {exc}")
    try:
        p = Path("data/erros_tela.log")
        res["erros_recorrentes"] = len(diagnose_errors(p.read_text(encoding="utf-8", errors="replace")[-200_000:],
                                                       now=now)) if p.exists() else 0
    except Exception as exc:                                  # noqa: BLE001
        res["erros_erro"] = scrub(f"{type(exc).__name__}: {exc}")
    try:
        from src.scout import snapshot as S

        ver = f"{S.SNAP_PATH.name}@{int(S.SNAP_PATH.stat().st_mtime)}" if S.SNAP_PATH.exists() else None
        hist = _read_json("scout_resumos.json", [])
        if ver and not (hist and hist[-1].get("versao") == ver):     # só lê a fotografia quando ela é nova
            import pandas as pd

            data = pd.read_pickle(S.SNAP_PATH)
            df = data.get("universe") if isinstance(data, dict) else data
            if df is not None:
                res["drift"] = record_snapshot(universe_summary(df), ver, now)
    except Exception as exc:                                  # noqa: BLE001
        res["drift_erro"] = scrub(f"{type(exc).__name__}: {exc}")
    return res


def state() -> Dict[str, Any]:
    return {"disjuntores": breakers(), "quarentena": quarantined(), "selos": seals(),
            "fila_duplicadas": len(review_queue()), "ultimas_atuacoes": read_log(20)}


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Atuadores do laboratório (níveis 1–3)")
    ap.add_argument("--verificar", action="store_true")
    ap.add_argument("--estado", action="store_true")
    ap.add_argument("--fechar")
    ap.add_argument("--liberar")
    ap.add_argument("--restaurar-selo")
    a = ap.parse_args(argv)
    if a.fechar:
        print("disjuntor fechado" if close_breaker(a.fechar) else "essa fonte não tem disjuntor registrado")
    if a.liberar:
        print("fonte liberada" if release(a.liberar) else "essa fonte não está em quarentena")
    if a.restaurar_selo:
        print("selo restaurado" if restore_seal(a.restaurar_selo) else "o selo não estava suspenso")
    if a.verificar:
        print(json.dumps(run_checks(), ensure_ascii=False, indent=1, default=str))
    if a.estado or not any([a.fechar, a.liberar, a.restaurar_selo, a.verificar]):
        print(json.dumps(state(), ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
