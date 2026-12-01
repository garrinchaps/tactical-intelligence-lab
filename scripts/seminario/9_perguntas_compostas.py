"""Rodada 27u — bateria das 25 PERGUNTAS COMPOSTAS de treinador (storytelling, vários pedidos por mensagem).

Mostra, para cada pergunta: quantos pedidos foram achados, quantos responderam com número, a fidelidade (juiz) e o tempo;
no fim, quantas respostas são iguais entre si e quantos parágrafos aparecem em mais de uma resposta.

    python scripts/seminario/9_perguntas_compostas.py [match_id]
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def main():
    from src.data_hub.service import MatchDataService
    from src.intelligence.lab_ai import brain as B

    qs = json.loads((Path(__file__).parent / "perguntas_compostas.json").read_text(encoding="utf-8"))
    svc = MatchDataService()
    mid = int(sys.argv[1]) if len(sys.argv) > 1 else 12005103565
    b = svc.load(mid)
    meta = dict(b.meta)
    outs, rows = [], []
    for q in qs:
        t = time.time()
        r = B.respond(q["pergunta"], meta, b.events, b.boxscore, db=svc.db) or {}
        md = r.get("markdown", "")
        outs.append(md)
        rows.append({"titulo": q["titulo"], "intent": r.get("intent"), "pedidos": r.get("partes"),
                     "respondidos": r.get("respondidas"), "fidelidade": r.get("fidelidade"), "s": round(time.time() - t, 2)})
        print(f"{rows[-1]['fidelidade'] or 0:.2f} {rows[-1]['respondidos']}/{rows[-1]['pedidos']} "
              f"{rows[-1]['s']:.2f}s {q['titulo'][:70]}")
    c = Counter()
    for md in outs:
        for p in {x.strip() for x in re.split(r"\n\s*\n", md) if len(x.strip()) > 60 and not x.startswith("_Fonte")}:
            c[p] += 1
    resumo = {"perguntas": len(qs), "respondidas": sum(1 for o in outs if o),
              "respostas_iguais": len(outs) - len(set(outs)),
              "paragrafos_repetidos": sum(1 for v in c.values() if v > 1), "paragrafos": len(c),
              "fidelidade_media": round(sum(r["fidelidade"] or 0 for r in rows) / max(1, len(rows)), 3)}
    print(json.dumps(resumo, ensure_ascii=False, indent=1))
    Path("data/processed/seminario").mkdir(parents=True, exist_ok=True)
    Path("data/processed/seminario/perguntas_compostas.json").write_text(
        json.dumps({"resumo": resumo, "linhas": rows}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
