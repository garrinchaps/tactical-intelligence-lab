"""
Onde atacar o adversário (e onde nós sofremos) — rodada 7.

Procura problemas REAIS e repetidos nos últimos jogos do time, com números da fonte, por SETOR e por JOGADOR:
  1. lateral/zagueiro/volante que é muito driblado ou desarma pouco (contra jogadores da mesma função);
  2. setor que perde duelos (no chão e no alto);
  3. volante que desarma pouco + time que deixa chutar de fora da área;
  4. muitos cruzamentos cedidos + zagueiros que perdem o jogo aéreo;
  5. bola nas costas / contra-ataque: perigo cedido em transição (chutes "fast break" do rival);
  6. saída de bola sob pressão: zagueiros e goleiro que perdem a bola ou erram passe;
  7. ponta/meia/centroavante que quase não defende (ações defensivas por 90 baixas e, onde a liga mede, distância);
  8. zagueiro BAIXO (Transfermarkt) contra os nossos atacantes altos — bola aérea direcionada nele;
  9. setor/corredor por onde o rival mais sofre chutes (mapa de chutes cedidos).
Cada achado: título, setor, lado, jogador (se houver), evidência numérica, gravidade (0–100), como explorar, amostra.

Regras honestas: só vira achado o que aparece com amostra mínima (≥ 3 jogos/≥ 180 min por jogador) e foge da
referência (percentil da mesma função ou média das competições). Sem tracking: "costas", "entre linhas" e
"pressão" são inferidos de números de bola (chutes em contra-ataque, perdas, passes) — dito em cada achado.
"""

from __future__ import annotations

from src.data_hub.gender import comp_sql
import json
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

SECTOR_OF = {"GK": "gol", "CB": "defesa", "LB": "defesa", "RB": "defesa", "LWB": "defesa", "RWB": "defesa", "DM": "meio",
             "CM": "meio", "AM": "meio", "LM": "meio", "RM": "meio", "LW": "ataque", "RW": "ataque", "ST": "ataque"}
SIDE_OF = {"LB": "esquerda", "LWB": "esquerda", "LM": "esquerda", "LW": "esquerda", "RB": "direita", "RWB": "direita",
           "RM": "direita", "RW": "direita"}
ROLE_PT = {"GK": "goleiro", "CB": "zagueiro", "LB": "lateral-esquerdo", "RB": "lateral-direito", "LWB": "ala esquerdo",
           "RWB": "ala direito", "DM": "volante", "CM": "meio-campista", "AM": "meia", "LM": "meia pela esquerda",
           "RM": "meia pela direita", "LW": "ponta-esquerda", "RW": "ponta-direita", "ST": "centroavante"}


def _pl(word: str) -> str:
    """Plural em português (lateral → laterais, zagueiro → zagueiros)."""
    w = str(word or "")
    return w[:-1] + "is" if w.endswith("l") else (w + "es" if w.endswith(("r", "z")) else w + "s")


def _recent_ids(db, names: Sequence[str], n: int) -> List[int]:
    ph = ",".join("?" * len(names))
    # só jogos com MINUTOS por jogador (FotMob): a ESPN não informa minutos, e sem minutos não existe "por 90"
    with db.connect() as conn:
        rows = conn.execute(
            f"SELECT DISTINCT s.match_id, m.match_date FROM match_player_stats s JOIN matches m ON m.match_id = s.match_id "
            f"WHERE s.team_name IN ({ph}) AND (m.data_source = 'fotmob' OR s.minutes IS NOT NULL){comp_sql(names, 'm')} "
            f"ORDER BY m.match_date DESC LIMIT ?", list(names) + [int(n)]).fetchall()
    return [int(r[0]) for r in rows]


_SKIP_KEYS = ("minutes", "fotmob_id")


def _stat_rows(db, ids: List[int], names: Optional[Sequence[str]]) -> tuple:
    ph = ",".join("?" * len(ids))
    team_sql, params = "", list(ids)
    if names:
        team_sql = f" AND team_name IN ({','.join('?' * len(names))})"
        params += list(names)
    with db.connect() as conn:
        ps = pd.read_sql_query(f"SELECT match_id, team_name, player_name, minutes, stats_json FROM match_player_stats "
                               f"WHERE match_id IN ({ph}){team_sql}", conn, params=params)
        lu = pd.read_sql_query(f"SELECT match_id, team_name, player_name, position, is_starter FROM match_lineups "
                               f"WHERE match_id IN ({ph}){team_sql}", conn, params=params)
    return ps, lu


