"""Entende pedidos de MERCADO/ELENCO em português e vira uma busca estruturada (sem modelo de linguagem).

Ex.: "Encontre três zagueiros para o Cruzeiro, com até 24 anos, que sejam melhores que as opções atuais em pelo menos
duas características defensivas, custem até 5 milhões de euros e tenham possibilidade realista de negociação" →
{clube: Cruzeiro, posicao: CB, quantidade: 3, idade_max: 24, preco_max_eur: 5e6, min_caracteristicas: 2,
 tipo_caracteristica: defensiva, realista: True}.
Perguntas de seguimento ("por que você recomendou o X?", "quem seria a alternativa mais barata?", "ele melhoraria o
time titular?", "qual dado comprova?", "e se não contratar?") usam o último resultado da conversa.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Iterable, Optional

from src.data_lake.ids import letters

NUM = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
       "nove": 9, "dez": 10}
POSITIONS = [  # (padrão, chave do raio-X)
    (r"goleir", "GK"), (r"lateral(?:es)?[ -]direit|lateral(?:es)? pela direita|ala direit", "RB"),
    (r"lateral(?:es)?[ -]esquerd|lateral(?:es)? pela esquerda|ala esquerd", "LB"),
    (r"zagueir|defensor(?:es)? centr|beque", "CB"), (r"volante|primeiro homem|cabeca de area", "DM"),
    (r"meia[ -]?central|meio[ -]campo|meio campista|meio-campista|segundo volante", "CM"),
    (r"meia[ -]?ofensiv|meia armador|armador|camisa 10|meia de criacao", "AM"),
    (r"ponta[ -]direit|extremo direit|ponta pela direita", "RW"),
    (r"ponta[ -]esquerd|extremo esquerd|ponta pela esquerda", "LW"),
    (r"centroavante|camisa 9|atacante|centro avante|homem de area", "ST"), (r"\bponta", "LW"),
    (r"\blateral", "RB"),
]
TRIGGERS = r"(contrat|reforc|precisa de|precisam de|sugir|sugest|indiqu|encontre|ache |procure|alvo|mercado|janela|" \
           r"raio[ -]?x|elenco do|elenco de|carencia|necessidade|quem comprar|quem trazer|trazer um|trazer uma)"
FOLLOW = {
    "porque_nao": r"(por que|porque|pq) (voce )?(nao|nem) (o|a|sugeriu|indicou|recomendou|citou|apareceu|entrou)|"
                  r"^\s*e (o|a) [a-z][a-z0-9 .'-]{2,40}\??\s*$|(serve|serviria|daria) (o|a) [a-z]",
    "porque": r"(por que|porque) (voce )?(recomend|sugeri|indic|escolh)|qual (dado|numero) (comprova|mostra|prova)",
    "barato": r"(alternativa|opcao) mais barat|mais barato|mais em conta",
    "titular": r"(melhoraria|melhora) (o )?time titular|seria titular|vira titular|entraria no time",
    "sem": r"(se|caso) (ele )?nao (for )?contratad|impacto (de|caso) nao contrat|e se nao contrat",
}


def fold(s: Any) -> str:
    s = unicodedata.normalize("NFKD", letters(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def is_recruitment(q: str) -> bool:
    f = fold(q)
    if not re.search(TRIGGERS, f):
        return False
    return any(re.search(p, f) for p, _ in POSITIONS) or bool(re.search(r"elenco|raio|carencia|necessidade|janela|"
                                                                       r"reforco|contrat", f))


REVERSE = r"(onde|em que clube|em qual clube|quais clubes|que clubes|para quais times|que times)\s.*" \
          r"(encaix|seria refor|serviria|jogaria|cabe|caberia)"


def is_reverse(q: str) -> bool:
    return bool(re.search(REVERSE, fold(q)))


def named_player(q: str) -> Optional[str]:
    """Nome citado em "por que não o Vitinho?", "e o Mauro Coronel?", "onde o Kaiki encaixaria?"."""
    f = fold(q)
    pats = [r"(?:por que|porque|pq) (?:voce )?(?:nao|nem) (?:sugeriu |indicou |recomendou |citou )?(?:o |a )?"
            r"([a-z][a-z0-9 .'-]{2,40}?)(?:\?|$| do | da | para | no | na )",
            r"^\s*e (?:o|a) ([a-z][a-z0-9 .'-]{2,40}?)\s*\??\s*$",
            r"(?:serve|serviria|daria) (?:o|a) ([a-z][a-z0-9 .'-]{2,40}?)(?:\?|$| para | no | na )",
            r"(?:onde|clube|clubes|times?) (?:o |a )?([a-z][a-z0-9 .'-]{2,40}?) (?:encaix|seria|serviria|jogaria|cabe)"]
    for p in pats:
        m = re.search(p, f)
        if m:
            name = m.group(1).strip(" .?")
            name = re.sub(r"^(o|a|que|quais|em que|em qual)\s+", "", name)
            if len(name) >= 3 and name not in ("time", "clube", "jogador", "lateral", "zagueiro"):
                # "do Botafogo" fica junto do nome para escolher o homônimo certo
                tail = re.search(re.escape(name) + r"\s+(do|da)\s+([a-z][a-z .'-]{2,30}?)(?:\?|$)", f)
                return name + (f" {tail.group(1)} {tail.group(2).strip()}" if tail else "")
    return None


def display_name(name: Optional[str]) -> Optional[str]:
    """'vitinho do botafogo' → 'Vitinho do Botafogo' (o nome vem sem acento da pergunta; só para mostrar)."""
    if not name:
        return name
    return " ".join(w if w in ("do", "da", "de", "dos", "das") else w[:1].upper() + w[1:] for w in name.split())


def followup_kind(q: str) -> Optional[str]:
    f = fold(q)
    for k, p in FOLLOW.items():
        if re.search(p, f):
            return k
    return None


def _amount(f: str) -> Optional[float]:
    m = re.search(r"ate\s*(?:€|eur|euros?)?\s*(\d+(?:[.,]\d+)?)\s*(mi|milh|m\b|mil\b)", f)
    if not m:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(mi|milh)\w*\s*(?:de )?(?:euros?|€)", f)
        if not m or not re.search(r"(ate|maximo|no maximo|custem|custar|custe|teto)", f):
            return None
    v = float(m.group(1).replace(",", "."))
    unit = m.group(2)
    return v * 1e3 if unit.startswith("mil") and not unit.startswith("milh") else v * 1e6


def parse(q: str, clubs: Iterable[str] = ()) -> Dict[str, Any]:
    f = fold(q)
    out: Dict[str, Any] = {"texto": q, "clube": None, "posicao": None, "quantidade": None, "idade_max": None,
                           "idade_min": None, "preco_max_eur": None, "min_caracteristicas": None,
                           "tipo_caracteristica": None, "realista": bool(re.search(r"realist|viavel|possivel", f)),
                           "potencial": bool(re.search(r"potencial|evolu|promessa|jovem|joven", f)),
                           "gratis": bool(re.search(r"de graca|gratis|fim de contrato|sem custo|livre", f)),
                           "modo": "posicao"}
    for p, key in POSITIONS:
        if re.search(p, f):
            out["posicao"] = key
            break
    if out["posicao"] is None:
        out["modo"] = "elenco"
    m = re.search(r"\b(\d{1,2}|" + "|".join(NUM) + r")\s+(?:bons?\s+|novos?\s+)?(goleir|zagueir|lateral|volante|meia|"
                  r"ponta|atacante|centroavante|jogador|nome|opc|reforc|alvo)", f)
    if m:
        w = m.group(1)
        out["quantidade"] = int(w) if w.isdigit() else NUM.get(w)
    m = re.search(r"(?:ate|no maximo|maximo de|menos de)\s*(\d{2})\s*anos", f) or re.search(r"sub[ -]?(\d{2})", f)
    if m:
        out["idade_max"] = float(m.group(1)) - (1 if "menos de" in m.group(0) else 0)
    m = re.search(r"(?:mais de|acima de|pelo menos)\s*(\d{2})\s*anos", f)
    if m:
        out["idade_min"] = float(m.group(1))
    out["preco_max_eur"] = _amount(f)
    m = re.search(r"(?:pelo menos|ao menos|no minimo)\s*(\d|" + "|".join(NUM) + r")\s*caracteristic", f)
    if m:
        w = m.group(1)
        out["min_caracteristicas"] = int(w) if w.isdigit() else NUM.get(w)
    if re.search(r"caracteristicas? defensiv|defensivamente|mais defensiv", f):
        out["tipo_caracteristica"] = "defensiva"
    elif re.search(r"caracteristicas? ofensiv|mais ofensiv", f):
        out["tipo_caracteristica"] = "ofensiva"
    out["clube"] = find_club(q, clubs)
    return out


REFINE_CUES = r"^\s*(e|agora|e se|e para|e pra|e com|e um|e uma|e o|e a|e os|e as|mesmo pedido|so que|mas)\b"
MERGE_KEYS = ("posicao", "quantidade", "idade_max", "idade_min", "preco_max_eur", "min_caracteristicas",
              "tipo_caracteristica")
FLAG_KEYS = ("realista", "potencial", "gratis")


def refine(q: str, last_pedido: Optional[Dict[str, Any]], clubs: Iterable[str] = ()) -> Optional[Dict[str, Any]]:
    """Rodada 34: pergunta curta de seguimento que MUDA um filtro do último pedido ("e para a lateral esquerda?",
    "e até 3 milhões?", "e com até 23 anos?", "e de graça?") vira o mesmo pedido com o filtro trocado — o clube e os
    outros filtros continuam. Devolve None quando não é isso (cita outro clube, é pergunta longa, não muda nada ou é
    um nome de jogador sem posição)."""
    if not last_pedido or not last_pedido.get("clube"):
        return None
    f = fold(q)
    if len(f.split()) > 14 or not re.search(REFINE_CUES, f):
        return None
    if find_club(q, clubs):                              # citou um clube: é pedido novo, não seguimento
        return None
    new = parse(q, ())
    changed = {k: new[k] for k in MERGE_KEYS if new.get(k) is not None}
    flags = {k: True for k in FLAG_KEYS if new.get(k)}
    if not changed and not flags:
        return None
    merged = {**last_pedido, **changed, **flags, "texto": q}
    if changed.get("posicao"):
        merged["modo"] = "posicao"
        if "quantidade" not in changed:
            merged["quantidade"] = None
    if merged == {**last_pedido, "texto": q}:
        return None
    merged["refinado_de"] = {k: last_pedido.get(k) for k in list(changed) + list(flags)}
    return merged


def formation_of(q: str) -> Optional[str]:
    """Rodada 34: formação citada na pergunta ("e se eu mudar para 4-2-3-1?", "jogando no 3-5-2") — só as que o
    laboratório conhece (src/squad/formations.FORMATIONS)."""
    from src.squad.formations import FORMATIONS

    for m in re.finditer(r"(?<!\d)(\d(?:\s*-\s*\d){2,4})(?!\d)", str(q or "")):
        f = re.sub(r"\s+", "", m.group(1))
        if f in FORMATIONS:
            return f
    return None


def find_club(q: str, clubs: Iterable[str]) -> Optional[str]:
    """Clube citado: o nome mais longo da lista que aparece inteiro na pergunta (sem acento)."""
    f = " " + fold(q) + " "
    try:
        from src.data_lake.ids import team_core
    except Exception:                                    # pragma: no cover
        team_core = fold
    # nome EXATO vence o núcleo ("Barcelona" × "Barcelona SC"); depois o trecho mais longo; no empate, o primeiro da
    # lista (o provedor ordena do clube mais forte para o mais fraco)
    best, best_key = None, (0, 0)
    for c in clubs:
        for exact, fc in ((1, fold(c)), (0, fold(team_core(str(c))))):
            key = (len(fc), exact)
            if len(fc) >= 3 and key > best_key and re.search(r"[^a-z0-9]" + re.escape(fc) + r"[^a-z0-9]", f):
                best, best_key = c, key
    return best


DEFENSIVE = ["desarme", "leitura", "protecao", "contencao"]
OFFENSIVE = ["finalizacao", "criacao", "drible", "progressao", "presenca", "cruzamento"]
