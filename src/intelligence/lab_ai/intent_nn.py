"""
Rodada 27o — REDE NEURAL de entendimento de perguntas, feita do zero em NumPy (sem bibliotecas de IA).

É a parte "como o professor ensinou": você escolhe a arquitetura e os hiperparâmetros, treina, olha as curvas de
treino × validação, compara com a prova real e decide o próximo experimento. Tudo é controlável:

* Entrada: pergunta → pistas (palavras, pares de palavras, pedaços de 4 letras) → vetor por *hashing* (dimensão D),
  log(1 + contagem), normalizado.
* Rede: camadas ocultas configuráveis (neurônios por camada), ativação ReLU / tanh / sigmoide, dropout,
  inicialização He/Xavier, saída softmax (uma probabilidade por intenção).
* Treino: entropia cruzada (+ suavização de rótulos), regularização L2, otimizador SGD / Momentum / Adam, taxa de
  aprendizado com decaimento, tamanho do lote, épocas, parada antecipada (paciência), pesos por classe (intenções com
  poucos exemplos pesam mais), semente.
* Avaliação: acerto e perda de treino × validação por época, prova REAL (perguntas do usuário nunca vistas), matriz
  de confusão, acerto por intenção.
* `suggest_next`: lê os últimos experimentos e sugere o próximo (subajuste, sobreajuste, instabilidade, parada cedo…).
* `genetic_search`: algoritmo genético nos hiperparâmetros (população, gerações, torneio, cruzamento, MUTAÇÃO,
  elitismo) — a mesma ideia do AG de escalação, agora procurando a melhor rede.
"""

from __future__ import annotations

import json
import math
import random
import time
import zlib
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

DIR = Path("data/learning/intent_nn")
HIST = DIR / "experimentos.jsonl"
CHAMP = DIR / "campea.npz"
CHAMP_META = DIR / "campea.json"
STATUS = DIR / "status.json"

DEFAULTS: Dict[str, Any] = {
    "camadas": [64], "ativacao": "relu", "dropout": 0.1, "taxa": 0.01, "decaimento": 0.0, "otimizador": "adam",
    "lote": 64, "epocas": 40, "paciencia": 6, "l2": 1e-4, "suavizacao": 0.05, "dim": 2048, "validacao": 0.2,
    "pesos_classe": True, "inicializacao": "he", "semente": 7, "pistas": "palavras+pares+letras",
}

HELP: Dict[str, str] = {
    "camadas": "Neurônios de cada camada oculta, separados por vírgula. '64' = 1 camada de 64; '128, 64' = 2 camadas. "
               "Vazio = sem camada oculta (vira regressão logística multinomial). Mais neurônios = mais capacidade de "
               "aprender, mas também mais risco de decorar.",
    "ativacao": "Função de cada neurônio oculto. ReLU (max(0,x)) treina rápido e é o padrão; tanh e sigmoide saturam "
                "(o gradiente some quando o valor fica grande) e costumam aprender mais devagar.",
    "dropout": "Fração dos neurônios desligada a cada lote no treino (0 = nenhum). Força a rede a não depender de um "
               "neurônio só — combate o SOBREAJUSTE (treino ótimo, validação pior).",
    "taxa": "Taxa de aprendizado (η): o tamanho do passo na descida do gradiente. Alta demais = a perda pula e não "
            "converge; baixa demais = aprende devagar. Com Adam, 0,001–0,02 costuma ir bem.",
    "decaimento": "Quanto a taxa diminui a cada época (0 = fixa). η_época = η / (1 + decaimento × época). Ajuda a "
                  "'assentar' no fim do treino.",
    "otimizador": "SGD = passo simples; Momentum = carrega a 'inércia' dos passos anteriores; Adam = ajusta o passo de "
                  "cada peso pela média e variância dos gradientes (o mais robusto).",
    "lote": "Quantas perguntas a rede vê antes de atualizar os pesos. Lote pequeno = mais atualizações e mais ruído "
            "(às vezes generaliza melhor); lote grande = passos mais estáveis.",
    "epocas": "Quantas vezes a rede passa por TODOS os exemplos de treino (máximo — a parada antecipada pode parar antes).",
    "paciencia": "Parada antecipada: se a perda de validação não melhora por N épocas seguidas, o treino para e volta "
                 "para os pesos da melhor época.",
    "l2": "Regularização L2 (λ): penaliza pesos grandes (λ·Σw²). Mais λ = rede mais 'simples' (menos sobreajuste); "
          "demais = subajuste.",
    "suavizacao": "Suavização de rótulos: em vez de 100% na intenção certa, ensina 95% nela e o resto espalhado. Deixa "
                  "a confiança mais honesta (menos 100% falso).",
    "dim": "Tamanho do vetor de entrada (hashing das pistas). Maior = menos colisão entre pistas diferentes, mais memória.",
    "validacao": "Fração dos exemplos separada para a validação (a rede não treina nela; serve para parada antecipada).",
    "pesos_classe": "Intenções com poucos exemplos pesam mais na perda (senão a rede ignora as raras).",
    "inicializacao": "Pesos iniciais: He (√(2/n), para ReLU) ou Xavier (√(1/n), para tanh/sigmoide).",
    "semente": "Semente do sorteio (pesos iniciais, separação, lotes). Mesma semente = mesmo resultado.",
    "pistas": "Que pistas a rede lê: só palavras, palavras+pares, ou palavras+pares+pedaços de 4 letras (tolera erro de "
              "digitação).",
}


