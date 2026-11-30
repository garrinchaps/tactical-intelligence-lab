import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.intelligence.lab_ai import intent_nn as NN, intent as NB
from src.intelligence.lab_ai.intent_data import REAL_TEST, generate
t = time.time(); r = NN.train_once({}); tn = time.time() - t
t = time.time(); b = NB.train(); tb = time.time() - t
out = {"dados_sinteticos": len(generate()), "prova_real_n": len(REAL_TEST),
       "nn": {k: r.get(k) for k in ("acerto_validacao", "acerto_real", "epocas_rodadas", "params", "n_treino", "n_validacao",
                                     "erros_real", "intencoes")}, "nn_seg": round(tn, 1),
       "nn_curva": r.get("curva") or r.get("historico"), "nn_matriz": r.get("matriz_confusao"),
       "nb": {k: b.get(k) for k in ("acerto_validacao", "acerto_real", "alpha", "exemplos", "erros_real")}, "nb_seg": round(tb, 1)}
print(json.dumps({k: v for k, v in out.items() if k not in ("nn_curva", "nn_matriz")}, ensure_ascii=False, default=str, indent=1)[:4000])
json.dump(out, open(str(ROOT / "data/processed/seminario/intent_result.json"), "w"), ensure_ascii=False, default=str)
print(sorted(r.keys()))

# modelo de linguagem neural × Kneser-Ney (pasta própria, não troca o modelo em uso)
from src.intelligence.lab_ai import neural_lm as N
d = ROOT / "data/processed/seminario/nlm"; d.mkdir(parents=True, exist_ok=True)
N.MODEL_DIR, N.WEIGHTS, N.META, N.HISTORY, N.STATUS = d, d / "c.npz", d / "c.json", d / "h.jsonl", d / "s.json"
meta = N.train({"epocas": 25, "paciencia": 4, "dropout": .25})
json.dump(meta, open(ROOT / "data/processed/seminario/lm_result.json", "w"), ensure_ascii=False)
print("linguagem: neural", meta["ppl_validacao"], "× Kneser-Ney", meta["ppl_kn_validacao"])
