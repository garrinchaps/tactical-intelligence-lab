"""👤 Tela do jogador — perfil, valor de mercado, temporada e TODOS os jogos com lances. Aberta pela busca única."""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

from src.ui.components import render_chart

from src.ui.components import comparison_table, empty_state, hero
from src.ui.crests import crest_img


def _millions(v) -> str:
    """€ em milhões; sem o número na fonte, lacuna (não € 0)."""
    n = pd.to_numeric(v, errors="coerce")
    return "—" if pd.isna(n) or n <= 0 else f"€ {n / 1e6:.1f} mi"


def _norm(s: str) -> str:
    from src.data_lake.ids import player_core

    return player_core(s)


def _pv(club) -> str:
    """Rodada 27l: versão do cache da página do jogador = versão do CLUBE dele (muda só com jogo novo do clube ou na
    virada do dia). A versão geral mudava a cada atualização (~10 min) e refazia forma/jogos sem nada novo."""
    from src.ui.context import get_service

    db = get_service().db
    club = str(club or "").strip()
    try:
        if club:
            from src.ui.pages.clubs import same_team_names

            return "pv:" + db.team_version(same_team_names(club) or [club])
    except Exception:
        pass
    return db.stable_version()


INDEX_PATH = __import__("pathlib").Path("data/processed/player_index.parquet")
INDEX_META_PATH = INDEX_PATH.with_suffix(".meta.json")


def _player_index_version(db_version: str) -> str:
    """SQLite revision + file revisions of the external lakes used by the player index."""
    parts = [str(db_version)]
    try:
        from src.data_lake.lake import Lake
        lake = Lake(sqlite_path=None)
        for name in ("tm_jogadores", "us_jogadores"):
            path = lake.path(name)
            try:
                stat = path.stat()
                parts.append(f"{name}:{stat.st_size}:{stat.st_mtime_ns}")
            except OSError:
                parts.append(f"{name}:missing")
    except Exception:
        parts.append("lake-unavailable")
    return "|".join(parts)


@st.cache_data(show_spinner=False)
def player_index(version: str) -> pd.DataFrame:
    """Índice pesado persistido, mas sempre vinculado à versão exata do banco para não servir aliases antigos."""
    import json

    import time as _time

    try:
        if INDEX_PATH.exists():
            meta = json.loads(INDEX_META_PATH.read_text(encoding="utf-8")) if INDEX_META_PATH.exists() else {}
            if str(meta.get("version", "")) == str(version):
                return pd.read_parquet(INDEX_PATH)
            # rodada 27k: a versão do banco muda a cada atualização (10 min) e o processo de fundo salvava o índice
            # sem versão — a busca e o perfil REFAZIAM o índice inteiro quase sempre (dezenas de segundos na base
            # real). Índice com menos de 26 h vale como está; o novo é montado em segundo plano.
            # rodada 27l: montar o índice lê as tabelas de lances e de números por jogador INTEIRAS (minutos no banco
            # de 19 GB) — nunca dentro do app quando já existe um índice; quem refaz é o processo de fundo (1×/dia,
            # com a tela parada). Só se o índice tiver mais de 7 dias o app refaz em segundo plano.
            if _time.time() - INDEX_PATH.stat().st_mtime > 7 * 86400:
                try:
                    from src.ui import bg_fetch

                    def _rebuild(v=str(version)):
                        from src.ui.context import get_service

                        save_player_index(build_player_index(get_service().db), v)
                    bg_fetch.schedule("player_index", _rebuild, cooldown_s=24 * 3600)
                except Exception:
                    pass
            return pd.read_parquet(INDEX_PATH)
    except Exception:
        pass
    from src.ui.context import get_service

    df = build_player_index(get_service().db)
    save_player_index(df, version)
    return df


def save_player_index(df: pd.DataFrame, version: str = "") -> None:
    """Substituição atômica do índice e do marcador de versão; não altera nenhuma tabela de origem."""
    import json
    import os

    try:
        INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = INDEX_PATH.with_suffix(".tmp")
        df.astype({c: "string" for c in df.columns if df[c].dtype == object}).to_parquet(tmp, index=False)
        os.replace(tmp, INDEX_PATH)
        meta_tmp = INDEX_META_PATH.with_suffix(".tmp")
        meta_tmp.write_text(json.dumps({"version": str(version)}, ensure_ascii=False), encoding="utf-8")
        os.replace(meta_tmp, INDEX_META_PATH)
    except Exception:
        # Não apaga a última fotografia válida; na ausência de marcador, a próxima leitura reconstrói o índice.
        pass


def build_player_index(db) -> pd.DataFrame:
    """Uma linha por (nome, fonte): eventos do banco + FotMob (boxscore) + Transfermarkt + Understat + Simonetti (quando houver)."""
    rows: List[Dict] = []
    with db.connect() as conn:
        try:
            ev = pd.read_sql_query("SELECT player_name AS nome, team_name AS clube, COUNT(DISTINCT match_id) AS jogos "
                                   "FROM events WHERE player_name IS NOT NULL GROUP BY player_name, team_name", conn)
            rows += [{"nome": r.nome, "clube": r.clube, "fonte": "eventos (StatsBomb/Wyscout)", "jogos": int(r.jogos)}
                     for r in ev.itertuples()]
        except Exception:
            pass
        # Índice também inclui atletas com estatísticas por jogador (FotMob, ESPN…), mesmo sem eventos com coordenadas.
        # Rodada 28r: antes só a FotMob entrava — com a FotMob fechada (401), os atletas dos jogos novos da ESPN
        # abriam "Jogador sem dados na base" mesmo com centenas de minutos.
        labels = {"fotmob": "FotMob (estatísticas)", "espn": "ESPN (estatísticas)",
                  "api_football": "API-Football (estatísticas)"}
        try:
            query_fm = (
                "SELECT s.player_name AS nome, s.team_name AS clube, m.data_source AS src, "
                "COUNT(DISTINCT s.match_id) AS jogos, "
                "MAX(CASE WHEN m.data_source = 'fotmob' AND json_valid(s.stats_json) "
                "THEN CAST(json_extract(s.stats_json, '$.fotmob_id') AS TEXT) END) AS fotmob_id "
                "FROM match_player_stats s JOIN matches m ON m.match_id = s.match_id "
                "WHERE COALESCE(m.data_source, '') NOT IN ('simulated', 'upload') AND s.player_name IS NOT NULL "
                "AND (s.minutes IS NULL OR s.minutes > 0) "
                "GROUP BY s.player_name, s.team_name, m.data_source")
            try:
                fm = pd.read_sql_query(query_fm, conn)
            except Exception:
                # SQLite sem JSON1: mantém o índice de nomes/clubes, apenas sem IDs do provedor.
                fm = pd.read_sql_query(
                    "SELECT s.player_name AS nome, s.team_name AS clube, m.data_source AS src, "
                    "COUNT(DISTINCT s.match_id) AS jogos "
                    "FROM match_player_stats s JOIN matches m ON m.match_id = s.match_id "
                    "WHERE COALESCE(m.data_source, '') NOT IN ('simulated', 'upload') AND s.player_name IS NOT NULL "
                    "GROUP BY s.player_name, s.team_name, m.data_source", conn)
            rows += [{"nome": r.nome, "clube": r.clube,
                      "fonte": labels.get(str(r.src), f"{r.src} (estatísticas)"), "jogos": int(r.jogos),
                      "fotmob_id": getattr(r, "fotmob_id", None)} for r in fm.itertuples()]
        except Exception:
            pass
    try:
        from src.data_lake.lake import Lake

        lake = Lake(sqlite_path=None)
        if lake.exists("tm_jogadores"):
            cols = ["nome", "clube", "ultima_temporada"]
            try:
                tm = lake.read("tm_jogadores", cols + ["nascimento", "nacionalidade", "transfermarkt_id"])
            except Exception:
                try:
                    tm = lake.read("tm_jogadores", cols + ["nascimento", "nacionalidade"])
                except Exception:
                    tm = lake.read("tm_jogadores", cols)
            tm = tm[pd.to_numeric(tm["ultima_temporada"], errors="coerce").fillna(0) >= 2015]
            rows += [{"nome": r.nome, "clube": r.clube, "fonte": "Transfermarkt", "jogos": None,
                      "nascimento": str(getattr(r, "nascimento", "") or "")[:10],
                      "nacionalidade": getattr(r, "nacionalidade", None),
                      "transfermarkt_id": getattr(r, "transfermarkt_id", None)} for r in tm.itertuples()]
        if lake.exists("us_jogadores"):
            us = lake.read("us_jogadores", ["nome", "clube"]).drop_duplicates()
            rows += [{"nome": r.nome, "clube": r.clube, "fonte": "Understat", "jogos": None} for r in us.itertuples()]
    except Exception:
        pass
    df = pd.DataFrame(rows)
    if not df.empty:
        from src.data_hub.player_resolver import resolve, save_candidates

        df["core"] = df["nome"].map(_norm)
        df = df[df["core"] != ""].copy()
        if "nascimento" not in df:
            df["nascimento"] = ""
        # B4: mesma pessoa só com nome + confirmação (nascimento, nacionalidade, clube/seleção em comum);
        # pares duvidosos vão para player_merge_candidates em vez de serem fundidos
        df["pessoa"], review = resolve(df)
        try:
            save_candidates(db, review)
        except Exception:
            pass
    return df