# ------------------------------------------------------------------------------------------------- entrada
def _feats(text: str, kind: str) -> List[str]:
    from src.intelligence.lab_ai.intent_data import fold

    w = fold(text).split()
    out = [f"w:{x}" for x in w]
    if "pares" in kind:
        out += [f"b:{a}_{b}" for a, b in zip(w, w[1:])]
    if "letras" in kind:
        for x in w:
            if len(x) >= 4 and not (x.startswith("x") and x.endswith("x")):
                p = f"<{x}>"
                out += [f"c:{p[i:i + 4]}" for i in range(len(p) - 3)]
    return out


def vectorize(texts: Sequence[str], dim: int, kind: str) -> np.ndarray:
    X = np.zeros((len(texts), dim), dtype=np.float32)
    for i, t in enumerate(texts):
        for f in _feats(t, kind):
            X[i, zlib.crc32(f.encode()) % dim] += 1.0
    np.log1p(X, out=X)
    n = np.linalg.norm(X, axis=1, keepdims=True)
    X /= np.maximum(n, 1e-9)
    return X


# ------------------------------------------------------------------------------------------------- rede
def _act(z, kind):
    if kind == "tanh":
        return np.tanh(z)
    if kind == "sigmoide":
        return 1 / (1 + np.exp(-np.clip(z, -30, 30)))
    return np.maximum(z, 0)


def _dact(a, z, kind):
    if kind == "tanh":
        return 1 - a * a
    if kind == "sigmoide":
        return a * (1 - a)
    return (z > 0).astype(np.float32)


def _softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


class MLP:
    def __init__(self, sizes: List[int], act: str = "relu", init: str = "he", seed: int = 7):
        rng = np.random.default_rng(seed)
        self.act = act
        self.W, self.b = [], []
        for a, b in zip(sizes, sizes[1:]):
            sc = math.sqrt((2.0 if init == "he" else 1.0) / a)
            self.W.append((rng.standard_normal((a, b)) * sc).astype(np.float32))
            self.b.append(np.zeros(b, dtype=np.float32))

    def forward(self, X, drop: float = 0.0, rng=None):
        A, Z, M, H = [X], [], [], []
        for k, (W, b) in enumerate(zip(self.W, self.b)):
            z = A[-1] @ W + b
            Z.append(z)
            if k < len(self.W) - 1:
                a = _act(z, self.act)
                H.append(a)
                if drop > 0 and rng is not None:
                    m = (rng.random(a.shape) >= drop).astype(np.float32) / (1 - drop)
                    a = a * m
                else:
                    m = None
                M.append(m)
                A.append(a)
            else:
                A.append(_softmax(z))
        self._H = H
        return A, Z, M

    def predict_proba(self, X):
        return self.forward(X)[0][-1]


def _loss(P, Y, w=None):
    ll = -np.log(np.clip((P * Y).sum(axis=1), 1e-9, 1))
    return float((ll * w).sum() / w.sum()) if w is not None else float(ll.mean())


