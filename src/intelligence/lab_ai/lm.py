"""
Rodada 27m — MODELO DE LINGUAGEM do laboratório (feito do zero, sem bibliotecas de IA prontas).

Um modelo GERATIVO de palavras: aprende P(próxima palavra | duas anteriores) num corpus de português tático escrito
por nós + as respostas que receberam 👍 no app. Usa n-gramas (trigramas) com suavização Kneser-Ney interpolada — o
método clássico de modelagem de linguagem antes das redes neurais (Chen & Goodman, 1998). O que ele faz no app:

  1. dá uma probabilidade a qualquer frase → o redator (voice.py) escolhe, entre várias redações da MESMA resposta
     (mesmos números e fatos), a mais natural;
  2. gera texto novo palavra por palavra (amostragem com temperatura) — usado nos Bastidores para mostrar que é um
     modelo gerativo de verdade;
  3. treina com separação treino × validação, mede PERPLEXIDADE (quanto o modelo "se surpreende" com texto que não viu;
     menor = melhor), escolhe o hiperparâmetro D (desconto) na validação e só PROMOVE a versão nova se a perplexidade
     de validação cair.

Números, nomes e fatos NÃO passam pelo modelo: ele só decide a redação (o guard continua conferindo cada número).
"""

from __future__ import annotations

import json
import math
import random
import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

CORPUS_PATH = Path(__file__).with_name("corpus_tatico.txt")
MODEL_DIR = Path("data/learning/lm")
CHAMPION = MODEL_DIR / "campeao.json"
HISTORY = MODEL_DIR / "historico.jsonl"
BOS, EOS, UNK, NUM = "<s>", "</s>", "<unk>", "<num>"
_TOKEN = re.compile(r"\d+(?:[.,]\d+)?%?|[a-zà-úç]+(?:-[a-zà-úç]+)*|[.,;:!?()]", re.I)


def tokenize(text: str) -> List[str]:
    """Palavras em minúsculas; todo número vira <num> (o modelo aprende ESTILO, não decora estatística)."""
    out = []
    for t in _TOKEN.findall(str(text or "").lower()):
        out.append(NUM if t[0].isdigit() else t)
    return out


def sentences(text: str) -> List[List[str]]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", str(text or ""))
    return [tokenize(p) for p in parts if len(tokenize(p)) >= 3]


