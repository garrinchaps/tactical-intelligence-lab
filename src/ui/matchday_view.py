"""
Rodada 13 — visual do pré-jogo: cartão do confronto, CAMPO ÚNICO com os dois XIs (o nosso de baixo para cima, o
rival de cima para baixo), destaque nos duelos que a IA marcou, e cartões dos confrontos (forçar / proteger / evitar).
Só desenho: as contas vêm de src/squad/matchups.py e src/squad/matchday.py.
"""

from __future__ import annotations

import html

import numpy as np
import pandas as pd
from typing import Any, Dict, List, Optional

LEVEL = {"escancarado": ("#F59E0B", "🔥 ESCANCARADO"), "claro": ("#22D3EE", "✅ CLARO"),
         "indicio": ("#94A3B8", "🔎 INDÍCIO")}


def hero(team: str, rival: str, when: str = "", comp: str = "", status: str = "", team_home: Optional[bool] = True) -> str:
    """Rodada 27: na ordem MANDANTE × VISITANTE (azul continua sendo o nosso time, vermelho o rival)."""
    from src.ui.crests import crest_img

    def side(name, color, align):
        return (f'<div style="flex:1;text-align:{align}"><div style="display:inline-flex;align-items:center;gap:12px;'
                f'flex-direction:{"row" if align == "right" else "row-reverse"}">'
                f'<span style="font-size:1.5rem;font-weight:800;color:#F5F7FB">{html.escape(name)}</span>'
                f'<span style="transform:scale(1.6)">{crest_img(name, "sm")}</span></div>'
                f'<div style="height:4px;background:{color};border-radius:4px;margin-top:10px;opacity:.85"></div></div>')

    return (f'<div style="background:linear-gradient(135deg,#0B1A33 0%,#0B1120 55%,#2A0E14 100%);border:1px solid #1E2A44;'
            f'border-radius:18px;padding:18px 24px;margin:6px 0 14px">'
            f'<div style="text-align:center;color:#98A6BF;font-size:.85rem;letter-spacing:.06em">'
            f'{html.escape(comp.upper())}{" · " + html.escape(when) if when else ""}</div>'
            f'<div style="display:flex;align-items:center;gap:22px;margin-top:10px">'
            + (side(team, "#3B82F6", "right") if team_home is not False else side(rival, "#EF4444", "right"))
            + f'<div style="font-size:1.1rem;font-weight:800;color:#98A6BF;padding:6px 14px;border:1px solid #1E2A44;'
            f'border-radius:10px">VS</div>'
            + (side(rival, "#EF4444", "left") if team_home is not False else side(team, "#3B82F6", "left")) + '</div>'
            + (f'<div style="text-align:center;margin-top:10px;font-size:.82rem;color:#CFE8FF">{html.escape(status)}</div>'
               if status else "") + '</div>')


def fixture_context(team: str, rival: str, fixture: Optional[Dict[str, Any]], mine: Dict[str, Any],
                    theirs: Dict[str, Any]) -> List[str]:
    """LINEUP-FIXTURE-CONTEXT-001: de QUAL jogo é esta análise — adversário, data, competição, amostra e fontes.
    Sem rival válido (vazio ou o próprio time) devolve só o aviso: nada de 'rival genérico'."""
    rv = str(rival or "").strip()
    if not rv or rv.lower() == str(team or "").strip().lower():
        return ["Sem adversário definido: escolha o próximo jogo ou um rival para o jogo hipotético."]
    out = [f"**Adversário:** {rv}"]
    if fixture:
        from src.ui.brt import to_brt

        out.append(f"**Data:** {to_brt(fixture.get('kickoff'))}")
        if fixture.get("competition"):
            out.append(f"**Competição:** {fixture['competition']}")
        src = fixture.get("source") or fixture.get("fonte")
        if src:
            out.append(f"**Calendário:** {src}")
    else:
        out.append("**Jogo hipotético** (sem data nem competição: o rival foi escolhido por você)")

    def sample(nm, inf):
        n = len(inf.get("jogos") or [])
        d = inf.get("dias_desde_ultima_escalacao")
        tail = f", a mais recente há {d} dias" if n and d is not None else ""
        return f"{nm}: {n} jogo(s) com escalação{tail}"

    out.append("**Amostra:** " + " · ".join([sample(team, mine or {}), sample(rv, theirs or {})]))
    fe = [x for x in ((mine or {}).get("fonte_elenco"), (theirs or {}).get("fonte_elenco")) if x]
    if fe:
        out.append("**Elencos:** " + " / ".join(dict.fromkeys(fe)))
    return out