def train_once(params: Dict[str, Any], data: Optional[List[Tuple[str, str]]] = None,
               progress: Optional[Callable[[Dict[str, Any]], None]] = None, save: bool = True,
               real_test: Optional[List[Tuple[str, str]]] = None) -> Dict[str, Any]:
    """Treina UMA rede com os parâmetros dados. Devolve curvas, métricas e (se save) grava como experimento."""
    from src.intelligence.lab_ai import intent as I
    from src.intelligence.lab_ai.intent_data import REAL_TEST

    p = {**DEFAULTS, **(params or {})}
    data = data if data is not None else I.dataset()
    real_test = REAL_TEST if real_test is None else real_test
    labels = sorted({y for _, y in data})
    li = {y: i for i, y in enumerate(labels)}
    rng = random.Random(int(p["semente"]))
    by: Dict[str, List[int]] = {}
    for i, (_, y) in enumerate(data):
        by.setdefault(y, []).append(i)
    tr, va = [], []
    for y, idx in by.items():
        idx = idx[:]
        rng.shuffle(idx)
        k = max(1, int(round(len(idx) * float(p["validacao"])))) if len(idx) >= 4 else 0
        va += idx[:k]
        tr += idx[k:]
    dim, kind = int(p["dim"]), str(p["pistas"])
    X = vectorize([q for q, _ in data], dim, kind)
    Y = np.zeros((len(data), len(labels)), dtype=np.float32)
    for i, (_, y) in enumerate(data):
        Y[i, li[y]] = 1
    Xtr, Ytr, Xva, Yva = X[tr], Y[tr], X[va], Y[va]
    eps = float(p["suavizacao"])
    Ytr_s = Ytr * (1 - eps) + eps / len(labels)
    cw = np.ones(len(labels), dtype=np.float32)
    if p["pesos_classe"]:
        cnt = Ytr.sum(axis=0)
        cw = (cnt.sum() / (len(labels) * np.maximum(cnt, 1))).astype(np.float32)
    wtr = (Ytr * cw).sum(axis=1)
    hidden = [int(h) for h in p["camadas"] if int(h) > 0]
    net = MLP([dim] + hidden + [len(labels)], str(p["ativacao"]), str(p["inicializacao"]), int(p["semente"]))
    nrng = np.random.default_rng(int(p["semente"]))
    opt = str(p["otimizador"])
    mW = [np.zeros_like(W) for W in net.W]; vW = [np.zeros_like(W) for W in net.W]
    mb = [np.zeros_like(b) for b in net.b]; vb = [np.zeros_like(b) for b in net.b]
    b1, b2, t = .9, .999, 0
    lam, drop = float(p["l2"]), float(p["dropout"])
    curve, best, best_state, bad = [], (1e9, -1), None, 0
    t0 = time.time()
    for ep in range(int(p["epocas"])):
        lr = float(p["taxa"]) / (1 + float(p["decaimento"]) * ep)
        order = nrng.permutation(len(tr))
        bs = max(4, int(p["lote"]))
        for s in range(0, len(order), bs):
            j = order[s:s + bs]
            A, Z, M = net.forward(Xtr[j], drop, nrng)
            w = wtr[j][:, None]
            delta = (A[-1] - Ytr_s[j]) * w / w.sum()
            for k in range(len(net.W) - 1, -1, -1):
                gW = A[k].T @ delta + lam * net.W[k]
                gb = delta.sum(axis=0)
                if k > 0:
                    delta = (delta @ net.W[k].T) * _dact(net._H[k - 1], Z[k - 1], net.act)
                    if M[k - 1] is not None:
                        delta = delta * M[k - 1]
                if opt == "adam":
                    t += 1 if k == len(net.W) - 1 else 0
                    tt = max(t, 1)
                    mW[k] = b1 * mW[k] + (1 - b1) * gW; vW[k] = b2 * vW[k] + (1 - b2) * gW * gW
                    mb[k] = b1 * mb[k] + (1 - b1) * gb; vb[k] = b2 * vb[k] + (1 - b2) * gb * gb
                    net.W[k] -= lr * (mW[k] / (1 - b1 ** tt)) / (np.sqrt(vW[k] / (1 - b2 ** tt)) + 1e-8)
                    net.b[k] -= lr * (mb[k] / (1 - b1 ** tt)) / (np.sqrt(vb[k] / (1 - b2 ** tt)) + 1e-8)
                elif opt == "momentum":
                    mW[k] = .9 * mW[k] - lr * gW; mb[k] = .9 * mb[k] - lr * gb
                    net.W[k] += mW[k]; net.b[k] += mb[k]
                else:
                    net.W[k] -= lr * gW; net.b[k] -= lr * gb
        Ptr, Pva = net.predict_proba(Xtr), net.predict_proba(Xva)
        row = {"epoca": ep + 1, "perda_treino": round(_loss(Ptr, Ytr, wtr), 4),
               "perda_validacao": round(_loss(Pva, Yva), 4) if len(va) else None,
               "acerto_treino": round(float((Ptr.argmax(1) == Ytr.argmax(1)).mean()), 4),
               "acerto_validacao": round(float((Pva.argmax(1) == Yva.argmax(1)).mean()), 4) if len(va) else None,
               "taxa": round(lr, 6)}
        curve.append(row)
        if progress:
            progress({"epoca": ep + 1, "de": int(p["epocas"]), **row})
        vl = row["perda_validacao"] if row["perda_validacao"] is not None else row["perda_treino"]
        if not np.isfinite(vl):
            break
        if vl < best[0] - 1e-4:
            best, bad = (vl, ep), 0
            best_state = ([W.copy() for W in net.W], [b.copy() for b in net.b])
        else:
            bad += 1
            if bad >= int(p["paciencia"]):
                break
    if best_state:
        net.W, net.b = best_state
    model = {"net": net, "labels": labels, "dim": dim, "kind": kind}
    rt = evaluate_real(model, real_test)
    bt = evaluate_bank(model)                     # rodada 27q: prova do banco de perguntas do usuário (fora do treino)
    Pva = net.predict_proba(Xva) if len(va) else np.zeros((0, len(labels)))
    conf: Dict[str, Dict[str, int]] = {}
    for yt, yp in zip(Yva.argmax(1), Pva.argmax(1)):
        conf.setdefault(labels[yt], {}).setdefault(labels[yp], 0)
        conf[labels[yt]][labels[yp]] += 1
    res = {"quando": time.strftime("%Y-%m-%d %H:%M:%S"), "params": {**p, "camadas": hidden},
           "curva": curve, "melhor_epoca": best[1] + 1, "epocas_rodadas": len(curve),
           "acerto_treino": curve[best[1]]["acerto_treino"] if curve and best[1] >= 0 else None,
           "acerto_validacao": curve[best[1]]["acerto_validacao"] if curve and best[1] >= 0 else None,
           "perda_validacao": curve[best[1]]["perda_validacao"] if curve and best[1] >= 0 else None,
           "acerto_real": rt["acerto"], "erros_real": rt["erros"], "por_intencao_real": rt["por_intencao"],
           "acerto_banco": bt["acerto"], "acerto_banco_top2": bt.get("acerto_top2"), "erros_banco": bt["erros"][:40], "n_banco": bt["n"],
           "confusao": conf, "exemplos": len(data), "segundos": round(time.time() - t0, 1),
           "parametros_rede": int(sum(W.size + b.size for W, b in zip(net.W, net.b)))}
    res["diagnostico"] = diagnose(res)
    if save:
        DIR.mkdir(parents=True, exist_ok=True)
        hist = history()
        res["id"] = len(hist) + 1
        champ = champion_meta()
        # rodada 27w: a escolha usa SÓ validação (sintética + banco). A prova real fica intocada (só relatório).
        better = champ is None or selection_score(res) > selection_score(champ) + 1e-9
        res["promovida"] = bool(better)
        if better:
            _save_model(model, res)
        light = {k: v for k, v in res.items() if k not in ("confusao",)}
        with HIST.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(light, ensure_ascii=False) + "\n")
    res["_model"] = model
    return res


