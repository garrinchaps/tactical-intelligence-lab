"""Rodada 30 — INTELIGÊNCIA DE MERCADO com proveniência: cada informação diz de onde veio, quando e quão confiável é.

Três origens, nunca misturadas:

1. **Cadastro (Transfermarkt, conjunto aberto transfermarkt-datasets)** — fim de contrato (`fim_contrato`) e
   transferências registradas (`tm_transferencias`). Status `cadastro`: dado publicado numa base, com a data da
   fotografia; NÃO é tempo real (o conjunto é atualizado ~1×/semana).
2. **Jogos** — quem deixou de jogar, quem joga por outro clube depois (escalações). Status `observado`.
3. **Registro manual** (tabela `til_market_notes`) — o que o usuário (ou um analista) informa: renovação, saída,
   interesse, dívida/transfer ban do clube, ídolo de rival… Status escolhido por quem registra:
   `oficial` (comunicado do clube/federação) · `confirmado` (fonte confiável) · `reportado` (imprensa) · `rumor` ·
   `informado` (dito pelo usuário, sem fonte conferida). O histórico nunca é apagado: uma nota nova sobre o mesmo
   assunto SUBSTITUI a anterior (que fica guardada como "substituída").

Não existe aqui monitor de transferências "em tempo real": não há fonte aberta e licenciada para isso. A tela diz a
idade de cada informação. Nada é inventado: sem nota e sem cadastro, o campo fica "sem informação".

As notas-semente (`SEED_NOTES`) são as afirmações que o usuário fez na conversa de 24/12/2026 — entram como
`informado` (não conferido em fonte), com a data, e podem ser apagadas/substituídas na tela.
"""

from __future__ import annotations

import datetime as _dt
import json
import unicodedata
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

from src.data_lake.ids import letters

STATUS = {
    "oficial": ("🟢 oficial", 1.0, "comunicado do clube, da liga ou da federação"),
    "confirmado": ("🟢 confirmado", .9, "fonte confiável conferida"),
    "cadastro": ("🔵 cadastro", .75, "base pública (Transfermarkt, conjunto aberto) — não é tempo real"),
    "observado": ("🔵 observado nos jogos", .7, "escalações e minutos da base"),
    "reportado": ("🟡 reportado", .5, "imprensa, sem confirmação oficial"),
    "informado": ("🟠 informado por você", .45, "dito pelo usuário, sem fonte conferida pelo laboratório"),
    "rumor": ("🔴 rumor", .2, "boato — nunca vira fato"),
}
# tipos de nota sobre JOGADOR e sobre CLUBE
PLAYER_KINDS = {
    "renovou": "renovou contrato", "vai_sair": "deve sair", "quer_sair": "quer sair do clube",
    "fim_contrato": "contrato termina", "emprestado": "emprestado", "disponivel": "disponível no mercado",
    "lesao_longa": "lesão longa", "idolo_rival": "ídolo/identificado com um clube", "interesse": "interesse de clube",
    "sem_espaco": "sem espaço no elenco", "outro": "outro",
}
CLUB_KINDS = {
    "financas_restritas": "finanças restritas (dívidas, salários atrasados)",
    "transfer_ban": "proibido de registrar jogadores (transfer ban)",
    "financas_fortes": "capacidade de investimento alta",
    "verba": "verba informada para a janela", "treinador": "troca de treinador", "outro": "outro",
}
NOTES_DDL = ("CREATE TABLE IF NOT EXISTS til_market_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, alvo TEXT, "
             "nome TEXT, clube TEXT, tipo TEXT, status TEXT, texto TEXT, ate TEXT, valor_eur REAL, outro_clube TEXT, "
             "fonte TEXT, registrado_em TEXT, substituida_por INTEGER)")

