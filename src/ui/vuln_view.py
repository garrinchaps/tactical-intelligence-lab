"""
Mapa de fragilidades (rodada 7): no lugar das bolinhas, o campo do rival com as zonas frágeis pintadas e cartões
com prioridade, evidência e como explorar. Usa `src/analytics/vulnerabilities.py` (achados com número e amostra).

Rodada 28v: uma ficha por jogador (TIL-VULN-089), "prioridade do sinal" com confiança e amostra separadas
(TIL-VULN-090), cada ideia com leitura / quando usar / risco / o que conferir no vídeo (TIL-PLAN-099) e o campo
compacto com os cartões em grade de largura inteira (TIL-UX-088: acabou a coluna curta ao lado de uma lista alta).
"""

from __future__ import annotations

from typing import Optional, Any, Dict, List, Sequence

import plotly.graph_objects as go
import streamlit as st

from src.ui.perf import timed as _perf_timed


@_perf_timed("vuln_view._findings")
@st.cache_data(show_spinner=False, max_entries=48, persist="disk")  # rodada 14: sobrevive ao fechar o app
def _findings(names: tuple, our: tuple, version: str, schema: str = "r28v") -> Dict[str, Any]:
    """`schema` muda quando o formato do achado muda (rodada 28v: tipo, pid, prioridade, cobertura) — o cache em disco
    antigo não é reaproveitado."""
    from src.analytics.vulnerabilities import team_vulnerabilities
    from src.squad import data as D
    from src.ui.context import get_service

    try:
        h = D.table("tm_jogadores", ["nome", "altura_cm"])
    except Exception:
        h = None
    svc = get_service()
    r = team_vulnerabilities(svc.db, list(names), 12, list(our) if our else None, h)
    if r.get("jogos", 0) < 5 and svc.fotmob.enabled:          # poucos jogos com números por jogador: busca na FotMob agora
        try:                                                    # rodada 27f: em segundo plano (não trava a tela)
            from src.ui import bg_fetch

            for nm in (names, our or ()):
                if nm:
                    bg_fetch.schedule("teams:" + "|".join(sorted(nm)),
                                      lambda nm=nm: svc.fotmob.ensure_teams(list(nm), n=12))
        except Exception:
            pass
    return r


def _zone(f: Dict[str, Any]):
    """Retângulo no campo EM PÉ (nós atacando para cima; o rival defende em cima). Lado do RIVAL → espelhado."""
    y = {"defesa": (84, 120), "gol": (100, 120), "meio": (48, 84), "ataque": (12, 48)}.get(f.get("setor") or "", (60, 120))
    side = f.get("lado")
    x = {"esquerda": (53.3, 80), "direita": (0, 26.7)}.get(side or "", (14, 66))     # esquerda DELE = nossa direita
    return x, y


ROLE_XY = {"GK": (6, 40), "CB": (24, 40), "LB": (30, 10), "RB": (30, 70), "LWB": (40, 8), "RWB": (40, 72),
           "DM": (44, 40), "CM": (54, 40), "AM": (72, 40), "LM": (62, 10), "RM": (62, 70), "LW": (86, 12),
           "RW": (86, 68), "ST": (98, 40)}


def _player_points(xi: List[Dict[str, Any]]) -> Dict[str, tuple]:
    """Posição de cada jogador do rival no campo em pé (ele defende em cima; o lado esquerdo DELE é a nossa direita)."""
    by_role: Dict[str, List[str]] = {}
    for p in xi:
        if p.get("papel") in ROLE_XY:
            by_role.setdefault(p["papel"], []).append(p["jogador"])
    pts = {}
    for role, names in by_role.items():
        bx, by = ROLE_XY[role]
        n = len(names)
        for k, nm in enumerate(names):
            off = (k - (n - 1) / 2) * (22 if role in ("CB", "CM", "DM", "ST", "AM") else 10)
            pts[nm] = (80 - (by + off), 120 - bx)            # (x horizontal, y vertical) no campo em pé
    return pts