def selection_score(r: Optional[Dict[str, Any]]) -> float:
    """Rodada 27w — nota usada para ESCOLHER modelos (promoção, AG, sugestão, rede × Naive Bayes).

    Metade validação sintética, metade validação do banco (perguntas do usuário com rótulo aproximado; acerto entre as
    2 primeiras leituras, porque o cérebro testa as leituras vizinhas). A prova real NUNCA entra aqui — ela é o teste
    final intocado e só aparece no relatório."""
    if not r:
        return 0.0
    va = r.get("acerto_validacao") or 0
    bk = r.get("acerto_banco_top2")
    if bk is None:
        bk = r.get("acerto_banco")
    return round(.5 * va + .5 * (bk if bk is not None else va), 4)


def evaluate_bank(model) -> Dict[str, Any]:
    """Rodada 27q — acerto na prova do banco (1/4 das perguntas do usuário, por intenção, nunca usadas no treino)."""
    try:
        from src.intelligence.lab_ai.intent_bank import split

        te = split()[1]
    except Exception:                                       # noqa: BLE001
        return {"acerto": None, "erros": [], "n": 0}
    if not te:
        return {"acerto": None, "erros": [], "n": 0}
    P = model["net"].predict_proba(vectorize([q for q, _ in te], model["dim"], model["kind"]))
    pred = [model["labels"][i] for i in P.argmax(1)]
    top2 = [{model["labels"][i] for i in row.argsort()[-2:]} for row in P]
    ok = [p_ == y for p_, (_, y) in zip(pred, te)]
    ok2 = [y in t for t, (_, y) in zip(top2, te)]
    return {"acerto": round(sum(ok) / len(ok), 4), "acerto_top2": round(sum(ok2) / len(ok2), 4), "n": len(te),
            "erros": [{"pergunta": q, "certo": y, "previsto": p_} for (q, y), p_, o in zip(te, pred, ok) if not o]}


