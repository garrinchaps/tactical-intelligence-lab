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
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from src.data_lake.ids import letters
from src.recruitment import market_intel as MI
from src.recruitment import squad_intel as SI
from src.scout import roles as R
from src.scout.ordering import rank_by

BANDS = [
    ("gratis", "🆓 Sem custo de transferência", "contrato termina até a próxima janela"),
    ("barato", "💸 Barato", "valor de mercado baixo"),
    ("jovem", "🌱 Jovem para desenvolver", "até 21 anos (24 quando a posição pede renovação), potencial acima do que o clube tem"),
    ("pronto", "⭐ Pronto para ser titular", "melhor que o titular, dentro da verba"),
    ("alto", "💎 Oportunidade de alto nível", "muito acima do titular"),
]
BAND_LABEL = {k: v for k, v, _ in BANDS}
PROFILE_GAIN = 2.0
READY_AGE = 31                       # idade máxima das faixas "pronto" e "barato"
MIN_SAMPLE = 450                     # minutos no ano para dizer que alguém já está pronto (a regra do Fiscalizador)
YOUNG_WHEN_ASKED = 24                # quando o elenco pede um jovem, a faixa "jovem" vai até esta idade


def band_label(c: Dict[str, Any]) -> str:
    """Rótulo da faixa para mostrar: jovem que JÁ joga no nível do titular não é "para desenvolver"."""
    b = c.get("faixa")
    if b == "jovem" and (c.get("ganho") or -1) >= 0:
        return "🌱⭐ Jovem que já está no nível do titular"
    if b == "pronto" and c.get("perfil_diferente"):
        return "⭐ Pronto — perfil que o elenco não tem"
    return BAND_LABEL.get(b, b or "")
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



def _num(df: pd.DataFrame, col: str) -> pd.Series:
    """Rodada 34: coluna numérica SEMPRE como Series do tamanho do quadro (ausente = vazio, nunca escalar nem zero).
    Antes, mercado sem a coluna `potencial` derrubava a varredura com AttributeError (achado pelo contrato das etapas)."""
    if col in df:
        return pd.to_numeric(df[col], errors="coerce")
    return pd.Series(float("nan"), index=df.index, dtype="float64")

