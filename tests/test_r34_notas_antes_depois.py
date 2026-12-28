"""Rodada 34 — quanto as correções mudam as notas do app: a mesma base montada com o código de antes e com o de agora
(`validation.ratings_compare`, `scripts/antes_depois_notas.py`). A decisão de juntar o PR é do dono; o efeito tem de estar à vista."""

import json

import numpy as np
import pandas as pd
import pytest

from src.validation import ratings_compare as RC


def market(rows):
    cols = ["transfermarkt_id", "fotmob_id", "nome", "clube", "papel", "qualidade", "minutos_12m"]
    d = pd.DataFrame(rows, columns=cols)
    return d.assign(_core=d["nome"].str.lower(), potencial=d["qualidade"], rating_12m=7.0, jogos_12m=10)


def test_a_mesma_pessoa_e_achada_pelo_id_e_as_linhas_repetidas_contam():
    a = market([(1, None, "Ana Silva", "AZ", "ST", 70, 1000), (None, 50, "Ana Silva", "AZ Alkmaar", "ST", 60, 1000),
                (2, None, "Bia", "PSV", "GK", 65, 900), (None, 7, "Caio", "Ajax", "CB", 55, 300), (None, None, "Dora", "NEC", "CB", 50, 90)])
    b = market([(1, 50, "Ana Silva", "AZ", "ST", 74, 1000), (2, None, "Bia", "PSV", "GK", 65, 900),
                (None, 7, "Caio Jr", "Ajax", "CB", 57, 300), (None, None, "Elis", "NEC", "CB", 51, 90)])
    p, n = RC.pair(a, b)
    assert sorted(zip(p["a"], p["b"])) == [(0, 0), (2, 1), (3, 2)]
    assert n == {"antes": 5, "depois": 4, "pares": 3, "repetidas_antes": 1, "repetidas_depois": 0, "so_antes": 1, "so_depois": 1}


def test_id_repetido_nao_liga_a_ninguem_por_ele():
    """Duas linhas com o mesmo id: não dá para dizer qual é a par; vale o próximo critério (nome e clube)."""
    a = market([(1, None, "Ana", "AZ", "ST", 70, 10), (1, None, "Ana B", "PSV", "ST", 60, 10)])
    b = market([(1, None, "Ana", "AZ", "ST", 71, 10)])
    p, n = RC.pair(a, b)
    assert list(zip(p["a"], p["b"])) == [(0, 0)] and n["repetidas_antes"] == 1


def test_mudanca_separa_quem_ganhou_e_quem_perdeu_a_nota():
    x, y = pd.Series([70, 70, 70, np.nan, 50, np.nan]), pd.Series([70, 73, 64, 60, np.nan, np.nan])
    r = RC.shift(x, y)
    assert (r["n"], r["ganhou"], r["perdeu"]) == (3, 1, 1)
    assert r["mediana"] == 0 and r["mudou"] == {"1": 2, "3": 2, "5": 1}
    assert RC.shift(x[:0], y[:0])["mediana"] is None


def test_topo_em_comum_usa_os_pares():
    a = market([(i, None, f"P{i}", "X", "ST", 90 - i, 900) for i in range(20)])
    b = a.assign(qualidade=[90 - i for i in range(10)] + [99] + [89 - i for i in range(11, 20)]).iloc[::-1].reset_index(drop=True)
    p, _ = RC.pair(a, b)
    assert RC.top(a, b, p, "qualidade", (5, 11, 50)) == {"5": [4, 5], "11": [11, 11], "50": [20, 20]}


def test_listas_dos_motores_contam_quem_entra_e_quem_sai():
    who = lambda i, tm=None, fm=None: {"tm": tm, "fm": fm, "nome": f"p{i}", "clube": "x"}
    a = {"AZ|ST": {"A": [who(1, tm=1), who(2)], "B": [who(3, fm=3)]}, "AZ|GK": {"A": [who(9)], "B": []}}
    b = {"AZ|ST": {"A": [{**who(8, tm=1), "clube": "y"}, who(4)], "B": [{**who(7, tm=77, fm=3)}]}, "AZ|GK": {"A": [who(9)], "B": []}}
    r = RC.lists(a, b)
    assert r["A"] == {"buscas": 2, "iguais": 1, "antes": 3, "depois": 3, "em_comum": 2, "entram": 1, "saem": 1}
    assert r["B"]["em_comum"] == 1 and r["B"]["iguais"] == 2