def evaluate_real(model, real_test) -> Dict[str, Any]:
    from src.intelligence.lab_ai.intent_data import mask

    if not real_test:
        return {"acerto": None, "erros": [], "por_intencao": {}}
    names = _REAL_NAMES
    qs = [mask(q, names["teams"], names["players"], names["coaches"]) for q, _ in real_test]
    P = model["net"].predict_proba(vectorize(qs, model["dim"], model["kind"]))
    pred = [model["labels"][i] for i in P.argmax(1)]
    ok = [p == y for p, (_, y) in zip(pred, real_test)]
    per: Dict[str, List[int]] = {}
    for (q, y), o in zip(real_test, ok):
        per.setdefault(y, []).append(int(o))
    return {"acerto": round(sum(ok) / len(ok), 4),
            "erros": [{"pergunta": q, "certo": y, "previsto": p} for (q, y), p, o in zip(real_test, pred, ok) if not o],
            "por_intencao": {k: round(sum(v) / len(v), 3) for k, v in per.items()}}


# nomes que aparecem nas perguntas reais da prova (o Assistente usa os nomes do JOGO aberto)
_REAL_NAMES = {"teams": ["Palmeiras", "Estudiantes", "Argentina", "France", "França", "Cruzeiro", "Flamengo", "Botafogo",
                         "Grêmio"],
               "players": ["Aranda", "Adrien Rabiot", "Lionel Messi", "Kylian Mbappé", "Vinicius Junior", "Vini Jr",
                           "Rodri"],
               "coaches": ["Abel Ferreira"]}


def _save_model(model, meta) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    arr = {f"W{i}": W for i, W in enumerate(model["net"].W)}
    arr.update({f"b{i}": b for i, b in enumerate(model["net"].b)})
    tmp = CHAMP.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **arr)
    _replace(tmp, CHAMP)
    m = {k: v for k, v in meta.items() if k not in ("_model", "curva", "confusao")}
    m.update(labels=model["labels"], dim=model["dim"], kind=model["kind"], act=model["net"].act,
             n_layers=len(model["net"].W), assinatura_dados=data_signature())
    _write_json(CHAMP_META, m)
    _MEMO.clear()


_MEMO: Dict[str, Any] = {}