def _dot(s: Dict[str, Any], top: float, left: float, color: str, flag: Optional[int] = None) -> str:
    name = str(s.get("jogador") or "vaga")
    short = name if len(name) <= 16 else name.split()[-1]
    q = s.get("qualidade") if "qualidade_fonte" in s else s.get("qualidade", s.get("nota"))
    try:
        qtxt = "—" if q is None or q != q else f"{float(q):.0f}" + ("*" if s.get("qualidade_estimada") else "")
    except (TypeError, ValueError):
        qtxt = "—"
    ring = "#F59E0B" if flag else "#E6F7FF"
    badge = (f'<span style="position:absolute;top:-6px;right:34px;background:#F59E0B;color:#06101F;border-radius:50%;'
             f'width:18px;height:18px;font-size:.7rem;font-weight:800;line-height:18px">{flag}</span>') if flag else ""
    tip = html.escape(f"{name} · {s.get('papel_pt') or s.get('papel') or ''} · "
                      + (f"qualidade {qtxt}" if qtxt != "—" else "sem avaliação no Scout"))
    return (f'<div title="{tip}" style="position:absolute;left:{left:.1f}%;top:{top:.1f}%;transform:translate(-50%,-50%);'
            f'width:104px;text-align:center">{badge}'
            f'<div style="margin:0 auto;width:34px;height:34px;border-radius:50%;background:{color};border:2px solid {ring};'
            f'display:flex;align-items:center;justify-content:center;font-weight:800;color:#fff;font-size:.78rem;'
            f'box-shadow:0 2px 6px rgba(0,0,0,.45)">{qtxt}</div>'
            f'<div style="margin-top:3px;background:rgba(6,16,31,.86);border-radius:6px;padding:1px 5px;font-size:.72rem;'
            f'color:#F5F7FB;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{html.escape(short)}</div></div>')


def unified_quality(xi: List[Dict[str, Any]], team: str) -> List[Dict[str, Any]]:
    """Mostra no campinho o overall do Scout sem recalcular ou descontar encaixe tático."""
    try:
        from src.data_lake.ids import player_core
        from src.scout import snapshot as S
    except Exception:
        return xi
    out = []
    for s in xi or []:
        s = dict(s)
        name = s.get("jogador")
        row = S.find_player(player_core(str(name)), [str(name)], team) if name else None
        q = pd.to_numeric(row.get("qualidade"), errors="coerce") if row else np.nan
        if pd.notna(q):
            s["qualidade"] = round(float(q))
            s["qualidade_fonte"] = "Overall do Scout"
            s["qualidade_estimada"] = False
        else:
            # rodada 28t (TIL-024): sem overall no Scout = "sem avaliação". Antes a nota interna da escalação virava
            # número (cortado em 40–85, o "40*") e parecia a nota oficial do Scout.
            s["qualidade"] = None
            s["qualidade_estimada"] = False
            s["qualidade_fonte"] = "sem avaliação no Scout"
        out.append(s)
    return out


def double_pitch(my_xi: List[Dict[str, Any]], rv_xi: List[Dict[str, Any]], team: str, rival: str,
                 flags: Optional[Dict[str, int]] = None, max_width: int = 640) -> str:
    """Campo em pé: nosso time na metade de baixo atacando para cima (azul); o rival na de cima (vermelho)."""
    pad = 6 if max_width >= 560 else 12          # rodada 28v: no campo compacto o nome da ponta não é cortado
    flags = flags or {}
    my_xi, rv_xi = unified_quality(my_xi, team), unified_quality(rv_xi, rival)
    dots = []
    for s in my_xi or []:
        if s.get("x") is None:
            continue
        top = 96 - float(s["x"]) / 120 * 46
        left = pad + float(s.get("y") or 40) / 80 * (100 - 2 * pad)
        dots.append(_dot(s, top, left, "#2563EB", flags.get(str(s.get("jogador")))))
    for s in rv_xi or []:
        if s.get("x") is None:
            continue
        top = 4 + float(s["x"]) / 120 * 46
        left = 100 - pad - float(s.get("y") or 40) / 80 * (100 - 2 * pad)
        dots.append(_dot(s, top, left, "#DC2626", flags.get(str(s.get("jogador")))))
    stripes = "repeating-linear-gradient(0deg,#0E3B26 0,#0E3B26 7%,#11472E 7%,#11472E 14%)"
    lines = ("position:absolute;border:2px solid rgba(255,255,255,.32)")
    return (f'<div style="position:relative;width:100%;max-width:{int(max_width)}px;margin:0 auto;aspect-ratio:68/105;background:{stripes};'
            f'border:2px solid #4E7A63;border-radius:16px;overflow:hidden">'
            f'<div style="{lines};left:0;right:0;top:50%;border-width:2px 0 0 0"></div>'
            f'<div style="{lines};left:50%;top:50%;width:20%;aspect-ratio:1;border-radius:50%;transform:translate(-50%,-50%)"></div>'
            f'<div style="{lines};left:21%;right:21%;top:0;height:16%;border-top:0"></div>'
            f'<div style="{lines};left:21%;right:21%;bottom:0;height:16%;border-bottom:0"></div>'
            f'<div style="position:absolute;left:10px;top:8px;font-size:.75rem;color:#FCA5A5;font-weight:700">🔴 {html.escape(rival)}</div>'
            f'<div style="position:absolute;left:10px;bottom:8px;font-size:.75rem;color:#93C5FD;font-weight:700">🔵 {html.escape(team)}</div>'
            + "".join(dots) + "</div>")