def ranking(rows, val):
    d = pd.DataFrame(rows, columns=["core", "comp", "season", "team_name", "family", "minutes", "geral_entre_ligas"])
    return {"jogadores": d.assign(desempenho_90=d["geral_entre_ligas"], player_name=d["core"]), "validacao": val, "jogos": 9}


def test_rankings_minutos_funcao_e_estabilidade_antes_e_depois():
    a = ranking([("ana", "L", "26", "AZ", "ST", 900, 60.0), ("ana", "L", "26", "AZ Alkmaar", "", 900, np.nan), ("bia", "L", "26", "PSV", "", 500, 50.0)],
                {"estabilidade_turnos": .48, "estabilidade_n": 100, "estabilidade_por_familia": {"GK": {"r": .14, "n": 30}}})
    b = ranking([("ana", "L", "26", "AZ", "ST", 900, 66.0), ("bia", "L", "26", "PSV", "GK", 500, 50.0)],
                {"estabilidade_turnos": .55, "estabilidade_n": 90, "estabilidade_por_familia": {"GK": {"r": .3, "n": 40}, "ST": {"r": .5, "n": 20}}})
    r = RC.rankings(a, b)
    assert r["linhas"] == [3, 2] and r["minutos"] == [2300, 1400] and r["com_funcao"] == [1, 2] and r["com_nota"] == [2, 2]
    assert r["familias"]["GK"] == {"com_nota": [0, 1], "estabilidade": [{"r": .14, "n": 30}, {"r": .3, "n": 40}]}
    assert r["nota"]["n"] == 1                       # "ana" tem duas linhas antes: não dá para parear


def test_nivel_das_competicoes_mostra_o_que_mudou_e_quantos_jogadores_o_sustentam():
    lv = lambda c, used, prior, n: {"comp": c, "nivel": used, "nivel_previo": prior, "nivel_aprendido": used, "pares": n, "base": "modelo aprendido"}
    a, b = ranking([("ana", "L", "26", "AZ", "ST", 900, 60.0)], {}), ranking([("ana", "L", "26", "AZ", "ST", 900, 60.0)], {})
    a["niveis"] = [lv("La Liga 2", .9, .96, 180), lv("La Liga", .96, .96, 300), lv("Só antes", .6, .6, 4)]
    b["niveis"] = [lv("La Liga 2", .7, .64, 175), lv("La Liga", .95, .96, 300), lv("Nova", .5, .6, 2)]
    r = RC.rankings(a, b)["niveis"]
    assert r["La Liga 2"] == {"previo": [.96, .64], "usado": [.9, .7], "pares": [180, 175]}
    assert r["Só antes"]["usado"] == [.6, None] and r["Nova"]["usado"] == [None, .5]
    m = market([(1, None, "Ana", "AZ", "ST", 70, 900)])
    text = RC.to_md(RC.compare((m, a, {}), (m, b, {})))
    assert "| La Liga 2 | 0,96 → 0,64 | 0,9 → 0,7 | 180 → 175 |" in text and "| La Liga |" not in text
    assert "3 competições nos dois" not in text and "2 competições nos dois" in text


def test_estabilidade_sem_conta_aparece_como_lacuna():
    """Todas as notas iguais numa metade: a correlação não existe. O texto diz "—", nunca "nan"."""
    a = market([(1, None, "Ana", "AZ", "ST", 70, 900)])
    ev = ranking([("ana", "L", "26", "AZ", "ST", 900, 60.0)], {"estabilidade_turnos": float("nan"), "estabilidade_n": 30,
                                                                 "estabilidade_por_familia": {"ST": {"r": float("nan"), "n": 30}}})
    text = RC.to_md(RC.compare((a, ev, {}), (a, ev, {})))
    assert "nan" not in text.lower() and "— (n=30)" in text


