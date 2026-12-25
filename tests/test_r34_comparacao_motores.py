"""3ª conferência do PR #52, pedidos 2 a 4: os 4 motores com o MESMO comprador, na tela e numa arena justa; toda estatística
com denominador; toda ausência com a causa dada pelo registro do próprio motor. Mercado e elenco sintéticos."""

import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from src.intelligence.agents.provider import FrameProvider
from src.intelligence.agents.team import Coordenador
from src.recruitment import squad_intel as SI
from src.scout import engine as E
from src.scout import roles as R
from src.validation import engine_compare as EC

NATS = ["Brazil", "Spain", "France", None]
FIN = {"teto_eur": 9e6, "tipica_eur": 6e6, "nivel": "normal", "rotulo": "normal", "fonte_verba": "teste", "motivos": [],
       "explica": "teste", "verba_base_eur": 6e6}
LABEL = {"CB": "zagueiro", "RB": "lateral-direito", "CM": "meia central", "ST": "centroavante"}


def market(n=2600, seed=3, holes=.1):
    rng = np.random.default_rng(seed)
    q, age = rng.integers(60, 86, n).astype(float), rng.uniform(16.5, 36, n).round(1)
    u = pd.DataFrame({
        "nome": [f"Jogador {i % (n - 40):04d}" for i in range(n)], "pid": [f"p{i}" for i in range(n)],
        "clube": [f"Clube {i % 90}" if i % 90 else "Meu" for i in range(n)], "clube_liga": "Liga X", "clube_pais": "Spain",
        "papel": rng.choice(["CB", "RB", "RWB", "CM", "DM", "ST", None], n), "idade": age, "qualidade": q,
        "potencial": np.where(age < 24, q + rng.integers(0, 14, n), q), "valor_mercado_eur": rng.integers(1, 120, n) * 1e5,
        "minutos_12m": rng.integers(0, 36, n) * 100.0, "confianca_pct": rng.integers(3, 10, n) * 10.0,
        "nacionalidade": rng.choice(NATS, n), "clube_valor_total_eur": rng.choice([2e7, 9e7, 4e8, np.nan], n),
        "historico_ambiguo": rng.random(n) < .03, "rating_12m": rng.uniform(6.2, 7.6, n)})
    u["potencial_teto"] = u["potencial"] + 1
    for c in ("qualidade", "idade", "potencial", "valor_mercado_eur", "minutos_12m", "rating_12m"):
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


def cell(u, papel="CB", ours=(), **kw):
    from src.ui.pages.scout import _apply_ai_filters

    x = SI.xray(ROSTER, u, [], None, club="Meu", club_aliases=["Meu"])
    age, q, fee = (E.TOP3_DEFAULTS[k] for k in ("age", "q", "fee"))
    rules = (("idade", {"age": age, "stars": True}), ("nota_minima", {"q": q, "stars": True}),
             ("preco", {"fee": fee, "stars": True}), ("patamar", {"stars": False}))
    c = EC.Cell("Meu", papel, ROSTER, BUYER, next(g for g in x["grupos"] if g["chave"] == papel), FIN, ["Meu"], "Spain", "",
                refs=R.reference(u), nossos=lambda d: d[~d["nome"].isin(ours)] if len(d) else d,
                filtros_b=[(s, lambda d, f=f: _apply_ai_filters(d, f)) for s, f in rules])
    return replace(c, **kw)


