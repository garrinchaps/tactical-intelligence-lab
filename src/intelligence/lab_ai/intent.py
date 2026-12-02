"""
Rodada 27n — ENTENDER A PERGUNTA: classificador de intenção do laboratório (feito do zero, sem bibliotecas de IA).

Antes, o Assistente reconhecia a pergunta por palavras soltas (regex): "onde o Palmeiras marcava pior" ou "o que o
Abel errou" caíam numa resposta genérica. Agora uma IA aprende, com exemplos, QUAL É A INTENÇÃO de cada pergunta:

* Modelo: Naive Bayes multinomial (Bayes: P(intenção | palavras) ∝ P(intenção)·Π P(palavra | intenção)) com dois
  tipos de "pistas": palavras/pares de palavras e PEDAÇOS DE 4 LETRAS — "esztudiantes", "diverente", "suubstituido"
  continuam parecidos com as palavras certas, então erro de digitação não derruba o entendimento.
* Dados: exemplos escritos por nós (SEED) + os que você ENSINAR nos Bastidores (data/learning/intent_examples.jsonl).
* Treino com separação treino × validação (20%), acerto, matriz de confusão e as pistas que mais pesam em cada
  intenção. Suavização de Laplace α escolhida na validação. Promoção só se o acerto de validação não cair.
* Confiança: probabilidade da intenção vencedora; abaixo do limiar o Assistente não arrisca (cai no caminho antigo).
"""

from __future__ import annotations

import json
import math
import random
import re
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

MODEL_PATH = Path("data/learning/intent_model.json")
EXAMPLES_PATH = Path("data/learning/intent_examples.jsonl")
HISTORY_PATH = Path("data/learning/intent_history.jsonl")

INTENTS: Dict[str, str] = {
    "gols": "Quem marcou, em que minuto, como saiu o gol",
    "jogador": "Como jogou um atleta específico / se jogou bem",
    "melhor": "Melhor em campo / craque do jogo",
    "cenario": "Como foi o jogo, resumo, análise geral",
    "porque_resultado": "Por que venceu/perdeu/empatou, o que decidiu",
    "erros_time": "O que um time errou, onde deveria ter ido melhor, ponto fraco no jogo",
    "defesa_fragil": "Onde/por onde um time defendeu pior, por onde sofria",
    "explorar": "Como explorar/atacar o rival, onde atacar",
    "tecnico": "O que o técnico fez/errou/deveria ter feito",
    "proximo_plano": "O que mudar no próximo jogo para criar/defender melhor",
    "substituicoes": "Se as trocas deram certo / foram na hora certa",
    "sub_faltou": "Quem deveria ter saído, troca que não foi feita, quem você tiraria",
    "intervalo": "O que corrigir/falar no intervalo",
    "estatistica": "Um número específico (passes, chutes, posse, faltas, escanteios…) ou ranking por jogador",
    "formacao": "Esquema, desenho tático, formação",
    "calendario": "Quando é o próximo jogo / calendário",
    "veredito": "Continuação: detalhe isso, explique melhor, dê um veredito, e o outro time?",
    # rodada 27o
    "jogador_melhorar": "O que um jogador poderia ter feito melhor / onde errou",
    "jogador_gols": "Por que/como um jogador marcou (tantos) gols",
    "anular_jogador": "Como anular/parar/marcar um jogador",
    "comparar_jogadores": "Comparar dois jogadores no jogo",
    "resultado": "Quem ganhou, placar final, campeão, pênaltis",
    "ajuste_tatico": "Mudança tática num momento (2º tempo, prorrogação, depois do gol)",
    "erros_chance": "Quais erros (perdas de bola, passes errados) viraram chance/gol do adversário",
    # rodada 27q — banco de perguntas do usuário
    "criacao": "Como um time criou as chances: corredores, tipo de jogada, quem criou",
    "posse_construcao": "Posse, saída de bola, circulação, progressão e quem organizou",
    "transicao": "Contra-ataques e transições: quem aproveitou as perdas e quem se reorganizou",
    "pressao": "Pressão, marcação alta e recuperação de bola",
    "meio_campo": "Meio-campo, duelos, segundas bolas e disputa territorial",
    "finalizacao": "Eficiência, qualidade e volume das finalizações; chances desperdiçadas",
    "goleiro": "Desempenho dos goleiros e gols evitados",
    "bola_parada": "Escanteios, faltas e bolas paradas (atacar e defender)",
    "gestao_placar": "Gestão do placar: como cada time jogou na frente/atrás e por período",
    "comparar_times": "Qual time foi superior e no quê; comparação entre as equipes",
    "escolha_jogadores": "Quem deveria jogar mais/menos, combinações, ranking de jogadores para uma função",
    "alvo_jogador": "Qual jogador do rival é mais vulnerável / qual confronto provocar",
    "dados_limites": "O que os dados permitem ou não concluir; o que falta medir",
}

