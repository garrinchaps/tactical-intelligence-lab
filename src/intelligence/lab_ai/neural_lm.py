"""
Rodada 27p — MODELO DE LINGUAGEM NEURAL do laboratório (IA generativa feita do zero, só NumPy).

É uma rede neural que aprende a ESCREVER: lê as últimas palavras e o TEMA da frase (posse, finalização, transição,
bola parada…) e devolve a probabilidade de cada próxima palavra — o modelo neural de linguagem de Bengio et al. (2003):

    palavras anteriores ─► vetores de palavra (embeddings, aprendidos) ─┐
    tema da frase ──────► vetor do tema (aprendido) ────────────────────┼► camada oculta (tanh) ► softmax no vocabulário
                                                                         ┘
Treino: entropia cruzada, retropropagação escrita à mão, Adam, L2, dropout, lotes, parada antecipada pela perplexidade
de VALIDAÇÃO (frases que o modelo nunca viu), decaimento da taxa de aprendizagem. Comparado com o Kneser-Ney (lm.py)
no MESMO corte treino × validação — fica em uso quem se surpreende menos com texto novo.

Geração: palavra por palavra com temperatura, top-k, top-p (núcleo) e penalidade de repetição, condicionada ao tema.
Números NUNCA são gerados (<num> é proibido na amostragem) e nomes viram <ent> no treino (também proibido): o modelo
escreve a LEITURA em palavras; números e nomes continuam vindo só dos dados conferidos pelo guard.

Corpus: o corpus tático escrito por nós + as respostas com 👍 + as frases de análise que o próprio laboratório escreve
(base tática, plano de jogo, confrontos, relatórios — extraídas do código, nomes trocados por <ent>).
"""

from __future__ import annotations

import ast
import json
import math
import random
import re
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from src.intelligence.lab_ai.lm import BOS, EOS, NUM, UNK, corpus_sentences, split, tokenize

ENT = "<ent>"
MODEL_DIR = Path("data/learning/neural_lm")
WEIGHTS = MODEL_DIR / "campeao.npz"
META = MODEL_DIR / "campeao.json"
HISTORY = MODEL_DIR / "historico.jsonl"
STATUS = MODEL_DIR / "status.json"

TOPICS: Dict[str, str] = {
    "posse": r"posse|circul|toque|construç|saída de bola|saida de bola|domin",
    "finalizacao": r"chut|finaliz|xg|gol\b|gols|área|area|cabece|chance",
    "transicao": r"transiç|contra-ataque|contra ataque|recupera|perda|rápid",
    "pressao": r"press|ppda|marca[çc]|bloco|linha alta|encaix",
    "lados": r"lado|corredor|ponta|lateral|ala\b|alas\b|cruzam|aberto|inverter|invers",
    "meio": r"meio|volante|meia|entrelinha|entre linhas|interior|zona 14",
    "defesa": r"zag|defes|defend|cort|desarm|intercept|linha de|marcad",
    "bola_parada": r"escanteio|falta|bola parada|pênalti|penalti|lateral cobrad",
    "aereo": r"aére|aere|alto|cabeç|cabec|segunda bola",
    "substituicao": r"substitu|troca|entrou|banco|técnico|tecnico|treinador",
    "goleiro": r"goleiro|defesa difícil|xgot",
}
TOPIC_LIST = ["geral"] + list(TOPICS)
PROSE_MODULES = [
    "src/intelligence/lab_ai/tactical_kb.py", "src/intelligence/lab_ai/reasoning.py", "src/intelligence/lab_ai/writer.py",
    "src/intelligence/lab_ai/brain.py", "src/intelligence/lab_ai/router.py", "src/intelligence/lab_ai/direct.py",
    "src/squad/game_plan.py", "src/squad/matchups.py", "src/squad/advice.py", "src/squad/patterns.py",
    "src/analytics/vulnerabilities.py", "src/analytics/team_report.py", "src/analytics/tactical_identity.py",
    "src/intelligence/match_story.py", "src/intelligence/tactical_writers.py", "src/analytics/match_patterns.py",
]
_PT = re.compile(r"\b(o|a|os|as|de|do|da|que|com|no|na|para|quando|mais|um|uma|time|jogo)\b", re.I)