@pytest.mark.parametrize("papel", list(LABEL))
def test_o_raio_x_comparado_e_o_mesmo_do_chat(papel, tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    from src.recruitment import market_intel as MI

    for seed in (3, 4):
        u = market(seed=seed)
        prov = FrameProvider(u, {"Meu": ROSTER}, buyers={"Meu": BUYER})
        res = Coordenador().run(f"Qual {LABEL[papel]} o Meu deveria contratar?", prov)
        run = EC.raio_x(u, cell(u, papel, financas=MI.club_finance("Meu", BUYER, [])))
        assert u.loc[run.lista, "pid"].tolist() == [c["pid"] for c in res["recomendados"]] and len(run.lista) >= 3
        assert run.trace.balance()["fecha"]


@pytest.mark.parametrize("seed", [3, 5])
def test_na_tela_a_conta_fecha_e_toda_ausencia_tem_causa(seed):
    u = market(seed=seed)
    who = EC.people(u)
    cells = [EC.cell_report(u, cell(u, p, ours=u["nome"][u["papel"] == p].head(3).tolist()), who) for p in LABEL]
    for c in cells:
        for run in c["tela"].values():
            assert run.erro is None and run.trace.balance()["fecha"], (run.motor, run.trace.balance())
    s = EC.summarize(cells, u, who)
    assert all(r["fecha"] and not r["causas"][EC.UNKNOWN] for r in s["tela"]["causas"]) and len(s["tela"]["causas"]) == 12
    by = {r["mostra"] + r["nao_mostra"]: r for r in s["tela"]["causas"]}
    assert by["AD"]["causas"][EC.FILTRO] > 0                     # o Raio-X mostra veteranos; as Joias só até 23 anos
    assert sum(r["ausentes"] for r in by.values()) > 40


@pytest.mark.parametrize("seed", [3, 4, 5, 6])
def test_na_arena_os_mesmos_jogadores_para_todos_e_so_sobra_criterio(seed):
    u = market(seed=seed)
    who = EC.people(u)
    for papel in ("CB", "CM"):
        c = cell(u, papel)
        for label, (lo, hi, engines) in EC.COHORTS.items():
            d, funnel = EC.arena(u, c, lo, hi)
            sizes = [n for _, n in funnel]
            assert sizes == sorted(sizes, reverse=True) and sizes[-1] == len(d) > 5
            assert d["idade"].between(lo, hi).all() and d["minutos_12m"].ge(450).all() and d["papel"].eq(papel).all()
            runs = EC.run_all(d, c, engines)
            assert all(r.erro is None and r.trace.entrada == len(d) and r.trace.balance()["fecha"] for r in runs.values())
            assert EC.leaks(runs) == {}, (papel, label, EC.leaks(runs))
            rows = EC.absences(runs, who, d.index)
            assert {r["causa"] for r in rows} <= {EC.CRITERIO}


def test_vazamento_nao_passa_calado():
    u = market()
    c = cell(u)
    d, _ = EC.arena(u, c, 18, 24)
    bad = d.copy()
    bad.loc[bad.index[:3], "potencial"] = np.nan                 # dado que faltou no meio da medição
    bad.loc[bad.index[:3], "potencial_teto"] = np.nan
    assert EC.leaks(EC.run_all(bad, c, "D")) == {"D": {"sem_potencial": 3}}


def test_motor_que_quebra_aparece_como_erro_e_nao_como_lista_vazia(monkeypatch):
    u = market()

    def boom(*a):
        raise KeyError("Jogador 0001")
    monkeypatch.setitem(EC.ENGINES, "C", boom)
    who = EC.people(u)
    rep = EC.cell_report(u, cell(u), who)
    s = EC.summarize([rep], u, who)
    assert s["motores"]["C"]["erros"] == {"KeyError": 1} and s["motores"]["C"]["sem_nenhum_nome"] == 0
    assert not any("C" in (r["mostra"], r["nao_mostra"]) for r in s["tela"]["causas"])
    assert "KeyError (1)" in EC.to_md(s) and "Jogador" not in EC.to_md(s)


def test_toda_mediana_diz_quantos_tinham_o_dado():
    u = market(holes=.35)
    who = EC.people(u)
    s = EC.summarize([EC.cell_report(u, cell(u, p), who) for p in LABEL], u, who)
    for m, p in s["tela"]["perfil"].items():
        assert p["nomes"] > 0
        for lab, v in {**p["medianas"], "folga": p["folga"]}.items():
            assert v["de"] == p["nomes"] and 0 <= v["n"] <= v["de"], (m, lab)
    a = s["tela"]["perfil"]["A"]["medianas"]
    assert a["nota no ano"]["n"] < a["nota no ano"]["de"]        # 35% sem nota: o denominador mostra
    row = next(x for x in EC.to_md(s).splitlines() if x.startswith("| nota no ano, mediana"))
    assert "⚠️" in row and " de " in row
    for m in EC.NAMES:                                           # e os candidatos, não só os nomes mostrados
        k, n = s["motores"][m]["dados_dos_candidatos"]["valor de mercado"]
        assert 0 < k < n


def test_variavel_que_nao_existe_na_base_e_lacuna_e_nunca_zero():
    u = market().drop(columns=["rating_12m", "clube_valor_total_eur"])
    who = EC.people(u)
    s = EC.summarize([EC.cell_report(u, cell(u), who)], u, who)
    for p in s["tela"]["perfil"].values():
        assert p["medianas"]["nota no ano"] == {"mediana": None, "n": 0, "de": p["nomes"]}
        assert p["dados"]["fim de contrato"] == [0, p["nomes"]]
    assert "sem dado (0 de" in EC.to_md(s)


def test_a_mesma_pessoa_noutra_linha_nao_conta_como_ausente():
    who = pd.Series(["ana", "ana", "bia", "caio"], index=[0, 1, 2, 3])
    x, y = EC.Run("A", ordem=[0, 2], lista=[0, 2]), EC.Run("C", ordem=[1], lista=[1])
    y.trace.out("mesma_pessoa", [0])
    y.trace.out("idade", [2])
    rows = EC.absences({"A": x, "C": y}, who)
    assert [(r["mostra"], r["linha"], r["etapa"], r["causa"]) for r in rows] == [("A", 2, "idade", EC.FILTRO)]
    t = {r["mostra"] + r["nao_mostra"]: r for r in EC.cause_table(rows, [{"A": x, "C": y}], who)}
    assert t["AC"]["em_comum"] == 1 and t["AC"]["ausentes"] == 1 and t["AC"]["fecha"] and t["CA"]["ausentes"] == 0


def test_concordancia_contra_o_sorteio():
    order = list(range(40))
    same = EC.agreement({"A": order, "B": order}, 40)[0]
    assert same["comuns_5"] == 5 and same["rho"] == pytest.approx(1) and same["decisao_igual"] == 40
    rng = np.random.default_rng(1)
    hits = [EC.agreement({"A": list(rng.permutation(40)), "B": list(rng.permutation(40))}, 40)[0]["comuns_10"]
            for _ in range(3000)]
    assert np.mean(hits) == pytest.approx(EC.agreement({"A": order, "B": order}, 40)[0]["sorteio_10"], abs=.1)
    p = EC.pooled([same, {**same, "comuns_5": 0}])[0]
    assert p["celulas"] == 2 and p["top_5"] == {"comuns": 5, "possiveis": 10, "sorteio": 1.2}


def test_o_resumo_publico_nao_tem_nome_de_atleta():
    u = market()
    who = EC.people(u)
    s = EC.summarize([EC.cell_report(u, cell(u, p), who) for p in ("CB", "ST")], u, who)
    text = EC.to_md(s) + json.dumps(s, ensure_ascii=False)
    assert "Jogador" not in text and "Clube 1" not in text and "p12" not in text
    assert "Arena justa" in text and "sorteio daria" in text and "Vazamentos" in text


def test_toda_etapa_usada_nos_motores_tem_causa():
    """Se alguém criar uma etapa nova num motor, a comparação avisa aqui, não com um "não classificado" na base real."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src"
    used = set()
    for f, pats in {"scout/engine.py": [r'trace\.(?:out|drop)\(\s*"(\w+)"', r'stages\.append\(\("(\w+)"', r'^\s+rules = \[\("(\w+)"'],
                    "recruitment/decide.py": [r'trace\.out\("(\w+)"', r'gone\("(\w+)"', r'stage_out\.append\("(\w+)"'],
                    "recruitment/opportunities.py": [r'trace\.out\("(\w+)"', r'gone\("(\w+)"', r'note\("(\w+)"',
                                                     r'^\s+return "(\w+)", line'],
                    "intelligence/agents/team.py": [r'_bar\(.*, "(\w+)"\)$']}.items():
        text = (root / f).read_text(encoding="utf-8")
        for p in pats:
            used |= set(re.findall(p, text, flags=re.M))
    assert len(used) >= 18 and not used - set(EC.STAGES), used - set(EC.STAGES)


# ---------------------------------------------------------------------------------------- o script que roda na base real
class _Prov(FrameProvider):
    def _data(self):
        return {"clubs": pd.DataFrame()}


@pytest.fixture()
def battery(tmp_path, monkeypatch):
    import sys
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import _base_real as BR
    import motores_scout as M
    from src.intelligence.agents import provider as P
    from src.ui import context as CTX
    from src.ui.pages import scout as SP

    info = {"rotulo": "de teste", "caminho": "x", "mb": 1, "partidas": 1, "periodo_partidas": ["2025-01-01"] * 2,
            "atuacoes": 1, "periodo_atuacoes": ["2025-01-01"] * 2, "partidas_com_atuacoes": 1, "nomes_de_jogador": 1,
            "linhas_de_escalacao": 1, "cadastro": {}}
    u = market()
    partial = {k: v for k, v in BUYER.items() if k not in ("estilo", "nat_market", "clube", "club_aliases")}
    prov = _Prov(u, {"Meu": ROSTER}, buyers={"Meu": partial})
    monkeypatch.setattr(BR, "prepare", lambda *a, **k: info)
    monkeypatch.setattr(BR, "check_app_base", lambda i: None)
    monkeypatch.setattr(P, "AppProvider", lambda: prov)
    monkeypatch.setattr(CTX, "get_service", lambda: type("S", (), {"db": None})())
    monkeypatch.setattr(M, "_version", lambda: "v")
    monkeypatch.setattr(SP, "_diagnosis", lambda *a: {"estilo": {"tracos": []}, "necessidades": [{"papel": "CB", "urgencia": 0}]})
    monkeypatch.setattr(SP, "buyer_context", lambda *a: dict(BUYER))
    monkeypatch.setattr(SP, "_loans", lambda *a: [])
    monkeypatch.setattr(M, "CLUBS", ["Meu", "Clube Que Não Existe"])
    monkeypatch.setattr(M, "ROLES", ["CB", "ST"])
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "resumo.md"))
    monkeypatch.chdir(tmp_path)
    return M, tmp_path


def test_a_bateria_roda_inteira_e_so_publica_agregado(battery, capsys):
    M, folder = battery
    assert M.main() == 0
    public = capsys.readouterr().out + (folder / "resumo.md").read_text(encoding="utf-8")
    assert "Jogador" not in public and "2 buscas" in public and "Clube Que Não Existe: LookupError" in public
    assert "Vazamentos (saídas na arena que não são critério; o certo é nenhuma): nenhum." in public
    data = json.loads(public.split("(JSON, sem nomes)\n")[1].split("\n::endgroup::")[0])
    assert data["celulas"] == 2 and set(data["bateria_antiga"]) == {"B", "C", "D"}
    names = (folder / "motores_scout.md").read_text(encoding="utf-8")
    assert "Jogador" in names and "€" not in names.split("## Nomes de cada busca")[1]


def test_a_bateria_nao_mede_com_o_nucleo_ligado(battery, monkeypatch):
    M, _ = battery
    monkeypatch.setenv("TIL_SCOUT_NUCLEO", "1")
    with pytest.raises(SystemExit, match="está ligado"):
        M.main()


def test_urgencia_zero_do_diagnostico_continua_zero(battery):
    M, _ = battery
    from src.intelligence.agents.provider import AppProvider

    ctx = M.club_context(AppProvider(), "Meu", market(), {})
    assert M.cell_for(ctx, "CB").urgencia == 0 and M.cell_for(ctx, "ST").urgencia == 40