@st.cache_data(show_spinner=False, ttl=600)
def player_matches(name: str) -> pd.DataFrame:
    """Partidas com eventos em que o atleta aparece, com contagens diretas (sem processar a partida inteira)."""
    from src.data_hub import xg
    from src.ui.context import get_service

    q = f"""SELECT e.match_id, m.match_date, m.home_team_name, m.away_team_name, m.home_score, m.away_score,
                  m.competition_name, e.team_name, COUNT(*) AS acoes,
                  SUM(e.type_name = 'Pass') AS passes, SUM(e.type_name = 'Pass' AND e.pass_outcome_name IS NULL) AS passes_certos,
                  SUM(e.type_name = 'Shot') AS finalizacoes, SUM(e.type_name = 'Shot' AND e.shot_outcome_name = 'Goal') AS gols,
                  {xg.SQL_SUM} AS xg,
                  SUM(e.type_name = 'Dribble') AS dribles, SUM(e.type_name = 'Ball Recovery') AS recuperacoes
           FROM events e JOIN matches m ON m.match_id = e.match_id
           WHERE e.player_name = ? AND e.period <= 4 GROUP BY e.match_id ORDER BY m.match_date DESC"""
    with get_service().db.connect() as conn:
        try:
            return xg.fill_sums(conn, pd.read_sql_query(q, conn, params=(name,)), [name]).round({"xg": 2})
        except Exception:
            return pd.DataFrame()


@st.cache_data(show_spinner=False, ttl=3600, max_entries=128)
def player_match_rating(match_id: int, names: tuple) -> Optional[Dict]:
    """Nota 0–10 do atleta numa partida com lances (None = a partida não tem lances dele → fora da média)."""
    from src.analytics.rating_v2 import match_ratings_v2
    from src.ui.context import load_bundle, processed_events

    try:
        b = load_bundle(int(match_id))
        if b.events is None or b.events.empty:
            return None
        df, _ = processed_events(int(match_id), b.events)
        r = match_ratings_v2(df)
    except Exception:
        return None
    hit = r[r["jogador"].isin(names)] if not r.empty else r
    if hit.empty and not r.empty:                    # nome completo no banco × nome comum na partida processada
        from src.data_lake.ids import player_core

        wanted = [player_core(n).split() for n in names]

        def same(j):
            t = player_core(j).split()
            return any(t and w and t[0] == w[0] and (set(t) <= set(w) or set(w) <= set(t)) for w in wanted)
        hit = r[r["jogador"].map(same)]
        if len(hit) > 1:
            return None                              # ambíguo: melhor sem nota do que nota de outro jogador
    if hit.empty:
        return None
    x = hit.iloc[0]
    value = x.get("nota", x.get("nota_final"))
    return {
        "nota": None if value is None or pd.isna(value) else float(value),
        "desempenho": None if pd.isna(x.get("desempenho")) else float(x.get("desempenho")),
        "impacto": None if pd.isna(x.get("impacto")) else float(x.get("impacto")),
        "confianca": x.get("confianca"),
        "minutos": float(x["minutos"]),
        "setor": x.get("funcao", x.get("posicao", "")),
    }


def _ratings_block(pm: pd.DataFrame, names: List[str]) -> Dict[int, Dict]:
    from src.analytics.rating_v2 import RATING_ENGINE_VERSION

    key = "pl_ratings_" + RATING_ENGINE_VERSION + "_" + "|".join(sorted(names))
    if st.button("🏅 Calcular a nota em cada jogo (até os 10 mais recentes)", key=key + "_go"):
        out = {}
        bar = st.progress(0.0, text="abrindo as partidas…")
        ids = pm["match_id"].astype(int).tolist()[:10]
        for i, mid in enumerate(ids, 1):
            out[mid] = player_match_rating(mid, tuple(names))
            bar.progress(i / len(ids), text=f"{i}/{len(ids)} partidas")
        bar.empty()
        st.session_state[key] = out
    got = st.session_state.get(key) or {}
    if got:
        from src.analytics.player_ratings import player_average

        rows = pd.DataFrame([{"match_id": k, **v} for k, v in got.items() if v])
        avg = player_average(rows) if not rows.empty else player_average(pd.DataFrame(columns=["nota", "minutos"]))
        skipped = sum(1 for v in got.values() if not v)
        k1, k2, k3 = st.columns(3)
        k1.metric("Nota média (0–10)", "—" if avg["media"] is None else f"{avg['media']:.1f}",
                  help="Média só das partidas com lances do jogador e pelo menos 10 minutos em campo.")
        k2.metric("Minutos nesses jogos", f"{avg['minutos']}")
        k3.metric("Jogos na média", f"{avg['jogos_com_nota']} (mínimo {avg['minimo']})")
        if avg["aviso"]:
            st.warning(avg["aviso"].capitalize() + (f" — média provisória {avg['media_bruta']:.1f}." if avg["media_bruta"] else "."))
        st.caption((f"{skipped} jogo(s) sem lances do jogador ficaram fora da média (nunca contam como zero). " if skipped else "")
                   + "Nota 3.0: desempenho por função + impacto decisivo (gols, defesas-chave e disputa de pênaltis), sem transformar dado ausente em zero.")
    return got


def _same_club_rows(hit: pd.DataFrame, club: str) -> pd.DataFrame:
    """Linhas do índice desse atleta no clube pedido (nomes do clube entre fontes). Transfermarkt só entra se o
    cadastro também for desse clube — senão o "Otávio" do Cruzeiro herdaria os 132 jogos de outro Otávio."""
    from src.data_lake.ids import team_core

    try:
        from src.ui.pages.clubs import same_team_names

        cores = {team_core(n) for n in same_team_names(club)} | {team_core(club)}
    except Exception:
        cores = {team_core(club)}
    same = hit[hit["clube"].fillna("").map(lambda c: team_core(str(c)) in cores)]
    return same


