"""Rodada 30 — raio-X do elenco e equipe de agentes na base REAL (GitHub Actions, `site-diagnostico.yml raio_x=sim`).

    cd app && python ../tool/scripts/raio_x_clubes.py

Casos reais de níveis diferentes (Brasil A/B, Europa). No resumo PÚBLICO do GitHub Actions só vão contagens (situações
A/B/C/D, quantos nomes, quantos barrados, tempo). O detalhe (nomes, nossa qualidade, faixa e porquê — sem valores de
mercado nem datas de contrato do cadastro) vai para `raio_x.md`, guardado como artefato de 1 dia.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CLUBS = [s.strip() for s in os.environ.get("TIL_RAIOX_CLUBES", "Cruzeiro,Corinthians,Palmeiras,Flamengo,Barcelona,"
                                                                  "Botafogo,Fortaleza,Vila Nova").split(",") if s.strip()]
QUESTIONS = ["Que lateral direito o {c} deveria contratar?",
             "Encontre três zagueiros para o {c}, com até 24 anos, melhores que as opções atuais em pelo menos duas "
             "características defensivas, até 5 milhões de euros, possibilidade realista"]


def _base() -> str:
    used = "site (reduzida)"
    try:
        from src.tools import site_pacote as SP

        if (os.getenv("HF_TOKEN") or "").strip():
            man = SP.fetch(dest_dir=SP.OUT_DIR, with_artifacts=True)
            db = SP.OUT_DIR / "nucleo.db"
            if db.exists():
                os.environ["TACTICAL_DB_PATH"] = str(db.resolve())
                used = "cheia" if SP.WORK_GZ in (man.get("arquivos") or {}) else "site (reduzida)"
            tgz = SP.OUT_DIR / SP.ART_TGZ                # fotografia do Scout, cadastro e réguas (como o robô diário)
            if tgz.exists():
                from src.tools import baixar_nucleo as BN

                staging = SP.OUT_DIR / "_artefatos"
                BN._extract_to_staging(tgz, staging)
                print(f"Artefatos no lugar: {BN._promote_artifacts(staging)} arquivos")
    except BaseException as e:                         # nunca imprime credencial: só o tipo do erro
        print(f"Base cheia indisponível ({type(e).__name__}); usando a do site.")
    if "TACTICAL_DB_PATH" not in os.environ:
        from src.tools import baixar_nucleo as B

        B.ensure_site()
    return used


def _strip(text: str) -> str:
    """Tira do detalhe o que é dado de terceiros (valor de mercado, datas de contrato do cadastro)."""
    import re

    text = re.sub(r"valor de mercado € [\d.,]+ mi[^;\n)]*", "valor de mercado (omitido)", text)
    text = re.sub(r"€ [\d.,]+ mi", "€ (omitido)", text)
    return re.sub(r"contrato até \d{2}/\d{4}", "contrato (data omitida)", text)


def _instrument(prov) -> dict:
    """Embrulha as leituras do AppProvider para medir quanto cada uma leva (só tempos, nenhum dado)."""
    timings: dict = {}
    for name in ("universe", "clubs", "roster", "buyer", "notes", "evaluations"):
        fn = getattr(prov, name, None)
        if fn is None:
            continue

        def wrapped(*a, _fn=fn, _name=name, **k):
            t = time.time()
            try:
                return _fn(*a, **k)
            finally:
                d = time.time() - t
                rec = timings.setdefault(_name, {"n": 0, "total": 0.0, "max": 0.0})
                rec["n"] += 1
                rec["total"] += d
                rec["max"] = max(rec["max"], d)

        setattr(prov, name, wrapped)
    return timings


def _profile_lines(txt: str) -> str:
    """Só as linhas da tabela do perfil, com o caminho encurtado (nada de dado)."""
    out = []
    for line in txt.splitlines():
        if line.strip().startswith(("ncalls", "1", "2", "3", "4", "5", "6", "7", "8", "9")) or "{" in line:
            out.append(line.replace(os.getcwd() + "/", "").replace(str(Path.home()), "~")[:180])
    return "\n".join(out[:40])


def main() -> int:
    logging.disable(logging.WARNING)
    used = _base()
    from src.intelligence.agents.provider import AppProvider
    from src.intelligence.agents.team import Coordenador

    prov = AppProvider()
    timings = _instrument(prov)                         # r34 (L4): tempo de cada leitura de dados, sem dado nenhum
    t0 = time.time()
    u = prov.universe()
    if u is None or len(u) == 0:
        print("Mercado do Scout VAZIO — a fotografia não foi encontrada; nada a avaliar.")
        return 1
    print(f"Base: {used} · mercado do Scout: {len(u)} jogadores · {time.time() - t0:.1f} s")
    clubs = prov.clubs()
    summary = [f"### Raio-X na base real ({used}) — mercado {len(u)} jogadores", "",
               "| Clube (pedido) | Clube achado | A | B | C | D | nomes | barrados | s |", "|---|---|---|---|---|---|---|---|---|"]
    detail = []
    timing_rows: list = []
    profile_txt = ""
    for c in CLUBS:
        from src.intelligence.agents import query as Q

        found = Q.find_club(f"o {c} ", clubs)
        for qi, q in enumerate(QUESTIONS):
            t1 = time.time()
            first = c == CLUBS[0] and qi == 0
            try:
                if first:                                # r34 (L4): perfil da 1ª pergunta (só nomes de função)
                    import cProfile
                    import io
                    import pstats

                    pr = cProfile.Profile()
                    pr.enable()
                res = Coordenador().run(q.format(c=c), prov)
                if first:
                    pr.disable()
                    buf = io.StringIO()
                    pstats.Stats(pr, stream=buf).sort_stats("cumulative").print_stats(35)
                    profile_txt = buf.getvalue()
            except Exception as exc:                    # noqa: BLE001
                summary.append(f"| {c} | erro {type(exc).__name__} | | | | | | | |")
                continue
            dt = time.time() - t1
            steps_ms = ", ".join(f"{s_['etapa']} {s_['ms'] / 1000:.1f}s" for s_ in res.get("etapas") or [])
            timing_rows.append(f"| {c}{' (zagueiros)' if qi else ''} | {dt:.1f} | {steps_ms} |")
            b = res.get("board")
            x = (b.facts.get("xray") if b is not None else None) or {}
            cnt = {k: sum(1 for g in x.get("grupos", []) if g["situacao"] == k) for k in "ABCD"}
            summary.append(f"| {c}{' (zagueiros)' if qi else ''} | {found or '—'} | {cnt['A']} | {cnt['B']} | "
                           f"{cnt['C']} | {cnt['D']} | {len(res.get('recomendados') or [])} | "
                           f"{len(b.vetos) if b is not None else 0} | {dt:.1f} |")
            detail.append(f"\n\n---\n## {c} — {q.format(c=c)}\n\n" + _strip(res.get("texto") or ""))
            if qi == 0 and x.get("grupos"):
                detail.append("\n\n**Raio-X completo:**\n" + "\n".join(
                    f"- {g['rotulo']}: {g['situacao_rotulo']} — titular {g.get('titular') or '—'}; ficam {g['ficam']}, "
                    f"prontos {g['prontos']}, jovens {g['jovens']}, saem {g['saem']}; " + "; ".join(g['porques'][:2])
                    for g in x["grupos"]))
    # rodada 31: "por que não o X?" para os nomes que o usuário citou + scout reverso
    from src.intelligence.agents.team import reverse_answer, why_not

    asks = {"Que lateral direito o Cruzeiro deveria contratar?": ["Vitinho do Botafogo", "Dodô", "Arana"],
            "Que zagueiro o Cruzeiro deveria contratar?": ["Mauro Coronel", "Tomás Palacios", "Joaquim"]}
    detail.append("\n\n---\n## Por que não? (nomes citados pelo usuário)\n")
    summary += ["", "| Pedido | Nome | Resposta (1ª linha) |", "|---|---|---|"]
    for q, names in asks.items():
        try:
            res = Coordenador().run(q, prov)
            last = {k: v for k, v in res.items() if k != "board"}
        except Exception as exc:                        # noqa: BLE001
            summary.append(f"| {q} | — | erro {type(exc).__name__} |")
            continue
        for n in names:
            try:
                t = why_not(f"e o {n}?", last, u) or "(sem resposta)"
            except Exception as exc:                    # noqa: BLE001
                t = f"erro {type(exc).__name__}"
            first = _strip(t.split("\n")[0]).replace("|", "/")
            summary.append(f"| {q.split(' o Cruzeiro')[0]} | {n} | {first[:160]} |")
            detail.append(f"\n**{q} → e o {n}?**\n\n" + _strip(t))
    detail.append("\n\n---\n## Scout reverso\n")
    for n in ["Kaiki", "Vitinho do Botafogo", "Gabriel Veneno", "Matheus Pereira"]:
        try:
            t1 = time.time()
            t = reverse_answer(f"onde o {n} encaixaria?", u)
            detail.append(f"\n**Onde o {n} encaixaria?** ({time.time() - t1:.1f} s)\n\n" + _strip(t))
            summary.append(f"| reverso | {n} | {_strip(t.splitlines()[0] if t else '—')[:120].replace('|', '/')} |")
        except Exception as exc:                        # noqa: BLE001
            summary.append(f"| reverso | {n} | erro {type(exc).__name__} |")
    summary += ["", "#### Tempo por pergunta e por etapa (r34)", "", "| Pedido | total s | etapas |", "|---|---|---|"]
    summary += timing_rows
    summary += ["", "#### Tempo das leituras de dados (r34)", "", "| Leitura | chamadas | total s | maior s |",
                "|---|---|---|---|"]
    summary += [f"| {k} | {v['n']} | {v['total']:.2f} | {v['max']:.2f} |" for k, v in sorted(
        timings.items(), key=lambda kv: -kv[1]["total"])]
    if profile_txt:
        summary += ["", "#### Perfil da 1ª pergunta (35 funções mais caras, tempo acumulado)", "", "```",
                    _profile_lines(profile_txt), "```"]
    text = "\n".join(summary)
    print(text)
    Path("raio_x.md").write_text("# Raio-X na base real\n\n" + text + "".join(detail), encoding="utf-8")
    sp = os.environ.get("GITHUB_STEP_SUMMARY")
    if sp:
        with open(sp, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