def scan(universe: pd.DataFrame, group: Dict[str, Any], club: str, finance: Dict[str, Any],
         all_notes: Optional[List[Dict]] = None, club_aliases: Optional[List[str]] = None,
         refs: Optional[Dict] = None, today: Optional[_dt.date] = None, per_band: int = PER_BAND,
         age_max: Optional[float] = None, price_max: Optional[float] = None, trace: Optional[Any] = None,
         nossos: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> Dict[str, Any]:
    """Candidatos da posição `group` (saída de `squad_intel.classify`) por faixa, com o porquê de cada um.
    `trace` (rodada 34, `scout.trace.Trace`): registro opcional de quem saiu em cada etapa, sem mudar nada.
    `nossos` (rodada 34): tira o elenco e os emprestados do clube (`scout.ownership`), que podem estar em outro clube no mercado."""
    from src.data_lake.ids import team_core
    from src.recruitment.decide import dedupe_people

    today = today or _dt.date.today()
    all_notes = all_notes or []
    aliases = list(club_aliases or [club])
    natural = next((g[2] for g in SI.GROUPS if g[0] == group["chave"]), [group["chave"]])
    key_dims = next((g[4] for g in SI.GROUPS if g[0] == group["chave"]), [])
    if universe is None or universe.empty or "papel" not in universe:
        return {"posicao": group["rotulo"], "chave": group["chave"], "situacao": group["situacao"], "faixas": {k: [] for k, _, _ in BANDS}, "fora": [],
                "alvo": group["alvo"], "teto_eur": finance.get("teto_eur"), "barato_eur": None, "avisos": ["mercado vazio"], "sem_mercado": True}
    pool = universe[universe["papel"].isin(natural)].copy()

    def gone(stage, before, why=""):
        if trace is not None:
            trace.drop(stage, before, pool.index, why)

    if trace is not None:
        trace.start(universe.index)
    gone("posicao", universe.index)
    own = {team_core(a) for a in aliases if a}
    country = buyer_country(universe, own)
    before = pool.index
    if "clube" in pool:
        pool = pool[~pool["clube"].map(lambda c: team_core(str(c)) in own)]
    gone("proprio_clube", before)
    if nossos is not None:
        before, pool = pool.index, nossos(pool)
        gone("nosso_elenco", before)
    before = pool.index
    pool = dedupe_people(pool)                          # rodada 34: a regra do Recrutamento (o id da FotMob vem antes do pid)
    gone("mesma_pessoa", before)
    target = group["alvo"]
    best = group.get("melhor")
    staying = [p for p in group["jogadores"] if p["fica"]]
    young_best = max((p["potencial"] for p in staying if p["jovem"] and p["potencial"] is not None), default=None)
    current_dims = SI.current_profile(group["jogadores"])
    refs = refs if refs is not None else R.reference(universe)
    cap = finance.get("teto_eur")
    typical = finance.get("tipica_eur")
    cheap = max(CHEAP_EUR, .25 * typical) if typical else CHEAP_EUR
    restricted = finance.get("nivel") == "restrita"
    q = _num(pool, "qualidade")
    floor = min([x for x in (target.get("minimo_reserva"), target.get("minimo_titular"), best) if x is not None],
                default=None)
    if floor is not None:                                 # só quem pode ao menos disputar posição (ou jovem acima)
        pot, age = _num(pool, "potencial"), _num(pool, "idade")    # r34: coluna ausente = vazio, não escalar
        young_age = YOUNG_WHEN_ASKED if target.get("jovem_prioridade") else SI.YOUNG
        keep = (q >= floor - 1) | ((age <= young_age) & (pot >= min(young_best or floor, floor) + 2))
        keep = keep.fillna(False).astype(bool)
        if trace is not None:
            trace.out("sem_nota", pool.index[~keep & q.isna()], "sem nota no Scout")
            trace.out("sem_potencial", pool.index[~keep & (age <= young_age) & pot.isna()], "jovem sem potencial calculado")
            trace.out("nivel", pool.index[~keep], f"abaixo do mínimo para disputar a posição ({floor:.0f})")
        pool = pool[keep]
    # rodada 34 (3ª conferência): desempate declarado — antes, entre empatados na qualidade, quem entrava na faixa
    # dependia do processador
    before = pool.index
    pool = rank_by(pool.assign(_q=pd.to_numeric(pool.get("qualidade"), errors="coerce")), "_q").head(600)
    gone("pre_selecao", before, "fora dos 600 da pré-seleção")
    bands: Dict[str, List[Dict[str, Any]]] = {k: [] for k, _, _ in BANDS}
    out_list: List[Dict[str, Any]] = []
    left = list(pool.index)
    note = (lambda stage, line, why="": trace.out(stage, [line], why)) if trace is not None else (lambda *a: None)
    for line, row in zip(pool.index, pool.to_dict("records")):
        left.pop(0)
        name = row.get("nome")
        qq, age, pot, val = _n(row.get("qualidade")), _n(row.get("idade")), _n(row.get("potencial")), \
            _n(row.get("valor_mercado_eur"))
        if qq is None:
            note("sem_nota", line, "sem nota no Scout")
            continue
        if age_max is not None and (age is None or age > age_max):
            note("idade_desconhecida" if age is None else "idade", line)
            continue
        pn = MI.player_notes(all_notes, name)
        if any(n.get("tipo") == "idolo_rival" for n in pn):
            out_list.append({"nome": name, "clube": row.get("clube"), "motivo": "ídolo/identificado com rival: " +
                             "; ".join(str(n.get("texto")) for n in pn if n.get("tipo") == "idolo_rival")})
            note("rivalidade", line, "ídolo/identificado com rival")
            continue
        fr = _friction(row, club)
        if fr.get("friccao") is not None and fr["friccao"] >= RIVAL_BLOCK:
            out_list.append({"nome": name, "clube": row.get("clube"),
                             "motivo": "rivalidade: " + "; ".join(fr.get("fatores") or [])})
            note("rivalidade", line, "; ".join(fr.get("fatores") or []))
            continue
        flow_cap, flow_why = _flow(row, country)
        if flow_cap is not None and flow_cap <= FLOW_BLOCK:
            out_list.append({"nome": name, "clube": row.get("clube"), "motivo": "fora da realidade do mercado: " + flow_why})
            note("fluxo", line, flow_why)
            continue
        months = _months_left(row, today)
        free = (months is not None and 0 < months <= FREE_MONTHS) or any(
            n.get("tipo") in ("fim_contrato", "disponivel") for n in pn)
        if val is not None and cap and val > 2 * cap and not free:
            out_list.append({"nome": name, "clube": row.get("clube"),
                             "motivo": f"muito acima da verba (valor € {val / 1e6:.1f} mi × teto € {cap / 1e6:.1f} mi)"})
            note("preco", line, "acima de 2× o teto da janela")
            continue
        if price_max is not None and not free and (val is None or val > price_max):
            note("valor_desconhecido" if val is None else "preco", line)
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
        if cand.get("faixa_reserva") and len(bands[band]) >= per_band:     # rodada 34: chegar ao nível de titular não o tira da lista dos jovens
            band = cand["faixa_reserva"]
        if band and len(bands[band]) < per_band:
            cand["faixa"] = band
            cand["score"] = _score(cand, band)
            if trace is not None:
                cand["_linha"] = line
            bands[band].append(cand)
        elif band:
            note("faixa_cheia", line, f"a faixa já tem {per_band} de qualidade igual ou maior")
        elif trace is not None:
            note(*_no_band(cand, free, target, best, young_best, cap, cheap, restricted, line))
        if all(len(v) >= per_band for v in bands.values()):
            break
    if trace is not None:
        trace.out("faixa_cheia", left, "todas as faixas já estavam cheias")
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
    young_age = YOUNG_WHEN_ASKED if target.get("jovem_prioridade") else SI.YOUNG
    pot_bar = target.get("potencial_minimo_jovem") or (max(x for x in (young_best, best, 0) if x is not None) + 2)
    young_ok = age is not None and age <= young_age and pot is not None and pot >= pot_bar
    develop = young_ok and (val is None or not cap or val <= .6 * cap)
    # jovem que JÁ é do nível de titular não é "para desenvolver": é pronto (e ainda cresce). Rodada 34: só com jogos que provem; sem eles o
    # Fiscalizador o barrava como titular, e um jovem um pouco pior ficava na lista
    if (young_ok and not restricted and min_t is not None and qq >= min_t and (c.get("minutos_12m") or 0) >= MIN_SAMPLE
            and (val is None or not cap or val <= cap)):
        c["jovem_pronto"], c["faixa_reserva"] = True, "jovem" if develop else None
        return "pronto"
    if develop:
        return "jovem"
    if val is not None and val <= cheap and useful and (age is None or age <= READY_AGE):
        return "barato"
    if restricted:
        return None
    if min_t is not None and qq >= min_t and (age is None or age <= READY_AGE) and (val is None or not cap or val <= cap):
        return "pronto"
    # perfil diferente: acima do titular E melhor que os atuais em 2+ características da posição (com números dos
    # dois lados) — é o "lateral mais defensivo" que o elenco não tem, mesmo sem ser MUITO melhor no geral
    if (best is not None and qq >= best + PROFILE_GAIN and len(c.get("dimensoes_melhores") or []) >= 2
            and (age is None or age <= READY_AGE) and (val is None or not cap or val <= cap)):
        c["perfil_diferente"] = True
        return "pronto"
    if best is not None and qq >= best + 6 and (age is None or age <= 30):
        return "alto"
    return None


def _no_band(c, free, target, best, young_best, cap, cheap, restricted, line):
    """Por que o nome não coube em faixa nenhuma: a PRIMEIRA condição que, mudada sozinha, o faria caber (a própria
    `_band` responde). Dado ausente vem antes de idade, idade antes de preço; se nada resolve sozinho, é nível."""
    def fits(change=None, **kw):
        a = {"free": free, "cap": cap, "restricted": restricted, **kw}
        return _band({**c, **(change or {})}, a["free"], target, best, young_best, a["cap"], cheap, a["restricted"])

    if c["valor_mercado_eur"] is None and fits({"valor_mercado_eur": 0.0}):
        return "valor_desconhecido", line, "sem valor publicado: não dá para dizer que é barato"
    if c["potencial"] is None and fits({"potencial": 99.0}):
        return "sem_potencial", line, "jovem sem potencial calculado"
    if c["idade"] is None and fits({"idade": 20.0}):
        return "idade_desconhecida", line, "sem idade: não dá para dizer que é jovem"
    if c["idade"] is not None and fits({"idade": 26.0}):
        return "idade", line, f"{c['idade']:.0f} anos: fora do limite das faixas"
    free_of_price = fits({"valor_mercado_eur": 0.0}, cap=None)
    if free_of_price == "barato" and not (cap and (c["valor_mercado_eur"] or 0) > cap):
        return "custo", line, "útil, mas não é nível de titular e não é barato"       # cabe na verba: é critério, não teto
    if free_of_price:
        return "preco", line, "acima do que as faixas aceitam pagar"
    if restricted and fits(restricted=False):          # nem de graça caberia: é o nível, não o preço
        return "nivel", line, "abaixo do mínimo da posição; com finanças restritas o perfil diferente não abre exceção"
    if c["idade"] is not None and fits({"idade": 26.0, "valor_mercado_eur": 0.0}, cap=None, restricted=False):
        return "idade", line, f"{c['idade']:.0f} anos e preço fora do limite das faixas"
    return "nivel", line, "não melhora o elenco o bastante"


def _score(c, band) -> float:
    s = (c["ganho"] or 0) * 2 + 3 * len(c["dimensoes_melhores"]) + 4 * len(c["preenche"])
    if band == "jovem" and c["potencial"] is not None:
        s += (c["potencial"] - (c["qualidade"] or 0)) * .8
    if c["ja_jogou_no_clube"]:
        s += 3
    if c["confianca"] is not None:
        s += (c["confianca"] - 50) / 25
    return round(s, 2)


def growth_note(c: Dict[str, Any]) -> str:
    """'jovem, pode chegar a 84' para quem tem até 23 anos e potencial 3+ acima do nível de hoje."""
    age, q, pot = c.get("idade"), c.get("qualidade"), c.get("potencial")
    if age is not None and age <= 23 and q is not None and pot is not None and pot >= q + 3:
        return f" · jovem, pode chegar a {pot:.0f}"
    return ""


def explain(universe: pd.DataFrame, name: str, group: Dict[str, Any], club: str, finance: Dict[str, Any],
            all_notes: Optional[List[Dict]] = None, club_aliases: Optional[List[str]] = None,
            refs: Optional[Dict] = None, today: Optional[_dt.date] = None, age_max: Optional[float] = None,
            price_max: Optional[float] = None, realista: bool = False,
            min_traits: Optional[int] = None, trait_dims: Optional[List[str]] = None,
            row_index: Any = None, nossos: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> Dict[str, Any]:
    """"E o fulano?" — a MESMA régua do `scan` aplicada a UM nome, dizendo a primeira regra que o barra (ou a faixa em
    que ele entra). Nunca inventa: nome fora do mercado do Scout = "não está no mercado".
    `row_index` (rodada 34): linha exata do mercado (quem vem de outra aba já sabe qual é) — sem procurar pelo nome,
    sem ambiguidade de homônimo."""
    from src.data_lake.ids import team_core

    today = today or _dt.date.today()
    all_notes = all_notes or []
    aliases = list(club_aliases or [club])
    if universe is None or universe.empty or "nome" not in universe:
        return {"status": "sem_mercado", "texto": "o mercado do Scout está vazio"}
    natural0 = next((g[2] for g in SI.GROUPS if g[0] == group["chave"]), [group["chave"]])
    hit = row_index if row_index is not None and row_index in universe.index else find_named(universe, name, roles=natural0, noted={str(n.get("nome")) for n in all_notes
                                                           if n.get("alvo") == "jogador" and n.get("nome")})
    if hit is None:
        return {"status": "nao_encontrado", "texto": f"**{name}** não está no mercado do Scout (sem jogos com números "
                f"no último ano ou nome diferente nas fontes) — não dá para avaliar sem inventar. No PC: "
                f"`python -m src.tools.onde_esta \"{name}\"` explica o motivo."}
    if isinstance(hit, list):
        opts = "; ".join(f"{universe.at[i, 'nome']} ({universe.at[i, 'clube']}, {universe.at[i, 'papel']})"
                         for i in hit[:5])
        return {"status": "ambiguo", "texto": f"Há mais de um **{name}** no mercado: {opts}. Diga o clube (ex.: "
                f"“e o {name} do <clube>?”)."}
    row = universe.loc[hit].to_dict()
    who = f"**{row.get('nome')}** ({row.get('clube') or 'clube n/d'})"
    q, age, val = _n(row.get("qualidade")), _n(row.get("idade")), _n(row.get("valor_mercado_eur"))
    natural = next((g[2] for g in SI.GROUPS if g[0] == group["chave"]), [group["chave"]])
    own = {team_core(a) for a in aliases if a}

    def no(rule, txt):
        return {"status": "barrado", "regra": rule, "linha": row, "texto": f"{who}: {txt}"}

    if team_core(str(row.get("clube"))) in own or (nossos is not None and nossos(universe.loc[[hit]]).empty):
        return no("proprio_clube", f"já é do {club}" + ("" if team_core(str(row.get("clube"))) in own else " (elenco ou emprestado por ele)"))
    pn0 = MI.player_notes(all_notes, row.get("nome"))
    if any(n.get("tipo") == "idolo_rival" for n in pn0):            # o motivo mais forte vem primeiro
        return no("fora", "ídolo/identificado com rival: " + "; ".join(str(n.get("texto")) for n in pn0
                                                                     if n.get("tipo") == "idolo_rival"))
    fr0 = _friction(row, club)
    if fr0.get("friccao") is not None and fr0["friccao"] >= RIVAL_BLOCK:
        return no("fora", "rivalidade: " + "; ".join(fr0.get("fatores") or []))
    if row.get("papel") not in natural:
        return no("posicao", f"joga de {row.get('papel') or 'posição desconhecida'} no Scout, não de "
                             f"{group['rotulo'].lower()}")
    if q is None:
        return no("sem_nota", "não tem nota no Scout (minutos ou números insuficientes) — não comparo sem nota")
    if age_max is not None and (age is None or age > age_max):
        return no("idade", f"tem {'idade desconhecida' if age is None else '%.0f anos' % age} e o pedido é até "
                           f"{age_max:.0f}")
    months = _months_left(row, today)
    pn = MI.player_notes(all_notes, row.get("nome"))
    free = (months is not None and 0 < months <= FREE_MONTHS) or any(
        n.get("tipo") in ("fim_contrato", "disponivel") for n in pn)
    if price_max is not None and not free and (val is None or val > price_max):
        return no("preco", ("valor de mercado desconhecido" if val is None else f"valor de mercado € {val / 1e6:.1f} mi")
                  + f" × limite pedido € {price_max / 1e6:.1f} mi")
    mins = _n(row.get("minutos_12m"))
    if realista and (mins or 0) < 450:
        return no("amostra", ("minutos do último ano desconhecidos" if mins is None else f"só {mins:.0f} min no último ano")
                  + " — amostra pequena para um pedido realista")
    keep = universe.index[universe["clube"].map(lambda c: team_core(str(c)) in own)] if "clube" in universe \
        else universe.index[:0]
    sub = universe.loc[[hit] + [i for i in keep if i != hit]]
    refs = refs if refs is not None else R.reference(universe)
    r = scan(sub, group, club, finance, all_notes, club_aliases=aliases, refs=refs, today=today, per_band=1)
    got = next((c for v in r["faixas"].values() for c in v if c.get("nome") == row.get("nome")), None)
    out = next((o for o in r["fora"] if o.get("nome") == row.get("nome")), None)
    if out:
        return no("fora", out["motivo"])
    if got is None:
        best = group.get("melhor")
        floor = min([x for x in ((group.get("alvo") or {}).get("minimo_reserva"),
                                 (group.get("alvo") or {}).get("minimo_titular"), best) if x is not None], default=None)
        alvo = group.get("alvo") or {}
        why = f"qualidade {q:.0f}" + (f" × {best:.0f} do titular {group.get('titular') or ''}".rstrip()
                                      if best is not None else "")
        cap = (finance or {}).get("teto_eur")
        min_t = alvo.get("minimo_titular")
        if floor is not None and q < floor - 1:
            why += f" — abaixo do mínimo para disputar a posição ({floor:.0f})"
        elif finance.get("nivel") == "restrita":
            why += " — finanças restritas: só entra sem custo, barato ou jovem, e ele não é nenhum dos três"
        elif age is not None and age > 31:
            why += f" — {age:.0f} anos: para ser titular a régua vai até 31 (sem custo, até 33)"
        elif val is not None and cap and val > cap:
            why += f" — valor de mercado acima do teto do clube (€ {val / 1e6:.1f} mi × € {cap / 1e6:.1f} mi)"
        elif min_t is not None and q < min_t:
            cur, rd = SI.current_profile(group.get("jogadores", [])), SI._dims(row, refs)
            key_dims = next((g[4] for g in SI.GROUPS if g[0] == group["chave"]), [])
            nb = len([d for d in key_dims if d in rd and d in cur and rd[d] >= cur[d] + DIM_BEAT])
            why += (f" — a posição pede: {alvo.get('texto') or f'{min_t:.0f}+'}; ele não chega a {min_t:.0f}"
                    + (f" e é melhor que os atuais em só {nb} característica(s) (perfil diferente pede 2+ e "
                       f"{PROFILE_GAIN:+.0f} sobre o titular)" if best is not None and q >= best + PROFILE_GAIN else ""))
        else:
            why += " — não é melhor que o titular o bastante para a verba nem jovem de potencial acima do elenco"
        return no("nivel", why)
    if min_traits:
        cur = SI.current_profile(group.get("jogadores", []))
        dims = got.get("dimensoes") or {}
        comp = [d for d in (trait_dims or []) if d in dims and d in cur]
        beats = [d for d in comp if dims[d] >= cur[d] + DIM_BEAT]
        if len(beats) < min_traits:
            return no("caracteristicas", f"melhor que a mediana dos atuais em {len(beats)} das características pedidas "
                                         f"(pedido: {min_traits}; comparáveis com números: {len(comp)})")
    return {"status": "entra", "linha": row, "candidato": got,
            "texto": f"{who} passa: entraria como {band_label(got)}{growth_note(got)} — "
                     + "; ".join(got["porque"])}


def find_named(universe: pd.DataFrame, name: str, roles: Optional[List[str]] = None, noted: Optional[set] = None):
    """Índice da linha do jogador citado (nome sem acento; exato > contido). Com vários: o clube citado, depois a
    posição pedida, depois quem tem nota de mercado, depois o que joga muito mais; senão devolve a LISTA (ambíguo)."""
    import re as _re
    import unicodedata as _u

    def f(x):
        return " ".join(_re.sub(r"[^a-z0-9 ]", " ", _u.normalize("NFKD", letters(x)).encode("ascii", "ignore")
                                .decode().lower()).split())

    target = f(name)
    club_hint = None
    m = _re.search(r"^(.*?)\s+(?:do|da|de)\s+(.+)$", target)
    if m and len(m.group(1)) >= 3:
        target, club_hint = m.group(1), m.group(2)
    if len(target) < 3:
        return None
    names = universe["nome"].map(f)
    exact = list(universe.index[names == target])
    contained = [i for i in universe.index[names.map(
        lambda n: _re.search(r"\b" + _re.escape(target) + r"\b", n) is not None)] if i not in exact]
    nf = {f(n) for n in (noted or ())}
    club = (lambda i: f(universe.at[i, "clube"])) if "clube" in universe else (lambda i: "")
    role = (lambda i: universe.at[i, "papel"]) if "papel" in universe else (lambda i: None)
    cand = []
    # ordem: clube citado > nome exato na posição > nome contido na posição > quem tem nota de mercado > exato > contido
    for pool in ([i for i in exact + contained if club_hint and club_hint in club(i)],
                 [i for i in exact if roles and role(i) in roles],
                 [i for i in contained if roles and role(i) in roles],
                 [i for i in exact + contained if f(universe.at[i, "nome"]) in nf],
                 exact, contained):
        if pool:
            cand = pool
            break
    if noted and len(cand) > 1:
        cand = [i for i in cand if f(universe.at[i, "nome"]) in nf] or cand
    # o MESMO atleta em duas fontes ("Tigres" × "Tigres UANL"): mesmo nome, posição e clube contido → uma linha
    if len(cand) > 1 and len({f(universe.at[i, "nome"]) for i in cand}) == 1 and len({role(i) for i in cand}) == 1:
        cl = [club(i) for i in cand]
        if all(a in b or b in a for a in cl for b in cl):
            mins = pd.to_numeric(universe.loc[cand, "minutos_12m"], errors="coerce").fillna(0) \
                if "minutos_12m" in universe else pd.Series(0, index=cand)
            return mins.idxmax()
    if not cand:
        return None
    if len(cand) > 1:
        q = pd.to_numeric(universe.loc[cand, "minutos_12m"], errors="coerce").fillna(0) \
            if "minutos_12m" in universe else pd.Series(0, index=cand)
        top = q.sort_values(ascending=False, kind="stable")
        if top.iloc[1] > 0 and top.iloc[0] < 3 * top.iloc[1]:
            return list(top.index)
        return top.index[0]
    return cand[0]


def for_club(x: Dict[str, Any], universe: pd.DataFrame, finance: Dict[str, Any], all_notes=None,
             situations=("A", "B", "C"), **kw) -> List[Dict[str, Any]]:
    """Oportunidades para cada posição do raio-X com a situação pedida (A/B primeiro)."""
    refs = R.reference(universe) if universe is not None and not universe.empty else {}
    out = []
    for g in x.get("grupos", []):
        if g["situacao"] in situations:
            out.append(scan(universe, g, x.get("clube") or "", finance, all_notes, refs=refs, **kw))
    return out