def finding_card(i: int, f: Dict[str, Any], kind: str = "forcar") -> str:
    color, tag = LEVEL.get(f.get("nivel"), ("#22D3EE", f.get("nivel", "").upper()))
    if f.get("nivel") == "indicio":                  # rodada 28v: diz POR QUE é só indício
        tag += " (composição dos gols)" if f.get("composicao") else " (pouca amostra)" if f.get("amostra_pequena") else ""
    edge = {"forcar": "#22C55E", "proteger": "#EF4444", "estilo": "#22C55E", "evitar": "#EF4444"}.get(kind, color)
    from src.squad.game_plan import is_person   # rodada 28t (TIL-022): "nosso bloco" não é jogador

    if is_person(f.get("atacante")) and str(f.get("defensor") or "").strip():
        who = (f'<div style="font-size:.95rem;font-weight:800;color:#F5F7FB">{html.escape(f.get("atacante", ""))} '
               f'<span style="color:#98A6BF;font-weight:600">×</span> {html.escape(f.get("defensor", ""))}</div>')
    elif is_person(f.get("atacante")):
        who = f'<div style="font-size:.95rem;font-weight:800;color:#F5F7FB">{html.escape(f.get("atacante", ""))}</div>'
    elif str(f.get("defensor") or "").strip() and is_person(f.get("defensor")):
        who = (f'<div style="font-size:.95rem;font-weight:800;color:#F5F7FB"><span style="color:#98A6BF;font-weight:600">'
               f'Alvo (ação coletiva):</span> {html.escape(f.get("defensor", ""))}</div>')
    else:
        who = ""
    return (f'<div style="background:#0B1120;border:1px solid #1E2A44;border-left:5px solid {edge};border-radius:14px;'
            f'padding:.65rem .9rem;margin-bottom:.55rem">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px">'
            f'<div style="font-size:.78rem;color:#22D3EE;font-weight:800;letter-spacing:.05em">{i}. {html.escape(f["titulo"].upper())}</div>'
            f'<span style="font-size:.7rem;font-weight:800;color:#06101F;background:{color};border-radius:8px;'
            f'padding:2px 7px">{tag}</span></div>{who}'
            f'<div style="font-size:.82rem;color:#CBD5E1;margin-top:4px">{html.escape(f["evidencia"])}</div>'
            f'<div style="font-size:.88rem;color:#F5F7FB;margin-top:6px;font-weight:700">{html.escape(f["acao"])}</div>'
            + ("".join(f'<div style="font-size:.8rem;color:#CBD5E1;margin-top:2px">• {html.escape(str(s))}</div>'
                       for s in (f.get("passos") or [])))
            + (f'<div style="font-size:.72rem;color:#A7F3D0;margin-top:3px">Índice fuzzy de exploração {f["fuzzy"]:.0f}/100'
               f'{" · peso aprendido com seus 👍/👎: " + format(f["peso_aprendido"], ".2f") if f.get("peso_aprendido", 1) != 1 else ""}'
               f'</div>' if f.get("fuzzy") is not None else "")
            + f'<div style="font-size:.72rem;color:#7C8BA5;margin-top:3px">Base: {html.escape(f.get("base", ""))}</div></div>')


def target_index(items: List[Dict[str, Any]], limit: int = 6) -> str:
    """Resumo numerado dos confrontos (o número é o mesmo do anel no campo e do cartão abaixo)."""
    li = []
    for i, x in enumerate(items[:limit], 1):
        color, tag = LEVEL.get(x.get("nivel"), ("#22D3EE", str(x.get("nivel") or "").upper()))
        who = " × ".join(t for t in (str(x.get("atacante") or ""), str(x.get("defensor") or "")) if t.strip())
        li.append(f'<div style="display:flex;gap:8px;align-items:baseline;padding:4px 0;border-bottom:1px solid #1E2A44">'
                  f'<span style="background:#F59E0B;color:#06101F;border-radius:50%;min-width:20px;text-align:center;'
                  f'font-size:.75rem;font-weight:800">{i}</span><span style="flex:1;color:#F5F7FB;font-size:.88rem">'
                  f'{html.escape(str(x.get("titulo") or ""))}{" — " + html.escape(who) if who else ""}</span>'
                  f'<span style="font-size:.7rem;color:{color};font-weight:800">{html.escape(tag)}</span></div>')
    return "".join(li)