class KneserNey:
    """Trigrama com Kneser-Ney interpolado (desconto absoluto D; contagens de continuação nas ordens menores)."""

    def __init__(self, discount: float = 0.75, min_count: int = 1):
        self.d = float(discount)
        self.min_count = int(min_count)
        self.vocab: set = set()
        self.c3: Counter = Counter()
        self.c2_ctx: Counter = Counter()                 # c(w1 w2 ·)
        self.n3_types: Counter = Counter()               # N1+(w1 w2 ·)
        self.cont2: Counter = Counter()                  # N1+(· w2 w3)
        self.cont2_ctx: Counter = Counter()              # N1+(· w2 ·)
        self.n2_types: Counter = Counter()               # N1+(w2 ·) entre continuações
        self.cont1: Counter = Counter()                  # N1+(· w)
        self.total_bigram_types = 0
        self.n_tokens = 0

    def fit(self, sents: Iterable[Sequence[str]]) -> "KneserNey":
        sents = [list(s) for s in sents]
        freq = Counter(w for s in sents for w in s)
        self.vocab = {w for w, c in freq.items() if c >= self.min_count} | {EOS, UNK}
        bigrams = set()
        for s in sents:
            toks = [BOS, BOS] + [w if w in self.vocab else UNK for w in s] + [EOS]
            self.n_tokens += len(toks) - 2
            for i in range(2, len(toks)):
                tri = (toks[i - 2], toks[i - 1], toks[i])
                if self.c3[tri] == 0:
                    self.n3_types[tri[:2]] += 1
                self.c3[tri] += 1
                self.c2_ctx[tri[:2]] += 1
                bigrams.add((toks[i - 1], toks[i]))
        # contagens de continuação (quantos contextos diferentes antecedem cada bigrama/palavra)
        cont_pairs = set((w1, w2, w3) for (w1, w2, w3) in self.c3)
        for (w1, w2, w3) in cont_pairs:
            if self.cont2[(w2, w3)] == 0:
                self.n2_types[w2] += 1
            self.cont2[(w2, w3)] += 1
            self.cont2_ctx[w2] += 1
        for (w2, w3) in self.cont2:
            self.cont1[w3] += 1
        self.total_bigram_types = len(self.cont2)
        return self

    # ------------------------------------------------------------------ probabilidade
    def _p1(self, w: str) -> float:
        V = max(len(self.vocab), 1)
        if self.total_bigram_types == 0:
            return 1.0 / V
        return (self.cont1.get(w, 0) + 1.0) / (self.total_bigram_types + V)       # +1: nunca zero

    def _p2(self, w2: str, w3: str) -> float:
        ctx = self.cont2_ctx.get(w2, 0)
        if ctx == 0:
            return self._p1(w3)
        first = max(self.cont2.get((w2, w3), 0) - self.d, 0) / ctx
        lam = self.d * self.n2_types.get(w2, 0) / ctx
        return first + lam * self._p1(w3)

    def prob(self, w1: str, w2: str, w3: str) -> float:
        w1 = w1 if w1 in self.vocab or w1 == BOS else UNK
        w2 = w2 if w2 in self.vocab or w2 == BOS else UNK
        w3 = w3 if w3 in self.vocab else UNK
        ctx = self.c2_ctx.get((w1, w2), 0)
        if ctx == 0:
            return self._p2(w2, w3)
        first = max(self.c3.get((w1, w2, w3), 0) - self.d, 0) / ctx
        lam = self.d * self.n3_types.get((w1, w2), 0) / ctx
        return first + lam * self._p2(w2, w3)

    def logprob(self, tokens: Sequence[str]) -> Tuple[float, int]:
        toks = [BOS, BOS] + list(tokens) + [EOS]
        lp = 0.0
        for i in range(2, len(toks)):
            lp += math.log(max(self.prob(toks[i - 2], toks[i - 1], toks[i]), 1e-12))
        return lp, len(toks) - 2

    def perplexity(self, sents: Iterable[Sequence[str]]) -> float:
        lp, n = 0.0, 0
        for s in sents:
            a, b = self.logprob(s)
            lp, n = lp + a, n + b
        return math.exp(-lp / max(n, 1))

    def score_text(self, text: str) -> float:
        """Log-probabilidade média por palavra (maior = redação mais natural para o modelo)."""
        lp, n = 0.0, 0
        for s in sentences(text) or [tokenize(text)]:
            a, b = self.logprob(s)
            lp, n = lp + a, n + b
        return lp / max(n, 1)

    # ------------------------------------------------------------------ geração
    def generate(self, prompt: str = "", max_words: int = 30, temperature: float = 0.8, seed: Optional[int] = None) -> str:
        rng = random.Random(seed)
        toks = tokenize(prompt)
        w1, w2 = ([BOS, BOS] + toks)[-2:]
        out = list(toks)
        cands = [w for w in self.vocab if w not in (UNK,)]
        for _ in range(max_words):
            # candidatos: o que já seguiu (w2) no corpus + o fim de frase (sorteio rápido e honesto)
            nxt = {w3 for (a, b, w3) in self._followers(w2)} or set(cands[:200])
            ws = list(nxt)
            ps = [self.prob(w1, w2, w) ** (1.0 / max(temperature, 1e-3)) for w in ws]
            tot = sum(ps) or 1.0
            r, acc, pick = rng.random() * tot, 0.0, ws[-1]
            for w, p in zip(ws, ps):
                acc += p
                if acc >= r:
                    pick = w
                    break
            if pick == EOS:
                break
            out.append(pick)
            w1, w2 = w2, pick
        txt = " ".join(out).replace(" ,", ",").replace(" .", ".").replace(" ;", ";").replace(" :", ":")
        return txt[:1].upper() + txt[1:]

    def _followers(self, w2: str):
        idx = getattr(self, "_fidx", None)
        if idx is None:
            idx = defaultdict(set)
            for (a, b) in self.cont2:
                idx[a].add((None, a, b))
            self._fidx = idx
        return idx.get(w2, set())

    # ------------------------------------------------------------------ salvar / carregar
    def to_dict(self) -> Dict[str, Any]:
        enc = lambda c: [[list(k) if isinstance(k, tuple) else k, v] for k, v in c.items()]
        return {"d": self.d, "min_count": self.min_count, "vocab": sorted(self.vocab), "c3": enc(self.c3),
                "c2_ctx": enc(self.c2_ctx), "n3_types": enc(self.n3_types), "cont2": enc(self.cont2),
                "cont2_ctx": enc(self.cont2_ctx), "n2_types": enc(self.n2_types), "cont1": enc(self.cont1),
                "total_bigram_types": self.total_bigram_types, "n_tokens": self.n_tokens}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "KneserNey":
        m = cls(d["d"], d.get("min_count", 1))
        dec = lambda rows: Counter({(tuple(k) if isinstance(k, list) else k): v for k, v in rows})
        m.vocab = set(d["vocab"])
        for name in ("c3", "c2_ctx", "n3_types", "cont2", "cont2_ctx", "n2_types", "cont1"):
            setattr(m, name, dec(d[name]))
        m.total_bigram_types, m.n_tokens = d["total_bigram_types"], d["n_tokens"]
        return m


