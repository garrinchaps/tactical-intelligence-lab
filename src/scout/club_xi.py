"""
Rodada 27p — Clube × clube pelo elenco: o melhor 11 de cada time pela qualidade (OVR do Scout) ou pelo potencial, frente a
frente posição por posição, e os jogadores de maior potencial por posição. Usa só o universo do Scout (mesma nota de todo
o app). Escolha do 11 = algoritmo húngaro (máximo de Σ nota × encaixe na posição), o mesmo princípio da Escalação.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
import pandas as pd

FORMATIONS: Dict[str, List[str]] = {
    "4-3-3": ["GK", "RB", "CB", "CB", "LB", "DM", "CM", "CM", "RW", "ST", "LW"],
    "4-2-3-1": ["GK", "RB", "CB", "CB", "LB", "DM", "CM", "RW", "AM", "LW", "ST"],
    "4-4-2": ["GK", "RB", "CB", "CB", "LB", "RM", "CM", "CM", "LM", "ST", "ST"],
    "3-5-2": ["GK", "CB", "CB", "CB", "RWB", "DM", "CM", "CM", "LWB", "ST", "ST"],
}
SLOT_PT = {"GK": "Goleiro", "RB": "Lateral-direito", "LB": "Lateral-esquerdo", "CB": "Zagueiro", "RWB": "Ala direito",
           "LWB": "Ala esquerdo", "DM": "Volante", "CM": "Meio-campista", "AM": "Meia ofensivo", "RM": "Meia-direita",
           "LM": "Meia-esquerda", "RW": "Ponta-direita", "LW": "Ponta-esquerda", "ST": "Centroavante"}
FAMILY = {"GK": "GK", "CB": "DEF", "RB": "FB", "LB": "FB", "RWB": "FB", "LWB": "FB", "DM": "MID", "CM": "MID",
          "AM": "AM", "RM": "WIDE", "LM": "WIDE", "RW": "WIDE", "LW": "WIDE", "ST": "ST"}
GROUP_PT = {"GK": "Goleiros", "DEF": "Zagueiros", "FB": "Laterais e alas", "MID": "Volantes e meio-campistas",
            "AM": "Meias ofensivos", "WIDE": "Pontas e meias abertos", "ST": "Centroavantes"}
# encaixe de quem joga na posição X atuando na posição Y (mesmo princípio de squad/formations: 1 = posição dele)
NEAR = {
    ("RB", "RWB"): .95, ("LB", "LWB"): .95, ("RB", "LB"): .7, ("RWB", "RW"): .7, ("LWB", "LW"): .7,
    ("RB", "CB"): .6, ("LB", "CB"): .6, ("DM", "CB"): .65, ("DM", "CM"): .9, ("CM", "AM"): .85, ("AM", "CM"): .85,
    ("CM", "DM"): .85, ("AM", "ST"): .7, ("RW", "LW"): .8, ("RW", "RM"): .95, ("LW", "LM"): .95, ("RM", "RW"): .9,
    ("LM", "LW"): .9, ("RW", "ST"): .7, ("LW", "ST"): .7, ("AM", "RW"): .75, ("AM", "LW"): .75, ("RM", "LM"): .8,
    ("ST", "AM"): .6, ("CB", "DM"): .55,
}


# rodada 28m: posição GENÉRICA (G/D/M/F da API-Football, "Defender"...) não é posição — antes valia .3 em tudo e o
# húngaro punha Kaio Jorge na lateral e Gerson na zaga. Genérica só encaixa no próprio setor e sempre abaixo da precisa.
GENERIC = {"G": {"GK": 1.0}, "D": {"CB": .7, "RB": .65, "LB": .65, "RWB": .6, "LWB": .6},
           "M": {"DM": .7, "CM": .72, "AM": .68, "RM": .6, "LM": .6},
           "F": {"ST": .72, "RW": .65, "LW": .65, "AM": .5}}
WORDS = {"GOALKEEPER": "G", "GOLEIRO": "G", "DEFENDER": "D", "DEFENSOR": "D", "MIDFIELDER": "M", "MEIO-CAMPO": "M",
         "MEIO CAMPO": "M", "FORWARD": "F", "ATTACKER": "F", "ATACANTE": "F", "CENTRE-BACK": "CB", "CENTER BACK": "CB",
         "ZAGUEIRO": "CB", "LEFT-BACK": "LB", "LATERAL-ESQUERDO": "LB", "RIGHT-BACK": "RB", "LATERAL-DIREITO": "RB",
         "DEFENSIVE MIDFIELD": "DM", "VOLANTE": "DM", "CENTRAL MIDFIELD": "CM", "ATTACKING MIDFIELD": "AM",
         "MEIA": "AM", "LEFT WINGER": "LW", "RIGHT WINGER": "RW", "PONTA-ESQUERDA": "LW", "PONTA-DIREITA": "RW",
         "CENTRE-FORWARD": "ST", "CENTROAVANTE": "ST", "STRIKER": "ST", "GK": "GK"}


def pos_code(row) -> str:
    """Melhor posição conhecida: a primeira PRECISA entre papel/posição; senão a genérica (G/D/M/F)."""
    generic = ""
    for col in ("papel", "posicao", "posicao_principal", "position"):
        v = str((row.get(col) if hasattr(row, "get") else "") or "").strip().upper()
        v = WORDS.get(v, v)
        if v in FAMILY:
            return v
        if v in GENERIC and not generic:
            generic = v
    return generic


def fit(pos: str, slot: str) -> float:
    pos, slot = str(pos or "").upper(), str(slot or "").upper()
    pos = WORDS.get(pos, pos)
    if pos in GENERIC:
        return GENERIC[pos].get(slot, 0.0)
    if pos == slot:
        return 1.0
    if "GK" in (pos, slot):
        return 0.0
    v = NEAR.get((pos, slot)) or NEAR.get((slot, pos))
    if v:
        return v
    if not pos:
        return .2
    return .75 if FAMILY.get(pos) == FAMILY.get(slot) else (.15 if {FAMILY.get(pos), FAMILY.get(slot)} & {"DEF", "ST"}
                                                         and FAMILY.get(pos) != FAMILY.get(slot) else .3)


def club_rows(u: pd.DataFrame, club: str) -> pd.DataFrame:
    """Jogadores do universo do Scout que estão no clube (mesmo núcleo de nome do clube)."""
    if u is None or u.empty or not club:
        return pd.DataFrame()
    from src.data_lake.ids import team_core

    want = team_core(club)
    clubs = u["clube"].fillna("").astype(str)
    cmap = {c: team_core(c) for c in clubs.unique()}
    rows = u[clubs.map(cmap) == want]
    return rows.drop_duplicates(subset=[c for c in ("_core", "nome") if c in rows][:1] or None)


def best_xi(rows: pd.DataFrame, formation: str = "4-3-3", by: str = "qualidade") -> pd.DataFrame:
    """11 que maximiza Σ valor × encaixe. Sem valor (lacuna) não entra. Posição vazia aparece como lacuna."""
    slots = FORMATIONS.get(formation, FORMATIONS["4-3-3"])
    if rows is None or rows.empty or by not in rows:
        return pd.DataFrame({"slot": slots, "posicao_pt": [SLOT_PT.get(s, s) for s in slots]})
    r = rows[pd.to_numeric(rows[by], errors="coerce").notna()].reset_index(drop=True)
    if r.empty:
        return pd.DataFrame({"slot": slots, "posicao_pt": [SLOT_PT.get(s, s) for s in slots]})
    val = pd.to_numeric(r[by], errors="coerce").to_numpy(float)
    pos = [pos_code(row) for row in r.to_dict("records")]
    M = np.array([[val[i] * fit(pos[i], s) for s in slots] for i in range(len(r))])
    from scipy.optimize import linear_sum_assignment

    ri, ci = linear_sum_assignment(-M)
    out = []
    used = dict(zip(ci, ri))
    for j, s in enumerate(slots):
        i = used.get(j)
        if i is None or M[i, j] <= 0:
            out.append({"slot": s, "posicao_pt": SLOT_PT.get(s, s)})
            continue
        row = r.iloc[i]
        out.append({"slot": s, "posicao_pt": SLOT_PT.get(s, s), "nome": row.get("nome"), "posicao": pos[i],
                    "idade": row.get("idade"), "qualidade": row.get("qualidade"), "potencial": row.get("potencial"),
                    "encaixe": round(fit(pos[i], s), 2), "fora_de_posicao": pos[i] != s,
                    # mesma regra do campinho do pré-jogo: fora da posição perde até 8 pontos pelo encaixe
                    "valor_na_posicao": round(float(val[i]) - 8 * (1 - fit(pos[i], s)), 1)})
    return pd.DataFrame(out)


def head_to_head(xa: pd.DataFrame, xb: pd.DataFrame, by: str = "qualidade") -> Dict[str, object]:
    """Posição por posição: quem é melhor; média do 11 e placar das posições."""
    rows, wa, wb = [], 0, 0
    for a, b in zip(xa.to_dict("records"), xb.to_dict("records")):
        va, vb = a.get("valor_na_posicao", a.get(by)), b.get("valor_na_posicao", b.get(by))
        va = None if va is None or pd.isna(va) else float(va)
        vb = None if vb is None or pd.isna(vb) else float(vb)
        win = None
        if va is not None and vb is not None and va != vb:
            win = "A" if va > vb else "B"
            wa, wb = wa + (win == "A"), wb + (win == "B")
        rows.append({"posicao": a.get("posicao_pt"), "a": a.get("nome"), "va": va, "b": b.get("nome"), "vb": vb,
                     "melhor": win})
    col = "valor_na_posicao"
    ma = pd.to_numeric(xa.get(col, pd.Series(dtype=float)), errors="coerce").mean()
    mb = pd.to_numeric(xb.get(col, pd.Series(dtype=float)), errors="coerce").mean()
    return {"linhas": rows, "placar": (wa, wb), "media": (None if pd.isna(ma) else round(float(ma), 1),
                                                         None if pd.isna(mb) else round(float(mb), 1))}


def top_potential_by_group(rows: pd.DataFrame, n: int = 3) -> Dict[str, pd.DataFrame]:
    """Os n de maior potencial em cada grupo de posição (desempate: mais jovem)."""
    if rows is None or rows.empty or "potencial" not in rows:
        return {}
    r = rows.assign(_g=rows["posicao"].fillna("").astype(str).str.upper().map(FAMILY),
                    _p=pd.to_numeric(rows["potencial"], errors="coerce"),
                    _i=pd.to_numeric(rows.get("idade"), errors="coerce"))
    r = r[r["_g"].notna() & r["_p"].notna()]
    out = {}
    for g in ("GK", "DEF", "FB", "MID", "AM", "WIDE", "ST"):
        x = r[r["_g"] == g].sort_values(["_p", "_i"], ascending=[False, True]).head(n)
        if not x.empty:
            out[GROUP_PT[g]] = x[[c for c in ("nome", "posicao", "idade", "qualidade", "potencial") if c in x]]
    return out


def club_options(u: Optional[pd.DataFrame], q: str, limit: int = 12) -> List[str]:
    if u is None or u.empty or len(q.strip()) < 2:
        return []
    from src.data_lake.ids import team_core

    qc = team_core(q)
    vc = u["clube"].dropna().astype(str).value_counts()
    hits = [c for c in vc.index if qc and (qc in team_core(c) or q.lower() in c.lower())]
    return hits[:limit]