def pitch_figure(found: List[Dict[str, Any]], title: str, xi: List[Dict[str, Any]] | None = None,
                 height: int = 600) -> go.Figure:
    """
    Rodada 12: os JOGADORES do rival na posição em que jogam (XI habitual dos últimos jogos), com o nome escrito; quem
    tem fragilidade ganha anel vermelho e o número do cartão. Fragilidade do time inteiro (contra-ataque, corredor,
    cruzamentos) aparece como zona clara.
    """
    from src.ui import charts

    fig = charts.pitch_vertical(title=title, height=height)
    pts = _player_points(xi or [])
    flagged: Dict[str, List[int]] = {}
    for i, f in enumerate(found[:8], 1):
        if f.get("jogador") and f["jogador"] in pts:
            flagged.setdefault(f["jogador"], []).append(i)
        else:                                              # do time: zona clara, número no canto
            (x0, x1), (y0, y1) = _zone(f)
            fig.add_shape(type="rect", x0=x0 + 0.6, x1=x1 - 0.6, y0=y0 + 0.6, y1=y1 - 0.6,
                          line=dict(color="rgba(239,68,68,.55)", width=1, dash="dot"),
                          fillcolor=f"rgba(239,68,68,{0.06 + 0.12 * _prio(f) / 100:.2f})", layer="below")
            fig.add_trace(go.Scatter(x=[x0 + 4], y=[y1 - 4], mode="markers+text", text=[str(i)], showlegend=False,
                                     marker=dict(size=20, color="rgba(239,68,68,.85)"), textfont=dict(color="#fff", size=11),
                                     hovertext=[f"{f['titulo']}<br>{f['evidencia']}"], hoverinfo="text"))
    for nm, (x, y) in pts.items():
        nums = flagged.get(nm)
        fig.add_trace(go.Scatter(
            x=[x], y=[y], mode="markers+text", showlegend=False,
            marker=dict(size=30 if nums else 22, color="#EF4444" if nums else "#334155",
                        line=dict(color="#FFFFFF" if nums else "#94A3B8", width=2.5 if nums else 1)),
            text=[",".join(map(str, nums)) if nums else ""], textfont=dict(color="#fff", size=11),
            hovertext=[nm + ("<br>" + "<br>".join(found[j - 1]["titulo"] for j in nums) if nums else "")], hoverinfo="text"))
        fig.add_annotation(x=x, y=y - 6.5, text=nm.split()[-1] if len(nm) > 14 else nm, showarrow=False,
                           font=dict(color="#F5F7FB" if nums else "#CBD5E1", size=11 if nums else 10),
                           bgcolor="rgba(9,13,22,.75)", borderpad=2)
    fig.add_annotation(x=40, y=-2, text="↑ nosso ataque · posições = função mais usada nos últimos jogos", showarrow=False,
                       font=dict(color="#94A3B8", size=11))
    return fig


def _prio(f: Dict[str, Any]) -> int:
    return int(f.get("prioridade", f.get("gravidade", 0)) or 0)