# ---------------------------------------------------------------------- dados de treino
def approved_answers(path: Path = Path("data/learning/answers.jsonl"), min_score: int = 1) -> List[str]:
    """Respostas que receberam 👍 (texto já conferido pelo guard) — entram no corpus. As respostas ficam em
    answers.jsonl e os votos em feedback.jsonl / feedback_reasons.jsonl, ligados pelo interaction_id."""
    def rows(p: Path):
        try:
            for ln in p.read_text(encoding="utf-8").splitlines():
                try:
                    yield json.loads(ln)
                except ValueError:
                    continue
        except OSError:
            return
    vote: Dict[str, str] = {}
    for p in (Path("data/learning/feedback.jsonl"), Path("data/learning/feedback_reasons.jsonl")):
        for r in rows(p):
            iid = str(r.get("interaction_id") or "")
            v = str(r.get("rating") or r.get("vote") or "").lower()
            if iid and v in ("positive", "negative"):
                vote[iid] = v                       # o voto mais recente vale
    out = []
    for r in rows(path):
        txt = r.get("answer") or r.get("resposta") or r.get("markdown")
        if txt and vote.get(str(r.get("interaction_id") or "")) == "positive":
            out.append(re.sub(r"[*_#>`|]", " ", str(txt)))
    return out


def corpus_sentences(extra: Optional[List[str]] = None) -> List[List[str]]:
    base = CORPUS_PATH.read_text(encoding="utf-8") if CORPUS_PATH.exists() else ""
    texts = [base] + approved_answers() + list(extra or [])
    try:                                                  # a base tática também ensina vocabulário de análise
        from src.intelligence.lab_ai import tactical_kb as K

        for a in ("4-4-2", "4-3-3", "4-2-3-1", "3-5-2", "5-4-1", "4-3-1-2", "3-4-3"):
            for b in ("4-4-2", "4-3-3", "3-5-2", "5-3-2", "4-2-3-1"):
                for f in K.matchup(a, b)["achados"]:
                    texts.append(" ".join([f["porque"], f["explorar"], f["proteger"]]))
    except Exception:
        pass
    out, seen = [], set()
    for t in texts:
        for snt in sentences(t):
            key = tuple(snt)
            if key in seen:                  # frase repetida no treino E na validação = validação otimista (vazamento)
                continue
            seen.add(key)
            out.append(snt)
    return out


def split(sents: List[List[str]], val_frac: float = 0.2, seed: int = 7) -> Tuple[List, List]:
    idx = list(range(len(sents)))
    random.Random(seed).shuffle(idx)
    k = max(1, int(len(idx) * val_frac))
    val = [sents[i] for i in idx[:k]]
    tr = [sents[i] for i in idx[k:]]
    return tr, val