def topic_of(tokens: Sequence[str]) -> int:
    text = " ".join(tokens)
    best, score = 0, 0
    for i, (k, rx) in enumerate(TOPICS.items(), start=1):
        n = len(re.findall(rx, text))
        if n > score:
            best, score = i, n
    return best


def _prose_from_code(root: Path = Path(".")) -> List[str]:
    """Frases de análise escritas no código do laboratório (strings e partes fixas de f-strings)."""
    out: List[str] = []
    for rel in PROSE_MODULES:
        p = root / rel
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            continue
        docs = set()
        for node in ast.walk(tree):                       # docstrings são explicação do código, não análise de jogo
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and node.body \
                    and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant):
                docs.add(id(node.body[0].value))
        for node in ast.walk(tree):
            if id(node) in docs:
                continue
            if isinstance(node, ast.JoinedStr):
                txt = "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else " xentx "
                              for v in node.values)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                txt = node.value
            else:
                continue
            txt = re.sub(r"[*_#>`|]|\{[^}]*\}", " ", txt)
            if len(txt.split()) < 6 or len(_PT.findall(txt)) < 2 or re.search(r"SELECT|def |rodada|\bdf\b|\.py|_", txt):
                continue
            out.append(txt)
    return out


def neural_tokens(text: str) -> List[List[str]]:
    sents = []
    for part in re.split(r"(?<=[.!?])\s+|\n+", str(text or "")):
        toks = [ENT if t == "xentx" else t for t in tokenize(part)]
        if len(toks) >= 4 and toks.count(ENT) <= 2:
            sents.append(toks)
    return sents


def build_corpus(extra: Optional[List[str]] = None) -> List[List[str]]:
    sents = [list(s) for s in corpus_sentences(extra)]
    seen = {tuple(s) for s in sents}
    meta_talk = re.compile(r"\b(fonte|fontes|dado|dados|resposta direta|não tenho|nao tenho|medid|base de dados|"
                           r"registrad|minuto exato|amostra)\b")
    # rodada 27q: respostas-modelo do caderno Croácia × Brasil (estilo de resposta pedido pelo usuário; nomes = xentx)
    for cad in (Path(__file__).with_name("corpus_caderno.txt"), Path(__file__).with_name("corpus_referencia.txt")):
        if not cad.exists():
            continue
        for line in cad.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            for s in neural_tokens(line):
                if tuple(s) not in seen:
                    seen.add(tuple(s))
                    sents.append(s)
    for t in _prose_from_code():
        if meta_talk.search(t.lower()):                    # frases sobre a base de dados não ensinam futebol
            continue
        for s in neural_tokens(t):
            if tuple(s) not in seen:
                seen.add(tuple(s))
                sents.append(s)
    return sents


# ---------------------------------------------------------------------------------------------------------- modelo
DEFAULTS: Dict[str, Any] = {"contexto": 4, "dim_palavra": 48, "dim_tema": 12, "oculta": 128, "taxa": 0.004,
                            "decaimento": 0.92, "epocas": 12, "lote": 256, "paciencia": 3, "dropout": 0.15,
                            "l2": 1e-5, "min_contagem": 2, "validacao": 0.15, "semente": 7, "max_posicoes": 250000}
