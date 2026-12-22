"""Rodada 29 — arquivo PÚBLICO da vitrine (`public/vitrine_publica.json`).

A vitrine (site aberto sem login, `TIL_VITRINE=1`) não pode abrir a base privada: ela tem FotMob, ESPN e
Transfermarkt (uso pessoal, sem redistribuição — `docs/LICENCAS.md`). Por isso a vitrine lê só este arquivo pequeno:

* **cobertura** — CONTAGENS agregadas por fonte e por competição (quantos registros de partida, quantos com lances,
  com estatísticas, só placar; data da última partida). Contagem é um fato sobre a nossa base, não redistribui
  nenhum dado das partidas: nada de times, placares, jogadores ou números de jogo vindos de fonte barrada;
* **demonstração** — resultados de partidas SOMENTE de fontes ALLOW/ALLOW_WITH_ATTRIBUTION da `license_policy`
  (openfootball, intl — CC0; Wyscout — CC BY 4.0, com crédito). Fonte HOLD/EXCLUDE/desconhecida nunca entra.

`sanitize()` é aplicado ao GERAR e de novo ao LER (defesa em profundidade): mesmo um arquivo editado à mão com uma
partida da ESPN não mostra essa partida. Arquivo ausente ou inválido = a vitrine diz que as contagens ainda não foram
publicadas (nunca inventa número).

Uso (no PC, app fechado, ou no robô do site):
    python -m src.tools.vitrine_publica                       # base padrão → public/vitrine_publica.json
    python -m src.tools.vitrine_publica --base X.db --saida Y.json --demo 40
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.data_hub import license_policy as lic

DEFAULT_OUT = Path("public/vitrine_publica.json")
SCHEMA = 1
MAX_COMP = 60
MAX_DEMO = 60
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def path() -> Path:
    return Path(os.getenv("TIL_VITRINE_ARQUIVO", "") or DEFAULT_OUT)


# ------------------------------------------------------------------ saneamento (gerar e ler)
def _int(v) -> Optional[int]:
    try:
        if isinstance(v, bool):
            return None
        n = int(v)
        return n if n >= 0 else None
    except (TypeError, ValueError):
        return None


def _txt(v, n: int = 80) -> str:
    s = re.sub(r"[\x00-\x1f<>]", "", str(v or "")).strip()
    return s[:n]


def _date(v) -> Optional[str]:
    s = str(v or "")[:10]
    return s if _DATE.match(s) else None


NOT_REAL = {"simulated", "upload"}           # auditoria r29: nunca contam como base real na vitrine


def _src(v) -> str:
    return re.sub(r"[^a-z0-9_]", "", str(v or "").strip().lower())[:40]


def is_public_source(source) -> bool:
    """Só ALLOW/ATTRIB da política. Independe de `TIL_API_FONTES` (a vitrine nunca é a API privada do dono)."""
    return lic.level(_src(source)) in lic.PUBLIC


def sanitize(payload: Any) -> Optional[Dict[str, Any]]:
    """Mantém só os campos conhecidos, com o tipo certo. None = arquivo inválido (a vitrine trata como ausente)."""
    if not isinstance(payload, dict) or _int(payload.get("versao")) != SCHEMA:
        return None
    cov_in = payload.get("cobertura") if isinstance(payload.get("cobertura"), dict) else {}
    cov: Dict[str, Any] = {k: _int(cov_in.get(k)) for k in ("total_registros", "com_lances", "com_estatisticas",
                                                             "so_placar")}
    fontes = []
    for r in (cov_in.get("por_fonte") or [])[:40]:
        if isinstance(r, dict) and _src(r.get("fonte")) and _src(r.get("fonte")) not in NOT_REAL \
                and _int(r.get("registros")) is not None:
            fontes.append({"fonte": _src(r.get("fonte")), "registros": _int(r.get("registros")),
                           "ultima": _date(r.get("ultima"))})
    comps = []
    for r in (cov_in.get("por_competicao") or [])[:MAX_COMP]:
        if not isinstance(r, dict) or not _txt(r.get("competicao")) or _int(r.get("registros")) is None:
            continue
        comps.append({"competicao": _txt(r.get("competicao")), "registros": _int(r.get("registros")),
                      "com_lances": _int(r.get("com_lances")) or 0,
                      "com_estatisticas": _int(r.get("com_estatisticas")) or 0,
                      "fontes": sorted({_src(x) for x in (r.get("fontes") or []) if _src(x) and _src(x) not in NOT_REAL})[:12],
                      "ultima": _date(r.get("ultima"))})
    cov["por_fonte"], cov["por_competicao"] = fontes, comps
    demo = []
    dm = payload.get("demonstracao") if isinstance(payload.get("demonstracao"), dict) else {}
    for r in (dm.get("resultados") or [])[:MAX_DEMO]:
        if not isinstance(r, dict) or not is_public_source(r.get("fonte")):
            continue                                       # fonte barrada ou desconhecida: nunca aparece
        gm, gv = _int(r.get("gols_mandante")), _int(r.get("gols_visitante"))
        if gm is None or gv is None or not _txt(r.get("mandante")) or not _txt(r.get("visitante")):
            continue
        demo.append({"data": _date(r.get("data")), "competicao": _txt(r.get("competicao")),
                     "mandante": _txt(r.get("mandante"), 60), "visitante": _txt(r.get("visitante"), 60),
                     "gols_mandante": gm, "gols_visitante": gv, "fonte": _src(r.get("fonte"))})
    return {"versao": SCHEMA, "gerado_em": _date(payload.get("gerado_em")),
            "origem": _txt(payload.get("origem"), 160) or "origem não informada",
            "ficticio": bool(payload.get("ficticio") is True),
            "cobertura": cov, "demonstracao": {"resultados": demo}}


def load(p: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Lê e saneia. Ausente, grande demais (> 2 MB) ou inválido = None."""
    p = Path(p or path())
    try:
        if not p.is_file() or p.stat().st_size > 2_000_000:
            return None
        return sanitize(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ geração a partir da base (só leitura)
def build(db: Path, demo: int = 30, origem: str = "base do laboratório (contagem automática)",
          today: Optional[str] = None) -> Dict[str, Any]:
    from src.tools.sqlite_util import closing_connect

    out: Dict[str, Any] = {"versao": SCHEMA, "gerado_em": today or time.strftime("%Y-%m-%d"), "origem": origem,
                           "cobertura": {}, "demonstracao": {"resultados": []}}
    with closing_connect(f"file:{Path(db)}?mode=ro", uri=True) as c:
        cols = {r[1] for r in c.execute("PRAGMA table_info(matches)")}
        src = "LOWER(COALESCE(data_source,''))" if "data_source" in cols else "''"
        lvl = "COALESCE(data_level,'')" if "data_level" in cols else "''"
        # auditoria r29: exemplos internos (simulated) e arquivos enviados à mão (upload) não são a base real —
        # antes entravam no total público de "registros de partida"
        where = f"home_score IS NOT NULL AND {src} NOT IN ('simulated', 'upload')"
        tot = c.execute(f"SELECT COUNT(*), SUM({lvl}='EVENTS'), SUM({lvl}='BOXSCORE'), SUM({lvl}='RESULT') "
                        f"FROM matches WHERE {where}").fetchone()
        cov = out["cobertura"]
        cov.update(total_registros=tot[0] or 0, com_lances=tot[1] or 0, com_estatisticas=tot[2] or 0,
                   so_placar=tot[3] or 0)
        cov["por_fonte"] = [{"fonte": r[0] or "?", "registros": r[1], "ultima": r[2]} for r in c.execute(
            f"SELECT {src}, COUNT(*), MAX(substr(match_date,1,10)) FROM matches WHERE {where} GROUP BY 1 ORDER BY 2 DESC")]
        comps = []
        for r in c.execute(f"SELECT competition_name, COUNT(*), SUM({lvl}='EVENTS'), SUM({lvl}='BOXSCORE'), "
                           f"GROUP_CONCAT(DISTINCT {src}), MAX(substr(match_date,1,10)) FROM matches WHERE {where} "
                           f"AND competition_name IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT ?", (MAX_COMP,)):
            comps.append({"competicao": r[0], "registros": r[1], "com_lances": r[2] or 0, "com_estatisticas": r[3] or 0,
                          "fontes": [x for x in str(r[4] or "").split(",") if x], "ultima": r[5]})
        cov["por_competicao"] = comps
        pubs = lic.public_sources()
        marks = ",".join("?" * len(pubs))
        rows = c.execute(f"SELECT substr(match_date,1,10), competition_name, home_team_name, away_team_name, "
                         f"home_score, away_score, {src} FROM matches WHERE {where} AND away_score IS NOT NULL "
                         f"AND {src} IN ({marks}) ORDER BY match_date DESC LIMIT ?", (*pubs, int(demo))).fetchall()
        out["demonstracao"]["resultados"] = [
            {"data": r[0], "competicao": r[1], "mandante": r[2], "visitante": r[3], "gols_mandante": r[4],
             "gols_visitante": r[5], "fonte": r[6]} for r in rows]
    return sanitize(out) or out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gera o arquivo público da vitrine (só contagens + fontes abertas).")
    ap.add_argument("--base", default=os.getenv("TACTICAL_DB_PATH") or "database/tactical_lab.db")
    ap.add_argument("--saida", default=str(DEFAULT_OUT))
    ap.add_argument("--demo", type=int, default=30)
    a = ap.parse_args(argv)
    if not Path(a.base).is_file():
        print(f"Base não encontrada: {a.base}")
        return 1
    data = build(Path(a.base), demo=a.demo)
    out = Path(a.saida)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, out)
    cov = data["cobertura"]
    print(f"Vitrine: {cov.get('total_registros')} registros contados, {len(cov.get('por_competicao') or [])} "
          f"competições, {len(data['demonstracao']['resultados'])} resultados de fontes abertas → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
