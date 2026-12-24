"""Rodada 30 — OPORTUNIDADES DE MERCADO por posição, contra o que o clube JÁ TEM e com a verba REAL da janela.

Regra de ouro (pedido do usuário): nunca sugerir "mais um" — o reforço precisa ser MELHOR que a opção que ele vai
disputar (ou, para jovem, ter potencial acima do melhor jovem do clube), dentro do que o clube consegue pagar.

Faixas (um atleta aparece numa faixa só, na primeira em que couber):

1. 🆓 **Sem custo de transferência** — contrato termina até a próxima janela (cadastro Transfermarkt ≤ 7 meses) ou
   nota "fim de contrato/disponível". Salário e luvas NÃO são medidos (nenhuma fonte aberta).
2. 💸 **Barato** — valor de mercado até € 3 mi (ou 25% da verba típica, o que for maior).
3. 🌱 **Jovem para desenvolver** — até 21 anos, potencial acima do melhor jovem do clube e do titular de hoje.
4. ⭐ **Pronto para ser titular** — qualidade ≥ o mínimo do alvo (melhor que o titular), até 31 anos, dentro da verba.
5. 💎 **Oportunidade de alto nível** — 6+ pontos acima do titular; com finanças restritas só se for sem taxa.

Fora da lista (aparecem num bloco "não sugeridos", com o porquê): o próprio clube; rivalidade alta (fricção ≥ 0,75 —
ex.: jogador do Atlético-MG para o Cruzeiro) ou nota "ídolo de rival"; muito acima da verba (2× o teto). Já ter jogado
no clube é sinal FAVORÁVEL (aparece no porquê). Valor de mercado ≠ preço: o valor é a referência pública do
Transfermarkt; o preço real depende de negociação e fica como faixa.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from src.recruitment import market_intel as MI
from src.recruitment import squad_intel as SI
from src.scout import roles as R

BANDS = [
    ("gratis", "🆓 Sem custo de transferência", "contrato termina até a próxima janela"),
    ("barato", "💸 Barato", "valor de mercado baixo"),
    ("jovem", "🌱 Jovem para desenvolver", "até 21 anos (24 quando a posição pede renovação), potencial acima do que o clube tem"),
    ("pronto", "⭐ Pronto para ser titular", "melhor que o titular, dentro da verba"),
    ("alto", "💎 Oportunidade de alto nível", "muito acima do titular"),
]
BAND_LABEL = {k: v for k, v, _ in BANDS}
PER_BAND = 3
CHEAP_EUR = 3e6
RIVAL_BLOCK = .75
FREE_MONTHS = 7.0
DIM_BEAT = 5.0       # pontos de percentil para contar "melhor numa característica"


def _n(v) -> Optional[float]:
    x = pd.to_numeric(v, errors="coerce")
    return None if pd.isna(x) else float(x)


def _months_left(row, today) -> Optional[float]:
    end = pd.to_datetime(row.get("fim_contrato"), errors="coerce")
    return None if pd.isna(end) else (end.date() - today).days / 30.44


def _played_for(row, club_aliases) -> bool:
    from src.data_lake.ids import team_core

    past = {team_core(x) for x in str(row.get("times_hist") or "").split("|") if x}
    return bool(past & {team_core(a) for a in club_aliases if a})


def _friction(row, club) -> Dict[str, Any]:
    try:
        from src.scout.affinity import friction

        past = [x for x in str(row.get("times_hist") or "").split("|") if x]
        return friction(row.get("clube"), club, past)
    except Exception:
        return {"friccao": None, "fatores": []}


FLOW_BLOCK = 25          # teto de viabilidade do `engine.market_flow` a partir do qual o nome sai da lista


def buyer_country(universe: pd.DataFrame, own: set) -> str:
    """País da liga do comprador pela liga mais comum dos atletas dele no mercado ('' se não der para saber)."""
    try:
        from src.data_hub.gender import comp_country
        from src.data_lake.ids import team_core

        if universe is None or "clube_liga" not in universe or "clube" not in universe:
            return ""
        mine = universe[universe["clube"].map(lambda c: team_core(str(c)) in own)]
        lg = mine["clube_liga"].dropna().astype(str)
        return comp_country(lg.mode().iloc[0]) or "" if len(lg) else ""
    except Exception:                                    # noqa: BLE001
        return ""


def _flow(row: Dict[str, Any], country: str):
    """Fluxo real do mercado (rodada 27t): para clube brasileiro, europeu em liga de elite/clube vendedor praticamente
    não vem. Devolve (teto, porquê) ou (None, '')."""
    if country not in ("br", "brazil", "brasil"):
        return None, ""
    try:
        from src.scout.engine import market_flow

        return market_flow(row, "brazil")
    except Exception:                                    # noqa: BLE001
        return None, ""


def scan(universe: pd.DataFrame, group: Dict[str, Any], club: str, finance: Dict[str, Any],
         all_notes: Optional[List[Dict]] = None, club_aliases: Optional[List[str]] = None,
         refs: Optional[Dict] = None, today: Optional[_dt.date] = None, per_band: int = PER_BAND,
         age_max: Optional[float] = None, price_max: Optional[float] = None) -> Dict[str, Any]:
    """Candidatos da posição `group` (saída de `squad_intel.classify`) por faixa, com o porquê de cada um."""
    from src.data_lake.ids import team_core

    today = today or _dt.date.today()
    all_notes = all_notes or []
    aliases = list(club_aliases or [club])
    natural = next((g[2] for g in SI.GROUPS if g[0] == group["chave"]), [group["chave"]])
    key_dims = next((g[4] for g in SI.GROUPS if g[0] == group["chave"]), [])
    if universe is None or universe.empty or "papel" not in universe:
        return {"faixas": {}, "fora": [], "avisos": ["mercado vazio"], "posicao": group["rotulo"]}
    pool = universe[universe["papel"].isin(natural)].copy()
    own = {team_core(a) for a in aliases if a}
    country = buyer_country(universe, own)
    if "clube" in pool:
        pool = pool[~pool["clube"].map(lambda c: team_core(str(c)) in own)]
    if "pid" in pool:
        pool = pool.drop_duplicates("pid")
    target = group["alvo"]
    best = group.get("melhor")
    staying = [p for p in group["jogadores"] if p["fica"]]
    young_best = max((p["potencial"] for p in staying if p["jovem"] and p["potencial"] is not None), default=None)
    current_dims = {}
    for p in staying:
        for d, v in (p.get("dimensoes") or {}).items():
            current_dims[d] = max(current_dims.get(d, 0), v)
    refs = refs if refs is not None else R.reference(universe)
    cap = finance.get("teto_eur")
    typical = finance.get("tipica_eur")
    cheap = max(CHEAP_EUR, .25 * typical) if typical else CHEAP_EUR
    restricted = finance.get("nivel") == "restrita"
    q = pd.to_numeric(pool.get("qualidade"), errors="coerce")
    floor = min([x for x in (target.get("minimo_reserva"), target.get("minimo_titular"), best) if x is not None],
                default=None)
    if floor is not None:                                 # só quem pode ao menos disputar posição (ou jovem acima)
        pot = pd.to_numeric(pool.get("potencial"), errors="coerce")
        age = pd.to_numeric(pool.get("idade"), errors="coerce")
        young_age = 24 if target.get("jovem_prioridade") else SI.YOUNG
        keep = (q >= floor - 1) | ((age <= young_age) & (pot >= min(young_best or floor, floor) + 2))
        pool = pool[keep.fillna(False)]
    pool = pool.assign(_q=pd.to_numeric(pool.get("qualidade"), errors="coerce")).sort_values(
        "_q", ascending=False, na_position="last").head(600)
    bands: Dict[str, List[Dict[str, Any]]] = {k: [] for k, _, _ in BANDS}
    out_list: List[Dict[str, Any]] = []
    for row in pool.to_dict("records"):
        name = row.get("nome")
        qq, age, pot, val = _n(row.get("qualidade")), _n(row.get("idade")), _n(row.get("potencial")), \
            _n(row.get("valor_mercado_eur"))
        if qq is None:
            continue
        if age_max is not None and (age is None or age > age_max):
            continue
        pn = MI.player_notes(all_notes, name)
        if any(n.get("tipo") == "idolo_rival" for n in pn):
            out_list.append({"nome": name, "clube": row.get("clube"), "motivo": "ídolo/identificado com rival: " +
                             "; ".join(str(n.get("texto")) for n in pn if n.get("tipo") == "idolo_rival")})
            continue
        fr = _friction(row, club)
        if fr.get("friccao") is not None and fr["friccao"] >= RIVAL_BLOCK:
            out_list.append({"nome": name, "clube": row.get("clube"),
                             "motivo": "rivalidade: " + "; ".join(fr.get("fatores") or [])})
            continue
        flow_cap, flow_why = _flow(row, country)
        if flow_cap is not None and flow_cap <= FLOW_BLOCK:
            out_list.append({"nome": name, "clube": row.get("clube"), "motivo": "fora da realidade do mercado: " + flow_why})
            continue
        months = _months_left(row, today)
        free = (months is not None and 0 < months <= FREE_MONTHS) or any(
            n.get("tipo") in ("fim_contrato", "disponivel") for n in pn)
        if val is not None and cap and val > 2 * cap and not free:
            out_list.append({"nome": name, "clube": row.get("clube"),
                             "motivo": f"muito acima da verba (valor € {val / 1e6:.1f} mi × teto € {cap / 1e6:.1f} mi)"})
            continue
        if price_max is not None and not free and (val is None or val > price_max):
            continue
        dims = SI._dims(row, refs)
        # "melhor que os atuais" só onde os atuais TÊM número (sem número do elenco não há comparação)
        beats = [d for d in key_dims if d in dims and d in current_dims and dims[d] >= current_dims[d] + DIM_BEAT]
        fills = [d for d in group.get("faltando", []) if dims.get(d, 0) >= 60]
        gain = None if best is None else qq - best
        why = []
        if gain is not None:
            why.append(f"qualidade {qq:.0f} × {best:.0f} do titular {group.get('titular') or ''}".strip()
                       + f" ({int(round(gain)):+d})")
        if beats:
            why.append("melhor que os atuais em " + ", ".join(R.DIMS[d][0].lower() for d in beats))
        if not current_dims and dims:
            why.append("os atuais da posição não têm números por 90 para comparar característica a característica")
        if fills:
            why.append("traz o que falta: " + ", ".join(R.DIMS[d][0].lower() for d in fills))
        if _played_for(row, aliases):
            why.append(f"já jogou no {club} (adaptação e torcida conhecidas)")
        for n in pn:
            if n.get("tipo") in ("quer_sair", "fim_contrato", "disponivel", "sem_espaco"):
                why.append(f"{MI.PLAYER_KINDS[n['tipo']]} — {n.get('texto') or ''} ({n['status_rotulo']})".strip())
        if fr.get("friccao") and fr["friccao"] >= .15:
            why.append("⚠️ " + "; ".join(fr.get("fatores") or []))
        cand = {"nome": name, "pid": row.get("pid"), "clube": row.get("clube"), "liga": row.get("clube_liga"),
                "idade": age, "qualidade": qq, "potencial": pot, "valor_mercado_eur": val,
                "meses_contrato": None if months is None else round(months, 1), "nacionalidade": row.get("nacionalidade"),
                "minutos_12m": _n(row.get("minutos_12m")), "ganho": None if gain is None else round(gain, 1),
                "dimensoes_melhores": beats, "preenche": fills, "dimensoes": dims, "porque": why,
                "confianca": _n(row.get("confianca_pct")), "ja_jogou_no_clube": _played_for(row, aliases),
                "friccao": fr.get("friccao"),
                "preco": ("sem taxa de transferência (contrato no fim) — salário e luvas não medidos" if free else
                          ("valor de mercado € %.1f mi (referência pública, não é preço)" % (val / 1e6)) if val
                          else "valor de mercado desconhecido")}
        band = _band(cand, free, target, best, young_best, cap, cheap, restricted)
        if band and len(bands[band]) < per_band:
            cand["faixa"] = band
            cand["score"] = _score(cand, band)
            bands[band].append(cand)
        if all(len(v) >= per_band for v in bands.values()):
            break
    for k in bands:
        bands[k].sort(key=lambda c: -c["score"])
    return {"posicao": group["rotulo"], "chave": group["chave"], "situacao": group["situacao"], "faixas": bands,
            "fora": out_list[:15], "alvo": target, "teto_eur": cap, "barato_eur": cheap,
            "avisos": (["finanças restritas: só sem custo, empréstimo ou barato"] if restricted else [])}


def _band(c, free, target, best, young_best, cap, cheap, restricted) -> Optional[str]:
    qq, age, pot, val = c["qualidade"], c["idade"], c["potencial"], c["valor_mercado_eur"]
    min_t = target.get("minimo_titular")
    min_r = target.get("minimo_reserva")
    min_any = min([x for x in (min_r, min_t) if x is not None], default=best)
    useful = min_any is None or qq >= min_any
    if target.get("idade_max") is not None and age is not None and age > target["idade_max"] + 3:
        return None
    if free and useful and (age is None or age <= 33):
        return "gratis"
    young_age = 24 if target.get("jovem_prioridade") else SI.YOUNG
    pot_bar = target.get("potencial_minimo_jovem") or (max(x for x in (young_best, best, 0) if x is not None) + 2)
    young_ok = age is not None and age <= young_age and pot is not None and pot >= pot_bar
    if young_ok and (val is None or not cap or val <= .6 * cap):
        return "jovem"
    if val is not None and val <= cheap and useful and (age is None or age <= 31):
        return "barato"
    if restricted:
        return None
    if min_t is not None and qq >= min_t and (age is None or age <= 31) and (val is None or not cap or val <= cap):
        return "pronto"
    if best is not None and qq >= best + 6 and (age is None or age <= 30):
        return "alto"
    return None


def _score(c, band) -> float:
    s = (c["ganho"] or 0) * 2 + 3 * len(c["dimensoes_melhores"]) + 4 * len(c["preenche"])
    if band == "jovem" and c["potencial"] is not None:
        s += (c["potencial"] - (c["qualidade"] or 0)) * .8
    if c["ja_jogou_no_clube"]:
        s += 3
    if c["confianca"] is not None:
        s += (c["confianca"] - 50) / 25
    return round(s, 2)


def for_club(x: Dict[str, Any], universe: pd.DataFrame, finance: Dict[str, Any], all_notes=None,
             situations=("A", "B", "C"), **kw) -> List[Dict[str, Any]]:
    """Oportunidades para cada posição do raio-X com a situação pedida (A/B primeiro)."""
    refs = R.reference(universe) if universe is not None and not universe.empty else {}
    out = []
    for g in x.get("grupos", []):
        if g["situacao"] in situations:
            out.append(scan(universe, g, x.get("clube") or "", finance, all_notes, refs=refs, **kw))
    return out
