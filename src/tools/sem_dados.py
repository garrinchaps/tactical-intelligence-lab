"""Rodada 27r — quem do Scout está SEM idade, país ou valor de mercado, e POR QUÊ. Um por um, sem exceção.

    python -m src.tools.sem_dados                 # todos (resumo + arquivo completo)
    python -m src.tools.sem_dados --liga "Série B"
    python -m src.tools.sem_dados --clube Zenit
    python -m src.tools.sem_dados --nome Dodô

Para cada jogador sem algum desses dados, olha as três fontes de identidade e diz qual falhou:
  1. id da FotMob (os jogos dele vêm da FotMob? ou só da ESPN, sem id?);
  2. elenco inscrito da FotMob (o elenco do clube foi baixado? ele está nele pelo id ou pelo nome?);
  3. cadastro do Transfermarkt (há cadastro com esse nome? em que clube? quantos homônimos?).
Saída: resumo na tela + data/processed/sem_dados.csv + docs/SEM_DADOS.md. Nada é alterado no banco.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import pandas as pd

from src.data_lake.ids import player_core, team_core


def _qk(club: str) -> str:
    from src.scout.engine import _club_qkey

    return _club_qkey(team_core(str(club or "")))


def diagnose(u: pd.DataFrame, rosters: pd.DataFrame, tm: pd.DataFrame) -> pd.DataFrame:
    miss_age = pd.to_numeric(u.get("idade"), errors="coerce").isna()
    miss_nat = u.get("nacionalidade", pd.Series(None, index=u.index)).isna() | \
        u.get("nacionalidade", pd.Series("", index=u.index)).astype(str).str.strip().isin(["", "nan", "None", "—"])
    miss_val = pd.to_numeric(u.get("valor_mercado_eur"), errors="coerce").isna()
    m12 = pd.to_numeric(u.get("minutos_12m"), errors="coerce").fillna(0)
    sel = (miss_age | miss_nat | miss_val) & (m12 > 0)
    ro_ids = set(pd.to_numeric(rosters.get("player_id"), errors="coerce").dropna().astype(int)) if not rosters.empty else set()
    has_birth = set(pd.to_numeric(rosters.loc[rosters.get("birth", pd.Series(dtype=str)).notna(), "player_id"],
                                  errors="coerce").dropna().astype(int)) if not rosters.empty and "birth" in rosters else set()
    ro_clubs = set(rosters["team"].map(_qk)) if not rosters.empty else set()
    ro_keys = set((rosters["player_name"].map(lambda n: player_core(str(n))) + "|" + rosters["team"].map(_qk))) \
        if not rosters.empty and "player_name" in rosters else set()
    tm_core = tm["nome"].astype(str).map(player_core) if not tm.empty else pd.Series(dtype=str)
    tm_by = {}
    for c, r in zip(tm_core, tm.to_dict("records") if not tm.empty else []):
        tm_by.setdefault(c, []).append(r)
    rows = []
    for i in u.index[sel]:
        r = u.loc[i]
        name, club = str(r.get("nome") or ""), str(r.get("clube") or "")
        core, qk = player_core(name), _qk(club)
        fid = pd.to_numeric(r.get("fotmob_id"), errors="coerce")
        has_fid = pd.notna(fid)
        in_ro_id = has_fid and int(fid) in ro_ids
        in_ro_name = f"{core}|{qk}" in ro_keys
        club_ro = qk in ro_clubs
        cands = tm_by.get(core, [])
        tm_clubs = sorted({str(c.get("clube") or "—") for c in cands})
        same_club = [c for c in cands if _qk(c.get("clube")) == qk]
        reasons = []
        if in_ro_id and int(fid) in has_birth and miss_age[i]:
            reasons.append("ESTÁ no elenco da FotMob com nascimento, mas a ficha do Scout não aproveitou — refaça a "
                           "fotografia (passo 12 do atualizar_tudo) e, se continuar, me envie este caso")
        if not club_ro:
            reasons.append("elenco da FotMob deste clube não está baixado (rode o passo 6b do atualizar_tudo)")
        elif not (in_ro_id or in_ro_name):
            reasons.append("o elenco da FotMob do clube foi baixado, mas ele não está nele (saiu/empréstimo ou nome diferente)")
        if not has_fid:
            reasons.append("sem id da FotMob: os jogos dele vêm só da ESPN")
        if not cands:
            reasons.append("nenhum cadastro do Transfermarkt com esse nome (liga fora do dataset aberto ou nome diferente)")
        elif same_club and len(cands) == 1:
            reasons.append("há cadastro do Transfermarkt no MESMO clube e não juntou — me envie este caso")
        elif same_club:
            reasons.append(f"{len(cands)} cadastros com esse nome (homônimos); o do mesmo clube não foi confirmado")
        else:
            reasons.append(f"cadastro do Transfermarkt em outro clube: {', '.join(tm_clubs[:3])} (transferência/empréstimo "
                           f"ou outra pessoa)")
        rows.append({"jogador": name, "clube": club, "liga": r.get("clube_liga"), "minutos_12m": int(m12[i]),
                     "falta_idade": bool(miss_age[i]), "falta_pais": bool(miss_nat[i]), "falta_valor": bool(miss_val[i]),
                     "id_fotmob": bool(has_fid), "no_elenco_fotmob": bool(in_ro_id or in_ro_name),
                     "elenco_do_clube_baixado": bool(club_ro), "cadastros_tm_mesmo_nome": len(cands),
                     "motivo_principal": reasons[0], "motivos": " · ".join(reasons)})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--liga", default="")
    ap.add_argument("--clube", default="")
    ap.add_argument("--nome", default="")
    a = ap.parse_args()
    from src.data_hub.db import DataHubDB
    from src.scout import snapshot as S
    from src.squad import data as D

    data = S.load()
    u = data.get("universe") if isinstance(data, dict) else None
    if u is None or u.empty:
        print("Fotografia do Scout não encontrada — rode: python -m src.scout.snapshot")
        return
    if a.liga:
        u = u[u.get("clube_liga", pd.Series("", index=u.index)).astype(str).str.contains(a.liga, case=False, na=False)]
    if a.clube:
        u = u[u["clube"].astype(str).str.contains(a.clube, case=False, na=False)]
    if a.nome:
        u = u[u["nome"].astype(str).map(player_core).str.contains(player_core(a.nome), na=False)]
    db = DataHubDB()
    try:
        with db.connect() as conn:
            ro = pd.read_sql_query("SELECT player_id, name AS player_name, team, birth FROM fotmob_rosters", conn)
    except Exception:
        ro = pd.DataFrame(columns=["player_id", "player_name", "team", "birth"])
    print(f"Elencos da FotMob guardados: {ro['team'].nunique() if not ro.empty else 0} clubes, {len(ro):,} jogadores")
    if a.clube and not ro.empty:
        hit = sorted({t for t in ro["team"].dropna().astype(str) if a.clube.lower() in t.lower()})
        print(f"  clubes com '{a.clube}' no elenco FotMob: {', '.join(hit) or 'nenhum — o elenco deste clube não foi baixado'}")
    tm = D.table("tm_jogadores", ["nome", "clube", "nascimento", "valor_mercado_eur"])
    out = diagnose(u, ro, tm)
    print(f"Jogadores com minutos no ano: {int((pd.to_numeric(u.get('minutos_12m'), errors='coerce') > 0).sum()):,}")
    print(f"Sem idade, país ou valor: {len(out):,}\n")
    if out.empty:
        return
    c = Counter(out["motivo_principal"])
    print("Motivos (principal):")
    for k, v in c.most_common():
        print(f"  {v:>6}  {k}")
    print("\nLigas com mais casos:")
    for k, v in out["liga"].fillna("—").value_counts().head(15).items():
        print(f"  {v:>6}  {k}")
    Path("data/processed").mkdir(parents=True, exist_ok=True)
    out.to_csv("data/processed/sem_dados.csv", index=False, encoding="utf-8-sig")
    md = ["# Jogadores sem idade, país ou valor — e o motivo", "",
          f"Gerado por `python -m src.tools.sem_dados`. Total: {len(out):,}.", "", "## Motivos", ""]
    md += [f"- {v} — {k}" for k, v in c.most_common()]
    md += ["", "## Lista (primeiros 500)", "", "| Jogador | Clube | Liga | Min | Motivos |", "|---|---|---|---|---|"]
    md += [f"| {r.jogador} | {r.clube} | {r.liga or '—'} | {r.minutos_12m} | {r.motivos} |"
           for r in out.sort_values("minutos_12m", ascending=False).head(500).itertuples()]
    Path("docs").mkdir(exist_ok=True)
    Path("docs/SEM_DADOS.md").write_text("\n".join(md), encoding="utf-8")
    print("\nLista completa: data/processed/sem_dados.csv · resumo: docs/SEM_DADOS.md")
    if a.nome or a.clube:
        print()
        print(out[["jogador", "clube", "motivos"]].to_string(index=False))


if __name__ == "__main__":
    main()