SEED: List[Tuple[str, str]] = [
    # gols
    ("quem fez o gol", "gols"), ("quem fez o gol e em que minuto da partida", "gols"), ("quem marcou", "gols"),
    ("em que minuto saiu o gol", "gols"), ("quem marcou os gols do jogo", "gols"), ("como foi o gol", "gols"),
    ("quem fez os gols", "gols"), ("minuto do primeiro gol", "gols"), ("quem deu a assistência do gol", "gols"),
    ("qual foi o autor do gol", "gols"), ("quando foi o gol", "gols"), ("quem abriu o placar", "gols"),
    ("gols da partida", "gols"), ("quem empatou", "gols"), ("quem fez o gol da vitória", "gols"),
    # jogador
    ("como jogou aranda", "jogador"), ("o alexander barboza jogou bem", "jogador"), ("como foi o vitor roque", "jogador"),
    ("fulano jogou bem?", "jogador"), ("como foi a atuação do goleiro", "jogador"), ("o que o meia fez no jogo", "jogador"),
    ("analise o jogo do camisa 10", "jogador"), ("o pedro foi bem?", "jogador"), ("como foi o lateral esquerdo", "jogador"),
    ("avalie a partida do zagueiro", "jogador"), ("o atacante jogou mal?", "jogador"), ("como foi o desempenho do arrascaeta", "jogador"),
    ("estevao jogou bem hoje", "jogador"), ("o que achou da atuacao do volante", "jogador"),
    # melhor
    ("quem foi o melhor em campo", "melhor"), ("quem foi o craque do jogo", "melhor"), ("melhor jogador da partida", "melhor"),
    ("quem jogou melhor", "melhor"), ("destaque do jogo", "melhor"), ("quem foi o pior em campo", "melhor"),
    ("quem se destacou", "melhor"), ("melhor do palmeiras", "melhor"),
    # cenario
    ("como foi o jogo", "cenario"), ("faça uma análise geral da partida", "cenario"), ("resumo do jogo", "cenario"),
    ("o que aconteceu no jogo", "cenario"), ("me explique a partida", "cenario"), ("panorama do jogo", "cenario"),
    ("analise completa do jogo", "cenario"), ("como foi a partida", "cenario"), ("leitura geral do jogo", "cenario"),
    ("conte como foi o jogo", "cenario"), ("palmeiras x estudiantes como foi", "cenario"),
    # porque_resultado
    ("por que o palmeiras venceu", "porque_resultado"), ("porque o palmeiras fez o gol", "porque_resultado"),
    ("por que perdeu", "porque_resultado"), ("o que decidiu o jogo", "porque_resultado"),
    ("por que o time venceu ou perdeu", "porque_resultado"), ("o que fez a diferença", "porque_resultado"),
    ("por que empatou", "porque_resultado"), ("como o time conseguiu ganhar", "porque_resultado"),
    ("explique a vitória", "porque_resultado"), ("motivo da derrota", "porque_resultado"),
    ("porque o time virou", "porque_resultado"), ("o que levou ao resultado", "porque_resultado"),
    # erros_time
    ("o que o estudiantes errou", "erros_time"), ("onde o estudiantes deveria ter ido melhor", "erros_time"),
    ("onde o time falhou", "erros_time"), ("quais foram os erros do time", "erros_time"),
    ("qual foi o principal ponto fraco do palmeiras", "erros_time"), ("o que deu errado para o time", "erros_time"),
    ("em que o time foi mal", "erros_time"), ("o que o perdedor fez de errado", "erros_time"),
    ("onde o time precisa melhorar", "erros_time"), ("quais falhas o time cometeu", "erros_time"),
    ("onde o esztudiantes deveria ter ido melhor", "erros_time"), ("o que faltou para o time", "erros_time"),
    # defesa_fragil
    ("onde o palmeiras marcava pior", "defesa_fragil"), ("por onde o time sofria mais", "defesa_fragil"),
    ("onde a defesa falhou", "defesa_fragil"), ("qual lado a defesa sofreu mais", "defesa_fragil"),
    ("por onde o adversario atacava", "defesa_fragil"), ("onde o time defendeu mal", "defesa_fragil"),
    ("qual setor da defesa foi pior", "defesa_fragil"), ("onde estava a fragilidade defensiva", "defesa_fragil"),
    ("de onde saíam as chances do rival", "defesa_fragil"), ("o time marcava mal por qual lado", "defesa_fragil"),
    # explorar
    ("como isso poderia ter sido explorado", "explorar"), ("onde o estudiantes deveria ter explorado mais", "explorar"),
    ("como explorar o palmeiras", "explorar"), ("onde atacar esse time", "explorar"), ("como vencer esse adversario", "explorar"),
    ("quais as brechas do rival", "explorar"), ("onde eu atacaria", "explorar"), ("como bater esse time", "explorar"),
    ("o que poderia ser explorado nos erros do adversario", "explorar"), ("como neutralizar o rival", "explorar"),
    # tecnico
    ("o que o abel ferreira fez de diferente", "tecnico"), ("o abel ferreira errou em que", "tecnico"),
    ("o técnico errou", "tecnico"), ("o que o treinador deveria ter feito", "tecnico"), ("o técnico acertou", "tecnico"),
    ("como o treinador armou o time", "tecnico"), ("nessa partida o técnico errou em que", "tecnico"),
    ("o que o treinador mudou", "tecnico"), ("avalie o trabalho do técnico", "tecnico"),
    ("a estratégia do treinador funcionou", "tecnico"), ("o que o abel fez de diverente", "tecnico"),
    # proximo_plano
    ("no proximo jogo o que voce mudaria para o palmeiras criar mais", "proximo_plano"),
    ("o que mudar para o próximo jogo", "proximo_plano"), ("como o time pode criar mais chances", "proximo_plano"),
    ("o que fazer para melhorar no proximo jogo", "proximo_plano"), ("que ajustes fazer para a proxima partida", "proximo_plano"),
    ("como corrigir a defesa para o proximo jogo", "proximo_plano"), ("o que você mudaria no time", "proximo_plano"),
    ("plano para o próximo jogo", "proximo_plano"),
    # substituicoes
    ("as trocas deram certo", "substituicoes"), ("o palmeiras deveria ter trocado antes", "substituicoes"),
    ("as substituições funcionaram", "substituicoes"), ("as mexidas melhoraram o time", "substituicoes"),
    ("qual o impacto das substituições", "substituicoes"), ("a troca no intervalo ajudou", "substituicoes"),
    # sub_faltou
    ("o abel ferreira poderia ter substituido alguem e nao o fez", "sub_faltou"),
    ("nesse jogo quem voce substituiria primeiro no estudiantes", "sub_faltou"), ("quem deveria ter saido", "sub_faltou"),
    ("quem você tiraria do time", "sub_faltou"), ("faltou alguma troca", "sub_faltou"), ("quem pedia substituição", "sub_faltou"),
    ("quem deveria ter sido substituído antes", "sub_faltou"), ("o técnico demorou a mexer", "sub_faltou"),
    # intervalo
    ("onde o estudiantes deveria prestar maior atenção no intervalo", "intervalo"), ("o que falar no intervalo", "intervalo"),
    ("o que corrigir no intervalo", "intervalo"), ("o que mudar para o segundo tempo", "intervalo"),
    ("como foi o primeiro tempo", "intervalo"), ("ajustes do intervalo", "intervalo"),
    # estatistica
    ("quem mais errou passes", "estatistica"), ("quem mais criou perigo", "estatistica"), ("quantos escanteios", "estatistica"),
    ("quem finalizou mais", "estatistica"), ("posse de bola", "estatistica"), ("quantas faltas", "estatistica"),
    ("quem teve mais xg", "estatistica"), ("quem mais desarmou", "estatistica"), ("quantos chutes no gol", "estatistica"),
    ("quem mais driblou", "estatistica"), ("precisão de passe", "estatistica"), ("quantos cartões", "estatistica"),
    ("quem ganhou mais duelos", "estatistica"), ("bolas longas certas", "estatistica"), ("cruzamentos certos", "estatistica"),
    # formacao
    ("qual foi o esquema tatico", "formacao"), ("como o 4-3-3 enfrentou o 3-5-2", "formacao"), ("formação dos times", "formacao"),
    ("qual o defeito do esquema do rival", "formacao"), ("desenho tático do palmeiras", "formacao"),
    ("como explorar o 3-5-2", "formacao"), ("o sistema 4-4-2 funcionou", "formacao"),
    # calendario
    ("quando é o próximo jogo", "calendario"), ("proximos jogos do palmeiras", "calendario"), ("contra quem joga depois", "calendario"),
    ("qual o próximo adversário", "calendario"), ("calendario do time", "calendario"),
    # veredito / continuação
    ("detalhe isso em palavras então, de um veredito", "veredito"), ("explique melhor", "veredito"), ("de um veredito", "veredito"),
    ("resuma isso", "veredito"), ("e o outro time?", "veredito"), ("por quê?", "veredito"), ("aprofunde isso", "veredito"),
    ("fale mais sobre isso", "veredito"), ("conclusão?", "veredito"), ("e então, qual a conclusão", "veredito"),
    ("explica em palavras", "veredito"), ("traduz isso", "veredito"),
]


def fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9\- ]+", " ", t)


def features(text: str) -> List[str]:
    """Palavras, pares de palavras e pedaços de 4 letras (tolerância a erro de digitação)."""
    words = [w for w in fold(text).split() if w]
    out = [f"w:{w}" for w in words]
    out += [f"b:{a}_{b}" for a, b in zip(words, words[1:])]
    for w in words:
        if len(w) >= 4:
            p = f"<{w}>"
            out += [f"c:{p[i:i + 4]}" for i in range(len(p) - 3)]
    return out


class NaiveBayes:
    def __init__(self, alpha: float = 0.5):
        self.alpha = alpha
        self.prior: Dict[str, float] = {}
        self.counts: Dict[str, Counter] = {}
        self.totals: Dict[str, int] = {}
        self.vocab: set = set()

    def fit(self, data: Sequence[Tuple[str, str]]) -> "NaiveBayes":
        by = defaultdict(Counter)
        n = Counter()
        for q, y in data:
            by[y].update(features(q))
            n[y] += 1
        N = sum(n.values()) or 1
        self.prior = {y: math.log(n[y] / N) for y in n}
        self.counts = dict(by)
        self.totals = {y: sum(c.values()) for y, c in by.items()}
        self.vocab = set().union(*[set(c) for c in by.values()]) if by else set()
        return self

    def scores(self, q: str) -> Dict[str, float]:
        fs = [f for f in features(q) if f in self.vocab]
        V = len(self.vocab) or 1
        out = {}
        for y in self.prior:
            c, tot = self.counts[y], self.totals[y]
            out[y] = self.prior[y] + sum(math.log((c.get(f, 0) + self.alpha) / (tot + self.alpha * V)) for f in fs)
        return out

    def predict(self, q: str) -> Tuple[str, float, Dict[str, float]]:
        sc = self.scores(q)
        if not sc:
            return "", 0.0, {}
        mx = max(sc.values())
        ex = {y: math.exp(v - mx) for y, v in sc.items()}
        tot = sum(ex.values())
        probs = {y: v / tot for y, v in ex.items()}
        best = max(probs, key=probs.get)
        return best, probs[best], probs

    def top_features(self, y: str, k: int = 8) -> List[str]:
        if y not in self.counts:
            return []
        other = Counter()
        for z, c in self.counts.items():
            if z != y:
                other.update(c)
        tot_o = sum(other.values()) or 1
        c, tot = self.counts[y], self.totals[y] or 1
        ratio = {f: (c[f] / tot) / ((other.get(f, 0) + 1) / tot_o) for f in c if f.startswith(("w:", "b:"))}
        return [f.split(":", 1)[1].replace("_", " ") for f, _ in sorted(ratio.items(), key=lambda kv: -kv[1])[:k]]

    def to_dict(self) -> Dict[str, Any]:
        return {"alpha": self.alpha, "prior": self.prior, "counts": {y: dict(c) for y, c in self.counts.items()}}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "NaiveBayes":
        m = cls(d.get("alpha", .5))
        m.prior = d["prior"]
        m.counts = {y: Counter(c) for y, c in d["counts"].items()}
        m.totals = {y: sum(c.values()) for y, c in m.counts.items()}
        m.vocab = set().union(*[set(c) for c in m.counts.values()]) if m.counts else set()
        return m


