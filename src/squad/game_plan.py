"""
Rodada 27o-b — PLANO DE JOGO EM TEXTO ÚNICO: junta os confrontos de "Onde ganhar o jogo" (e os de proteção) numa leitura
de cenário e num roteiro do que fazer — por onde atacar, quem, com que pé dominar, quem apoia, o que proteger, o momento.
Nada novo é inventado: cada frase sai de um confronto já medido (números nos cartões logo abaixo).
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

SIDE_OF = {"RW": "direita", "RM": "direita", "RB": "direita", "RWB": "direita",
           "LW": "esquerda", "LM": "esquerda", "LB": "esquerda", "LWB": "esquerda"}
DIM = {"drible": "no 1 contra 1", "presenca": "atacando a área", "aereo": "no jogo aéreo", "duelo": "nos duelos",
       "faltas": "cavando faltas perto da área", "pressao": "na pressão sobre a saída deles", "passe": "no passe entre linhas",
       "cruzamento": "nos cruzamentos", "velocidade": "na corrida em profundidade"}


def _side(role: Any) -> str:
    return SIDE_OF.get(str(role or "").upper(), "meio")


def _foot_line(name: str, side: str, foot: Optional[str]) -> str:
    f = str(foot or "").lower()
    pe = "esquerdo" if f.startswith(("l", "e", "c")) and "dir" not in f and "right" not in f else (
        "direito" if f.startswith(("r", "d")) or "right" in f else "")
    if not pe:
        # rodada 28t (TIL-022): sem o pé nas fontes não há instrução de pé (antes vinha uma dica genérica de domínio)
        return f"pé preferido de {name} não informado nas fontes — sem instrução de domínio"
    if side == "meio":
        return (f"{name} é de pé {pe}: receber de lado, já orientado para o pé {pe}, e decidir em 2 toques entre o passe "
                f"na profundidade e o chute de média distância")
    invertido = (side == "direita" and pe == "esquerdo") or (side == "esquerda" and pe == "direito")
    if invertido:
        return (f"{name} joga pela {side} com o pé {pe} (pé invertido): receber aberto, dominar com o pé de dentro e "
                f"cortar para o meio — o chute ou o passe para a meia-lua sai no pé bom")
    return (f"{name} joga pela {side} com o pé {pe}: dominar com o pé de fora para atacar o espaço por fora e chegar à "
            f"linha de fundo para o cruzamento rasteiro para trás")


def _name(v: Any) -> str:
    """Nome de jogador ou vazio (a fonte às vezes devolve "****"/"—"/None)."""
    t = str(v or "").strip()
    return "" if (not t or set(t) <= set("*—-?") or t.lower() in ("nan", "none")) else t


def _pela(side: str) -> str:
    """"pela esquerda" / "pelo meio" (rodada 27r: saía "pela meio")."""
    return "pelo meio" if str(side) in ("meio", "centro") else f"pela {side}"


def _a(side: str) -> str:
    return "o meio" if str(side) in ("meio", "centro") else f"a {side}"


def _steps(x: Dict[str, Any], prefix: str) -> Optional[str]:
    for s in x.get("passos") or []:
        if str(s).startswith(prefix):
            return str(s)[len(prefix):].strip().rstrip(".")
    return None


def is_person(v: Any) -> bool:
    """Rodada 28t (TIL-022): "nosso bloco", "nossos zagueiros/volantes", "nossa linha" são o TIME, não um jogador —
    não podem virar "**nosso bloco** contra **Sergio Gómez**" nem receber instrução de pé."""
    t = _name(v).lower()
    return bool(t) and not t.startswith(("nosso ", "nossa ", "nossos ", "nossas ", "o time", "time "))


def plan_text(team: str, rival: str, mu: Dict[str, Any], fm: str = "", fr: str = "",
              foot_of: Optional[Callable[[str], Optional[str]]] = None) -> Optional[str]:
    # rodada 28v (TIL-MODEL-098): composição dos gols e indícios de pouca amostra não viram ordem no plano
    usable = [x for x in (mu.get("forcar") or []) if not x.get("composicao")]
    att = [x for x in usable if is_person(x.get("atacante"))]
    sty = [x for x in (mu.get("estilo") or []) if not x.get("composicao")] + \
        [x for x in usable if not is_person(x.get("atacante"))]
    # rodada 27r: "proteger" = atacante DELES × nosso defensor; "evitar" = NOSSO atacante × defensor forte deles — antes
    # os dois iam juntos para "Sem a bola" e aparecia o nosso centroavante como ameaça ("Gabriel Barbosa em cima de ****")
    prot = list(mu.get("proteger") or [])
    avoid = list(mu.get("evitar") or [])
    if not (att or sty or prot or avoid):
        return None
    w = {"escancarado": 2.0, "claro": 1.0, "indicio": 0.4}
    by_side: Dict[str, float] = {}
    for x in att:
        by_side[_side(x.get("papel_atacante"))] = by_side.get(_side(x.get("papel_atacante")), 0) + w.get(
            str(x.get("nivel")), .6)
    out: List[str] = []
    # ---------------------------------------------------------------- cenário
    pos = next((x for x in sty if "TRANSI" in str(x.get("titulo", "")).upper() or "BOLA" in str(x.get("titulo", "")).upper()), None)
    scen = [f"**{team}**" + (f" no {fm}" if fm else "") + f" contra **{rival}**" + (f" no {fr}" if fr else "") + "."]
    if pos:
        t_ = re.sub(r"^\w+:\s*", "", str(pos.get("acao") or "")).rstrip(".")
        scen.append(t_[:1].upper() + t_[1:] + ".")
    hot = [x for x in att if x.get("nivel") == "escancarado"]
    if hot:
        scen.append(f"Há {len(hot)} confronto(s) **escancarado(s)** a nosso favor — o jogo tem um caminho claro.")
    elif att:
        scen.append("Não há vantagem gritante: o plano é acumular pequenas vantagens no mesmo lado.")
    out.append("**🧭 O cenário.** " + " ".join(scen))
    # ---------------------------------------------------------------- com a bola
    if att:
        main_side = max(by_side, key=by_side.get)
        main = [x for x in att if _side(x.get("papel_atacante")) == main_side]
        a = main[0]
        foot = foot_of(a["atacante"]) if foot_of else None
        acao_a = re.sub(r"^FORÇAR:\s*", "", str(a.get("acao") or "")).rstrip(".")   # fora da f-string (Python 3.11)
        lines = [f"Puxar o jogo {_pela(main_side).replace(main_side, '**' + main_side + '**')}: **{a['atacante']}** contra **{_name(a.get('defensor')) or 'o marcador'}** "
                 f"{DIM.get(str(a.get('dimensao')), '')}. {acao_a}."]
        if foot and "→" not in str(a["atacante"]):
            lines.append("Como receber: " + _foot_line(a["atacante"], main_side, foot) + ".")
        else:
            lines.append("Como receber: pé preferido não informado nas fontes — sem instrução de domínio.")
        ap = _steps(a, "Apoio:")
        if ap:
            lines.append("Quem apoia: " + ap + ".")
        es = _steps(a, "Esquema:")
        if es:
            lines.append("No desenho: " + es + ".")
        ref = _steps(a, "Reforço:")
        if ref:
            lines.append("Se ele errar a primeira: " + ref + ".")
        for b in main[1:2]:
            lines.append(f"Segunda arma no mesmo lado: **{b['atacante']}** × {_name(b.get('defensor')) or 'o marcador'} "
                         f"{DIM.get(str(b.get('dimensao')), '')}.")
        other = [x for x in att if _side(x.get("papel_atacante")) != main_side]
        if other:
            o = other[0]
            lines.append(f"**Plano B** (quando eles fecharem {_a(main_side)}): virar o jogo rápido para **{o['atacante']}** "
                         f"× {_name(o.get('defensor')) or 'o marcador'} {DIM.get(str(o.get('dimensao')), '')}"
                         + (f" — {_foot_line(o['atacante'], _side(o.get('papel_atacante')), foot_of(o['atacante']))}"
                            if foot_of and foot_of(o['atacante']) and "→" not in str(o['atacante']) else "") + ".")
        out.append("**⚽ Com a bola — por onde atacar.** " + " ".join(lines))
    area = [x for x in sty if re.search(r"ÁREA|AÉRE|CRUZAM|BOLA LONGA|PIVÔ", str(x.get("titulo", "")).upper())]
    if area:
        out.append("**🎯 Na área e nas bolas longas.** " + " ".join(
            re.sub(r"^\w+:\s*", "", str(x.get("acao") or "")).rstrip(".") + "." for x in area[:2]))
    # ---------------------------------------------------------------- sem a bola
    if prot:
        pl = []
        for x in prot[:3]:
            who = (f"**{x['atacante']}** em cima de **{_name(x.get('defensor')) or 'nosso defensor do setor'}**: "
                   if is_person(x.get("atacante")) and _name(x.get("defensor")) not in ("nossa linha",) else "")
            ajuda = _steps(x, "Ajuda:")
            pl.append(who + re.sub(r"^\w+:\s*", "", str(x.get("acao") or "")).rstrip(".")
                      + (f" (ajuda: {ajuda})" if ajuda else "") + ".")
        out.append("**🛡️ Sem a bola — o que proteger.** " + " ".join(pl))
    if avoid:
        al = []
        for x in avoid[:2]:
            d = _name(x.get("defensor")) or "o defensor deles"
            al.append((f"**{x['atacante']}** contra **{d}**: " if x.get("atacante") else "")
                      + re.sub(r"^\w+:\s*", "", str(x.get("acao") or "")).rstrip(".") + ".")
        out.append("**⚠️ Onde não insistir.** " + " ".join(al))
    # ---------------------------------------------------------------- momento
    mom = next((_steps(x, "Momento:") for x in att if _steps(x, "Momento:")), None)
    if mom:
        out.append("**⏱️ O momento da jogada.** " + mom[:1].upper() + mom[1:] + ".")
    # ---------------------------------------------------------------- 3 ordens
    orders = []
    if att:
        orders.append(f"atacar {_pela(max(by_side, key=by_side.get))} com {att[0]['atacante']}")
    if prot:
        p0 = prot[0]
        orders.append("proteger " + (f"{_name(p0.get('defensor')) or 'o setor'} contra {p0.get('atacante')}" if p0.get("atacante") else
                                     str(p0.get("titulo", "")).lower()))
    if mom:
        orders.append("atacar na transição, logo depois de recuperar a bola" if "TRANSI" in mom.upper() else
                      mom.split(":")[0].split(",")[0].lower())
    if orders:
        out.append("**📌 Em 3 ideias para o vestiário (a testar):** "
                   + " · ".join(f"{i}) {o}" for i, o in enumerate(orders, 1)) + ".")
    # ---------------------------------------------------------------- rodada 28v (TIL-PLAN-099): condição, risco, vídeo
    chk = []
    if att:
        who = att[0]["atacante"]
        tgt = _name(att[0].get("defensor"))
        chk.append(f"**Condição:** a jogada principal vale se **{who}** começar"
                   + (f" e **{tgt}** for o marcador daquele lado" if tgt else "")
                   + " — se um dos dois não estiver na escalação, esta parte do plano cai.")
        chk.append("**Risco:** insistir no mesmo lado deixa o time desequilibrado na perda da bola; manter a cobertura atrás.")
    if att or prot:
        chk.append("**Conferir no vídeo antes de passar ao time:** se o duelo marcado acontece mesmo naquele corredor, se o "
                   "rival recebe ajuda ali e como eles reagem quando perdem a bola.")
    if chk:
        out.append("**🔍 Antes de seguir o plano.** " + " ".join(chk))
    out.append("_Cada frase vem de um confronto medido nos últimos jogos (cartões abaixo, com os números): são hipóteses "
               "para testar, não certezas. Velocidade e movimento sem bola não são medidos pelas fontes abertas._")
    return "\n\n".join(out)
