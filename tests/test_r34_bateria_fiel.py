"""3ª conferência do PR #52, achado próprio: a bateria dos 4 motores NÃO media a tela. O comprador dela não tinha estilo,
nacionalidades nem nome (sem rivalidade), as Joias eram uma cópia da regra da aba que já tinha envelhecido, e o Top 5
entrava sem os filtros da aba. Aqui: uma regra só, e o registro dos motores não muda resultado nenhum."""

import numpy as np
import pandas as pd
import pytest

from src.recruitment import decide as Dc
from src.recruitment import opportunities as OP
from src.recruitment import profile as PR
from src.recruitment import squad_intel as SI
from src.scout import engine as E
from src.scout.ordering import rank_by
from src.scout.trace import Trace

NATS = ["Brazil", "Spain", "France", None]


def market(n=900, seed=3, holes=.12):
    """Mercado com lacunas de verdade (nota, idade, potencial, valor, minutos), homônimos e linhas repetidas."""
    rng = np.random.default_rng(seed)
    q = rng.integers(60, 86, n).astype(float)
    age = rng.uniform(16.5, 36, n).round(1)
    u = pd.DataFrame({
        "nome": [f"Jogador {i % (n - 40):04d}" for i in range(n)], "pid": [f"p{i}" for i in range(n)],
        "clube": [f"Clube {i % 90}" if i % 90 else "Meu" for i in range(n)], "clube_liga": "Liga X", "clube_pais": "Spain",
        "papel": rng.choice(["CB", "RB", "RWB", "CM", "DM", "ST", None], n), "idade": age, "qualidade": q,
        "potencial": np.where(age < 24, q + rng.integers(0, 14, n), q), "valor_mercado_eur": rng.integers(1, 260, n) * 1e5,
        "minutos_12m": rng.integers(0, 36, n) * 100.0, "confianca_pct": rng.integers(3, 10, n) * 10.0,
        "nacionalidade": rng.choice(NATS, n), "clube_valor_total_eur": rng.choice([2e7, 9e7, 4e8, np.nan], n),
        "historico_ambiguo": rng.random(n) < .03})
    u["potencial_teto"] = u["potencial"] + 1
    for c in ("qualidade", "idade", "potencial", "valor_mercado_eur", "minutos_12m"):
        u.loc[rng.random(n) < holes, c] = np.nan
    u["_core"] = u["nome"].str.lower()
    return u


ROSTER = pd.DataFrame({"nome": ["T1", "T2", "R1", "L1", "M1", "A1"], "_core": ["t1", "t2", "r1", "l1", "m1", "a1"],
                       "papel": ["CB", "CB", "CB", "RB", "CM", "ST"], "idade": [28., 30., 25., 27., 29., 26.],
                       "qualidade": [75., 73., 66., 72., 74., 71.], "potencial": [75., 73., 70., 72., 74., 73.],
                       "minutos_12m": [2800., 2500., 700., 2600., 2400., 2000.], "clube": "Meu", "nacionalidade": "Spain",
                       "valor_mercado_eur": 4e6})
BUYER = {"club_aliases": ["Meu"], "clube": "Meu", "orcamento_proxy_eur": 6e6, "valor_elenco_eur": 60e6,
         "maior_valor_jogador_eur": 9e6, "maior_taxa_5_anos_eur": 7e6, "faixa_proxy_eur": [2e6, 7.5e6],
         "estilo": {"tracos": []}, "nat_market": {"Brazil": (92, ""), "France": (18, "")}}


def _group(u, key="CB"):
    x = SI.xray(ROSTER, u, [], None, club="Meu", club_aliases=["Meu"])
    return next(g for g in x["grupos"] if g["chave"] == key)


def _run(engine, u, trace=None):
    if engine == "raio-x":
        r = OP.scan(u, _group(u), "Meu", {"teto_eur": 7e6, "tipica_eur": 6e6, "nivel": "normal"}, [], ["Meu"],
                    per_band=4, trace=trace)
        return {k: [{a: b for a, b in c.items() if a != "_linha"} for c in v] for k, v in r["faixas"].items()}, r["fora"]
    if engine == "top5":
        return E.recommend(u, [{"papel": "CB", "urgencia": 40}], BUYER, "Spain", "", roster=ROSTER, trace=trace)
    if engine == "recrutamento":
        r = Dc.evaluate(u, PR.from_need({"papel": "CB"}, "Meu", 6e6), buyer=BUYER, buyer_country="Spain", roster=ROSTER,
                        trace=trace)
        return r["ranking"], r["fora_do_perfil"], r["sem_base"], r["filtros"]
    return E.young_gems(u, BUYER, trace=trace)


@pytest.mark.parametrize("engine", ["raio-x", "top5", "recrutamento", "joias"])
def test_registro_nao_muda_o_resultado_e_a_conta_fecha(engine):
    u = market()
    tr = Trace()
    plain, traced = _run(engine, u), _run(engine, u, tr)
    for a, b in zip(*[(x if isinstance(x, tuple) else (x,)) for x in (plain, traced)]):
        if isinstance(a, pd.DataFrame):
            pd.testing.assert_frame_equal(a, b)
        else:
            assert repr(a) == repr(b)
    if engine == "raio-x":                                 # o Raio-X não tem uma ordem só: as faixas são a lista
        tr.ordem = [c["_linha"] for v in OP.scan(u, _group(u), "Meu", {"teto_eur": 7e6, "tipica_eur": 6e6,
                                                                      "nivel": "normal"}, [], ["Meu"], per_band=4,
                                                 trace=Trace())["faixas"].values() for c in v]
    assert tr.balance()["fecha"], tr.balance()
    assert len(tr.ordem) >= 5 and tr.entrada == len(u) and not set(tr.ordem) & set(tr.fora)