def _age_matches_source_rows(frame: pd.DataFrame, expected_age=None) -> pd.DataFrame:
    """Reject source records whose birth year cannot match the selected player's age."""
    if frame is None or frame.empty or expected_age is None or pd.isna(expected_age) or "nascimento" not in frame:
        return frame
    birth = pd.to_datetime(frame["nascimento"], errors="coerce")
    known = birth.notna()
    if not known.any():
        return frame
    age_now = pd.Timestamp.today().year - birth.dt.year
    return frame[known & ((age_now - float(expected_age)).abs() <= 1)]


def _source_rows_for_player(frame: pd.DataFrame, names, club: str, id_col: str = "", expected_age=None) -> pd.DataFrame:
    """Resolve source rows only inside the selected club; reject ambiguous IDs and age conflicts."""
    if frame is None or frame.empty or not club or "nome" not in frame or "clube" not in frame:
        return pd.DataFrame()
    scoped = _same_club_rows(frame, club)
    if scoped.empty:
        return scoped
    wanted = list(dict.fromkeys(str(n).strip() for n in (names or []) if n and str(n).strip()))
    wanted_cores = {_norm(n) for n in wanted}
    hit = scoped[scoped["nome"].map(_norm).isin(wanted_cores)].copy()
    hit = _age_matches_source_rows(hit, expected_age)
    if hit.empty and wanted:
        from src.squad.matchday import canonical_names
        candidate_scope = _age_matches_source_rows(scoped, expected_age)
        mapped = canonical_names(wanted, candidate_scope["nome"].astype(str).unique().tolist())
        resolved = set(mapped.values())
        if resolved:
            hit = candidate_scope[candidate_scope["nome"].astype(str).isin(resolved)].copy()
    if hit.empty:
        return hit
    if id_col:
        if id_col not in hit:
            return hit.iloc[0:0]
        ids = hit[id_col].dropna().astype(str).unique()
        if len(ids) != 1:
            return hit.iloc[0:0]
    return hit

