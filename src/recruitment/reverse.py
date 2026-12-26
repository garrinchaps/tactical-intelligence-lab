"""Rodada 31 — SCOUT REVERSO: "para quais clubes este jogador seria reforço?".

Para UM atleta do mercado do Scout, olha todos os clubes do mercado (8+ jogadores) e mantém só onde ele seria reforço DE
VERDADE, com regras declaradas (editoriais):

1. **ganho real** — qualidade ≥ melhor do clube na posição + 2 (ou jovem ≤ 23 com potencial ≥ melhor + 3);
2. **patamar** — o clube não é muito menor que ele (titular típico do clube ≥ qualidade dele − 12): estrela em clube
   pequeno é "fora da realidade";
3. **rivalidade** — fricção < 0,75 (`src/scout/affinity.py`);
4. **fluxo real do mercado** — para clube brasileiro, europeu em liga de elite/clube vendedor sai (`engine.market_flow`);
5. **dinheiro** — o valor de mercado cabe em 1,2 × o MAIOR valor do elenco do clube (ESTIMATIVA grosseira de patamar
   salarial/financeiro pela folha de valores; a verba real não é pública), ou contrato no fim (até 7 meses).

Ordem: ganho na posição, depois força do clube. Cada clube vem com o porquê. Nada aqui é intenção de compra: é encaixe.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any, Dict, List, Optional

import pandas as pd

from src.recruitment import opportunities as OP
from src.recruitment import squad_intel as SI

GAIN_MIN = 2.0
YOUNG_AGE, YOUNG_POT_GAIN = 23, 3.0
LEVEL_GAP = 12.0
VALUE_FACTOR = 1.2
MIN_SQUAD = 8


def _n(v) -> Optional[float]:
    x = pd.to_numeric(v, errors="coerce")
    return None if pd.isna(x) else float(x)


def _country(league) -> str:
    try:
        from src.data_hub.gender import comp_country

        return comp_country(str(league)) or "" if league else ""
    except Exception:                                    # noqa: BLE001
        return ""


def group_of(papel: Any) -> Optional[Dict[str, Any]]:
    for key, label, natural, neighbors, dims in SI.GROUPS:
        if papel in natural:
            return {"chave": key, "rotulo": label, "natural": natural}
    return None


def fits(universe: pd.DataFrame, name: str, notes: Optional[List[Dict]] = None, top: int = 10,
         today: Optional[_dt.date] = None, pid: Optional[str] = None) -> Dict[str, Any]:
    """Clubes onde o atleta citado seria reforço, com o porquê; ou o motivo de não dar para avaliar."""
    from src.data_lake.ids import team_core

    today = today or _dt.date.today()
    if universe is None or universe.empty:
        return {"ok": False, "texto": "o mercado do Scout está vazio"}
    hit = None
    if pid and "pid" in universe:
        idx = universe.index[universe["pid"].astype(str) == str(pid)]
        hit = idx[0] if len(idx) else None
    if hit is None:
        hit = OP.find_named(universe, name)
    if hit is None:
        return {"ok": False, "texto": f"**{name}** não está no mercado do Scout — sem números do último ano não avalio."}
    if isinstance(hit, list):
        opts = "; ".join(f"{universe.at[i, 'nome']} ({universe.at[i, 'clube']})" for i in hit[:5])
        return {"ok": False, "texto": f"Há mais de um **{name}** no mercado: {opts}. Diga o clube (“onde o {name} do "
                                      f"<clube> encaixaria?”)."}
    row = universe.loc[hit].to_dict()
    g = group_of(row.get("papel"))
    q, age, pot, val = (_n(row.get(k)) for k in ("qualidade", "idade", "potencial", "valor_mercado_eur"))
    who = f"{row.get('nome')} ({row.get('clube') or 'clube n/d'})"
    if g is None or q is None:
        return {"ok": False, "texto": f"{who} não tem posição ou nota no Scout — não comparo com os elencos."}
    months = OP._months_left(row, today)
    free = months is not None and 0 < months <= OP.FREE_MONTHS
    u = universe.assign(_q=pd.to_numeric(universe.get("qualidade"), errors="coerce").where(lambda x: x > 0),
                        _v=pd.to_numeric(universe.get("valor_mercado_eur"), errors="coerce"),
                        _core=universe["clube"].map(lambda c: team_core(str(c))))
    own = team_core(str(row.get("clube")))
    u = u[(u["_core"] != own) & u["clube"].notna() & (u["_core"].astype(str).str.len() > 0)]
    sizes = u.groupby("_core").size()
    cores = set(sizes[sizes >= MIN_SQUAD].index)
    u = u[u["_core"].isin(cores)]
    pos = u[u["papel"].isin(g["natural"])]
    best = pos.groupby("_core")["_q"].max()
    level = u.groupby("_core")["_q"].apply(lambda s: s.nlargest(11).median())
    richest = u.groupby("_core")["_v"].max()
    def _mode(s):
        m = s.dropna().astype(str).mode()
        return m.iloc[0] if len(m) else None

    name_of = u.groupby("_core")["clube"].agg(_mode)
    league_of = u.groupby("_core")["clube_liga"].agg(_mode) if "clube_liga" in u else pd.Series(dtype=object)
    out, skipped = [], {"sem_ganho": 0, "patamar": 0, "rival": 0, "mercado": 0, "dinheiro": 0}
    for core in cores:
        b = best.get(core)
        lv = level.get(core)
        b = None if b is None or pd.isna(b) else float(b)
        lv = None if lv is None or pd.isna(lv) else float(lv)
        gain = q - b if b is not None else None
        young = age is not None and age <= YOUNG_AGE and pot is not None and (b is None or pot >= b + YOUNG_POT_GAIN)
        if not ((gain is not None and gain >= GAIN_MIN) or b is None or young):
            skipped["sem_ganho"] += 1
            continue
        if lv is not None and lv < q - LEVEL_GAP:
            skipped["patamar"] += 1
            continue
        club = name_of.get(core)
        if not club:
            continue
        fr = OP._friction(row, club)
        if fr.get("friccao") is not None and fr["friccao"] >= OP.RIVAL_BLOCK:
            skipped["rival"] += 1
            continue
        country = _country(league_of.get(core))
        cap_flow, why_flow = OP._flow(row, country)
        if cap_flow is not None and cap_flow <= OP.FLOW_BLOCK:
            skipped["mercado"] += 1
            continue
        rich = richest.get(core)
        rich = None if rich is None or pd.isna(rich) else float(rich)
        if val is not None and rich is not None and val > VALUE_FACTOR * rich and not free:
            skipped["dinheiro"] += 1
            continue
        why = []
        if b is None:
            why.append(f"o clube não tem {g['rotulo'].lower()} com nota no Scout")
        elif gain is not None and gain >= GAIN_MIN:
            why.append(f"qualidade {q:.0f} × {b:.0f} do melhor {g['rotulo'].lower()} de lá ({int(round(gain)):+d})")
        else:
            why.append(f"jovem: potencial {pot:.0f} × {b:.0f} do melhor de lá hoje")
        if lv is not None:
            why.append(f"titular típico do clube {lv:.0f}")
        if free:
            why.append("contrato no fim: sem taxa de transferência")
        elif val is not None and rich is not None:
            why.append(f"valor € {val / 1e6:.1f} mi × maior valor do elenco € {rich / 1e6:.1f} mi")
        if fr.get("friccao") and fr["friccao"] >= .15:
            why.append("⚠️ " + "; ".join(fr.get("fatores") or []))
        if cap_flow is not None:
            why.append("⚠️ " + why_flow)
        out.append({"clube": club, "liga": league_of.get(core), "ganho": None if gain is None else round(gain, 1),
                    "nivel_clube": None if lv is None else round(lv, 1), "porque": why,
                    "_ord": ((gain if gain is not None else 0), lv or 0)})
    out.sort(key=lambda c: (-c["_ord"][0], -c["_ord"][1]))
    for c in out:
        c.pop("_ord", None)
    return {"ok": True, "jogador": row.get("nome"), "clube_atual": row.get("clube"), "posicao": g["rotulo"],
            "qualidade": q, "idade": age, "potencial": pot, "clubes": out[:top], "total": len(out),
            "descartados": skipped,
            "regras": {"ganho_minimo": GAIN_MIN, "jovem_ate": YOUNG_AGE, "distancia_de_patamar": LEVEL_GAP,
                       "valor_x_maior_do_elenco": VALUE_FACTOR}}


def to_text(r: Dict[str, Any]) -> str:
    if not r.get("ok"):
        return r.get("texto") or "não deu para avaliar"
    head = (f"### Onde {r['jogador']} seria reforço\n{r['posicao']} · qualidade {r['qualidade']:.0f}"
            + (f" · {r['idade']:.0f} anos" if r.get("idade") is not None else "")
            + f" · hoje no {r['clube_atual']}")
    if not r["clubes"]:
        d = r["descartados"]
        return head + ("\n\nNenhum clube do mercado passa nas regras: " + ", ".join(
            f"{k.replace('_', ' ')} {v}" for k, v in d.items() if v) + ".")
    lines = [head, f"\n{r['total']} clube(s) passam; os {len(r['clubes'])} com maior ganho na posição:"]
    for i, c in enumerate(r["clubes"], 1):
        lines.append(f"{i}. **{c['clube']}**" + (f" ({c['liga']})" if c.get("liga") else "") + " — " + "; ".join(c["porque"]))
    d = r["descartados"]
    lines.append("\n_Fora:_ " + ", ".join(f"{v} por {k.replace('_', ' ')}" for k, v in d.items() if v)
                 + ". _Encaixe pelos números e pelo patamar do elenco; a verba real e a vontade do jogador não são "
                   "públicas — o dinheiro é ESTIMADO pela folha de valores do clube._")
    return "\n".join(lines)