def test_registro_diz_a_regra_certa():
    u = market()
    q, idade = u["qualidade"], u["idade"]
    tr = Trace()
    _run("raio-x", u, tr)
    why = pd.Series({i: s for i, (s, _) in tr.fora.items()})
    assert (u.loc[why.index[why == "posicao"], "papel"] != "CB").all()
    assert q[why.index[why == "sem_nota"]].isna().all()
    assert (idade[why.index[why == "idade"]] > 30).all()
    assert (u.loc[why.index[why == "preco"], "valor_mercado_eur"] > 1.5e6).all()
    assert u.loc[why.index[why == "valor_desconhecido"], "valor_mercado_eur"].isna().all()
    assert {"posicao", "proprio_clube", "sem_nota", "nivel", "idade", "preco"} <= set(why)
    tr = Trace()
    _run("recrutamento", u, tr)
    why = pd.Series({i: s for i, (s, _) in tr.fora.items()})
    assert (idade[why.index[why == "idade"]].dropna().between(16, 34) == False).all()        # noqa: E712
    assert (q[why.index[why == "nivel"]] < 72).all() and len(why[why == "nivel"])


def _gems_da_aba_antiga(pool, financial, cap, keep_unknown=True):
    """A regra como estava escrita dentro da aba até a rodada 33 (referência)."""
    num = lambda f, c: pd.to_numeric(f[c], errors="coerce") if c in f else pd.Series(np.nan, index=f.index)
    gems = pool.copy()
    own_value = float(financial.get("valor_elenco_eur") or 0) or None
    gems["potencial_teto"] = num(gems, "potencial").combine_first(num(gems, "potencial_teto"))
    ages = np.floor(pd.to_numeric(gems["idade"], errors="coerce"))
    mv = pd.to_numeric(gems["valor_mercado_eur"], errors="coerce")
    nm = financial.get("nat_market") or {}
    affs = gems["nacionalidade"].map(lambda n: (nm.get(E._first_nat(n)) or (50, ""))[0])
    cv = pd.to_numeric(gems.get("clube_valor_total_eur", pd.Series(np.nan, index=gems.index)), errors="coerce")
    ok = (ages.le(23) & pd.to_numeric(gems["potencial_teto"], errors="coerce").notna()
          & ((mv.isna() & keep_unknown) | mv.le(cap))
          & (affs >= 45) & (cv.isna() | (own_value is None) | (cv <= (own_value or 0) * 1.5)))
    gems = gems[ok].assign(_aff=affs[ok])
    gems = gems.assign(_rank=pd.to_numeric(gems["potencial_teto"], errors="coerce") * .6
                       + pd.to_numeric(gems["qualidade"], errors="coerce").fillna(40) * .25 + gems["_aff"] * .15)
    return rank_by(gems, ["_rank", "confianca_pct"]).head(60)


@pytest.mark.parametrize("keep_unknown", [True, False])
def test_joias_iguais_as_da_aba_antiga(keep_unknown):
    for seed in range(4):
        u = market(seed=seed)
        old, new = _gems_da_aba_antiga(u, BUYER, 5.6e6, keep_unknown), E.young_gems(u, BUYER, 5.6e6, keep_unknown)
        assert new["pid"].tolist() == old["pid"].tolist() and len(new) > 10
        pd.testing.assert_frame_equal(new, old, check_dtype=False)


def test_capacidade_das_joias():
    assert E.gem_capacity(BUYER) == (9e6, 6.8e6)                       # 1,5 × 6 mi; 75% = 6,75 → 6,8 (1 casa, como na aba)
    assert E.gem_capacity({}) == (8e6, 6e6) and E.gem_capacity({"orcamento_proxy_eur": 1e6})[1] == 2e6


def test_joias_sem_potencial_ou_sem_mercado_nao_quebram():
    u = market()
    assert E.young_gems(u.drop(columns=["potencial", "potencial_teto"]), BUYER).empty
    assert E.young_gems(u.iloc[0:0], BUYER).empty and E.young_gems(None, BUYER).empty


def test_comprador_da_aba_tem_tudo_o_que_os_motores_leem(monkeypatch):
    from src.ui.pages import scout as SP

    monkeypatch.setattr(SP, "_nat_market", lambda *a: {"Spain": (100, "mesmo país")})

    class DB:
        def team_version(self, aliases):
            raise RuntimeError("sem identidade tática")               # a aba segue sem ela

    club = {"pais": "Spain", "liga": "LaLiga", "transfermarkt_id": 7}
    b = SP.buyer_context("Meu", ["Meu", "Meu FC"], club, ROSTER.assign(nacionalidade=["Spain", "Brazil"] * 3),
                         pd.DataFrame(), market(), "v1", {"tracos": ["posse"]}, DB(), 2027)
    assert b["clube"] == "Meu" and b["club_aliases"] == ["Meu", "Meu FC"] and b["estilo"] == {"tracos": ["posse"]}
    assert b["estrangeiros_atual"] == 3 and b["nat_market"] == {"Spain": (100, "mesmo país")}
    assert b["temporada_planejada"] == 2027 and b["orcamento_proxy_eur"] > 0
