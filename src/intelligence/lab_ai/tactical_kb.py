"""
Rodada 27m — BASE TÁTICA do laboratório: confronto ESTRUTURAL entre dois desenhos.

É conhecimento tático geral (o vocabulário de análise de desempenho usado por analistas e canais de tática: momentos
do jogo, superioridade por setor, entrelinhas, meia-espaço, corredores, costas dos alas, encaixe na saída de bola,
bloco baixo de 5…), escrito por nós — não é conteúdo copiado de nenhum site. Cada achado é uma HIPÓTESE ESTRUTURAL
(o que o desenho tende a provocar) e diz o que conferir nos números do jogo para confirmar ou descartar.

    from src.intelligence.lab_ai import tactical_kb as K
    K.matchup("4-3-3", "3-5-2")       # achados do 4-3-3 atacando o 3-5-2 e vice-versa
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

MOMENTOS = ("organização ofensiva", "transição defensiva", "organização defensiva", "transição ofensiva", "bola parada")


@dataclass
class Shape:
    nome: str
    linha_defesa: int            # jogadores na última linha sem a bola (3, 4 ou 5)
    alas: bool                   # laterais que viram meio-campistas (3-5-2, 3-4-3)
    volantes: int                # jogadores à frente da zaga protegendo (1 = volante único, 2 = dupla)
    meias_centrais: int          # meias por dentro além dos volantes (interiores, meia-armador)
    meia_armador: bool           # um "10" entre as linhas
    pontas: int                  # jogadores abertos no ataque (pontas ou meias abertos)
    atacantes: int               # referências centrais
    estreito: bool               # sem ninguém aberto além dos laterais (losango, 4-3-1-2)

    @property
    def centrais(self) -> int:
        return self.volantes + self.meias_centrais

    @property
    def primeira_pressao(self) -> int:
        """Quantos saem para pressionar a saída de bola rival (atacantes + pontas que fecham + 10)."""
        return self.atacantes + (1 if self.meia_armador else 0) + (1 if self.pontas >= 2 and self.atacantes == 1 else 0)


KNOWN: Dict[str, Shape] = {
    "4-4-2": Shape("4-4-2", 4, False, 2, 0, False, 2, 2, False),
    "4-4-1-1": Shape("4-4-1-1", 4, False, 2, 0, True, 2, 1, False),
    "4-2-3-1": Shape("4-2-3-1", 4, False, 2, 0, True, 2, 1, False),
    "4-3-3": Shape("4-3-3", 4, False, 1, 2, False, 2, 1, False),
    "4-1-4-1": Shape("4-1-4-1", 4, False, 1, 2, False, 2, 1, False),
    "4-5-1": Shape("4-5-1", 4, False, 1, 2, False, 2, 1, False),
    "4-3-1-2": Shape("4-3-1-2", 4, False, 1, 2, True, 0, 2, True),
    "4-1-2-1-2": Shape("4-1-2-1-2", 4, False, 1, 2, True, 0, 2, True),
    "4-2-2-2": Shape("4-2-2-2", 4, False, 2, 0, True, 2, 2, False),
    "4-1-3-2": Shape("4-1-3-2", 4, False, 1, 1, False, 2, 2, False),
    "4-3-2-1": Shape("4-3-2-1", 4, False, 1, 2, True, 0, 1, True),
    "3-5-2": Shape("3-5-2", 3, True, 1, 2, False, 0, 2, False),
    "3-4-3": Shape("3-4-3", 3, True, 2, 0, False, 2, 1, False),
    "3-4-2-1": Shape("3-4-2-1", 3, True, 2, 0, True, 0, 1, False),
    "3-4-1-2": Shape("3-4-1-2", 3, True, 2, 0, True, 0, 2, False),
    "3-1-4-2": Shape("3-1-4-2", 3, True, 1, 2, False, 0, 2, False),
    "5-3-2": Shape("5-3-2", 5, True, 1, 2, False, 0, 2, False),
    "5-4-1": Shape("5-4-1", 5, True, 2, 0, False, 2, 1, False),
    "5-2-3": Shape("5-2-3", 5, True, 2, 0, False, 2, 1, False),
}


def parse(formation: Any) -> Optional[Shape]:
    """'4-3-3', '433', '4-2-3-1 (ofensivo)' → Shape. Desconhecido: lê pelos números (linha de trás, meio, frente)."""
    digits = re.findall(r"\d", str(formation or ""))
    if len(digits) < 3:
        return None
    key = "-".join(digits)
    if key in KNOWN:
        return KNOWN[key]
    ln = [int(x) for x in digits]
    if sum(ln) != 10:
        return None
    back, front = ln[0], ln[-1]
    mids = ln[1:-1]
    alas = back >= 3 and back != 4 and mids and mids[0] >= 4
    volantes = 1 if mids and mids[0] in (1, 3, 5) else 2
    central = sum(mids) - (2 if alas else 0) - (2 if back == 4 and len(mids) == 1 and mids[0] >= 4 else 0)
    return Shape(key, back, bool(alas), volantes, max(0, central - volantes), len(mids) >= 2 and mids[-1] in (1, 2),
                 2 if (back == 4 and (front == 3 or (len(mids) >= 2 and mids[-1] == 3))) else 0, min(front, 3),
                 back == 4 and front == 2 and not alas and sum(mids) == 4 and len(mids) >= 2)


@dataclass
class Finding:
    tipo: str                    # chave estável (para treino e votos)
    momento: str                 # um dos MOMENTOS
    setor: str                   # saída de bola · meio · entrelinhas · corredor esquerdo/direito · área · costas
    quem_ganha: str              # "A" ou "B" (quem tira proveito da estrutura)
    titulo: str
    porque: str
    explorar: str
    proteger: str
    conferir: List[str] = field(default_factory=list)   # chaves de dados que confirmam/descartam
    peso: float = 1.0

    def dict(self) -> Dict[str, Any]:
        return asdict(self)


def _attacking(a: Shape, b: Shape, A: str = "A", B: str = "B") -> List[Finding]:
    """O que o desenho `a` (com a bola) encontra no desenho `b` (sem a bola)."""
    out: List[Finding] = []
    # 1) saída de bola: zagueiros (+ volante que recua) contra a primeira linha de pressão
    saida = a.linha_defesa + (1 if a.volantes == 1 else 0)
    press = b.primeira_pressao
    if saida - press >= 2:
        out.append(Finding("saida_sobra", MOMENTOS[0], "saída de bola", A,
                           f"Saída de bola com sobra ({saida} contra {press})",
                           f"O {b.nome} pressiona a saída com {press} jogador(es); o {a.nome} sai com {saida} (zagueiros"
                           + (" + volante" if a.volantes == 1 else "") + "). Sempre sobra alguém livre para conduzir.",
                           "Atrair a pressão com o zagueiro livre conduzindo até alguém sair do bloco, e só então acelerar "
                           "no homem que ficou sem marcação (ataque à linha que se desfez).",
                           "Não perseguir a sobra com mais um homem sem o bloco subir junto: pressionar só com gatilho "
                           "(passe para trás, domínio de costas, passe para o lateral).",
                           ["ppda", "passes_campo_proprio", "precisao_passes"], 1.0))
    elif press >= saida:
        out.append(Finding("saida_encaixada", MOMENTOS[0], "saída de bola", B,
                           f"Pressão encaixa na saída ({press} contra {saida})",
                           f"O {b.nome} consegue igualar a saída do {a.nome} homem a homem; a bola curta fica arriscada.",
                           "Para o lado que pressiona: subir o bloco junto e fechar o passe para o volante; a bola longa "
                           "do rival vira disputa (2ª bola).",
                           "Para quem sai: goleiro como 11º jogador, volante entre os zagueiros (saída de 3) ou bola longa "
                           "planejada para o pivô com apoio próximo.",
                           ["ppda", "bolas_longas", "perdas_campo_proprio"], 1.1))
    # 2) meio por dentro
    if a.centrais - b.centrais >= 1:
        out.append(Finding("meio_superior", MOMENTOS[0], "meio", A,
                           f"Superioridade no meio ({a.centrais} contra {b.centrais})",
                           f"O {a.nome} tem {a.centrais} jogadores por dentro contra {b.centrais} do {b.nome}: um meia "
                           "sempre recebe livre se a bola girar rápido.",
                           "Circular por dentro com o homem livre de frente; quando o rival fechar o centro, os lados "
                           "abrem (atrair por dentro, sair por fora).",
                           "Pedir para um ponta/atacante fechar por dentro sem a bola (bloco médio compacto) ou baixar o "
                           "atacante sobre o volante rival.",
                           ["posse", "passes_terco_final", "toques_area"], 1.0))
    # 3) entrelinhas e meia-espaços
    if b.volantes == 2 and b.meias_centrais == 0 and not b.meia_armador and b.linha_defesa == 4 and \
            (a.meia_armador or a.atacantes == 1):
        out.append(Finding("entrelinhas", MOMENTOS[0], "entrelinhas", A,
                           "Espaço entre linhas (zona 14) nas costas da dupla de volantes",
                           f"No {b.nome} as duas linhas de 4 deixam um corredor entre volantes e zagueiros; o "
                           + ("meia-armador" if a.meia_armador else "centroavante que recua") + f" do {a.nome} recebe ali.",
                           "Receber entre as linhas de frente para o gol e atacar a zaga em velocidade; tabelas e passe "
                           "nas costas do zagueiro que sair para marcar.",
                           "Encurtar a distância entre linhas (bloco curto, ≤ 30 m) e um zagueiro sair na antecipação com "
                           "cobertura do outro.",
                           ["chutes_fora_area", "passes_terco_final", "xg_contra"], 1.0))
    if b.volantes == 1 and b.meias_centrais <= 2 and (a.meia_armador or a.pontas or a.atacantes >= 2):
        out.append(Finding("lados_do_volante", MOMENTOS[0], "meia-espaço", A,
                           "Volante único: os lados dele (meia-espaços) ficam livres",
                           f"O {b.nome} protege a zaga com um só volante; quando os interiores sobem para pressionar, os "
                           "dois lados do volante ficam sem ninguém.",
                           "Posicionar meia/ponta por dentro no meia-espaço, atrair o volante para um lado e jogar no "
                           "outro; terceiro homem (passe para quem vem de frente).",
                           "Interior que pressiona volta para o lado do volante; ou trocar para dupla de volantes sem a bola.",
                           ["chances_criadas_rival", "xg_contra", "passes_terco_final"], 1.05))
    # 4) corredores
    if b.linha_defesa >= 3 and b.alas and (a.pontas >= 2 or (a.linha_defesa == 4 and a.pontas >= 1)):
        out.append(Finding("costas_alas", MOMENTOS[0], "costas dos alas", A,
                           "Costas dos alas: espaço quando eles sobem",
                           f"No {b.nome} o ala faz o corredor inteiro sozinho; quando ele ataca, o zagueiro do lado "
                           "precisa sair até a linha lateral e a zaga se abre.",
                           "Bola longa diagonal nas costas do ala que subiu, ponta aberto fixando e atacante atacando o "
                           "espaço entre o zagueiro de lado e o central; 2 contra 1 com lateral + ponta.",
                           "Ala com cobertura do zagueiro de lado e do meia do mesmo lado; não subirem os dois alas juntos.",
                           ["zonas_ataque_lados", "bolas_longas", "cruzamentos"], 1.1))
    if b.linha_defesa == 4 and not b.alas and b.pontas >= 2 and a.alas:
        out.append(Finding("ala_contra_lateral_ponta", MOMENTOS[2], "corredores", B,
                           "Ala sozinho contra lateral + ponta (2 contra 1 no lado)",
                           f"O ala do {a.nome} enfrenta o lateral e o ponta do {b.nome} ao mesmo tempo.",
                           "Para o 4-x: sobrecarregar o lado do ala, ponta por dentro puxando o meia e lateral passando.",
                           "Para quem joga com alas: meia interior ajudando o lado e o zagueiro de lado saindo no ponta.",
                           ["zonas_ataque_lados", "cruzamentos", "dribles_sofridos"], 1.0))
    if b.estreito and (a.pontas >= 2 or a.alas or a.linha_defesa == 4):
        out.append(Finding("losango_largura", MOMENTOS[0], "corredores", A,
                           "Desenho estreito: os lados ficam com o lateral sozinho",
                           f"O {b.nome} joga sem ninguém aberto além dos laterais; quando a bola chega ao lado, o lateral "
                           "fica 1 contra 2.",
                           "Abrir o campo (amplitude máxima), inverter o jogo rápido e atacar o lateral com dois.",
                           "Meia do losango basculando para o lado da bola e atacante pressionando a inversão.",
                           ["zonas_ataque_lados", "inversoes", "cruzamentos"], 1.0))
    # 5) frente × última linha
    if a.atacantes >= 2 and b.linha_defesa == 4 and b.volantes <= 2:
        out.append(Finding("dupla_fixa_zaga", MOMENTOS[0], "área", A,
                           "Dupla de ataque prende os dois zagueiros (2 contra 2)",
                           f"Os dois atacantes do {a.nome} ocupam os zagueiros do {b.nome}; o lateral não pode subir sem "
                           "deixar o zagueiro sozinho no 1 contra 1.",
                           "Um atacante fixa e o outro ataca as costas; cruzamento rasteiro e segunda bola na área.",
                           "Volante recuando entre os zagueiros quando a bola está no lado (linha de 5 momentânea).",
                           ["toques_area", "grandes_chances", "aereos"], .9))
    if a.atacantes == 1 and not a.meia_armador and b.linha_defesa >= 3 and b.linha_defesa != 4:
        out.append(Finding("atacante_isolado", MOMENTOS[0], "área", B,
                           f"Centroavante isolado contra {b.linha_defesa} zagueiros",
                           f"O único atacante do {a.nome} fica com {b.linha_defesa} zagueiros à volta; a bola direta nele "
                           "quase sempre volta.",
                           "Para quem defende com 3/5: um zagueiro antecipa sempre (há sobra) e sai jogando.",
                           "Para quem ataca: aproximar pontas/meias do centroavante (jogo apoiado) e atacar a área com "
                           "chegada de trás, não com bola longa.",
                           ["aereos", "bolas_longas", "toques_area"], .9))
    if b.linha_defesa == 5:
        out.append(Finding("bloco_de_5", MOMENTOS[0], "área", A,
                           "Bloco baixo com 5 atrás",
                           f"O {b.nome} defende com 5 na última linha: cruzamento alto contra 3 zagueiros rende pouco.",
                           "Sobrecarregar um lado e inverter rápido para o outro ala; passe para trás na área (cutback); "
                           "chute de média distância e ataque à 2ª bola na entrada da área.",
                           "Linha de 5 + 3 compacta e saída rápida em contra-ataque pelo ala que sobra.",
                           ["cruzamentos", "chutes_fora_area", "xg_por_chute"], 1.0))
    # 6) transições (o que sobra exposto quando a equipe perde a bola)
    if a.alas and b.pontas >= 2:
        out.append(Finding("transicao_costas_alas", MOMENTOS[1], "costas dos alas", B,
                           "Perda de bola com alas altos expõe os lados",
                           f"Quando o {a.nome} perde a bola com os alas no ataque, os pontas do {b.nome} saem nas costas "
                           "deles contra o zagueiro de lado.",
                           "Para o rival: contra-ataque imediato pelos pontas no espaço do ala.",
                           "Para quem joga com alas: um ala só sobe por vez e o volante cobre o lado (pressão pós-perda).",
                           ["contra_ataques", "xg_contra"], 1.0))
    if a.volantes == 1 and a.meias_centrais >= 2 and b.atacantes + (1 if b.meia_armador else 0) >= 2:
        out.append(Finding("transicao_volante_unico", MOMENTOS[1], "meio", B,
                           "Volante único na perda: contra-ataque pelo centro",
                           f"Com os dois interiores do {a.nome} à frente, a perda deixa o volante sozinho contra "
                           f"{b.atacantes + (1 if b.meia_armador else 0)} rivais.",
                           "Para o rival: sair rápido pelo centro no primeiro passe após recuperar.",
                           "Para quem ataca: um interior fica (equilíbrio) e pressão pós-perda nos 5 primeiros segundos.",
                           ["contra_ataques", "faltas_taticas", "xg_contra"], .95))
    return out


def matchup(fa: Any, fb: Any, name_a: str = "", name_b: str = "") -> Dict[str, Any]:
    """Achados estruturais dos dois lados: o que o desenho de A provoca contra B e o que B provoca contra A."""
    a, b = parse(fa), parse(fb)
    if a is None or b is None:
        return {"ok": False, "motivo": "desenho não informado ou não reconhecido", "achados": []}
    A, B = name_a or a.nome, name_b or b.nome
    out = []
    for f in _attacking(a, b, "A", "B"):
        f.titulo = f"{A} com a bola: {f.titulo}" if f.quem_ganha == "A" else f"{B} sem a bola: {f.titulo}"
        out.append(f)
    for f in _attacking(b, a, "B", "A"):                 # B com a bola contra o desenho de A
        f.titulo = f"{B} com a bola: {f.titulo}" if f.quem_ganha == "B" else f"{A} sem a bola: {f.titulo}"
        out.append(f)
    if a.nome == b.nome:
        out.insert(0, Finding("espelho", MOMENTOS[2], "campo todo", "-", "Desenhos espelhados",
                              "Cada jogador tem um adversário direto: o jogo se decide nos duelos e em quem sai da posição "
                              "para criar superioridade (meia que flutua, lateral por dentro).",
                              "Tirar um jogador do encaixe (falso 9, lateral por dentro, ponta trocando de lado).",
                              "Comunicação para passar o jogador que sai da zona (marcação por zona, não perseguição).",
                              ["duelos", "dribles"], 1.0))
    out.sort(key=lambda f: -f.peso)
    return {"ok": True, "a": a.nome, "b": b.nome, "achados": [f.dict() for f in out],
            "limite": "Leitura ESTRUTURAL do desenho de saída (o que ele tende a provocar). O desenho muda com e sem bola; "
                      "confirme nos números do jogo antes de tratar como fato."}


def text(fa: Any, fb: Any, name_a: str = "", name_b: str = "", n: int = 5, side: Optional[str] = None) -> List[str]:
    """Frases prontas (para o Assistente e o pré-jogo). `side`='A' só o que favorece A (como explorar B)."""
    m = matchup(fa, fb, name_a, name_b)
    if not m["ok"]:
        return []
    rows = [f for f in m["achados"] if side is None or f["quem_ganha"] in (side, "-")]
    return [f"**{f['titulo']}** ({f['momento']}) — {f['porque']} *Como explorar:* {f['explorar']} "
            f"*Como se proteger:* {f['proteger']}" for f in rows[:n]]