HELP: Dict[str, str] = {
    "contexto": "Quantas palavras anteriores a rede lê para prever a próxima (3–6). Mais contexto = frases mais coerentes, "
                "mas precisa de mais texto para aprender.",
    "dim_palavra": "Tamanho do vetor que representa cada palavra (embedding). Palavras de sentido parecido ficam com "
                   "vetores parecidos. 32–96.",
    "dim_tema": "Tamanho do vetor do tema (posse, transição, bola parada…). É o que permite pedir um texto sobre um tema.",
    "oculta": "Neurônios da camada oculta (tanh). Mais neurônios = mais capacidade e mais risco de decorar.",
    "taxa": "Tamanho do passo do Adam. Alto demais: a perda pula; baixo demais: aprende devagar.",
    "decaimento": "A cada época a taxa é multiplicada por este valor (passos menores no fim).",
    "epocas": "Quantas vezes a rede passa por todo o texto de treino (para antes se a validação parar de melhorar).",
    "lote": "Quantas posições de texto por atualização dos pesos.",
    "paciencia": "Épocas sem melhorar a perplexidade de validação antes de parar (parada antecipada).",
    "dropout": "Fração dos neurônios desligados ao acaso no treino — evita decorar o texto.",
    "l2": "Penalidade para pesos grandes (regularização).",
    "min_contagem": "Palavra que aparece menos vezes que isso vira <unk> (desconhecida).",
    "validacao": "Fração das FRASES guardadas para medir a perplexidade em texto que a rede nunca viu.",
    "semente": "Semente do sorteio (mesma semente = mesmo resultado).",
    "max_posicoes": "Limite de posições de treino por época (sorteadas) — controla o tempo no PC.",
}