def _player_season(db, ids: List[int], names: Optional[Sequence[str]], min_games: int = 3,
                   min_minutes: float = 180) -> pd.DataFrame:
    """Uma linha por ATLETA (rodada 28v, TIL-VULN-091/093):

    * identidade = id do atleta na FotMob; linha sem id junta ao id do MESMO nome no mesmo clube só quando esse nome tem
      um id só — senão fica separada ("nome|time"). Antes era só o nome: dois homônimos viravam um jogador;
    * cobertura POR NÚMERO: um número conta num jogo quando a fonte o mediu naquele jogo para o time (algum companheiro
      tem a chave — a FotMob omite o número que deu zero). Jogo sem medição não entra no denominador; jogo medido em que
      ele não aparece = 0. Cada número guarda jogos, minutos e ações (`cob`), e o "por 90" usa só esses minutos.
    `names` = times do clube (aliases) ou None (todos os times dos jogos: régua de contexto)."""
    from src.squad.positions import classify
    from src.data_hub.registry import source_from_internal_id

    if not ids:
        return pd.DataFrame()
    ps, lu = _stat_rows(db, ids, names)
    if ps.empty:
        return pd.DataFrame()
    club = (lambda t: "__clube__") if names else (lambda t: str(t))
    parsed, measured = [], {}
    fids: Dict[tuple, set] = {}
    for r in ps.itertuples():
        try:
            st = json.loads(r.stats_json or "{}")
        except Exception:                                           # noqa: BLE001
            continue
        m = pd.to_numeric(st.get("minutes", r.minutes), errors="coerce")
        if m is None or pd.isna(m):
            m = pd.to_numeric(r.minutes, errors="coerce")
        m = float(m) if m is not None and not pd.isna(m) else 0.0
        keys = {k: float(v) for k, v in st.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in _SKIP_KEYS}
        measured.setdefault((int(r.match_id), r.team_name), set()).update(keys)
        fid = st.get("fotmob_id")
        fid = str(int(fid)) if isinstance(fid, (int, float)) and not isinstance(fid, bool) else (str(fid) if fid else None)
        if fid:
            fids.setdefault((club(r.team_name), r.player_name), set()).add(fid)
        parsed.append((int(r.match_id), r.team_name, r.player_name, m, keys, fid))

    def ident(team, name, fid):
        if fid:
            return "fm:" + fid
        f = fids.get((club(team), name)) or set()
        return ("fm:" + next(iter(f))) if len(f) == 1 else f"nm:{club(team)}|{name}"

    rowkey = {}
    acc: Dict[str, Dict[str, Any]] = {}
    for mid, team, name, m, keys, fid in parsed:
        k = ident(team, name, fid)
        rowkey[(mid, team, name)] = k
        if m <= 0:
            continue
        a = acc.setdefault(k, {"names": {}, "teams": {}, "mins": 0.0, "games": 0, "tot": {}, "cob": {}})
        a["names"][name] = a["names"].get(name, 0) + 1
        a["teams"][team] = a["teams"].get(team, 0) + 1
        a["mins"] += m
        a["games"] += 1
        for stat in measured.get((mid, team), ()):
            v = keys.get(stat, 0.0)                                 # medido no jogo e ausente nele = 0 (FotMob omite)
            c = a["cob"].setdefault(stat, {"jogos": 0, "minutos": 0.0, "acoes": 0.0, "com_registro": 0})
            c["jogos"] += 1
            c["minutos"] += m
            c["acoes"] += v
            c["com_registro"] += int(stat in keys)
    by_name: Dict[tuple, set] = {}
    for (mid, team, name), k in rowkey.items():
        by_name.setdefault((club(team), name), set()).add(k)
    roles: Dict[str, Dict[str, int]] = {}
    starts: Dict[str, int] = {}
    for r in lu.itertuples():
        k = rowkey.get((int(r.match_id), r.team_name, r.player_name))
        if k is None:
            cand = by_name.get((club(r.team_name), r.player_name)) or set()
            k = next(iter(cand)) if len(cand) == 1 else None        # escalação sem número: só com candidato único
        if k is None:
            continue
        role, ok = classify(r.position, source_from_internal_id(int(r.match_id)))
        if ok and r.is_starter:
            roles.setdefault(k, {})
            roles[k][role] = roles[k].get(role, 0) + 1
            starts[k] = starts.get(k, 0) + 1
    out = []
    for k, a in acc.items():
        if a["games"] < min_games or a["mins"] < min_minutes:
            continue
        rl = roles.get(k) or {}
        row = {"jogador": max(a["names"], key=a["names"].get), "pid": k, "equipe": max(a["teams"], key=a["teams"].get),
               "papel": max(rl, key=rl.get) if rl else None, "jogos": int(a["games"]), "minutos": int(a["mins"]),
               "titular": starts.get(k, 0), "cob": {s_: dict(c, minutos=int(c["minutos"])) for s_, c in a["cob"].items()}}
        for stat, c in a["cob"].items():
            row[stat + "_90"] = c["acoes"] * 90 / c["minutos"] if c["minutos"] else None
            row[stat + "_tot"] = c["acoes"]
        out.append(row)
    df = pd.DataFrame(out)
    if not df.empty:                                                # mesmo nome, pessoas diferentes: fichas separadas
        dup = df["jogador"].duplicated(keep=False)
        df["homonimo"] = dup
    return df


def coverage(row: Dict[str, Any], *stats: str) -> Dict[str, Any]:
    """Cobertura de um número (ou da soma de vários) para o jogador: jogos e minutos em que a fonte mediu, ações e se
    foi medido em menos jogos que os que ele jogou. Sem medição → None (nunca zero)."""
    cob = row.get("cob") or {}
    cs = [cob.get(s_) for s_ in stats]
    if not cs or any(c is None for c in cs):
        return {}
    jogos = min(int(c["jogos"]) for c in cs)
    mins = min(float(c["minutos"]) for c in cs)
    total = int(row.get("jogos") or 0)
    return {"jogos": jogos, "minutos": int(mins), "acoes": float(sum(c["acoes"] for c in cs)),
            "jogos_total": total, "parcial": jogos < total}


def coverage_text(cv: Dict[str, Any], acoes: Optional[str] = None) -> str:
    """'medido em 3 de 8 jogos (210 min) · 4 ações' — o N é o do número, não o total do jogador."""
    if not cv:
        return "sem medição deste número"
    head = (f"medido em {cv['jogos']} de {cv['jogos_total']} jogos ({cv['minutos']} min) — cobertura parcial"
            if cv.get("parcial") else f"medido nos {cv['jogos']} jogos dele ({cv['minutos']} min)")
    return head + (f" · {acoes}" if acoes else "")


def _confidence(minutes: Optional[float] = None, actions: Optional[float] = None, partial: bool = False) -> str:
    """Confiança pela AMOSTRA do número (separada da prioridade): disputas/ações para taxas, minutos para 'por 90'."""
    if actions is not None:
        lvl = 2 if actions >= 40 else 1 if actions >= 20 else 0
    else:
        lvl = 2 if (minutes or 0) >= 900 else 1 if (minutes or 0) >= 450 else 0
    if partial:
        lvl = max(0, lvl - 1)
    return ("baixa", "média", "alta")[lvl]


def _pct(v: float, ref: pd.Series) -> Optional[float]:
    ref = pd.to_numeric(ref, errors="coerce").dropna()
    if v is None or pd.isna(v) or len(ref) < 15:
        return None
    return float(100.0 * ((ref < v).sum() + 0.5 * (ref == v).sum()) / len(ref))


