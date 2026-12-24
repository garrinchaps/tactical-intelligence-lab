"""Rodada 34 · L4 — a âncora das notas (`overall.anchor_to_references`) ficou 23–47× mais rápida SEM mudar nada.

Na base real, a 1ª pergunta do Raio-X levava ~49 s; o perfil mostrou 9,8 s só aqui (cada referência "Nome|Clube"
percorria o elenco inteiro três vezes e cada nome era resolvido 4×). Este teste guarda a regra ANTIGA (lenta) como
referência e confere que a nova acha exatamente as mesmas linhas — homônimos, apelidos, nome contido, clube errado,
Barcelona × Barcelona SC, clube vazio."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.data_lake.ids import player_core, team_core
from src.scout import overall as O


def _old_rows_for(d: pd.DataFrame, name: str):
    """A regra da rodada 27x/31, copiada como estava (lenta), só para comparar."""
    core = d["_core"].astype(str) if "_core" in d else d["nome"].astype(str).map(player_core)
    counts = core.value_counts()
    m12 = O._col(d, "minutos_12m").fillna(0)
    club_core = d["clube"].fillna("").astype(str).map(lambda x: team_core(x) if x.strip() else "")
    if "|" in name:
        nm, cl = name.split("|", 1)
        c, k = player_core(nm), team_core(cl)
        in_club = [i for i in d.index if club_core.get(i, "") == k]
        hit = [i for i in in_club if core.get(i) == c]
        if "apelidos_core" in d:
            hit += [i for i in in_club if c in str(d.at[i, "apelidos_core"] or "").split("|")]
        hit += [i for i in in_club if set(c.split()) <= set(str(core.get(i, "")).split())]
        hit = list(dict.fromkeys(hit))
        hit = O._same_club_only(d, hit, cl)
        return [max(hit, key=lambda i: m12[i])] if hit else []
    c = player_core(name)
    hit = core.index[core == c]
    if len(hit) == 0:
        return []
    if len(c.split()) < 2 and counts.get(c, 0) > 1:
        played = [i for i in hit if m12[i] > 0]
        return played if len(played) == 1 else []
    if len(hit) > 1:
        return [max(hit, key=lambda i: m12[i])]
    return list(hit)


def _market(seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = [{"nome": "Otávio", "clube": "Cruzeiro"}, {"nome": "Otavio Costa", "clube": "Cruzeiro"},
            {"nome": "Otávio", "clube": "Paris FC"}, {"nome": "Kaiki Bruno", "clube": "Como"},
            {"nome": "Kaiki", "clube": "Cruzeiro"}, {"nome": "Pedri", "clube": "Barcelona"},
            {"nome": "Pedri", "clube": "Barcelona SC"}, {"nome": "Fred", "clube": None},
            {"nome": "Fred", "clube": "Atlético Mineiro"}, {"nome": "Gabriel", "clube": "Arsenal"}]
    targets = list(O.REFERENCE_TARGETS)[:120] + list(O.POTENTIAL_TARGETS)[:40]
    clubs = ["Cruzeiro", "Barcelona", "Barcelona SC", "Como", "Palmeiras", "Arsenal", "Outro FC"]
    for t in targets:
        nm, cl = (t.split("|", 1) + [None])[:2]
        rows.append({"nome": nm, "clube": cl or rng.choice(clubs)})
        if rng.random() < .35:
            rows.append({"nome": nm, "clube": rng.choice(clubs)})
    rows += [{"nome": f"Fulano {i}", "clube": rng.choice(clubs)} for i in range(400)]
    d = pd.DataFrame(rows)
    n = len(d)
    d["minutos_12m"] = rng.integers(0, 3000, n).astype(float)
    d.loc[d.sample(frac=.15, random_state=seed).index, "minutos_12m"] = 0.0
    d["qualidade"] = rng.normal(66, 8, n)
    d["potencial"] = d["qualidade"] + rng.uniform(0, 9, n)
    d["apelidos_core"] = np.where(rng.random(n) < .06, "otavio|kaiki", None)
    d["fonte_qualidade"] = ""
    return d


def test_nova_ancora_acha_as_mesmas_linhas_que_a_antiga():
    for seed in (1, 2, 3):
        d = _market(seed)
        names = list(O.REFERENCE_TARGETS) + list(O.POTENTIAL_TARGETS) + list(O.REFERENCE_CEILINGS)
        names += ["Otávio|Cruzeiro", "Kaiki|Como", "Pedri|Barcelona", "Fred", "Fred|Atlético Mineiro", "Ninguém"]
        expected = {nm: _old_rows_for(d, nm) for nm in names}
        out = O.anchor_to_references(d.copy())
        # mesma linha ajustada ⇔ mesmo resultado: recalcula a nota com a regra antiga e compara a tabela inteira
        q = O._col(d, "qualidade").copy()
        for name, target in O.REFERENCE_TARGETS.items():
            for i in expected[name]:
                if pd.isna(q[i]) or abs(float(q[i]) - target) <= 1:
                    continue
                w = O.ANCHOR_WEIGHT_CLUB if "|" in name else O.ANCHOR_WEIGHT
                q[i] = round((1 - w) * float(q[i]) + w * target)
        for name, cap in O.REFERENCE_CEILINGS.items():
            for i in expected[name]:
                if pd.notna(q[i]) and q[i] > cap:
                    q[i] = float(cap)
        pd.testing.assert_series_equal(out["qualidade"], q, check_names=False)


def test_homonimo_de_outro_clube_continua_fora():
    d = _market(4)
    out = O.anchor_to_references(d.copy())
    paris = d.index[(d["nome"] == "Otávio") & (d["clube"] == "Paris FC")]
    assert (out.loc[paris, "qualidade"] == d.loc[paris, "qualidade"]).all()
    sc = d.index[(d["nome"] == "Pedri") & (d["clube"] == "Barcelona SC")]
    assert (out.loc[sc, "qualidade"] == d.loc[sc, "qualidade"]).all()
