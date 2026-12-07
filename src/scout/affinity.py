"""SCOUT-AFFINITY-001 (rodada 28i) — fricção institucional por rivalidade, explicável.

Pedido do mandato da Mesa: tirar um jogador do Corinthians para o Palmeiras não é como tirar do Santos — a rivalidade
pesa (diretoria, torcida, ambiente). E um jogador do Corinthians indo para o Coritiba não tem fricção, a não ser que
ele tenha história no Athletico-PR (rival do Coritiba).

Como é calculado (regra explicável, não modelo treinado):

* **direta**: o clube atual do jogador é rival do comprador → fricção = intensidade da rivalidade (0–1);
* **passado**: ele já jogou por um rival do comprador → 40% da intensidade (história conta menos que o vínculo atual);
* **volta**: ele já jogou pelo próprio comprador → −0,15 (retorno costuma ser mais aceito);
* a maior fricção vale (não soma direta + passado), depois o desconto da volta.

Origem e justificativa dos pesos (rodada 28j, pedido de revisão do ChatGPT; detalhes em docs/SCOUT_RIVALIDADE.md):

* **intensidades** — escala EDITORIAL do laboratório em três faixas, escolhidas a partir do conhecimento público de
  futebol (clássicos estaduais/da cidade, dérbis nacionais), sem fonte numérica: ≈ 0,9–0,95 = clássico de maior tensão
  (Palmeiras × Corinthians, Gre-Nal, Fla-Flu, Atletiba, Boca × River); ≈ 0,7–0,85 = rivalidade forte mas menos
  carregada; ≈ 0,5–0,6 = rivalidade regional ou histórica menor (Palmeiras × Santos). São HIPÓTESES de trabalho;
  mudam por decisão do dono, não por ajuste automático;
* **40% para o passado** — vínculo antigo pesa menos que o atual; o número é uma escolha declarada, não estimado;
* **−0,15 na volta** — retorno ao clube formador/antigo costuma ser mais aceito; escolha declarada;
* **efeito na viabilidade** — desconto de até 30 pontos (de 100), SEM teto e SEM veto: o nome nunca some.

Não há base pública de transferências entre rivais para calibrar uma PROBABILIDADE — por isso o resultado é um
ÍNDICE com os fatores e a incerteza escritos, nunca "x% de chance".
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Optional, Tuple

# id do clube → grafias (comparadas sem acento, minúsculas, sem pontuação; casa a grafia inteira ou como palavras)
CLUBS: Dict[str, Tuple[str, ...]] = {
    "palmeiras": ("palmeiras", "se palmeiras", "sociedade esportiva palmeiras"),
    "corinthians": ("corinthians", "sc corinthians paulista", "sport club corinthians paulista"),
    "sao_paulo": ("sao paulo", "sao paulo fc", "sao paulo futebol clube"),
    "santos": ("santos", "santos fc", "santos futebol clube"),
    "flamengo": ("flamengo", "cr flamengo", "clube de regatas do flamengo"),
    "fluminense": ("fluminense", "fluminense fc", "fluminense football club"),
    "vasco": ("vasco", "vasco da gama", "vasco gama", "cr vasco da gama", "club de regatas vasco da gama"),
    "botafogo": ("botafogo", "botafogo fr", "botafogo rj", "botafogo de futebol e regatas"),
    "gremio": ("gremio", "gremio fbpa", "gremio foot ball porto alegrense"),
    "internacional": ("internacional", "sc internacional", "sport club internacional", "inter porto alegre"),
    "cruzeiro": ("cruzeiro", "cruzeiro ec", "cruzeiro esporte clube"),
    "atletico_mg": ("atletico mg", "atletico mineiro", "clube atletico mineiro", "atletico-mg"),
    "athletico_pr": ("athletico", "athletico pr", "athletico paranaense", "atletico paranaense", "atletico pr",
                     "club athletico paranaense"),
    "coritiba": ("coritiba", "coritiba fc", "coritiba foot ball club"),
    "parana": ("parana clube", "parana"),
    "bahia": ("bahia", "ec bahia", "esporte clube bahia"),
    "vitoria": ("vitoria", "ec vitoria", "esporte clube vitoria"),
    "sport": ("sport", "sport recife", "sport club do recife"),
    "nautico": ("nautico", "clube nautico capibaribe"),
    "santa_cruz": ("santa cruz", "santa cruz fc"),
    "ceara": ("ceara", "ceara sc", "ceara sporting club"),
    "fortaleza": ("fortaleza", "fortaleza ec", "fortaleza esporte clube"),
    "goias": ("goias", "goias ec"),
    "vila_nova": ("vila nova", "vila nova fc"),
    "atletico_go": ("atletico go", "atletico goianiense", "atletico-go"),
    "avai": ("avai", "avai fc"),
    "figueirense": ("figueirense", "figueirense fc"),
    "remo": ("remo", "clube do remo"),
    "paysandu": ("paysandu", "paysandu sc"),
    "ponte_preta": ("ponte preta", "aa ponte preta"),
    "guarani": ("guarani", "guarani fc"),
    "juventude": ("juventude", "ec juventude"),
    "caxias": ("caxias", "sociedade esportiva e recreativa caxias do sul"),
    "america_mg": ("america mg", "america mineiro", "america-mg"),
    "crb": ("crb", "clube de regatas brasil"),
    "csa": ("csa", "centro sportivo alagoano"),
    "abc": ("abc", "abc fc"),
    "america_rn": ("america rn", "america-rn"),
    "boca": ("boca juniors", "ca boca juniors", "boca"),
    "river": ("river plate", "ca river plate"),
    "racing": ("racing club", "racing"),
    "independiente": ("independiente", "ca independiente"),
    "san_lorenzo": ("san lorenzo", "ca san lorenzo"),
    "huracan": ("huracan", "ca huracan"),
    "rosario_central": ("rosario central",),
    "newells": ("newell s old boys", "newells old boys", "newells"),
    "penarol": ("penarol", "ca penarol"),
    "nacional_uru": ("club nacional de football", "nacional montevideo"),
    "colo_colo": ("colo colo", "colo-colo"),
    "u_chile": ("universidad de chile", "u de chile"),
    "real_madrid": ("real madrid", "real madrid cf"),
    "barcelona": ("barcelona", "fc barcelona"),
    "atletico_madrid": ("atletico madrid", "atletico de madrid", "club atletico de madrid"),
    "espanyol": ("espanyol", "rcd espanyol", "rcd espanyol de barcelona"),
    "sevilla": ("sevilla", "sevilla fc"),
    "betis": ("real betis", "betis", "real betis balompie"),
    "athletic": ("athletic club", "athletic bilbao"),
    "real_sociedad": ("real sociedad",),
    "inter": ("internazionale", "inter milan", "fc internazionale milano"),
    "milan": ("milan", "ac milan"),
    "juventus": ("juventus", "juventus fc"),
    "torino": ("torino", "torino fc"),
    "roma": ("roma", "as roma"),
    "lazio": ("lazio", "ss lazio"),
    "napoli": ("napoli", "ssc napoli"),
    "genoa": ("genoa", "genoa cfc"),
    "sampdoria": ("sampdoria", "uc sampdoria"),
    "arsenal": ("arsenal", "arsenal fc"),
    "tottenham": ("tottenham", "tottenham hotspur"),
    "liverpool": ("liverpool", "liverpool fc"),
    "everton": ("everton", "everton fc"),
    "man_utd": ("manchester united", "man utd", "man united"),
    "man_city": ("manchester city", "man city"),
    "chelsea": ("chelsea", "chelsea fc"),
    "benfica": ("benfica", "sl benfica"),
    "sporting": ("sporting cp", "sporting", "sporting clube de portugal", "sporting lisbon"),
    "porto": ("porto", "fc porto"),
    "galatasaray": ("galatasaray",),
    "fenerbahce": ("fenerbahce",),
    "besiktas": ("besiktas",),
    "ajax": ("ajax", "afc ajax"),
    "feyenoord": ("feyenoord",),
    "psv": ("psv", "psv eindhoven"),
    "dortmund": ("borussia dortmund", "dortmund", "bvb"),
    "schalke": ("schalke 04", "schalke", "fc schalke 04"),
    "bayern": ("bayern munich", "bayern munchen", "fc bayern munchen", "bayern"),
    "celtic": ("celtic", "celtic fc"),
    "rangers": ("rangers", "rangers fc"),
    "psg": ("paris saint germain", "psg", "paris sg"),
    "marseille": ("marseille", "olympique marseille", "olympique de marseille"),
    "lyon": ("lyon", "olympique lyonnais"),
    "saint_etienne": ("saint etienne", "as saint etienne"),
}

# (clube A, clube B, intensidade 0–1, nome do clássico)
RIVALRIES: List[Tuple[str, str, float, str]] = [
    ("palmeiras", "corinthians", .95, "Derby Paulista"), ("palmeiras", "sao_paulo", .75, "Choque-Rei"),
    ("palmeiras", "santos", .5, "Clássico da Saudade"), ("corinthians", "sao_paulo", .8, "Majestoso"),
    ("corinthians", "santos", .6, "Clássico Alvinegro"), ("sao_paulo", "santos", .5, "San-São"),
    ("flamengo", "fluminense", .85, "Fla-Flu"), ("flamengo", "vasco", .9, "Clássico dos Milhões"),
    ("flamengo", "botafogo", .7, "Clássico da Rivalidade"), ("fluminense", "vasco", .7, "Clássico dos Gigantes"),
    ("botafogo", "fluminense", .6, "Clássico Vovô"), ("botafogo", "vasco", .65, "Clássico da Amizade"),
    ("gremio", "internacional", .95, "Gre-Nal"), ("cruzeiro", "atletico_mg", .95, "Clássico Mineiro"),
    ("cruzeiro", "america_mg", .45, "Clássico das Multidões menor"), ("atletico_mg", "america_mg", .45, "Clássico Mineiro menor"),
    ("athletico_pr", "coritiba", .95, "Atletiba"), ("coritiba", "parana", .6, "Paratiba"),
    ("athletico_pr", "parana", .5, "Paranaense"),
    ("bahia", "vitoria", .9, "Ba-Vi"), ("sport", "nautico", .85, "Clássico dos Clássicos"),
    ("sport", "santa_cruz", .8, "Clássico das Multidões"), ("nautico", "santa_cruz", .75, "Clássico das Emoções"),
    ("ceara", "fortaleza", .9, "Clássico-Rei"), ("goias", "vila_nova", .8, "Clássico goiano"),
    ("goias", "atletico_go", .7, "Clássico goiano"), ("avai", "figueirense", .85, "Clássico da Ilha"),
    ("remo", "paysandu", .95, "Re-Pa"), ("ponte_preta", "guarani", .9, "Dérbi Campineiro"),
    ("juventude", "caxias", .7, "Ca-Ju"), ("crb", "csa", .85, "Clássico das Multidões alagoano"),
    ("abc", "america_rn", .8, "Clássico-Rei potiguar"),
    ("boca", "river", .98, "Superclásico"), ("racing", "independiente", .9, "Clásico de Avellaneda"),
    ("san_lorenzo", "huracan", .85, "Clásico de Boedo"), ("rosario_central", "newells", .95, "Clásico rosarino"),
    ("penarol", "nacional_uru", .95, "Clásico uruguayo"), ("colo_colo", "u_chile", .9, "Superclásico chileno"),
    ("real_madrid", "barcelona", .95, "El Clásico"), ("real_madrid", "atletico_madrid", .8, "Derbi madrileño"),
    ("barcelona", "espanyol", .75, "Derbi barceloní"), ("sevilla", "betis", .9, "Derbi sevillano"),
    ("athletic", "real_sociedad", .7, "Derbi vasco"),
    ("inter", "milan", .85, "Derby della Madonnina"), ("juventus", "torino", .75, "Derby della Mole"),
    ("juventus", "inter", .75, "Derby d'Italia"), ("roma", "lazio", .95, "Derby della Capitale"),
    ("genoa", "sampdoria", .85, "Derby della Lanterna"), ("napoli", "juventus", .6, "Napoli × Juventus"),
    ("arsenal", "tottenham", .9, "North London Derby"), ("liverpool", "everton", .85, "Merseyside Derby"),
    ("liverpool", "man_utd", .85, "North West Derby"), ("man_utd", "man_city", .8, "Manchester Derby"),
    ("chelsea", "tottenham", .6, "Londres"),
    ("benfica", "sporting", .9, "Derby de Lisboa"), ("porto", "benfica", .85, "O Clássico"),
    ("porto", "sporting", .7, "Clássico"),
    ("galatasaray", "fenerbahce", .95, "Kıtalararası Derbi"), ("besiktas", "fenerbahce", .8, "Derbi de Istambul"),
    ("galatasaray", "besiktas", .8, "Derbi de Istambul"),
    ("ajax", "feyenoord", .9, "De Klassieker"), ("ajax", "psv", .6, "Ajax × PSV"),
    ("dortmund", "schalke", .9, "Revierderby"), ("bayern", "dortmund", .5, "Der Klassiker"),
    ("celtic", "rangers", .98, "Old Firm"), ("psg", "marseille", .9, "Le Classique"),
    ("lyon", "saint_etienne", .9, "Derby du Rhône"),
]

PAST_SHARE = .4          # rival onde jogou no PASSADO pesa 40% da rivalidade
RETURN_BONUS = .15       # já jogou pelo comprador: volta costuma ser mais aceita


def _fold(s: Any) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


@lru_cache(maxsize=1)
def _alias_index() -> List[Tuple[str, str]]:
    pairs = [(_fold(a), cid) for cid, names in CLUBS.items() for a in names]
    return sorted(pairs, key=lambda p: -len(p[0]))          # a grafia mais longa primeiro (Atlético Mineiro × Atlético)


@lru_cache(maxsize=4096)
def resolve(name: Any) -> Optional[str]:
    """Nome do clube (qualquer fonte) → id da tabela de rivalidades, ou None. Grafia inteira primeiro; depois uma
    grafia de 2+ palavras contida no nome. Grafia de 1 palavra só casa com o nome inteiro (evita 'Nacional' = Atlético
    Nacional, 'Sport' = Sporting, 'Inter' = Inter Miami)."""
    f = _fold(name)
    if not f:
        return None
    for alias, cid in _alias_index():
        if f == alias:
            return cid
    padded = f" {f} "
    for alias, cid in _alias_index():
        if " " in alias and f" {alias} " in padded:
            return cid
    return None


@lru_cache(maxsize=1)
def _rival_map() -> Dict[Tuple[str, str], Tuple[float, str]]:
    out: Dict[Tuple[str, str], Tuple[float, str]] = {}
    for a, b, w, nm in RIVALRIES:
        out[(a, b)] = out[(b, a)] = (w, nm)
    return out


def _label(cid: str, raw: Dict[str, str]) -> str:
    return raw.get(cid) or cid.replace("_", " ").title()


def friction(player_club: Any, buyer_club: Any, past_clubs: Iterable[Any] = ()) -> Dict[str, Any]:
    """Índice de fricção 0–1 (e afinidade 0–100) com os fatores escritos. Clube desconhecido = 'sem dado', nunca 0."""
    raw: Dict[str, str] = {}
    buyer = resolve(buyer_club)
    if buyer:
        raw[buyer] = str(buyer_club)
    if not buyer:
        return {"friccao": None, "afinidade": None, "nivel": "sem dado", "fatores": [],
                "incerteza": "clube comprador fora da tabela de rivalidades do laboratório: fricção não avaliada"}
    current = resolve(player_club)
    if current:
        raw[current] = str(player_club)
    rivals = _rival_map()
    factors: List[str] = []
    direct = 0.0
    if current and current != buyer and (current, buyer) in rivals:
        w, nm = rivals[(current, buyer)]
        direct = w
        factors.append(f"transferência direta entre rivais ({_label(current, raw)} → {_label(buyer, raw)}, {nm}): "
                       f"fricção {w:.2f}")
    past = 0.0
    returning = False
    seen = set()
    for c in past_clubs or ():
        cid = resolve(c)
        if not cid or cid in seen or cid == current:
            continue
        seen.add(cid)
        raw.setdefault(cid, str(c) if str(c) != str(c).lower() else str(c).title())
        if cid == buyer:
            returning = True
            continue
        if (cid, buyer) in rivals:
            w, nm = rivals[(cid, buyer)]
            if PAST_SHARE * w > past:
                past = PAST_SHARE * w
                factors.append(f"já jogou pelo rival {_label(cid, raw)} ({nm}): pesa {int(PAST_SHARE * 100)}% da "
                               f"rivalidade → {PAST_SHARE * w:.2f}")
    if current == buyer:
        returning = True
    val = max(direct, past)
    if returning and val > 0:
        val = max(0.0, val - RETURN_BONUS)
        factors.append(f"já vestiu a camisa do {_label(buyer, raw)}: volta reduz a fricção em {RETURN_BONUS:.2f}")
    elif returning:
        factors.append(f"já vestiu a camisa do {_label(buyer, raw)}")
    if not factors:
        factors.append("nenhuma rivalidade conhecida entre o clube atual, os clubes anteriores e o comprador")
    level = "alta" if val >= .75 else "média" if val >= .45 else "baixa" if val >= .15 else "nenhuma"
    unknown = "" if current else " O clube atual do jogador não está na tabela de rivalidades (só o histórico conta)."
    return {"friccao": round(val, 2), "afinidade": int(round(100 * (1 - val))), "nivel": level, "fatores": factors,
            "incerteza": ("Índice por regra (intensidade editorial das rivalidades), não probabilidade calibrada: não há "
                          "base pública de negócios entre rivais para medir. Não sabe de cláusulas, relação entre "
                          "diretorias nem vontade do jogador." + unknown)}


MAX_PENALTY = 30.0         # pontos de viabilidade (0–100) no máximo — nunca zera nem esconde o nome


def realism_penalty(fr: Dict[str, Any]) -> Tuple[float, Optional[float]]:
    """(desconto na viabilidade 0–100, teto). Rodada 28j (revisão do ChatGPT): o índice NUNCA funciona como veto —
    não há mais teto; o desconto é limitado a MAX_PENALTY pontos, o nome continua na lista, no dossiê e nas buscas,
    e a rivalidade nunca move o jogador para "Fora da realidade do clube". O segundo valor fica sempre None
    (mantido para quem chama)."""
    v = fr.get("friccao")
    if v is None or v < .15:
        return 0.0, None
    return round(MAX_PENALTY * min(float(v), 1.0), 1), None