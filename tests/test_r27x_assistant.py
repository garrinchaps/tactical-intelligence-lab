"""Rodada 27x — perguntas frequentes que caíam em leituras vizinhas (teste com 60 perguntas novas × 2 jogos)."""
import pytest

from src.intelligence.lab_ai import benchmark as BM
from src.intelligence.lab_ai import brain as B
from src.intelligence.lab_ai.clean import clean


@pytest.fixture(scope="module")
def box():
    g = BM.atletico_boca()
    return lambda q: B.respond(q, g.meta, None, {}, _game=g)


@pytest.fixture(scope="module")
def lances():
    meta, df = BM._wc_final()
    pt = {"France": "França"}
    return lambda q: B.respond(q, meta, df, {}, pt=lambda t: pt.get(t, t))


def _md(r, q):
    return clean((r or {}).get("markdown", ""), q)


def test_worst_player_is_not_the_best(box, lances):
    q = "qual jogador do França decepcionou?"
    md = _md(lances(q), q)
    assert "pior" in md and "Adrien Rabiot" in md.split("\n")[0]
    q = "qual jogador do Atlético-MG decepcionou?"
    assert "Kevin Castaño" in _md(box(q), q).split("\n")[0]


def test_cards_red_and_violence(box, lances):
    assert _md(lances("teve expulsão?"), "teve expulsão?").startswith("**Não houve expulsão.**")
    md = _md(lances("o jogo foi violento?"), "o jogo foi violento?")
    assert "48 faltas" in md and "6 amarelo" in md
    assert "não traz cartões" in _md(box("teve expulsão?"), "teve expulsão?")        # sem dado = lacuna


def test_penalty_halftime_and_halves(box, lances):
    md = _md(lances("teve pênalti?"), "teve pênalti?")
    assert "3 pênalti" in md and "Messi" in md
    assert "não dá para dizer se houve pênalti" in _md(box("teve pênalti?"), "teve pênalti?")
    assert "No intervalo: Argentina 2 x 0" in _md(lances("qual era o placar no intervalo?"), "x")
    md = _md(lances("a França jogou melhor no primeiro ou no segundo tempo?"), "x")
    assert "2º tempo" in md.split("\n")[0]


def test_metric_words_route_to_the_right_number(box, lances):
    assert "Cruzamentos (tentados): Argentina 17 × 9" in _md(lances("a França cruzou muito?"), "x")
    assert "fora da área" in _md(lances("a França chutou muito de fora?"), "x")
    assert "Precisão de passe" in _md(box("o Atlético-MG errou muitos passes?"), "x")
    md = _md(lances("quem sofreu mais faltas?"), "x")
    assert "faltas sofridas" in md and "De Paul" in md


def test_positions_highlights_grade_and_formation(box, lances):
    md = _md(box("qual lateral mais apoiou o ataque?"), "x")
    assert "Lautaro Blanco" in md.split("\n")[0]
    md = _md(box("o centroavante do Atlético-MG jogou bem?"), "x")
    assert md.count("Centroavante ATL") >= 2 and "Zagueiro ATL" not in md
    assert "Santiago Ascacíbar" in _md(box("quais jogadores do Boca Juniors se destacaram?"), "x")
    assert _md(box("dá uma nota de 0 a 10 para o Atlético-MG"), "x").startswith("**Nota 6,5**")
    assert _md(lances("a França jogou com linha de três?"), "x").startswith("**Não**")


def test_no_tip_with_missing_numbers(box):
    for q in ("o que você mudaria no intervalo no Atlético-MG?", "que mudança tática o Boca Juniors fez no segundo tempo?"):
        md = _md(box(q), q)
        assert "só —" not in md and "parecidos para os dois" not in md


def test_coach_routes_report_known_intent_names(lances):
    assert lances("a Argentina mereceu ganhar?")["intent"] == "veredito"
    assert lances("qual a formação da Argentina?")["intent"] == "formacao"


def test_minutes_ahead_is_one_count_with_extra_time():
    from src.intelligence.lab_ai import analyst_plus as AP
    from src.intelligence.lab_ai import reasoning as R

    meta, df = BM._wc_final()
    g = B._game_memo(meta, df, {}, None, lambda t: t)
    assert R.game_state(g)["lead"]["Argentina"] == AP._minutes_ahead(g)["Argentina"] == 68   # 108' e 118' contam
    g2 = BM.atletico_boca()
    assert R.game_state(g2)["lead"]["Boca Juniors"] == AP._minutes_ahead(g2)["Boca Juniors"] == 74


