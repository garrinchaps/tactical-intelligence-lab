"""
Rodada 29 — PERFIL DO ADVERSÁRIO em 5 perguntas (pré-jogo). Junta o que já existia espalhado e preenche a lacuna
"como reage quando está atrás", que não era respondida:

  1. Como constrói           — posse, % de bolas longas, passes por posse/saída com 3 (lances), desenho com a bola;
  2. Onde pressiona          — PPDA (real com lances; APROXIMADO sem lances) e % de pressões no campo de ataque;
  3. Que espaços concede     — padrões/sinais que se repetem (team_history.vulnerabilities) + chance cedida;
                               corredores só com lances;
  4. Jogadores mais importantes — participação em gol/assistência (o que a súmula registra; sem registro ≠ 0);
  5. Como reage quando está atrás — pela LINHA DO TEMPO dos gols: em quantos jogos ficou atrás, quantos empatou/
                               virou, gols marcados atrás e tempo até empatar. Sem lances não há produção por placar
                               (finalizações/posse atrás) — isso é dito.

Cada resposta tem estado ("respondido" × "lacuna"), base (N jogos) e método. Nada inventado.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

QUESTIONS = ["Como constrói", "Onde pressiona", "Que espaços concede", "Jogadores mais importantes",
             "Como reage quando está atrás"]


def _ans(q: str, ok: bool, text: str, base: str = "", method: str = "") -> Dict[str, Any]:
    return {"pergunta": q, "estado": "respondido" if ok else "lacuna", "texto": text, "base": base, "metodo": method}


# ------------------------------------------------------------------------------------- 5: reação quando atrás
def behind_reaction(matches: pd.DataFrame, goals: pd.DataFrame, ours: Sequence[str]) -> Dict[str, Any]:
    """`matches`: match_id, home_team_name, away_team_name, home_score, away_score (um por partida canônica).
    `goals`: match_id, minute, team_name, own_goal (bool: team_name = quem marcou contra). Só usa jogos em que a linha
    do tempo fecha com o placar final (senão a sequência dos gols não é confiável)."""
    ours = {str(x) for x in ours}
    res = {"jogos": 0, "jogos_com_linha_do_tempo": 0, "ficou_atras": 0, "empatou_depois": 0, "virou": 0,
           "perdeu": 0, "gols_marcados_atras": 0, "minutos_ate_empatar": [], "incompletos": 0}
    if matches is None or matches.empty:
        return res
    gl = goals if goals is not None else pd.DataFrame(columns=["match_id", "minute", "team_name", "own_goal"])
    for m in matches.itertuples():
        res["jogos"] += 1
        home = str(m.home_team_name) in ours
        try:
            gf_final = int(m.home_score if home else m.away_score)
            ga_final = int(m.away_score if home else m.home_score)
        except (TypeError, ValueError):
            continue
        g = gl[gl["match_id"] == m.match_id].copy()
        g["minute"] = pd.to_numeric(g["minute"], errors="coerce")
        g = g.dropna(subset=["minute"]).sort_values("minute")
        seq = []
        for r in g.itertuples():
            scorer_ours = str(r.team_name) in ours
            if bool(getattr(r, "own_goal", False)):
                scorer_ours = not scorer_ours            # gol contra: o time citado na linha é quem errou
            seq.append((float(r.minute), scorer_ours))
        if sum(1 for _, o in seq if o) != gf_final or sum(1 for _, o in seq if not o) != ga_final:
            # gol contra com time trocado na fonte? tenta a outra atribuição antes de desistir
            alt = [(mi, (not o) if bool(getattr(r, "own_goal", False)) else o)
                   for (mi, o), r in zip(seq, g.itertuples())]
            if sum(1 for _, o in alt if o) == gf_final and sum(1 for _, o in alt if not o) == ga_final:
                seq = alt
            else:
                res["incompletos"] += 1
                continue
        res["jogos_com_linha_do_tempo"] += 1
        gf = ga = 0
        behind_at, was_behind = None, False
        for mi, o in seq:
            if gf < ga and o:
                res["gols_marcados_atras"] += 1
            if o:
                gf += 1
            else:
                ga += 1
            if gf < ga and behind_at is None:
                behind_at, was_behind = mi, True
            if behind_at is not None and gf == ga:
                res["minutos_ate_empatar"].append(mi - behind_at)
                behind_at = None
            elif behind_at is not None and gf > ga:
                behind_at = None
        if was_behind:
            res["ficou_atras"] += 1
            if gf_final > ga_final:
                res["virou"] += 1
            elif gf_final == ga_final:
                res["empatou_depois"] += 1
            else:
                res["perdeu"] += 1
    return res


def behind_text(r: Dict[str, Any], team: str) -> Dict[str, Any]:
    q = QUESTIONS[4]
    n = r.get("jogos_com_linha_do_tempo", 0)
    if not n:
        return _ans(q, False, f"Sem linha do tempo dos gols de {team} que feche com o placar — não dá para dizer.",
                    f"{r.get('jogos', 0)} jogos olhados", "linha do tempo dos gols")
    fa = r["ficou_atras"]
    if not fa:
        return _ans(q, True, f"{team} não ficou atrás no placar em nenhum dos {n} jogos com linha do tempo — "
                             "sem amostra de reação.", f"{n} jogos", "linha do tempo dos gols")
    mins = r["minutos_ate_empatar"]
    t = (f"Ficou atrás em {fa} de {n} jogos: virou {r['virou']}, empatou {r['empatou_depois']} e perdeu "
         f"{r['perdeu']}; marcou {r['gols_marcados_atras']} gol(s) estando atrás")
    if mins:
        t += f"; quando empatou, levou em média {sum(mins) / len(mins):.0f} min"
    t += "."
    if fa < 4:
        t += " Amostra pequena (menos de 4 jogos atrás) — indício, não padrão."
    t += " Sem lances não há produção por placar (chutes/posse estando atrás)."
    return _ans(q, True, t, f"{n} jogos com linha do tempo ({r.get('incompletos', 0)} descartados por linha "
                            "incompleta)", "sequência dos gols da linha do tempo × placar final")


def behind_from_db(db, names: Sequence[str], n: int = 20) -> Dict[str, Any]:
    from src.data_hub.quality import canon_timeline_event
    from src.squad.load import fixture_clusters

    names = list(dict.fromkeys(names))
    ph = ",".join("?" * len(names))
    try:
        from src.data_hub.gender import comp_sql

        gsql = comp_sql(names, "m")
    except Exception:                                   # noqa: BLE001
        gsql = ""
    with db.connect() as conn:
        # auditoria r29: partidas de exemplo (SIMULATED) e enviadas à mão (UPLOAD) não descrevem o rival real
        cols = {r[1] for r in conn.execute("PRAGMA table_info(matches)")}
        real = ""
        if "data_level" in cols:
            real += " AND COALESCE(m.data_level, '') NOT IN ('SIMULATED', 'UPLOAD')"
        if "data_source" in cols:
            real += " AND LOWER(COALESCE(m.data_source, '')) NOT IN ('simulated', 'upload')"
        m = pd.read_sql_query(
            f"SELECT m.match_id, m.match_date AS data, m.home_team_name AS home, m.away_team_name AS away, "
            f"m.home_score, m.away_score, m.competition_name AS competition FROM matches m WHERE "
            f"(m.home_team_name IN ({ph}) OR m.away_team_name IN ({ph})) AND m.home_score IS NOT NULL{gsql}{real} "
            f"ORDER BY m.match_date DESC LIMIT {int(n) * 4}", conn, params=names + names)
        if m.empty:
            return behind_reaction(pd.DataFrame(), None, names)
        ids = m["match_id"].astype(int).tolist()
        t = pd.read_sql_query(f"SELECT match_id, minute, extra_minute, team_name, event_type, detail FROM match_timeline "
                              f"WHERE match_id IN ({','.join('?' * len(ids))})", conn, params=ids)
    canon = [canon_timeline_event(a, b) for a, b in zip(t["event_type"], t["detail"])]
    t = t.assign(_t=[c[0] for c in canon], own_goal=[c[1] == "Own Goal" for c in canon])
    t = t[t["_t"] == "Goal"]
    t["minute"] = pd.to_numeric(t["minute"], errors="coerce") + pd.to_numeric(t["extra_minute"], errors="coerce").fillna(0) / 100
    with_tl = set(t["match_id"])
    m["fx"] = fixture_clusters(m, names).values
    m["_tl"] = m["match_id"].isin(with_tl) | (pd.to_numeric(m["home_score"], errors="coerce").fillna(0)
                                              + pd.to_numeric(m["away_score"], errors="coerce").fillna(0) == 0)
    m = m.sort_values(["_tl"], ascending=False).drop_duplicates("fx").sort_values("data", ascending=False).head(int(n))
    mm = m.rename(columns={"home": "home_team_name", "away": "away_team_name"})
    return behind_reaction(mm, t[["match_id", "minute", "team_name", "own_goal"]], names)


# ----------------------------------------------------------------------------------------------- 1–4
def build_answers(team: str, ident: Optional[Dict[str, Any]], vulns: Optional[Dict[str, Any]],
                  threats: Optional[List[Dict[str, Any]]], behind: Optional[Dict[str, Any]],
                  structures: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    ident = ident or {}
    st = ident.get("estatisticas") or {}
    pf, ref = st.get("perfil") or {}, st.get("referencia") or {}
    evi = ident.get("lances") or {}
    em = evi.get("medias") or {}
    nst, nev = int(st.get("jogos") or 0), int(evi.get("jogos") or 0)
    out = []
    # 1. construção
    bits = []
    if pf.get("posse_pct") is not None:
        bits.append(f"posse média {pf['posse_pct']:.0f}%" + (f" (normal da competição {ref['posse_pct']:.0f}%)"
                                                            if ref.get("posse_pct") else ""))
    if pf.get("pct_bolas_longas") is not None:
        bits.append(f"{pf['pct_bolas_longas']:.0f}% de bolas longas nos passes")
    if em.get("passes_por_posse") is not None:
        bits.append(f"{em['passes_por_posse']:.1f} passes por posse (lances)")
    if evi.get("saida_com_3_pct") is not None:
        bits.append(f"sai com 3 atrás em {evi['saida_com_3_pct']:.0f}% dos jogos com lances")
    cb = (structures or {}).get("com_bola") or []
    if cb and isinstance(cb, list) and isinstance(cb[0], dict) and cb[0].get("desenho"):
        bits.append(f"desenho com a bola mais provável {cb[0]['desenho']} (hipótese pelo perfil dos titulares)")
    if st.get("estilo"):
        bits.append("estilo: " + ", ".join(st["estilo"]))
    out.append(_ans(QUESTIONS[0], bool(bits), "; ".join(bits) + "." if bits else
                    "Sem estatísticas por jogo nem lances do time na base.",
                    f"{nst} jogos com estatísticas" + (f", {nev} com lances" if nev else ""),
                    st.get("metodo", "estatísticas por jogo")))
    # 2. pressão
    bits = []
    if em.get("ppda") is not None:
        bits.append(f"PPDA {em['ppda']:.1f} pelos lances")
    if em.get("pct_pressao_alta") is not None:
        bits.append(f"{em['pct_pressao_alta']:.0f}% das pressões no campo de ataque")
    if not bits and pf.get("ppda_aprox") is not None:
        bits.append(f"PPDA APROXIMADO {pf['ppda_aprox']:.1f}" + (f" (normal {ref['ppda_aprox']:.1f})"
                                                                 if ref.get("ppda_aprox") else "")
                    + " — campo inteiro; ONDE pressiona exige lances")
    out.append(_ans(QUESTIONS[1], bool(bits), "; ".join(bits) + "." if bits else "Sem dado de pressão.",
                    f"{nev} jogos com lances" if nev else f"{nst} jogos com estatísticas",
                    "PPDA = passes do rival ÷ ações defensivas (menor = pressiona mais)"))
    # 3. espaços
    vu = vulns or {}
    bits = [f"padrão: {p['problema']} ({p['jogos_acima']} de {p['jogos']} jogos)" for p in (vu.get("padroes") or [])[:3]]
    bits += [f"sinal: {p['problema']} ({p['jogos_acima']} de {p['jogos']} jogos)" for p in (vu.get("sinais") or [])[:2]]
    if pf.get("xg_contra") is not None:
        bits.append(f"cede xG {pf['xg_contra']:.2f} por jogo")
    if pf.get("grandes_chances_contra") is not None:
        bits.append(f"{pf['grandes_chances_contra']:.1f} grandes chances cedidas por jogo")
    if not nev:
        bits.append("corredor que mais sofre: só com lances (não afirmado)")
    out.append(_ans(QUESTIONS[2], any(not b.startswith("corredor") for b in bits), "; ".join(bits) + "." if bits
                    else "Sem dado.", f"{vu.get('jogos', nst)} jogos", vu.get("criterio", "")))
    # 4. jogadores
    th = threats or []
    if th:
        txt = "; ".join(f"{t['nome']} ({t.get('papel') or '?'}): "
                        f"{'sem registro de' if t.get('gols') is None else t['gols']} gol(s), "
                        f"{'sem registro de' if t.get('assistencias') is None else t['assistencias']} assistência(s)"
                        for t in th)
        out.append(_ans(QUESTIONS[3], True, txt + ".", "jogos recentes com números por jogador",
                        "participação em gol registrada na súmula"))
    else:
        out.append(_ans(QUESTIONS[3], False, "Nenhum jogador com gol/assistência registrado nos jogos recentes da base.",
                        "", ""))
    # 5. reação
    out.append(behind_text(behind or {}, team))
    return out