def render(_ctx=None) -> None:
    from src.ui import nav
    from src.ui.context import get_service

    nav.back_button(key="player_back")
    core, given = nav.param("core"), nav.param("name")
    want_club, want_pid = str(nav.param("club") or ""), str(nav.param("pid") or "")
    expected_age = nav.param("age")
    try:
        expected_age = float(expected_age) if expected_age is not None and pd.notna(expected_age) else None
    except (TypeError, ValueError):
        expected_age = None
    if not (core or given):
        empty_state("Nenhum jogador escolhido", "Use o 🔎 Buscar e clique no jogador.", "👤")
        return
    idx = player_index(_player_index_version(get_service().db.stable_version()))
    core = core or _norm(given)
    if not idx.empty:
        person = core if core in set(idx["pessoa"]) else next(iter(idx.loc[idx["core"] == core, "pessoa"]), core)
        hit = idx[idx["pessoa"] == person]
    else:
        hit = idx
    if want_club and not hit.empty:
        # rodada 24: aberto a partir de um elenco/tabela → só o atleta DESSE clube (homônimo de outro clube não entra)
        hit = _same_club_rows(hit, want_club)
    if hit.empty and want_club:
        hit = pd.DataFrame([{"nome": given or core, "clube": want_club, "fonte": "elenco do clube", "jogos": None,
                             "core": core, "pessoa": core}])
    if hit.empty:
        empty_state("Jogador sem dados na base", "", "👤", "Abra partidas com eventos ou sincronize o Transfermarkt e a ESPN (o Understat está fora do ar desde 16/11/2026).")
        return
    # rodada 27: clube do cabeçalho = clube ATUAL do Scout (elenco FotMob / último jogo por clube). Antes vinha o do
    # cadastro do Transfermarkt (Zé Lucas no Sport) ou a seleção de base (Eduardo Pape no "Brazil U17")
    cur_club = ""
    if not want_club:
        try:
            from src.scout import snapshot as _S

            _r = _S.find_player(core, hit["nome"].unique().tolist(), "", pid=want_pid, age=expected_age)
            cur_club = str((_r or {}).get("clube") or "")
            cur_club = "" if cur_club.lower() in ("nan", "none") else cur_club
        except Exception:                      # noqa: BLE001
            cur_club = ""
    from src.squad.planner import national_team_key as _ntk

    def _club_ok(x):
        return isinstance(x, str) and x and not _ntk(x)
    p = {"core": core, "nome": min(hit["nome"], key=len), "nome_longo": max(hit["nome"], key=len),
         "clube": want_club or cur_club or next((x for x in list(hit.loc[hit["fonte"] == "Transfermarkt", "clube"])
                                                 + list(hit["clube"]) if _club_ok(x)), ""),
         "fontes": ", ".join(sorted(set(hit["fonte"])))}
    names = hit["nome"].unique().tolist()
    profile_club = want_club or p["clube"] or ""
    # Perfil do Scout validado pelo clube (e idade, quando veio do elenco); não reutiliza um PID sem conferência.
    profile_scout = None
    try:
        from src.scout import snapshot as _S
        profile_scout = _S.find_player(core, names, profile_club, pid=want_pid, age=expected_age)
    except Exception:
        profile_scout = None
    if expected_age is None and profile_scout:
        age_value = pd.to_numeric(pd.Series([profile_scout.get("idade")]), errors="coerce").iloc[0]
        expected_age = float(age_value) if pd.notna(age_value) else None
    source_names = list(dict.fromkeys(names + ([str(profile_scout.get("nome"))] if profile_scout and profile_scout.get("nome") else [])))
    st.markdown(f'<div class="til-profile">{crest_img(p["clube"] or "?", "lg")}<div><div class="n">{p["nome"]}</div>'
                f'<div class="d">{p["nome_longo"] if p["nome_longo"] != p["nome"] else ""} · {p["clube"]} · fontes: {p["fontes"]}</div>'
                f'</div></div>', unsafe_allow_html=True)
    favorites = st.session_state.setdefault("til_favorite_players", [])
    is_favorite = any(x.get("core") == p["core"] for x in favorites)
    if st.button("⭐ Remover dos alvos" if is_favorite else "☆ Adicionar aos alvos de análise",
                 key=f"til_fav_{p['core']}"):
        if is_favorite:
            st.session_state["til_favorite_players"] = [x for x in favorites if x.get("core") != p["core"]]
        else:
            st.session_state["til_favorite_players"] = favorites + [{"core": p["core"], "nome": p["nome"],
                                                                       "clube": p["clube"]}]
        st.rerun()
    if p["clube"]:
        nav.link(f"🛡️ Ver o time: {p['clube']}", "time", key="player_team", name=p["clube"])
    # rodada 34 (L2): a aba do Understat só aparece quando há números guardados deste jogador (a fonte está fora do ar)
    from src.ui import understat_tabs as _UT

    us_rows = _UT.player_rows(source_names, p["clube"], expected_age=expected_age, resolver=_source_rows_for_player)
    _labels = _UT.tabs_with_optional(["📋 Visão geral (olheiro)", "🗓️ Jogos", "📊 Scout por 90 min",
                                      "📚 Carreira (Transfermarkt)", "💶 Perfil e valor", "📈 Temporada (Understat)"],
                                     "📈 Temporada (Understat)", not us_rows.empty)
    _tabs = st.tabs(_labels, key=f"player_tabs_{p['core']}", on_change="rerun")
    t0, t1, t5, t4, t2 = _tabs[:5]
    t3 = _tabs[5] if len(_tabs) > 5 else None
    with t0:
        if t0.open is not False:          # rodada 23: visão geral estilo FM com números medidos
            from src.scout import snapshot as S
            from src.ui import player_fm

            row = profile_scout
            # rodada 27e: o cartão usa a MESMA qualidade, potencial e posição do Scout (antes: média da nota por jogo,
            # "67 ponta" para o Bontempo e "75 centroavante" para o Mbappé)
            _player_card(p["nome"], tuple(source_names), profile_club, row=row)
            if row:
                from src.analytics.rating_v2 import RATING_ENGINE_VERSION

                form = _form_data(tuple(source_names), _pv(profile_club) + ":" + RATING_ENGINE_VERSION, profile_club)
                player_fm.overview(row, key=f"pfm_{p['core']}", form=form)
            else:
                st.caption("Atributos, capacidade e potencial aparecem quando o atleta está no universo do Scout (jogou "
                           "minutos medidos pela FotMob/ESPN no último ano).")
            _youth_panel(tuple(source_names), get_service().db.stable_version(), expected_age)
    with t5:
        if t5.open is not False:
            _scout_tab(source_names, profile_club)
    with t4:
        if t4.open is not False:          # rodada 27e: só monta a aba aberta (página mais rápida)
            _career_tab(p["core"], source_names, p["clube"], expected_age)
    with t1:
        if t1.open is not False:          # rodada 27e: só monta a aba aberta (página mais rápida)
            frames = [player_matches(n) for n in source_names]
            pm = pd.concat([f for f in frames if not f.empty], ignore_index=True) if any(not f.empty for f in frames) else pd.DataFrame()
            if not pm.empty:                                   # B4: mesmo jogo em duas fontes conta uma vez
                from src.data_hub.player_resolver import merge_match_rows

                pm = merge_match_rows(pm)
            nat_key = _player_country((profile_scout or {}).get("nacionalidade"))
            if not pm.empty and "team_name" in pm:
                # Nunca mantém partidas de nome homônimo sem um clube atual confirmado.
                # rodada 27o: jogos pela SELEÇÃO do país dele também ficam (Yamal pela Espanha)
                full = pm.rename(columns={"team_name": "clube"})
                same = _same_club_rows(full, profile_club) if profile_club else full.iloc[0:0]
                pm = pd.concat([same, _national_rows(full, nat_key)]).drop_duplicates("match_id") \
                    .rename(columns={"clube": "team_name"}) if profile_club else pm.iloc[0:0]
            bg_all = _box_games(tuple(source_names), profile_club, _pv(profile_club), nat_key)
            if pm.empty:
                # rodada 27e: sem jogos com lances, mostra os jogos com ESTATÍSTICAS dele (FotMob/ESPN) — antes a aba ficava
                # vazia para quase todo jogador do Brasil
                bg = bg_all
                if bg.empty:
                    empty_state("Nenhum jogo deste atleta com números na base", "", "🗓️",
                                "Os jogos aparecem quando a FotMob/ESPN trazem os números por jogador da partida.")
                else:
                    _box_games_view(bg)
            else:
                pm = pm.sort_values("match_date", ascending=False)
                k = st.columns(5)
                k[0].metric("Jogos", len(pm))
                k[1].metric("Gols", int(pm["gols"].sum()))
                k[2].metric("xG", round(float(pm["xg"].sum()), 2))
                k[3].metric("Passes certos", f"{int(pm['passes_certos'].sum())} de {int(pm['passes'].sum())}")
                k[4].metric("Finalizações", int(pm["finalizacoes"].sum()))
                if pm["xg_estimado"].any():
                    st.caption(f"xG estimado pelo laboratório em {int(pm['xg_estimado'].sum())} de {len(pm)} jogos: a fonte não publicou o xG dos chutes deles.")
                notes = _ratings_block(pm, source_names)
                for i, r in enumerate(pm.to_dict("records")):
                    a, b = st.columns([8, 1.3])
                    nt = (notes.get(int(r["match_id"])) or {}).get("nota") if notes else None
                    score = f"{int(r['home_score'])} – {int(r['away_score'])}" if pd.notna(r["home_score"]) else "x"
                    a.markdown(f'<div class="til-result"><div class="tm r">{r["home_team_name"]}</div><div class="sc">{score}</div>'
                               f'<div class="tm">{r["away_team_name"]}</div><div class="meta">{r["competition_name"]}<br>'
                               f'{r["match_date"]} · {int(r["acoes"])} ações · {int(r["gols"] or 0)} gol(s) · xG {r["xg"]}'
                               + (f' · 🏅 {nt:.1f}' if nt is not None else '') + '</div></div>',
                               unsafe_allow_html=True)
                    b.write("")
                    if b.button("Analisar →", key=f"pl_open_{r['match_id']}_{i}", width="stretch", type="primary"):
                        st.session_state["team_focus"] = r["team_name"]
                        nav.open_view("jogo", match_id=int(r["match_id"]))
                # rodada 27o: os jogos que só têm ESTATÍSTICAS (FotMob/ESPN — seleção, Copa do Rei…) também aparecem
                if not bg_all.empty:
                    seen = {(str(d)[:10]) for d in pm["match_date"]}
                    near = {str((pd.Timestamp(d) + pd.Timedelta(days=k)).date()) for d in seen for k in (-1, 0, 1)}
                    rest = bg_all[~bg_all["match_date"].astype(str).str[:10].isin(near)]
                    if not rest.empty:
                        st.markdown(f"##### Outros jogos com estatísticas ({len(rest)}) — inclui seleção e copas")
                        _box_games_view(rest)
    with t2:
        if t2.open is not False:          # rodada 27e: só monta a aba aberta (página mais rápida)
            try:
                from src.data_lake.lake import Lake

                lake = Lake(sqlite_path=None)
                tm = lake.read("tm_jogadores") if lake.exists("tm_jogadores") else pd.DataFrame()
            except Exception:
                tm = pd.DataFrame()
            r = _source_rows_for_player(tm, source_names, p["clube"], "transfermarkt_id", expected_age)
            if r.empty:
                empty_state("Sem perfil do Transfermarkt", "", "💶", "python -m src.data_hub.sync --only transfermarkt lake")
            else:
                x = r.sort_values("ultima_temporada", ascending=False).iloc[0]
                c = st.columns(5)
                c[0].metric("Valor atual", _millions(x.get("valor_mercado_eur")))
                c[1].metric("Maior valor", _millions(x.get("maior_valor_eur")))
                c[2].metric("Posição", f"{x.get('funcao') or x.get('posicao') or '—'}")
                c[3].metric("Nascimento", str(x.get("nascimento", "—"))[:10])
                c[4].metric("Contrato até", str(x.get("fim_contrato", "—"))[:10])
                if lake.exists("tm_valores"):
                    from src.squad import data as D

                    v = D.table("tm_valores", None, "transfermarkt_id", [x["transfermarkt_id"]]).sort_values("data")
                    if not v.empty:
                        from src.ui import charts

                        render_chart(charts.lines(v.assign(valor=v["valor_mercado_eur"] / 1e6), "data", ["valor"],
                                                     "Valor de mercado ao longo do tempo (€ mi, Transfermarkt)", "€ mi"),
                                        width="stretch")
    if t3 is not None:
        with t3:
            if t3.open is not False:          # rodada 27e: só monta a aba aberta (página mais rápida)
                cols = [c for c in ["temporada", "liga", "clube", "jogos", "minutos", "gols", "xG", "npxG", "assistencias",
                                    "xA", "chutes", "passes_chave", "xGChain", "xGBuildup"] if c in us_rows.columns]
                comparison_table(us_rows[cols].sort_values("temporada", ascending=False), _UT.NOTE)