def user_examples() -> List[Tuple[str, str]]:
    out = []
    try:
        for ln in EXAMPLES_PATH.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("pergunta") and r.get("intencao") in INTENTS:
                out.append((str(r["pergunta"]), str(r["intencao"])))
    except OSError:
        pass
    return out


def add_example(question: str, intent: str) -> None:
    """Ensina uma pergunta (Bastidores ou 👎 com 'era outra coisa')."""
    if intent not in INTENTS or not str(question).strip():
        return
    EXAMPLES_PATH.parent.mkdir(parents=True, exist_ok=True)
    with EXAMPLES_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"pergunta": str(question)[:300], "intencao": intent,
                             "quando": time.strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False) + "\n")


def dataset() -> List[Tuple[str, str]]:
    """Rodada 27o: ~4.500 perguntas geradas pela gramática (intent_data) + os exemplos escritos + os ensinados."""
    from src.intelligence.lab_ai.intent_data import generate

    from src.intelligence.lab_ai.intent_bank import split

    return generate() + list(SEED) + split()[0] + user_examples()


def train(alphas: Sequence[float] = (0.1, 0.25, 0.5, 1.0), val_frac: float = 0.2, seed: int = 11) -> Dict[str, Any]:
    data = dataset()
    by = defaultdict(list)
    for q, y in data:
        by[y].append((q, y))
    rng = random.Random(seed)
    tr, va = [], []
    for y, rows in by.items():                    # separação estratificada: toda intenção tem exemplos na prova
        rows = rows[:]
        rng.shuffle(rows)
        k = max(1, int(round(len(rows) * val_frac))) if len(rows) >= 3 else 0
        va += rows[:k]
        tr += rows[k:]
    grid = []
    for a in alphas:
        m = NaiveBayes(a).fit(tr)
        acc_tr = sum(m.predict(q)[0] == y for q, y in tr) / max(len(tr), 1)
        acc_va = sum(m.predict(q)[0] == y for q, y in va) / max(len(va), 1)
        grid.append({"alpha": a, "acerto_treino": round(acc_tr, 3), "acerto_validacao": round(acc_va, 3)})
    best = max(grid, key=lambda g: (g["acerto_validacao"], -abs(g["alpha"] - .5)))
    m = NaiveBayes(best["alpha"]).fit(tr)
    labels = sorted(INTENTS)
    conf = {y: Counter() for y in labels}
    errors = []
    for q, y in va:
        p = m.predict(q)[0]
        conf.setdefault(y, Counter())[p] += 1
        if p != y:
            errors.append({"pergunta": q, "certo": y, "previsto": p})
    final = NaiveBayes(best["alpha"]).fit(tr + va)        # campeão com tudo, depois de escolher α
    from src.intelligence.lab_ai.intent_data import REAL_TEST, mask
    from src.intelligence.lab_ai.intent_nn import _REAL_NAMES as _RN

    _rp = [final.predict(mask(q_, _RN["teams"], _RN["players"], _RN["coaches"]))[0] for q_, _ in REAL_TEST]
    acc_real = round(sum(a == y_ for a, (_, y_) in zip(_rp, REAL_TEST)) / len(REAL_TEST), 4)
    erros_real = [{"pergunta": q_, "certo": y_, "previsto": a} for a, (q_, y_) in zip(_rp, REAL_TEST) if a != y_]
    from src.intelligence.lab_ai.intent_bank import split as _bank_split

    _bt = _bank_split()[1]                        # rodada 27q: prova do banco (perguntas do usuário fora do treino)
    _bpp = [final.predict(q_) for q_, _ in _bt]
    _bp = [x[0] for x in _bpp]
    acc_bank = round(sum(a == y_ for a, (_, y_) in zip(_bp, _bt)) / max(len(_bt), 1), 4)
    acc_bank2 = round(sum(y_ in sorted(x[2], key=x[2].get)[-2:] for x, (_, y_) in zip(_bpp, _bt)) / max(len(_bt), 1), 4)
    erros_banco = [{"pergunta": q_, "certo": y_, "previsto": a} for a, (q_, y_) in zip(_bp, _bt) if a != y_]
    prev = info()
    promoted = prev is None or best["acerto_validacao"] >= prev.get("acerto_validacao", 0) - 1e-9 or \
        prev.get("exemplos") != len(data)
    res = {"alpha": best["alpha"], "acerto_treino": best["acerto_treino"], "acerto_validacao": best["acerto_validacao"],
           "exemplos": len(data), "exemplos_seus": len(user_examples()), "intencoes": len(by), "grade": grid,
           "acerto_real": acc_real, "erros_real": erros_real, "acerto_banco": acc_bank,
           "acerto_banco_top2": acc_bank2, "erros_banco": erros_banco[:40], "n_banco": len(_bt), "intencoes_lista": sorted(by),
           "confusao": {y: dict(c) for y, c in conf.items()}, "erros_validacao": errors[:30], "promovido": promoted,
           "quando": time.strftime("%Y-%m-%d %H:%M:%S"),
           "pistas": {y: final.top_features(y, 6) for y in labels if y in final.counts}}
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    if promoted:
        MODEL_PATH.write_text(json.dumps({"info": res, "modelo": final.to_dict()}, ensure_ascii=False), encoding="utf-8")
        _MEMO.clear()
    with HISTORY_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({k: res[k] for k in ("quando", "alpha", "acerto_treino", "acerto_validacao", "exemplos",
                                                 "promovido")}, ensure_ascii=False) + "\n")
    return res


