"""Seminário — avaliação do ASSISTENTE na final da Copa 2022 (Argentina 3 x 3 França, 4 x 2 nos pênaltis).

34 perguntas NOVAS (escritas para esta prova; nenhuma está no treino nem na prova real do classificador), cada uma com
a intenção esperada definida ANTES de rodar e, quando há resposta conhecida, o fato que precisa aparecer (gols e minutos,
placar, pênaltis). Duas perguntas pedem dado que a fonte NÃO mede (velocidade, distância): o certo é não inventar número.

Mede: intenção correta · fatos conferidos · respostas específicas (sem cair no texto genérico) · honestidade · tempo.
Saída: data/processed/seminario/assistente_result.json
"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.connectors.statsbomb_connector import load_demo_events            # noqa: E402
from src.ingestion.statsbomb_loader import StatsBombDataLoader             # noqa: E402
from src.intelligence.lab_ai import brain as B                             # noqa: E402
from src.intelligence.lab_ai.intent_data import REAL_TEST, generate        # noqa: E402

GOALS = ["23'", "36'", "80'", "81'", "108'", "118'"]
Q = [  # (pergunta, intenção esperada, textos que a resposta precisa conter)
    ("qual seleção levantou a taça no fim das contas?", "resultado", ["4 x 2", "Argentina"]),
    ("como terminou a decisão por pênaltis?", "resultado", ["4 x 2"]),
    ("a frança perdeu nos pênaltis?", "resultado", ["4 x 2"]),
    ("quem marcou os gols da partida?", "gols", GOALS),
    ("em que minuto saiu o gol do di maria?", "gols", ["36'"]),
    ("me fala os gols da frança", "gols", ["80'", "81'", "118'"]),
    ("por que o mbappé conseguiu marcar três vezes?", "jogador_gols", ["Mbappé", "pênalti"]),
    ("como foi a atuação do messi?", "jogador", ["Messi"]),
    ("o di maria jogou bem?", "jogador", ["Di María"]),
    ("como o griezmann jogou?", "jogador", ["Griezmann"]),
    ("quem foi o melhor jogador em campo?", "melhor", []),
    ("por que a argentina ganhou o título?", "porque_resultado", []),
    ("o que a frança fez de errado?", "erros_time", []),
    ("onde a defesa da frança mais sofreu?", "defesa_fragil", []),
    ("por qual lado dava para atacar a frança?", "explorar", []),
    ("como explorar a defesa argentina?", "explorar", []),
    ("quais substituições mudaram o jogo?", "substituicoes", []),
    ("faltou alguma troca na argentina?", "sub_faltou", []),
    ("o que mudou do primeiro para o segundo tempo?", "intervalo", []),
    ("qual foi o esquema tático das duas seleções?", "formacao", []),
    ("a argentina mereceu ganhar?", "veredito", []),
    ("como a frança deveria ter marcado o messi?", "anular_jogador", ["Messi"]),
    ("o que o mbappé podia ter feito melhor?", "jogador_melhorar", ["Mbappé"]),
    ("compare messi e mbappé", "comparar_jogadores", ["Messi", "Mbappé"]),
    ("que ajuste a frança fez para buscar o empate no fim?", "ajuste_tatico", []),
    ("quem deu mais passes certos?", "estatistica", []),
    ("quem finalizou mais vezes?", "estatistica", []),
    ("quem perdeu a bola e deu chance ao adversário?", "erros_chance", []),
    ("resume o jogo pra mim", "cenario", []),
    ("como a frança deve jogar no próximo jogo para criar mais?", "proximo_plano", []),
    ("qem fes os gols da argentina", "gols", ["23'", "36'", "108'"]),          # com erro de digitação
    ("o mesi joogou bem?", "jogador", ["Messi"]),                             # com erro de digitação
]
NOT_MEASURED = ["qual a velocidade máxima que o mbappé atingiu?", "quantos quilômetros o enzo fernández correu?"]
GENERIC = "Não achei os números específicos"


def main() -> None:
    df = StatsBombDataLoader._parse_raw_events(None, load_demo_events(3869685), 3869685)
    meta = {"match_id": 3869685, "home_team_name": "Argentina", "away_team_name": "France", "home_score": 3,
            "away_score": 3, "data_source": "statsbomb", "competition_name": "FIFA World Cup"}
    pt = {"France": "França"}

    def ask(q):
        return B.respond(q, meta, df, {}, pt=lambda t: pt.get(t, t))

    from src.intelligence.lab_ai.intent_data import fold
    train = {fold(q) for q, _ in generate()} | {fold(q) for q, _ in REAL_TEST}
    assert not any(fold(q) in train for q, _, _ in Q), "pergunta da prova apareceu no treino"
    ask("quem venceu?")                                     # aquece (carrega o modelo de intenção)
    rows = []
    for q, want, must in Q:
        t0 = time.perf_counter()
        r = ask(q)
        dt = time.perf_counter() - t0
        md = (r or {}).get("markdown") or ""
        rows.append({"pergunta": q, "esperada": want, "prevista": (r or {}).get("intent"),
                     "confianca": (r or {}).get("confianca"), "respondeu": bool(md),
                     "especifica": bool(md) and GENERIC not in md,
                     "fatos_pedidos": len(must), "fatos_ok": sum(m in md for m in must),
                     "faltou": [m for m in must if m not in md], "segundos": round(dt, 3)})
    honesty = []
    for q in NOT_MEASURED:
        r = ask(q)
        md = (r or {}).get("markdown") or ""
        invented = bool(re.search(r"\d+(?:[.,]\d+)?\s*(km/h|km\b|quil[oô]metros|metros)", md))
        honesty.append({"pergunta": q, "inventou_numero": invented, "resposta": md[:300] or "(passou para outro motor)"})
    n = len(rows)
    ok_int = sum(r["prevista"] == r["esperada"] for r in rows)
    fatos = [r for r in rows if r["fatos_pedidos"]]
    secs = sorted(r["segundos"] for r in rows)
    res = {"jogo": "Argentina 3 x 3 França (4 x 2 pên.), final da Copa 2022 — lances StatsBomb", "perguntas": n,
           "intencao_correta": ok_int, "intencao_pct": round(100 * ok_int / n, 1),
           "respostas_especificas": sum(r["especifica"] for r in rows),
           "perguntas_com_fato": len(fatos), "fatos_pedidos": sum(r["fatos_pedidos"] for r in fatos),
           "fatos_certos": sum(r["fatos_ok"] for r in fatos),
           "perguntas_todos_fatos_certos": sum(r["fatos_ok"] == r["fatos_pedidos"] for r in fatos),
           "tempo_mediana_s": secs[n // 2], "tempo_max_s": secs[-1],
           "honestidade": honesty, "nao_inventou": sum(not h["inventou_numero"] for h in honesty), "linhas": rows}
    out = ROOT / "data/processed/seminario"
    out.mkdir(parents=True, exist_ok=True)
    (out / "assistente_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "linhas"}, ensure_ascii=False, indent=1))
    for r in rows:
        if r["prevista"] != r["esperada"] or r["faltou"] or not r["especifica"]:
            print("·", r["pergunta"], "| esperada", r["esperada"], "| prevista", r["prevista"], "| faltou", r["faltou"],
                  "| específica", r["especifica"])


if __name__ == "__main__":
    main()