def _ref_by_role(db=None) -> Dict[str, pd.DataFrame]:
    """Régua GERAL por função (a mesma da nota por estatísticas): indicadores por 90 de ATUAÇÕES isoladas (um jogo de
    ≥ 30 min) da FotMob, várias ligas. Se o arquivo da régua ainda não existe, monta uma vez e guarda."""
    from src.analytics import rating_box as RB

    ref = RB.reference()
    if ref.empty and db is not None:
        try:
            RB.build_reference(db, 600)
            ref = RB.reference()
        except Exception:
            ref = pd.DataFrame()
    if ref.empty:
        return {}
    return {f: g for f, g in ref.groupby("funcao")}


FUNC_OF = {"GK": "goleiro", "CB": "zagueiro", "LB": "lateral", "RB": "lateral", "LWB": "lateral", "RWB": "lateral",
           "DM": "volante", "CM": "meia central", "AM": "meia ofensivo", "LM": "ponta", "RM": "ponta", "LW": "ponta",
           "RW": "ponta", "ST": "centroavante"}

COHORT_MIN_PLAYERS = 15      # rodada 28v (TIL-VULN-092): régua da mesma competição só com 15+ jogadores da função
COHORT_MIN_MINUTES = 270
COHORT_MAX_MATCHES = 400
COHORT_DAYS_BEFORE = 120

# número do jogador → coluna equivalente na régua geral (atuações) de rating_box
GLOBAL_COL = {"dribbled_past_90": "driblado90", "matchstats.headers.tackles_90": "desarmes_ganhos90",
              "_def_sum_90": ("desarmes_ganhos90", "intercept90", "recup90")}
DEF_SUM_KEYS = ("matchstats.headers.tackles", "interceptions", "recoveries")