# rodada 10: cada fragilidade lida como analista — o que significa (leitura) e o que só vídeo confirma. Rodada 28v: os
# achados novos já trazem leitura/quando/risco/vídeo (`vulnerabilities.PLAYBOOK`); esta lista é o plano B por título.
READING = [
    ("driblado", "o 1x1 contra ele tem saído a favor de quem ataca; o lado dele pode virar corredor de ataque",
     "se o problema é velocidade, abordagem ou cobertura do companheiro só o vídeo mostra (tracking não é aberto)"),
    ("desarma pouco", "deixa a bola chegar e não interrompe a jogada",
     "pode ser escolha da função (contenção) e não deficiência — confirmar com o papel tático no vídeo"),
    ("aéreo", "bola alta na zona dele tem saído a favor de quem disputa",
     "posicionamento e impulsão não são medidos; os números dizem só o resultado das disputas"),
    ("duelos no chão", "perde muitas disputas no chão", "se perde por força, tempo de bola ou posicionamento"),
    ("duelos", "perde muitas disputas — o número junta chão e alto",
     "em qual tipo de disputa (no chão ou pelo alto) estão as derrotas"),
    ("não defende", "o lado dele pode ficar exposto quando o time perde a bola",
     "pode ser instrução do técnico (guardar posição para o contra-ataque) — ver no vídeo"),
    ("saída de bola", "acerto de passe abaixo do corte do laboratório; sozinho não prova que ele sofre com pressão",
     "a pressão não é medida (sem tracking): ver onde e como ele perde a bola"),
    ("contra-ataque", "o rival finalizou depois de roubar a bola deles; o mapa de chutes não mostra a altura da linha",
     "onde a bola foi recuperada, quantos defensores ficaram atrás e qual corredor ficou livre"),
    ("chutar de fora", "o rival finalizou muito de fora da área contra eles — volume e lugar, não a causa",
     "se o volante encurta ou não, e se os chutes foram livres ou bloqueados"),
    ("lado", "o corredor concentra o perigo cedido",
     "pode refletir o estilo dos adversários enfrentados, não só a defesa deles"),
    ("cruzamentos", "o rival cruza muito contra eles", "a qualidade de quem cruzou contra eles muda o peso do número"),
    ("zagueiro baixo", "desvantagem física na bola alta contra o nosso atacante",
     "altura do cadastro; impulsão e tempo de bola não são medidos"),
]


def _reading(title: str):
    t = str(title if isinstance(title, str) else "").lower()
    return next(((i, h) for k, i, h in READING if k in t), (None, None))


CONF_COLOR = {"alta": "#22C55E", "média": "#F59E0B", "baixa": "#94A3B8"}


def _esc(x: Any) -> str:
    import html

    return html.escape(str(x if x is not None else ""))


def _line(icon: str, label: str, text: Any, color: str, size: str = ".86rem") -> str:
    if not text:
        return ""
    return (f'<div style="color:{color};font-size:{size};margin-top:4px">{icon} <b>{_esc(label)}</b> {_esc(text)}</div>')