def test_o_texto_publico_nao_leva_nome_nem_valor():
    a = market([(i, None, f"Fulano{i}", "Clube", "ST", 60 + i, 900) for i in range(12)]).assign(valor_mercado_eur=1e6)
    b = a.assign(qualidade=a["qualidade"] + 4)
    ev = ranking([("fulano1", "L", "26", "Clube", "ST", 900, 60.0)], {})
    lists = {"Clube|ST": {"A": [{"tm": 1, "fm": None, "nome": "Fulano1", "clube": "Clube"}]}}
    s = RC.compare((a, ev, lists), (b, ev, lists))
    text = RC.to_md(s) + json.dumps(s, ensure_ascii=False, default=float)
    assert "Fulano" not in text and "fulano" not in text and "valor" not in text.lower()
    assert "12" in text and "Raio-X" in text
    names = RC.movers(a, b, RC.pair(a, b)[0], 3)
    assert len(names) >= 3 and "Fulano" in names[0] and "1000000" not in "".join(names)


def parts(d, **kw):
    """O mercado como a fotografia do Scout guarda: os pedaços da nota ao lado dela."""
    base = dict(clube_liga="Argentina — Liga Profesional", idade=22.0, valor_mercado_eur=3e6, ovr_desempenho=60.0, ovr_nivel=70.0)
    return d.assign(**{k: kw.get(k, [v] * len(d)) for k, v in base.items()})


def test_cada_mudanca_de_nota_diz_o_que_mudou():
    rows = [(i, None, n, "San Lorenzo", "LB", q, 1500) for i, (n, q) in enumerate([("Um", 67), ("Dois", 70), ("Tres", 60), ("Quatro", 60), ("Cinco", 80)], 1)]
    a = parts(market(rows))
    b = parts(market(rows).assign(qualidade=[46, 60, 66, 54, 80], papel=["LB", "LB", "CB", "LB", "LB"], minutos_12m=[1500, 1500, 3000, 1500, 1500]),
              valor_mercado_eur=[np.nan, 3e6, 3e6, 3e6, 3e6], ovr_nivel=[70, 55, 70, 70, 70], clube_liga=["Argentina — Liga Profesional", "Primera B", *["Argentina — Liga Profesional"] * 3])
    p = RC.pair(a, b)[0]
    c = RC.causes(a, b, p)
    assert c["descem"]["n"] == 3 and c["sobem"]["n"] == 1                                   # quem não mudou 5 pontos fica de fora
    assert c["descem"]["o_que"] == {"valor de mercado": 1, "liga": 1, "nível": 1, "nada dele": 1}
    assert c["sobem"]["o_que"] == {"função": 1, "minutos": 1}
    line = next(x for x in RC.movers(a, b, p, 5) if x.startswith("- Um "))
    assert "mudou: valor de mercado (tinha → não tem)" in line and "3000000" not in line and "3e" not in line
    assert "liga Argentina — Liga Profesional → Primera B; nível 70 → 55" in next(x for x in RC.movers(a, b, p, 5) if x.startswith("- Dois "))
    assert "mudou: nada dele (só a régua)" in next(x for x in RC.movers(a, b, p, 5) if x.startswith("- Quatro "))


def test_o_que_mudou_vai_para_o_texto_publico_sem_nome():
    a = parts(market([(i, None, f"Fulano{i}", "Clube", "ST", 60 + i, 900) for i in range(12)]))
    b = a.assign(qualidade=a["qualidade"] - 7, ovr_nivel=50.0)
    lists = {"Clube|ST": {"A": []}}
    s = RC.compare((a, ranking([("fulano1", "L", "26", "Clube", "ST", 900, 60.0)], {}), lists), (b, ranking([("fulano1", "L", "26", "Clube", "ST", 900, 60.0)], {}), lists))
    text = RC.to_md(s)
    assert "| nível | 12 de 12 (100%) | — |" in text and "Fulano" not in text


def test_jogos_pela_selecao_antes_e_depois():
    rows = [(i, None, f"Fulano{i}", "Clube", "ST", 70, 900) for i in range(5)]
    a = market(rows).assign(selecao_principal_jogos=[4, 6, 2, np.nan, 3])
    b = market(rows).assign(selecao_principal_jogos=[2, 6, 3, 1, np.nan])
    r = ranking([("fulano1", "L", "26", "Clube", "ST", 900, 60.0)], {})
    s = RC.compare((a, r, {}), (b, r, {}))
    assert s["scout"]["selecao"] == {"pares": 3, "igual": 1, "menos": 1, "mais": 1, "ganha": 1, "perde": 1}
    assert "Jogos pela seleção principal em três anos, de quem tem nos dois (3): iguais 1 de 3 (33%), menos 1 de 3 (33%), mais 1 de 3 (33%); passaram a ter 1, deixaram de ter 1." in RC.to_md(s)