def test_numbers_in_answers_trace_back_to_the_game():
    """Sugestão da crítica cruzada: cada número da resposta deve existir nos dados do jogo (ou ser derivado deles).
    O verificador genérico reconhece valor exato e conta entre dois valores; somas de vários lances e pesos declarados
    de índices ficam de fora — por isso o piso é 95%, não 100%."""
    import pandas as pd

    from src.reports.report_builder import NumericHallucinationGuard as G

    g = BM.atletico_boca()
    ev = {"T": g.T, "pct": g.pct, "score": [g.hs, g.as_],
          "timeline": [{k: v for k, v in e.items() if isinstance(v, (int, float))} for e in g.timeline],
          "players": g.players.select_dtypes("number").to_dict("records"),
          "formations": " ".join(pd.Series(g.lineups["formation"]).dropna().astype(str).unique())}
    total = bad = 0
    for _, tpl in BM.BROAD:
        q = tpl.format(A=g.home, B=g.away)
        items = G.classify_numbers(_md(B.respond(q, g.meta, None, {}, _game=g), q), ev)
        total += len(items)
        bad += sum(i["classe"] == "NÃO RASTREÁVEL" for i in items)
    assert total > 300 and bad / total < .05, (bad, total)


# ---------------------------------------------------------------- crítica cruzada: Barcelona × Barcelona SC
def _clubs_frame():
    import pandas as pd

    return pd.DataFrame([
        {"nome": "Pedri", "clube": "Barcelona", "clube_pais": "Espanha", "idade": 23},
        {"nome": "Pedri", "clube": "Barcelona SC", "clube_pais": "Equador", "idade": 23},
        {"nome": "Gavi", "clube": "FC Barcelona", "clube_pais": "Espanha", "idade": 21},
    ])


def test_club_scope_never_crosses_countries():
    from src.scout import snapshot as S

    f = _clubs_frame()
    es = S._club_scoped_rows(f, "Barcelona")
    assert set(es["clube_pais"]) == {"Espanha"} and len(es) == 2         # Barcelona + FC Barcelona (mesmo país)
    ec = S._club_scoped_rows(f, "Barcelona SC")
    assert list(ec["clube_pais"]) == ["Equador"]
    assert S._club_scoped_rows(f, "Barca").empty                           # sem nome exato e dois países: recusa


def test_homonym_history_keeps_each_club_separate(tmp_path):
    import sqlite3
    from datetime import date

    import pandas as pd

    from src.scout.engine import fill_homonyms_from_club

    db_path = tmp_path / "h.db"
    c = sqlite3.connect(db_path)
    c.execute("CREATE TABLE matches (match_id INTEGER, match_date TEXT, competition_name TEXT, home_team_name TEXT, "
              "away_team_name TEXT, season_name TEXT, home_score INTEGER, away_score INTEGER, data_source TEXT)")
    c.execute("CREATE TABLE match_player_stats (match_id INTEGER, player_name TEXT, team_name TEXT, minutes REAL, "
              "rating REAL)")
    today = date.today().isoformat()
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,?,'2026',1,0,'fotmob')", [(1, today, "LaLiga", "Barcelona", "X"),
                                                                                 (2, today, "LigaPro", "Barcelona SC", "Y")])
    c.executemany("INSERT INTO match_player_stats VALUES (?,?,?,?,?)", [(1, "Pedri", "Barcelona", 90, 7.5),
                                                                        (2, "Pedri", "Barcelona SC", 30, 6.0)])
    c.commit()
    c.close()

    class DB:
        def connect(self):
            return sqlite3.connect(db_path)

    u = pd.DataFrame([{"_core": "pedri", "clube": "Barcelona", "minutos_12m": None, "minutos": None},
                      {"_core": "pedri", "clube": "Barcelona SC", "minutos_12m": None, "minutos": None}])
    out = fill_homonyms_from_club(DB(), u)
    assert list(out["minutos_12m"]) == [90, 30]                           # antes: 120 nos dois (núcleo "barcelona")


