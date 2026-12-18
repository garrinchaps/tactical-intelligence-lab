"""
Contexto da partida carregada, cálculos pesados com cache e registro de proveniência.

`ctx.prov(chave, rótulo, valor, método)` cria o ProvenanceRecord de qualquer métrica exibida:
* valor lido direto da fonte (placar, estatística de boxscore) → tier da fonte (OFFICIAL/DERIVED);
* valor calculado pelo laboratório a partir de eventos reais      → DERIVED;
* partida simulada                                               → SIMULATED + gerador + IC 95%.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from src.canonical.provenance import ProvenanceRecord, ProvenanceRegistry
from src.data_hub.registry import provenance_base
from src.data_hub.service import MatchBundle, MatchDataService
from src.metrics.tactical_metrics import TacticalMetricsEngine
from src.metrics.xt_model import ExpectedThreatModel
from src.preprocessing.event_cleaner import EventPreprocessor


@st.cache_resource(show_spinner=False)
def get_service() -> MatchDataService:
    from scripts.fetch_db import ensure_database

    try:
        ensure_database()
    except RuntimeError as exc:
        # rodada 28q: sem banco (ou banco danificado) o app mostrava um rastro técnico em toda tela. Agora explica o
        # que fazer, sem mostrar caminho de código. Nada é apagado nem baixado por conta própria.
        st.error("🗄️ A base de dados não está pronta.\n\n" + str(exc) +
                 "\n\nNo PC: rode `python -m src.data_hub.sync --tudo` (com o app fechado) ou restaure um backup "
                 "de `backups\\`. Depois abra o app de novo.")
        st.stop()
    return MatchDataService()

def heavy_cache(**normal):
    """Rodada 19: no modo congelado (apresentação) o cache vai para o DISCO e não expira — o que foi aberto no ensaio
    abre na hora no dia, mesmo depois de fechar e abrir o app. Fora dele, o comportamento de sempre (`normal`)."""
    from src.data_hub.activity import frozen

    if frozen():
        return st.cache_data(show_spinner=False, max_entries=max(64, int(normal.get("max_entries") or 0)), persist="disk")
    return st.cache_data(**normal)


@heavy_cache(show_spinner=False, max_entries=12, ttl=1800)
def _bundle_parts(match_id: int) -> Dict[str, Any]:
    """
    O cache guarda só tipos simples (dict, listas, DataFrames). Guardar o próprio MatchBundle quebrava com
    "UnserializableReturnValueError" quando o código era atualizado com o app aberto: o Streamlit recarrega o
    módulo, a classe vira "outra" e o pickle recusa o objeto antigo.
    """
    b = get_service().load(int(match_id))
    return {"match_id": int(b.match_id), "meta": dict(b.meta or {}), "level": str(b.level), "source": str(b.source),
            "events": b.events, "boxscore": dict(b.boxscore or {}), "notes": list(b.notes or [])}


def load_bundle(match_id: int) -> MatchBundle:
    return MatchBundle(**_bundle_parts(int(match_id)))


@heavy_cache(show_spinner=False, max_entries=12)
def processed_events(match_id: int, _raw: pd.DataFrame):
    df = ExpectedThreatModel.enrich_events_with_xt(EventPreprocessor.process_match_events(_raw))
    return df, EventPreprocessor.build_possession_chains(df)


@st.cache_data(show_spinner=False, max_entries=16)
def _catalog_cached(version: str, where: str, params: tuple) -> pd.DataFrame:
    db = get_service().db
    try:                                                  # rodada 27r: filtro simples → catálogo em memória
        return db.catalog_filtered(where, params)
    except Exception:                                     # noqa: BLE001
        return db.catalog(where, params)


ANALYZABLE_SQL = "data_level IN ('EVENTS', 'BOXSCORE', 'SIMULATED', 'UPLOAD')"
REAL_SQL = "data_level NOT IN ('SIMULATED', 'UPLOAD')"


def only_real() -> bool:
    """Sempre só partidas reais (rodada 13: o interruptor saiu da barra do topo)."""
    return True


LEVEL_CHOICES = {"🟢 Lances": "EVENTS", "📊 Estatísticas": "BOXSCORE", "📄 Só placar": "RESULT"}
DEFAULT_LEVELS = ("EVENTS", "BOXSCORE", "RESULT")      # rodada 22: visão conjunta (todos os jogos) é o padrão


def chosen_levels() -> Tuple[str, ...]:
    """Níveis de dado escolhidos no topo (padrão: lances + estatísticas, ou seja, tudo que serve para analisar)."""
    try:
        lv = tuple(st.session_state.get("_levels") or DEFAULT_LEVELS)
    except Exception:
        lv = DEFAULT_LEVELS
    return tuple(l for l in ("EVENTS", "BOXSCORE", "RESULT") if l in lv) or DEFAULT_LEVELS


def analyzable_only() -> bool:
    """Padrão: só jogos com eventos ou estatísticas. 'Mostrar jogos só com placar' fica em Bastidores › Dados."""
    try:
        if st.session_state.get("_show_score_only", False):
            return False
        return "RESULT" not in chosen_levels()
    except Exception:
        return True


def session_finder():
    """Rodada 27p: cópia do buscador para ESTA sessão — o serviço (st.cache_resource) é o mesmo para todos os usuários,
    e os filtros de nível/"só reais" gravados nele vazavam de uma pessoa para outra em acessos simultâneos."""
    import copy

    svc = get_service()
    f = st.session_state.get("_til_finder")
    if f is None or getattr(f, "_til_base", None) is not svc.finder:
        f = copy.copy(svc.finder)
        f._til_base = svc.finder
        st.session_state["_til_finder"] = f
    return f


def cached_catalog(where: str = "", params: tuple = (), include_score_only: Optional[bool] = None) -> pd.DataFrame:
    """Catálogo com cache (só é relido quando o banco muda). Por padrão, sem jogos só com placar."""
    real = only_real()
    svc = get_service()
    fnd = session_finder()                              # rodada 27p: filtros POR SESSÃO (o serviço é compartilhado)
    fnd.only_real = real
    if include_score_only is None:                      # o que o usuário escolheu no topo
        lv = chosen_levels()
        fnd.levels = lv
        fnd.only_analyzable = "RESULT" not in lv
        cond = "data_level IN (" + ",".join(f"'{l}'" for l in lv) + ",'SIMULATED','UPLOAD')"
    else:                                               # tela que precisa de tudo (campanha, retrospecto) ou só analisáveis
        cond = None if include_score_only else ANALYZABLE_SQL
    version = svc.db.stable_version()
    # rodada 22: catálogo único em memória (sem reler o banco nem copiar 100 MB a cada uso); filtros em pandas
    levels = None
    if include_score_only is None:
        levels = tuple(lv) + ("SIMULATED", "UPLOAD")
    elif not include_score_only:
        levels = ("EVENTS", "BOXSCORE", "SIMULATED", "UPLOAD")
    clauses = _parse_where(where, tuple(params))
    if clauses is not None:
        key = ("cc", levels, real, tuple(clauses))

        def build(df: pd.DataFrame) -> pd.DataFrame:
            mask = pd.Series(True, index=df.index)
            if levels is not None:
                mask &= df["data_level"].isin(levels)
            if real:
                mask &= ~df["data_level"].isin(("SIMULATED", "UPLOAD"))
            for col, op, vals in clauses:
                if col not in df:
                    continue
                if op == "in":
                    mask &= df[col].isin(vals)
                else:
                    mask &= ~df[col].isin(vals)
            return df[mask]
        try:
            return svc.db.catalog_view(version, key, build)
        except Exception:
            pass
    for c, on in ((cond, bool(cond)), (REAL_SQL, real)):
        if on:
            where = f"({where}) AND {c}" if where else c
    return _catalog_cached(version, where, tuple(params))


_CLAUSE_EQ = __import__("re").compile(r"^\s*(\w+)\s*=\s*(?:'([^']*)'|(\?))\s*$")
_CLAUSE_IN = __import__("re").compile(r"^\s*(\w+)\s+(NOT\s+IN|IN)\s*\(([^)]*)\)\s*$", __import__("re").I)


def _parse_where(where: str, params: tuple):
    """Filtros simples do catálogo (col = 'x', col = ?, col IN ('a','b'), col NOT IN (...)) → lista para pandas.
    Qualquer outra coisa devolve None e a consulta vai ao SQLite como antes."""
    if not where:
        return []
    out, pi = [], 0
    for part in where.split(" AND "):
        m = _CLAUSE_EQ.match(part)
        if m:
            if m.group(3):
                if pi >= len(params):
                    return None
                out.append((m.group(1), "in", (params[pi],)))
                pi += 1
            else:
                out.append((m.group(1), "in", (m.group(2),)))
            continue
        m = _CLAUSE_IN.match(part)
        if m:
            vals = tuple(v.strip().strip("'") for v in m.group(3).split(",") if v.strip())
            if any("?" in v for v in vals):
                return None
            out.append((m.group(1), "notin" if m.group(2).upper().startswith("NOT") else "in", vals))
            continue
        return None
    return out if pi == len(params) else None


def filter_by_team(cat: pd.DataFrame, team: str, threshold: float = 0.86) -> pd.DataFrame:
    """Partidas do catálogo em que `team` jogou (busca aproximada de nome, calculada uma vez por nome distinto)."""
    from src.data_hub.search import fast_scores

    if cat is None or cat.empty or not str(team).strip():
        return cat.iloc[0:0] if cat is not None else pd.DataFrame()
    names = pd.unique(pd.concat([cat["home_team_name"], cat["away_team_name"]]).dropna())
    ok = {n for n, v in fast_scores(team, names).items() if v >= threshold}
    return cat[cat["home_team_name"].isin(ok) | cat["away_team_name"].isin(ok)]


@st.cache_data(show_spinner=False, max_entries=32)
def match_player_stats(match_id: int, team: Optional[str], _df: pd.DataFrame) -> pd.DataFrame:
    from src.metrics.match_facts import player_match_stats

    return player_match_stats(_df, team)


@st.cache_data(show_spinner=False, max_entries=32)
def match_ratings(match_id: int, team: Optional[str], _df: pd.DataFrame) -> pd.DataFrame:
    from src.metrics.player_rating import match_ratings as _mr

    return _mr(_df, team)


@st.cache_data(show_spinner=False, max_entries=16)
def match_ratings_v2(match_id: int, _df: pd.DataFrame, rating_version: str = "3.0.1") -> pd.DataFrame:
    from src.analytics.rating_v2 import match_ratings_v2 as _mr

    return _mr(_df)


@st.cache_data(show_spinner=False, max_entries=32)
def match_team_stats(match_id: int, team: str, _df: pd.DataFrame) -> Dict[str, Any]:
    from src.metrics.match_facts import team_match_stats

    return team_match_stats(_df, team)


@st.cache_data(show_spinner=False, max_entries=32)
def match_goals(match_id: int, _df: pd.DataFrame) -> List[Dict[str, Any]]:
    from src.metrics.match_facts import goals

    return goals(_df)


@st.cache_data(show_spinner=False, max_entries=24)
def team_summary(match_id: int, team: str, _df: pd.DataFrame, _chains: pd.DataFrame) -> Dict[str, Any]:
    return TacticalMetricsEngine.generate_full_match_tactical_summary(_df, _chains, team)


@st.cache_data(show_spinner=False, max_entries=8)
def simulation_uncertainty(match_id: int, home: str, away: str, B: int = 100) -> Dict[str, Any]:
    from src.connectors.empirical_fallback import SimulationUncertainty

    return SimulationUncertainty.compute(match_id, home, away, B=B)


SIM_KEYS = {"ppda": "ppda", "field_tilt_pct": "field_tilt_pct", "total_xg": "total_xg",
            "total_shots": "total_shots", "overall_pass_completion_pct": "overall_pass_completion_pct"}


@dataclass
class MatchContext:
    bundle: MatchBundle
    target_team: str
    opponent: str
    df: Optional[pd.DataFrame] = None
    chains: Optional[pd.DataFrame] = None
    summary: Dict[str, Any] = field(default_factory=dict)
    opp_summary: Dict[str, Any] = field(default_factory=dict)
    registry: ProvenanceRegistry = field(default_factory=ProvenanceRegistry)
    sim_ci: Optional[Dict[str, Any]] = None

    # ---------------------------------------------------------------- atalhos
    @property
    def match_id(self) -> int:
        return self.bundle.match_id

    @property
    def has_events(self) -> bool:
        return self.df is not None and not self.df.empty

    @property
    def is_sim(self) -> bool:
        return self.bundle.is_simulated

    @property
    def base(self) -> Dict[str, str]:
        return provenance_base(self.bundle.source)

    @property
    def raw_tier(self) -> str:
        return "SIMULATED" if self.is_sim else self.base["raw_tier"]

    @property
    def players(self) -> List[str]:
        if self.has_events:
            return sorted(self.df["player_name"].dropna().astype(str).unique().tolist())
        lu = self.bundle.boxscore.get("lineups") if self.bundle.boxscore else None
        return sorted(lu["player_name"].tolist()) if lu is not None and not lu.empty else []

    def goals(self, team: str) -> int:
        if not self.has_events:
            return 0
        d = self.df
        shots = ((d["team_name"] == team) & (d["type_name"] == "Shot") &
                 (d.get("shot_outcome_name", pd.Series("")) == "Goal") & (d["period"] <= 4)).sum()
        own = ((d["team_name"] != team) & (d["type_name"] == "Own Goal Against") & (d["period"] <= 4)).sum()
        return int(shots + own)

    # ------------------------------------------------------------ proveniência
    def prov(self, key: str, label: str, value: Any, method: str, raw: bool = False,
             team: Optional[str] = None, sim_key: Optional[str] = None, inputs: Optional[List[str]] = None,
             tier: Optional[str] = None) -> ProvenanceRecord:
        """
        raw=True  → valor lido direto da fonte (tier da fonte);
        raw=False → calculado pelo laboratório (DERIVED).
        Em partida simulada o tier é SIMULATED e, se `sim_key` for dado, o IC 95% vem da re-simulação.
        """
        b = self.base
        if self.is_sim:
            t, gen, lo, hi = "SIMULATED", b["connector"], None, None
            if sim_key and self.sim_ci and team in self.sim_ci.get("teams", {}):
                ci = self.sim_ci["teams"][team].get(sim_key)
                if ci:
                    lo, hi = ci["ci_low"], ci["ci_high"]
                    gen = self.sim_ci.get("generator", gen)
            rec = ProvenanceRecord(key=key, label=label, value=value, source=b["source"], connector=b["connector"],
                                   license=b["license"], confidence_tier=t, method=method, match_id=str(self.match_id),
                                   generator=gen, ci_low=lo, ci_high=hi, inputs=inputs or [])
        else:
            t = tier or (b["raw_tier"] if raw else "DERIVED")
            src = b["source"] if raw else f"{b['source']} → cálculo do laboratório"
            rec = ProvenanceRecord(key=key, label=label, value=value, source=src, connector=b["connector"],
                                   license=b["license"], confidence_tier=t, method=method, match_id=str(self.match_id),
                                   inputs=inputs or [])
        return self.registry.register(rec)


def teams_of(bundle: MatchBundle, df: Optional[pd.DataFrame]) -> List[str]:
    if df is not None and not df.empty:
        return df["team_name"].dropna().unique().tolist()
    m = bundle.meta or {}
    return [t for t in (m.get("home_team_name"), m.get("away_team_name")) if t]


def build_context(bundle: MatchBundle, target_team: Optional[str] = None,
                  upload_df: Optional[pd.DataFrame] = None, with_sim_ci: bool = True) -> MatchContext:
    df = chains = None
    raw = upload_df if upload_df is not None else bundle.events
    if raw is not None and not raw.empty:
        df, chains = processed_events(bundle.match_id, raw)
    teams = teams_of(bundle, df)
    team = target_team if target_team in teams else (teams[0] if teams else "Equipe")
    opp = next((t for t in teams if t != team), "Adversário")
    ctx = MatchContext(bundle=bundle, target_team=team, opponent=opp, df=df, chains=chains)
    if ctx.has_events:
        ctx.summary = team_summary(bundle.match_id, team, df, chains)
        ctx.opp_summary = team_summary(bundle.match_id, opp, df, chains)
    if ctx.is_sim and with_sim_ci and len(teams) == 2:
        try:
            m = bundle.meta or {}
            home = m.get("home_team_name") or teams[0]
            away = m.get("away_team_name") or teams[1]
            if bundle.match_id < 900_000:  # catálogo do gerador por perfis
                ctx.sim_ci = simulation_uncertainty(bundle.match_id, home, away)
        except Exception:
            ctx.sim_ci = None
    return ctx