def test_quem_perdeu_os_minutos_e_listado_com_quem_pode_ter_ficado_com_eles():
    """Perder os minutos é o sinal de uma pessoa partida em duas: mostra também a linha do mesmo clube com nome parecido, que só existe depois."""
    a = market([(None, 9, "Arnaud Kalimuendo-Muinga", "Forest", "ST", 74, 1537), (2, None, "Bia", "PSV", "GK", 65, 900)])
    b = market([(None, 9, "Arnaud Kalimuendo-Muinga", "Forest", "ST", 59, np.nan), (2, None, "Bia", "PSV", "GK", 65, 900), (3, None, "Arnaud Kalimuendo", "Forest", "ST", 75, 1500)])
    assert RC.lost(a, b, RC.pair(a, b)[0]) == ["- Arnaud Kalimuendo-Muinga (Forest): 1537 → sem minutos; no mesmo clube: Arnaud Kalimuendo 1500"]


@pytest.mark.parametrize("bad", [None, pd.DataFrame()])
def test_mercado_vazio_e_erro_e_nao_zero_mudancas(bad):
    with pytest.raises(ValueError, match="vazio"):
        RC.compare((bad, {}, {}), (market([(1, None, "A", "X", "ST", 1, 1)]), {}, {}))


# ------------------------------------------------------------------------------ a execução na base real
@pytest.fixture()
def AD(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import antes_depois_notas

    return antes_depois_notas


def test_cada_versao_escreve_na_propria_pasta(tmp_path, AD):
    app = tmp_path / "app"
    for d in ("data/processed", "data/lake", "src", ".streamlit/cache"):
        (app / d).mkdir(parents=True)
    for f in ("evaluations.parquet", "scout_universe_v33.pkl", "elo_x.pkl", "jogadoras.json"):
        (app / "data/processed" / f).write_text("da base")
    (app / ".streamlit/secrets.toml").write_text("segredo")
    data = AD.own_data(app / "data", tmp_path / "w/dados")
    work = AD.folder(app, tmp_path / "w/montar", data)
    assert (work / "src").is_symlink() and (work / "data/lake").resolve() == app / "data/lake"
    assert sorted(p.name for p in (work / "data/processed").iterdir()) == ["jogadoras.json"]        # o resto cada versão refaz
    (work / "data/processed/jogadoras.json").write_text("mudou")
    assert (app / "data/processed/jogadoras.json").read_text() == "da base"
    assert (work / ".streamlit").is_dir() and not list((work / ".streamlit").iterdir())              # nem cache de outra versão nem segredo


def test_versao_que_falha_derruba_a_medicao(tmp_path, AD, capsys):
    import subprocess
    import sys

    (tmp_path / "montar.log").write_text("linha 1\nErro: base ocupada")
    job = subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"])
    with pytest.raises(SystemExit, match="montar falhou em: depois"):
        AD.wait({"depois": job}, {"depois": tmp_path}, "montar")
    assert "base ocupada" in capsys.readouterr().out


def test_o_processo_filho_so_aceita_o_codigo_da_versao_pedida(tmp_path):
    """`--montar` com uma raiz sem `src`: abriria o código da outra versão e a comparação daria zero mudanças."""
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, str(root / "scripts/antes_depois_notas.py"), "--montar", str(tmp_path)], capture_output=True, text=True,
                       cwd=tmp_path, env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(root)})
    assert r.returncode != 0 and "código de outra versão" in r.stderr


def test_cada_opcao_da_sondagem_tem_o_seu_passo_e_o_script_existe():
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    text = (root / ".github/workflows/site-diagnostico.yml").read_text(encoding="utf-8")
    steps = set(re.findall(r"inputs\.sondagem == '(\w+)'", text))
    assert steps == {"sim", "34", "cobertura", "28t", "notas", "identidade"} and all(o in text.split("sondagem:")[1][:600] for o in steps)
    scripts = re.findall(r"python \S*tool/(scripts/\w+\.py)", text)
    assert len(scripts) >= 9 and all((root / f).exists() for f in scripts)