class NeuralLM:
    def __init__(self, vocab: List[str], hp: Dict[str, Any]):
        self.vocab = list(vocab)
        self.idx = {w: i for i, w in enumerate(self.vocab)}
        self.hp = {**DEFAULTS, **(hp or {})}
        rng = np.random.default_rng(int(self.hp["semente"]))
        V, d, dt, H, n = len(vocab), int(self.hp["dim_palavra"]), int(self.hp["dim_tema"]), int(self.hp["oculta"]), \
            int(self.hp["contexto"])
        D = n * d + dt
        self.P: Dict[str, np.ndarray] = {
            "E": (rng.standard_normal((V, d)) * .1).astype(np.float32),
            "T": (rng.standard_normal((len(TOPIC_LIST), dt)) * .1).astype(np.float32),
            "W1": (rng.standard_normal((D, H)) * math.sqrt(1.0 / D)).astype(np.float32),     # Xavier (tanh)
            "b1": np.zeros(H, np.float32),
            "W2": (rng.standard_normal((H, V)) * math.sqrt(1.0 / H)).astype(np.float32),
            "b2": np.zeros(V, np.float32),
        }

    # ------------------------------------------------------------------ dados
    def encode(self, sents: Sequence[Sequence[str]]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        n = int(self.hp["contexto"])
        bos, unk = self.idx[BOS], self.idx[UNK]
        X, Tp, Y = [], [], []
        for s in sents:
            ids = [bos] * n + [self.idx.get(w, unk) for w in s] + [self.idx[EOS]]
            t = topic_of(s)
            for i in range(n, len(ids)):
                X.append(ids[i - n:i])
                Tp.append(t)
                Y.append(ids[i])
        return np.array(X, np.int32).reshape(-1, n), np.array(Tp, np.int32), np.array(Y, np.int32)

    # ------------------------------------------------------------------ passe
    def _forward(self, X, Tp, train=False, rng=None):
        P = self.P
        emb = P["E"][X].reshape(len(X), -1)
        x = np.concatenate([emb, P["T"][Tp]], axis=1)
        h = np.tanh(x @ P["W1"] + P["b1"])
        mask = None
        if train and float(self.hp["dropout"]) > 0:
            keep = 1 - float(self.hp["dropout"])
            mask = (rng.random(h.shape) < keep).astype(np.float32) / keep
            h = h * mask
        logits = h @ P["W2"] + P["b2"]
        return x, h, mask, logits

    @staticmethod
    def _log_softmax(z):
        z = z - z.max(axis=1, keepdims=True)
        return z - np.log(np.exp(z).sum(axis=1, keepdims=True))

    def nll(self, X, Tp, Y, block: int = 2048) -> float:
        tot = 0.0
        for i in range(0, len(Y), block):
            _, _, _, lg = self._forward(X[i:i + block], Tp[i:i + block])
            ls = self._log_softmax(lg)
            tot -= float(ls[np.arange(len(lg)), Y[i:i + block]].sum())
        return tot / max(len(Y), 1)

    def perplexity(self, sents) -> float:
        X, Tp, Y = self.encode(sents)
        return float(math.exp(min(self.nll(X, Tp, Y), 50)))

    def _grads(self, X, Tp, Y, rng):
        P = self.P
        x, h, mask, lg = self._forward(X, Tp, train=True, rng=rng)
        p = np.exp(self._log_softmax(lg))
        B = len(Y)
        loss = -float(np.log(np.maximum(p[np.arange(B), Y], 1e-12)).mean())
        dlg = p
        dlg[np.arange(B), Y] -= 1
        dlg /= B
        g = {"W2": h.T @ dlg + float(self.hp["l2"]) * P["W2"], "b2": dlg.sum(0)}
        dh = dlg @ P["W2"].T
        if mask is not None:
            dh *= mask
            h = h / np.where(mask == 0, 1, mask)          # tanh antes do dropout para a derivada
        da = dh * (1 - h ** 2)
        g["W1"] = x.T @ da + float(self.hp["l2"]) * P["W1"]
        g["b1"] = da.sum(0)
        dx = da @ P["W1"].T
        n, d = int(self.hp["contexto"]), P["E"].shape[1]
        dE = np.zeros_like(P["E"])
        np.add.at(dE, X.reshape(-1), dx[:, :n * d].reshape(-1, d))
        dT = np.zeros_like(P["T"])
        np.add.at(dT, Tp, dx[:, n * d:])
        g["E"], g["T"] = dE, dT
        return loss, g

    def fit(self, train_s, val_s, progress=None, stop=None) -> Dict[str, Any]:
        say = progress or (lambda *_: None)
        Xtr, Ttr, Ytr = self.encode(train_s)
        Xva, Tva, Yva = self.encode(val_s)
        rng = np.random.default_rng(int(self.hp["semente"]))
        m = {k: np.zeros_like(v) for k, v in self.P.items()}
        v = {k: np.zeros_like(v) for k, v in self.P.items()}
        b1, b2, eps, t = .9, .999, 1e-8, 0
        lr = float(self.hp["taxa"])
        best, best_P, bad, curve = float("inf"), None, 0, []
        B = int(self.hp["lote"])
        for ep in range(1, int(self.hp["epocas"]) + 1):
            if stop and stop():
                break
            order = rng.permutation(len(Ytr))[: int(self.hp["max_posicoes"])]
            losses = []
            for i in range(0, len(order), B):
                bi = order[i:i + B]
                loss, g = self._grads(Xtr[bi], Ttr[bi], Ytr[bi], rng)
                losses.append(loss)
                t += 1
                for k in self.P:
                    m[k] = b1 * m[k] + (1 - b1) * g[k]
                    v[k] = b2 * v[k] + (1 - b2) * g[k] ** 2
                    mh, vh = m[k] / (1 - b1 ** t), v[k] / (1 - b2 ** t)
                    self.P[k] -= (lr * mh / (np.sqrt(vh) + eps)).astype(np.float32)
            tr_ppl = math.exp(min(float(np.mean(losses)), 50))
            va_ppl = math.exp(min(self.nll(Xva, Tva, Yva), 50))
            curve.append({"epoca": ep, "ppl_treino": round(tr_ppl, 2), "ppl_validacao": round(va_ppl, 2),
                          "taxa": round(lr, 6)})
            say(f"época {ep}: perplexidade treino {tr_ppl:.1f} · validação {va_ppl:.1f}", ep)
            if va_ppl < best - 1e-3:
                best, bad = va_ppl, 0
                best_P = {k: x.copy() for k, x in self.P.items()}
            else:
                bad += 1
                if bad >= int(self.hp["paciencia"]):
                    say(f"parada antecipada: {bad} época(s) sem melhorar a validação", ep)
                    break
            lr *= float(self.hp["decaimento"])
        if best_P is not None:
            self.P = best_P
        return {"curva": curve, "ppl_validacao": round(best, 2),
                "posicoes_treino": int(len(Ytr)), "posicoes_validacao": int(len(Yva))}

    # ------------------------------------------------------------------ uso
    def score_text(self, text: str) -> float:
        """Log-probabilidade média por palavra (maior = mais natural) — mesmo papel do score do Kneser-Ney."""
        sents = neural_tokens(text)
        if not sents:
            return -20.0
        X, Tp, Y = self.encode(sents)
        return -self.nll(X, Tp, Y)

    def generate(self, prompt: str = "", topic: str = "geral", max_words: int = 28, temperature: float = 0.8,
                 top_k: int = 40, top_p: float = 0.92, repetition: float = 1.3, seed: Optional[int] = None) -> str:
        rng = np.random.default_rng(seed)
        n = int(self.hp["contexto"])
        toks = [w for w in tokenize(prompt) if w in self.idx]
        ids = [self.idx[BOS]] * n + [self.idx[w] for w in toks]
        t = TOPIC_LIST.index(topic) if topic in TOPIC_LIST else 0
        banned = [self.idx[w] for w in (UNK, NUM, ENT, BOS) if w in self.idx]
        out = list(toks)
        for _ in range(max_words):
            _, _, _, lg = self._forward(np.array([ids[-n:]], np.int32), np.array([t], np.int32))
            z = lg[0].astype(np.float64) / max(temperature, 1e-3)
            z[banned] = -1e9
            for j in set(ids[-12:]):                       # penalidade de repetição
                if self.vocab[j] not in (".", ",", "o", "a", "de", "que", "e"):
                    z[j] = z[j] / repetition if z[j] > 0 else z[j] * repetition
            if top_k and top_k < len(z):
                cut = np.partition(z, -top_k)[-top_k]
                z[z < cut] = -1e9
            p = np.exp(z - z.max())
            p /= p.sum()
            order = np.argsort(-p)
            cum = np.cumsum(p[order])
            keep = order[: int(np.searchsorted(cum, top_p)) + 1]
            pk = p[keep] / p[keep].sum()
            nxt = int(rng.choice(keep, p=pk))
            if self.vocab[nxt] == EOS:
                break
            ids.append(nxt)
            out.append(self.vocab[nxt])
        return detok(out)

    # ------------------------------------------------------------------ disco
    def save(self, meta: Dict[str, Any]) -> None:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        tmp = WEIGHTS.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, **self.P)
        tmp.replace(WEIGHTS)
        META.write_text(json.dumps({**meta, "vocab": self.vocab, "hp": self.hp}, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls) -> Optional["NeuralLM"]:
        try:
            meta = json.loads(META.read_text(encoding="utf-8"))
            w = np.load(WEIGHTS)
        except (OSError, ValueError):
            return None
        m = cls(meta["vocab"], meta["hp"])
        m.P = {k: w[k].astype(np.float32) for k in m.P}
        return m


def detok(tokens: Sequence[str]) -> str:
    s = " ".join(tokens)
    s = re.sub(r"\s+([.,;:!?)])", r"\1", s).replace("( ", "(")
    s = s.strip()
    if s:
        s = s[0].upper() + s[1:]
        if s[-1] not in ".!?":
            s += "."
    return s


def build_vocab(sents, min_count: int) -> List[str]:
    c = Counter(w for s in sents for w in s)
    words = sorted(w for w, k in c.items() if k >= min_count and w not in (BOS, EOS, UNK))
    return [BOS, EOS, UNK] + [w for w in words]


# ---------------------------------------------------------------------------------------------------------- treino
def train(hp: Optional[Dict[str, Any]] = None, progress=None, stop=None, extra: Optional[List[str]] = None) -> Dict[str, Any]:
    """Treina com os hiperparâmetros dados, compara com o Kneser-Ney no mesmo corte e promove só se a validação melhorar."""
    from src.intelligence.lab_ai.lm import KneserNey

    hp = {**DEFAULTS, **(hp or {})}
    say = progress or (lambda *_: None)
    t0 = time.time()
    sents = build_corpus(extra)
    tr, va = split(sents, float(hp["validacao"]), int(hp["semente"]))
    vocab = build_vocab(tr, int(hp["min_contagem"]))
    say(f"corpus: {len(sents)} frases · treino {len(tr)} · validação {len(va)} · vocabulário {len(vocab)}", 0)
    model = NeuralLM(vocab, hp)
    res = model.fit(tr, va, progress=say, stop=stop)
    kn = KneserNey(0.75, 1).fit(tr)
    # o KN conta <unk> pelo vocabulário DELE (min 1): para comparar, mede no mesmo texto de validação
    ppl_kn = round(kn.perplexity(va), 2)
    champ = info()
    promoted = champ is None or res["ppl_validacao"] < float(champ.get("ppl_validacao", 1e9)) - 1e-6 \
        or champ.get("frases_validacao") != len(va)
    meta = {"versao": int((champ or {}).get("versao", 0)) + (1 if promoted else 0), "quando": time.strftime("%Y-%m-%d %H:%M:%S"),
            "ppl_validacao": res["ppl_validacao"], "ppl_kn_validacao": ppl_kn, "frases_treino": len(tr),
            "frases_validacao": len(va), "vocabulario": len(vocab), "curva": res["curva"],
            "posicoes_treino": res["posicoes_treino"], "segundos": round(time.time() - t0, 1), "promovido": bool(promoted),
            "melhor_que_kn": bool(res["ppl_validacao"] < ppl_kn),
            "exemplos": [generate_best(model, topic=tp, seed=i) for i, tp in enumerate(("geral", "transicao", "lados", "pressao"))]}
    if promoted:
        model.save(meta)
        _MEMO.clear()
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    with HISTORY.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({**{k: v for k, v in meta.items() if k not in ("curva",)}, "hp": hp}, ensure_ascii=False) + "\n")
    say(("PROMOVIDO" if promoted else "mantido o campeão") + f" · perplexidade neural {res['ppl_validacao']} × Kneser-Ney "
        f"{ppl_kn}", -1)
    return meta


