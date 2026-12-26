"""Rodada 34 — as notas do app antes × depois, na mesma base REAL (`site-diagnostico.yml`, `sondagem=notas`).

`app/` traz o código de ANTES (o ramo em `app_ref`, normalmente a `main`) e `tool/` o de AGORA (o ramo do disparo). Cada um monta os
Rankings e o mercado do Scout do zero, numa pasta própria; depois os 4 motores (o código de agora, nos dois casos) buscam nos dois
mercados: o que muda nas listas é só efeito das notas. Nada é gravado na base nem publicado.

Resumo e registro PÚBLICOS: só agregados. Os nomes (sem valor de mercado, taxa ou contrato) vão para `antes_depois_notas.md`, artefato de 1 dia.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

TOOL = Path(__file__).resolve().parents[1]
LABELS = {"antes": "antes", "depois": "depois"}
# o que cada versão refaz: nunca vem da pasta do app (a comparação seria com a fotografia guardada, não com o código)
SEASON = ("2025-07-01", "2026-07-01")                    # temporada inteira, já encerrada: conferência dos minutos com a terceira fonte
REBUILT = ("evaluations", "scout_universe", "elo_", "overall_calibration", "catalogo_")


# atletas cuja mudança foi pedida nas revisões, com a ficha completa no artefato
CASES = ("Arnaud Kalimuendo", "Teo Rodríguez Pagano", "Dominik Szoboszlai", "Ivan Lima", "Lima", "Jhon Alex Palacios", "Sverre Nypan", "Jhon Jhon",
         "José Rodríguez|Necaxa", "Henrik Bjørdal", "Ádám Nagy", "Mika Godts",
         "Carlos Eduardo|Palmeiras", "Yuta Arai", "Victor Hugo|Al Taawoun", "Maga", "Boulaye Dia", "Franco Pardo", "Marcos Leonardo", "Diego González|Atlas",
         "Franco Romero|Toluca", "André|São Paulo")


def trace_layers() -> None:
    """A nota depois de cada camada fica na fotografia (`camada_*`), nas duas versões, sem mudar conta nenhuma: a auditoria das camadas já
    recebe todas; aqui só se guarda o que ela recebeu."""
    from src.scout import overall as O

    audit, final, kept = O.layer_audit, O.finalize_overall, []

    def keep(layers):
        kept[:] = [(name, values.copy()) for name, values in layers]
        return audit(layers)

    def finalize(*args, **kw):
        kept.clear()
        out = final(*args, **kw)
        same = [(f"camada_{name}", v) for name, v in kept if v.index.equals(out.index)]
        return out.assign(**dict(same)) if same else out

    O.layer_audit, O.finalize_overall = keep, finalize
    trace_sums(O)


def trace_sums(O) -> None:
    """A conta da nota de cada atleta (`conta_*`), com as funções da própria versão: o desvio de cada ingrediente, o peso que ele teve, a soma, a régua da
    posição, a correção aprendida e a colocação. Guarda o que o modelo calculou, sem recalcular nota."""
    import pandas as pd

    zscore, correct, ladder, final, last = O.zscore, O.apply_correction, O.ladder, O.finalize_overall, {}

    def z_(c, w):
        z = zscore(c, w)
        last["z"] = (c, w, z)
        return z

    def correct_(s, comps, age, corr):
        out = correct(s, comps, age, corr)
        last["regua"] = (s, out)
        return out

    def ladder_(s, *a):
        if "colocacao" not in last or "regua" in last and s is last["regua"][1]:
            last["colocacao"] = s.rank(ascending=False, method="min")
        return ladder(s, *a)

    def finalize(*args, **kw):
        last.clear()
        out = final(*args, **kw)
        c, w, z = last["z"]
        if not z.index.equals(out.index):
            return out
        parts = {"reputacao": O.rep_z(c), "desempenho": O._probit(c["P"]), "nota_dos_jogos": O._probit(c["T"]) if "T" in c else z * float("nan"),
                 "nivel": (pd.to_numeric(c["L"], errors="coerce").fillna(45) - 50) / 20}
        wp, wt, wl = w.get("wP", 0) * parts["desempenho"].notna(), w.get("wT", 0) * parts["nota_dos_jogos"].notna(), w.get("wL", 0)
        # o peso da reputação muda por atleta (minutos, números contra fama): sai da própria soma
        rest = wp * (parts["desempenho"].fillna(0) - z) + wt * (parts["nota_dos_jogos"].fillna(0) - z) + wl * (parts["nivel"] - z)
        gap = z - parts["reputacao"]
        wr = (rest / gap.where(gap.abs() > 1e-6)).clip(lower=0).where(parts["reputacao"].notna(), 0)
        total = wr + wp + wt + wl
        cols = {f"conta_desvio_{k}": v.round(2) for k, v in parts.items()}
        cols.update({f"conta_peso_{k}": (100 * v / total).round(0) for k, v in (("reputacao", wr), ("desempenho", wp), ("nota_dos_jogos", wt), ("nivel", wl))})
        cols["conta_soma"] = z.round(2)
        for name, v in (("conta_regua", last["regua"][0]), ("conta_correcao", last["regua"][1] - last["regua"][0]), ("conta_colocacao", last["colocacao"])):
            if v.index.equals(out.index):
                cols[name] = v.round(2)
        return out.assign(**cols)

    O.zscore, O.apply_correction, O.ladder, O.finalize_overall = z_, correct_, ladder_, finalize


def _resources() -> float:
    try:
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    except Exception:                                    # noqa: BLE001 — Windows não tem
        return float("nan")


def own_data(source: Path, dest: Path) -> Path:
    """Pasta `data/` própria: o cadastro (`lake`) e o resto por atalho, `processed` copiada sem o que a versão refaz."""
    dest.mkdir(parents=True, exist_ok=True)
    for item in sorted(source.iterdir()) if source.exists() else []:
        if item.name != "processed" and not (dest / item.name).exists():
            (dest / item.name).symlink_to(item.resolve())
    (dest / "processed").mkdir(exist_ok=True)
    for item in sorted((source / "processed").glob("*")) if (source / "processed").exists() else []:
        if not item.name.startswith(REBUILT):
            (shutil.copytree if item.is_dir() else shutil.copy2)(item, dest / "processed" / item.name)
    return dest


def folder(root: Path, dest: Path, data: Path) -> Path:
    """Pasta de trabalho de uma versão: os arquivos do código por atalho, com a `data/` dada. `.streamlit` é copiada: guarda cache."""
    dest.mkdir(parents=True, exist_ok=True)
    for item in sorted(root.iterdir()):
        if item.name in ("data", ".git", ".streamlit") or (dest / item.name).exists():
            continue
        (dest / item.name).symlink_to(item.resolve())
    if (root / ".streamlit").exists() and not (dest / ".streamlit").exists():
        shutil.copytree(root / ".streamlit", dest / ".streamlit", ignore=shutil.ignore_patterns("cache", "secrets.toml"))
    (dest / "data").symlink_to(data.resolve())
    return dest


def child(mode: str, root: Path, cwd: Path) -> subprocess.Popen:
    env = {**os.environ, "PYTHONPATH": str(root), "AUTO_SYNC": "0", "TIL_NOTAS_FILHO": "1"}
    env.pop("GITHUB_STEP_SUMMARY", None)
    with open(cwd / f"{mode}.log", "w", encoding="utf-8") as log:
        return subprocess.Popen([sys.executable, str(Path(__file__).resolve()), f"--{mode}", str(root)], cwd=cwd, env=env, stdout=log,
                                stderr=subprocess.STDOUT)


def wait(jobs: Dict[str, subprocess.Popen], folders: Dict[str, Path], mode: str) -> None:
    """Espera as duas versões; uma que falha derruba a medição (comparar com metade seria inventar)."""
    failed = []
    for name, job in jobs.items():
        code = job.wait()
        tail = (folders[name] / f"{mode}.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-12:]
        print(f"::group::{mode} · {name} (saída {code})\n" + "\n".join(tail) + "\n::endgroup::", flush=True)
        if code:
            failed.append(name)
    if failed:
        raise SystemExit(f"::error::{mode} falhou em: {', '.join(failed)} — sem comparação")


# --------------------------------------------------------------------------------------------- processos filhos
def build() -> None:
    """Rankings e mercado do Scout, do zero, com o código da raiz dada."""
    from src.data_hub.db import DataHubDB
    from src.scout import evaluation as EV
    from src.scout import snapshot as S

    trace_layers()
    db, out = DataHubDB(), {}
    t = time.time()
    res = EV.build(db)
    EV.save(res)
    out["rankings_s"], out["jogos"] = round(time.time() - t), res.get("jogos")
    del res
    g = EV.player_games(db, since=SEASON[0], until=SEASON[1])                          # para conferir com a terceira fonte
    g[["core", "day", "minutes", "team_name"]].to_parquet("atuacoes.parquet")
    out["atuacoes"] = len(g)
    del g
    t = time.time()
    data = S.build_universe(db)
    out["scout_s"], out["linhas"] = round(time.time() - t), len(data["universe"])
    S.save(data)
    out["pico_mb"] = round(_resources())
    Path("montagem.json").write_text(json.dumps(out), encoding="utf-8")
    print("montagem:", out)


def battery() -> None:
    """Os 4 motores (código de agora) na fotografia desta pasta."""
    sys.path.insert(0, str(TOOL / "scripts"))
    import motores_scout as M

    r = M.measure(json.loads(os.environ["TIL_NOTAS_BASE"]))
    if not r:
        raise SystemExit("mercado vazio")
    Path("motores.json").write_text(json.dumps(r, ensure_ascii=False, default=float), encoding="utf-8")
    print("bateria:", len(r["listas"]), "buscas ·", r["numeros"].get("clubes_que_falharam") or "nenhum clube falhou")


# ------------------------------------------------------------------------------------------------------ principal
def result(cwd: Path) -> tuple:
    import pandas as pd

    p = cwd / "data" / "processed"
    snap = max(p.glob("scout_universe_v*.pkl"), key=lambda f: f.stat().st_mtime)
    ev = json.loads((p / "evaluations.json").read_text(encoding="utf-8"))
    return pd.read_pickle(snap)["universe"].reset_index(drop=True), {**ev, "jogadores": pd.read_parquet(p / "evaluations.parquet")}


def run(info: Dict[str, Any], old: Path, new: Path, work: Path) -> Dict[str, Any]:
    """Monta as duas versões (uma de cada vez: cada montagem usa vários GB), roda os motores nas duas e compara."""
    from src.scout import snapshot as S
    from src.validation import ratings_compare as RC

    roots, builds, runs = {"antes": old, "depois": new}, {}, {}
    for name, root in roots.items():
        data = own_data(old / "data", work / f"dados_{name}")
        builds[name] = folder(root, work / f"montar_{name}", data)
        runs[name] = folder(new, work / f"motores_{name}", data)
        t = time.time()
        wait({name: child("montar", root, builds[name])}, builds, "montar")
        print(f"{name}: Rankings e Scout montados em {time.time() - t:.0f} s", flush=True)
    os.environ["TIL_NOTAS_BASE"] = json.dumps(info, ensure_ascii=False)
    t = time.time()
    wait({n: child("motores", new, runs[n]) for n in runs}, runs, "motores")
    print(f"os 4 motores nos dois mercados: {time.time() - t:.0f} s", flush=True)
    made = {n: json.loads((builds[n] / "montagem.json").read_text(encoding="utf-8")) for n in roots}
    eng = {n: json.loads((runs[n] / "motores.json").read_text(encoding="utf-8")) for n in roots}
    a, b = ((*result(builds[n]), eng[n]["listas"]) for n in roots)
    s = RC.compare(a, b)
    s["montagem"] = made
    s["terceira"], sample = third(builds, a[0], b[0])
    s["recusa"] = S.validate_candidate({"universe": b[0]}, {"jogadores": len(a[0])})
    return {"numeros": s, "motores": eng, "nomes": names(RC, a, b) + sample}


def third(builds: Dict[str, Path], before, after) -> tuple:
    """Os minutos das duas versões conferidos com as aparições do Transfermarkt: os números e, para o artefato, as atuações ainda repetidas."""
    from datetime import date

    import pandas as pd

    from src.squad import data as D
    from src.validation import minutes_check as MC

    tm, clubs = D.table("tm_aparicoes", ["jogo_id", "transfermarkt_id", "nome", "data", "minutos", "clube_id"]), D.table("tm_clubes", ["transfermarkt_id", "nome"])
    season = tm[tm["data"].astype(str).between(SEASON[0], SEASON[1], inclusive="left")] if not tm.empty else tm
    ours = {n: pd.read_parquet(f / "atuacoes.parquet") for n, f in builds.items()}
    sample = ["", "## Atuações ainda contadas mais de uma vez (amostra)", *MC.repeated(ours["depois"], season, clubs)]
    return {"aparicoes": MC.appearances(ours, season, clubs), "ano": MC.totals({"antes": before, "depois": after}, tm, date.today().isoformat())}, sample


def names(RC, a: tuple, b: tuple) -> List[str]:
    """Quem mais mudou de nota e quem entra ou sai de cada lista (artefato de 1 dia)."""
    p = RC.pair(a[0], b[0])[0]
    L = ["## Os 30 primeiros do mercado, antes e depois", *RC.leaders(a[0], b[0], p), "", "## Quem mais mudou na nota do Scout (900+ minutos)",
         *RC.movers(a[0], b[0], p), "", "## Quem perdeu os minutos do ano", *RC.lost(a[0], b[0], p), "",
         *RC.split_people(a[0], b[0], p), "", "## Fichas pedidas", *RC.case_files(a[0], b[0], CASES), "", "## Listas dos motores"]
    tag = lambda p: f"{p['nome']} ({p['clube']}, {p['papel']})"
    for cell, engines in a[2].items():
        for m, x in engines.items():
            y = b[2].get(cell, {}).get(m)
            if y is None:
                continue
            gone, new = [p for p in x if not any(RC._same(p, q) for q in y)], [q for q in y if not any(RC._same(p, q) for p in x)]
            if gone or new:
                L.append(f"- {cell} · {RC.ENGINES[m]}: saem {', '.join(map(tag, gone)) or '—'}; entram {', '.join(map(tag, new)) or '—'}")
    return L


def main() -> int:
    logging.disable(logging.WARNING)
    sys.path.insert(0, str(TOOL))
    sys.path.insert(0, str(TOOL / "scripts"))
    import _base_real as BR

    info = BR.prepare("cheia")
    BR.check_app_base(info)
    from src.data_hub.db import DataHubDB
    from src.recruitment import market_intel as MI
    from src.validation import minutes_check as MC
    from src.validation import ratings_compare as RC

    MI.seed(DataHubDB())                                 # as notas de mercado entram antes: as duas baterias leem as mesmas
    old, work = Path(".").resolve(), Path("..").resolve() / "antes_depois"
    sha = lambda p: subprocess.run(["git", "-C", str(p), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "?"
    r = run(info, old, TOOL, work)
    s, made = r["numeros"], r["numeros"]["montagem"]
    text = "\n".join([
        "### Notas do app: antes × depois das correções da rodada 34", "", BR.banner(info), "",
        f"Antes: código {sha(old)}. Depois: código {sha(TOOL)}. Montagem (Rankings + Scout) em {made['antes']['rankings_s']} + "
        f"{made['antes']['scout_s']} s antes e {made['depois']['rankings_s']} + {made['depois']['scout_s']} s depois; pico de memória "
        f"{made['antes']['pico_mb']} e {made['depois']['pico_mb']} MB.",
        "A trava da fotografia " + (f"RECUSARIA a nova: {s['recusa']}." if s["recusa"] else "aceita a nova no lugar da antiga."), "",
        MC.to_md(s["terceira"]["aparicoes"], s["terceira"]["ano"]), f"Temporada conferida: {SEASON[0]} a {SEASON[1]} (exclusive).", "", RC.to_md(s)])
    print(text)
    print("::group::números agregados (JSON, sem nomes)")
    print(json.dumps(s, ensure_ascii=False, default=float))
    print("::endgroup::")
    for n in LABELS:
        print(f"::group::os 4 motores com as notas de {n}\n{r['motores'][n]['texto']}\n::endgroup::")
    BR.write_summary(text)
    Path("antes_depois_notas.md").write_text(text + "\n\n" + "\n".join(r["nomes"]), encoding="utf-8")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in ("--montar", "--motores"):
        logging.disable(logging.WARNING)
        sys.path[:0] = [sys.argv[2]]
        import src

        if Path(next(iter(src.__path__))).resolve().parent != Path(sys.argv[2]).resolve():
            raise SystemExit("o processo abriu o código de outra versão")
        raise SystemExit((build if sys.argv[1] == "--montar" else battery)())
    raise SystemExit(main())