USER_SAID = "conversa com o usuário em 24/12/2026"
# Afirmações do usuário (rodada 30). Ficam como "informado": o laboratório NÃO conferiu em fonte.
SEED_NOTES: List[Dict[str, Any]] = [
    {"alvo": "clube", "clube": "Corinthians", "tipo": "financas_restritas",
     "texto": "Dívidas, salários atrasados e transfer bans: próxima janela sem grandes contratações (prioridade a "
              "agentes livres e jogadores de poucos milhões)."},
    {"alvo": "clube", "clube": "Corinthians", "tipo": "transfer_ban", "texto": "Transfer bans relatados pelo usuário."},
    {"alvo": "clube", "clube": "Palmeiras", "tipo": "financas_fortes",
     "texto": "Mesmo com o fim das bets, consegue fazer uma ou outra contratação de ~€ 20 mi.", "valor_eur": 20e6},
    {"alvo": "jogador", "nome": "Fagner", "clube": "Cruzeiro", "tipo": "vai_sair",
     "texto": "Deve sair no fim do contrato."},
    {"alvo": "jogador", "nome": "William", "clube": "Cruzeiro", "tipo": "renovou", "ate": "2027-12-31",
     "texto": "Renovou e fica para 2027 (vem de temporada abaixo, sobretudo defensiva e nos jogos grandes)."},
    {"alvo": "jogador", "nome": "Kauã Moraes", "clube": "Cruzeiro", "tipo": "outro",
     "texto": "Fica; jovem de grande potencial, ainda sem nível de titular (opção de elenco)."},
    {"alvo": "jogador", "nome": "Jonathan Jesus", "clube": "Cruzeiro", "tipo": "vai_sair",
     "texto": "Pode sair (único zagueiro de alto potencial do elenco)."},
    {"alvo": "jogador", "nome": "Vitinho", "clube": "Botafogo", "tipo": "quer_sair",
     "texto": "Quer sair do Botafogo; já jogou no Cruzeiro (cenário favorável para o Cruzeiro)."},
    {"alvo": "jogador", "nome": "Guilherme Arana", "clube": "Atlético-MG", "tipo": "idolo_rival",
     "outro_clube": "Atlético-MG", "texto": "Ídolo do Atlético-MG — não sugerir ao Cruzeiro (maior rival)."},
    {"alvo": "jogador", "nome": "Joaquim", "clube": "Tigres", "tipo": "fim_contrato",
     "texto": "Zagueiro brasileiro em fim de contrato no México; pode voltar ao Brasil sem custo de transferência."},
    {"alvo": "jogador", "nome": "Dodô", "clube": "Fiorentina", "tipo": "fim_contrato",
     "texto": "Lateral-direito em fim de contrato (oportunidade sem taxa)."},
]


def _fold(s: Any) -> str:
    s = unicodedata.normalize("NFKD", letters(s)).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in s).split())


def _today() -> _dt.date:
    return _dt.date.today()


# ───────────────────────────── registro manual (SQLite) ─────────────────────────────
def ensure(db) -> None:
    with db.connect() as conn:
        conn.execute(NOTES_DDL)


def add_note(db, note: Dict[str, Any]) -> int:
    """Grava uma nota (valida tipo/status). Nota nova sobre o mesmo jogador+clube+tipo substitui a anterior."""
    alvo = note.get("alvo") or ("jogador" if note.get("nome") else "clube")
    tipo = note.get("tipo") or "outro"
    kinds = PLAYER_KINDS if alvo == "jogador" else CLUB_KINDS
    if tipo not in kinds:
        raise ValueError(f"tipo desconhecido: {tipo}")
    status = note.get("status") or "informado"
    if status not in STATUS or status in ("cadastro", "observado"):
        raise ValueError(f"status inválido para nota manual: {status}")
    if alvo == "jogador" and not str(note.get("nome") or "").strip():
        raise ValueError("nota de jogador sem nome")
    if not str(note.get("clube") or "").strip():
        raise ValueError("nota sem clube")
    ensure(db)
    now = note.get("registrado_em") or _dt.datetime.now().isoformat(timespec="seconds")
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO til_market_notes (alvo, nome, clube, tipo, status, texto, ate, valor_eur, outro_clube, fonte, "
            "registrado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (alvo, note.get("nome"), note.get("clube"), tipo, status, note.get("texto") or "", note.get("ate"),
             note.get("valor_eur"), note.get("outro_clube"), note.get("fonte") or "", now))
        new_id = int(cur.lastrowid)
        conn.execute("UPDATE til_market_notes SET substituida_por = ? WHERE id <> ? AND substituida_por IS NULL "
                     "AND alvo = ? AND tipo = ? AND COALESCE(nome,'') = COALESCE(?,'') AND clube = ?",
                     (new_id, new_id, alvo, tipo, note.get("nome"), note.get("clube")))
    return new_id


def seed(db) -> int:
    """Grava as notas-semente uma vez (só se ainda não existir nenhuma nota com a mesma origem)."""
    ensure(db)
    with db.connect() as conn:
        n = conn.execute("SELECT COUNT(*) FROM til_market_notes WHERE fonte = ?", (USER_SAID,)).fetchone()[0]
    if n:
        return 0
    for s in SEED_NOTES:
        add_note(db, {**s, "status": "informado", "fonte": USER_SAID, "registrado_em": "2026-12-24T12:00:00"})
    return len(SEED_NOTES)


