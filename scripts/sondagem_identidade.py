"""Rodada 34 — precisão da ligação entre o cadastro e os jogos na base real (GitHub Actions). Resumo só com contagens; nomes no artefato de 1 dia.

    cd app && python ../tool/scripts/sondagem_identidade.py
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))      # src/ do checkout `tool`
sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> int:
    logging.disable(logging.WARNING)
    import _base_real as BR

    info = BR.prepare("cheia")
    BR.check_app_base(info)
    from src.data_hub.db import DataHubDB
    from src.scout import engine as E
    from src.squad import data as D
    from src.validation import identity_check as IC

    t = time.time()
    players = D.table("tm_jogadores")                                 # a mesma seleção de `snapshot.build_universe`
    import pandas as pd

    last = pd.to_numeric(players["ultima_temporada"], errors="coerce")
    known = players.loc[last >= last.max() - 2].copy()
    players = players[(last >= last.max() - 2) | players.get("clube_id", pd.Series("", index=players.index)).astype(str).str.strip().ne("")]
    history = E.load_player_history(DataHubDB(), days=1825, player_names=known["nome"])
    p, hist = IC.capture(lambda: E.build_market_universe(players, history, D.table("tm_valores", ["transfermarkt_id", "data", "valor_mercado_eur"])))
    r = IC.audit(p, hist)
    text = "\n".join(["### A ligação entre o cadastro e os jogos está certa?", "", BR.banner(info), f"Tempo: {time.time() - t:.0f} s.", "", IC.to_md(r)])
    print(text)
    BR.write_summary(text)
    Path("identidade.md").write_text(text + "\n\n## Ligações às cegas que a data desmente\n" + "\n".join(IC.wrong(r)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
