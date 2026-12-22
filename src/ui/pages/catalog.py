"""Página 9 — Catálogo & Dados: base local, fontes, catálogo YAML, schema canônico, sincronização e arquivos de scout."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import streamlit as st

from src.ui.components import render_chart

from src.canonical.provenance import ProvenanceRecord, ProvenanceRegistry
from src.canonical.schema import CANONICAL_AGGREGATE_SCHEMA, CANONICAL_EVENT_SCHEMA, schema_table
from src.connectors.catalog import CatalogError, CompetitionCatalog
from src.connectors.scout_file_parser import ScoutFileError, ScoutFileParser
from src.data_hub.registry import BADGES, SOURCES, DataLevel, provenance_base
from src.data_hub.sync import ALL_SOURCES, run_sync
from src.ui import charts
from src.ui.components import comparison_table, empty_state, error_state, kpi, note, page_header, provenance_panel
from src.ui.context import get_service, load_bundle
from src.ui.gate import visitor_blocked as _vb

TEMPLATES = Path("data/templates")


def _fmt(n) -> str:
    return f"{int(n):,}".replace(",", ".")


LICENSE_COMBINED = ("fontes combinadas — cada fonte tem a sua licença: matriz por fonte na tabela “Fontes e proveniência” "
                    "abaixo, em Bastidores › Sistema › 📜 Fontes e licenças e em docs/LICENCAS.md")


def unique_fixtures(cat: pd.DataFrame) -> Optional[int]:
    """Rodada 28v (TIL-DATA-081): partidas ÚNICAS do catálogo — a mesma partida gravada por várias fontes conta 1 vez.
    Regra = o 1º critério do `search_all.one_per_game` (a busca): os dois times pelo nome canônico (núcleo + tradução
    das seleções) e data a até 1 dia da primeira gravação do grupo. Sem os critérios por nome parecido e por placar da
    busca (lentos demais para 400 mil linhas), então é um LIMITE SUPERIOR: o número real pode ser um pouco menor.
    Linha sem data válida não é juntada com nenhuma outra."""
    if cat is None or cat.empty:
        return 0
    if not {"home_team_name", "away_team_name", "match_date"} <= set(cat.columns):
        return None                                   # sem as colunas não dá para juntar: lacuna, não um número
    from src.ui.pages.search_all import _team_canon

    canon = _team_canon()
    names = pd.unique(pd.concat([cat["home_team_name"], cat["away_team_name"]]).astype(str))
    cmap = {n: canon(n) for n in names}
    h = cat["home_team_name"].astype(str).map(cmap)
    a = cat["away_team_name"].astype(str).map(cmap)
    pair = [f"{x}|{y}" if x <= y else f"{y}|{x}" for x, y in zip(h, a)]
    day = pd.to_datetime(cat["match_date"].astype(str).str[:10], errors="coerce")
    d = pd.DataFrame({"p": pair, "d": day}).sort_values(["p", "d"], na_position="last")
    n, last_p, start = 0, None, None
    for p_, d_ in zip(d["p"].to_numpy(), d["d"].to_numpy()):
        if pd.isna(d_):
            n += 1
            last_p, start = p_, None
            continue
        if p_ != last_p or start is None or (d_ - start) > np.timedelta64(1, "D"):
            n += 1
            start = d_
        last_p = p_
    return n


def _max_date(series: Optional[pd.Series], fmt: str) -> Optional[str]:
    """Maior data válida (pd.to_datetime com errors="coerce": texto quebrado vira vazio, nunca uma data inventada)."""
    if series is None or len(series) == 0:
        return None
    d = pd.to_datetime(series.astype(str).str.strip(), errors="coerce", utc=True, format="mixed")
    d = d.dropna()
    return d.max().strftime(fmt) if not d.empty else None


def overview_kpis(cat: pd.DataFrame, with_events: int, unique: Optional[int] = None, backend: Optional[str] = None,
                  calculated_at: Optional[str] = None) -> list:
    """Rodada 28u (TIL-DATA-037): cada número do topo de Dados & Fontes tem o SEU registro de proveniência — antes os
    cinco cartões mostravam o mesmo registro (valor = total do catálogo). O cartão composto "boxscore / placar" virou
    dois. Devolve [(rótulo, valor mostrado, ProvenanceRecord)].

    Rodada 28v (TIL-DATA-080/081): registros × partidas únicas separados; "nível EVENTS" é o que a FONTE publica, não
    lances gravados (cartão próprio); licença = fontes combinadas com a matriz por fonte; três datas diferentes — a
    do jogo mais recente, a da última gravação real no banco (`last_synced`, vai no campo de ingestão do registro) e a
    hora do cálculo (só no método). `unique` None = calculado aqui por `unique_fixtures`."""
    by = cat["data_level"].value_counts() if not cat.empty else pd.Series(dtype=int)
    src = f"banco SQLite local ({backend or 'database/tactical_lab.db'})"
    conn, lic = "MatchDatabase", LICENSE_COMBINED
    n_ev, n_box, n_res = int(by.get(DataLevel.EVENTS, 0)), int(by.get(DataLevel.BOXSCORE, 0)), int(by.get(DataLevel.RESULT, 0))
    last = _max_date(cat["match_date"] if "match_date" in cat else None, "%Y-%m-%d")
    ingest = _max_date(cat["last_synced"] if "last_synced" in cat else None, "%Y-%m-%d %H:%M UTC")
    calc = calculated_at or pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC")
    n_unique = unique_fixtures(cat) if unique is None else int(unique)
    shown_unique = "—" if n_unique is None else _fmt(n_unique)

    def rec(key, label, value, method, inputs):
        r = ProvenanceRecord(key, label, value, src, conn, lic, "DERIVED", f"{method} · calculado em {calc}",
                             inputs=inputs)
        r.ingestion_timestamp = (f"última gravação no banco {ingest}" if ingest
                                 else "desconhecida (catálogo sem data de gravação)")
        return r
    return [
        ("registros no catálogo", _fmt(len(cat)), rec("db_partidas", "Registros no catálogo", int(len(cat)),
         "contagem de linhas da tabela matches (todas as fontes e níveis, inclusive só placar) — a mesma partida "
         "gravada por duas fontes conta 2 vezes", ["matches"])),
        ("partidas únicas (estimativa)", shown_unique, rec("db_partidas_unicas", "Partidas únicas (limite superior)",
         n_unique, "registros de fontes diferentes com os mesmos dois times (nome canônico) e data a até 1 dia "
         "contam 1 vez — regra principal da busca (one_per_game), sem o nome parecido e o placar: o número real pode "
         "ser um pouco menor", ["matches.home_team_name", "matches.away_team_name", "matches.match_date"])),
        ("fonte publica lances (nível EVENTS)", _fmt(n_ev), rec("db_eventos_nivel", "Registros no nível EVENTS", n_ev,
         "registros do catálogo com data_level = EVENTS: a FONTE publica lances para a partida — não quer dizer que os "
         "lances já estejam gravados (ver o cartão ao lado)", ["matches.data_level"])),
        ("partidas com lances gravados", _fmt(with_events), rec("db_eventos_baixados", "Partidas com lances gravados",
         int(with_events), "COUNT(DISTINCT match_id) na tabela events (lances já gravados no banco)", ["events.match_id"])),
        ("com estatísticas (boxscore)", _fmt(n_box), rec("db_boxscore", "Registros no nível BOXSCORE", n_box,
         "registros do catálogo com data_level = BOXSCORE (estatísticas do jogo, sem lances)", ["matches.data_level"])),
        ("só placar", _fmt(n_res), rec("db_placar", "Registros no nível RESULT", n_res,
         "registros do catálogo com data_level = RESULT (só o placar)", ["matches.data_level"])),
        ("jogo mais recente", last or "—", rec("db_ultimo_jogo", "Data do jogo mais recente", last,
         "maior match_date válida do catálogo (pd.to_datetime, texto inválido descartado) — data do JOGO, não da "
         "gravação", ["matches.match_date"])),
        ("última gravação no banco", ingest or "—", rec("db_ultima_ingestao", "Última gravação real no banco", ingest,
         "maior last_synced do catálogo: quando uma partida foi gravada/atualizada pela última vez (não é a hora "
         "deste cálculo nem a data do jogo)", ["matches.last_synced"])),
    ]


@st.cache_data(show_spinner=False, max_entries=4)
def _unique_cached(version: str, n_rows: int) -> int:
    """Partidas únicas do catálogo inteiro, recalculadas só quando o catálogo muda."""
    from src.ui.context import cached_catalog

    return unique_fixtures(cached_catalog(include_score_only=True))


@st.cache_data(show_spinner=False, max_entries=4, ttl=6 * 3600)
def _matrix_cached(version: str) -> dict:
    """Rodada 29: matriz de cobertura (agregados SQL) — refeita só quando o catálogo muda (versão estável)."""
    from src.data_hub import coverage_matrix as cm

    svc = get_service()
    with svc.db.connect() as conn:
        df = cm.compute(conn)
    return {"df": df, "market": cm.market_matrix()}


def _coverage_matrix() -> None:
    """Rodada 29: Fonte × País × Competição × Temporada × Tipo de dado, do banco (nunca 'completo' só com placar)."""
    from src.data_hub import coverage_matrix as cm

    st.markdown("#### 🗺️ Matriz de cobertura real")
    st.caption("Calculada do banco, jogo a jogo, em SQL: cada tipo só conta quando a linha existe na tabela própria "
               "(escalação em match_lineups, estatística em match_team_stats/match_player_stats, tracking em "
               "match_tracking…). Jogo só com placar conta apenas em Resultados.")
    st.caption(" · ".join(cm.LEGEND.values()))
    svc = get_service()
    data = _matrix_cached(svc.db.stable_version())
    df = data["df"]
    if df.empty:
        empty_state("Sem partidas reais na base", "Sincronize uma fonte em 📦 Base & sincronização.", "🗺️")
        return
    with st.form("cov_matrix_filtros"):
        a, b, c = st.columns(3)
        paises = sorted(df["pais"].astype(str).unique())
        p_sel = a.multiselect("País", paises, key="cov_pais")
        pool = df[df["pais"].isin(p_sel)] if p_sel else df
        c_sel = b.multiselect("Competição", sorted(pool["competicao"].astype(str).unique()), key="cov_comp")
        f_sel = c.multiselect("Fonte", sorted(df["fonte"].astype(str).unique()), key="cov_fonte")
        only_gaps = st.checkbox("Só recortes com algum tipo parcial ou ausente (exceto tracking/físico)", key="cov_gaps")
        st.form_submit_button("Aplicar filtros")
    view = df
    if p_sel:
        view = view[view["pais"].isin(p_sel)]
    if c_sel:
        view = view[view["competicao"].isin(c_sel)]
    if f_sel:
        view = view[view["fonte"].isin(f_sel)]
    if only_gaps:
        core = [k for k, _ in cm.MATCH_TYPES if k not in ("tracking", "fisico")]
        view = view[(view[core] != "completo").any(axis=1)]
    s = cm.summary(view)
    cols = st.columns(4)
    so = int(view.loc[view["so_placar"], "partidas"].sum())
    cols[0].metric("Recortes (fonte × competição × temporada)", f"{len(view):,}".replace(",", "."))
    cols[1].metric("Jogos no recorte", _fmt(view["partidas"].sum()))
    cols[2].metric("Jogos em recortes só com placar", _fmt(so))
    cols[3].metric("Jogos com tracking", _fmt(view["n_tracking"].sum()))
    st.markdown("##### Por fonte")
    sv = s.rename(columns={"fonte": "Fonte", "partidas": "Jogos"})
    for k, lab in cm.MATCH_TYPES:
        sv[lab] = [cm.cell_text(n, t) for n, t in zip(s[f"n_{k}"], s["partidas"])]
    comparison_table(sv[["Fonte", "Jogos"] + [lab for _, lab in cm.MATCH_TYPES]],
                     "Eventos = lances em disco OU nível EVENTS declarado pelo conector (StatsBomb/Wyscout/OpenPlay "
                     "leem os lances do arquivo da fonte ao abrir).")
    st.markdown("##### Por competição e temporada")
    comparison_table(cm.display(view.head(3000)),
                     "Mostra até 3.000 recortes; use os filtros para chegar ao que interessa.")
    m = data["market"]
    st.markdown("##### Mercado e contratos (Transfermarkt, por liga do clube)")
    if m is None or m.empty:
        st.caption("⬜ ausente — o cadastro do Transfermarkt não está no lake (data/lake/tm_jogadores). "
                   "Rode `python -m src.data_hub.sync --only transfermarkt`.")
    else:
        mv = m[m["pais"].isin(p_sel)] if p_sel else m
        comparison_table(cm.market_display(mv).head(2000),
                         "Denominador = jogadores do cadastro com o clube naquela liga; mercado = com valor de mercado; "
                         "contratos = com data de fim de contrato.")


def _overview(reg: ProvenanceRegistry) -> None:
    svc = get_service()
    from src.ui.context import cached_catalog

    cat = cached_catalog(include_score_only=True)       # aqui a base inteira, inclusive só placar
    with svc.db.connect() as conn:
        with_events = conn.execute("SELECT COUNT(DISTINCT match_id) FROM events").fetchone()[0]
    calc = pd.Timestamp.now(tz="UTC")
    kpis = overview_kpis(cat, with_events, unique=_unique_cached(svc.db.stable_version(), len(cat)),
                         backend=Path(str(getattr(svc.db, "db_path", "") or "")).name or None,
                         calculated_at=calc.strftime("%Y-%m-%d %H:%M UTC"))
    c = st.columns(4) + st.columns(4)
    for col, (label, shown, rec) in zip(c, kpis):
        with col:
            kpi(label, shown, reg.register(rec))
    try:
        from src.ui.brt import to_brt

        calc_txt = to_brt(calc.strftime("%Y-%m-%d %H:%M:%S"))
    except Exception:
        calc_txt = calc.strftime("%d/%m/%Y %H:%M UTC")
    st.caption(f"Números calculados agora ({calc_txt}). “Registros” conta cada gravação de cada fonte; “partidas únicas” "
               "junta a mesma partida vinda de fontes diferentes. Licença: " + LICENSE_COMBINED + ".")
    if len(cat) < 500:
        note("Base pequena", "Clique em “Sincronizar agora” para trazer o catálogo completo do StatsBomb e da Wyscout.")

    st.markdown("#### Fontes e proveniência")
    status = svc.providers_status()
    rows = []
    for key, info in SOURCES.items():
        s = status.get(key, {})
        b = provenance_base(key)
        rows.append({"Fonte": info.label, "Conector": b["connector"], "Tier bruto": b["raw_tier"], "Nível": BADGES[info.level],
                     "Partidas": int((cat["data_source"] == key).sum()) if not cat.empty else 0,
                     "Situação": "ativa" if s.get("enabled") else f"desativada ({info.needs_key} no .env)",
                     "Licença": info.license_note})
    comparison_table(pd.DataFrame(rows), "Tier bruto: OFFICIAL = dado como publicado pela fonte; o que o laboratório calcula "
                     "a partir dele vira DERIVED; o gerador sintético é sempre SIMULATED.")

    st.markdown("#### Sincronizar")
    a, b, c2 = st.columns([2, 1, 1])
    chosen = a.multiselect("Fontes", ALL_SOURCES, default=ALL_SOURCES, format_func=lambda s: SOURCES[s].label if s in SOURCES else s)
    days = int(b.number_input("Dias para trás", min_value=1, max_value=30, value=3))
    prefetch = int(c2.number_input("Baixar eventos de N partidas", min_value=0, max_value=500, value=0))
    if st.button("🔄 Sincronizar agora", type="primary") and not _vb("A sincronização"):
        log, lines = st.empty(), []

        def say(msg):
            lines.append(msg)
            log.code("\n".join(lines[-14:]))
        with st.spinner("Sincronizando..."):
            run_sync(chosen, days, prefetch, service=svc, progress=say)
        from src.ui.context import _bundle_parts

        _bundle_parts.clear()
        st.success("Sincronização concluída.")
    with st.expander("Atualização com o app fechado (Agendador de Tarefas do Windows, sem janela)"):
        st.caption("Rodada 22: a versão antiga (cmd /c) abria uma janela preta a cada 3 h. Esta usa pythonw (sem janela) e "
                   "não faz nada enquanto o app está aberto. Para apagar tudo: o mesmo script com -Remover.")
        st.code(".\\scripts\\agendar_atualizacao.ps1", language="powershell")
    cov = svc.db.coverage()
    if not cov.empty:
        with st.expander("Cobertura por competição"):
            cov["data_level"] = cov["data_level"].map(lambda l: BADGES.get(l, l))
            comparison_table(cov)
    hist = svc.db.sync_history()
    if not hist.empty:
        with st.expander("Histórico de sincronizações"):
            comparison_table(hist)


def _yaml_catalog(reg: ProvenanceRegistry) -> None:
    st.markdown("#### Catálogo de competições (config/competitions.yaml)")
    note("Extensível sem código", "Para incluir uma competição, copie config/competitions.local.example.yaml para "
         "config/competitions.local.yaml e acrescente a entrada. O arquivo é validado ao abrir esta página.")
    try:
        cc = CompetitionCatalog.load()
    except CatalogError as exc:
        error_state("Catálogo inválido", exc, "Corrija o campo indicado no YAML.")
        return
    df = cc.to_frame()
    p = reg.register(ProvenanceRecord("yaml", "Catálogo YAML", len(df), ", ".join(cc.files), "CompetitionCatalog",
                                      "conforme cada fonte", "DERIVED", "entradas validadas do YAML"))
    k = st.columns(3)
    with k[0]:
        kpi("competições-temporadas", _fmt(len(df)), p)
    with k[1]:
        kpi("times distintos", _fmt(len(cc.teams())), p)
    with k[2]:
        kpi("arquivos lidos", len(cc.files), p)
    a, b, c = st.columns([2, 1, 1])
    q = a.text_input("Buscar competição, temporada ou time", "")
    fonte = b.selectbox("Fonte", ["todas", *sorted(df["fonte"].unique())] if not df.empty else ["todas"])
    nivel = c.selectbox("Nível", ["todos", *sorted(df["nivel_dado"].unique())] if not df.empty else ["todos"])
    res = cc.query(q, None if fonte == "todas" else fonte, None if nivel == "todos" else nivel)
    comparison_table(res.drop(columns=["times"], errors="ignore"), f"{len(res)} entradas.")
    if st.button("Gravar catálogo no banco (tabela competition_catalog)") and not _vb("Gravar no banco"):
        st.success(f"{cc.sync_to_sqlite()} entradas gravadas.")


def _schema() -> None:
    st.markdown("#### Schema canônico")
    note("Uma estrutura para todas as fontes", "Todo conector entrega este formato antes de qualquer métrica. Os cinco "
         "campos finais (proveniência) são obrigatórios: o teste em modo estrito falha se uma métrica aparecer sem eles.")
    a, b = st.columns(2)
    with a:
        st.markdown("**Eventos**")
        comparison_table(schema_table(CANONICAL_EVENT_SCHEMA))
    with b:
        st.markdown("**Agregados** (boxscore, arquivos de scout, estimativas simuladas)")
        comparison_table(schema_table(CANONICAL_AGGREGATE_SCHEMA))


def _scout_upload(reg: ProvenanceRegistry) -> None:
    st.markdown("#### Arquivos de scout do analista (xT por zona, matriz de passes, métricas de equipe)")
    note("Formatos aceitos", "CSV, JSON ou Excel (uma aba por tabela). O tipo é detectado pelas colunas; um erro cita "
         "arquivo, campo, valor e linha. Os modelos abaixo mostram as colunas esperadas.")
    if TEMPLATES.exists():
        cols = st.columns(4)
        for i, f in enumerate(sorted(TEMPLATES.glob("*.csv"))):
            cols[i % 3].download_button(f"⬇ {f.name}", f.read_bytes(), file_name=f.name, mime="text/csv", key=f"tpl_{f.name}")
        if (TEMPLATES / "LEIA-ME.md").exists():
            cols[3].download_button("⬇ LEIA-ME.md", (TEMPLATES / "LEIA-ME.md").read_bytes(), file_name="LEIA-ME.md")
    up = st.file_uploader("Arquivo de scout", type=["csv", "json", "xlsx"], key="scout_up")
    team = st.text_input("Equipe padrão (se o arquivo não tiver a coluna 'equipe')", "")
    if up is None:
        return
    try:
        out = ScoutFileParser.parse(up.getvalue(), up.name, default_team=team)
    except ScoutFileError as exc:
        error_state("Arquivo recusado", exc, "Compare as colunas com o modelo correspondente.")
        return
    except Exception as exc:
        error_state("Não foi possível ler o arquivo", exc)
        return
    canon = out["canonico"]
    p = reg.register(ProvenanceRecord("scout", f"Arquivo {up.name}", len(canon), f"arquivo do usuário: {up.name}",
                                      "ScoutFileParser", "do usuário", "DERIVED", "validado e mapeado ao schema de agregados"))
    st.success(f"{up.name}: {len(out['tabelas'])} tabela(s) válida(s), {len(canon)} linhas no schema canônico.")
    for kind, d in out["tabelas"].items():
        st.markdown(f"**Tabela: {kind}** — {len(d)} linhas")
        if kind == "xt_zonas":
            for t in d["equipe"].unique():
                render_chart(charts.heatmap_grid(ScoutFileParser.xt_grid(d, t), f"xT por zona — {t}", "xT"),
                                width="stretch")
        elif kind == "matriz_passes":
            for t in d["equipe"].unique():
                net = ScoutFileParser.pass_network(d, t)
                comparison_table(net["table"], f"{t}: grau ponderado e betweenness (distância = 1/passes).")
        else:
            comparison_table(d)
    with st.expander("Linhas no schema canônico (com proveniência)"):
        comparison_table(canon)
        kpi("linhas canônicas", len(canon), p)


@st.cache_data(show_spinner=False, ttl=600)
def _lake_table(name: str, version: str) -> pd.DataFrame:
    from src.data_lake.lake import Lake

    return Lake().read(name)


def _simonetti_view(lake, ver: str) -> None:
    """Tabelas coletadas do Simonetti Stats, com filtros por atleta, posição e clube."""
    from src.data_hub.sources.simonetti import player_team_columns
    from src.data_lake.build import simonetti_tables

    names = simonetti_tables(lake)
    if not names:
        return
    st.markdown("#### Simonetti Stats (coleta local para pesquisa)")
    pick = st.selectbox("Tabela", names, key="sm_tab")
    d = _lake_table(pick, ver)
    pcol, tcol = player_team_columns(d)
    poscol = next((c for c in d.columns if c.lower() in ("posicao", "posição", "position", "pos")), None)
    a, b, c = st.columns(3)
    q = a.text_input("Atleta contém", "", key="sm_q") if pcol else ""
    clubs = ["todos"] + sorted(d[tcol].dropna().astype(str).unique()) if tcol else ["todos"]
    club = b.selectbox("Clube", clubs, key="sm_club")
    poss = ["todas"] + sorted(d[poscol].dropna().astype(str).unique()) if poscol else ["todas"]
    pos = c.selectbox("Posição", poss, key="sm_pos")
    f = d
    if pcol and q.strip():
        f = f[f[pcol].astype(str).str.contains(q.strip(), case=False, regex=False)]
    if tcol and club != "todos":
        f = f[f[tcol].astype(str) == club]
    if poscol and pos != "todas":
        f = f[f[poscol].astype(str) == pos]
    comparison_table(f.drop(columns=[x for x in ("fonte", "conector", "licenca", "ingestao_utc", "arquivo_origem")
                                     if x in f.columns]).head(500),
                     f"{len(f)} de {len(d)} linhas · fonte: Simonetti Stats (dados de provedores não identificados pelo "
                     "site) · uso local de pesquisa, não redistribuir.")


def _unified(reg: ProvenanceRegistry) -> None:
    from src.data_lake.lake import Lake, status

    st.markdown("#### Base unificada (data/lake) e mapeamento de IDs entre fontes")
    stt = status()
    note("Formato", f"Arquivos {'Parquet' if stt['parquet'] else 'CSV comprimido (instale pyarrow para Parquet)'} em "
         f"{stt['pasta']}; DuckDB {'ativo (data/lake/til.duckdb)' if stt['duckdb'] else 'opcional (pip install duckdb)'}; "
         "espelho no banco do app (tabelas lake_*). Atualização diária automática.")
    lake = Lake()
    tabs = lake.tables()
    if tabs.empty:
        empty_state("A base unificada ainda está vazia", "Rode a sincronização das fontes externas uma vez.", "🧩",
                    "python -m src.data_hub.sync --only transfermarkt understat lake")
        return
    p = reg.register(ProvenanceRecord("lake", "Base unificada", int(tabs["linhas"].fillna(0).sum()), "data/lake",
                                      "Lake", "conforme cada fonte", "DERIVED", "soma das linhas das tabelas do lake"))
    ver = str(tabs["MB"].sum()) + str(len(tabs))
    k = st.columns(4)
    dt = _lake_table("dim_teams", ver) if lake.exists("dim_teams") else pd.DataFrame()
    dp = _lake_table("dim_players", ver) if lake.exists("dim_players") else pd.DataFrame()
    with k[0]:
        kpi("tabelas no lake", len(tabs), p)
    with k[1]:
        kpi("linhas no total", _fmt(tabs["linhas"].fillna(0).sum()), p)
    with k[2]:
        kpi("clubes/seleções (dim_teams)", _fmt(len(dt)), p)
    with k[3]:
        kpi("atletas (dim_players)", _fmt(len(dp)), p)
    comparison_table(tabs, "us_* = Understat · tm_* = Transfermarkt · af_* = API-Futebol · apf_* = API-Football · "
                     "bd_* = Base dos Dados · dim_*/…_ids = mapeamento de identificadores.")
    if not dt.empty:
        q = st.text_input("Ver como um clube aparece em cada fonte", "Manchester United", key="dim_q")
        from src.data_lake.ids import team_core, slug

        hit = dt[dt["team_key"].str.contains(slug(team_core(q)), regex=False) |
                 dt["nomes_alternativos"].str.lower().str.contains(q.lower(), regex=False)] if q.strip() else dt.head(20)
        cols = ["team_key", "nome", "pais", "n_fontes", "nomes_alternativos"] + [c for c in dt.columns if c.endswith("_id")]
        comparison_table(hit[cols].head(20), "Uma linha por clube; cada coluna *_id é o identificador daquela fonte.")
    _simonetti_view(lake, ver)
    for name, title in (("apf_classificacao", "Classificação (API-Football)"), ("af_classificacao", "Classificação (API-Futebol)"),
                        ("apf_calendario", "Próximos jogos (API-Football)")):
        if lake.exists(name):
            with st.expander(title):
                comparison_table(_lake_table(name, ver))


def _health_panel() -> None:
    """G1/G2 — painel de fontes: saúde, cota, última atualização, profundidade e ações em segundo plano."""
    from src.data_hub import health
    from src.data_hub.sources.espn import LEAGUE_NAMES
    from src.ui.context import get_service

    svc = get_service()
    try:
        h = health.source_health(svc.db)
    except Exception as exc:
        error_state("Não foi possível ler a saúde das fontes", exc)
        return
    if h.empty:
        empty_state("Nenhuma fonte sincronizada ainda", "", "🩺", "Use as ações abaixo para a primeira sincronização.")
    else:
        k = st.columns(4)
        k[0].metric("Fontes", len(h))
        k[1].metric("Funcionando", int(h["status"].str.startswith("✅").sum()))
        k[2].metric("Com falhas", int(h["status"].str.startswith("⚠️").sum()))
        k[3].metric("Partidas na base", f"{int(h['partidas'].sum()):,}".replace(",", "."))
        comparison_table(h, "Status: ✅ última sincronização OK nos últimos 3 dias · 🕒 OK mas antiga · ⚠️ a última "
                            "falhou · ⏸ desativada no .env. Uma fonte só conta como integrada quando trouxe partidas.")
    st.markdown("#### Ações (rodam em segundo plano — pode continuar usando o app)")
    st.caption("Evite sincronizações grandes com o app em uso pesado: o banco aceita um gravador por vez.")
    a, b = st.columns(2)
    with a:
        src = st.selectbox("Sincronizar uma fonte", ALL_SOURCES, key="hp_src",
                           format_func=lambda s: SOURCES[s].label if s in SOURCES else s)
        if st.button("▶ Sincronizar em segundo plano", key="hp_go") and not _vb("A sincronização"):
            ok = health.start_job(f"fonte:{src}", lambda say: run_sync([src], 3, 0, service=svc, progress=say))
            st.toast("Sincronização iniciada." if ok else "Essa fonte já está sincronizando.")
    with b:
        lg = st.selectbox("Atualizar uma competição (ESPN)", list(LEAGUE_NAMES), format_func=LEAGUE_NAMES.get, key="hp_lg")
        if st.button("▶ Atualizar competição", key="hp_lg_go") and not _vb("A atualização"):
            ok = health.start_job(f"competicao:{lg}", lambda say: svc.espn.sync_recent(leagues=[lg]))
            st.toast("Atualização iniciada." if ok else "Essa competição já está atualizando.")
    jobs = health.jobs()
    if jobs:
        st.markdown("#### Trabalhos")
        for name, j in sorted(jobs.items(), key=lambda kv: kv[1]["started"], reverse=True)[:6]:
            state = "🔄 rodando" if j["running"] else ("⚠️ erro: " + j["error"] if j.get("error") else "✅ concluído")
            with st.expander(f"{name} — {state}"):
                st.code("\n".join(j["log"][-20:]) or "(sem mensagens ainda)")
                if j.get("result") is not None:
                    st.caption(f"Resultado: {j['result']}")
        if any(j["running"] for j in jobs.values()):
            st.button("🔄 Atualizar o painel", key="hp_refresh")
    with st.expander("📡 ESPN: cobertura por competição e temporada (o que já veio de cada tipo de dado)"):
        if st.button("Contar agora", key="hp_espn_cov"):
            from src.data_hub.sources.espn import core_coverage

            try:
                cov = core_coverage(svc.db)
            except Exception as exc:                       # noqa: BLE001
                error_state("Não foi possível contar a cobertura da ESPN", exc)
                cov = None
            if cov is not None and not cov.empty:
                comparison_table(cov.drop(columns=["liga"]).rename(columns={
                    "competicao": "Competição", "temporada": "Ano", "jogos": "Jogos encerrados",
                    "com_estatisticas": "Com estatísticas do time", "tentados_core": "Pedidos à API completa",
                    "com_fichas": "Com ficha de cada jogador", "com_chutes_xg": "Com chutes e xG",
                    "com_lances": "Com lances (coordenadas)"}),
                    "Contado no banco, sem estimativa. Acerto do passe nos lances da ESPN é INFERIDO pelo laboratório "
                    "(a ESPN não publica se o passe chegou); posição dos chutes da narração é APROXIMADA.")
            elif cov is not None:
                st.caption("Nenhum jogo da ESPN no período.")
    with st.expander("📜 Ver logs de sincronização (últimas 60 linhas)"):
        lines = health.tail_log()
        st.code("\n".join(lines) if lines else "Sem log ainda (data/sync_log.txt).")


def render(_ctx=None) -> None:
    page_header("🗄️ Catálogo & Dados", "O que existe na base, de onde vem, em que formato entra e como adicionar mais.")
    # a chave do widget some quando a página não é desenhada; o valor fica guardado em outra chave
    st.session_state.setdefault("w_show_score_only", bool(st.session_state.get("_show_score_only", False)))
    st.toggle("Mostrar também jogos só com placar na busca e no Assistente", key="w_show_score_only",
              on_change=lambda: st.session_state.__setitem__("_show_score_only", st.session_state["w_show_score_only"]),
              help="Desligado (padrão): o app só mostra jogos com eventos ou estatísticas — os únicos que dão análise.")
    reg = ProvenanceRegistry()
    t0, t6, t1, t5, t2, t3, t4 = st.tabs(["🩺 Painel de fontes", "🗺️ Matriz de cobertura", "📦 Base & sincronização",
                                          "🧩 Base unificada", "📚 Catálogo YAML", "🧬 Schema canônico",
                                          "📁 Arquivos de scout"], key="cat_tabs", on_change="rerun")
    with t6:
        try:
            if getattr(t6, "open", None) is not False:       # só monta (e consulta o banco) com a aba aberta
                _coverage_matrix()
        except Exception as exc:
            error_state("Matriz de cobertura indisponível", exc)
    with t0:
        try:
            _health_panel()
        except Exception as exc:
            error_state("Painel de fontes indisponível", exc)
    with t5:
        try:
            _unified(reg)
        except Exception as exc:
            error_state("Base unificada indisponível", exc)
    with t1:
        try:
            _overview(reg)
        except Exception as exc:
            error_state("Base local indisponível", exc)
    with t2:
        _yaml_catalog(reg)
    with t3:
        _schema()
    with t4:
        _scout_upload(reg)
    provenance_panel(reg)
