"""
Processo de fundo do Tactical Intelligence Lab (rodada 7 — velocidade).

Antes, a FotMob, a conversão do OpenPlay, a sincronização diária e o ao vivo rodavam como THREADS dentro do
processo do Streamlit. Contas pesadas em pandas disputavam o mesmo interpretador da tela (GIL), e cada jogo
gravado invalidava a versão do catálogo na memória da tela, que relia 300 mil partidas no clique seguinte.

Agora tudo isso roda AQUI, num processo separado e com prioridade baixa:
  * a tela não perde velocidade (outro processo, outro interpretador);
  * gravações daqui não mexem no cache da tela (ela adota a versão nova no ritmo de `stable_version`, 10 min);
  * o andamento vai para `data/worker_status.json`, que a tela só lê;
  * o processo encerra sozinho quando o app (processo pai) fecha — nada fica rodando escondido.

Uso manual (opcional): python -m src.data_hub.worker  (sem --pai, roda até Ctrl+C)
Desligar o processo e voltar às threads antigas: AUTO_SYNC_MODE=thread no .env.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

STATUS_PATH = Path("data/worker_status.json")
PID_PATH = Path("data/worker.pid")
HEARTBEAT_S = 5


def pid_alive(pid: int) -> bool:
    """Processo ainda existe? (no Windows, os.kill(pid, 0) MATA o processo — por isso a API do Windows)."""
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            return bool(ok) and code.value == STILL_ACTIVE
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _jsonable(d: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    for k, v in d.items():
        if isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, (str, int, float, bool, type(None), list)):
            out[k] = v
        else:
            out[k] = str(v)
    return out


def write_status(extra: Optional[Dict[str, Any]] = None) -> None:
    from src.data_hub import autosync as A

    data = {"pid": os.getpid(), "heartbeat": datetime.now(timezone.utc).isoformat(),
            "sync": _jsonable(A._state), "fotmob": _jsonable(A._fm), "openplay": _jsonable(A._OPENPLAY),
            "live": _jsonable(A._live), "resultados": _jsonable(A._results), **(extra or {})}
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STATUS_PATH)


def read_status(max_age_s: float = 60) -> Optional[Dict[str, Any]]:
    """Andamento do processo de fundo; None se ele não está vivo (sem batimento recente)."""
    try:
        data = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        hb = datetime.fromisoformat(data["heartbeat"])
        if (datetime.now(timezone.utc) - hb).total_seconds() > max_age_s:
            return None
        return data
    except Exception:
        return None


def _lower_priority() -> None:
    try:
        if os.name == "nt":
            import ctypes

            BELOW_NORMAL = 0x4000
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BELOW_NORMAL)
        else:
            os.nice(10)
    except Exception:
        pass


def _scheduled_sync_loop(db) -> None:
    """A sincronização de 3 h / 24 h (antes disparada pela tela) agora roda aqui, conferindo a cada 10 min."""
    from src.data_hub import autosync as A

    while A.enabled():
        try:
            if not A._state["running"]:
                pending = A.due(db)
                if pending:
                    from src.data_hub import activity

                    # rodada 27f: as bases de 3 h/24 h esperam a tela parada (até 30 min) — gravar centenas de milhares
                    # de linhas no meio do uso deixava o app lento. Os resultados do dia seguem no laço próprio.
                    activity.wait_idle(A._state, "fase", max_wait_s=1800)
                    A._state.update(running=True, last_attempt=datetime.now(timezone.utc), due=pending)
                    A._run(pending, db)
        except Exception as exc:
            A._state["last_error"] = f"{type(exc).__name__}: {exc}"
        try:
            nxt = A._next(db)
            A._state["next_quick"] = nxt.isoformat() if nxt else None
        except Exception:
            pass
        time.sleep(600)


_scout_state: Dict[str, Any] = {"ultima": None, "erro": None, "rodando": False}


def _measure_old_cover(db, S) -> None:
    """Fotografia em uso parcial/antiga: mede quais competições da base faltam nela (só uma vez por fotografia)."""
    try:
        from src.scout import completeness as C

        m = S.meta() or {}
        if S.SNAP_PATH.exists() and not m.get("parcial"):
            return
        old = S.SNAP_PATH if S.SNAP_PATH.exists() else S.newest_old()
        prev = C.read_cover() or {}
        tag = f"{old.name if old else ''}:{m.get('built_at')}"
        if old is None or prev.get("fotografia") == tag:
            return
        import pandas as pd

        data = pd.read_pickle(old)
        u = data.get("universe") if isinstance(data, dict) else None
        C.measure(db, u, tag)
        del data, u
    except Exception:
        pass


def _scout_snapshot_loop(db) -> None:
    """Refaz a fotografia do universo do Scout quando ela passa de SCOUT_SNAPSHOT_HOURS (confere a cada 15 min)."""
    from src.scout import snapshot as S

    time.sleep(60)                                   # deixa o app abrir primeiro
    while True:
        try:
            a = S.age_hours()
            from src.data_hub import activity

            if a is not None or S.newest_old() is not None:   # há fotografia (nova ou anterior): refaz com a tela parada
                activity.wait_idle(_scout_state, "fase")
            if S.should_rebuild():               # rodada 27p: parcial também · r28i: sem laço após recusa
                _scout_state["rodando"] = True
                _measure_old_cover(db, S)        # r28i: a tela já lista as competições que faltam na antiga
                m = S.rebuild(db)
                _scout_state.update(ultima=m.get("built_at"), erro=None)
        except Exception as exc:
            _scout_state["erro"] = f"{type(exc).__name__}: {exc}"
        finally:
            _scout_state["rodando"] = False
        time.sleep(900)


_base_state: Dict[str, Any] = {"jogos": None, "erro": None}


def _baselines_loop(db) -> None:
    """Cresce a referência do 'jogo típico' (Fortes e fracos) em lotes de 100 jogos com lances, até 1.500."""
    from src.metrics.strengths_weaknesses import ReferenceBaselineBuilder as B

    time.sleep(120)
    while True:
        from src.data_hub import activity

        activity.wait_idle(_base_state, "fase")      # rodada 11: jogo típico e régua só com a tela parada
        try:                                         # rodada 12: índice de jogadores da busca, 1x por dia
            from src.ui.pages import players_search as PS

            if not PS.INDEX_PATH.exists() or time.time() - PS.INDEX_PATH.stat().st_mtime > 86400:
                PS.save_player_index(PS.build_player_index(db))
        except Exception:
            pass
        try:                                         # rodada 13: índices de velocidade (só se faltarem; tela parada)
            if db.missing_speed_indexes():
                db.ensure_speed_indexes()
        except Exception:
            pass
        try:                                         # rodada 20: apelidos de times entre fontes, 1x por dia
            from src.data_hub import team_alias as TA

            with db.connect() as _c:
                _row = _c.execute("SELECT MAX(built_at) FROM team_aliases").fetchone() \
                    if _c.execute("SELECT 1 FROM sqlite_master WHERE name='team_aliases'").fetchone() else None
            if not _row or not _row[0] or _row[0][:10] != time.strftime("%Y-%m-%d"):
                TA.build(db)
        except Exception:
            pass
        try:                                         # rodada 16: avaliações de jogadores (rankings), 1x por dia
            from src.scout import evaluation as EV

            if not EV.OUT_PATH.exists() or time.time() - EV.OUT_PATH.stat().st_mtime > 86400:
                EV.save(EV.build(db))
                try:                                 # completa idades pela Wikidata (até 400 nomes por dia)
                    from src.data_hub.sources import wikidata as WD

                    ev = EV.load()["jogadores"]
                    names = ev.loc[ev["idade"].isna() & (ev["minutes"] >= 450)].sort_values(
                        "minutes", ascending=False)["player_name"].head(400).tolist()
                    if names:
                        WD.enrich(db, names)
                except Exception:
                    pass
        except Exception:
            pass
        try:                                         # rodada 22: elencos FotMob (idade, país, valor) do Brasil,
            # América do Sul e seleções de base, 1x por semana e só com a tela parada (~300 pedidos, poucos minutos)
            from src.data_hub import autosync as _A
            from src.data_hub import sync_policy as _P

            last = _P.last_synced(db, "fotmob", "_elencos_semana")
            if _A.fotmob_enabled() and _A.enabled() and (last is None or
                                                         datetime.now(timezone.utc) - last > timedelta(days=7)):
                from src.data_hub.service import MatchDataService
                from src.data_hub.sources.fotmob import REGIONS

                lgs = REGIONS["brasil"] + REGIONS["sulamericanas"]
                MatchDataService(db=db).fotmob.sync_rosters(lgs)
                _P.mark_synced(db, "fotmob", "_elencos_semana")
        except Exception:
            pass
        try:                                         # rodada 13: régua dos confrontos do pré-jogo, 1x por dia
            from src.squad import matchups as MU

            MU.reference(db)                         # só recalcula se o arquivo tiver mais de 24 h
        except Exception:
            pass
        try:                                         # rodada 9: régua da IA do laboratório, refeita 1x por dia
            from src.intelligence.lab_ai import reference as LR

            if not LR.REF_PATH.exists() or time.time() - LR.REF_PATH.stat().st_mtime > 86400:
                LR.build(db)
        except Exception:
            pass
        try:
            before = len(B.load_cached().get("match_ids", []))
            r = B.grow(db.load_events, db_path=str(db.db_path), batch=100)
            after = len(r.get("match_ids", []))
            _base_state.update(jogos=after, erro=None)
            time.sleep(30 if after > before and after < B.TARGET_MATCHES else 3600)
        except Exception as exc:
            _base_state["erro"] = f"{type(exc).__name__}: {exc}"
            time.sleep(1800)


REPAIRS_PATH = Path("data/processed/reparos_feitos.json")
REPAIRS = ("espn_unidades_r28i", "espn_tiro_de_meta_r28o", "espn_minutos_sumula_r28r")


def _ops_loop(db) -> None:
    """Rodada 29: verificações dos atuadores (frescor, duplicadas, telas lentas, erros, drift do Scout) a cada 6 h,
    com a tela parada. Só níveis 1–3 (alerta, diagnóstico, correção reversível) — src/ops/actuators.py."""
    time.sleep(300)
    while True:
        try:
            from src.data_hub import activity
            from src.ops import actuators as OPS

            activity.wait_idle({}, "fase")
            OPS.run_checks(db)
        except Exception:                                # noqa: BLE001 — nunca derruba o processo de fundo
            pass
        time.sleep(6 * 3600)


def run_repairs(db, path: Path = REPAIRS_PATH) -> Dict[str, Any]:
    """Reparos de dados que rodam UMA vez, sozinhos, no processo de fundo (o usuário não precisa rodar nada).
    Cada reparo é idempotente; falha (banco ocupado) fica para a próxima abertura."""
    import json as _json

    try:
        done = _json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        done = {}
    out: Dict[str, Any] = {}
    for name in REPAIRS:
        if name in done:
            continue
        try:
            if name == "espn_unidades_r28i":
                from src.data_hub.sources import espn_core as CORE

                with db.connect() as conn:
                    res = CORE.repair_units(conn)
                    conn.commit()
            elif name == "espn_tiro_de_meta_r28o":
                from src.data_hub.sources import espn_core as CORE

                with db.connect() as conn:
                    res = CORE.repair_goal_kicks(conn)
                    conn.commit()
            elif name == "espn_minutos_sumula_r28r":
                from src.data_hub import minutes as MIN

                from src.data_hub.sources import espn_commentary as NARR

                import sqlite3 as _sq

                from src.data_hub import activity as _act

                _act.wait_idle(max_wait_s=6 * 3600, step_s=20)   # rodada 28s: nunca disputa a base com a tela
                _pause = (lambda: _act.wait_idle(max_wait_s=6 * 3600, step_s=20))
                with db.connect() as conn:
                    try:
                        res = {**NARR.repair_names(conn, commit_every=500, pause=_pause),
                               **MIN.fill_from_timeline(conn, commit_every=100, pause=_pause)}
                    except _sq.OperationalError as exc:      # base sem as tabelas de escalação/linha do tempo
                        if "no such" not in str(exc):
                            raise
                        res = {"linhas": 0, "obs": "base sem escalações/linha do tempo"}
                    conn.commit()
            else:
                continue
            done[name] = {"em": time.strftime("%Y-%m-%d %H:%M"), **res}
            out[name] = res
        except Exception as exc:                     # noqa: BLE001 — tenta de novo na próxima abertura
            out[name] = {"erro": type(exc).__name__}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(_json.dumps(done, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Processo de fundo: FotMob, OpenPlay, sincronização e ao vivo.")
    ap.add_argument("--pai", type=int, default=0, help="PID do app; o processo encerra quando o app fecha")
    a = ap.parse_args(argv)
    os.environ["TIL_IN_WORKER"] = "1"
    _lower_priority()
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except Exception:
        pass
    from src.data_hub import autosync as A
    from src.data_hub.db import DataHubDB

    PID_PATH.parent.mkdir(parents=True, exist_ok=True)
    PID_PATH.write_text(str(os.getpid()), encoding="utf-8")
    db = DataHubDB()
    threading.Thread(target=run_repairs, args=(db,), daemon=True, name="til-reparos").start()
    A.start_threads(db)
    threading.Thread(target=_scheduled_sync_loop, args=(db,), daemon=True, name="til-autosync").start()
    threading.Thread(target=_scout_snapshot_loop, args=(db,), daemon=True, name="til-scout").start()
    threading.Thread(target=_baselines_loop, args=(db,), daemon=True, name="til-referencia").start()
    threading.Thread(target=_ops_loop, args=(db,), daemon=True, name="til-ops").start()
    beats = 0
    try:
        while True:
            write_status({"scout": _jsonable(_scout_state), "referencia": _jsonable(_base_state)})
            beats += 1
            if beats % 24 == 0:                          # ~2 min: enxuga o arquivo de escrita do SQLite (WAL)
                from src.data_hub import activity

                activity.checkpoint(db)
            if a.pai and not pid_alive(a.pai):
                break                                    # o app fechou: encerra junto
            manual = Path("data/atualizacao_manual.lock")   # rodada 25c: atualizar_tudo.ps1 rodando → sai do caminho
            if manual.exists() and time.time() - manual.stat().st_mtime < 6 * 3600:
                break
            time.sleep(HEARTBEAT_S)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if PID_PATH.exists() and PID_PATH.read_text().strip() == str(os.getpid()):
                PID_PATH.unlink()
        except Exception:
            pass
    return 0


_spawn_lock = threading.Lock()


def ensure_worker() -> bool:
    """Chamado pela TELA: garante um (só um) processo de fundo vivo. Barato — lê um arquivo."""
    if read_status(max_age_s=30):
        return True
    with _spawn_lock:
        try:
            pid = int(PID_PATH.read_text().strip()) if PID_PATH.exists() else 0
        except Exception:
            pid = 0
        if pid and pid_alive(pid):
            return True                                  # já subindo (ainda sem batimento)
        import subprocess

        flags = 0
        kw: Dict[str, Any] = {}
        if os.name == "nt":
            flags = 0x08000000 | 0x00004000             # CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS
            kw["creationflags"] = flags
        else:
            kw["start_new_session"] = True
        log = Path("data/worker.log")
        log.parent.mkdir(parents=True, exist_ok=True)
        fh = open(log, "a", encoding="utf-8")
        p = subprocess.Popen([sys.executable, "-m", "src.data_hub.worker", "--pai", str(os.getpid())],
                             cwd=str(Path.cwd()), stdout=fh, stderr=fh, stdin=subprocess.DEVNULL, **kw)
        PID_PATH.write_text(str(p.pid), encoding="utf-8")
        return True


if __name__ == "__main__":
    sys.exit(main())
