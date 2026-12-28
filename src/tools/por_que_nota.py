"""
Rodada 27p — explica, em linguagem simples, de onde vêm a QUALIDADE (OVR) e o POTENCIAL de um jogador no Scout.

    python -m src.tools.por_que_nota "Huguinho"
    python -m src.tools.por_que_nota "Vitor Hugo" --clube Botafogo

Mostra cada pedaço da conta (reputação, desempenho na função, nota FotMob, nível da liga, minutos), idade e de onde ela veio
(cadastro, elenco FotMob ou ESTIMADA pela categoria de base), os jogos de base ligados ao atleta e os avisos de identidade
(homônimo, cadastro sem confirmação). Não muda nada.
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Dict, List

import pandas as pd

PARTS = [("ovr_reputacao", "Reputação (valor de mercado ajustado pela idade, percentil na posição)"),
         ("ovr_desempenho", "Desempenho na função (números por 90 contra a mesma posição)"),
         ("ovr_nota_fotmob", "Nota FotMob dos últimos 12 meses, ajustada pela liga"),
         ("ovr_nivel", "Nível do clube/liga"),
         ("ovr_disponibilidade", "Disponibilidade (minutos no último ano)")]


def _v(x: Any) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "— (sem dado)"
    if isinstance(x, float):
        return f"{x:.1f}" if abs(x) < 1000 else f"{x:,.0f}".replace(",", ".")
    return str(x)


def explain_row(r: Dict[str, Any]) -> List[str]:
    out = [f"{r.get('nome')} — {r.get('clube') or 'clube?'} · {r.get('posicao') or '?'} · liga: {r.get('clube_liga') or '?'}",
           f"  QUALIDADE (OVR): {_v(r.get('qualidade'))}   POTENCIAL: {_v(r.get('potencial'))}"]
    idade = r.get("idade")
    origem = r.get("idade_estimada") or ("cadastro/elenco" if idade is not None and not pd.isna(idade) else "desconhecida")
    out.append(f"  Idade: {_v(idade)} (origem: {origem}) · minutos no ano: {_v(r.get('minutos'))} · jogos: {_v(r.get('jogos'))}"
               f" · nota FotMob média: {_v(r.get('rating_media'))}")
    out.append(f"  Valor de mercado: {_v(r.get('valor_mercado_eur'))} € · pico 3 anos: {_v(r.get('valor_pico_3a_eur'))} €")
    out.append("  Pedaços da conta (0–100, percentil dentro da posição):")
    for k, lab in PARTS:
        out.append(f"    · {lab}: {_v(r.get(k))}")
    if r.get("fonte_qualidade"):
        out.append(f"  Como foi feita: {r.get('fonte_qualidade')}")
    from src.scout import note_method as M

    e = M.explain(r)
    if e["sem_nota"]:
        out.append(f"  Sem nota porque: {e['sem_nota']}")
    elif any(p["peso"] is not None for p in e["partes"]):
        out.append(f"  Metodologia {e['versao']} — peso de cada parte nesta nota: " + " · ".join(f"{p['parte']} {_v(p['peso'])}%" for p in e["partes"]))
        out.append(f"  Qualidade esportiva medida: {_v(e['qualidade_esportiva'])} · índice de mercado: {_v(e['indice_mercado'])}")
    out += [f"  ⚠️ {w}" for w in e["avisos"]]
    if r.get("ovr_motor"):
        out.append(f"  Motor usado: {r.get('ovr_motor')} · confiança da nota: {_v(r.get('confianca_nota'))}")
    if r.get("potencial_porque"):
        out.append(f"  Potencial — porquê: {r.get('potencial_porque')}")
    if r.get("selecao_base_jogos") and not pd.isna(r.get("selecao_base_jogos")):
        out.append(f"  Seleção de base: {int(r['selecao_base_jogos'])} jogo(s) — {r.get('selecao_base_comp') or ''}")
    hist = r.get("historico_temporadas")
    try:
        hist = json.loads(hist) if isinstance(hist, str) else (hist or [])
    except Exception:
        hist = []
    if hist:
        out.append("  Temporadas na base de dados: " + "; ".join(
            f"{h.get('temporada')}: {int(h.get('minutos') or 0)} min, nota {h.get('rating_media')}, {h.get('ultimo_time')}"
            for h in hist[:6]))
    warn = []
    if r.get("historico_ambiguo"):
        warn.append("histórico com homônimo (nome repetido em outro clube)")
    if str(r.get("identidade_conflito") or "") not in ("", "nan"):
        warn.append(str(r["identidade_conflito"]))
    if str(r.get("identidade_a_confirmar")) == "True":
        warn.append("cadastro de outro país, ligado só pelo nome: sem data de nascimento nem nacionalidade nos jogos para confirmar")
    if r.get("sem_cadastro_mercado"):
        warn.append("sem cadastro no Transfermarkt — idade/valor podem faltar")
    if str(r.get("idade_estimada") or "").startswith("pela categoria"):
        warn.append("idade ESTIMADA pela seleção de base — se a carreira for longa, é homônimo")
    try:
        if float(r.get("minutos") or 0) >= 2500 and float(idade or 99) <= 19:
            warn.append("muitos minutos para a idade: confira se idade e jogos são da MESMA pessoa")
    except (TypeError, ValueError):
        pass
    if warn:
        out.append("  ⚠️ Atenção: " + " · ".join(warn))
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("nome")
    ap.add_argument("--clube", default="")
    a = ap.parse_args(argv)
    from src.data_lake.ids import player_core, team_core
    from src.scout.snapshot import cached_universe

    u = cached_universe()
    if u is None or u.empty:
        print("A fotografia do Scout ainda não existe. Rode: python -m src.scout.snapshot")
        return
    q = player_core(a.nome)
    core = u["_core"].astype(str) if "_core" in u else u["nome"].map(player_core)
    hit = u[(core == q) | core.str.contains(q, regex=False) | u["nome"].astype(str).str.lower().str.contains(a.nome.lower(), regex=False)]
    if a.clube:
        hit = hit[hit["clube"].fillna("").map(lambda c: team_core(str(c)) == team_core(a.clube))]
    if hit.empty:
        print(f"'{a.nome}' não está no Scout. Para saber o porquê: python -m src.tools.onde_esta \"{a.nome}\"")
        return
    hit = hit.sort_values("minutos", ascending=False, na_position="last").head(8)
    for r in hit.to_dict("records"):
        print("\n".join(explain_row(r)))
        print()


if __name__ == "__main__":
    main()