def suggest_next(last: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], str]:
    """Sugere o próximo experimento pela curva do último treino."""
    last = last or (history(1) or [None])[-1]
    if not last:
        return dict(DEFAULTS), "Primeiro treino: começa pelos valores padrão."
    hp = {**DEFAULTS, **(last.get("hp") or {})}
    curve = (info() or {}).get("curva") or []
    if curve and len(curve) >= 2:
        tr, va = curve[-1]["ppl_treino"], curve[-1]["ppl_validacao"]
        if va > tr * 1.6:
            hp["dropout"] = min(.4, round(float(hp["dropout"]) + .05, 2))
            hp["l2"] = float(hp["l2"]) * 3
            return hp, "Validação bem pior que o treino (decorando): mais dropout e mais L2."
        if len(curve) >= int(hp["epocas"]):
            hp["epocas"] = int(hp["epocas"]) + 6
            return hp, "Ainda melhorava na última época: mais épocas."
    if not last.get("melhor_que_kn"):
        hp["oculta"] = int(hp["oculta"]) + 64
        hp["contexto"] = min(6, int(hp["contexto"]) + 1)
        return hp, "Ainda perde para o Kneser-Ney: mais neurônios e uma palavra a mais de contexto."
    hp["taxa"] = round(float(hp["taxa"]) * .7, 5)
    return hp, "Já ganha do Kneser-Ney: passo menor para refinar."