# ------------------------------------------------------------------------------------------------ scout e carreira
SCOUT_SQL = """
SELECT e.match_id, MIN(e.minute) AS m0, MAX(e.minute) AS m1, COUNT(*) AS acoes,
  SUM(e.type_name = 'Pass') AS passes, SUM(e.type_name = 'Pass' AND e.pass_outcome_name IS NULL) AS passes_certos,
  SUM(e.type_name = 'Pass' AND e.pass_outcome_name IS NULL AND e.end_x >= 80) AS passes_certos_terco_final,
  SUM(e.type_name = 'Pass' AND e.x < 60) AS passes_proprio_campo,
  SUM(e.type_name = 'Pass' AND e.pass_outcome_name IS NULL AND e.x < 60) AS passes_certos_proprio_campo,
  SUM(e.type_name = 'Pass' AND COALESCE(e.pass_length, 0) >= 32) AS bolas_longas,
  SUM(e.type_name = 'Pass' AND COALESCE(e.pass_length, 0) >= 32 AND e.pass_outcome_name IS NULL) AS bolas_longas_certas,
  SUM(e.type_name = 'Pass' AND e.is_pass_cross = 1) AS cruzamentos,
  SUM(e.type_name = 'Pass' AND e.is_pass_cross = 1 AND e.pass_outcome_name IS NULL) AS cruzamentos_certos,
  SUM(e.type_name = 'Pass' AND e.is_pass_through_ball = 1) AS passes_em_profundidade,
  SUM(e.type_name = 'Shot') AS finalizacoes,
  SUM(e.type_name = 'Shot' AND e.shot_outcome_name IN ('Goal', 'Saved', 'Saved To Post')) AS finalizacoes_no_gol,
  SUM(e.type_name = 'Shot' AND e.shot_outcome_name = 'Goal') AS gols,
  SUM(e.type_name = 'Shot' AND e.shot_outcome_name = 'Goal' AND e.x >= 102 AND e.y BETWEEN 18 AND 62) AS gols_dentro_da_area,
  SUM(e.type_name = 'Shot' AND e.shot_outcome_name = 'Goal' AND e.shot_body_part_name = 'Head') AS gols_de_cabeca,
  SUM(e.type_name = 'Shot' AND e.shot_type_name = 'Penalty') AS penaltis,
  {xg_sum} AS xg,
  SUM(e.type_name = 'Dribble') AS dribles, SUM(e.type_name = 'Duel') AS duelos,
  SUM(e.type_name = 'Duel' AND e.duel_outcome_name IN ('Won', 'Success', 'Success In Play', 'Success Out')) AS duelos_ganhos,
  SUM(e.type_name = 'Duel' AND e.duel_type_name LIKE 'Aerial%') AS duelos_aereos,
  SUM(e.type_name = 'Duel' AND e.duel_type_name = 'Aerial Won') AS duelos_aereos_ganhos,
  SUM(e.type_name = 'Duel' AND e.duel_type_name = 'Tackle') AS desarmes,
  SUM(e.type_name = 'Interception') AS interceptacoes, SUM(e.type_name = 'Clearance') AS cortes,
  SUM(e.type_name = 'Block') AS bloqueios, SUM(e.type_name = 'Ball Recovery') AS recuperacoes,
  SUM(e.type_name = 'Ball Recovery' AND e.x >= 80) AS recuperacoes_no_ataque,
  SUM(e.type_name = 'Dispossessed') + SUM(e.type_name = 'Miscontrol') +
    SUM(e.type_name = 'Pass' AND e.pass_outcome_name IS NOT NULL) AS perdas_de_posse,
  SUM(e.type_name = 'Foul Committed') AS faltas_cometidas, SUM(e.type_name = 'Foul Won') AS faltas_sofridas,
  SUM(e.type_name = 'Error') AS erros,
  SUM(e.foul_committed_card_name LIKE '%Yellow%') AS amarelos, SUM(e.foul_committed_card_name LIKE '%Red%') AS vermelhos
FROM events e WHERE e.player_name IN ({ph}){team_filter} AND e.period <= 4 GROUP BY e.match_id
"""

SCOUT_GROUPS = {
    "Atacando": [("gols", "Gols"), ("xg", "Gols esperados (xG)"), ("finalizacoes", "Finalizações"),
                 ("finalizacoes_no_gol", "Finalizações no gol"), ("gols_dentro_da_area", "Gols de dentro da área"),
                 ("gols_de_cabeca", "Gols de cabeça"), ("penaltis", "Pênaltis cobrados")],
    "Passe": [("passes", "Passes"), ("passes_certos", "Passes certos"),
              ("passes_certos_terco_final", "Passes certos no terço final"),
              ("passes_certos_proprio_campo", "Passes certos no próprio campo"), ("bolas_longas_certas", "Bolas longas certas"),
              ("cruzamentos_certos", "Cruzamentos certos"), ("passes_em_profundidade", "Passes em profundidade"),
              ("acoes", "Ações com a bola e sem a bola")],
    "Defendendo": [("desarmes", "Desarmes"), ("interceptacoes", "Interceptações"), ("cortes", "Cortes"),
                   ("bloqueios", "Bloqueios"), ("recuperacoes", "Bolas recuperadas"),
                   ("recuperacoes_no_ataque", "Bolas recuperadas no ataque"), ("erros", "Erros")],
    "Outros": [("dribles", "Dribles tentados"), ("duelos_ganhos", "Duelos ganhos"), ("duelos_aereos_ganhos", "Duelos aéreos ganhos"),
               ("perdas_de_posse", "Perdas de posse"), ("faltas_cometidas", "Faltas cometidas"),
               ("faltas_sofridas", "Faltas sofridas"), ("amarelos", "Amarelos"), ("vermelhos", "Vermelhos")],
}


@st.cache_data(show_spinner=False, ttl=900, max_entries=32)
def player_scout(names: tuple, teams: tuple = ()) -> pd.DataFrame:
    from src.data_hub import xg
    from src.ui.context import get_service

    if not names:
        return pd.DataFrame()
    ph = ",".join("?" * len(names))
    team_filter = ""
    params = list(names)
    if teams:
        th = ",".join("?" * len(teams))
        team_filter = f" AND e.team_name IN ({th})"
        params.extend(teams)
    with get_service().db.connect() as conn:
        try:
            return xg.fill_sums(conn, pd.read_sql_query(SCOUT_SQL.format(ph=ph, team_filter=team_filter, xg_sum=xg.SQL_SUM), conn, params=params), names)
        except Exception:
            return pd.DataFrame()


BOX_COLS = [("totalGoals", "Gols"), ("goalAssists", "Assist."), ("totalShots", "Finalizações"), ("xg", "xG"),
            ("xa", "xA"), ("chances_created", "Chances criadas"), ("accurate_passes", "Passes certos"),
            ("accurate_passes_total", "Passes"), ("passes_into_final_third", "Passes no terço final"),
            ("dribbles_succeeded", "Dribles certos"), ("matchstats.headers.tackles", "Desarmes"),
            ("interceptions", "Interceptações"), ("recoveries", "Recuperações"), ("aerials_won", "Aéreos ganhos"),
            ("duel_won", "Duelos ganhos"), ("saves", "Defesas")]


