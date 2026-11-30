"""
Rodada 27p — confere se as escalações/números por jogador de uma partida são mesmo dos dois times (ex.: Real Sociedad ×
Real Madrid com jogadores do Atlético de Madrid, gravados por uma "partida irmã" errada antes da correção).

    python -m src.tools.conferir_jogo "Real Sociedad x Real Madrid"          (só confere, não muda nada)
    python -m src.tools.conferir_jogo 123456789 --corrigir                   (backup em backups/ e remove o contaminado)

Regra: para cada jogador da partida, o clube onde ele mais jogou nos 400 dias em volta da data. Se mais da metade dos
jogadores atribuídos a um time joga, na verdade, por OUTRO clube, aquele bloco é marcado como contaminado.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def find_match(db, text: str):
    import pandas as pd

    if text.strip().isdigit():
        return int(text)
    parts = [p.strip() for p in text.replace(" vs ", " x ").split(" x ")]
    if len(parts) != 2:
        return None
    cat = db.catalog_view() if hasattr(db, "catalog_view") else None
    with db.connect() as conn:
        df = pd.read_sql_query(
            "SELECT match_id, match_date, home_team_name, away_team_name, data_source FROM matches WHERE "
            "(home_team_name LIKE ? AND away_team_name LIKE ?) OR (home_team_name LIKE ? AND away_team_name LIKE ?) "
            "ORDER BY match_date DESC LIMIT 20", conn,
            params=[f"%{parts[0]}%", f"%{parts[1]}%", f"%{parts[1]}%", f"%{parts[0]}%"])
    if df.empty:
        return None
    print(df.to_string(index=False))
    return int(df.iloc[0]["match_id"])


def check(db, mid: int):
    import pandas as pd
    from src.data_lake.ids import team_core

    with db.connect() as conn:
        meta = conn.execute("SELECT match_date, home_team_name, away_team_name FROM matches WHERE match_id = ?",
                            (mid,)).fetchone()
        if not meta:
            return None
        rows = pd.read_sql_query("SELECT team_name, player_name FROM match_lineups WHERE match_id = ? UNION "
                                 "SELECT team_name, player_name FROM match_player_stats WHERE match_id = ?", conn,
                                 params=(mid, mid))
        out = []
        for r in rows.itertuples(index=False):
            other = conn.execute(
                "SELECT p.team_name, COUNT(*) FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id "
                "WHERE p.player_name = ? AND p.match_id != ? AND m.match_date BETWEEN date(?, '-200 day') AND "
                "date(?, '+200 day') GROUP BY p.team_name ORDER BY 2 DESC LIMIT 1",
                (r.player_name, mid, meta[0], meta[0])).fetchone()
            out.append({"time_no_jogo": r.team_name, "jogador": r.player_name,
                        "clube_habitual": other[0] if other else None, "jogos": other[1] if other else 0})
    df = pd.DataFrame(out)
    report = {}
    for t, g in df.groupby("time_no_jogo"):
        known = g[g["clube_habitual"].notna()]
        alien = known[known["clube_habitual"].map(team_core) != team_core(t)]
        alien = alien[~alien["clube_habitual"].astype(str).str.contains(r"U\d\d|Sub-?\d\d|national|seleç", case=False)]
        share = len(alien) / max(len(known), 1)
        report[t] = {"jogadores": len(g), "com_historico": len(known), "de_outro_clube": len(alien),
                     "contaminado": len(known) >= 5 and share > .5,
                     "exemplos": alien.head(6)[["jogador", "clube_habitual"]].to_dict("records")}
    return {"partida": {"id": mid, "data": meta[0], "jogo": f"{meta[1]} x {meta[2]}"}, "times": report, "tabela": df}


def repair(db, mid: int, rep) -> str:
    bad = [t for t, r in rep["times"].items() if r["contaminado"]]
    if not bad:
        return "Nada a corrigir."
    with db.connect() as conn:
        dump = {}
        for table in ("match_lineups", "match_player_stats", "match_team_stats"):
            cur = conn.execute(f"SELECT * FROM {table} WHERE match_id = ?", (mid,))
            cols = [c[0] for c in cur.description]
            dump[table] = [dict(zip(cols, row)) for row in cur.fetchall()]
        Path("backups").mkdir(exist_ok=True)
        f = Path("backups") / f"jogo_{mid}_{time.strftime('%Y%m%d_%H%M%S')}.json"
        f.write_text(json.dumps(dump, ensure_ascii=False, default=str), encoding="utf-8")
        for table in ("match_lineups", "match_player_stats"):
            conn.execute(f"DELETE FROM {table} WHERE match_id = ?", (mid,))
    return f"Escalações e números por jogador removidos (times contaminados: {', '.join(bad)}). Backup: {f}"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("jogo")
    ap.add_argument("--corrigir", action="store_true")
    a = ap.parse_args(argv)
    from src.data_hub.db import DataHubDB

    db = DataHubDB()
    mid = find_match(db, a.jogo)
    if not mid:
        print("Partida não encontrada.")
        sys.exit(1)
    rep = check(db, mid)
    if not rep:
        print("Partida não encontrada.")
        sys.exit(1)
    print(f"\n{rep['partida']['jogo']} ({rep['partida']['data']}, id {mid})")
    for t, r in rep["times"].items():
        flag = "⚠️ CONTAMINADO" if r["contaminado"] else "ok"
        print(f"  {t}: {r['jogadores']} jogadores, {r['de_outro_clube']} de {r['com_historico']} jogam por outro clube — {flag}")
        for e in r["exemplos"]:
            print(f"      {e['jogador']} → {e['clube_habitual']}")
    if a.corrigir:
        print(repair(db, mid, rep))
    elif any(r["contaminado"] for r in rep["times"].values()):
        print("\nPara limpar (com backup): python -m src.tools.conferir_jogo", mid, "--corrigir")


if __name__ == "__main__":
    main()