_MEMO: Dict[str, Any] = {}


def info() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(MODEL_PATH.read_text(encoding="utf-8")).get("info")
    except (OSError, ValueError):
        return None


def model() -> NaiveBayes:
    try:
        mt = MODEL_PATH.stat().st_mtime
    except OSError:
        mt = None
    if _MEMO.get("mt") == mt and "m" in _MEMO:
        return _MEMO["m"]
    m = None
    if mt is not None:
        try:
            m = NaiveBayes.from_dict(json.loads(MODEL_PATH.read_text(encoding="utf-8"))["modelo"])
            if set(m.counts) != set(INTENTS):     # rodada 27q: modelo de outra lista de intenções → refaz
                m = None
        except Exception:
            m = None
    if m is None:
        m = NaiveBayes(0.1).fit(dataset())
        try:                                     # grava para as próximas aberturas (o treino completo refaz com a grade)
            MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
            MODEL_PATH.write_text(json.dumps({"info": {"alpha": 0.1, "automatico": True, "exemplos": len(dataset()),
                                                       "intencoes_lista": sorted(INTENTS)}, "modelo": m.to_dict()},
                                             ensure_ascii=False), encoding="utf-8")
            mt = MODEL_PATH.stat().st_mtime
        except OSError:
            pass
    _MEMO.update(mt=mt, m=m)
    return m


