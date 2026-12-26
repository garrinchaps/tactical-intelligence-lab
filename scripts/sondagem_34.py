"""Rodada 34 — de onde vem o CLUBE ATUAL de nomes suspeitos no mercado do Scout (base REAL, GitHub Actions).

    cd app && python ../tool/scripts/sondagem_34.py

Achado da bateria dos motores: o mercado põe Ferran Torres no Paris Saint-Germain (o Raio-X o oferece ao próprio
Barcelona) e Álex Jiménez na Fiorentina. Aqui só se imprimem fatos públicos (clube, data, competição, fonte, minutos)
para achar a causa antes de corrigir. Nenhuma credencial, nenhum dado em volume.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))      # src/ do checkout `tool`
sys.path.insert(0, str(Path(__file__).resolve().parent))         # raio_x_clubes (mesma preparação da base)

NAMES = ["Ferran Torres", "Álex Jiménez", "Achraf Hakimi", "Wesley", "Lucas Vázquez"]
COLS = ["nome", "clube", "papel", "idade", "pid", "fotmob_id", "minutos_12m", "clube_liga", "ultimo_jogo",
        "fonte_numeros", "apelidos_core"]


def main() -> int:
    logging.disable(logging.WARNING)
    from raio_x_clubes import _base

    print(f"Base: {_base()}")
    from src.data_hub.db import DataHubDB
    from src.data_lake.ids import player_core
    from src.scout import snapshot as S

    u = S.cached_universe()
    db = DataHubDB()
    for name in NAMES:
        core = player_core(name)
        print(f"\n### {name}")
        if u is not None and not u.empty and "nome" in u:
            hit = u[u["nome"].astype(str).map(player_core) == core]
            cols = [c for c in COLS if c in hit]
            print(hit[cols].to_string(index=False) if not hit.empty else "  (fora do mercado)")
        with db.connect() as c:
            rows = c.execute(
                "SELECT m.match_date, s.team_name, m.competition_name, m.data_source, s.minutes, s.player_name "
                "FROM match_player_stats s JOIN matches m ON m.match_id = s.match_id WHERE s.player_name = ? "
                "ORDER BY m.match_date DESC LIMIT 10", (name,)).fetchall()
            print("  últimos jogos (números por jogador):")
            for r in rows:
                print("   ", tuple(r))
            rows = c.execute(
                "SELECT m.match_date, l.team_name, m.competition_name, m.data_source FROM match_lineups l "
                "JOIN matches m ON m.match_id = l.match_id WHERE l.player_name = ? ORDER BY m.match_date DESC LIMIT 6",
                (name,)).fetchall()
            print("  últimas escalações:")
            for r in rows:
                print("   ", tuple(r))
    return 0


if __name__ == "__main__":
    os.environ.setdefault("TIL_MODO_LEVE", "0")
    sys.exit(main())