def champion_meta() -> Optional[Dict[str, Any]]:
    """Meta da rede campeã — None quando ela foi treinada com OUTRA lista de intenções (rodada 27q: as intenções novas
    do banco de perguntas exigem treinar de novo; até lá vale o Naive Bayes, que se refaz sozinho)."""
    try:
        meta = json.loads(CHAMP_META.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        from src.intelligence.lab_ai.intent import INTENTS

        if set(meta.get("labels") or []) != set(INTENTS):
            return None
        # rodada 27r: gramática/banco mudaram (perguntas novas) → a campeã antiga não conhece as frases novas
        if meta.get("assinatura_dados") not in (None, data_signature()) or meta.get("assinatura_dados") is None:
            return None
    except Exception:                                       # noqa: BLE001
        pass
    return meta


_SIG: Dict[str, Any] = {}


def data_signature() -> str:
    """Assinatura dos dados de treino escritos por nós (gramática + exemplos + banco), sem os ensinados pelo usuário."""
    if "s" not in _SIG:
        import hashlib

        from src.intelligence.lab_ai import intent as I
        from src.intelligence.lab_ai.intent_bank import split
        from src.intelligence.lab_ai.intent_data import generate

        rows = generate() + list(I.SEED) + split()[0]
        _SIG["s"] = hashlib.md5("\n".join(f"{q}\t{y}" for q, y in rows).encode("utf-8")).hexdigest()[:12]
    return _SIG["s"]


def champion():
    meta = champion_meta()
    if not meta or not CHAMP.exists():
        return None
    mt = CHAMP.stat().st_mtime
    if _MEMO.get("mt") == mt:
        return _MEMO["m"]
    z = np.load(CHAMP)
    net = MLP([1, 1], meta.get("act", "relu"))
    n = int(meta.get("n_layers", 1))
    net.W = [z[f"W{i}"] for i in range(n)]
    net.b = [z[f"b{i}"] for i in range(n)]
    m = {"net": net, "labels": meta["labels"], "dim": int(meta["dim"]), "kind": meta["kind"], "meta": meta}
    _MEMO.update(mt=mt, m=m)
    return m


def predict(masked_question: str) -> Optional[Tuple[str, float, Dict[str, float]]]:
    m = champion()
    if m is None:
        return None
    p = m["net"].predict_proba(vectorize([masked_question], m["dim"], m["kind"]))[0]
    probs = {y: float(v) for y, v in zip(m["labels"], p)}
    best = max(probs, key=probs.get)
    return best, probs[best], probs


def history(last: int = 200) -> List[Dict[str, Any]]:
    try:
        return [json.loads(x) for x in HIST.read_text(encoding="utf-8").splitlines()[-last:] if x.strip()]
    except OSError:
        return []


# ------------------------------------------------------------------------------------------------- diagnóstico
def diagnose(r: Dict[str, Any]) -> List[str]:
    """Leitura da curva em linguagem simples (o que deu errado / o que melhorar)."""
    out = []
    c = r.get("curva") or []
    if not c:
        return ["o treino não rodou nenhuma época"]
    atr, ava, real = r.get("acerto_treino") or 0, r.get("acerto_validacao") or 0, r.get("acerto_real") or 0
    pt = [x["perda_treino"] for x in c]
    if not all(np.isfinite(pt)) or (len(pt) > 3 and pt[-1] > pt[0] * 1.5):
        out.append("INSTÁVEL: a perda de treino subiu ou explodiu — a taxa de aprendizado está alta demais")
    if atr < .85:
        out.append(f"SUBAJUSTE: acerto no treino só {atr:.0%} — a rede não tem capacidade ou tempo suficiente")
    if atr - ava > .08:
        out.append(f"SOBREAJUSTE: treino {atr:.0%} × validação {ava:.0%} — a rede está decorando os exemplos")
    if ava - real > .15:
        out.append(f"DISTÂNCIA DA REALIDADE: validação {ava:.0%} × prova real {real:.0%} — os exemplos gerados são "
                   f"mais fáceis que as perguntas reais; ensine perguntas reais que ela errou")
    if r.get("epocas_rodadas", 0) >= r.get("params", {}).get("epocas", 0) and r.get("melhor_epoca", 0) >= \
            r.get("epocas_rodadas", 0) - 1:
        out.append("AINDA MELHORANDO no fim: a validação melhorava na última época — mais épocas devem ajudar")
    if r.get("melhor_epoca", 99) <= 2:
        out.append("PAROU MUITO CEDO: a melhor época foi a 1ª/2ª — taxa alta ou paciência curta")
    if not out:
        out.append("SAUDÁVEL: treino e validação próximos e altos; ganhos agora vêm de mais perguntas reais ensinadas")
    return out


def suggest_next(hist: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Sugere os parâmetros do PRÓXIMO experimento a partir dos últimos (com o porquê de cada mudança)."""
    hist = hist if hist is not None else history()
    if not hist:
        return {"params": dict(DEFAULTS), "porques": ["primeiro experimento: configuração padrão (1 camada de 64, ReLU, "
                                                      "Adam, η 0,01, dropout 0,1) — boa base para comparar"]}
    best = max(hist, key=lambda r: (selection_score(r), r.get("acerto_validacao") or 0))
    last = hist[-1]
    base = {**DEFAULTS, **best.get("params", {})}
    p, why = dict(base), [f"parte do MELHOR experimento até agora (nº {best.get('id')}: prova real "
                          f"{(best.get('acerto_real') or 0):.0%} só como relatório; escolhido pela validação {(best.get('acerto_validacao') or 0):.0%}"
                          f" e banco {(best.get('acerto_banco_top2') or best.get('acerto_banco') or 0):.0%})"]
    d = " ".join(last.get("diagnostico") or [])
    if "INSTÁVEL" in d or "PAROU MUITO CEDO" in d:
        p["taxa"] = round(base["taxa"] / 3, 5)
        why.append(f"taxa {base['taxa']} → {p['taxa']}: o último treino ficou instável/parou cedo — passo menor")
    if "SUBAJUSTE" in d:
        layers = list(base["camadas"]) or [32]
        p["camadas"] = [min(512, int(layers[0] * 2))] + layers[1:]
        p["epocas"] = min(200, int(base["epocas"] * 1.5))
        p["dropout"] = max(0.0, round(base["dropout"] - .05, 2))
        why.append(f"camadas {base['camadas']} → {p['camadas']}, épocas → {p['epocas']}, dropout → {p['dropout']}: "
                   f"subajuste — mais capacidade e mais tempo, menos freio")
    if "SOBREAJUSTE" in d:
        p["dropout"] = min(.6, round(base["dropout"] + .1, 2))
        p["l2"] = round(max(base["l2"], 1e-5) * 3, 6)
        why.append(f"dropout → {p['dropout']}, L2 → {p['l2']}: sobreajuste — mais regularização")
    if "AINDA MELHORANDO" in d:
        p["epocas"] = min(300, int(base["epocas"] * 1.5))
        p["paciencia"] = int(base["paciencia"]) + 2
        why.append(f"épocas → {p['epocas']}, paciência → {p['paciencia']}: ainda melhorava no fim")
    if "DISTÂNCIA DA REALIDADE" in d:
        p["pistas"] = "palavras+pares+letras"
        p["suavizacao"] = min(.2, round(base["suavizacao"] + .05, 2))
        why.append("pistas com pedaços de letras e suavização maior: generalizar melhor para perguntas reais (e ENSINE "
                   "as perguntas reais que ela errou — é o que mais ajuda)")
    if p == base:                                  # saudável: explora uma direção ainda não testada
        tried = {json.dumps(h.get("params", {}).get("camadas")) + str(h.get("params", {}).get("ativacao")) for h in hist}
        for cand, txt in (([128, 64], "2 camadas (128, 64): testar mais profundidade"),
                          ([256], "1 camada larga (256): testar mais largura"),
                          ([], "sem camada oculta: o modelo mais simples, para comparar (regressão logística)"),
                          ([64], "tanh no lugar de ReLU: comparar ativações")):
            key = json.dumps(cand) + ("tanh" if txt.startswith("tanh") else str(base["ativacao"]))
            if key not in tried:
                p["camadas"] = cand
                if txt.startswith("tanh"):
                    p["ativacao"], p["inicializacao"] = "tanh", "xavier"
                why.append(txt)
                break
        else:
            p["semente"] = int(base["semente"]) + 1
            why.append("todas as direções básicas testadas: mesma configuração com outra semente (mede a variação)")
    return {"params": p, "porques": why}


# ------------------------------------------------------------------------------------------------- algoritmo genético
SPACE = {"camadas": [[], [32], [64], [128], [256], [64, 32], [128, 64], [256, 128]],
         "ativacao": ["relu", "tanh", "sigmoide"], "dropout": [0, .05, .1, .2, .3, .4],
         "taxa": [.001, .003, .005, .01, .02, .05], "otimizador": ["adam", "momentum", "sgd"],
         "lote": [16, 32, 64, 128, 256], "l2": [0, 1e-5, 1e-4, 1e-3, 1e-2], "suavizacao": [0, .05, .1]}


def genetic_search(population: int = 8, generations: int = 4, mutation: float = .25, elite: int = 2,
                   epochs: int = 15, seed: int = 7, progress: Optional[Callable[[Dict[str, Any]], None]] = None
                   ) -> Dict[str, Any]:
    """AG nos hiperparâmetros: cada indivíduo = uma configuração; aptidão = 0,5·validação sintética + 0,5·validação do banco
    (top-2). A prova real NUNCA entra na aptidão (rodada 27w: era 60% prova real — vazamento do teste final)."""
    from src.intelligence.lab_ai import intent as I

    rng = random.Random(seed)
    data = I.dataset()

    def rand():
        return {k: rng.choice(v) for k, v in SPACE.items()}

    def fit(ind):
        r = train_once({**ind, "epocas": epochs, "paciencia": 4, "semente": seed}, data, save=False)
        return selection_score(r), r

    pop = [rand() for _ in range(population)]
    gens, best = [], None
    for g in range(generations):
        scored = []
        for i, ind in enumerate(pop):
            f, r = fit(ind)
            scored.append((f, ind, r))
            if progress:
                progress({"geracao": g + 1, "de": generations, "individuo": i + 1, "populacao": population,
                          "aptidao": round(f, 4)})
        scored.sort(key=lambda x: -x[0])
        if best is None or scored[0][0] > best[0]:
            best = scored[0]
        gens.append({"geracao": g + 1, "melhor": round(scored[0][0], 4),
                     "media": round(float(np.mean([s[0] for s in scored])), 4), "melhor_params": scored[0][1]})
        new = [s[1] for s in scored[:elite]]                     # elitismo
        while len(new) < population:
            a = max(rng.sample(scored, 3), key=lambda x: x[0])[1]   # torneio de 3
            b = max(rng.sample(scored, 3), key=lambda x: x[0])[1]
            child = {k: (a[k] if rng.random() < .5 else b[k]) for k in SPACE}   # cruzamento uniforme
            for k in SPACE:                                         # mutação
                if rng.random() < mutation:
                    child[k] = rng.choice(SPACE[k])
            new.append(child)
        pop = new
    final = train_once({**best[1], "epocas": max(epochs * 2, 30), "semente": seed}, data, save=True)
    return {"geracoes": gens, "melhor_params": best[1], "melhor_aptidao": round(best[0], 4),
            "final": {k: v for k, v in final.items() if k != "_model"}}


# ------------------------------------------------------------------------------------------------- segundo plano
_JOB: Dict[str, Any] = {"thread": None}


def _replace(tmp: Path, dst: Path) -> None:
    """os.replace com novas tentativas (no Windows dá 'Acesso negado' se a tela estiver lendo o arquivo)."""
    import os

    for k in range(20):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            time.sleep(.05 * (k + 1))
    try:
        dst.write_bytes(tmp.read_bytes())
        tmp.unlink(missing_ok=True)
    except OSError:
        pass


def _write_json(path: Path, d: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, default=str), encoding="utf-8")
    _replace(tmp, path)


def status() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def start(kind: str, **kw) -> bool:
    """kind = 'treino' (train_once com params) ou 'genetico' (genetic_search). Roda numa thread."""
    import threading

    t = _JOB.get("thread")
    if t is not None and t.is_alive():
        return False
    st: Dict[str, Any] = {"estado": "rodando", "tipo": kind, "inicio": time.strftime("%H:%M:%S"), "andamento": {}}
    _write_json(STATUS, st)
    t0 = time.time()

    def prog(d):
        st["andamento"] = d
        st["segundos"] = round(time.time() - t0, 1)
        if kind == "treino":
            st.setdefault("curva", []).append({k: d.get(k) for k in ("epoca", "perda_treino", "perda_validacao",
                                                                     "acerto_treino", "acerto_validacao")})
        _write_json(STATUS, st)

    def run():
        try:
            if kind == "genetico":
                r = genetic_search(progress=prog, **kw)
            else:
                r = train_once(kw.get("params") or {}, progress=prog)
                r = {k: v for k, v in r.items() if k != "_model"}
            st.update(estado="pronto", resultado=r, segundos=round(time.time() - t0, 1))
        except Exception as exc:                        # noqa: BLE001
            st.update(estado="erro", erro=f"{type(exc).__name__}: {exc}")
        _write_json(STATUS, st)

    th = threading.Thread(target=run, name="til-intent-nn", daemon=True)
    _JOB["thread"] = th
    th.start()
    return True


def retrain_all(tries: int = 4) -> Dict[str, Any]:
    """Rodada 27q — refaz o entendimento das perguntas com a lista de intenções atual (Naive Bayes + rede neural, com
    algumas configurações) e deixa em uso quem vai melhor na validação (sintética + banco; a prova real só é relatada). ~10–60 s."""
    from src.intelligence.lab_ai import intent as I

    nb = I.train()
    grid = [{}, {"camadas": [64], "semente": 11}, {"camadas": [128], "paciencia": 10, "epocas": 80},
            {"camadas": [128], "paciencia": 10, "epocas": 80, "dim": 4096, "dropout": .2}][:max(1, tries)]
    runs = []
    for p in grid:
        r = train_once(p, save=True)
        runs.append({k: r.get(k) for k in ("params", "acerto_validacao", "acerto_real", "acerto_banco", "acerto_banco_top2", "promovida",
                                           "segundos")})
    champ = champion_meta() or {}
    used = I.in_use()
    ref = champ if used == "rede" else nb
    return {"naive_bayes": {k: nb.get(k) for k in ("acerto_validacao", "acerto_real", "acerto_banco", "acerto_banco_top2")},
            "rede": runs, "em_uso": used,
            # rodada 28t (TIL-018): quem está em uso, de quando, e o que cada métrica mede
            "campea_em_uso": ({"id": champ.get("id"), "quando": champ.get("quando"),
                               "nota_escolha": selection_score(champ),
                               **{k: champ.get(k) for k in ("acerto_validacao", "acerto_real", "acerto_banco",
                                                            "acerto_banco_top2")}} if used == "rede" else "naive_bayes"),
            "generalizacao_estimada": {"banco_top1": ref.get("acerto_banco"), "banco_top2": ref.get("acerto_banco_top2"),
                                       "n_banco": ref.get("n_banco")},
            "como_ler": METRICS_GLOSSARY}


METRICS_GLOSSARY = {
    "acerto_validacao": "perguntas GERADAS pela gramática, separadas do treino — mede se aprendeu a gramática; "
                        "não é generalização",
    "acerto_real": "48 perguntas reais separadas; a gramática foi escrita conhecendo esse estilo — teste pequeno e "
                   "otimista, nunca usado para escolher",
    "acerto_banco": "1/4 das perguntas do usuário fora do treino, rótulo APROXIMADO (seção + regras) — o número mais "
                    "perto de generalização (top-1)",
    "acerto_banco_top2": "o rótulo certo está entre as 2 leituras mais prováveis (o cérebro testa as duas)",
    "promovida": "o candidato passou a nota de escolha da campeã (50% validação + 50% banco top-2); false = a campeã "
                 "antiga continua em uso",
    "em_uso": "modelo que responde hoje: rede (campeã) ou naive_bayes, pela nota de escolha",
}


if __name__ == "__main__":
    import sys as _sys

    if "--treinar" in _sys.argv:
        print(json.dumps(retrain_all(), ensure_ascii=False, indent=1, default=str))
