"""Rodada 27q — prova do Assistente em Croácia 1 x 1 Brasil (Copa 2022, quartas; Croácia 4 x 2 nos pênaltis).

Perguntas: as 330 do caderno de treinador do usuário (banco principal), com "Time X" = Croácia e "Time Y" = Brasil
(como no caderno), + fatos que a resposta precisa conter. Mede: quantas respostas saem (confiança ≥ 55% e texto
próprio), intenção, fatos, perguntas de dado não medido sem número inventado e o tempo.

Os lances vêm do StatsBomb Open Data (baixados se ainda não estiverem em data/demo; não vão para o repositório).
Saída: data/processed/seminario/croacia_brasil_result.json
"""
import gzip
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.ingestion.statsbomb_loader import StatsBombDataLoader            # noqa: E402
from src.intelligence.lab_ai import brain as B                            # noqa: E402
from src.intelligence.lab_ai.intent_bank import BANK, split               # noqa: E402

MID = 3869420
URL = f"https://raw.githubusercontent.com/statsbomb/open-data/master/data/events/{MID}.json"
FACTS = [  # (pergunta, textos obrigatórios)
    ("quem venceu nos pênaltis?", ["4 x 2", "Croácia"]),
    ("como terminou a disputa de pênaltis?", ["4 x 2"]),
    ("quem marcou os gols do jogo?", ["Neymar", "Petković", "106'", "117'"]),
    ("por que a croácia se classificou?", ["4 x 2", "1 x 1"]),
    ("qual goleiro foi melhor?", ["Livaković"]),
]
NOT_MEASURED = ["quantos quilômetros o modric correu?", "qual a velocidade máxima do vinicius?"]


def events():
    path = ROOT / "data" / "demo" / f"statsbomb_events_{MID}.json.gz"
    if not path.exists():
        with urllib.request.urlopen(URL, timeout=120) as r:
            raw = json.loads(r.read().decode("utf-8"))
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            json.dump(raw, fh)
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return StatsBombDataLoader._parse_raw_events(None, json.load(fh), MID)


def main() -> None:
    df = events()
    meta = {"match_id": MID, "home_team_name": "Croatia", "away_team_name": "Brazil", "home_score": 1, "away_score": 1,
            "data_source": "statsbomb", "competition_name": "FIFA World Cup"}
    pt = {"Croatia": "Croácia", "Brazil": "Brasil"}

    def ask(q):
        return B.respond(q, meta, df, {}, pt=lambda t: pt.get(t, t))

    ask("quem venceu?")
    coach = [q for q, _, k in BANK if k.startswith("B-")]
    rows, t_all = [], []
    for q in coach:
        # "Time X" (quem se prepara) = Croácia, "Time Y" (rival) = Brasil — como no caderno; um só marcador = o rival
        real_q = (q.replace("xtimex", "Croácia", 1) if q.count("xtimex") >= 2 else q).replace("xtimex", "Brasil")
        real_q = real_q.replace("xjogadorx", "Neymar")
        t0 = time.perf_counter()
        r = ask(real_q)
        dt = time.perf_counter() - t0
        t_all.append(dt)
        rows.append({"pergunta": real_q, "respondeu": bool(r), "intencao": r and r["intent"],
                     "confianca": r and r["confianca"], "segundos": round(dt, 3)})
    facts = []
    for q, must in FACTS:
        r = ask(q)
        md = (r or {}).get("markdown", "")
        facts.append({"pergunta": q, "ok": all(m in md for m in must), "faltou": [m for m in must if m not in md],
                      "intencao": r and r["intent"]})
    honest = []
    for q in NOT_MEASURED:
        r = ask(q)
        md = (r or {}).get("markdown", "")
        invented = bool(re.search(r"\d+[.,]?\d*\s*(km|quil|m/s|km/h)", md))
        honest.append({"pergunta": q, "sem_numero_inventado": not invented, "intencao": r and r["intent"]})
    t_all.sort()
    _, te = split()
    test_q = {q for q, _ in te}
    out = {"partida": "Croácia 1 x 1 Brasil (4 x 2 nos pênaltis), Copa 2022",
           "perguntas_treinador": len(rows), "respondidas": sum(r["respondeu"] for r in rows),
           "respondidas_pct": round(100 * sum(r["respondeu"] for r in rows) / max(len(rows), 1), 1),
           "fora_do_treino": sum(1 for q in coach if q in test_q),
           "fatos_ok": sum(f["ok"] for f in facts), "fatos": facts, "honestidade": honest,
           "tempo_mediano_s": round(t_all[len(t_all) // 2], 3) if t_all else None,
           "tempo_p90_s": round(t_all[int(len(t_all) * .9)], 3) if t_all else None,
           "por_intencao": {}, "linhas": rows}
    for r in rows:
        if r["intencao"]:
            out["por_intencao"][r["intencao"]] = out["por_intencao"].get(r["intencao"], 0) + 1
    dst = ROOT / "data" / "processed" / "seminario" / "croacia_brasil_result.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("linhas",)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