# ---------------------------------------------------------------------------------------------------------- acesso
_MEMO: Dict[str, Any] = {}


def info() -> Optional[Dict[str, Any]]:
    try:
        d = json.loads(META.read_text(encoding="utf-8"))
        return {k: v for k, v in d.items() if k not in ("vocab",)}
    except (OSError, ValueError):
        return None


def model() -> Optional[NeuralLM]:
    try:
        mt = WEIGHTS.stat().st_mtime
    except OSError:
        return None
    if _MEMO.get("mt") != mt:
        _MEMO.update(mt=mt, m=NeuralLM.load())
    return _MEMO.get("m")


def best_scorer():
    """Para o redator: o modelo neural quando ele ganhou do Kneser-Ney na validação; senão o Kneser-Ney."""
    i = info() or {}
    m = model() if i.get("melhor_que_kn") else None
    if m is not None:
        return m
    from src.intelligence.lab_ai import lm as LM

    return LM.model()


def history(last: int = 30) -> List[Dict[str, Any]]:
    try:
        return [json.loads(x) for x in HISTORY.read_text(encoding="utf-8").splitlines()[-last:] if x.strip()]
    except OSError:
        return []


def themes_in(text: str) -> List[str]:
    t = str(text or "").lower()
    hits = sorted(((len(re.findall(rx, t)), k) for k, rx in TOPICS.items()), reverse=True)
    return [k for n, k in hits if n > 0][:2] or ["geral"]


