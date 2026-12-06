"""
Rodada 13 — o "cérebro" do laboratório: UMA IA com vários módulos, um botão para treinar tudo e um único lugar
para o 👍/👎 de qualquer análise do app.

Como funciona (linguagem simples):
* Cada análise que aparece na tela (um confronto do pré-jogo, uma resposta do Assistente, uma fraqueza do rival, uma
  indicação do Scout) tem um TIPO (ex.: confronto "drible", resposta "substituição").
* Quando você aprova ou reprova, o cérebro guarda isso numa contagem por tipo (distribuição Beta — "acertos e erros").
* Na próxima vez, os tipos mais aprovados sobem na lista e os reprovados descem (peso entre 0,6 e 1,4). É
  aprendizado por reforço simples: o app aprende o que é útil PARA VOCÊ, sem mudar nenhum número dos jogos.
* "Treinar tudo" roda, em ordem: o seletor de fatos do Assistente (com as avaliações), a rede de perigo (com os
  parâmetros que a própria IA sugere a partir do último treino), e refaz as réguas da base (jogadores, confrontos,
  notas) que todos os módulos usam.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = Path("data/learning")
STATE = ROOT / "brain.json"
LOG = ROOT / "feedback_global.jsonl"
PRIOR = 2.0                     # começa neutro: 2 aprovações e 2 reprovações imaginárias

MODULES = {
    "assistente": "Assistente (respostas do chat)",
    "confrontos": "Pré-jogo — confrontos meu time × rival",
    "fragilidades": "Diagnóstico do rival (onde atacar)",
    "scout": "Scout (indicações de contratação)",
    "relatorio": "Relatório e leitura do jogo",
}


def _load() -> Dict[str, Any]:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"tipos": {}, "treinos": []}


def _save(d: Dict[str, Any]) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE)


def feedback(module: str, kind: str, positive: bool, context: Optional[Dict[str, Any]] = None) -> Dict[str, float]:
    d = _load()
    key = f"{module}:{kind}"
    t = d["tipos"].setdefault(key, {"a": 0, "b": 0})
    t["a" if positive else "b"] += 1
    _save(d)
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "modulo": module,
                                "tipo": kind, "positivo": bool(positive), "contexto": context or {}},
                               ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass
    return {"peso": weight(module, kind)}


def weight(module: str, kind: str) -> float:
    """Média da Beta(a+2, b+2) levada para 0,6–1,4 (1,0 = neutro)."""
    t = _load()["tipos"].get(f"{module}:{kind}") or {"a": 0, "b": 0}
    mean = (t["a"] + PRIOR) / (t["a"] + t["b"] + 2 * PRIOR)
    return round(0.6 + 0.8 * mean, 3)


def table() -> List[Dict[str, Any]]:
    rows = []
    for key, t in sorted(_load()["tipos"].items()):
        mod, kind = key.split(":", 1)
        rows.append({"módulo": MODULES.get(mod, mod), "tipo de análise": kind, "👍": t["a"], "👎": t["b"],
                     "peso atual": weight(mod, kind)})
    return rows


def _mtime(*paths) -> float:
    best = 0.0
    for p in paths:
        p = Path(p)
        try:
            if p.is_dir():
                best = max([best] + [q.stat().st_mtime for q in p.rglob("*") if q.is_file()])
            elif p.exists():
                best = max(best, p.stat().st_mtime)
        except OSError:
            pass
    return best


def recommended_plan() -> List[Dict[str, str]]:
    """Rodada 27w — TREINAMENTO RECOMENDADO: só os módulos que têm dado novo desde o último treino deles.

    * entender a pergunta: perguntas ensinadas / correções ("Era outra coisa?") mais novas que o modelo;
    * seletor de fatos: votos 👍/👎 (com motivo) ou respostas registradas mais novas que o seletor;
    * redação (Kneser-Ney e rede que escreve): respostas aprovadas mais novas que o modelo de linguagem.
    A rede de perigo e as réguas nunca entram aqui (pesadas; ficam na caixa do 'Treinar tudo')."""
    L = Path("data/learning")
    plan = []
    if _mtime(L / "intent_examples.jsonl") > min(_mtime(L / "intent_model.json"), _mtime(L / "intent_nn" / "campea.json")) \
            or not (L / "intent_model.json").exists():
        plan.append({"etapa": "intencoes", "porque": "há perguntas ensinadas/corrigidas que o entendimento ainda não viu"})
    votes = _mtime(L / "feedback.jsonl", L / "feedback_reasons.jsonl", L / "lab_ai_shown.jsonl")
    if votes > _mtime(Path("models/registry/lab_ai")):
        plan.append({"etapa": "seletor", "porque": "há votos 👍/👎 ou respostas novas desde o último treino do seletor"})
    if _mtime(L / "answers.jsonl", L / "feedback.jsonl") > min(_mtime(L / "lm"), _mtime(L / "neural_lm")):
        plan.append({"etapa": "redacao", "porque": "há respostas aprovadas novas para a redação aprender o estilo"})
    return plan


def train_all(db, progress: Optional[Callable[[str], None]] = None, heavy: bool = True,
              only: Optional[set] = None) -> List[Dict[str, Any]]:
    """Treina/atualiza todos os módulos treináveis, um depois do outro. Cada etapa falha sozinha sem parar as outras.
    Rodada 27n: `heavy=False` pula a rede de perigo e as réguas (leem milhões de lances — dezenas de minutos no PC);
    o índice de busca saiu daqui (o processo de fundo refaz 1×/dia)."""
    say = progress or (lambda m: None)
    out: List[Dict[str, Any]] = []

    def step(name: str, fn: Callable[[], str]) -> None:
        t0 = time.time()
        say(f"{name}…")
        try:
            msg = fn()
            out.append({"módulo": name, "resultado": msg, "segundos": round(time.time() - t0, 1), "ok": True})
        except Exception as exc:                       # noqa: BLE001
            out.append({"módulo": name, "resultado": f"não rodou: {exc}", "segundos": round(time.time() - t0, 1),
                        "ok": False})

    def selector() -> str:
        from src.intelligence.lab_ai import trainer as TR
        from src.intelligence.lab_ai.selector import Selector

        sel = Selector()
        sug = TR.suggest_next(sel.meta.get("versions") or [])["sugerido"]      # rodada 27e: pela evolução
        r = TR.train(learning_rate=sug["learning_rate"], l2=sug["l2"], epochs=int(sug["epochs"]),
                     batch=int(sug.get("batch", 256)), patience=int(sug.get("patience", 15)),
                     lr_decay=float(sug.get("lr_decay", 0.0)), seed=int(sug.get("seed", 7)), sel=sel)
        return r.get("reason", "treinado") + (f" ({r['n_perguntas']} perguntas)" if r.get("n_perguntas") else "")

    def danger() -> str:
        from src.intelligence.course import suggest_next_experiment
        from src.machine_learning.model_registry import DangerModelRegistry

        reg = DangerModelRegistry()
        last = (reg.meta.get("versions") or [{}])[-1]
        sug = suggest_next_experiment(last)["sugerido"]
        data = DangerModelRegistry.dataset()
        res = reg.train_round(data, list(sug["hidden"]), learning_rate=float(sug["learning_rate"]),
                              epochs=int(sug["epochs"]), l2=float(sug["l2"]))
        r = res if isinstance(res, dict) else getattr(res, "__dict__", {})
        return (f"parâmetros sugeridos {sug['hidden']} · η {sug['learning_rate']} · λ {sug['l2']} → "
                f"{'PROMOVIDA' if r.get('promoted') else 'rejeitada'}: {r.get('reason', '')}")

    def rulers() -> str:
        from src.intelligence.lab_ai import reference as LR
        from src.squad import matchups as MU

        n1 = len(LR.build(db))
        n2 = len(MU.reference(db, force=True))
        return f"régua dos jogos: {n1} números · régua dos confrontos: {n2} jogadores"

    def language_model() -> str:
        from src.intelligence.lab_ai import lm as LM

        r = LM.train()
        return (f"{'PROMOVIDO' if r['promovido'] else 'mantido'} v{r['versao']:03d} · D {r['D']} · perplexidade de "
                f"validação {r['ppl_validacao']:.1f} ({r['frases_treino'] + r['frases_validacao']} frases, "
                f"{r['respostas_aprovadas']} aprovadas)")

    def neural_language_model() -> str:
        from src.intelligence.lab_ai import neural_lm as NLM

        hp, _why = NLM.suggest_next()
        r = NLM.train(hp)
        return (f"{'PROMOVIDA' if r['promovido'] else 'mantida'} v{r['versao']:03d} · perplexidade neural "
                f"{r['ppl_validacao']:.1f} × Kneser-Ney {r['ppl_kn_validacao']:.1f} · em uso no redator: "
                f"{'rede neural' if r['melhor_que_kn'] else 'Kneser-Ney'}")

    def intents() -> str:
        from src.intelligence.lab_ai import intent as INTENT

        r = INTENT.train()
        return (f"{'PROMOVIDO' if r['promovido'] else 'mantido'} · acerto na prova {100 * r['acerto_validacao']:.0f}% "
                f"({r['exemplos']} exemplos, {r['exemplos_seus']} ensinados por você) · α {r['alpha']}")

    def intents_nn() -> str:
        from src.intelligence.lab_ai import intent_nn as NN

        sug = NN.suggest_next()
        r = NN.train_once(sug["params"])
        return (f"{'PROMOVIDA' if r['promovida'] else 'mantida a anterior'} (escolha pela validação) · validação "
                f"{100 * (r['acerto_validacao'] or 0):.0f}% · banco top-2 {100 * (r.get('acerto_banco_top2') or 0):.0f}% · "
                f"prova real intocada {100 * (r['acerto_real'] or 0):.0f}% · camadas {r['params']['camadas']}")

    def answers_check() -> str:
        from src.intelligence.lab_ai import benchmark as BM

        r = BM.run_all(verbose=False)
        bad = [c["pergunta"] for c in r["atletico_boca"]["casos"] + r["ampla"]["casos"] if c["falhas"]]
        return (f"{r['aprovadas']}/{r['total']} respostas aprovadas na prova fixa"
                + (" — atenção: " + "; ".join(bad[:3]) if bad else " — nenhuma resposta piorou"))

    want = (lambda k: True) if only is None else (lambda k: k in only)
    if want("intencoes"):
        step("Assistente — entender a pergunta (Naive Bayes, comparação)", intents)
        step("Assistente — entender a pergunta (rede neural, parâmetros sugeridos pela IA)", intents_nn)
    if want("redacao"):
        step("Assistente — modelo de linguagem (redação)", language_model)
        step("Assistente — IA generativa neural (rede que escreve)", neural_language_model)
    if want("seletor"):
        step("Assistente — seletor de fatos (👍/👎)", selector)
    step("Prova fixa de respostas (114 casos — confere se nada piorou)", answers_check)
    if heavy and only is None:
        step("Rede de perigo (parâmetros sugeridos pela própria IA)", danger)
        step("Réguas da base (jogos e confrontos)", rulers)
    d = _load()
    d["treinos"] = (d.get("treinos") or [])[-19:] + [{"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                      "etapas": out}]
    _save(d)
    return out


# ------------------------------------------------------------------------------------------------- treino em segundo plano
STATUS_PATH = Path("data/learning/train_all_status.json")
_JOB: Dict[str, Any] = {"thread": None}


def train_status() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(STATUS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_status(d: Dict[str, Any]) -> None:
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, default=str), encoding="utf-8")
    from src.intelligence.lab_ai.intent_nn import _replace     # rodada 27o: "Acesso negado" no Windows → tenta de novo

    _replace(tmp, STATUS_PATH)


def start_background(db, heavy: bool = False, only: Optional[set] = None) -> bool:
    """Rodada 27n: "Treinar tudo" roda numa thread — a tela continua usável e mostra o andamento (antes travava minutos)."""
    import threading

    t = _JOB.get("thread")
    if t is not None and t.is_alive():
        return False
    t0 = time.time()
    st = {"estado": "rodando", "inicio": datetime.now(timezone.utc).isoformat(timespec="seconds"), "passos": [],
          "pesado": heavy, "atual": "começando"}
    _write_status(st)

    def say(m: str) -> None:
        st["atual"] = m
        st["segundos"] = round(time.time() - t0, 1)
        _write_status(st)

    def run() -> None:
        try:
            res = train_all(db, progress=say, heavy=heavy, only=only)
            st.update(estado="pronto", resultado=res, atual="", segundos=round(time.time() - t0, 1))
        except Exception as exc:                        # noqa: BLE001
            st.update(estado="erro", erro=f"{type(exc).__name__}: {exc}")
        _write_status(st)

    th = threading.Thread(target=run, name="til-treino-tudo", daemon=True)
    _JOB["thread"] = th
    th.start()
    return True