def dedupe_same_match(r: pd.DataFrame) -> pd.DataFrame:
    """Rodada 27m: a MESMA partida vinda de duas fontes ("Santos 2 x 1 Cruzeiro" 13/09 FotMob × "Santos FC 2 x 1
    Cruzeiro EC" 12/09 ESPN, fuso) aparecia duas vezes. Mesma partida = mesmos times (nome normalizado), mesmo placar
    e data ±1 dia. Fica a versão mais completa (com nota e minutos; FotMob antes)."""
    if r is None or r.empty or not {"match_date", "home_team_name", "away_team_name"} <= set(r.columns):
        return r
    from datetime import date as _date

    from src.data_lake.ids import team_core

    d = r.copy()
    rich = (pd.to_numeric(d.get("rating"), errors="coerce").notna().astype(int) * 2
            + (pd.to_numeric(d.get("minutes"), errors="coerce").fillna(0) > 0).astype(int)
            + d.get("data_source", pd.Series("", index=d.index)).astype(str).eq("fotmob").astype(int))
    d = d.assign(_rich=rich).sort_values("_rich", ascending=False)
    kept, seen = [], {}
    for i, row in d.iterrows():
        key = (team_core(str(row["home_team_name"])), team_core(str(row["away_team_name"])),
               str(row.get("home_score")), str(row.get("away_score")))
        try:
            day = _date.fromisoformat(str(row["match_date"])[:10]).toordinal()
        except ValueError:
            kept.append(i)
            continue
        days = seen.setdefault(key, [])
        if any(abs(day - x) <= 1 for x in days):
            continue
        days.append(day)
        kept.append(i)
    return d.loc[kept].drop(columns=["_rich"]).sort_values("match_date", ascending=False)


def _player_country(nat) -> str:
    try:
        from src.squad.planner import _country_key

        return _country_key(str(nat or "")) if nat and str(nat).lower() not in ("nan", "none") else ""
    except Exception:                       # noqa: BLE001
        return ""


def _national_rows(frame: pd.DataFrame, country: str) -> pd.DataFrame:
    """Rodada 27o: jogos pela seleção do PAÍS do atleta (sem país conhecido, nenhuma seleção — homônimo não entra)."""
    if frame is None or frame.empty or not country or "clube" not in frame:
        return frame.iloc[0:0] if frame is not None else pd.DataFrame()
    from src.squad.planner import national_team_key as _ntk

    return frame[frame["clube"].map(lambda x: _ntk(str(x or "")) == country)]


@st.cache_data(show_spinner=False, ttl=6 * 3600, max_entries=200)
def _box_games(names: tuple, club: str, version: str, country: str = "") -> pd.DataFrame:
    """Jogos do atleta com números por jogador (FotMob/ESPN), dos últimos 3 anos, só do clube pedido (homônimo de
    outro clube não entra) e sem repetir a mesma partida de duas fontes."""
    import json

    from src.ui.context import get_service

    if not names or not club:
        return pd.DataFrame()
    ph = ",".join("?" * len(names))
    since = (pd.Timestamp.today() - pd.Timedelta(days=3 * 365)).date().isoformat()
    try:
        sql = (f"""SELECT m.match_id, m.match_date, m.competition_name, m.home_team_name, m.away_team_name, m.home_score,
                           m.away_score, m.data_source, p.team_name AS clube, p.player_name, p.minutes, p.rating, p.stats_json
                    FROM match_player_stats p {{hint}} JOIN matches m ON m.match_id = p.match_id
                    WHERE p.player_name IN ({ph}) AND m.match_date >= ?
                    ORDER BY m.match_date DESC LIMIT 400""")
        with get_service().db.connect() as conn:
            try:                                 # rodada 27p: pelo índice do nome (o planejador varria 3 anos de jogos)
                r = pd.read_sql_query(sql.format(hint="INDEXED BY idx_pstats_player"), conn, params=[*names, since])
            except Exception:
                r = pd.read_sql_query(sql.format(hint=""), conn, params=[*names, since])
    except Exception:
        return pd.DataFrame()
    if r.empty:
        return r
    if club:
        same = _same_club_rows(r, club)
        try:
            nat = _national_rows(r, country)                    # jogos pela seleção DO PAÍS dele também contam
        except Exception:
            nat = r.iloc[0:0]
        r = pd.concat([same, nat]).drop_duplicates("match_id") if not same.empty else r
    r = dedupe_same_match(r)                                                    # mesma partida em duas fontes
    from src.scout.measured import seen_in, with_zeros

    seen = seen_in(get_service().db, r["match_id"])      # rodada 34: medido na partida e ausente nele = 0; não medido = vazio
    st_ = pd.Series([with_zeros(json.loads(x) if x else {}, m, seen) for x, m in zip(r["stats_json"], r["match_id"])], index=r.index, dtype=object)
    for k, _ in BOX_COLS:
        r[k] = pd.to_numeric(st_.map(lambda d: d.get(k)), errors="coerce")
    r["minutes"] = pd.to_numeric(r["minutes"], errors="coerce").combine_first(
        pd.to_numeric(st_.map(lambda d: d.get("minutes")), errors="coerce"))
    return r.drop(columns=["stats_json"]).sort_values("match_date", ascending=False).reset_index(drop=True)


def _known_total(v: pd.Series, decimals: int = 0) -> str:
    """Soma do que foi medido; "—" quando nenhuma partida mediu (o xG da súmula da ESPN aparecia como 0,00)."""
    x = pd.to_numeric(v, errors="coerce").sum(min_count=1)
    return "—" if pd.isna(x) else f"{x:.{decimals}f}".replace(".", ",")


def _box_games_view(bg: pd.DataFrame) -> None:
    k = st.columns(5)
    played = pd.to_numeric(bg["minutes"], errors="coerce").fillna(0) > 0
    k[0].metric("Jogos (em campo)", int(played.sum()))
    k[1].metric("Minutos", int(bg["minutes"].fillna(0).sum()))
    k[2].metric("Gols", _known_total(bg["totalGoals"]))
    k[3].metric("Assistências", _known_total(bg["goalAssists"]))
    nt = pd.to_numeric(bg["rating"], errors="coerce")
    k[4].metric("Nota média (FotMob)", f"{nt.mean():.2f}".replace(".", ",") if nt.notna().any() else "—")
    show = bg.copy()
    show["Jogo"] = show["home_team_name"] + " " + show["home_score"].map(lambda x: "" if pd.isna(x) else str(int(x))) + \
        " x " + show["away_score"].map(lambda x: "" if pd.isna(x) else str(int(x))) + " " + show["away_team_name"]
    cols = {"match_date": "Data", "competition_name": "Competição", "Jogo": "Jogo", "clube": "Pelo time",
            "minutes": "Minutos", "rating": "Nota", **dict(BOX_COLS)}
    show = show[[c for c in cols if c in show]].rename(columns=cols)
    show = show.loc[:, show.notna().any()]
    comparison_table(show.head(60))
    st.caption("Jogos com os números por jogador da FotMob/ESPN (sem todos os lances). Número que a fonte não mediu "
               "aparece vazio, não como zero.")


def _per90_rows(bg: pd.DataFrame) -> pd.DataFrame:
    """Cada indicador por 90 minutos dos jogos em que a partida o mediu."""
    rows = []
    for key, lab in BOX_COLS:
        v = bg[key]
        m = float(bg.loc[v.notna(), "minutes"].fillna(0).sum())
        if v.notna().any() and m > 0:
            rows.append({"Indicador": lab, "Por 90": round(float(v.sum()) / m * 90, 2), "Total": round(float(v.sum()), 2),
                         "Jogos medidos": int(v.notna().sum())})
    return pd.DataFrame(rows)


def _box_per90_view(bg: pd.DataFrame) -> None:
    mins = float(bg["minutes"].fillna(0).sum())
    k = st.columns(4)
    k[0].metric("Jogos", len(bg))
    k[1].metric("Minutos", f"{mins:.0f}")
    k[2].metric("Minutos por jogo", f"{mins / max(len(bg), 1):.0f}")
    k[3].metric("Gols / xG", f"{_known_total(bg['totalGoals'])} / {_known_total(bg['xg'], 2)}")
    rows = _per90_rows(bg)
    if not rows.empty:
        comparison_table(rows)
    st.caption("Por 90 minutos pelos números por jogador da FotMob/ESPN: cada indicador é dividido só pelos minutos dos "
               "jogos em que a fonte o mediu.")