def grid_rows(n: int, per_row: int = 3) -> List[List[int]]:
    """Índices dos cartões em linhas de `per_row` (TIL-UX-088): cada linha é uma fila de colunas do Streamlit, que no
    celular empilham em uma coluna. A altura de uma linha é a do maior cartão dela — o vazio fica limitado à linha."""
    per_row = max(1, int(per_row))
    return [list(range(i, min(n, i + per_row))) for i in range(0, max(0, int(n)), per_row)]


def per_row_for(n: int) -> int:
    """1 cartão ocupa a largura; 2 e 4 em duas colunas; 3, 5, 6+ em três."""
    return 1 if n <= 1 else 2 if n in (2, 4) else 3


def render_win_block(st, team: str, rival: str, xm, xr, fm: str, fr: str, flags: Dict[str, int], mu: Dict[str, Any],
                     plan_md: Optional[str] = None, buttons=None, key: str = "") -> None:
    """TIL-UX-088 — 'Onde ganhar o jogo' sem buraco: 1ª faixa = campo COMPACTO + plano/resumo ao lado (alturas parecidas);
    depois os cartões em grade de largura inteira (1–3 por linha conforme a quantidade); 'Onde NÃO deixar o jogo ir'
    no mesmo molde. `buttons(i, item)` desenha os 👍/👎 de cada cartão (vem da página)."""
    pc, sc = st.columns([1, 1.3])
    with pc:
        st.markdown(double_pitch(xm, xr, f"{team} ({fm})", f"{rival} ({fr})", flags, max_width=380), unsafe_allow_html=True)
        st.caption("Número no círculo = qualidade (0–100, a mesma do Scout); “—” = sem avaliação no Scout (nenhum número é "
                   "inventado). Anel laranja com número = defensor deles marcado como alvo (o mesmo número do cartão "
                   "abaixo). Passe o mouse para ver nome e posição.")
    with sc:
        if plan_md:
            st.markdown("#### 📝 Plano de jogo — leitura do cenário e o que fazer")
            with st.container(border=True):
                st.markdown(plan_md)
        elif mu.get("forcar"):
            st.markdown("#### ⚔️ Resumo dos confrontos")
            st.markdown(target_index(mu["forcar"]), unsafe_allow_html=True)
    st.markdown("#### ⚔️ Onde ganhar o jogo")
    st.caption("Nossa qualidade contra o defeito deles, pelos últimos jogos: duelos 1×1, combinações (cruzamento + "
               "cabeceio, bola longa nas costas, pressão no pivô…) e de onde saem os gols deles. No máximo 2 dicas do "
               "mesmo tipo. 🔥 = escancarado (topo × fundo da base); ✅ = claro; 🔎 = indício. São hipóteses para "
               "testar, não certezas. " + str(mu.get("base", "")))
    force = list(mu.get("forcar") or [])[:6]
    style = list(mu.get("estilo") or [])[:3]
    if not (force or style):
        st.info("Nenhum confronto com vantagem clara nos números dos últimos jogos — veja 'Onde atacar' para as "
                "fragilidades gerais do rival.")
    cards = [(i, x, "forcar") for i, x in enumerate(force, 1)] + [("★", x, "estilo") for x in style]
    _grid(st, cards, buttons)
    prot = (list(mu.get("proteger") or [])[:4] + list(mu.get("evitar") or [])[:2])
    if prot:
        st.markdown("#### 🛡️ Onde NÃO deixar o jogo ir (força deles × nosso ponto fraco)")
        _grid(st, [(i, x, "proteger" if x.get("tipo") == "duelo" else "evitar") for i, x in enumerate(prot, 1)], None)


def _grid(st, cards, buttons=None) -> None:
    rows = grid_rows(len(cards), per_row_for(len(cards)))
    for row in rows:
        cols = st.columns(per_row_for(len(cards)))
        for c, k in zip(cols, row):
            i, x, kind = cards[k]
            with c:
                st.markdown(finding_card(i, x, kind), unsafe_allow_html=True)
                if buttons is not None and kind == "forcar":
                    buttons(i, x)
