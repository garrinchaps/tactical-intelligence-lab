"""
Fotografia do universo do Scout (rodada 7 — velocidade).

O universo (mercado do Transfermarkt + 5 anos de números por jogador + valores + notas externas + dados dos clubes)
é caro de montar: lê centenas de milhares de linhas e JSON. Antes, a aba Scout montava tudo de novo sempre que
qualquer jogo novo era gravado (a cada ~0,7 s com a FotMob ligada) — e não abria.

Agora o universo é montado UMA vez e guardado em `data/processed/scout_universe.pkl`; a aba só lê o arquivo
(instantâneo). O processo de fundo refaz a fotografia a cada SCOUT_SNAPSHOT_HOURS (padrão 6 h). A metodologia é a
mesma da página (mesmas funções do motor) — só muda QUANDO o cálculo roda.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

LOG = logging.getLogger(__name__)
SNAP_PATH = Path("data/processed/scout_universe_v34.pkl")   # v34 (r34): pesos da nota fixos e versionados, porte do clube, motivo de quem fica sem nota
V33 = Path("data/processed/scout_universe_v33.pkl")
V32 = Path("data/processed/scout_universe_v32.pkl")
V31 = Path("data/processed/scout_universe_v31.pkl")
V30 = Path("data/processed/scout_universe_v30.pkl")
V29 = Path("data/processed/scout_universe_v29.pkl")
V28 = Path("data/processed/scout_universe_v28.pkl")
V27 = Path("data/processed/scout_universe_v27.pkl")
V26 = Path("data/processed/scout_universe_v26.pkl")
V25 = Path("data/processed/scout_universe_v25.pkl")
V24 = Path("data/processed/scout_universe_v24.pkl")
V23 = Path("data/processed/scout_universe_v23.pkl")
V22 = Path("data/processed/scout_universe_v22.pkl")
META_PATH = Path("data/processed/scout_universe_v9.json")
OLD_SNAPS = [V33, V32, V31, V30, V29, V28, V27, V26, V25, V24, V23, V22, Path("data/processed/scout_universe_v21.pkl"), Path("data/processed/scout_universe_v20.pkl"), Path("data/processed/scout_universe_v19.pkl"), Path("data/processed/scout_universe_v18.pkl"), Path("data/processed/scout_universe_v17.pkl"), Path("data/processed/scout_universe_v16.pkl"), Path("data/processed/scout_universe_v15.pkl"), Path("data/processed/scout_universe_v14.pkl"), Path("data/processed/scout_universe_v13.pkl"), Path("data/processed/scout_universe_v12.pkl"), Path("data/processed/scout_universe_v11.pkl"), Path("data/processed/scout_universe_v10.pkl"), Path("data/processed/scout_universe_v9.pkl"), Path("data/processed/scout_universe_v8.pkl"), Path("data/processed/scout_universe_v7.pkl"), Path("data/processed/scout_universe_v6.pkl"), Path("data/processed/scout_universe_v5.pkl"), Path("data/processed/scout_universe_v4.pkl"), Path("data/processed/scout_universe_v3.pkl"), Path("data/processed/scout_universe_v2.pkl"),
             Path("data/processed/scout_universe.pkl")]


def max_age_hours() -> float:
    try:
        return max(float(os.getenv("SCOUT_SNAPSHOT_HOURS", "6")), 0.5)
    except ValueError:
        return 6.0


def build_universe(db) -> Dict[str, Any]:
    """Mesmo cálculo que a página fazia (`_market_data`), sem Streamlit."""
    from src.scout import engine as E
    from src.squad import data as D

    players, clubs = D.table("tm_jogadores"), D.table("tm_clubes")
    last = (pd.to_numeric(players["ultima_temporada"], errors="coerce")
            if "ultima_temporada" in players else pd.Series(dtype=float))
    history_players = players
    if not players.empty and last.notna().any():
        history_players = players.loc[last >= last.max() - 2].copy()
        players = players[(last >= last.max() - 2) |
                          players.get("clube_id", pd.Series("", index=players.index)).astype(str).str.strip().ne("")]
    history = E.load_player_history(db, days=1825, player_names=history_players.get("nome", pd.Series(dtype=str)))
    valuations = D.table("tm_valores", ["transfermarkt_id", "data", "valor_mercado_eur"])
    universe = E.build_market_universe(players, history, valuations)
    if not clubs.empty:
        clubs = with_played_names(clubs, universe)
        universe = attach_club_metadata(universe, clubs)
    universe = E.fill_homonyms_from_club(db, universe)   # rodada 20: homônimos pelos jogos do próprio clube
    # rodada 10: a qualidade usa o nível do clube (valor do elenco), então vem DEPOIS de juntar os clubes
    universe = E.add_quality_scores(universe)
    universe = E.merge_external_ratings(universe, D.external_ratings())
    universe = E.merge_rankings(universe, _evaluations())
    universe = E.fix_club_leagues(E.canonical_clubs(universe))   # r27k: liga nacional, nunca copa: um nome por clube ("Cruzeiro" × "Cruzeiro EC")
    caps = E.youth_caps(db)
    universe = E.merge_youth(universe, caps)  # rodada 20: seleções de base → potencial e característica
    failed: List[str] = []
    try:                                       # rodada 27e: convocações para a seleção PRINCIPAL → potencial
        universe = E.merge_senior(universe, E.senior_caps(db))
    except Exception as exc:                             # noqa: BLE001 — segue sem a etapa, mas a falha fica registrada
        failed.append(f"merge_senior: {type(exc).__name__}")
    try:                                       # rodada 22: quem só tem jogos de base entra com qualidade ESTIMADA
        extra = E.youth_only_players(universe, caps)
        if not extra.empty:
            universe = pd.concat([universe, extra], ignore_index=True, sort=False)
    except Exception as exc:                             # noqa: BLE001 — segue sem a etapa, mas a falha fica registrada
        failed.append(f"youth_only_players: {type(exc).__name__}")
    try:                                                 # rodada 20: o mercado é masculino (jogadoras de mesmo clube fora)
        from src.data_hub.gender import drop_women_players

        universe = drop_women_players(universe, db)
    except Exception as exc:                             # noqa: BLE001 — segue sem a etapa, mas a falha fica registrada
        failed.append(f"drop_women_players: {type(exc).__name__}")
    from src.scout.overall import finalize_overall
    from src.scout.traits import add_traits

    universe, joined = join_identities(universe, clubs)
    joined["falhas"] = failed + joined["falhas"]
    universe = add_traits(finalize_overall(universe))   # rodada 20: overall 0–100 calibrado com craques de referência
    universe = E.own_contract(universe, E.active_loans(db))   # rodada 34: a data do contrato é do clube do cadastro
    universe = E.with_club_size(universe)               # porte do clube para as regras de patamar (depois da nota: não a altera)
    universe = with_attributes(universe)                # rodada 23: atributos 1–20 estilo FM (medidos)
    stamp = pd.to_datetime(players.get("ingestao_utc"), errors="coerce").max() if "ingestao_utc" in players else None
    out = {"universe": universe, "clubs": clubs, "status": "carregado", "identidade": IDENTITY_VERSION, "montagem": joined,
           "atualizacao": str(stamp) if stamp is not None and pd.notna(stamp) else "sem carimbo"}
    try:                                                 # r28i: cobertura por competição (denominador da base)
        from src.scout import completeness as C

        out["cobertura"] = C.measure(db, universe)["linhas"]
    except Exception:
        pass
    return out


def join_identities(universe: pd.DataFrame, clubs: Optional[pd.DataFrame]) -> tuple:
    """As etapas que juntam (apelidos, duas fontes, mesmo id, lacunas do cadastro) e separam (ficha × jogos, cadastro velho) atletas. Rodada 34: cada uma
    isolada; a que falha não desfaz as outras e fica no relatório `{falhas, etapas: {nome: [antes, depois]}, separados, ligados}`."""
    from src.scout import engine as E

    report: Dict[str, Any] = {"falhas": [], "etapas": {}, "separados": 0, "ligados": 0}
    for name in ("merge_club_aliases", "merge_cross_source_duplicates", "merge_verified_player_duplicates", "merge_identity_gaps", "identity_sanity",
                 "drop_stale_cadastro"):
        if name == "identity_sanity" and {"transfermarkt_id", "minutos_12m"} <= set(universe.columns):
            linked = universe["transfermarkt_id"].map(E._safe_str).ne("") & (pd.to_numeric(universe["minutos_12m"], errors="coerce") > 0)
            report["ligados"] = int(linked.sum())
        try:
            out = getattr(E, name)(*((universe, clubs) if name == "identity_sanity" else (universe,)))
        except Exception as exc:                          # noqa: BLE001
            report["falhas"].append(f"{name}: {type(exc).__name__}")
            LOG.warning("montagem do Scout: %s falhou (%s)", name, type(exc).__name__)
            continue
        report["etapas"][name] = [len(universe), len(out)]
        universe = out
    report["separados"] = max(0, -int(np.subtract(*report["etapas"].get("identity_sanity", [0, 0]))))
    return universe, report


def _evaluations():
    """Avaliações da tela Rankings (data/processed/evaluations.parquet); vazio se ainda não calculadas."""
    try:
        from src.scout import evaluation as EV

        res = EV.load()
        return res["jogadores"] if res else None
    except Exception:
        return None


def slim(u: pd.DataFrame) -> pd.DataFrame:
    """Rodada 26: fotografia mais leve (abre e cabe na memória muito mais rápido) sem tirar nada que alguma tela usa:
    os últimos jogos perdem o stats_json de cada partida (não é exibido em lugar nenhum), colunas internas de cálculo
    que nenhuma tela lê saem (tipos dos números não mudam: nada quebra)."""
    if u is None or u.empty:
        return u
    u = u.copy()
    if "ultimos_jogos" in u:
        def _strip(v):
            if not isinstance(v, str) or "stats_json" not in v:
                return v
            try:
                games = json.loads(v)
                for g in games if isinstance(games, list) else []:
                    if isinstance(g, dict):
                        g.pop("stats_json", None)
                return json.dumps(games, ensure_ascii=False, default=str)
            except Exception:
                return v
        u["ultimos_jogos"] = u["ultimos_jogos"].map(_strip)
    drop = [c for c in u.columns if c.startswith("__history_") or c in ("_raw_stats", "stats_json")]
    u = u.drop(columns=drop, errors="ignore")
    return u


REJECT_COOLDOWN_H = 6.0


def validate_candidate(data: Dict[str, Any], prev: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """SCOUT-SNAPSHOT-COMPLETENESS-001: a fotografia nova só é PROMOVIDA se passar nesta conferência.

    Devolve o motivo da recusa (texto) ou None. Candidata vazia, sem as colunas básicas ou com menos da metade dos
    jogadores da fotografia completa anterior (sinal de leitura interrompida/banco ocupado) não substitui a que está
    em uso."""
    u = data.get("universe") if isinstance(data, dict) else None
    if not isinstance(u, pd.DataFrame) or u.empty:
        return "universo vazio"
    if "nome" not in u.columns:
        return "falta a coluna nome"
    prev = prev or {}
    try:
        pn = int(prev.get("jogadores") or 0)
    except (TypeError, ValueError):
        pn = 0
    if pn >= 1000 and not prev.get("parcial") and len(u) < .5 * pn:
        return f"só {len(u):,} jogadores contra {pn:,} da fotografia anterior".replace(",", ".")
    if len(u) >= 1000 and ("qualidade" not in u.columns
                           or pd.to_numeric(u["qualidade"], errors="coerce").notna().mean() < .05):
        return "menos de 5% dos jogadores com nota"
    split, linked = (int((data.get("montagem") or {}).get(k) or 0) for k in ("separados", "ligados"))
    if pn and split > max(50, .01 * linked):              # rodada 34: 5 de 20 mil com a regra certa; 678 com uma transferência lida como homônimo
        return f"a conferência da ficha leu {split} de {linked} atletas como outra pessoa: sinal de regra de identidade quebrada"
    return None


def _write_meta(meta_doc: Dict[str, Any]) -> None:
    META_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = META_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta_doc, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, META_PATH)


def save(data: Dict[str, Any]) -> Dict[str, Any]:
    """Candidata → conferência → promoção (troca atômica do arquivo). Recusada: a fotografia em uso continua e o
    motivo fica em meta["ultima_rejeicao"]."""
    SNAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data.get("universe"), pd.DataFrame):
        data = {**data, "universe": slim(data["universe"])}
    prev = meta() if SNAP_PATH.exists() else None
    reason = validate_candidate(data, prev)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if reason:
        doc = dict(prev or {})
        doc["ultima_rejeicao"] = {"em": now, "motivo": reason,
                                  "jogadores": int(len(data.get("universe", [])))}
        _write_meta(doc)
        return doc
    tmp = SNAP_PATH.with_suffix(".tmp")
    pd.to_pickle(data, tmp)
    os.replace(tmp, SNAP_PATH)
    meta_doc = {"built_at": now,
                "jogadores": int(len(data.get("universe", []))),
                "clubes": int(len(data.get("clubs", []))),
                "parcial": bool(data.get("parcial", False))}
    if isinstance(data.get("cobertura"), list):
        meta_doc["cobertura"] = data["cobertura"]
    if isinstance(data.get("montagem"), dict):
        meta_doc["montagem"] = data["montagem"]
    _write_meta(meta_doc)
    return meta_doc


def rejected_recently() -> bool:
    r = (meta() or {}).get("ultima_rejeicao") or {}
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(r["em"])).total_seconds() < REJECT_COOLDOWN_H * 3600
    except Exception:
        return False


def should_rebuild() -> bool:
    """Fotografia ausente, vencida ou parcial — e sem recusa nas últimas horas (evita refazer em laço)."""
    a = age_hours()
    stale = a is None or a >= max_age_hours() or bool((meta() or {}).get("parcial"))
    return stale and not rejected_recently()


def meta() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(META_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def age_hours() -> Optional[float]:
    m = meta()
    if not m or not SNAP_PATH.exists():
        return None
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(m["built_at"])).total_seconds() / 3600
    except Exception:
        return None


def newest_old() -> Optional[Path]:
    """A fotografia anterior mais nova que existe no disco (ou None)."""
    for old in OLD_SNAPS:
        if old.exists():
            return old
    return None


IDENTITY_VERSION = "r27r"          # muda quando as regras de "mesmo atleta" mudam


def _today_cores(u: pd.DataFrame) -> pd.DataFrame:
    """Rodada 34: o nome normalizado guardado na fotografia, com a regra de HOJE para quem tem "ı", "ł", "ø"… (antes viravam espaço)."""
    from src.data_lake.ids import letters, player_core

    if "_core" in u and "nome" in u:
        names = u["nome"].fillna("").astype(str)
        changed = names.map(letters).ne(names)
        u.loc[changed, "_core"] = names[changed].map(player_core)
    return u


def load() -> Optional[Dict[str, Any]]:
    """A fotografia do Scout, nova ou anterior, sempre com o porte do clube (as regras de patamar dependem dele)."""
    return with_size(_load())


def with_size(data: Any) -> Any:
    """Fotografia lida do disco → a mesma, com `clube_valor_soma_eur` no universo."""
    u = data.get("universe") if isinstance(data, dict) else None
    if isinstance(u, pd.DataFrame) and "clube_valor_soma_eur" not in u:
        from src.scout.engine import with_club_size

        data["universe"] = with_club_size(u)
    return data


def _load() -> Optional[Dict[str, Any]]:
    if not SNAP_PATH.exists():
        # A mudança do motor exige recalcular as notas da fotografia anterior. A migração é feita uma única vez,
        # salva em SNAP_PATH e evita que a interface continue servindo OVR antigo indefinidamente.
        # rodada 27m: dentro da TELA não recalcula o mercado inteiro (minutos no clique); usa a anterior como está e o
        # processo de fundo / script fazem a migração completa
        upgraded = None if _in_ui() else _upgrade_old()
        if upgraded is not None:
            return upgraded
        # Se a migração falhar, preserva a disponibilidade da tela com o instantâneo anterior, marcado como parcial.
        old = newest_old()
        if old is None:
            return None
        try:
            data = pd.read_pickle(old)
        except Exception:
            return None
        if isinstance(data, dict):
            data["parcial"] = True
            data["fotografia_antiga"] = old.name
            try:
                u = data.get("universe")
                if isinstance(u, pd.DataFrame):
                    from src.scout.engine import canonical_clubs, merge_club_aliases, merge_verified_player_duplicates, own_contract

                    u = merge_club_aliases(canonical_clubs(_today_cores(u)))
                    data["universe"] = own_contract(merge_verified_player_duplicates(u))   # a junção entre fontes fica para a nova
            except Exception:
                pass
        return data
    try:
        data = pd.read_pickle(SNAP_PATH)
    except Exception:
        return None
    try:                                   # rodada 26: fotografia antiga (com stats_json dos jogos) → enxuga UMA vez
        u = data.get("universe") if isinstance(data, dict) else None
        if isinstance(u, pd.DataFrame) and "ultimos_jogos" in u and \
                u["ultimos_jogos"].head(200).astype(str).str.contains("stats_json", regex=False).any():
            data["universe"] = slim(u)
            tmp = SNAP_PATH.with_suffix(".tmp")
            pd.to_pickle(data, tmp)
            os.replace(tmp, SNAP_PATH)
    except Exception:
        pass
    try:                                   # normaliza aliases e IDs — UMA vez; a fotografia unificada volta ao disco
        u = data.get("universe") if isinstance(data, dict) else None
        if isinstance(u, pd.DataFrame) and data.get("identidade") != IDENTITY_VERSION:
            from src.scout.engine import canonical_clubs, fix_club_leagues, merge_club_aliases, merge_verified_player_duplicates

            u = merge_club_aliases(fix_club_leagues(canonical_clubs(_today_cores(u))))   # r27k: grafias e liga do clube ANTES
            from src.scout.engine import merge_cross_source_duplicates

            from src.scout.engine import merge_identity_gaps

            from src.scout.engine import identity_sanity

            from src.scout.engine import drop_stale_cadastro

            data["universe"] = drop_stale_cadastro(identity_sanity(
                merge_identity_gaps(merge_verified_player_duplicates(merge_cross_source_duplicates(u))), data.get("clubs")))
            data["identidade"] = IDENTITY_VERSION
            try:                           # rodada 27j: grava a fotografia já unificada (próximas aberturas: 0 s)
                tmp = SNAP_PATH.with_suffix(".tmp")
                pd.to_pickle(data, tmp)
                os.replace(tmp, SNAP_PATH)
            except Exception:
                pass
    except Exception:
        pass
    try:                                   # rodada 27: um nome por liga também na fotografia já pronta (só em memória)
        u = data.get("universe") if isinstance(data, dict) else None
        if isinstance(u, pd.DataFrame):
            from src.scout.evaluation import canonical_league

            _today_cores(u)
            for col in ("clube_liga", "liga", "liga_clube"):
                if col in u:
                    m = {x: canonical_league(x) for x in u[col].dropna().unique()}
                    u[col] = u[col].map(lambda x, m=m: m.get(x, x))
            from src.scout.engine import own_contract

            data["universe"] = own_contract(u)         # rodada 34: fotografia feita antes da regra (sem a lista de empréstimos)
    except Exception:
        pass
    return data


POTENTIAL_COLUMNS = (
    "potencial", "potencial_teto", "potencial_crescimento", "potencial_revenda",
    "projecao_valorizacao_24m_pct", "potencial_natureza", "potencial_piso_base",
    "potencial_porque", "potencial_confianca_pct", "precocidade",
)


def _preserve_existing_potential(source: pd.DataFrame, recalculated: pd.DataFrame) -> pd.DataFrame:
    """Preserva as projeções que já estavam na fotografia ao recalcular somente o OVR."""
    if source is None or recalculated is None or recalculated.empty:
        return recalculated
    out = recalculated.copy()
    for column in POTENTIAL_COLUMNS:
        if column not in source:
            continue
        previous = source[column].reindex(out.index)
        if column in out:
            out[column] = previous.combine_first(out[column])
        else:
            out[column] = previous
    return out


def _in_ui() -> bool:
    if os.getenv("TIL_IN_WORKER") == "1":
        return False
    try:
        from streamlit import runtime

        return bool(runtime.exists())
    except Exception:
        return False


def _upgrade_old() -> Optional[Dict[str, Any]]:
    """
    Rodada 11: a fotografia nova ainda não existe — aproveita a anterior e só RECALCULA as notas (segundos), em vez de
    montar o mercado inteiro de novo dentro da tela (minutos). O processo de fundo refaz a fotografia completa depois.
    """
    from src.scout import engine as E

    for old in OLD_SNAPS:
        if not old.exists():
            continue
        try:
            data = pd.read_pickle(old)
            u = data.get("universe")
            if u is None or u.empty:
                continue
            if "valor_pico_3a_eur" not in u:
                try:
                    from src.squad import data as D

                    u = add_peak(u, D.table("tm_valores", ["transfermarkt_id", "data", "valor_mercado_eur"]))
                except Exception:
                    pass
            saved_potential = u[[c for c in POTENTIAL_COLUMNS if c in u]].copy()
            for c in ("caracteristicas", "caracteristicas_top", "precocidade", "qualidade", "qualidade_base", "confianca_pct", "potencial_revenda", "projecao_valorizacao_24m_pct", "potencial_teto",
                      "qualidade_estatistica", "nota_externa", "fontes_nota_externa", "fonte_qualidade"):
                if c in u:
                    u = u.drop(columns=[c])
            try:
                from src.squad import data as D

                ext = D.external_ratings()
            except Exception:
                ext = None
            from src.scout.overall import finalize_overall
            from src.scout.traits import add_traits

            recalculated = _preserve_existing_potential(saved_potential, E.add_quality_scores(u))
            u2 = E.merge_rankings(E.merge_external_ratings(recalculated, ext), _evaluations())
            u2 = E.fix_club_leagues(E.canonical_clubs(u2))
            try:
                from src.data_hub.gender import drop_women_players
                from src.data_hub.db import DataHubDB

                u2 = drop_women_players(u2, DataHubDB())
            except Exception:
                pass
            u2 = E.merge_club_aliases(u2)
            u2 = E.merge_identity_gaps(E.merge_verified_player_duplicates(E.merge_cross_source_duplicates(u2)))
            u2 = E.drop_stale_cadastro(E.identity_sanity(u2, data.get("clubs")))
            data["universe"] = with_attributes(add_traits(finalize_overall(u2, recompute_potential=False)))
            data["identidade"] = IDENTITY_VERSION
            data["parcial"] = True          # OVR recalculado sobre fotografia antiga; refazer ingestão completa depois
            save(data)
            return data
        except Exception:
            continue
    return None


def with_attributes(u: pd.DataFrame) -> pd.DataFrame:
    """Rodada 23: junta os atributos 1–20 (src/scout/attributes.py). Falha aqui nunca derruba a fotografia."""
    try:
        from src.scout import attributes as AT

        a = AT.compute(u)
        u = u.drop(columns=[c for c in a.columns if c in u], errors="ignore")
        return pd.concat([u, a], axis=1)
    except Exception:
        return u


def add_peak(u: pd.DataFrame, vals: pd.DataFrame) -> pd.DataFrame:
    """Maior valor de mercado de cada atleta nos últimos 3 anos (reputação de veteranos de elite)."""
    if vals is None or vals.empty or "transfermarkt_id" not in u:
        return u
    v = vals.copy()
    v["_d"] = pd.to_datetime(v["data"], errors="coerce")
    v["valor_mercado_eur"] = pd.to_numeric(v["valor_mercado_eur"], errors="coerce")
    v = v[v["_d"] >= pd.Timestamp.today().normalize() - pd.Timedelta(days=3 * 365)]
    peak = v.groupby(v["transfermarkt_id"].astype(str))["valor_mercado_eur"].max().to_dict()
    u = u.copy()
    u["valor_pico_3a_eur"] = u["transfermarkt_id"].astype(str).map(peak)
    return u


_MEMO: Dict[str, Any] = {}


def cached_universe() -> Optional[pd.DataFrame]:
    """Rodada 23: o universo do Scout UMA vez por processo (relido só quando a fotografia muda no disco). Antes cada tela
    passava pelo cache do Streamlit, que copia o DataFrame inteiro a cada uso. NÃO altere o DataFrame devolvido."""
    try:
        stamp = SNAP_PATH.stat().st_mtime if SNAP_PATH.exists() else None
    except OSError:
        stamp = None
    if _MEMO.get("stamp") == stamp and "u" in _MEMO:
        return _MEMO["u"]
    data = load()
    u = data.get("universe") if isinstance(data, dict) else None
    if isinstance(u, pd.DataFrame) and {"potencial", "qualidade"} <= set(u.columns):
        # rodada 27p: potencial nunca abaixo do overall (fotografias antigas tinham Rossi 71/62 depois do ajuste)
        p0 = pd.to_numeric(u["potencial"], errors="coerce")
        q0 = pd.to_numeric(u["qualidade"], errors="coerce")
        low = p0.notna() & q0.notna() & (p0 < q0)
        if low.any():
            u = u.copy()
            u.loc[low, "potencial"] = q0[low]
            data["universe"] = u
    _MEMO.update(stamp=stamp, u=u, data=data)
    return u


def cached_data() -> Optional[Dict[str, Any]]:
    cached_universe()
    return _MEMO.get("data")


def _index() -> Dict[str, Any]:
    """Índices por nome, alias e PID, montados uma vez por fotografia."""
    from src.data_lake.ids import player_core

    u = cached_universe()
    if u is None or u.empty:
        return {}
    if _MEMO.get("idx_for") is u:
        return _MEMO["idx"]
    by_core: Dict[str, list] = {}
    if "_core" in u:
        for i, c in zip(u.index, u["_core"].astype(str)):
            by_core.setdefault(c, []).append(i)
    if "apelidos_core" in u:
        for i, aliases in u["apelidos_core"].items():
            if aliases is None or (isinstance(aliases, float) and pd.isna(aliases)):
                continue
            values = aliases if isinstance(aliases, (list, tuple, set)) else str(aliases).split("|")
            for alias in values:
                alias_core = player_core(str(alias))
                if alias_core and alias_core.casefold() not in {"nan", "none"}:
                    by_core.setdefault(alias_core, []).append(i)
    by_core = {k: list(dict.fromkeys(v)) for k, v in by_core.items()}
    by_pid = dict(zip(u["pid"].astype(str), u.index)) if "pid" in u else {}
    # rodada 27l (velocidade): núcleo do clube de cada linha calculado UMA vez — o filtro por clube refazia a
    # normalização dos 67 mil jogadores a cada atleta procurado (1,2 s por jogador; elenco de 30 = 35 s)
    from src.data_lake.ids import team_core as _tc

    club_core = {}
    for col in ("clube", "clube_tm"):
        if col in u:
            vals = u[col]
            uniq = {x: (_tc(str(x)) if isinstance(x, str) and x.strip() else "") for x in vals.dropna().unique()}
            club_core[col] = vals.map(uniq).fillna("").astype(str)
    _MEMO["idx"] = {"core": by_core, "pid": by_pid, "club_core": club_core}
    _MEMO["idx_for"] = u
    return _MEMO["idx"]


def quality_map() -> Dict[str, Dict[str, float]]:
    """"núcleo|clube" → qualidade e potencial (uma vez por fotografia; Rankings e campinho leem daqui)."""
    u = cached_universe()
    if u is None or u.empty:
        return {"q": {}, "p": {}}
    if _MEMO.get("qmap_for") is u:
        return _MEMO["qmap"]
    from src.data_lake.ids import player_core, team_core

    clubs = u["clube"].fillna("").astype(str)
    cmap = {c: team_core(c) for c in clubs.unique()}
    key = u["_core"].astype(str) + "|" + clubs.map(cmap)
    pot = u["potencial"] if "potencial" in u else u.get("potencial_teto", pd.Series(np.nan, index=u.index))
    qv, pv = pd.to_numeric(u.get("qualidade"), errors="coerce"), pd.to_numeric(pot, errors="coerce")
    out = {"q": dict(zip(key, qv)), "p": dict(zip(key, pv))}
    # rodada 27n: idade e nacionalidade pela MESMA ficha (Rankings mostrava "None" para quem o cadastro não achava)
    av = pd.to_numeric(u.get("idade"), errors="coerce") if "idade" in u else pd.Series(np.nan, index=u.index)
    nv = u["nacionalidade"].where(u["nacionalidade"].notna(), None) if "nacionalidade" in u else pd.Series(None, index=u.index)
    out["a"], out["n"] = dict(zip(key, av)), dict(zip(key, nv))
    # Os mesmos aliases usados pela busca manual também encontram o overall neste mapa.
    if "apelidos_core" in u:
        for i, aliases in u["apelidos_core"].items():
            if aliases is None or (isinstance(aliases, float) and pd.isna(aliases)):
                continue
            values = aliases if isinstance(aliases, (list, tuple, set)) else str(aliases).split("|")
            for alias in values:
                a = player_core(str(alias))
                k = f"{a}|{cmap.get(str(clubs.loc[i]), team_core(str(clubs.loc[i])))}"
                if a and a.casefold() not in {"nan", "none"} and k not in out["a"]:                      # quem se chama assim vem antes
                    out["q"][k], out["p"][k] = qv.loc[i], pv.loc[i]
    # rodada 27: nome ÚNICO no universo (sem homônimo) também vale sem o clube — o Rankings mostra o clube da
    # competição (Salah no Liverpool) e o Scout o clube atual; antes a qualidade ficava vazia
    core = u["_core"].astype(str)
    uniq = ~core.duplicated(keep=False)
    out["uq"] = dict(zip(core[uniq], qv[uniq]))
    out["up"] = dict(zip(core[uniq], pv[uniq]))
    out["ua"] = dict(zip(core[uniq], av[uniq]))
    out["un"] = dict(zip(core[uniq], nv[uniq]))
    _MEMO["qmap"], _MEMO["qmap_for"] = out, u
    return out


def _club_scoped_rows(frame: pd.DataFrame, club: str) -> pd.DataFrame:
    """Keep only rows explicitly associated with the requested club; never accept an unverified homonym."""
    return _country_guard(_club_scoped_rows_core(frame, club), club)


_LEGAL_TOKENS = {"fc", "cf", "afc", "ec", "ac", "club", "clube", "futebol", "football", "calcio", "cd", "ca", "as", "sv",
                 "vfl", "fk", "sk", "de", "do", "da", "esporte"}


def _club_key(name: str) -> str:
    """SCOUT-ID-004 — chave de EQUIVALÊNCIA EXPLÍCITA de clube: apelido da tabela `ids.ALIASES` só no nome inteiro
    (Tottenham → Tottenham Hotspur, Inter → Internazionale, Atlético-MG → Atletico Mineiro) e sufixos jurídicos fora.
    Diferente de `team_core`, NÃO tira "SC" — é ele que separa o Barcelona SC (Equador) do Barcelona (Espanha)."""
    from src.data_lake.ids import ALIASES, norm as _norm

    n = _norm(name)
    n = ALIASES.get(n, n)
    toks = [t for t in n.replace("-", " ").split() if t and not t.isdigit() and t not in _LEGAL_TOKENS]
    return " ".join(toks)


def _country_guard(rows: pd.DataFrame, club: str, country: str = "") -> pd.DataFrame:
    """Identidade do clube nas linhas que o núcleo do nome juntou ("Barcelona" e "Barcelona SC" têm o mesmo núcleo).

    SCOUT-ID-004 (revisão do ChatGPT), regras em ordem:
      1. Sempre (uma linha ou várias, um nome ou vários) → ficam só as do clube pedido: nome exato ou equivalência
         explícita (`_club_key`). O núcleo genérico não prova nada; linha com outro nome (com ou sem país) sai.
         Nenhuma bate → recusa (vazio). Vale mesmo com um país só conhecido ou com país vazio.
      2. Entre as que ficaram (mesmo clube pelo nome): país conhecido em MAIS DE UM lugar → precisa da dica de país
         (`country`); sem dica, recusa.
      3. Uma dica de país que não bate com o país conhecido → recusa. Com dica e país vazio nas linhas, nada prova o
         país → recusa.
      2b. Mesma GRAFIA com país conhecido e também linhas SEM país, sem dica → recusa. O país só fica vazio para um nome
         exato quando o cadastro tem homônimo com essa grafia (senão `attach_club_metadata` preencheria pelo nome) —
         é exatamente o caso ambíguo (revisão do ChatGPT #7430986411).
      4. Mesmo nome, nenhum país conhecido (clube fora do cadastro) e sem dica → segue.
    Recusar = lacuna (o chamador não liga nada), nunca escolher por minutos."""
    if rows is None or rows.empty or "clube" not in rows:
        return rows
    from src.data_lake.ids import norm as _norm

    raw = rows["clube"].fillna("").astype(str)
    if "clube_tm" in rows:                       # sem clube nos jogos, vale o clube do cadastro (é por ele que casou)
        raw = raw.where(raw.str.strip().ne(""), rows["clube_tm"].fillna("").astype(str))
    names = raw.map(_norm)
    pais = (rows["clube_pais"] if "clube_pais" in rows else pd.Series("", index=rows.index)
            ).fillna("").astype(str).str.strip()
    if names.ne("").any():                                                      # regra 1
        want, wkey = _norm(club), _club_key(club)
        same = names.eq(want) | raw.map(_club_key).eq(wkey)
        same &= names.ne("")
        if not same.any():
            return rows.iloc[0:0]
        rows, pais = rows[same], pais[same]
    known = set(pais[pais.ne("")])
    if country:                                                                 # regra 3
        if country not in known:
            return rows.iloc[0:0]
        return rows[pais.eq(country)]
    if len(known) > 1:                                                          # regra 2
        return rows.iloc[0:0]
    names = names[rows.index]
    for n in set(names):                                                        # regra 2b
        g = pais[names.eq(n)]
        if g.eq("").any() and g.ne("").any():
            return rows.iloc[0:0]
    return rows                                                                 # regra 4


def _club_scoped_rows_core(frame: pd.DataFrame, club: str) -> pd.DataFrame:
    if frame is None or frame.empty or not club:
        return frame.iloc[0:0] if frame is not None else pd.DataFrame()
    from src.data_lake.ids import team_core

    requested = team_core(club)
    if not requested:
        return frame.iloc[0:0]

    def same(value):
        current = team_core(str(value)) if pd.notna(value) else ""
        return bool(current) and (current == requested or current.startswith(requested) or requested.startswith(current))

    def same_core(cores: pd.Series) -> pd.Series:
        # decide por NOME DE CLUBE distinto (poucos milhares), não por linha (67 mil)
        good = {c for c in cores.unique() if c and (c == requested or c.startswith(requested) or requested.startswith(c))}
        return cores.isin(good)

    # caminho rápido: linhas do mercado (índice da fotografia) já têm o núcleo do clube calculado
    pre = (_MEMO.get("idx") or {}).get("club_core") if _MEMO.get("idx_for") is not None else None
    base = _MEMO.get("idx_for")
    if pre and "clube" in pre and "clube" in frame and base is not None and len(base) == len(pre["clube"]) and \
            frame.index.isin(base.index).all() and \
            frame["clube"].fillna("").astype(str).equals(base["clube"].reindex(frame.index).fillna("").astype(str)):
        if len(frame) == len(base) and frame.index.equals(base.index):     # mercado inteiro: memoriza por clube
            memo = _MEMO.setdefault("club_rows", {})
            if memo.get("_for") is not base:
                memo.clear()
                memo["_for"] = base
            if requested not in memo:
                current_names = frame["clube"].fillna("").astype(str).str.strip()
                m = same_core(pre["clube"])
                if "clube_tm" in pre and "clube_tm" in frame:
                    m |= current_names.eq("") & same_core(pre["clube_tm"])
                memo[requested] = frame.index[m]
            return frame.loc[memo[requested]]
        cc = pre["clube"].reindex(frame.index)
        current_names = frame["clube"].fillna("").astype(str).str.strip() if "clube" in frame else pd.Series("", index=frame.index)
        has_current = current_names.ne("")
        matched = same_core(cc)
        if "clube_tm" in pre and "clube_tm" in frame:
            matched |= (~has_current) & same_core(pre["clube_tm"].reindex(frame.index))
        return frame[matched]

    if "clube" in frame:
        current_names = frame["clube"].fillna("").astype(str).str.strip()
        has_current = current_names.ne("")
        matched = frame["clube"].map(same)
        if "clube_tm" in frame:
            matched |= (~has_current) & frame["clube_tm"].map(same)
        return frame[matched]
    if "clube_tm" in frame:
        return frame[frame["clube_tm"].map(same)]
    return frame.iloc[0:0]


def _age_scoped_rows(frame: pd.DataFrame, age: Optional[float]) -> pd.DataFrame:
    if frame is None or frame.empty or age is None or pd.isna(age) or "idade" not in frame:
        return frame
    known = pd.to_numeric(frame["idade"], errors="coerce")
    if known.notna().any():
        return frame[known.notna() & ((known - float(age)).abs() <= 1)]
    return frame


# apelidos que nenhuma regra de grafia resolve (o nome curto da escalação não tem palavra em comum com o do cadastro)
CLUB_NAME_ALIASES = {("arsenal", "magalhaes"): "gabriel", ("arsenal", "gabriel magalhaes"): "gabriel",
                     ("real madrid", "vini jr"): "vinicius junior",
                     ("real madrid", "vinicius jr"): "vinicius junior"}


def club_key(club: str) -> str:
    from src.data_lake.ids import team_core

    return team_core(club or "")


def find_player(core: str, names: Optional[list] = None, club: str = "", pid: str = "",
                age: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Resolve um atleta sem misturar homônimos: PID, nome e idade nunca dispensam a validação do clube."""
    u = cached_universe()
    if u is None or u.empty:
        return None
    from src.data_lake.ids import player_core

    requested_names = [str(n).strip() for n in (names or []) if n and str(n).strip()]
    requested_cores = {player_core(core)} | {player_core(n) for n in requested_names}
    requested_cores.discard("")
    idx = _index()

    # PID é apenas uma pista: se apontar para outro nome, clube ou idade, é descartado e a busca continua.
    if pid and pid in idx.get("pid", {}):
        candidate = u.loc[[idx["pid"][pid]]]
        pid_name = player_core(str(candidate.iloc[0].get("nome") or candidate.iloc[0].get("_core") or ""))
        name_ok = (not requested_cores or pid_name in requested_cores or any(
            set(q.split()) < set(pid_name.split()) or set(pid_name.split()) < set(q.split())
            for q in requested_cores if q and pid_name))
        club_ok = (not club) or not _club_scoped_rows(candidate, club).empty
        age_ok = not _age_scoped_rows(candidate, age).empty
        if name_ok and club_ok and age_ok:
            return candidate.iloc[0].to_dict()

    rows = [i for c in requested_cores for i in idx.get("core", {}).get(str(c), [])]
    hit = u.loc[sorted(set(rows))] if rows else u.iloc[0:0]
    if club:
        hit = _club_scoped_rows(hit, club)
    if age is not None:
        hit = _age_scoped_rows(hit, age)

    # Apelido curto não indexado (ou índice exato apontando para um clube diferente):
    # procura um nome completo SOMENTE dentro do clube, com correspondência única.
    if hit.empty and club and "_core" in u:
        scoped = _club_scoped_rows(u, club)
        candidates = []
        for requested in requested_cores:
            tokens = set(requested.split())
            if not tokens:
                continue
            for row_index, candidate_core in scoped["_core"].astype(str).items():
                candidate_tokens = set(candidate_core.split())
                if tokens < candidate_tokens:
                    candidates.append(row_index)
        if candidates:
            possible = _age_scoped_rows(scoped.loc[sorted(set(candidates))], age)
            unique_cores = possible["_core"].astype(str).unique()
            if len(unique_cores) == 1:
                hit = possible

    # rodada 27o-b: nome escrito de outro jeito na escalação ("Lee Kang-In" × "Kang-In Lee", "Joe" × "Joseph",
    # "Magalhães" = o "Gabriel" do Arsenal) — primeiro DENTRO do clube; depois, nome raro (2+ palavras) que só existe
    # uma vez no mercado inteiro (atleta transferido que o cadastro ainda põe no clube antigo).
    if hit.empty and requested_names:
        from src.scout.engine import name_match

        alias = {CLUB_NAME_ALIASES.get((club_key(club), player_core(n))) for n in requested_names} - {None}
        pool = _club_scoped_rows(u, club) if club else u.iloc[0:0]
        cand = pool[pool["nome"].map(lambda x: any(name_match(x, n) for n in requested_names)
                                     or player_core(str(x)) in alias)] if not pool.empty else pool
        if len(cand) >= 1 and cand["nome"].map(player_core).nunique() == 1:
            hit = _age_scoped_rows(cand, age)
        if hit.empty:
            # só nome com a ORDEM trocada ("Lee Kang-In" × "Kang-In Lee") — o mesmo nome escrito igual em outro clube
            # continua sendo outra pessoa até o clube conferir (homônimo)
            multi = [n for n in requested_names if len(player_core(n).split()) >= 2
                     and player_core(n) not in idx.get("core", {})]
            if multi:
                if _MEMO.get("tok_for") is not u:              # índice por palavras ordenadas, 1× por fotografia
                    keys = u["_core"].astype(str) if "_core" in u else u["nome"].map(player_core)
                    tk: Dict[tuple, list] = {}
                    for i, k in zip(u.index, keys):
                        tk.setdefault(tuple(sorted(k.split())), []).append(i)
                    _MEMO.update(tok_for=u, tok=tk)
                rows_ = sorted({i for n in multi for i in _MEMO["tok"].get(tuple(sorted(player_core(n).split())), [])})
                cand = u.loc[rows_] if rows_ else u.iloc[0:0]
                if len(cand) == 1 and player_core(str(cand.iloc[0]["nome"])) not in {player_core(n) for n in multi}:
                    hit = _age_scoped_rows(cand, age)

    if hit.empty:
        return None

    # rodada 27k: duas linhas do MESMO atleta (uma só do cadastro, sem minutos) deixavam o campinho com "*" (Fred 40*,
    # Everson 49* no Atlético-MG, que no Scout têm nota). Se só UMA linha tem minutos no ano E nota, é ela.
    if len(hit) > 1 and "minutos_12m" in hit:
        mins_ = pd.to_numeric(hit["minutos_12m"], errors="coerce").fillna(0)
        q_ = pd.to_numeric(hit.get("qualidade"), errors="coerce") if "qualidade" in hit else pd.Series(np.nan, index=hit.index)
        live = hit[(mins_ > 0) & q_.notna()]
        if len(live) == 1:
            return live.iloc[0].to_dict()
    # Mais de um cadastro distinto com o mesmo nome/clube/idade é ambíguo: não escolhe pelo maior volume.
    if "_core" in hit and hit["_core"].astype(str).nunique() > 1:
        return None
    for id_column in ("pid", "transfermarkt_id"):
        if id_column in hit:
            ids = hit[id_column].dropna().astype(str).unique()
            if len(ids) > 1:
                return None
    if "nascimento" in hit:
        dates = pd.to_datetime(hit["nascimento"], errors="coerce").dropna().dt.strftime("%Y-%m-%d").unique()
        if len(dates) > 1:
            return None

    if "qualidade" in hit and len(hit) > 1:
        withq = hit[pd.to_numeric(hit["qualidade"], errors="coerce").notna()]
        if not withq.empty:
            hit = withq
    m = pd.to_numeric(hit.get("minutos_12m"), errors="coerce").fillna(0) if "minutos_12m" in hit else pd.Series(0, index=hit.index)
    return hit.loc[m.idxmax()].to_dict()


def version() -> str:
    """Versão ESTÁVEL para os caches da página: muda só quando a fotografia é refeita."""
    m = meta() or {}
    return f"snap:{m.get('built_at', 'none')}"


def rebuild(db) -> Dict[str, Any]:
    return save(build_universe(db))


def rebuild_if_stale(db) -> Optional[Dict[str, Any]]:
    if should_rebuild():
        return rebuild(db)
    return None


REJECTED_EXIT = 6                            # a fotografia nova não passou na validação: a anterior continua em uso


def main() -> int:
    """python -m src.scout.snapshot  → refaz a fotografia COMPLETA do Scout (com o app fechado é mais rápido)."""
    import time

    from src.data_hub.db import DataHubDB

    t0 = time.time()
    print("Montando o universo do Scout (cadastro + 5 anos de jogos + avaliações dos Rankings)... pode levar minutos.")
    m = rebuild(DataHubDB())
    if m.get("ultima_rejeicao"):
        print("A fotografia nova NÃO foi promovida (a anterior continua em uso): " + m["ultima_rejeicao"]["motivo"])
        return REJECTED_EXIT
    data = load() or {}
    u = data.get("universe")
    print(f"Pronto em {time.time() - t0:.0f} s: {m['jogadores']:,} jogadores.".replace(",", "."))
    if u is not None and "origem" in u:
        print(u["origem"].value_counts().to_string())
    return 0


def with_played_names(clubs: pd.DataFrame, universe: pd.DataFrame) -> pd.DataFrame:
    """A tabela de clubes com o nome que os jogos dão a cada um (`nome_jogos`), só quando o oficial não é reconhecido. Vem do cadastro dos atletas, que
    `engine.played_club_names` já renomeou."""
    from src.data_lake.ids import team_core
    from src.scout.engine import _boolean_mask, _club_like, _safe_str

    if clubs is None or clubs.empty or not {"clube", "clube_id"} <= set(universe.columns) or not {"transfermarkt_id", "nome"} <= set(clubs.columns):
        return clubs
    moved = _boolean_mask(universe["clube_observado"]) if "clube_observado" in universe else pd.Series(False, index=universe.index)
    name = universe["clube_tm"].where(moved, universe["clube"]) if "clube_tm" in universe else universe["clube"]
    seen = pd.DataFrame({"id": universe["clube_id"].map(_safe_str), "nome": name.map(_safe_str)})
    seen = seen[seen["id"].ne("") & seen["nome"].ne("")].groupby("id")["nome"].agg(lambda v: v.value_counts().sort_index(kind="stable").idxmax())
    out = clubs.copy()
    learned = out["transfermarkt_id"].map(_safe_str).map(seen)
    out["nome_jogos"] = [b if isinstance(b, str) and not _club_like(team_core(_safe_str(a)), team_core(b)) else None for a, b in zip(out["nome"], learned)]
    return out


def attach_club_metadata(universe: pd.DataFrame, clubs: pd.DataFrame) -> pd.DataFrame:
    """Valor do elenco, liga e país do clube de cada jogador. Rodada 27x (crítica do ChatGPT, PR #26): o casamento
    era pelo NÚCLEO do nome com `drop_duplicates` ("Barcelona" e "Barcelona SC" viravam o mesmo clube) e o nome passava
    por cima do id já resolvido. Agora: 1º id do clube; 2º nome exato; 3º núcleo do nome só quando ele aponta para UM
    clube. Núcleo ambíguo fica sem valor (lacuna), nunca o primeiro da lista."""
    from src.data_lake.ids import norm as _norm, team_core

    u = universe.copy()
    rows = clubs.copy()
    fields = [(src, dst) for src, dst in (("valor_total_eur", "clube_valor_total_eur"), ("liga", "clube_liga"),
                                          ("pais", "clube_pais")) if src in rows]
    if not fields:
        return u
    clube = u.get("clube", pd.Series("", index=u.index)).fillna("").astype(str)
    if "transfermarkt_id" in rows and "clube_id" in u:
        by_id = rows.drop_duplicates("transfermarkt_id").set_index(rows.drop_duplicates("transfermarkt_id")[
            "transfermarkt_id"].astype(str))
        ids = u["clube_id"].astype(str)
        if {"clube_tm", "clube_observado"} <= set(u.columns):        # rodada 34: o código é do clube do CADASTRO; quem já joga noutro usa o nome
            from src.scout.engine import _boolean_mask, _club_like

            old = u["clube_tm"].map(lambda x: team_core(x) if isinstance(x, str) and x.strip() else "")
            pairs = pd.Series(list(zip(clube.map(team_core), old)), index=u.index)
            same = pairs.map({p: not p[1] or _club_like(*p) for p in set(pairs)})
            ids = ids.where(~_boolean_mask(u["clube_observado"]) | same.astype(bool), "")
            # quem chegou a um clube de nome oficial diferente ("Lazio"): o código vem dos inscritos, que já trazem o nome dos jogos (`played_club_names`)
            reg = pd.DataFrame({"core": old.where(_boolean_mask(u["clube_observado"]) & old.ne(""), clube.map(team_core)), "id": u["clube_id"].astype(str)})
            reg = reg[reg["core"].ne("") & reg["id"].isin(by_id.index)].drop_duplicates()
            reg = reg[~reg["core"].duplicated(keep=False)].set_index("core")["id"]
            ids = ids.where(ids.isin(by_id.index), clube.map(team_core).map(reg).fillna(""))
    else:
        by_id, ids = None, None
    if "nome" in rows:
        rows["_exact"] = rows["nome"].fillna("").astype(str).map(_norm)
        rows["_core"] = rows["nome"].fillna("").astype(str).map(team_core)
        exact_ok = rows.groupby("_exact")["_exact"].transform("size").eq(1)
        core_ok = rows.groupby("_core")["_exact"].transform("nunique").eq(1)
        # chave vazia nunca casa: jogador sem clube × cadastro sem nome (revisão do ChatGPT #7430986411)
        by_exact = rows[exact_ok & rows["_exact"].ne("")].set_index("_exact")
        by_core = rows[core_ok & rows["_core"].ne("")].drop_duplicates("_core").set_index("_core")
        k_exact = clube.map(_norm).replace("", np.nan)
        k_core = clube.map(team_core).replace("", np.nan)
    for src, dst in fields:
        val = pd.Series(np.nan, index=u.index, dtype=object)
        if by_id is not None:
            val = ids.map(by_id[src].to_dict())
        if "nome" in rows:
            val = val.combine_first(k_exact.map(by_exact[src].to_dict()))
            val = val.combine_first(k_core.map(by_core[src].to_dict()))
        if src == "valor_total_eur":
            val = pd.to_numeric(val, errors="coerce")
        u[dst] = val
    return u


if __name__ == "__main__":
    import warnings

    warnings.simplefilter("ignore", pd.errors.PerformanceWarning)    # rodada 27o: avisos internos enchiam o terminal
    warnings.filterwarnings("ignore", message="This pattern is interpreted as a regular expression")
    import sys

    if "--so-notas" in sys.argv:            # rodada 27v: só recalcula as notas sobre a fotografia anterior (minutos)
        import time

        t0 = time.time()
        r = _upgrade_old()
        if r is None:
            sys.exit(main())
        else:
            print(f"Notas recalculadas em {time.time() - t0:.0f} s ({len(r['universe']):,} jogadores)."
                  .replace(",", "."))
    else:
        sys.exit(main())