def train(discounts: Sequence[float] = (0.4, 0.55, 0.7, 0.75, 0.85, 0.95), val_frac: float = 0.2, seed: int = 7,
          min_count: int = 1, extra: Optional[List[str]] = None, progress=None) -> Dict[str, Any]:
    """Treina, escolhe D na validação, mede a curva de aprendizado e promove só se a validação melhorar."""
    say = progress or (lambda m: None)
    t0 = time.time()
    sents = corpus_sentences(extra)
    tr, val = split(sents, val_frac, seed)
    say(f"corpus: {len(sents)} frases ({sum(map(len, sents))} palavras) · treino {len(tr)} · validação {len(val)}")
    grid = []
    for d in discounts:
        m = KneserNey(d, min_count).fit(tr)
        grid.append({"D": d, "ppl_treino": round(m.perplexity(tr), 2), "ppl_validacao": round(m.perplexity(val), 2)})
        say(f"D={d}: perplexidade treino {grid[-1]['ppl_treino']} · validação {grid[-1]['ppl_validacao']}")
    best = min(grid, key=lambda g: g["ppl_validacao"])
    curve = []
    for frac in (.1, .25, .5, .75, 1.0):
        sub = tr[:max(1, int(len(tr) * frac))]
        m = KneserNey(best["D"], min_count).fit(sub)
        curve.append({"fracao": frac, "frases": len(sub), "ppl_treino": round(m.perplexity(sub), 2),
                      "ppl_validacao": round(m.perplexity(val), 2)})
    final = KneserNey(best["D"], min_count).fit(tr)
    champ = load_info()
    promoted = champ is None or best["ppl_validacao"] < champ.get("ppl_validacao", float("inf")) - 1e-6 \
        or champ.get("frases_validacao") != len(val)
    info = {"versao": (champ or {}).get("versao", 0) + (1 if promoted else 0), "D": best["D"],
            "ppl_treino": best["ppl_treino"], "ppl_validacao": best["ppl_validacao"], "frases_treino": len(tr),
            "frases_validacao": len(val), "vocabulario": len(final.vocab), "trigramas": len(final.c3),
            "respostas_aprovadas": len(approved_answers()), "grade": grid, "curva": curve,
            "promovido": bool(promoted), "segundos": round(time.time() - t0, 2),
            "quando": time.strftime("%Y-%m-%d %H:%M:%S"),
            "exemplo": final.generate("o time", 24, 0.7, seed=1)}
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    if promoted:
        # o campeão é treinado com TUDO (treino + validação) depois de escolher D
        full = KneserNey(best["D"], min_count).fit(tr + val)
        CHAMPION.write_text(json.dumps({"info": info, "modelo": full.to_dict()}, ensure_ascii=False), encoding="utf-8")
        _MEMO.clear()
    with HISTORY.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({k: v for k, v in info.items() if k not in ("grade", "curva")}, ensure_ascii=False) + "\n")
    say(f"{'PROMOVIDO' if promoted else 'mantido o campeão'} · D={best['D']} · perplexidade de validação {best['ppl_validacao']}")
    return info


_MEMO: Dict[str, Any] = {}


def load_info() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(CHAMPION.read_text(encoding="utf-8")).get("info")
    except (OSError, ValueError):
        return None


def model() -> KneserNey:
    """O campeão em memória; sem campeão salvo, treina um a partir do corpus embutido (rápido, segundos)."""
    try:
        mt = CHAMPION.stat().st_mtime
    except OSError:
        mt = None
    if _MEMO.get("mt") == mt and "m" in _MEMO:
        return _MEMO["m"]
    m = None
    if mt is not None:
        try:
            m = KneserNey.from_dict(json.loads(CHAMPION.read_text(encoding="utf-8"))["modelo"])
        except Exception:
            m = None
    if m is None:
        m = KneserNey(0.75).fit(corpus_sentences())
    _MEMO.update(mt=mt, m=m)
    return m


def history(last: int = 30) -> List[Dict[str, Any]]:
    try:
        return [json.loads(x) for x in HISTORY.read_text(encoding="utf-8").splitlines()[-last:] if x.strip()]
    except OSError:
        return []