def _scout_tab(names: List[str], club: str = "") -> None:
    if not club:
        empty_state("Clube do atleta não confirmado", "", "📊",
                    "Não agregamos estatísticas por nome sem um clube de referência, para evitar misturar homônimos.")
        return
    teams = ()
    if club:
        try:
            from src.ui.pages.clubs import same_team_names
            teams = tuple(dict.fromkeys([club, *same_team_names(club)]))
        except Exception:
            teams = (club,)
    sc = player_scout(tuple(names), teams)
    if sc.empty:
        from src.ui.context import get_service

        bg = _box_games(tuple(names), club, _pv(club))
        if bg.empty:
            empty_state("Sem jogos com números deste atleta", "", "📊",
                        "O scout por 90 minutos usa os lances (StatsBomb, Wyscout, OpenPlay) ou os números por jogador "
                        "da FotMob/ESPN.")
            return
        _box_per90_view(bg)
        return
    sc = sc.fillna(0)
    minutes = (sc["m1"] - sc["m0"]).clip(lower=1, upper=125)        # tempo entre a 1ª e a última ação: estimativa
    tot_min = float(minutes.sum())
    k = st.columns(4)
    k[0].metric("Jogos", len(sc))
    k[1].metric("Minutos (estimados)", f"{tot_min:.0f}")
    k[2].metric("Minutos por jogo", f"{tot_min / len(sc):.0f}")
    k[3].metric("Gols / xG", f"{int(sc['gols'].sum())} / {sc['xg'].sum():.2f}")
    per = lambda c: sc[c].sum() / max(tot_min, 1) * 90
    pct = lambda a, b: f" ({sc[a].sum() / sc[b].sum() * 100:.0f}%)" if sc[b].sum() else ""
    pairs = {"passes_certos": ("passes_certos", "passes"), "cruzamentos_certos": ("cruzamentos_certos", "cruzamentos"),
             "bolas_longas_certas": ("bolas_longas_certas", "bolas_longas"),
             "passes_certos_proprio_campo": ("passes_certos_proprio_campo", "passes_proprio_campo"),
             "duelos_ganhos": ("duelos_ganhos", "duelos"), "duelos_aereos_ganhos": ("duelos_aereos_ganhos", "duelos_aereos"),
             "finalizacoes_no_gol": ("finalizacoes_no_gol", "finalizacoes")}
    tab_names = {"Atacando": "⚽ Ofensivo", "Passe": "🎯 Passes", "Defendendo": "🛡️ Defensivo", "Outros": "⚔️ Duelos e outros"}
    order = ["Defendendo", "Atacando", "Passe", "Outros"]                 # C5: abas Defensivo, Ofensivo, Passes
    tabs = st.tabs([tab_names[g] for g in order if g in SCOUT_GROUPS])
    for tab, group in zip(tabs, [g for g in order if g in SCOUT_GROUPS]):
        items = SCOUT_GROUPS[group]
        rows = [{"Indicador": lab, "Por 90": f"{per(key):.2f}" + (pct(*pairs[key]) if key in pairs else ""),
                 "Total": f"{sc[key].sum():.2f}" if key == "xg" else int(sc[key].sum())} for key, lab in items]
        with tab:
            comparison_table(pd.DataFrame(rows))
    if sc["xg_estimado"].any():
        st.caption(f"xG estimado pelo laboratório em {int(sc['xg_estimado'].sum())} de {len(sc)} jogos: a fonte não publicou o xG dos chutes deles.")
    st.caption("Calculado dos lances de cada jogo na base (período normal + prorrogação; sem disputa de pênaltis). "
               "Minutos estimados pelo intervalo entre a primeira e a última ação do atleta em cada jogo. "
               "Velocidade, distância e mapa de calor de rastreamento não existem nas fontes abertas.")


def _career_tab(core: str, names, club: str, expected_age=None) -> None:
    from src.squad import data as D

    tm = D.table("tm_jogadores", ["transfermarkt_id", "nome", "ultima_temporada", "clube", "nascimento"])
    hit = _source_rows_for_player(tm, names or [core], club, "transfermarkt_id", expected_age)
    if hit.empty:
        empty_state("Carreira do Transfermarkt não vinculada com segurança", "", "📚",
                    "Não exibimos a carreira de homônimos de outros clubes. É necessário um cadastro único do atleta "
                    "no clube selecionado; sincronize o Transfermarkt se estiver faltando.")
        return
    ids = hit["transfermarkt_id"].dropna().astype(str).unique()
    if len(ids) != 1:
        empty_state("Cadastro do Transfermarkt ambíguo", "", "📚",
                    "Há mais de um ID possível para este nome e clube; nenhum perfil foi escolhido automaticamente.")
        return
    pid = ids[0]
    ap = D.table("tm_aparicoes", None, "transfermarkt_id", [pid])
    if ap.empty:
        empty_state("Sem aparições jogo a jogo", "", "📚",
                    "Rode python -m src.data_hub.sync --only transfermarkt para baixar as aparições (carreira).")
        return
    ap = ap.copy()
    d = pd.to_datetime(ap["data"], errors="coerce")
    ap["temporada"] = [f"{y}/{y + 1}" if m >= 7 else f"{y - 1}/{y}" for y, m in zip(d.dt.year.fillna(0).astype(int),
                                                                                 d.dt.month.fillna(1).astype(int))]
    clubs = D.clubs()
    cname = dict(zip(clubs["transfermarkt_id"].astype(str), clubs["nome"])) if not clubs.empty else {}
    ap["clube"] = ap["clube_id"].astype(str).str.replace(r"\.0$", "", regex=True).map(cname).fillna("—")
    g = ap.groupby(["temporada", "clube"])
    car = pd.DataFrame({"Jogos": g.size(), "Minutos": g["minutos"].sum(), "Gols": g["gols"].sum(),
                        "Assist.": g["assistencias"].sum(), "Amarelos": g["amarelos"].sum(),
                        "Vermelhos": g["vermelhos"].sum()}).reset_index().sort_values("temporada", ascending=False)
    car["Min/jogo"] = (car["Minutos"] / car["Jogos"]).round(0)
    car["G+A por 90"] = ((car["Gols"] + car["Assist."]) / car["Minutos"].clip(lower=1) * 90).round(2)
    k = st.columns(4)
    k[0].metric("Jogos na carreira", int(car["Jogos"].sum()))
    k[1].metric("Gols", int(car["Gols"].sum()))
    k[2].metric("Assistências", int(car["Assist."].sum()))
    k[3].metric("Minutos", f"{int(car['Minutos'].sum()):,}".replace(",", "."))
    comparison_table(car.rename(columns={"temporada": "Temporada", "clube": "Clube"}),
                     "Fonte: Transfermarkt (transfermarkt-datasets), jogo a jogo, competições oficiais cobertas.")


@st.cache_data(show_spinner=False, ttl=3600, max_entries=64)
def _form_data(names: tuple, version: str, club: str = "") -> pd.DataFrame:
    if not club or not names:
        return pd.DataFrame()
    from src.analytics import rating_box as RB
    from src.ui.context import get_service

    try:
        teams = None
        if club:
            from src.ui.pages.clubs import same_team_names

            teams = same_team_names(club)
        f = RB.player_form(get_service().db, list(names), 10, team_names=teams)
        return f if not f.empty or not teams else RB.player_form(get_service().db, list(names), 10)
    except Exception:
        return pd.DataFrame()


