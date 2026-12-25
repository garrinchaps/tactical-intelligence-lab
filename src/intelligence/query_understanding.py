"""
Compreensão da pergunta do usuário (escopo + recorte).

Transforma texto livre num `QueryScope`:
* se a pergunta é de futebol/da partida ou está fora do escopo (ex.: "a coxinha é
  melhor que o hambúrguer?");
* o recorte pedido: janela de minutos, tempo de jogo, lado do campo, terço, fase,
  equipe (nossa/adversária), atletas citados e métricas mencionadas;
* se a pergunta exige dados espaciais (coordenadas) — importante para partidas
  que só têm boxscore.

Nada aqui gera texto de resposta: só estrutura a intenção para o recorte de evidências.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from src.data_lake.ids import letters

FOOTBALL_TERMS = {
    "sprint", "sprints", "corrida", "corridas", "correu", "correram", "distancia", "velocidade", "goleiro", "zagueiro",
    "centroavante", "lateral", "volante", "capitao", "escalacao", "titular", "titulares", "reserva", "banco",
    "jogo", "partida", "time", "equipe", "jogador", "atleta", "gol", "gols", "passe", "passes", "finalizacao",
    "finalizacoes", "chute", "chutes", "xg", "xt", "posse", "pressao", "pressing", "ppda", "marcacao", "marcar",
    "defesa", "defensiva", "defensivo", "ataque", "ofensiva", "ofensivo", "transicao", "contra-ataque",
    "contra", "escanteio", "escanteios", "bola", "parada", "cruzamento", "cruzamentos", "lateral", "zagueiro",
    "volante", "meia", "meio", "campo", "ponta", "centroavante", "atacante", "goleiro", "tatica", "tatico",
    "taticamente", "esquema", "formacao", "bloco", "linha", "compactacao", "compacto", "corredor", "lado",
    "esquerdo", "direito", "esquerda", "direita", "area", "zona", "minuto", "minutos", "tempo", "intervalo",
    "substituicao", "substituir", "substituto", "banco", "escalacao", "rede", "conexao", "conexoes",
    "duelo", "duelos", "desarme", "desarmes", "interceptacao", "recuperacao", "perda", "perdas", "anular",
    "neutralizar", "explorar", "fraqueza", "fraquezas", "forte", "fortes", "fraco", "fracos", "adversario",
    "rival", "treinador", "tecnico", "comissao", "relatorio", "analise", "analisar", "desempenho", "dribles",
    "drible", "saida", "construcao", "progressao", "profundidade", "amplitude", "placar", "resultado",
    "vitoria", "derrota", "empate", "cartao", "cartoes", "falta", "faltas", "penalti", "impedimento",
    "aerea", "aereo", "cabeceio", "estatistica", "estatisticas", "numeros", "dados", "scout", "futebol",
    "ganhar", "ganhou", "ganhar", "venceu", "vencer", "perdeu", "perder", "empatou", "jogou", "jogaram", "jogadores",
    "artilheiro", "marcou", "marcaram", "fez", "assistencia", "assistencias", "chutou", "chutaram", "passou",
    "driblou", "desarmou", "selecao", "copa", "campeonato", "titular", "titulares", "melhor", "destaque", "craque",
    "decisivo", "virada", "classificou", "eliminou", "final", "semifinal", "jogada", "lance", "lances",
    "estrategia", "goleada", "perigo", "nota", "notas", "avaliacao", "atuacao", "desempenho", "xg", "xt", "perigoso", "perigosa", "tocou", "toques", "anular", "parar", "neutralizar", "plano", "jogar",
}
# gentílicos → nome do país (para "defesa francesa", "jogadores ingleses" acharem a seleção certa)
DEMONYMS = {
    r"\bingles(a|es|as)?\b": "inglaterra", r"\bfrances(a|es|as)?\b": "franca", r"\bbrasileir[oa]s?\b": "brasil",
    r"\bargentin[oa]s?\b": "argentina", r"\bespanh(ol|ola|ois|olas)\b": "espanha", r"\balem(ao|aes|a|as)\b": "alemanha",
    r"\bitalian[oa]s?\b": "italia", r"\bportugues(a|es|as)?\b": "portugal", r"\bholandes(a|es|as)?\b": "holanda",
    r"\bcroat[ao]s?\b": "croacia", r"\buruguai[oa]s?\b": "uruguai", r"\bbelg[ao]s?\b": "belgica",
    r"\bmarroquin[oa]s?\b": "marrocos", r"\bjapones(a|es|as)?\b": "japao", r"\bamerican[oa]s?\b": "estados unidos",
}
# perguntas analíticas com resposta própria (v36, rodada 3)
ANALYSIS_RX = [
    ("goal_buildup", r"antecede\w*|antes dos gols|(como|de onde) (sairam|nasceram|surgiram|foram construidos) os gols|"
                     r"jogadas? d\w* gols|padr\w* .*gols|mecanismos? ofensiv|lances? dos gols"),
    ("moments", r"em (quais|que) momentos?|em que periodo|quando .* (conseguiu|dominou|pressionou|quebrou|cresceu|caiu)|"
                r"minutos? em que|fases? do jogo"),
    ("defenders_diag", r"(diagnostico|avaliacao|analise|desempenho|nota)\w* (individual )?d?[oa]s? (defensores|zagueiros|laterais|"
                       r"jogadores da defesa|defesa)"),
    ("combinations", r"combina\w*|duplas?|parcerias?|tabelas? entre|conex\w* entre|sociedades?|trio"),
    ("conceded_how", r"sofreu (mais )?(com|por|de)|como sofreu|(costas da defesa|infiltra\w*|bolas? (longa|em profundidade))"),
    ("between_lines", r"entre (as )?linhas|entre a linha defensiva e|entre (os )?(zagueiros|defensores) e (os )?(volantes|meio)"),
    ("corridors", r"(quais|qual|em que|por quais|por qual) (corredor|lado|faixa|setor|zona)\w*|meio-espaco|meio espaco|"
                  r"corredores?\b.*\b(progred|atac|chega|entr|avan)"),
    ("efficiency", r"eficien\w*|aproveitamento|conver(sao|teu|ter)|pontaria|xg .*gols|gols .*xg"),
    ("attack_plan", r"\b(explorar|aproveitar|atacar|furar|machucar)\b.*\b(dificuldades?|fraquezas?|defesa|defensiv\w*|espacos?|"
                    r"fragilidades?|lado|setor)"),
]

# alvos específicos da pergunta (v36): nunca cair no resumo genérico quando um destes aparece
ERROR_RX = r"\berr(o|os|ou|aram|ar|ando)\b|\bfalh(a|as|ou|aram)\b|\bvacil|\bmancad|\bpisou na bola"
WEAK_RX = (r"falha|falhou|erro tatic|errou tatic|erro estrutural|principal erro|maior erro|fragilidade|"
           r"ponto(s)? fraco|fraqueza|deficien|vulnerab|deixou a desejar|"
           r"onde (errou|pecou|sofreu)|pecou|o que (deu|saiu) errado|pior (setor|parte|coisa)|calcanhar|"
           r"problema(s)? (tatic|do|da|no|na)|maior(es)? (erro|problema|defeito)|defeito")
STRENGTH_RX = (r"ponto(s)? forte|fortaleza|acerto(s)? tatic|maior(es)? (acerto|virtude|qualidade|trunfo|arma)|"
               r"o que (deu|funcionou) certo|melhor (setor|arma|coisa)|virtude")
PRESENCE_RX = (r"\b(jogou|atuou|entrou|participou|esteve em campo|estava em campo|foi titular|comecou jogando|"
               r"saiu do banco|foi relacionado|estava no jogo|esteve no jogo|jogaram)\b")

# perguntas que pedem um fato ou um ranking de atletas (respondidas com tabela curta, não com visão geral)
RANKING_METRICS: Tuple[Tuple[str, str], ...] = (
    (r"costas da defesa|em profundidade|atac\w* a profundidade|corr\w* (nas|para as) costas|infiltr\w* mais", "profundidade"),
    (r"marc\w*|defensiv\w*|dedic\w*|desarm\w* e intercept|ajud\w* (na|a) defesa|recompo", "acoes_defensivas"),
    (r"erros? que (originaram|geraram|deram|resultaram|levaram)|participa\w* nos erros|erros? perigos|erros? decisiv",
     "erros_perigosos"),

    (r"assist", "assistencias"), (r"passe.*(decisiv|para finaliz|para chute)|criou mais chances", "passes_decisivos"),
    (r"(rede neural|segundo a ia|pela ia|modelo).*perig|perig\w*.*(rede neural|pela ia|segundo a ia)", "perigo_ia"),
    (r"perig|chance de (gol|finaliza)|ameaca", "perigo"),
    (r"no alvo|no gol|acert\w* o gol|enquadr", "finalizacoes_no_alvo"), (r"xg", "xg"), (r"\bxt\b", "xt"),
    (r"(err\w*|perd\w*) (mais )?passe|passes? errad", "passes_errados"), (r"duelos? perdid|perd\w* (mais )?duelo", "duelos_perdidos"),
    (r"chut|finaliz", "finalizacoes"), (r"quebra", "quebras_de_linha"), (r"progress", "passes_progressivos"),
    (r"cruz", "cruzamentos"), (r"dribl", "dribles"), (r"desarm", "desarmes"), (r"intercept", "interceptacoes"),
    (r"recuper|roub", "recuperacoes"), (r"press", "pressoes"), (r"perd\w* (a )?(bola|posse)|errou mais", "perdas_de_posse"),
    (r"falta.*sofr|sofreu.*falta", "faltas_sofridas"), (r"falta", "faltas_cometidas"), (r"cartao|cartoes|amarel", "cartoes_amarelos"),
    (r"certo|precis|acert\w* passe", "passes_certos"),
    (r"toc\w* (na|a) bola|toques|participou|envolvid|acoes com a bola|mais acion", "toques"),
    (r"passe|passou", "passes"), (r"gol", "gols"),
)
OFF_TOPIC_HINTS = {
    "coxinha", "hamburguer", "pizza", "receita", "comida", "bolo", "cerveja", "filme", "serie", "novela",
    "musica", "namorada", "namorado", "clima", "tempo amanha", "chover", "politica", "eleicao", "bitcoin",
    "dolar", "horoscopo", "signo", "carro", "celular", "piada", "poema",
}
GREETINGS = {"oi", "ola", "bom dia", "boa tarde", "boa noite", "e ai", "tudo bem", "obrigado", "valeu"}
HELP_TERMS = {"ajuda", "o que voce faz", "como funciona", "o que posso perguntar", "exemplos"}

METRIC_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "compactness": ("compact", "compacto", "compactacao", "distancia entre linhas", "bloco", "espacamento"),
    "pressing": ("pressao", "pressing", "ppda", "pression", "marcacao alta", "perde-pressiona", "contrapressao",
                 "marcou alto", "marcar alto"),
    "shots": ("finaliza", "chute", "xg", "gol", "chance", "oportunidade"),
    "passing": ("passe", "passes", "circulacao", "construcao", "saida de bola", "precisao"),
    "progression": ("progress", "avanco", "quebra de linha", "profundidade", "verticalidade", "xt"),
    "crosses": ("cruzamento", "cruzar", "bola aerea", "jogo aereo", "cabeceio"),
    "duels": ("duelo", "disputa", "desarme", "dividida"),
    "turnovers": ("perda", "perdeu", "erro", "turnover", "entregou"),
    "recoveries": ("recupera", "roubada", "interceptacao", "retomada"),
    "set_pieces": ("escanteio", "bola parada", "falta", "lateral cobrado", "tiro de meta"),
    "possession": ("posse", "dominio", "controle do jogo", "field tilt"),
    "substitutions": ("substitui", "trocar", "banco", "cansaco", "fadiga", "desgaste"),
    "discipline": ("cartao", "cartoes", "falta", "faltas", "expuls"),
}
SPATIAL_METRICS = {"compactness", "progression", "crosses", "pressing", "recoveries", "turnovers"}


def norm(text: Any) -> str:
    t = unicodedata.normalize("NFKD", letters(text))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", t).strip()


@dataclass
class QueryScope:
    raw: str
    category: str = "match_tactical"   # match_tactical | player | off_topic | greeting | help | full_report
    minute_from: Optional[int] = None
    minute_to: Optional[int] = None
    period: Optional[int] = None
    side: Optional[str] = None          # left | right | center
    third: Optional[str] = None         # defensive | middle | attacking
    phase: Optional[str] = None         # defensive | offensive | transition | set_pieces
    team_focus: str = "target"          # target | opponent | both
    players: List[str] = field(default_factory=list)
    metrics: List[str] = field(default_factory=list)
    needs_spatial: bool = False
    descriptors: List[str] = field(default_factory=list)
    ask: Optional[str] = None           # goals | ranking | result | plan | profile | unavailable | None
    goal_order: Optional[str] = None    # "1", "2", "3", "last", "winner" — "qual time fez o primeiro gol?"
    attribute: Optional[str] = None     # profile: altura | idade | valor  ·  unavailable: o que foi pedido
    ranking_metric: Optional[str] = None
    team_named: bool = False            # a pergunta cita uma das equipes pelo nome
    absent: List[str] = field(default_factory=list)   # jogadores citados que não estão nesta partida
    position_filter: Optional[str] = None             # "defesa" | "meio" | "ataque" (ex.: "quais defensores...")
    order: str = "desc"                               # "asc" em "quem MENOS marcou"
    subject: Optional[str] = None                     # "principal criador" do adversário → resolvido no jogo
    also_weakness: bool = False                       # pergunta dupla: jogador + "a fragilidade foi em qual setor?"
    ambiguous: List[str] = field(default_factory=list)  # "martinez" com 3 Martínez em campo: pergunta qual

    @property
    def in_scope(self) -> bool:
        return self.category not in ("off_topic", "greeting", "help")

    @property
    def has_cut(self) -> bool:
        return any([self.minute_from is not None, self.period, self.side, self.third, self.players])

    def describe(self) -> str:
        return ", ".join(self.descriptors) if self.descriptors else "partida inteira"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["recorte"] = self.describe()
        return d


class QueryUnderstanding:
    _last_ambiguous: List[str] = []
    @classmethod
    def parse(cls, text: str, match_players: Optional[List[str]] = None,
              teams: Optional[List[str]] = None) -> QueryScope:
        """`teams` = [equipe analisada, adversário] para detectar quando a pergunta cita o adversário."""
        sc = QueryScope(raw=text or "")
        cls._last_ambiguous = []
        t = norm(text)
        for rx, country in DEMONYMS.items():
            t = re.sub(rx, country, t)
        words = set(re.findall(r"[a-z0-9\-]+", t))

        # ---- atletas citados (nome completo, sobrenome ou nome comum)
        sc.players = cls._match_players(t, match_players or [])
        if not sc.players and cls._last_ambiguous:
            sc.ambiguous = list(cls._last_ambiguous)

        # ---- escopo (tolera erros de digitação: "partifda" ≈ "partida") e conta equipes citadas
        football_hits = len(words & FOOTBALL_TERMS) + (2 if sc.players or sc.ambiguous else 0)
        if teams:
            football_hits += 2 * sum(cls._team_position(t, tm) is not None for tm in teams if tm)
        if football_hits == 0:
            import difflib

            football_hits = sum(1 for w in words if len(w) >= 5 and difflib.get_close_matches(w, FOOTBALL_TERMS, n=1, cutoff=0.8))
        off_hits = sum(1 for h in OFF_TOPIC_HINTS if h in t)
        if not t:
            sc.category = "help"
            return sc
        if football_hits == 0 and any(t.startswith(g) or t == g for g in GREETINGS):
            sc.category = "greeting"
            return sc
        if football_hits == 0 and any(h in t for h in HELP_TERMS):
            sc.category = "help"
            return sc
        # rodada 27: "o que o Atlético deveria ter feito de diferente?", "como jogou fulano?" são de futebol mesmo
        # quando o time vem escrito sem o sufixo ("atletico" × "Atlético-MG")
        if re.search(r"deveria ter|devia ter|poderia ter|faltou|fazer de diferente|o que (fazer|mudar)|substitui|"
                     r"como (jogou|foi|se saiu|atuou)|fez no jogo|fez na partida|jogou bem|jogou mal|escalac|escalar", t):
            football_hits += 2
        if off_hits > 0 and football_hits <= 1 or football_hits == 0:
            sc.category = "off_topic"
            return sc
        if re.search(r"relatorio completo|analise completa|tudo sobre|dossie completo|relatorio geral", t):
            sc.category = "full_report"

        # ---- janela de tempo
        m = re.search(r"(?:entre|dos|do|de)\s*(?:o\s*)?(?:minuto\s*)?(\d{1,3})\s*(?:'|min\w*)?\s*(?:e|a|aos|ao|ate)\s*(?:o\s*)?(\d{1,3})", t)
        m2 = re.search(r"(\d{1,3})\s*(?:'|min\w*)?\s*-\s*(\d{1,3})", t)
        m3 = re.search(r"(?:no|aos|ao|perto do|por volta do|em torno do)\s*(?:minuto\s*)?(\d{1,3})\s*(?:'|min\w*)?", t)
        m4 = re.search(r"(?:apos|depois do|a partir do)\s*(?:o\s*)?(?:minuto\s*)?(\d{1,3})", t)
        m5 = re.search(r"(?:antes do|ate o)\s*(?:minuto\s*)?(\d{1,3})", t)
        m6 = re.search(r"ultimos\s*(\d{1,2})\s*min", t)
        m7 = re.search(r"primeiros\s*(\d{1,2})\s*min", t)
        if m and int(m.group(1)) < int(m.group(2)) <= 130:
            sc.minute_from, sc.minute_to = int(m.group(1)), int(m.group(2))
        elif m2 and int(m2.group(1)) < int(m2.group(2)) <= 130:
            sc.minute_from, sc.minute_to = int(m2.group(1)), int(m2.group(2))
        elif m4 and int(m4.group(1)) <= 130:
            sc.minute_from, sc.minute_to = int(m4.group(1)), 130
        elif m5 and int(m5.group(1)) <= 130:
            sc.minute_from, sc.minute_to = 0, int(m5.group(1))
        elif m6:
            # rodada 27p: "últimos 10 minutos" = 80'–90' + acréscimos (antes ia até o 130': ~50 min de jogo);
            # com "prorrogação" na pergunta, os últimos N da prorrogação
            n_ = int(m6.group(1))
            if re.search(r"prorrog", t):
                sc.minute_from, sc.minute_to = max(120 - n_, 90), 130
            else:
                sc.minute_from, sc.minute_to = max(90 - n_, 0), 98
        elif m7:
            sc.minute_from, sc.minute_to = 0, int(m7.group(1))
        elif m3 and "minuto" in t or (m3 and re.search(r"\d{1,3}\s*(?:'|min)", t)):
            c = int(m3.group(1))
            if c <= 130:
                sc.minute_from, sc.minute_to = max(c - 5, 0), c + 5
        if re.search(r"inicio do jogo|comeco do jogo", t) and sc.minute_from is None:
            sc.minute_from, sc.minute_to = 0, 15
        if re.search(r"primeiro tempo|1o tempo|1º tempo|etapa inicial", t):
            sc.period = 1
        elif re.search(r"segundo tempo|2o tempo|2º tempo|etapa final", t):
            sc.period = 2
        if sc.minute_from is not None:
            sc.descriptors.append(f"minutos {sc.minute_from}–{min(sc.minute_to or 130, 120)}")
        if sc.period:
            sc.descriptors.append(f"{sc.period}º tempo")

        # ---- lado / terço
        if re.search(r"lado esquerdo|pela esquerda|corredor esquerdo|lateral esquerd|flanco esquerdo|ala esquerd|meio-espaco esquerdo", t):
            sc.side = "left"
        elif re.search(r"lado direito|pela direita|corredor direito|lateral direit|flanco direito|ala direit|meio-espaco direito", t):
            sc.side = "right"
        elif re.search(r"pelo meio|corredor central|faixa central|zona central|por dentro", t):
            sc.side = "center"
        if sc.side:
            sc.descriptors.append({"left": "lado esquerdo", "right": "lado direito", "center": "corredor central"}[sc.side])
        if re.search(r"terco final|terco ofensivo|ultimo terco|entrada da area|zona 14", t):
            sc.third = "attacking"
        elif re.search(r"terco defensivo|nossa area|saida de bola|campo de defesa", t):
            sc.third = "defensive"
        elif re.search(r"meio-campo|meio de campo|terco medio|faixa central do campo", t):
            sc.third = "middle"
        if sc.third:
            sc.descriptors.append({"attacking": "terço ofensivo", "defensive": "terço defensivo", "middle": "terço médio"}[sc.third])

        # ---- fase
        if re.search(r"defens|defend|sem a bola|marcacao|compact|sofr|cedeu|vulnerab|anular|neutraliz", t):
            sc.phase = "defensive"
        if re.search(r"ofensiv|atac|com a bola|criar|criacao|construc|finaliz|chance", t):
            sc.phase = "offensive" if sc.phase is None else "both"
        if re.search(r"transic|contra-ataque|contra ataque|perde-pressiona|apos perder|apos recuperar", t):
            sc.phase = "transition"
        if re.search(r"bola parada|escanteio|cobranca de falta", t):
            sc.phase = "set_pieces"
        if sc.phase:
            sc.descriptors.append({"defensive": "fase defensiva", "offensive": "fase ofensiva", "both": "ataque e defesa",
                                   "transition": "transições", "set_pieces": "bola parada"}[sc.phase])
        if re.search(r"adversari|rival|oponente|deles|do outro time", t):
            sc.team_focus = "opponent"
        if teams and len(teams) == 2:
            pos = [cls._team_position(t, tm) for tm in teams]
            sc.team_named = any(p is not None for p in pos)
            if pos[1] is not None and pos[0] is None:
                sc.team_focus = "opponent"
            elif pos[0] is not None and pos[1] is not None:
                if re.search(r"compar|versus| x ", t):
                    sc.team_focus = "both"
                elif pos[1] < pos[0]:
                    sc.team_focus = "opponent"  # o time citado primeiro é o sujeito da pergunta
        if re.search(r"os dois times|ambas as equipes|ambos|comparar as equipes", t):
            sc.team_focus = "both"

        # ---- perguntas sobre dados que a súmula/eventos não têm (perfil físico, tracking, contexto externo)
        prof = re.search(r"\baltura|estatura|(jogador|atleta|goleiro|zagueiro|time|elenco|equipe) mais alto|"
                         r"\bmais altos\b|\bidade|mais velh|mais nov[oa]s?\b|mais jove|"
                         r"valor de mercado|mais car[oa]s?\b|mais valios", t)
        unav = re.search(r"distancia percorrida|\bkms?\b|quilometr|\bcorreu\b|\bcorreram\b|velocidade|sprint|"
                         r"aceleracao|batimento|frequencia cardiaca|\bpeso\b|\bpesa\b|salari|temperatura|chuva|"
                         r"publico|torcedores|ingresso|lesao|lesionad|machucad|\bvento\b|gramado", t)
        role_q = re.search(r"\bquem (foi|era|jogou|atuou|comecou|estava|ficou)\b( no gol| na zaga| no ataque)?( de| como| no| na)?"
                           r"( o| a| os| as)? ?(goleiro|zagueiros?|laterais|lateral( esquerdo| direito)?|volantes?|meias?|"
                           r"centroavante|atacantes?|pontas?|camisa \d+|capitao|titulares|reservas|banco|escalacao)\b|"
                           r"\b(qual|quais) (foi|foram|era|eram) (o |a |os |as )?(goleiro|escalacao|titulares|zagueiros|time titular)\b|"
                           r"\bquem (foi|era) o goleiro\b|\bescalacao (da|do|de)\b", t)
        if role_q and not re.search(r"\bmais\b|\bmenos\b|melhor|pior", t):
            g = role_q.group(0)
            sc.ask = "lineup_role"
            sc.attribute = next((k for k in ("goleiro", "zagueiro", "lateral", "volante", "meia", "centroavante", "atacante",
                                             "ponta", "camisa", "capitao", "reserva", "banco") if k in g), "escalacao")
            m_num = re.search(r"camisa (\d+)", g)
            if m_num:
                sc.attribute = f"camisa {m_num.group(1)}"
            return cls._finish(sc, t)
        if prof:
            sc.ask = "profile"
            sc.attribute = ("altura" if re.search(r"altura|estatura|alt[oa]", prof.group(0)) else
                            "idade" if re.search(r"idade|velh|nov|jove", prof.group(0)) else "valor")
            return cls._finish(sc, t)
        if unav and not re.search(r"costas|profundidade", t):
            sc.ask, sc.attribute = "unavailable", unav.group(0)
            return cls._finish(sc, t)

        # ---- ordem dos gols ("qual time fez o primeiro gol?", "quem abriu o placar?")
        order = re.search(r"(primeir|1o|segund|2o|terceir|3o|ultim)\w* gol|abriu o placar|inaugurou o placar|"
                          r"gol da vitoria|gol decisivo|gol do titulo|qual (time|equipe|clube|selecao) (fez|marcou|abriu)", t)
        if order:
            w = order.group(0)
            sc.ask = "goals"
            sc.goal_order = ("2" if re.match(r"segund|2o", w) else "3" if re.match(r"terceir|3o", w) else
                             "last" if w.startswith("ultim") else "winner" if re.search(r"vitoria|decisivo|titulo", w)
                             else "1")
            return cls._finish(sc, t)

        # ---- fatos, rankings e planos
        plan_rx = (r"estrategi|tatica (para|a ser|ideal|melhor)|melhor tatica|como (anular|parar|neutralizar|marcar|"
                   r"conter|segurar|evitar|vencer|ganhar d|explorar|superar)|o que (o|a|deveria|devia|poderia)\b.*\b(fazer|ter feito|mudar)|"
                   r"(poderia|deveria|podia|devia) ter (vencido|ganhado|evitado|empatado|jogado)|plano de jogo|para evitar|como (deveria|devia|poderia) jogar|o que fazer|como enfrentar")
        many = re.search(r"\b(mais|maior|maiores|menos|ranking)\b", t)
        plan_rx += (r"|\b(como|o que)\b[^?]{0,45}\b(anula\w*|parar|parad[oa]|neutraliz\w*|marca(r|do|da)|cont(er|ido)|"
                    r"segur\w*|evit\w*|vence\w*|super(ar|ado)|enfrent\w*|limit\w*)\b|tres mudancas|mudancas taticas|plano de jogo|revanche|se (voce|eu) fosse o (treinador|tecnico)")
        if re.search(r"principal criador|melhor jogador|craque|cerebro|quem pensa o jogo|principal (jogador|arma|ameaca)|"
                     r"camisa 10|maior perigo deles", t):
            sc.subject = "criador"
        rating_q = re.search(r"\bnota\b|avalia\w*|foi (bem|bom|mal|ruim)|bom ou ruim|ruim ou bom|"
                             r"(teve|fez) (um |uma )?(bom|boa|grande|otim\w|excelente|mau|ma|pessim\w|frac\w|ruim) "
                             r"(jogo|partida|atuacao|desempenho)|esteve bem|rendeu|como (se saiu|se comportou)|"
                             r"como (o |a )?\w+( \w+)? (foi|jogou|atuou)( na partida| no jogo| hoje)?\s*(\?|$)|"
                             r"jogou (bem|mal)|atuacao|desempenho d", t)
        team_merit = re.search(r"(quem|qual (time|equipe)|que time) (deveria|merecia|mereceu)\b|merecia (ganhar|vencer)|"
                               r"pelo (xg|xt)\b|pelos numeros quem", t)
        analysis = next((k for k, rx in ANALYSIS_RX if re.search(rx, t)), None)
        if analysis == "conceded_how" and re.search(r"(quem|qual jogador|jogador que)\b.*\bmais\b", t):
            analysis = None                              # "quem MAIS correu nas costas" = ranking de jogador
        if re.search(r"\bmenos\b|\bpior(es)?\b", t):
            sc.order = "asc"
        r5 = (("subs", r"substitui|substituic|\btrocas?\b|depois da entrada|depois que (o |a )?\w+ entrou|quem entrou mudou|"
                       r"(melhorou|piorou) depois d"),
              ("game_state", r"quando (estava|esteve|ficou) (perdendo|vencendo|ganhando|empatando|atras|na frente)|"
                             r"depois de (sofrer|levar|tomar|marcar|fazer) o (primeiro )?gol|conforme o placar|com o placar"),
              ("similar", r"jogos? (taticamente )?(parecid|semelhant)|partidas? (parecid|semelhant)|outros jogos (assim|como esse)"),
              ("identity", r"\bestilo\b|identidade|como (o |a )?\w+( \w+)? costuma jogar|jeito de jogar|modelo de jogo|"
                           r"problemas? (recorrentes?|que se repetem)|vulnerabilidades? recorrent|sempre sofre"))
        hit5 = next((k for k, rx in r5 if re.search(rx, t)), None)
        if hit5 and not (sc.players and hit5 == "identity"):
            sc.ask = hit5
        elif sc.players and rating_q and not many:
            sc.ask = "rating"
        elif team_merit:
            sc.ask = "team_merit"
            sc.attribute = "xt" if re.search(r"\bxt\b", t) else "xg"
        elif analysis == "attack_plan" or (analysis and not (sc.players and analysis in ("corridors", "efficiency"))):
            sc.ask = analysis
        elif re.search(plan_rx, t):
            sc.ask = "plan"
        elif sc.players and re.search(ERROR_RX, t) and not many:
            sc.ask = "errors"                         # "quantos erros o Gerard Martín teve?"
        elif re.search(PRESENCE_RX, t) and not re.search(r"\bquem\b|\bquais\b|\bmais\b|como (o|a) .* jogou|jogou bem|jogou mal", t):
            sc.ask = "presence"                       # "o Mbappé jogou esse jogo?"
            sc.attribute = cls._presence_name(t)
        elif not sc.players and re.search(WEAK_RX, t):
            sc.ask = "weakness"                       # "qual foi a maior falha tática do Real Madrid?"
        elif not sc.players and re.search(STRENGTH_RX, t):
            sc.ask = "strength"
        elif re.search(r"(de )?quem (foram|foi|deu|deram|fez|fizeram) (as |a )?assistenc|quais (foram )?as assistenc|"
                       r"assistenc\w* (da|do|desta|dessa|nessa|nesta|no|na) (partida|jogo)", t) and not re.search(r"\bmais\b", t):
            sc.ask = "goals"
        elif re.search(r"quem (fez|marcou|anotou)( o| os)? gol|quem (fez|marcou) (os )?gols|autor(es)? d\w* gol|artilheiro|"
                     r"gols? (da|do|desta|dessa|nessa|nesta) (partida|jogo)|como (foram|sairam|saiu) os gols|quando (foi|foram|sairam) os gols", t):
            sc.ask = "goals"
        elif re.search(r"(quem|qual (jogador|atleta)|que jogador|jogador que|atleta que)\b.*\b(mais|maior|maiores|menos)\b|"
                       r"\b(qual|quais|que)\b[^?]*\b(jogador|jogadores|atleta|atletas|defensores|zagueiros|laterais|"
                       r"meio-campistas|volantes|meias|atacantes|pontas)\b[^?]*\b(mais|maior|maiores|lider\w*|responsaveis|"
                       r"fundamentais|decisivos)\b|"
                       r"\b(mais|maior|maiores) .*(jogador|atleta)|"
                       r"(melhor|destaque|craque|principal) (jogador|atleta|em campo|da partida|do jogo)|ranking", t):
            sc.ask = "ranking"
            sc.ranking_metric = next((m for rx, m in RANKING_METRICS if re.search(rx, t)), None)
            if re.search(r"melhor|destaque|craque|principal", t) and sc.ranking_metric is None:
                sc.ranking_metric = "xt"
            if sc.ranking_metric is None and re.search(r"posse|dominou|controlou", t):
                sc.ask = None           # "quem teve mais posse" é sobre as equipes, não um ranking de atletas
        elif not sc.players and re.search(r"(ganh|venc|perd|empat)\w*.*(partida|jogo|confronto)|por que (ganh|venc|perd)|como (ganh|venc)|"
                       r"o que .* fez para|motivo d\w* (vitoria|derrota)|resultado", t):
            sc.ask = "result"
            if re.search(r"por que|porque|como (ganh|venc|conseg)|o que .* fez|motivo|explica|o que (deu|explica)|"
                         r"segredo|chave d\w* (vitoria|jogo)|tao bem|diferenca entre", t):
                sc.attribute = "historia"          # "o que o Barcelona fez para ganhar tão bem?" → explicação, não tabela
        elif not sc.players and re.search(r"(principal|maior) diferenca entre (os dois|as duas|.* e .*)|o que decidiu (o jogo|a partida)|"
                                          r"por que (o|a) .* (sofreu|teve dificuldade)", t):
            sc.ask, sc.attribute = "result", "historia"

        return cls._finish(sc, t)

    @staticmethod
    def _finish(sc: QueryScope, t: str) -> QueryScope:
        if sc.players and re.search(WEAK_RX, t) and sc.ask not in ("weakness", "errors"):
            sc.also_weakness = True
        if re.search(r"defensores|zagueiros|laterais|jogadores da defesa|linha defensiva", t):
            sc.position_filter = "defesa"
        elif re.search(r"meio-campistas|meias|volantes", t):
            sc.position_filter = "meio"
        elif re.search(r"atacantes|pontas|centroavantes", t):
            sc.position_filter = "ataque"
        # ---- métricas
        for key, kws in METRIC_KEYWORDS.items():
            if any(k in t for k in kws):
                sc.metrics.append(key)
        if sc.players and sc.ask not in ("ranking", "profile", "unavailable", "goals", "presence", "errors") and \
                sc.ask not in dict(ANALYSIS_RX):
            sc.category = "player" if sc.category != "full_report" else sc.category
            sc.descriptors.insert(0, " / ".join(sc.players))

        sc.needs_spatial = bool(sc.side or sc.third or (set(sc.metrics) & SPATIAL_METRICS) or
                                sc.phase in ("defensive", "transition") and "compactness" in sc.metrics)
        return sc

    @staticmethod
    def absent_names(raw: str, t: str, roster: List[str], teams: Optional[List[str]] = None) -> List[str]:
        """
        Nomes de jogador citados que NÃO estão nesta partida (ex.: "anular o Harry Kane" num jogo sem o Kane).
        Detecta nomes com maiúscula (2+ palavras) e o alvo de verbos como anular/marcar/utilizou.
        """
        import difflib

        cands = set(re.findall(r"(?<![.?!]\s)(?<!^)\b([A-ZÁ-Ú][a-zá-ú'\-]+(?:\s+(?:de |da |do |dos )?[A-ZÁ-Ú][a-zá-ú'\-]+)+)", raw or ""))
        for rx in (r"\b(?:anular|marcar|parar|neutralizar|conter|segurar|utilizou|usou|usar|utilizar)\s+(?:o|a)\s+"
                   r"([a-z][a-z'\-]+(?:\s[a-z][a-z'\-]+)?)",
                   r"\bo que (?:o |a )?([a-z][a-z'\-]+(?:\s[a-z][a-z'\-]+)?) (?:fez|faz|achou)",
                   r"\bcomo (?:o |a )?([a-z][a-z'\-]+(?:\s[a-z][a-z'\-]+)?) (?:foi|jogou|atuou)",
                   r"\bnota d[aeo]s? ([a-z][a-z'\-]+(?:\s[a-z][a-z'\-]+)?)"):
            for m in re.finditer(rx, t):
                cands.add(m.group(1))
        rn = [norm(r) for r in roster if isinstance(r, str)]
        tn = [norm(x) for x in (teams or []) if x]
        stop = {"como", "qual", "quais", "se", "em", "o", "a", "por", "que", "compare", "identifique", "construa", "elabore",
                "principal", "melhor", "craque", "time", "equipe", "adversario", "rival", "goleiro", "zagueiro", "atacante",
                "camisa", "artilheiro", "ele", "ela", "voce", "eu", "jogo", "partida", "treinador", "tecnico", "lateral",
                "volante", "meia", "ponta", "centroavante", "defesa", "ataque", "meio", "sunderland", "aston"}
        out = []
        for c in cands:
            n = norm(c)
            if not n or n.split()[0] in stop or any(w in stop for w in n.split()) or any(n in x or x in n for x in tn):
                continue
            last = n.split()[-1]
            if any(n in r or last in r.split() for r in rn) or difflib.get_close_matches(n, rn, n=1, cutoff=0.8):
                continue
            from src.data_hub.search import TEAM_ALIASES

            if n in TEAM_ALIASES or any(n == norm(a) for v in TEAM_ALIASES.values() for a in v):
                continue
            out.append(c)
        return out[:2]

    @staticmethod
    def _presence_name(t: str) -> Optional[str]:
        """Nome citado antes do verbo ("o mbappe jogou esse jogo?" → "mbappe"), para checar no elenco."""
        m = re.search(r"(?:^|\b(?:o|a|e o|e a|sera que o|sera que a|sabe se o|sabe se a)\s+)([a-z][a-z.'\- ]{1,40}?)\s+"
                      r"(?:nao\s+)?(?:jogou|atuou|entrou|participou|esteve|estava|foi titular|comecou|saiu do banco|foi relacionado)", t)
        if not m:
            return None
        name = re.sub(r"^(e|o|a|sera que|sabe se)\s+", "", m.group(1)).strip()
        return name if name and name not in {"ele", "ela", "time", "equipe", "quem"} else None

    @staticmethod
    def _team_position(t: str, team: str) -> Optional[int]:
        """Posição da primeira menção ao time (nome ou apelido) no texto; None se não citado."""
        from src.data_hub.search import TEAM_ALIASES

        n = norm(team)
        variants = {n} | {k for k, v in TEAM_ALIASES.items() if any(norm(a) == n for a in v)}
        hits = [m.start() for v in variants if v for m in [re.search(rf"\b{re.escape(v)}\b", t)] if m]
        return min(hits) if hits else None

    @staticmethod
    def _match_players(t: str, roster: List[str]) -> List[str]:
        """
        Atletas citados. Ordem de força: nome completo > sobrenome > primeiro nome.
        "harry kane" casa só com Harry Kane (não com Harry Maguire); o primeiro nome sozinho só vale
        se for único no elenco e nenhum nome mais forte tiver sido encontrado.
        """
        common = {"silva", "santos", "junior", "souza", "oliveira", "pereira", "costa", "lima", "jose", "joao"}
        strong: List[Tuple[int, str]] = []
        weak: Dict[str, List[str]] = {}
        for name in roster:
            if not isinstance(name, str) or not name.strip():
                continue
            n = norm(name)
            parts = [p for p in re.split(r"[\s\-]+", n) if len(p) >= 3]
            m = re.search(rf"\b{re.escape(n)}\b", t)
            if m:
                strong.append((m.start(), name))
                continue
            hit = None
            for p in parts[1:]:                          # sobrenomes (qualquer um, ex.: "Di María", "Mbappé")
                if p in common or len(p) < 4:
                    continue
                mm = re.search(rf"\b{re.escape(p)}\b", t)
                if mm:
                    hit = mm
                    break
            if hit:
                strong.append((hit.start(), name))
            elif parts and len(parts[0]) >= 4 and parts[0] not in common:
                mm = re.search(rf"\b{re.escape(parts[0])}\b", t)
                if mm:
                    weak.setdefault(parts[0], []).append(name)
        found = [n for _, n in sorted(strong)]
        if not found:
            found = [names[0] for names in weak.values() if len(names) == 1]
        if not found:                                    # erro de digitação no sobrenome ("martinezz" ≈ "martinez")
            import difflib

            toks = [w for w in re.findall(r"[a-z]{4,}", t)]
            by_last: Dict[str, List[str]] = {}
            for name in roster:
                if isinstance(name, str) and name.strip():
                    for part in re.split(r"[\s\-]+", norm(name))[1:]:
                        if len(part) >= 4:
                            by_last.setdefault(part, []).append(name)
            for w in toks:
                hit = difflib.get_close_matches(w, list(by_last), n=1, cutoff=0.85)
                if hit and len(set(by_last[hit[0]])) == 1:
                    found.append(by_last[hit[0]][0])
                elif hit:
                    QueryUnderstanding._last_ambiguous = sorted(set(by_last[hit[0]]))
        else:  # primeiro nome que não pertence a nenhum dos já encontrados e é único
            taken = {norm(f).split()[0] for f in found}
            found += [names[0] for first, names in weak.items() if len(names) == 1 and first not in taken]
        return list(dict.fromkeys(found))[:4]