# ---------------------------------------------------------------- crítica cruzada: jogo só com placar
def test_score_only_game_declares_the_gap_and_never_invents():
    g = BM.score_only()

    def ask(q):
        return _md(B.respond(q, g.meta, None, {}, _game=g), q)

    md = ask("quem teve mais posse?")
    assert "só tem **o placar e os gols**" in md and "%" not in md
    assert "2 x 1" in ask("qual foi o placar?")
    md = ask("Quem teve mais posse, quem finalizou mais e quem venceu?")
    assert ("não traz" in md or "só tem **o placar e os gols**" in md) and "2 x 1" in md and "%" not in md
    r = BM.run_broad(verbose=False, games=["placar"])
    assert r["aprovadas"] == r["total"], [(c["pergunta"], c["falhas"]) for c in r["casos"] if c["falhas"]]


def test_reference_anchor_never_crosses_barcelona_sc(monkeypatch):
    import pandas as pd

    from src.scout import overall as O

    u = pd.DataFrame([
        {"nome": "Pedri", "_core": "pedri", "clube": "Barcelona", "clube_pais": "Espanha", "minutos_12m": 900,
         "qualidade": 70.0},
        {"nome": "Pedri", "_core": "pedri", "clube": "Barcelona SC", "clube_pais": "Equador", "minutos_12m": 3000,
         "qualidade": 60.0},
    ])
    monkeypatch.setattr(O, "REFERENCE_TARGETS", {"Pedri|Barcelona": 88}, raising=False)
    hit = O._same_club_only(u, [0, 1], "Barcelona")
    assert hit == [0]                                            # antes: o de mais minutos (Barcelona SC)
    assert O._same_club_only(u, [0, 1], "Barcelona SC") == [1]
    assert O._same_club_only(u.drop(columns="clube_pais"), [0, 1], "Barca") == []   # ambíguo: recusa


def test_club_metadata_prefers_id_then_exact_name_never_ambiguous_core():
    import pandas as pd

    from src.scout.snapshot import attach_club_metadata

    clubs = pd.DataFrame([
        {"transfermarkt_id": "131", "nome": "FC Barcelona", "valor_total_eur": 900e6, "liga": "LaLiga", "pais": "Espanha"},
        {"transfermarkt_id": "3709", "nome": "Barcelona SC", "valor_total_eur": 20e6, "liga": "LigaPro", "pais": "Equador"},
    ])
    u = pd.DataFrame([
        {"nome": "Pedri", "clube": "Barcelona", "clube_id": "131"},          # id resolvido
        {"nome": "Damián Díaz", "clube": "Barcelona SC", "clube_id": ""},    # nome exato
        {"nome": "X", "clube": "Barcelona", "clube_id": ""},                 # núcleo ambíguo → lacuna
    ])
    out = attach_club_metadata(u, clubs)
    assert out.loc[0, "clube_pais"] == "Espanha" and out.loc[0, "clube_valor_total_eur"] == 900e6
    assert out.loc[1, "clube_pais"] == "Equador"
    assert pd.isna(out.loc[2, "clube_pais"]) and pd.isna(out.loc[2, "clube_valor_total_eur"])


def test_same_exact_club_name_in_two_countries_is_refused_without_hint():
    import pandas as pd

    from src.scout import snapshot as S

    f = pd.DataFrame([{"nome": "A", "clube": "Nacional", "clube_pais": "Uruguai"},
                      {"nome": "B", "clube": "Nacional", "clube_pais": "Paraguai"}])
    assert S._country_guard(f, "Nacional").empty
    assert list(S._country_guard(f, "Nacional", country="Paraguai")["nome"]) == ["B"]
    one = f.iloc[:1]
    assert len(S._country_guard(one, "Nacional")) == 1                      # um país só: segue normal