def generate_best(m: "NeuralLM", topic: str = "geral", prompt: str = "", n: int = 8, seed: Optional[int] = None,
                  temperature: float = .75) -> str:
    """Gera n frases e fica com a mais natural pelo próprio modelo (reranqueamento), com 8–26 palavras."""
    rng = random.Random(seed)
    best, best_sc = "", -1e9
    for _ in range(n):
        s = m.generate(prompt=prompt, topic=topic, seed=rng.randrange(1 << 30), temperature=temperature)
        k = len(s.split())
        if not 8 <= k <= 26 or s.count(":") > 1 or s.count("(") != s.count(")"):
            continue
        sc = m.score_text(s)
        if sc > best_sc:
            best, best_sc = s, sc
    return best


def free_comment(answer: str, seed: Optional[int] = None, sentences_n: int = 2) -> Optional[str]:
    """Comentário em texto livre gerado pela rede sobre os temas da resposta (sem números nem nomes)."""
    m = model()
    if m is None:
        return None
    out = []
    for i, tp in enumerate(themes_in(answer)[:sentences_n]):
        s = generate_best(m, topic=tp, seed=None if seed is None else seed + i)
        if s:
            out.append(s)
    return " ".join(out) or None


# ---------------------------------------------------------------------------------------------------------- 2º plano
_THREAD: Dict[str, Any] = {}


def _write_status(d: Dict[str, Any]) -> None:
    try:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATUS.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        for _ in range(5):
            try:
                tmp.replace(STATUS)
                break
            except PermissionError:                         # Windows: arquivo aberto por outra leitura
                time.sleep(.2)
    except OSError:
        pass


def status() -> Dict[str, Any]:
    try:
        return json.loads(STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def start_background(hp: Optional[Dict[str, Any]] = None) -> bool:
    th = _THREAD.get("t")
    if th is not None and th.is_alive():
        return False
    _THREAD["stop"] = False
    log: List[str] = []

    def say(msg, ep=None):
        log.append(msg)
        _write_status({"rodando": True, "mensagens": log[-40:], "epoca": ep, "inicio": _THREAD.get("t0")})

    def run():
        try:
            meta = train(hp, progress=say, stop=lambda: _THREAD.get("stop"))
            _write_status({"rodando": False, "mensagens": log[-40:], "resultado": {k: v for k, v in meta.items() if k != "curva"}})
        except Exception as exc:                            # noqa: BLE001
            _write_status({"rodando": False, "mensagens": log[-40:] + [f"erro: {type(exc).__name__}: {exc}"]})

    _THREAD["t0"] = time.strftime("%H:%M:%S")
    th = threading.Thread(target=run, name="til-neural-lm", daemon=True)
    _THREAD["t"] = th
    th.start()
    return True


def stop_background() -> None:
    _THREAD["stop"] = True