DIM_SHORT = [("ofensiva", "ATA"), ("criacao", "CRI"), ("progressao", "PRO"), ("defesa", "DEF"), ("eficiencia", "TEC"),
             ("disciplina", "DIS"), ("tatica", "TRB")]
GK_SHORT = [("defesas", "DEF"), ("aereo", "AER"), ("distribuicao", "DIS"), ("seguranca", "SEG"), ("cobertura", "COB")]


def _player_card(nome: str, names: tuple, club: str = "", row: Optional[dict] = None) -> None:
    """
    Cartão no estilo FC/FIFA: qualidade = média da nota 3.0 nos últimos jogos com números por jogador;
    fase = últimos 5; regularidade = quanto a nota oscila. Atributos = média de cada dimensão (0–10 → 0–99).
    Nada é inventado: sem jogos com números por jogador, o cartão não aparece.
    """
    from src.ui.context import get_service

    from src.analytics.rating_v2 import RATING_ENGINE_VERSION
    f = _form_data(names, _pv(club) + ":" + RATING_ENGINE_VERSION, club or "")
    if f is None or f.empty or len(f) < 2:
        return
    score_col = "nota" if "nota" in f and f["nota"].notna().any() else "desempenho"
    scored = pd.to_numeric(f[score_col], errors="coerce").dropna()
    if scored.empty:
        return
    q = float(scored.mean())
    recent_scores = pd.to_numeric(f[score_col], errors="coerce").dropna().head(5)
    fase = float(recent_scores.mean()) if not recent_scores.empty else q
    sd = float(scored.std() or 0)
    reg = "muito regular" if sd < 0.6 else "regular" if sd < 1.0 else "oscila bastante"
    fun = f["funcao"].mode().iloc[0]
    dims = GK_SHORT if fun == "goleiro" else DIM_SHORT
    tier = "#FBBF24" if q >= 7 else "#CBD5E1" if q >= 5.5 else "#B45309"
    big, pot = int(round(9.9 * q)), None
    role_txt = fun
    if row:
        rq = pd.to_numeric(pd.Series([row.get("qualidade")]), errors="coerce").iloc[0]
        rp = pd.to_numeric(pd.Series([row.get("potencial")]), errors="coerce").iloc[0]
        if pd.notna(rq):
            big = int(round(float(rq)))
            tier = "#FBBF24" if big >= 80 else "#CBD5E1" if big >= 68 else "#B45309"
        if pd.notna(rp):
            pot = int(round(float(rp)))
        try:
            from src.scout.engine import ROLE_LABELS

            role_txt = ROLE_LABELS.get(str(row.get("papel") or ""), "") or str(row.get("funcao_legivel") or "") or fun
        except Exception:
            role_txt = fun
    attrs = "".join(
        f'<div style="display:flex;justify-content:space-between;gap:8px"><span style="color:#94A3B8">{lab}</span>'
        f'<b>{int(round(9.9 * float(f[k].dropna().mean())))}</b></div>' for k, lab in dims if k in f and f[k].notna().any())
    trend = "▲" if fase - q >= 0.3 else "▼" if q - fase >= 0.3 else "●"
    tcol = "#22C55E" if trend == "▲" else "#EF4444" if trend == "▼" else "#94A3B8"
    spark_df = f.copy()
    spark_df["score_value"] = pd.to_numeric(spark_df[score_col], errors="coerce")
    spark_df = spark_df.dropna(subset=["score_value"])
    spark = " ".join(f'<span title="{game} ({day})" style="display:inline-block;width:10px;height:{int(6 + 5 * score)}px;'
                     f'background:{"#22C55E" if score >= 7.0 else "#F59E0B" if score >= 5.5 else "#EF4444"};'
                     f'border-radius:3px;margin-right:2px;vertical-align:bottom"></span>'
                     for game, day, score in zip(spark_df.iloc[::-1]["jogo"], spark_df.iloc[::-1]["data"],
                                                 spark_df.iloc[::-1]["score_value"]))
    st.markdown(
        f'<div style="display:flex;gap:18px;flex-wrap:wrap;align-items:stretch;margin:.4rem 0 1rem">'
        f'<div style="width:190px;background:linear-gradient(160deg,{tier}33,#0F1626 55%);border:2px solid {tier};'
        f'border-radius:18px;padding:14px 16px">'
        f'<div style="font-size:2.6rem;font-weight:800;line-height:1;color:{tier}">{big}</div>'
        + (f'<div style="font-size:.85rem;color:#22D3EE;font-weight:700">POTENCIAL {pot}</div>' if pot is not None else "")
        + f'<div style="font-size:.8rem;color:#CBD5E1;text-transform:uppercase;letter-spacing:.08em">{role_txt}</div>'
        f'<div style="font-weight:700;margin:6px 0 8px;color:#F5F7FB">{nome}</div>{attrs}</div>'
        f'<div style="flex:1;min-width:240px;background:#0F1626;border:1px solid #1E2A44;border-radius:18px;padding:14px 16px">'
        f'<div style="color:#94A3B8;font-size:.8rem">NOTA MÉDIA POR JOGO (0–10, {len(f)} jogos)</div>'
        f'<div style="font-size:1.6rem;font-weight:700">{q:.1f}</div>'
        f'<div style="color:#94A3B8;font-size:.8rem;margin-top:6px">FASE (últimos {len(recent_scores)} jogos com nota) '
        f'<span style="color:{tcol}">{trend}</span></div><div style="font-size:1.3rem;font-weight:700">{fase:.1f}</div>'
        f'<div style="color:#94A3B8;font-size:.8rem;margin-top:6px">REGULARIDADE</div><div>{reg} (oscila ±{sd:.1f})</div>'
        f'<div style="margin-top:10px">{spark}</div></div></div>', unsafe_allow_html=True)
    st.caption("Número grande, potencial e posição = os mesmos do Scout (overall 0–100). Nota média, fase e regularidade = "
               "nota 3.0 de cada jogo (0–10, estatísticas individuais contra a mesma função); os atributos mostram as "
               "dimensões observadas. Sem tracking, o trabalho sem bola não observado não é inventado.")


@st.cache_data(show_spinner=False, ttl=6 * 3600, max_entries=200)
def _youth_data(names: tuple, version: str, expected_age=None):
    from src.scout.engine import youth_profile
    from src.ui.context import get_service

    d = youth_profile(get_service().db, list(names), expected_age=expected_age)
    if d and isinstance(d.get("por_competicao"), pd.DataFrame):
        d["por_competicao"] = d["por_competicao"].to_dict("records")
    return d


def _youth_panel(names: tuple, version: str, expected_age=None) -> None:
    """Rodada 27: os números da seleção de base ficam no perfil do atleta (separados dos números de clube)."""
    d = _youth_data(names, version, expected_age)
    if not d or not d.get("jogos"):
        return
    from src.ui import fm

    fm.panel(f"🏅 Seleção de base — {d['jogos']} jogos · {d['minutos']} min"
             + (f" · nota média {d['nota']:.2f}" if d.get("nota") else ""), fm.BLUE)
    comp = pd.DataFrame(d.get("por_competicao") or [])
    if not comp.empty:
        comp = comp.rename(columns={"competition_name": "Competição", "team_name": "Seleção/time", "jogos": "Jogos",
                                    "minutos": "Minutos", "titular": "Titular", "nota": "Nota média", "ultimo": "Último jogo"})
        comparison_table(comp)
    if d.get("numeros"):
        comparison_table(pd.DataFrame(d["numeros"]))
    st.caption("Números dos jogos de base baixados da FotMob. Eles entram no POTENCIAL (e, para quem ainda não tem minutos "
               "de profissional, numa qualidade ESTIMADA), mas não se misturam aos números de clube.")