def test_linha_sem_clube_ou_com_selecao_no_lugar_do_clube_e_contada():
    """Um jogo de seleção sem id virava uma segunda pessoa sem clube: o mercado tem de mostrar quantas linhas assim existem."""
    a = market([(1, None, "Ana", "AZ", "ST", 70, 900), (None, None, "Ana", "", "ST", 60, 180), (None, None, "Bia", "Brazil", "ST", 60, 180)])
    b = market([(1, None, "Ana", "AZ", "ST", 70, 1080)])
    s = RC.scout(a, b)
    assert s["sem_clube"] == [2, 0]


def test_os_primeiros_do_mercado_antes_e_depois_com_a_colocacao_na_outra_versao():
    a = market([(i, None, f"P{i}", "X", "ST", 90 - i, 900) for i in range(5)])
    b = a.assign(qualidade=[90, 80, 88, 87, 86])
    text = RC.leaders(a, b, RC.pair(a, b)[0], n=3)
    assert text[0].startswith("- antes: 1. P0 90 (depois 1.º, 90) · 2. P1 89 (depois 5.º, 80) · 3. P2 88")
    assert text[1].startswith("- depois: 1. P0 90 (antes 1.º, 90) · 2. P2 88 (antes 3.º, 88)") and len(text) == 2


# ------------------------------------------------------------------ o que é cada linha repetida e por que cada nota sumiu
def split_market():
    a = market([(1, 50, "Sverre Nypan", "City", "CM", 70, 900), (2, 60, "Bia", "PSV", "GK", 65, 900), (3, 70, "Caio", "Ajax", "CB", 60, 400),
                (4, None, "Dino", "NEC", "CB", 55, 0), (5, 80, "Elis", "Lyon", "ST", 66, 700), (6, 90, "Fabi", "Lyon", "", 66, 700)]).assign(idade=[20, 30, 25, 28, 24, 24])
    b = market([(1, None, "Sverre Nypan", "City", "CM", None, None), (None, 50, "Sverre Halseth Nypan", "Boro", "CM", 68, 900),
                (2, 60, "Bia", "PSV", "GK", 65, 900), (None, 61, "Bia", "PSV", "GK", 64, 300), (3, None, "Caio", "Ajax", "CB", None, None),
                (4, None, "Dino", "NEC", "CB", None, 0), (5, 80, "Elis", "Lyon", "ST", None, 700), (6, 90, "Fabi", "Lyon", "", None, 700)])
    return a, b.assign(idade=[20, None, 30, 19, 25, 28, 24, 24])


def test_cada_linha_repetida_diz_de_que_tipo_e():
    a, b = split_market()
    p, n = RC.pair(a, b)
    r = RC.repeated(a, b, p)
    assert n["repetidas_depois"] == len(r["depois"]) == 2 and len(r["antes"]) == 0
    by = {b.at[i, "nome"]: (b.at[j, "nome"], kind, by) for i, j, kind, by in r["depois"].itertuples(index=False)}
    assert by["Sverre Halseth Nypan"] == ("Sverre Nypan", RC.SPLIT, "id da FotMob")
    assert by["Bia"] == ("Bia", RC.AGES, "nome e clube")                              # 30 e 19 anos: podem ser duas pessoas
    assert RC.scout(a, b)["repetidas"]["depois"] == {RC.SPLIT: 1, RC.AGES: 1}


def test_cada_nota_perdida_diz_por_que():
    a, b = split_market()
    p, _ = RC.pair(a, b)
    why = RC.lost_ratings(a, b, p, RC.repeated(a, b, p)["depois"])
    assert {b.at[j, "nome"]: w for _, j, w in why.itertuples(index=False)} == {
        "Sverre Nypan": RC.ELSEWHERE, "Caio": RC.NO_MINUTES, "Dino": RC.ZERO, "Elis": RC.UNRATED, "Fabi": RC.NO_ROLE}
    s = RC.scout(a, b)
    assert sum(s["perdas"].values()) == s["colunas"]["qualidade"]["perdeu"] == 5