def remove_note(db, note_id: int) -> None:
    """Retira uma nota (marca como substituída por 0 — o histórico continua guardado)."""
    ensure(db)
    with db.connect() as conn:
        conn.execute("UPDATE til_market_notes SET substituida_por = 0 WHERE id = ?", (int(note_id),))


def notes(db=None, rows: Optional[Iterable[Dict[str, Any]]] = None, history: bool = False) -> List[Dict[str, Any]]:
    """Notas vigentes (ou todas, com `history=True`). `rows` permite testar sem banco."""
    if rows is None:
        if db is None:
            return []
        try:
            ensure(db)
            with db.connect() as conn:
                cur = conn.execute("SELECT * FROM til_market_notes ORDER BY id")
                cols = [c[0] for c in cur.description]
                rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        except Exception:
            return []
    out = []
    for r in rows:
        r = dict(r)
        if not history and r.get("substituida_por") is not None:
            continue
        lab, conf, why = STATUS.get(r.get("status") or "informado", STATUS["informado"])
        r["status_rotulo"], r["confiabilidade"], r["status_explica"] = lab, conf, why
        out.append(r)
    return out


def _club_match(a: Any, b: Any) -> bool:
    from src.data_lake.ids import team_core

    try:
        return bool(a) and bool(b) and team_core(str(a)) == team_core(str(b))
    except Exception:
        return _fold(a) == _fold(b)


def _name_match(a: Any, b: Any) -> bool:
    fa, fb = _fold(a), _fold(b)
    if not fa or not fb:
        return False
    if fa == fb:
        return True
    ta, tb = fa.split(), fb.split()
    # "William" casa com "William Silva" só quando o nome curto é uma palavra inteira do outro
    return (len(ta) == 1 and ta[0] in tb) or (len(tb) == 1 and tb[0] in ta)


def player_notes(all_notes: List[Dict[str, Any]], name: Any, club: Any = None) -> List[Dict[str, Any]]:
    return [n for n in all_notes if n.get("alvo") == "jogador" and _name_match(n.get("nome"), name)
            and (club is None or _club_match(n.get("clube"), club))]


def club_notes(all_notes: List[Dict[str, Any]], club: Any) -> List[Dict[str, Any]]:
    return [n for n in all_notes if n.get("alvo") == "clube" and _club_match(n.get("clube"), club)]


# ───────────────────────────── contrato (cadastro + notas) ─────────────────────────────
def contract_status(row: Dict[str, Any], all_notes: List[Dict[str, Any]], club: Any = None,
                    today: Optional[_dt.date] = None) -> Dict[str, Any]:
    """Situação contratual de UM atleta. A nota manual mais confiável vence o cadastro; o cadastro diz a data.

    Devolve `situacao` ∈ {fica, sai, incerto, sem_informacao}, `meses`, `fonte`, `status` e o texto."""
    today = today or _today()
    end = pd.to_datetime(row.get("fim_contrato"), errors="coerce")
    months = None if pd.isna(end) else round((end.date() - today).days / 30.44, 1)
    mine = sorted(player_notes(all_notes, row.get("nome"), club if club is not None else row.get("clube")),
                  key=lambda n: -n["confiabilidade"])
    for n in mine:
        t = n.get("tipo")
        if t == "renovou":
            ate = pd.to_datetime(n.get("ate"), errors="coerce")
            return {"situacao": "fica", "meses": None if pd.isna(ate) else round((ate.date() - today).days / 30.44, 1),
                    "fonte": n.get("fonte") or "registro manual", "status": n["status_rotulo"],
                    "texto": "renovou" + ("" if pd.isna(ate) else f" até {ate.year}") + f" ({n['status_rotulo']})"}
        if t in ("vai_sair", "quer_sair", "fim_contrato", "disponivel"):
            return {"situacao": "sai" if t == "vai_sair" else "incerto", "meses": months,
                    "fonte": n.get("fonte") or "registro manual", "status": n["status_rotulo"],
                    "texto": PLAYER_KINDS[t] + f" ({n['status_rotulo']})"}
    if months is None:
        return {"situacao": "sem_informacao", "meses": None, "fonte": None, "status": None,
                "texto": str(row.get("contrato_obs") or "") or "contrato sem data na base"}
    lab = STATUS["cadastro"][0]
    if months <= 0:
        return {"situacao": "incerto", "meses": months, "fonte": "Transfermarkt (cadastro)", "status": lab,
                "texto": f"contrato venceu no cadastro ({end.date():%m/%Y}) — confira se renovou ({lab})"}
    if months <= 7:
        return {"situacao": "incerto", "meses": months, "fonte": "Transfermarkt (cadastro)", "status": lab,
                "texto": f"contrato até {end.date():%m/%Y} — termina na próxima janela ({lab})"}
    return {"situacao": "fica", "meses": months, "fonte": "Transfermarkt (cadastro)", "status": lab,
            "texto": f"contrato até {end.date():%m/%Y} ({lab})"}