def _with_def_sum(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    cols = [k + "_90" for k in DEF_SUM_KEYS]
    df = df.copy()
    df["_def_sum_90"] = df[cols].sum(axis=1, min_count=len(cols)) if all(c in df for c in cols) else np.nan
    return df


def context_cohort(db, ids: List[int], names: Sequence[str]) -> Dict[str, Any]:
    """Rodada 28v (TIL-VULN-092) — régua de CONTEXTO: jogadores de OUTROS times das mesmas competições do recorte, na
    mesma janela de datas, somados do mesmo jeito que o jogador avaliado (temporada contra temporada, não um jogo
    isolado contra a temporada). Por função, só quando há 15+ jogadores; senão a função usa a régua geral (rotulada)."""
    if not ids:
        return {"grupos": {}, "meta": {}}
    ph = ",".join("?" * len(ids))
    with db.connect() as conn:
        info = pd.read_sql_query(f"SELECT match_id, match_date, competition_name FROM matches WHERE match_id IN ({ph})",
                                 conn, params=list(ids))
        comps = [c for c in info["competition_name"].dropna().unique().tolist() if c]
        d = pd.to_datetime(info["match_date"], errors="coerce").dropna()
        if not comps or d.empty:
            return {"grupos": {}, "meta": {}}
        d0 = (d.min() - pd.Timedelta(days=COHORT_DAYS_BEFORE)).strftime("%Y-%m-%d")
        d1 = d.max().strftime("%Y-%m-%d")
        cph = ",".join("?" * len(comps))
        cids = [int(r[0]) for r in conn.execute(
            f"SELECT m.match_id FROM matches m WHERE m.competition_name IN ({cph}) AND m.match_date BETWEEN ? AND ? "
            f"AND EXISTS (SELECT 1 FROM match_player_stats s WHERE s.match_id = m.match_id) "
            f"ORDER BY m.match_date DESC LIMIT {COHORT_MAX_MATCHES}", comps + [d0, d1 + " 23:59"]).fetchall()]
    P = _player_season(db, cids, None, min_games=3, min_minutes=COHORT_MIN_MINUTES)
    meta = {"competicoes": comps, "data_inicio": d0, "data_fim": d1, "jogos": len(cids),
            "minutos_minimos": COHORT_MIN_MINUTES, "por_funcao": {}}
    if P.empty:
        return {"grupos": {}, "meta": meta}
    own = {str(n) for n in names}
    P = _with_def_sum(P[~P["equipe"].astype(str).isin(own)])
    P = P.assign(funcao=P["papel"].map(lambda r: FUNC_OF.get(r or "")))
    groups = {}
    for f, g in P.dropna(subset=["funcao"]).groupby("funcao"):
        meta["por_funcao"][f] = int(len(g))
        if len(g) >= COHORT_MIN_PLAYERS:
            groups[f] = g
    return {"grupos": groups, "meta": meta}


def _global_meta() -> Dict[str, Any]:
    try:
        from src.analytics import rating_box as RB

        return RB.reference_meta()
    except Exception:                                               # noqa: BLE001
        return {}


def reference_label(fun: str, cohort: Dict[str, Any], gmeta: Dict[str, Any]) -> str:
    """De ONDE vem o percentil — escrito ao lado de cada número (TIL-VULN-092)."""
    meta = cohort.get("meta") or {}
    if fun in (cohort.get("grupos") or {}):
        comps = ", ".join(meta.get("competicoes", [])[:3])
        return (f"{meta['por_funcao'].get(fun)} {_pl(fun)} de outros times de {comps} com ≥ {meta['minutos_minimos']} min "
                f"({meta['data_inicio']} a {meta['data_fim']})")
    n = (gmeta.get("por_funcao") or {}).get(fun)
    when = (f"{gmeta['data_inicio']} a {gmeta['data_fim']}" if gmeta.get("data_inicio") else "datas não registradas")
    k = len(gmeta.get("competicoes") or {})
    return (f"régua geral: {n if n is not None else '?'} atuações de {_pl(fun)} (um jogo de ≥ {gmeta.get('minutos_minimos', 30)} "
            f"min cada) da FotMob, {k or '?'} competições misturadas, {when} — poucos {_pl(fun)} da mesma competição "
            f"para comparar direto")


def _compare(value, col: str, fun: str, cohort: Dict[str, Any], global_ref: Optional[pd.DataFrame]) -> Optional[float]:
    g = (cohort.get("grupos") or {}).get(fun)
    if g is not None:
        return _pct(value, g.get(col, pd.Series(dtype=float)))
    if global_ref is None:
        return None
    gc = GLOBAL_COL.get(col)
    if isinstance(gc, tuple):
        if not all(c in global_ref for c in gc):
            return None
        return _pct(value, global_ref[list(gc)].sum(axis=1, min_count=len(gc)))
    return _pct(value, global_ref.get(gc, pd.Series(dtype=float))) if gc else None


# rodada 24: combinações de fragilidades do MESMO jogador viram um plano próprio. Rodada 28v: texto de HIPÓTESE e
# "no chão" só quando o número é de duelo no chão (TIL-VULN-094)
COMBOS = [
    (("muito driblado", "desarma pouco"), "{j} é driblado e quase não desarma: vale testar a condução para cima dele, com "
     "apoio perto — se ele não ganhar no primeiro contato, os números dizem que a segunda chance de desarme é rara."),
    (("muito driblado", "perde muitos duelos"), "{j} é driblado e perde muitas disputas: receber perto dele com um "
     "companheiro por perto para a segunda bola. Os dois números podem vir dos mesmos lances — é um alvo, não dois."),
    (("perde o jogo aéreo", "perde muitos duelos no chão"), "{j} perde pelo alto e no chão: alternar bola no pé e bola "
     "longa no setor dele, com dois jogadores atacando a sobra."),
    (("desarma pouco", "perde muitos duelos"), "{j} desarma pouco e perde disputas: atraí-lo com passe curto e girar nas "
     "costas dele — conferir no vídeo se ele chega atrasado ou só não tira."),
    (("Saída de bola", "perde muitos duelos"), "{j} acerta poucos passes e perde disputas: pressão com dois — um no corpo, "
     "outro na linha de passe — quando o goleiro der a bola para ele. A pressão sobre ele é hipótese a testar."),
]

# rodada 28v (TIL-PLAN-099): cada tipo de sinal com a leitura, QUANDO usar, o RISCO e o que conferir no vídeo
PLAYBOOK = {
    "driblado": ("o lado dele pode virar corredor de ataque: no 1×1 ele tem sido superado com frequência",
                 "quando o nosso jogador do lado receber de frente, com um companheiro perto para tabelar",
                 "perder a bola no 1×1 abre o contra-ataque pelo mesmo lado — deixar cobertura atrás",
                 "se o problema é velocidade, distância da abordagem, corpo mal posicionado ou falta de cobertura do companheiro"),
    "desarme": ("deixa a bola chegar e não interrompe a jogada", "quando a jogada passar pelo setor dele com condução",
                "pode ser escolha da função (contenção, fechar linha de passe) — aí o espaço não aparece",
                "se ele marca à distância por instrução ou se chega atrasado"),
    "aereo": ("bola alta na zona dele tem saído a favor de quem disputa", "só com um atacante nosso que ganhe no alto "
              "(volume e taxa medidos) — sem ele, a ideia não vale", "cruzar demais entrega a bola: alternar com a bola no chão",
              "em que tipo de bola ele perde (cruzamento, bola longa, escanteio) e quem disputa junto"),
    "duelo_chao": ("perde muitas disputas no chão", "quando a bola chegar nos pés de quem ele marca, com apoio por perto",
                   "a disputa perdida por nós vira transição deles", "se perde por força, tempo de bola ou posicionamento"),
    "duelo_total": ("perde muitas disputas — o número junta chão e alto, então não diz em qual tipo",
                    "só depois de ver no vídeo em que tipo de disputa ele perde", "escolher a jogada errada pelo número misturado",
                    "em qual tipo de disputa (no chão ou pelo alto) estão as derrotas"),
    "nao_defende": ("o lado dele pode ficar exposto quando o time perde a bola",
                    "quando ele ficar alto e o nosso lateral daquele lado tiver espaço para subir",
                    "pode ser instrução (ficar à frente para o contra-ataque) — aí ele está ali para nos punir",
                    "se ele não volta por instrução ou por falta de esforço"),
    "passe_zagueiro": ("acerto de passe abaixo do corte usado pelo laboratório; sozinho não mostra se ele sofre com pressão "
                       "(depende do tamanho, do risco e do tipo de passe)",
                       "quando o goleiro ou o companheiro der a bola curta para ele", "pressionar alto com o time desencaixado "
                       "abre espaço nas costas", "onde ele perde a bola, se o erro é no passe longo ou curto, e se a pressão muda isso"),
    "contra_ataque": ("o rival conseguiu finalizar depois de roubar a bola deles — o mapa de chutes não mostra a altura da "
                      "linha nem quem faltou na cobertura", "logo depois de recuperar a bola, com passe vertical",
                      "atacar rápido com pouca gente devolve a bola cedo", "onde a bola foi recuperada, quantos defensores "
                      "ficaram atrás e qual corredor ficou livre"),
    "chute_fora": ("o rival finalizou muito de fora da área contra eles — volume e lugar do chute, não a causa",
                   "só com o receptor livre, de frente e com perfil de finalizador", "chute forçado de longe entrega a posse",
                   "se o volante encurta ou não, e se os chutes foram livres ou bloqueados"),
    "corredor": ("o perigo cedido se concentrou nesse corredor", "quando o nosso lado daquele corredor tiver vantagem no duelo",
                 "pode refletir o estilo dos adversários enfrentados", "como os chutes nasceram ali (cruzamento, condução, tabela)"),
    "cruzamentos": ("o rival cruza muito contra eles", "só com alvos na área que ganhem no alto ou com passe rasteiro para trás",
                    "o cruzamento alto contra zagueiros altos entrega a bola", "de onde saíram os cruzamentos e quem ganhou as disputas"),
    "zagueiro_baixo": ("diferença de altura a nosso favor na bola alta", "com o nosso atacante alto em campo e disputando",
                       "altura não é impulsão nem tempo de bola", "como ele disputa a bola alta e quem faz a cobertura"),
}


def personalize(found: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Cada achado de jogador ganha o plano combinado quando as fragilidades DELE se completam; achados do mesmo lado
    (ponta que não volta + lateral driblado) viram um 2×1 com os dois nomes. Rodada 28v (TIL-VULN-089): a prioridade
    NÃO sobe por repetir números do mesmo atleta (antes +6 por combinação) e nada de "Ele também…" em cada cartão — a
    ficha única por jogador (`by_player`) mostra as evidências juntas."""
    by_player: Dict[str, List[Dict[str, Any]]] = {}
    for f in found:
        if f.get("jogador"):
            by_player.setdefault(f.get("pid") or f["jogador"], []).append(f)
    for _, items in by_player.items():
        titles = [x["titulo"] for x in items]
        j = items[0]["jogador"]
        for f in items:
            for keys, plan in COMBOS:
                if all(any(k in t for t in titles) for k in keys) and any(k in f["titulo"] for k in keys):
                    f["plano_combinado"] = plan.format(j=j)
                    break
    by_side: Dict[str, List[Dict[str, Any]]] = {}
    for f in found:
        if f.get("jogador") and f.get("lado"):
            by_side.setdefault(f["lado"], []).append(f)
    for lado, items in by_side.items():
        noback = [x for x in items if "quase não defende" in x["titulo"]]
        weak = [x for x in items if any(k in x["titulo"] for k in ("muito driblado", "desarma pouco", "perde muitos duelos"))
                and x["jogador"] not in {n["jogador"] for n in noback}]
        if noback and weak:
            a, b = noback[0]["jogador"], weak[0]["jogador"]
            txt = (f"Pela {lado} deles, {a} quase não defende e {b} tem números ruins no 1×1: testar o 2×1 em cima de "
                   f"{b}, levando o lateral e o ponta para esse lado — conferir no vídeo se a ajuda a ele não chega mesmo.")
            for x in (noback[0], weak[0]):
                x["plano_combinado"] = x.get("plano_combinado") or txt
                x.setdefault("depende_de", []).extend([a, b])
    return found


def by_player(found: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rodada 28v (TIL-VULN-089) — UMA ficha por jogador: as evidências dele em linhas (cada uma com amostra e
    confiança próprias), prioridade = a MAIOR delas (nunca a soma: números do mesmo atleta costumam vir dos mesmos
    lances), um plano único. Sinais do time (contra-ataque, corredor…) seguem um por cartão. Ordem pela prioridade."""
    cards: List[Dict[str, Any]] = []
    index: Dict[str, int] = {}
    found = [dict(f, prioridade=int(f.get("prioridade", f.get("gravidade", 0)) or 0)) for f in found]
    for f in found:
        key = (f.get("pid") or f.get("jogador")) if f.get("jogador") else None
        ev = {k: f.get(k) for k in ("titulo", "evidencia", "base", "confianca", "prioridade", "tipo", "regua")}
        if key is None:
            cards.append({**f, "evidencias": [ev]})
            continue
        if key not in index:
            index[key] = len(cards)
            cards.append({**f, "evidencias": [ev]})
            continue
        c = cards[index[key]]
        c["evidencias"].append(ev)
        if f.get("prioridade", 0) > c.get("prioridade", 0):        # o sinal mais forte comanda a ficha
            keep = c["evidencias"]
            c.update({k: v for k, v in f.items() if k not in ("plano_combinado",)})
            c["evidencias"] = keep
        c["plano_combinado"] = c.get("plano_combinado") or f.get("plano_combinado")
        c["depende_de"] = list(dict.fromkeys((c.get("depende_de") or []) + (f.get("depende_de") or [])))
    for c in cards:
        evs = sorted(c["evidencias"], key=lambda e: -(e.get("prioridade") or 0))
        c["evidencias"] = evs
        if c.get("jogador") and len(evs) > 1:
            c["titulo"] = f"{c['jogador']} ({ROLE_PT.get(c.get('papel') or '', 'função não identificada')})"
            c["convergencia"] = (f"{len(evs)} sinais no mesmo jogador. Podem estar ligados (o mesmo lance costuma gerar "
                                 "drible sofrido e disputa perdida): contam como um alvo, não como falhas independentes.")
            c["videos"] = list(dict.fromkeys(e for e in (PLAYBOOK.get(x.get("tipo"), (None,) * 4)[3] for x in evs) if e))
    cards.sort(key=lambda d: -(d.get("prioridade") or 0))
    return cards


def filter_by_lineup(found: List[Dict[str, Any]], lineup: Optional[Sequence[str]] = None,
                     out: Optional[Sequence[str]] = None) -> tuple:
    """TIL-PLAN-099: a recomendação some quando o alvo não está na provável/oficial (ou está fora por lesão/suspensão).
    O plano 2×1 que depende de quem saiu também cai. Sinais do time continuam. Devolve (fica, saiu)."""
    from src.data_lake.ids import player_core

    on = {player_core(x) for x in (lineup or []) if x}
    off = {player_core(x) for x in (out or []) if x}

    def gone(name):
        c = player_core(name)
        return c in off or (bool(on) and c not in on)

    removed = [f for f in found if f.get("jogador") and gone(f["jogador"])]
    keep = []
    for f in found:
        if f in removed:
            continue
        if f.get("plano_combinado") and any(gone(n) for n in (f.get("depende_de") or []) if n != f.get("jogador")):
            f = dict(f, plano_combinado=None)
        keep.append(f)
    return keep, removed


def team_vulnerabilities(db, names: Sequence[str], n: int = 12, our_names: Optional[Sequence[str]] = None,
                         heights: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    ids = _recent_ids(db, names, n)
    P = _with_def_sum(_player_season(db, ids, names))
    refs = _ref_by_role(db)
    cohort = context_cohort(db, ids, names) if not P.empty else {"grupos": {}, "meta": {}}
    gmeta = _global_meta() if refs else {}
    out: List[Dict[str, Any]] = []

    def add(tipo, titulo, setor, lado, jogador, evid, grav, explorar, base, confianca, regua="", pid=None):
        pb = PLAYBOOK.get(tipo, (None, None, None, None))
        prio = int(max(0, min(100, grav)))
        out.append({"tipo": tipo, "titulo": titulo, "setor": setor, "lado": lado, "jogador": jogador, "pid": pid,
                    "evidencia": evid, "prioridade": prio, "gravidade": prio, "explorar": explorar, "base": base,
                    "confianca": confianca, "regua": regua, "leitura": pb[0], "quando": pb[1], "risco": pb[2],
                    "video": pb[3]})

    def regular(df):
        return df[df["titular"] >= max(2, int(0.4 * len(ids)))] if not df.empty else df

    # ---- jogadores, contra a mesma função
    if not P.empty:
        R = regular(P)
        for r in R.to_dict("records"):
            role = r.get("papel")
            fun = FUNC_OF.get(role or "")
            ref = refs.get(fun) if fun else None
            nome, setor, lado, pid = r["jogador"], SECTOR_OF.get(role or "", ""), SIDE_OF.get(role or ""), r.get("pid")
            if not fun or (ref is None and fun not in (cohort.get("grupos") or {})):
                continue
            regua = reference_label(fun, cohort, gmeta)
            enough = lambda cv: bool(cv) and cv["jogos"] >= 3 and cv["minutos"] >= 180      # noqa: E731

            cv = coverage(r, "dribbled_past")
            dp = r.get("dribbled_past_90")
            p_dp = _compare(dp, "dribbled_past_90", fun, cohort, ref) if enough(cv) else None
            if role in ("LB", "RB", "LWB", "RWB", "CB", "DM") and p_dp is not None and p_dp >= 80:
                add("driblado", f"{nome} é muito driblado", setor, lado, nome,
                    f"{dp:.2f} vezes driblado por 90 — mais que {p_dp:.0f}% ({regua})", p_dp,
                    f"Buscar o 1×1 contra ele{(' pela ' + lado) if lado else ''}, com o jogador recebendo de frente e "
                    "apoio perto para tabelar ou mudar de direção — sem prometer que o drible sai.",
                    coverage_text(cv, f"{cv['acoes']:.0f} dribles sofridos"), _confidence(cv["minutos"], None, cv["parcial"]),
                    regua, pid)
            cv = coverage(r, "matchstats.headers.tackles")
            tk = r.get("matchstats.headers.tackles_90")
            p_tk = _compare(tk, "matchstats.headers.tackles_90", fun, cohort, ref) if enough(cv) else None
            if role in ("DM", "CB", "LB", "RB") and p_tk is not None and p_tk <= 20:
                add("desarme", f"{nome} desarma pouco", setor, lado, nome,
                    f"{tk:.2f} desarmes por 90 — abaixo de {100 - p_tk:.0f}% ({regua})", 100 - p_tk,
                    ("Atrair a marcação dele e jogar no espaço às costas, na entrada da área." if role == "DM" else
                     f"Atacar com condução e tabelas{(' pela ' + lado) if lado else ''}."),
                    coverage_text(cv, f"{cv['acoes']:.0f} desarmes"), _confidence(cv["minutos"], None, cv["parcial"]),
                    regua, pid)
            cva = coverage(r, "aerials_won", "aerials_won_total")
            aw, at = r.get("aerials_won_tot"), r.get("aerials_won_total_tot")
            if role in ("CB",) and cva and at and at >= 8:
                rate = 100 * aw / at
                if rate < 45:
                    small = " — amostra limitada" if at < 30 else ""
                    add("aereo", f"{nome} perde o jogo aéreo", "defesa", None, nome,
                        f"ganhou {rate:.0f}% dos duelos aéreos ({aw:.0f} de {at:.0f}){small}", 70 + (45 - rate),
                        "Testar a zona dele com o nosso atacante que ganha no alto: quem ataca o primeiro poste, quem fica "
                        "no segundo e quem protege a sobra. Não é ordem de cruzar sem parar.",
                        coverage_text(cva, f"{at:.0f} disputas pelo alto"), _confidence(None, at, cva["parcial"]), "", pid)
            # TIL-VULN-094: no chão só com o número de duelo NO CHÃO; o total junta chão e alto
            cvg = coverage(r, "ground_duels_won", "ground_duels_won_total")
            gw, gt = r.get("ground_duels_won_tot"), r.get("ground_duels_won_total_tot")
            cvd = coverage(r, "duel_won", "duel_lost")
            dw, dl = r.get("duel_won_tot"), r.get("duel_lost_tot")
            if role in ("CB", "LB", "RB", "DM", "CM"):
                if cvg and gt and gt >= 15:
                    rate = 100 * gw / gt
                    if rate < 42:
                        add("duelo_chao", f"{nome} perde muitos duelos no chão", setor, lado, nome,
                            f"ganhou {rate:.0f}% dos {gt:.0f} duelos no chão", 60 + (42 - rate) * 2,
                            "Bola nos pés de quem ele marca, com apoio por perto para a segunda bola.",
                            coverage_text(cvg, f"{gt:.0f} disputas no chão"), _confidence(None, gt, cvg["parcial"]), "", pid)
                elif cvd and dw is not None and dl is not None and (dw + dl) >= 25:
                    rate = 100 * dw / (dw + dl)
                    if rate < 42:
                        add("duelo_total", f"{nome} perde muitos duelos (chão e alto somados)", setor, lado, nome,
                            f"ganhou {rate:.0f}% dos {dw + dl:.0f} duelos — a fonte não separa chão e alto aqui",
                            60 + (42 - rate) * 2,
                            "Disputas em geral contra ele: ver no vídeo se as derrotas são no chão ou pelo alto antes de "
                            "escolher a jogada.", coverage_text(cvd, f"{dw + dl:.0f} disputas"),
                            _confidence(None, dw + dl, cvd["parcial"]), "", pid)
            if role in ("LW", "RW", "AM", "ST", "LM", "RM"):
                cvs = coverage(r, *DEF_SUM_KEYS)
                da = r.get("_def_sum_90")
                p_da = _compare(da, "_def_sum_90", fun, cohort, ref) if enough(cvs) and da == da else None
                km = r.get("distance_m_90")
                if p_da is not None and p_da <= 20:
                    extra = f" e corre {km / 1000:.1f} km por 90 (dado físico da liga)" if km else ""
                    add("nao_defende", f"{nome} quase não defende", setor, lado, nome,
                        f"{da:.2f} desarmes + interceptações + recuperações por 90 — abaixo de {100 - p_da:.0f}% "
                        f"({regua}){extra}", 90 - p_da,
                        f"Construir {('pela ' + lado + ' dele') if lado else 'pelo setor dele'}: o lateral/volante atrás "
                        "dele pode ficar em inferioridade quando ele não volta.",
                        coverage_text(cvs, f"{cvs['acoes']:.0f} ações defensivas"),
                        _confidence(cvs["minutos"], None, cvs["parcial"]), regua, pid)
            if role in ("CB", "GK"):
                cvp = coverage(r, "accurate_passes", "accurate_passes_total")
                ds = r.get("dispossessed_90") if coverage(r, "dispossessed") else None
                ap, att = r.get("accurate_passes_tot"), r.get("accurate_passes_total_tot")
                acc = 100 * ap / att if cvp and ap is not None and att else None
                cut = 70 if role == "GK" else 80
                if (acc is not None and acc < cut) or (ds is not None and ds >= 0.8):
                    bits = []
                    if acc is not None:
                        bits.append(f"acerta {acc:.0f}% dos passes ({ap:.0f} de {att:.0f}; corte do laboratório {cut}%)")
                    if ds is not None and ds >= 0.8:
                        bits.append(f"perde a bola {ds:.2f} vezes por 90")
                    add("passe_zagueiro", f"Saída de bola a observar: {nome} ({ROLE_PT.get(role, role)})",
                        "defesa" if role == "CB" else "gol", None, nome, " e ".join(bits), 55 + (80 - (acc or 80)),
                        "Testar a pressão nele quando receber curto do goleiro, fechando o passe curto — hipótese para "
                        "conferir, não fraqueza comprovada.",
                        coverage_text(cvp or coverage(r, "dispossessed"), f"{att:.0f} passes" if att else None)
                        + " · pressão não é medida (sem tracking)",
                        _confidence(None, att, bool(cvp and cvp["parcial"])) if att else "baixa", "", pid)
    # ---- time: chutes cedidos por situação e zona
    if ids:
        ph = ",".join("?" * len(ids))
        th = ",".join("?" * len(names))
        with db.connect() as conn:
            try:
                sh = pd.read_sql_query(f"SELECT match_id, team_name, x, y, xg, situation, outcome, on_target FROM "
                                       f"match_shots WHERE match_id IN ({ph}) AND team_name NOT IN ({th})", conn,
                                       params=ids + list(names))
            except Exception:
                sh = pd.DataFrame()
            ts = pd.read_sql_query(f"SELECT match_id, team_name, stat_key, value FROM match_team_stats WHERE match_id IN ({ph})",
                                   conn, params=ids)
        g = sh["match_id"].nunique() if not sh.empty else 0
        if g >= 3:
            tconf = "alta" if g >= 8 else "média" if g >= 5 else "baixa"
            fb = sh[sh["situation"].isin(["FastBreak"])]
            fxg = _xg_sum(fb)
            if len(fb) >= 3 or (fxg or 0) >= 0.8:
                add("contra_ataque", "Cede finalizações em contra-ataque", "defesa", None, None,
                    f"{len(fb)} finalizações do rival classificadas pela fonte como contra-ataque em {g} jogos "
                    f"({_shot_bits(fb, len(sh))})",
                    40 + 15 * (fxg or 0), "Testar a saída vertical logo depois de recuperar a bola, antes de eles "
                    "recomporem.", f"{g} jogos com mapa de chutes · o mapa não mede altura da linha nem cobertura",
                    tconf)
            out_box = sh[sh["x"] < 102]
            if len(sh) and len(out_box) / len(sh) >= 0.45 and len(out_box) >= 10:
                add("chute_fora", "Deixa chutar de fora da área", "meio", None, None,
                    f"{len(out_box)} de {len(sh)} chutes cedidos foram de fora da área "
                    f"({100 * len(out_box) / len(sh):.0f}%; {_shot_bits(out_box)})",
                    55 + (len(out_box) / len(sh) - 0.45) * 100,
                    "Chute de média distância como OPÇÃO quando o receptor estiver livre e de frente — não como volume "
                    "obrigatório.", f"{g} jogos com mapa de chutes · não mostra quem deixou de encurtar", tconf)
            for lado, cond in (("esquerda", sh["y"] < 26.7), ("direita", sh["y"] > 53.3)):
                part = sh[cond & (sh["x"] >= 90)]
                if len(sh) >= 15 and len(part) / len(sh) >= 0.30:
                    add("corredor", f"Sofre muitos chutes pelo lado {lado} do ataque rival", "defesa",
                        "direita" if lado == "esquerda" else "esquerda", None,
                        f"{len(part)} dos {len(sh)} chutes cedidos ({100 * len(part) / len(sh):.0f}%) nasceram desse corredor "
                        f"({_shot_bits(part)})", 50 + (len(part) / len(sh) - 0.30) * 150,
                        "Carregar o ataque por esse lado quando tivermos vantagem no duelo ali.", f"{g} jogos com mapa de chutes",
                        tconf)
        if not ts.empty:
            opp = ts[~ts["team_name"].isin(list(names))]
            cr = opp[opp["stat_key"] == "crosses_total"]
            if cr["match_id"].nunique() >= 3:
                crm = pd.to_numeric(cr["value"], errors="coerce").mean()
                if crm >= 18:
                    weak = [x for x in out if "perde o jogo aéreo" in x["titulo"]]
                    nj = cr["match_id"].nunique()
                    add("cruzamentos", "Cede muitos cruzamentos", "defesa", None, None,
                        f"o rival cruza {crm:.1f} vezes por jogo contra eles" + (f"; e {weak[0]['jogador']} perde o jogo aéreo"
                                                                                  if weak else ""),
                        45 + (crm - 18) * 2 + (15 if weak else 0),
                        "Atacar pelos lados e variar o cruzamento: alto no segundo poste só com alvo que ganha no alto, "
                        "rasteiro para trás nos outros casos.", f"{nj} jogos", "alta" if nj >= 8 else "média" if nj >= 5 else "baixa")
    # ---- altura: nosso ataque × zagueiros deles
    if heights is not None and not heights.empty and not P.empty and our_names:
        from src.data_lake.ids import player_core

        # rodada 12: altura confiável — 1º a lista do clube na FotMob (o próprio clube informa); Transfermarkt só quando
        # o nome é ÚNICO lá (o homônimo dava 1,95 m ao Gabriel Barbosa, que tem 1,78 m)
        hh = heights.assign(_c=heights["nome"].map(player_core), _h=pd.to_numeric(heights["altura_cm"], errors="coerce"))
        uniq = hh.groupby("_c")["_h"].nunique()
        hh = hh[hh["_c"].isin(uniq[uniq == 1].index)].dropna(subset=["_h"])
        hmap = dict(zip(hh["_c"], hh["_h"]))
        hsrc = {k: "Transfermarkt (nome único)" for k in hmap}
        try:
            with db.connect() as conn:
                fr = pd.read_sql_query("SELECT name, height FROM fotmob_rosters WHERE height IS NOT NULL", conn)
            for nm, h in zip(fr["name"], pd.to_numeric(fr["height"], errors="coerce")):
                if h == h and h:
                    hmap[player_core(nm)] = float(h)
                    hsrc[player_core(nm)] = "lista do clube (FotMob)"
        except Exception:
            pass
        cbs = regular(P)
        cbs = cbs[cbs["papel"] == "CB"] if not cbs.empty else cbs
        ours = _player_season(db, _recent_ids(db, our_names, n), our_names)
        ours = regular(ours)
        att = ours[ours["papel"].isin(["ST", "LW", "RW", "AM"])] if not ours.empty else ours
        # só conta atacante que GANHA no alto: ≥ 50% dos duelos aéreos com ≥ 6 disputas (altura sem subir não ajuda)
        def aerial(r):
            w, t = r.get("aerials_won_tot"), r.get("aerials_won_total_tot")
            try:
                w, t = float(w), float(t)
                return (w / t, int(t)) if t > 0 else (None, 0)
            except (TypeError, ValueError):
                return (None, 0)
        att_h = []
        for r in att.to_dict("records"):
            h = hmap.get(player_core(r["jogador"]))
            rate, n_ = aerial(r)
            if h and h == h and rate is not None and n_ >= 6 and rate >= .5:
                att_h.append((r["jogador"], h, rate, n_))
        for r in cbs.to_dict("records"):
            h = hmap.get(player_core(r["jogador"]))
            if not h or h != h:
                continue
            tall = [t for t in att_h if t[1] - h >= 5]
            cb_rate, cb_n = aerial(r)
            if h <= 183 and tall:
                a, ah, ar, an = max(tall, key=lambda t: (t[1] - h) * t[2])
                cb_txt = (f"; ele ganha {100 * cb_rate:.0f}% dos duelos aéreos ({cb_n})" if cb_rate is not None and cb_n >= 6 else "")
                grav = 40 + (ah - h) * 2 + (100 * ar - 50) * .5 + ((50 - 100 * cb_rate) * .5 if cb_rate is not None else 0)
                add("zagueiro_baixo", f"Zagueiro baixo: {r['jogador']} ({h:.0f} cm)", "defesa", None, r["jogador"],
                    f"{r['jogador']} tem {h:.0f} cm{cb_txt}; nosso {a} tem {ah:.0f} cm e ganha {100 * ar:.0f}% "
                    f"dos duelos aéreos ({an})", grav,
                    f"Bolas aéreas e cruzamentos direcionados para {a} disputar com {r['jogador']}; escanteio no setor dele.",
                    f"altura: {hsrc.get(player_core(a), 'cadastro')}; duelos aéreos dos últimos jogos",
                    _confidence(None, min(an, cb_n or an)), "", r.get("pid"))
                out[-1]["depende_de"] = [a]
    out = personalize(out)
    out.sort(key=lambda d: -d["prioridade"])
    # rodada 12: função de cada jogador citado + o XI habitual (para desenhar os jogadores no campinho)
    xi = []
    if not P.empty and "papel" in P:
        roles = dict(zip(P["pid"], P["papel"]))
        for f in out:
            if f.get("jogador"):
                f["papel"] = roles.get(f.get("pid")) if f.get("pid") in roles else f.get("papel")
        reg = P.sort_values("minutos", ascending=False) if "minutos" in P else P
        gk = reg[reg["papel"] == "GK"].head(1)
        outfield = reg[reg["papel"].notna() & (reg["papel"] != "GK")].head(10)
        xi = [{"jogador": r["jogador"], "papel": r["papel"]} for r in pd.concat([gk, outfield]).to_dict("records")]
    gm = {k: gmeta.get(k) for k in ("fonte", "unidade", "atuacoes", "data_inicio", "data_fim", "minutos_minimos", "aviso")
          if gmeta.get(k) is not None}
    if gmeta.get("competicoes"):
        gm["competicoes"] = len(gmeta["competicoes"])
    return {"achados": out, "jogos": len(ids), "jogadores_avaliados": int(len(P)) if not P.empty else 0, "xi": xi,
            "regua": {"contexto": cohort.get("meta") or {}, "geral": gm}}


def _xg_sum(df: pd.DataFrame) -> Optional[float]:
    """xG só quando a fonte mediu (narração da ESPN não tem xG: aí é 'não medido', nunca 0,00)."""
    x = pd.to_numeric(df.get("xg"), errors="coerce") if df is not None and len(df) else pd.Series(dtype=float)
    return float(x.sum()) if x.notna().any() else None


def _shot_bits(df: pd.DataFrame, total: Optional[int] = None) -> str:
    """xG total e médio, no alvo, bloqueados e gols — o que o mapa de chutes trouxer (TIL-VULN-095/096)."""
    bits = []
    if total:
        bits.append(f"{100 * len(df) / total:.0f}% dos {total} chutes cedidos")
    xs = _xg_sum(df)
    bits.append(f"xG {xs:.2f}, {xs / len(df):.2f} por chute" if xs is not None and len(df) else "xG não medido")
    if "on_target" in df and pd.to_numeric(df["on_target"], errors="coerce").notna().any():
        bits.append(f"{int(pd.to_numeric(df['on_target'], errors='coerce').fillna(0).sum())} no alvo")
    oc = df["outcome"].astype(str).str.lower() if "outcome" in df else pd.Series(dtype=str)
    if oc.str.contains("block").any():
        bits.append(f"{int(oc.str.contains('block').sum())} bloqueados")
    else:
        bits.append("bloqueios não separados pela fonte")
    bits.append(f"{int((oc == 'goal').sum())} gols")
    return ", ".join(bits)
