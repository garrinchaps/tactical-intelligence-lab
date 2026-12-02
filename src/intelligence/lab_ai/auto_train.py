"""
Rodada 27v — PERGUNTAR → AVALIAR → TREINAR sozinho (uma rodada, para ver a IA evoluir).

    python -m src.intelligence.lab_ai.auto_train            # pergunta, avalia e treina
    python -m src.intelligence.lab_ai.auto_train --so-avaliar   # só pergunta e avalia (sem treinar)

1. Pergunta: as 25 perguntas compostas do banco (`scripts/seminario/perguntas_compostas.json`), as versões curtas de
   cada tema, as 48 perguntas da auditoria Inter × Bragantino e continuações de conversa ("como isso influenciou o Y?"),
   em jogos da base (os 4 jogos do banco quando existem + finais da Copa com lances).
2. Avalia SEM CHUTAR: 👍 só quando a resposta cobre o que foi perguntado (juiz de fidelidade ≥ 0,9), tem número do
   jogo e nenhum sinal de resposta genérica; 👎 só nos erros claros (fidelidade < 0,2, panorama genérico, "não
   encontrei" de palavras soltas, texto gigante). O que fica no meio NÃO recebe voto — melhor não treinar do que
   treinar errado. Cada voto vai para o mesmo lugar dos votos da tela (answers.jsonl + feedback), marcado "auto".
3. Treina (o mesmo "Treinar tudo" dos Bastidores, sem as etapas pesadas): entendimento da pergunta, redação (as duas
   IAs que escrevem — agora também com as respostas-modelo do banco em `corpus_referencia.txt`) e o seletor de fatos.
   Cada modelo só é promovido se errar menos na prova; senão a versão anterior continua.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[3]
REPORT = Path("data/learning/auto_train_report.json")
BAD = re.compile(r"Não achei nos dados um alvo exato|panorama do jogo|não encontrei \*\*[a-z ]{25,}\*\*", re.I)
GAMES = [("internacional", "bragantino", "2026-11-29"), ("paris", "aston villa", "2026-08-12"),
         ("paris", "bayern", "2026-04-28"), ("inter", "barcelona", "2025-05-06")]
FOLLOWUPS = [("quem mais deu desarmes?", "como isso influenciou no jogo do {p}?"),
             ("quem mais teve perdas de bola?", "isso atrapalhou o time do {p}?")]


def _battery_questions() -> List[str]:
    p = ROOT / "scripts/seminario/8_bateria_box.py"
    spec = importlib.util.spec_from_file_location("bateria8", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                       # só define listas e funções; main() não roda
    return list(mod.QUESTIONS)


def questions() -> List[str]:
    comp = json.loads((ROOT / "scripts/seminario/perguntas_compostas.json").read_text(encoding="utf-8"))
    out = [c["pergunta"] for c in comp]
    out += [re.sub(r"^\d+\.\s*[^:]+:\s*", "", c["titulo"]).strip() for c in comp]       # a versão curta de cada tema
    return out


def find_games(db) -> List[int]:
    ids: List[int] = []
    with db.connect() as c:
        for a, b, day in GAMES:
            rows = c.execute("SELECT match_id, home_team_name, away_team_name, data_level FROM matches WHERE "
                             "match_date BETWEEN date(?, '-1 day') AND date(?, '+1 day')", (day, day)).fetchall()
            hit = [r for r in rows if a in f"{r[1]} {r[2]}".lower() and b in f"{r[1]} {r[2]}".lower()]
            hit.sort(key=lambda r: 0 if str(r[3]).upper() == "EVENTS" else 1)
            if hit:
                ids.append(int(hit[0][0]))
    for mid in (3869685, 3869552):                    # finais/quartas da Copa 2022 com lances (StatsBomb)
        if mid not in ids:
            ids.append(mid)
    return ids


def judge(question: str, r: Dict[str, Any] | None):
    """(voto, motivos) — voto None = incerto (não entra no treino)."""
    if not r or not r.get("markdown"):
        return None, []
    from src.intelligence.lab_ai import answer_judge as J
    from src.intelligence.lab_ai.clean import clean

    md = clean(r["markdown"], question)
    fid = float(r.get("fidelidade") or J.score(question, md))
    if BAD.search(md):
        return False, ["Não respondeu o que perguntei"]
    if len(md) > 6500:
        return False, ["Texto confuso ou longo demais"]
    if fid < .2 and r.get("intent") != "composta":       # só o erro evidente vira 👎 (o juiz também erra)
        return False, ["Não respondeu o que perguntei"]
    it = str(r.get("intent") or "")
    sure = it.startswith(("cenario:", "tema:", "composta", "estatistica", "continuacao")) or \
        float(r.get("confianca") or 0) >= .6               # leitura escolhida por regra clara ou classificador seguro
    if fid >= .9 and sure and 60 <= len(md) and (re.search(r"\d", md) or r.get("intent") == "composta"):
        return True, []
    return None, []


def run(train: bool = True) -> Dict[str, Any]:
    from src.data_hub.service import MatchDataService
    from src.intelligence import learning_hub as LH
    from src.intelligence.lab_ai import brain as B
    from src.intelligence.lab_ai.clean import clean

    svc = MatchDataService()
    qs = questions()
    try:
        qs += _battery_questions()
    except Exception:
        pass
    stats = {"jogos": [], "perguntas": 0, "respondidas": 0, "bons": 0, "ruins": 0, "sem_voto": 0, "falhas": []}
    t0 = time.time()
    for mid in find_games(svc.db):
        try:
            b = svc.load(mid)
        except Exception as exc:                       # noqa: BLE001
            stats["falhas"].append(f"jogo {mid}: {exc}")
            continue
        meta = dict(b.meta or {})
        A, Bn = meta.get("home_team_name") or "", meta.get("away_team_name") or ""
        if not A or not Bn:
            continue
        label = f"{A} {meta.get('home_score')}–{meta.get('away_score')} {Bn} · {meta.get('match_date')}"
        stats["jogos"].append(label)
        g = B._game_memo(meta, b.events, b.boxscore, svc.db, lambda x: x)
        names = [n for n in B.all_names(g)][:4]
        fill = {"A": A, "B": Bn, "pa": names[0] if names else "", "pb": names[1] if len(names) > 1 else ""}
        chat: List[tuple] = [(q.format(**fill) if "{" in q else q, None) for q in qs]
        for q1, q2 in FOLLOWUPS:                       # conversas de duas perguntas (memória)
            chat.append((q1, "inicio"))
            chat.append((q2.format(p=names[-1] if names else ""), "continua"))
        mem: Dict[str, Any] = {}
        for q, kind in chat:
            stats["perguntas"] += 1
            try:
                r = B.respond(q, meta, b.events, b.boxscore, db=svc.db, memory=mem if kind == "continua" else None)
            except Exception as exc:                   # noqa: BLE001
                stats["falhas"].append(f"{q[:60]}: {exc}")
                continue
            if kind == "inicio" and r:
                mem = {"intent": r["intent"], "team": r["team"], "foco_jogador": r.get("foco_jogador"),
                       "estat": r.get("estat")}
            if not r:
                continue
            stats["respondidas"] += 1
            vote, reasons = judge(q, r)
            if vote is None:
                stats["sem_voto"] += 1
                continue
            iid = "auto_" + uuid.uuid4().hex[:16]
            LH.record_answer(iid, q, clean(r["markdown"], q), label, "auto_treino", r.get("intent"))
            LH.record_feedback(iid, 1 if vote else 0, note="avaliação automática (juiz de fidelidade)")
            LH.record_reasons(iid, vote, reasons, "", "auto", r.get("intent"), q)
            stats["bons" if vote else "ruins"] += 1
    stats["segundos_perguntas"] = round(time.time() - t0, 1)
    if train:
        from src.data_hub.db import DataHubDB
        from src.intelligence import lab_brain as LB

        stats["treino"] = LB.train_all(DataHubDB(), progress=lambda m: print("  treinando:", m), heavy=False)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return stats


def main() -> None:
    import warnings

    warnings.filterwarnings("ignore")
    s = run(train="--so-avaliar" not in sys.argv)
    print(f"\nJogos: {len(s['jogos'])} — " + "; ".join(s["jogos"]))
    print(f"Perguntas: {s['perguntas']} · respondidas {s['respondidas']} · 👍 {s['bons']} · 👎 {s['ruins']} · "
          f"sem voto (incertas) {s['sem_voto']} · {s['segundos_perguntas']} s")
    for e in s.get("treino") or []:
        print(f"  {'✔' if e['ok'] else '✘'} {e['módulo']}: {e['resultado']} ({e['segundos']} s)")
    print(f"Relatório: {REPORT}")


if __name__ == "__main__":
    main()