# ───────────────────────────── finanças do clube ─────────────────────────────
FINANCE_LEVELS = {
    "restrita": ("restrita", .25, "prioridade a agentes livres, empréstimos e jogadores baratos"),
    "normal": ("normal", 1.0, "pela verba estimada do laboratório"),
    "forte": ("forte", 1.0, "pode fazer uma ou outra contratação grande"),
}


def club_finance(club: Any, buyer: Optional[Dict[str, Any]], all_notes: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Capacidade da janela: verba estimada pelo histórico de compras (`buyer['orcamento_proxy_eur']`) ajustada pelo
    registro manual. Restrita → teto de 25% da verba estimada (ou € 2 mi) e só 1 contratação acima de € 1 mi;
    forte → libera uma ou duas no valor informado."""
    base = pd.to_numeric((buyer or {}).get("orcamento_proxy_eur"), errors="coerce")
    base = None if pd.isna(base) or base <= 0 else float(base)
    cn = club_notes(all_notes, club)
    kinds = {n["tipo"]: n for n in cn}
    level, why, big = "normal", [], None
    if "transfer_ban" in kinds or "financas_restritas" in kinds:
        level = "restrita"
        for k in ("transfer_ban", "financas_restritas"):
            if k in kinds:
                why.append(f"{CLUB_KINDS[k]} ({kinds[k]['status_rotulo']}): {kinds[k].get('texto') or ''}".strip())
    elif "financas_fortes" in kinds:
        level = "forte"
        n = kinds["financas_fortes"]
        big = pd.to_numeric(n.get("valor_eur"), errors="coerce")
        big = None if pd.isna(big) else float(big)
        why.append(f"{CLUB_KINDS['financas_fortes']} ({n['status_rotulo']}): {n.get('texto') or ''}".strip())
    if "verba" in kinds:
        v = pd.to_numeric(kinds["verba"].get("valor_eur"), errors="coerce")
        if pd.notna(v):
            base = float(v)
            why.append(f"verba informada: € {v / 1e6:.1f} mi ({kinds['verba']['status_rotulo']})")
    if level == "restrita":
        cap = min(base * .25, 3e6) if base else 2e6
        typical = cap
    elif level == "forte":
        typical = base
        cap = max(big or 0, base or 0) or None
    else:
        typical = base
        cap = base * 1.2 if base else None
    src = "estimada pelo laboratório (maiores compras dos últimos 5 anos e valor do time titular)" if base else \
        "sem compras nem valor do elenco na base: verba DESCONHECIDA (não corta por preço)"
    return {"nivel": level, "rotulo": FINANCE_LEVELS[level][0], "explica": FINANCE_LEVELS[level][2],
            "verba_base_eur": base, "teto_eur": cap, "tipica_eur": typical, "grande_eur": big,
            "max_grandes": 0 if level == "restrita" else 2 if level == "forte" else 1,
            "fonte_verba": src, "motivos": why}


def recent_transfers(transfers: Optional[pd.DataFrame], club_ids: Iterable[Any] = (), days: int = 400,
                     today: Optional[_dt.date] = None) -> pd.DataFrame:
    """Transferências registradas (cadastro Transfermarkt) de/para o clube, mais recentes primeiro."""
    if transfers is None or transfers.empty:
        return pd.DataFrame()
    today = today or _today()
    t = transfers.copy()
    t["data"] = pd.to_datetime(t.get("data"), errors="coerce")
    ids = {str(x) for x in club_ids if x is not None}
    if ids:
        mask = t.get("para_clube_id", pd.Series("", index=t.index)).astype(str).isin(ids) | \
            t.get("de_clube_id", pd.Series("", index=t.index)).astype(str).isin(ids)
        t = t[mask]
    t = t[t["data"].notna() & (t["data"] >= pd.Timestamp(today) - pd.Timedelta(days=days))]
    t["status"] = STATUS["cadastro"][0]
    return t.sort_values("data", ascending=False)


def to_json(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)