def card_html(i: Any, f: Dict[str, Any], color: str = "#EF4444") -> str:
    """Uma ficha: o sinal (ou o JOGADOR, com as evidências dele em linhas), prioridade e confiança separadas, e a ideia
    em 6 partes — o que os números mostram, leitura, ideia para o jogo, quando usar, risco e o que conferir no vídeo."""
    g = _prio(f)
    interp, hyp = _reading(f.get("titulo"))
    leitura = f.get("leitura") or interp
    videos = f.get("videos") or ([f.get("video")] if f.get("video") else ([hyp] if hyp else []))
    evs = f.get("evidencias") or [{"titulo": f.get("titulo"), "evidencia": f.get("evidencia"), "base": f.get("base"),
                                   "confianca": f.get("confianca")}]
    multi = len(evs) > 1
    rows = []
    for e in evs:
        conf = e.get("confianca")
        badge = (f' <span style="color:{CONF_COLOR.get(conf, "#94A3B8")};font-size:.76rem">· confiança {_esc(conf)}</span>'
                 if conf else "")
        head = f"<b>{_esc(e.get('titulo'))}:</b> " if multi else ""
        rows.append(f'<div style="color:#E2E8F0;font-size:.88rem;margin-top:3px">📌 {head}{_esc(e.get("evidencia"))} '
                    f'<span style="color:#94A3B8">({_esc(e.get("base"))})</span>{badge}</div>')
    plan = f.get("plano_combinado") or f.get("explorar")
    regua = f.get("regua") or next((e.get("regua") for e in evs if e.get("regua")), "")
    bar = (f'<div style="height:6px;background:#1E2A44;border-radius:4px;margin:6px 0"><div style="width:{g}%;height:6px;'
           f'border-radius:4px;background:linear-gradient(90deg,#F59E0B,{color})"></div></div>')
    return (f'<div style="background:#0F1626;border:1px solid #1E2A44;border-left:5px solid {color};border-radius:14px;'
            f'padding:10px 14px;min-width:0"><div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap">'
            f'<b style="font-size:1rem;color:#F5F7FB"><span style="background:{color};color:#fff;border-radius:999px;padding:0 8px;'
            f'margin-right:8px">{_esc(i)}</span>{_esc(f.get("titulo"))}</b>'
            f'<span style="color:#94A3B8;font-size:.8rem" title="índice para ordenar a lista; não é probabilidade">'
            f'prioridade do sinal {g}</span></div>{bar}'
            + "".join(rows)
            + _line("🔗", "", f.get("convergencia"), "#CBD5E1", ".82rem")
            + _line("💡", "Leitura:", leitura, "#FDE68A")
            + _line("🎯", "Ideia para o jogo (a testar):", plan, "#A7F3D0", ".88rem")
            + _line("✅", "Quando usar:", f.get("quando"), "#BAE6FD", ".84rem")
            + _line("⚠️", "Risco:", f.get("risco"), "#FCA5A5", ".84rem")
            + (_line("🔍", "Vale conferir no vídeo:", "; ".join(videos), "#C4B5FD", ".8rem") if videos else "")
            + (f'<div style="color:#7C8BA5;font-size:.74rem;margin-top:4px">Comparado com: {_esc(regua)}</div>' if regua else "")
            + "</div>")


def grid_html(cards: List[str], min_px: int = 340) -> str:
    """Grade que se ajusta à largura: 1 coluna no celular, 2–3 no computador; cada cartão com a altura do seu texto
    (sem coluna curta ao lado de uma lista alta)."""
    return (f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,{int(min_px)}px),1fr));'
            f'gap:10px;align-items:start;margin:6px 0 10px">' + "".join(cards) + "</div>")


def cards_html(found: List[Dict[str, Any]], color: str = "#EF4444") -> str:
    return grid_html([card_html(i, f, color) for i, f in enumerate(found[:8], 1)])


def index_html(found: List[Dict[str, Any]], color: str = "#EF4444") -> str:
    """Resumo ao lado do campo: número do cartão, alvo, prioridade, confiança e quantos sinais."""
    li = []
    for i, f in enumerate(found[:8], 1):
        n = len(f.get("evidencias") or [1])
        conf = f.get("confianca") if n == 1 else "ver cada sinal"
        li.append(f'<div style="display:flex;gap:8px;align-items:baseline;padding:4px 0;border-bottom:1px solid #1E2A44">'
                  f'<span style="background:{color};color:#fff;border-radius:999px;padding:0 7px;font-size:.8rem">{i}</span>'
                  f'<span style="color:#F5F7FB;font-size:.9rem;flex:1">{_esc(f.get("titulo"))}'
                  f'{" · " + str(n) + " sinais" if n > 1 else ""}</span>'
                  f'<span style="color:#94A3B8;font-size:.78rem">prioridade {_prio(f)} · {_esc(conf)}</span></div>')
    return "".join(li)