def test_single_hit_is_not_proof_of_club_identity():
    """SCOUT-ID-004 (ChatGPT): um só achado não prova identidade — nas duas ordens, com 1 linha ou várias do mesmo
    clube errado; apelido explícito (Tottenham × Tottenham Hotspur) e sufixo jurídico (Arsenal FC) continuam valendo."""
    import pandas as pd

    from src.scout import overall as O

    sc = pd.DataFrame([{"nome": "X", "clube": "Barcelona SC", "clube_pais": "Equador"}])
    es = pd.DataFrame([{"nome": "X", "clube": "Barcelona", "clube_pais": "Espanha"}])
    assert O._same_club_only(sc, [0], "Barcelona") == []            # pedido Barcelona, só existe Barcelona SC
    assert O._same_club_only(es, [0], "Barcelona SC") == []         # o inverso
    two_sc = pd.DataFrame([{"nome": "X", "clube": "Barcelona SC"}, {"nome": "X", "clube": "Barcelona SC"}])
    assert O._same_club_only(two_sc, [0, 1], "Barcelona") == []     # várias linhas, mesmo clube errado
    assert O._same_club_only(es, [0], "Barcelona") == [0]           # nome exato e país único: segue funcionando
    assert O._same_club_only(sc, [0], "Barcelona SC") == [0]
    spurs = pd.DataFrame([{"nome": "X", "clube": "Tottenham"}])
    assert O._same_club_only(spurs, [0], "Tottenham Hotspur") == [0]   # apelido explícito da tabela
    ars = pd.DataFrame([{"nome": "X", "clube": "Arsenal FC"}])
    assert O._same_club_only(ars, [0], "Arsenal") == [0]               # sufixo jurídico
    laguna = pd.DataFrame([{"nome": "X", "clube": "Santos Laguna"}])
    assert O._same_club_only(laguna, [0], "Santos") == []


def test_refused_anchor_is_a_gap_not_a_penalty(monkeypatch):
    """Âncora recusada não mexe na nota (nem zera, nem penaliza): fica a nota dos números."""
    import pandas as pd

    from src.scout import overall as O

    u = pd.DataFrame([{"nome": "Pedri", "_core": "pedri", "clube": "Barcelona SC", "clube_pais": "Equador",
                       "minutos_12m": 3000, "qualidade": 61.0, "potencial": 70.0, "posicao": "Meia central",
                       "idade": 22}])
    monkeypatch.setattr(O, "REFERENCE_TARGETS", {"Pedri|Barcelona": 88}, raising=False)
    monkeypatch.setattr(O, "POTENTIAL_TARGETS", {}, raising=False)
    monkeypatch.setattr(O, "REFERENCE_CEILINGS", {}, raising=False)
    out = O.anchor_to_references(u.copy())
    assert float(out.loc[0, "qualidade"]) == 61.0


def test_country_guard_edge_cases_from_review():
    """Revisão do ChatGPT (#7430781053) ao SCOUT-ID-004: casos de borda do `_country_guard`."""
    import pandas as pd

    from src.scout import snapshot as S

    def f(rows):
        return pd.DataFrame(rows, columns=["nome", "clube", "clube_pais"])

    # (a) país conhecido + país vazio, nomes diferentes: só o nome exato pedido
    a = f([("A", "Barcelona", "Espanha"), ("B", "Barcelona SC", "")])
    assert list(S._country_guard(a, "Barcelona")["nome"]) == ["A"]
    assert list(S._country_guard(a, "Barcelona SC")["nome"]) == ["B"]
    # (b) nomes distintos no mesmo país: o núcleo não prova; só equivalência explícita junta
    b = f([("A", "Atlético Nacional", "Colômbia"), ("B", "Nacional", "Colômbia")])
    assert list(S._country_guard(b, "Nacional")["nome"]) == ["B"]
    ok = f([("A", "Arsenal FC", "Inglaterra"), ("B", "Arsenal", "Inglaterra"), ("C", "Arsenal de Sarandí", "")])
    assert list(S._country_guard(ok, "Arsenal")["nome"]) == ["A", "B"]          # sufixo jurídico = mesmo clube
    spurs = f([("A", "Tottenham", ""), ("B", "Tottenham Hotspur", "Inglaterra")])
    assert list(S._country_guard(spurs, "Tottenham Hotspur")["nome"]) == ["A", "B"]   # apelido explícito da tabela
    # (c) nome pedido ausente, candidatos de núcleo parecido: recusa
    c = f([("A", "Barcelona SC", "Equador"), ("B", "Barcelona Sporting Club", "")])
    assert S._country_guard(c, "Barcelona").empty
    # (d) mesma grafia, um país conhecido e outro vazio: sem dica, RECUSA (#7430986411 — o país só fica vazio para
    #     um nome exato quando o cadastro tem homônimo); com dica que não bate, ou dica sem país nas linhas, recusa;
    #     com dica certa, só as linhas daquele país
    d = f([("A", "Nacional", "Uruguai"), ("B", "Nacional", "")])
    assert S._country_guard(d, "Nacional").empty
    assert list(S._country_guard(f([("A", "Nacional", ""), ("B", "Nacional", "")]), "Nacional")["nome"]) == ["A", "B"]
    assert S._country_guard(d, "Nacional", country="Paraguai").empty
    assert list(S._country_guard(d, "Nacional", country="Uruguai")["nome"]) == ["A"]
    assert S._country_guard(f([("A", "Nacional", "")]), "Nacional", country="Uruguai").empty
    # mesma grafia em dois países conhecidos (+ um vazio): sem dica, recusa
    e = f([("A", "Nacional", "Uruguai"), ("B", "Nacional", "Paraguai"), ("C", "Nacional", "")])
    assert S._country_guard(e, "Nacional").empty