def classify(question: str, teams=(), players=(), coaches=()) -> Tuple[str, float, Dict[str, float]]:
    """Rodada 27o: troca os nomes do jogo por marcadores e usa o modelo EM USO — a rede neural campeã quando ela
    acerta mais a prova real que o Naive Bayes; senão o Naive Bayes."""
    from src.intelligence.lab_ai import intent_nn as NN
    from src.intelligence.lab_ai.intent_data import mask

    q = mask(question, teams, players, coaches)
    if in_use() == "rede":
        r = NN.predict(q)
        if r is not None:
            return r
    return model().predict(q)


def in_use() -> str:
    """'rede' ou 'naive_bayes' — quem vai melhor na VALIDAÇÃO (sintética + banco). Rodada 27w: antes era a prova real,
    o que transformava o teste final em critério de escolha; agora ela só é relatada."""
    from src.intelligence.lab_ai import intent_nn as NN

    nn = NN.champion_meta()
    nb = info() or {}
    if nn and NN.selection_score(nn) >= NN.selection_score(nb):
        return "rede"
    return "naive_bayes"


def history(last: int = 30) -> List[Dict[str, Any]]:
    try:
        return [json.loads(x) for x in HISTORY_PATH.read_text(encoding="utf-8").splitlines()[-last:] if x.strip()]
    except OSError:
        return []