def regua_caption(regua: Dict[str, Any]) -> str:
    """De onde vêm os percentis (TIL-VULN-092): régua da mesma competição e, para o resto, a régua geral."""
    c, g = (regua or {}).get("contexto") or {}, (regua or {}).get("geral") or {}
    parts = []
    if c.get("por_funcao"):
        ok = [f"{k} ({v})" for k, v in c["por_funcao"].items()]
        parts.append(f"Régua da competição: jogadores de outros times de {', '.join(c.get('competicoes', [])[:3])} com "
                     f"≥ {c.get('minutos_minimos')} min, de {c.get('data_inicio')} a {c.get('data_fim')} — por função: "
                     + ", ".join(ok) + " (função com menos de 15 usa a régua geral).")
    if g:
        parts.append(f"Régua geral: {g.get('atuacoes', '?')} atuações (um jogo de ≥ {g.get('minutos_minimos', 30)} min cada) "
                     f"da {g.get('fonte', 'FotMob')}"
                     + (f", {g['competicoes']} competições misturadas" if g.get("competicoes") else "")
                     + (f", de {g['data_inicio']} a {g['data_fim']}" if g.get("data_inicio") else ", datas não registradas")
                     + "." + (f" {g['aviso']}" if g.get("aviso") else ""))
    return " ".join(parts)


PRIORITY_NOTE = ("Prioridade do sinal (0–100) = índice para ORDENAR a lista: quanto o número foge da régua. Não é "
                 "probabilidade nem certeza — a confiança vem da amostra de cada número, escrita em cada linha.")


def render(rival: str, rival_names: Sequence[str], our_names: Sequence[str], version: str, mine: bool = False,
           where: str = "", lineup: Optional[Sequence[str]] = None, out: Optional[Sequence[str]] = None) -> None:
    """`lineup` = provável/oficial do próximo jogo e `out` = desfalques: fragilidade de quem NÃO vai jogar sai da
    leitura (rodada 13: Piquerez lesionado aparecia como alvo). Fragilidades do time (contra-ataque, chutes de
    fora…) continuam."""
    from src.analytics.vulnerabilities import by_player, filter_by_lineup

    with st.spinner(f"Procurando fragilidades de {rival} nos últimos jogos..."):
        r = _findings(tuple(rival_names), tuple(our_names or ()), version, "r28v")
    found = r.get("achados") or []
    if lineup or out:
        found, removed = filter_by_lineup(found, lineup, out)
        if removed:
            st.caption("Fora desta leitura por não estar na escalação provável/oficial (lesão, suspensão ou reserva): "
                       + ", ".join(dict.fromkeys(f["jogador"] for f in removed)) + ".")
    found = by_player(found)
    title = f"🛡️ Onde {rival} sofre (nossos pontos a corrigir)" if mine else f"🎯 Onde atacar {rival}"
    st.markdown(f"### {title}")
    if not found:
        st.caption(f"Nenhuma fragilidade clara nos últimos {r.get('jogos', 0)} jogos com números por jogador "
                   f"({r.get('jogadores_avaliados', 0)} jogadores avaliados) — nada fugiu da referência com amostra suficiente.")
        return
    color = "#F59E0B" if mine else "#EF4444"
    st.caption(f"Base: últimos {r['jogos']} jogos com números por jogador · {r['jogadores_avaliados']} jogadores avaliados "
               "contra jogadores da mesma função; só entra o que foge da referência com amostra mínima. Cada número diz em "
               "quantos jogos foi medido.")
    a, b = st.columns([1, 1.35])
    with a:
        st.plotly_chart(pitch_figure(found, f"{rival}: onde estão as fragilidades", r.get("xi"), height=430),
                        width="stretch", key=f"vuln_pitch_{where}_{rival}_{mine}")   # a mesma tela aparece em 2 abas
    with b:
        st.markdown(index_html(found, color), unsafe_allow_html=True)
        st.caption(PRIORITY_NOTE)
        rc = regua_caption(r.get("regua") or {})
        if rc:
            st.caption(rc)
    st.markdown(cards_html(found, color), unsafe_allow_html=True)
    names = list(dict.fromkeys(f["jogador"] for f in found[:8] if f.get("jogador")))
    if names:                                          # rodada 12: clicar no nome abre a página do jogador/time
        from src.ui.components import entity_chips

        entity_chips(names[:6], [rival], key=f"vuln_chips_{where}_{rival}_{mine}")
