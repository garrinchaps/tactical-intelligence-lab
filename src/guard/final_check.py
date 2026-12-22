"""TIL-AI-091 / TIL-AI-092 — conferência do TEXTO FINAL, o mesmo que a tela mostra.

No Assistente o texto do analista clássico é conferido por `present()`, mas depois pode ser trocado pelo cérebro,
pelo raciocínio, pelo roteador, pelo motor do laboratório, pelo juiz (2ª leitura), pela deduplicação, pela redação
(voice) e pela limpeza (clean). Toda troca invalida a conferência anterior: `finalize()` roda POR ÚLTIMO, sobre a
string exata que vai para a tela e para o histórico, contra as evidências do analista + os dados do jogo que os
motores do laboratório leem (`game_evidence`).

Política (a mesma para Assistente, Analista e API):
- texto que NÃO foi trocado por motor (analista clássico): todo número sem origem tira a frase (como `present`);
- texto trocado por motor do laboratório:
    · número que existe nos dados mas noutra MÉTRICA (18 passes ≠ 18 finalizações; 70% de passe ≠ 70% de posse)
      → a frase sai e o estado vira "degradado" (bloqueio duro);
    · inteiro sem origem (contagem inventada) → a frase sai, "degradado";
    · decimal/percentual sem origem e SEM conflito de métrica (índice, razão ou soma de vários lances que o motor
      calculou e o verificador não sabe refazer) → fica no texto, com selo visível "parcial" — nunca "conferido";
- o verificador quebrou (exceção) → todas as frases com número saem e aparece o aviso (estado "falhou");
- sem nenhuma evidência → "sem_evidencia" (números sem origem já saíram).
Nenhum motor se dá selo sozinho: o estado sai só daqui (ou de `present`, para o texto do analista).

Estados: nao_aplicavel · sem_evidencia · conferido · parcial · degradado · falhou.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple

STATES = ("nao_aplicavel", "sem_evidencia", "conferido", "parcial", "degradado", "falhou")

FAIL_NOTICE = ("⚠️ **A conferência automática dos números falhou nesta resposta.** Para não mostrar número sem "
               "conferência, as frases com números foram retiradas — veja os números na página do jogo.")

CAPTIONS = {
    "sem_evidencia": "ℹ️ Esta resposta não tem dados da partida por trás; números sem origem foram retirados do texto.",
    "parcial": "📐 Alguns números são cálculos do analista (índices, razões ou somas de vários lances) que o "
               "verificador não refaz sozinho — trate-os como estimativa calculada, não como dado conferido.",
    "degradado": "⚠️ O verificador retirou trecho(s) com número que não bate com a métrica dos dados desta partida.",
    "falhou": "⚠️ A conferência automática dos números falhou nesta resposta — as frases com números foram retiradas.",
}


def sha(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------------------------- evidência do jogo
def game_evidence(g) -> Dict[str, Any]:
    """Os dados do jogo que os motores do laboratório leem (objeto `Game` do raciocínio), em forma de evidência.

    Além da tabela métrica → time, vai a visão time → métrica (para a % de duas contagens do MESMO time ser refeita:
    2 gols ÷ 16 finalizações = 12%)."""
    import pandas as pd

    def _num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def _flat(e):
        return {k: v for k, v in (e or {}).items() if _num(v) or isinstance(v, str)}

    def _rows(df, numeric_only=False):
        if df is None or not hasattr(df, "to_dict") or getattr(df, "empty", True):
            return []
        d = df.select_dtypes("number") if numeric_only else df
        out = []
        for r in d.to_dict("records"):
            out.append({k: v for k, v in r.items() if _num(v) or (isinstance(v, str) and len(v) <= 80)})
        return out

    T = getattr(g, "T", {}) or {}
    by_team: Dict[str, Dict[str, float]] = {}
    for key, d in T.items():
        for team, v in (d or {}).items():
            if _num(v):
                by_team.setdefault(str(team), {})[key] = v
    for team, d in by_team.items():
        goals = g.goals(team) if hasattr(g, "goals") else None
        if _num(goals):
            d["goals"] = goals
    ev: Dict[str, Any] = {"T": T, "pct": getattr(g, "pct", {}) or {}, "times": by_team,
                          "score": [getattr(g, "hs", None), getattr(g, "as_", None)],
                          "timeline": [_flat(e) for e in (getattr(g, "timeline", None) or [])],
                          "box_goals": [_flat(e) for e in (getattr(g, "box_goals", None) or [])],
                          "players": _rows(getattr(g, "players", None)),
                          "shots": _rows(getattr(g, "shots", None))}
    lu = getattr(g, "lineups", None)
    if lu is not None and hasattr(lu, "columns") and "formation" in lu.columns:
        ev["formations"] = " ".join(pd.Series(lu["formation"]).dropna().astype(str).unique())
    return ev


def merged_evidence(res: Dict[str, Any], extra: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    base = res.get("evidence") or {}
    if not extra:
        return base
    if not base:
        return {"jogo": extra}
    return {**base, "jogo": extra}


# ------------------------------------------------------------------------------------------------- conferência
def _strip_numeric(text: str) -> str:
    """Tira toda frase / linha de tabela com algarismo (fallback seguro quando o verificador quebra)."""
    from src.guard.present import _segments

    keep = [True] * len(text)
    for s, e, is_row in _segments(text):
        if re.search(r"\d", text[s:e]):
            if is_row and text[e:e + 1] == "\n":
                e += 1
            for x in range(s, e):
                keep[x] = False
    out = "".join(ch for ch, k in zip(text, keep) if k)
    out = re.sub(r"[ \t]+\n", "\n", out)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def _drop_segments(text: str, starts: List[int]) -> Tuple[str, int]:
    from src.guard.present import _segments

    segs = _segments(text)
    drop = {k for k, (s, e, _) in enumerate(segs) for b in starts if s <= b < e}
    keep = [True] * len(text)
    for k in drop:
        s, e, is_row = segs[k]
        if is_row and text[e:e + 1] == "\n":
            e += 1
        for x in range(s, e):
            keep[x] = False
    out = "".join(ch for ch, k in zip(text, keep) if k)
    out = re.sub(r"[ \t]+\n", "\n", out)
    return re.sub(r"\n{3,}", "\n\n", out).strip(), len(drop)


def check_text(text: str, evidence: Dict[str, Any], engine_text: bool) -> Tuple[str, Dict[str, Any]]:
    """(texto que pode ir para a tela, resumo). Ver a política no topo do módulo."""
    from src.guard.present import _is_year
    from src.reports.report_builder import NumericHallucinationGuard as G

    items = [i for i in G.classify_numbers(text, evidence or {}) if not _is_year(i, text)]
    bad = [i for i in items if i["classe"] == "NÃO RASTREÁVEL"]
    hard, soft = [], []
    for i in bad:
        m = i["mention"]
        # decimal de motor sem origem na família é "não refeito" mesmo que o VALOR exista noutra métrica: com
        # mil fatos entre 0 e 1, a coincidência de 2 casas é quase certa (soma de xG 0,93 × um 0,93 qualquer);
        # ele nunca vira "conferido". Inteiro e % com métrica trocada são bloqueio duro.
        integer_like = m.is_integer or m.unit == "%"
        if not engine_text or (m.is_integer and m.unit != "%") or (i.get("conflito_familia") and integer_like):
            hard.append(i)
        else:
            soft.append(i)
    out, n_drop = _drop_segments(text, [i["start"] for i in hard])
    summary = {"numeros": len(items), "exato": sum(i["classe"] == "EXATO" for i in items),
               "derivado": sum(i["classe"] in ("DERIVADO", "CONSTANTE") for i in items),
               "sem_origem": len(bad), "bloqueados": len(hard), "conflito_metrica": sum(bool(i.get("conflito_familia"))
                                                                                         for i in hard),
               "nao_refeitos": [i["numero"] for i in soft], "ocultadas": n_drop,
               "linhas": [{"número": i["numero"], "classe": i["classe"], "família": i.get("familia"),
                           "como foi conferido": i["explicacao"]} for i in items]}
    return out, summary


def finalize(res: Dict[str, Any], extra_evidence: Optional[Dict[str, Any]] = None,
             engine_text: Optional[bool] = None, reason: str = "") -> Dict[str, Any]:
    """Último passo antes da tela. `res["report_markdown"]` sai exatamente como será exibido; `report_final` e
    `report_final_sha` guardam a mesma string; `report_pre_final` guarda o texto que chegou aqui; `guard_motivo`
    diz o porquê do estado."""
    if not res:
        return res
    from src.guard.present import is_fixed_scope_text

    text = res.get("report_markdown") or ""
    res["report_pre_final"] = text
    engine_text = bool(engine_text)           # sem informação = política estrita (todo número sem origem sai)
    if is_fixed_scope_text(res):
        status, out, summary, motivo = "nao_aplicavel", text, {}, "texto fixo de interface (sem análise)"
    else:
        ev = merged_evidence(res, extra_evidence)
        try:
            out, summary = check_text(text, ev, engine_text)
        except Exception as exc:                          # noqa: BLE001 — falha FECHADA: nada de número sem conferência
            res["guard_erro"] = f"{type(exc).__name__}: {exc}"[:200]
            _log_failure(res["guard_erro"])
            out = (_strip_numeric(text) + "\n\n" + FAIL_NOTICE).strip()
            status, summary, motivo = "falhou", {}, "o verificador quebrou: frases com número retiradas"
        else:
            if not ev:
                status, motivo = "sem_evidencia", "sem dados da partida por trás; números sem origem retirados"
            elif engine_text and summary["bloqueados"]:
                status = "degradado"
                motivo = (f"{summary['bloqueados']} número(s) sem origem ou em métrica errada "
                          f"({summary['conflito_metrica']} de métrica trocada); {summary['ocultadas']} trecho(s) retirados")
            elif summary["nao_refeitos"]:
                status = "parcial"
                motivo = f"{len(summary['nao_refeitos'])} número(s) calculado(s) pelo motor que o verificador não refaz"
            else:
                status = "conferido"
                motivo = "todos os números do texto final batem com os dados (valor e métrica)"
    if res.get("guard_status") == "falhou" and status not in ("falhou", "nao_aplicavel"):
        # o verificador do analista quebrou antes: o texto final foi conferido agora, mas a falha fica registrada
        motivo += " · a 1ª conferência (analista) tinha falhado"
    if reason:
        motivo = f"{reason} — {motivo}"
    res["report_markdown"] = out
    res["report_final"] = out
    res["report_final_sha"] = sha(out)
    res["guard_status"] = status
    res["guard_motivo"] = motivo
    res["guard_final"] = summary
    return res


def _log_failure(msg: str) -> None:
    """Só o tipo e a mensagem do erro — nunca a pergunta nem a resposta."""
    try:
        from pathlib import Path

        Path("data").mkdir(exist_ok=True)
        with open("data/erros_tela.log", "a", encoding="utf-8") as fh:
            fh.write(f"--- verificador do texto final falhou: {msg}\n")
    except Exception:                                     # noqa: BLE001
        pass


# --------------------------------------------------------------------------------------------- redação (voice)
def claims(text: str) -> List[Tuple[str, Optional[str]]]:
    """Pares (número, métrica do texto em volta) — a redação nova só entra se TODOS os pares forem iguais."""
    from src.guard import families as FAM
    from src.guard.extractor import NumericExtractor
    from src.reports.report_builder import NumericHallucinationGuard as G

    count_rx = re.compile(rf"^\s*(?:\*\*)?\s*(?:[\wÀ-ÿ]+\s+){{0,2}}?(?P<noun>{G.COUNT_NOUNS})", re.IGNORECASE)
    out = []
    for m in NumericExtractor.extract(text or ""):
        after = text[m.end:m.end + 40]
        fam = None
        cm = count_rx.match(after) if m.unit != "%" else None
        if cm:
            w = re.match(r"[\wÀ-ÿ]+", after[cm.start("noun"):])
            fam = G.metric_family(w.group(0) if w else "") or (w.group(0).lower() if w else None)
        fam = fam or FAM.detect(text, m.start, m.end, m.unit) or (m.unit or None)
        out.append((m.raw, fam))
    return sorted(out, key=lambda x: (x[0], x[1] or ""))


def same_claims(before: str, after: str) -> bool:
    return claims(before) == claims(after)