def test_identity_gaps_from_second_review(monkeypatch):
    """Revisão do ChatGPT #7430986411: (1) candidato ÚNICO com nome parecido é recusado nas duas direções;
    (2) a âncora aplica o país também com nomes iguais; (3) chave vazia não casa metadado de clube."""
    import pandas as pd

    from src.scout import overall as O
    from src.scout import snapshot as S

    def f(rows):
        return pd.DataFrame(rows, columns=["nome", "clube", "clube_pais"])

    # (1) uma linha só, nome parecido — vazio nas duas direções; nome igual passa
    assert S._country_guard(f([("A", "Barcelona SC", "Equador")]), "Barcelona").empty
    assert S._country_guard(f([("A", "Barcelona", "Espanha")]), "Barcelona SC").empty
    assert S._country_guard(f([("A", "Barcelona SC", ""), ("B", "Barcelona SC", "")]), "Barcelona").empty
    assert list(S._country_guard(f([("A", "Barcelona", "Espanha")]), "Barcelona")["nome"]) == ["A"]
    assert list(S._country_guard(f([("A", "Arsenal FC", "Inglaterra")]), "Arsenal")["nome"]) == ["A"]

    # (2) âncora Jogador|Nacional com o mesmo atleta em Uruguai e Paraguai: recusada (lacuna), nota dos números fica
    base = {"_core": "fulano souza", "minutos_12m": 3000, "qualidade": 60.0, "potencial": 70.0,
            "posicao": "Meia central", "idade": 25}
    u = pd.DataFrame([dict(base, nome="Fulano Souza", clube="Nacional", clube_pais="Uruguai"),
                      dict(base, nome="Fulano Souza", clube="Nacional", clube_pais="Paraguai")])
    monkeypatch.setattr(O, "REFERENCE_TARGETS", {"Fulano Souza|Nacional": 85}, raising=False)
    monkeypatch.setattr(O, "POTENTIAL_TARGETS", {}, raising=False)
    monkeypatch.setattr(O, "REFERENCE_CEILINGS", {}, raising=False)
    assert O._same_club_only(u, list(u.index), "Nacional") == []
    out = O.anchor_to_references(u.copy())
    assert list(out["qualidade"].astype(float)) == [60.0, 60.0]
    # mesma âncora com país vazio numa das linhas (mesma grafia): também recusa na camada overall
    u2 = u.copy(); u2.loc[1, "clube_pais"] = ""
    assert O._same_club_only(u2, list(u2.index), "Nacional") == []
    # um só país e clube certo: a âncora vale
    one = u.iloc[[0]].reset_index(drop=True)
    assert O._same_club_only(one, [0], "Nacional") == [0]

    # (3) jogador sem clube/clube_id não herda metadado de cadastro sem nome
    uni = pd.DataFrame([{"nome": "X", "clube": "", "clube_id": ""}, {"nome": "Y", "clube": "Cruzeiro", "clube_id": ""}])
    clubs = pd.DataFrame([{"transfermarkt_id": "1", "nome": "", "valor_total_eur": 5e6, "liga": "L", "pais": "P"},
                          {"transfermarkt_id": "2", "nome": "Cruzeiro", "valor_total_eur": 9e7, "liga": "Série A",
                           "pais": "Brasil"}])
    got = S.attach_club_metadata(uni, clubs)
    assert pd.isna(got.loc[0, "clube_valor_total_eur"]) and pd.isna(got.loc[0, "clube_pais"])
    assert got.loc[1, "clube_pais"] == "Brasil"