def test_o_texto_mostra_as_duas_classificacoes_e_os_nomes_ficam_no_artefato():
    a, b = split_market()
    p, _ = RC.pair(a, b)
    lines = "\n".join(RC.split_people(a, b, p))
    assert "Sverre Halseth Nypan (Boro, 900 min) e Sverre Nypan (City, sem minutos)" in lines and RC.ELSEWHERE in lines
    ev = ranking([("ana", "L", "26", "AZ", "ST", 900, 60.0)], {})
    text = RC.to_md(RC.compare((a, ev, {}), (b, ev, {})))
    assert RC.SPLIT in text and RC.NO_MINUTES in text and "Nypan" not in text


def test_ficha_do_atleta_pedido_mostra_camadas_e_diz_o_que_falta():
    a, b = split_market()
    a["camada_modelo"], b["camada_modelo"] = 66.0, np.nan
    text = "\n".join(RC.case_files(a.assign(valor_mercado_eur=5e6), b.assign(valor_mercado_eur=np.nan), ["Sverre Nypan", "Bia|PSV", "Ninguém"]))
    assert "| nota: modelo | 66 | sem dado |" in text and "| minutos no ano | 900 | sem dado |" in text
    assert "| linhas com esse nome | 1 | 2 |" in text and "| linhas com esse nome | 0 | 0 |" in text
    assert "| valor de mercado | tem | sem dado |" in text and "5000000" not in text and "5e+06" not in text


def test_as_camadas_da_nota_ficam_na_fotografia_sem_mudar_a_nota(AD, monkeypatch):
    from src.scout import overall as O
    from tests.test_r27_overall_base import _universe

    monkeypatch.setattr(O, "finalize_overall", O.finalize_overall)
    monkeypatch.setattr(O, "layer_audit", O.layer_audit)
    plain = O.finalize_overall(_universe(), calibrate_now=False, weights=O.DEFAULT_WEIGHTS)
    for f in ("zscore", "apply_correction", "ladder"):
        monkeypatch.setattr(O, f, getattr(O, f))
    AD.trace_layers()
    out = O.finalize_overall(_universe(), calibrate_now=False, weights=O.DEFAULT_WEIGHTS)
    pd.testing.assert_series_equal(out["qualidade"], plain["qualidade"])
    pd.testing.assert_series_equal(out["camada_fase_recente"], out["qualidade"], check_names=False)
    assert {f"camada_{k}" for k, _ in RC.LAYERS} <= set(out.columns) and out["camada_modelo"].notna().any()


@pytest.mark.parametrize("calibrate", [False, True])
def test_a_conta_da_nota_fecha_e_nao_muda_a_nota(AD, monkeypatch, calibrate):
    from src.scout import overall as O
    from tests.test_r27_overall_base import _universe

    for f in ("finalize_overall", "layer_audit", "zscore", "apply_correction", "ladder"):
        monkeypatch.setattr(O, f, getattr(O, f))
    monkeypatch.setattr(O, "save_report", lambda *a, **k: None)
    kw = {} if calibrate else {"calibrate_now": False, "weights": O.DEFAULT_WEIGHTS}
    plain = O.finalize_overall(_universe(), **kw)
    AD.trace_layers()
    out = O.finalize_overall(_universe(), **kw)
    pd.testing.assert_series_equal(out["qualidade"], plain["qualidade"])
    keys = ("reputacao", "desempenho", "nota_dos_jogos", "nivel")
    share, dev = out[[f"conta_peso_{k}" for k in keys]], out[[f"conta_desvio_{k}" for k in keys]]
    has = out["conta_soma"].notna() & share.notna().all(axis=1)
    assert has.mean() > .5 and share[has].sum(axis=1).between(98, 102).all()
    total = (share.to_numpy() * dev.fillna(0).to_numpy()).sum(axis=1) / 100
    assert np.allclose(total[has], out["conta_soma"][has], atol=.05)
    rated = out["conta_colocacao"].notna()
    order = out.loc[rated].sort_values("conta_colocacao")
    assert order["camada_modelo"].notna().any() and (order["conta_regua"] + order["conta_correcao"]).round(1).is_monotonic_decreasing
