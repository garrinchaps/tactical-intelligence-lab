"""Rodada 29 — páginas PÚBLICAS da vitrine (abrem sem login quando `TIL_VITRINE=1`).

Regras (ver `src/ui/vitrine.py` e `docs/TIL_SECURITY_AND_PRIVACY.md`):
* nada aqui abre a base privada, chama `get_service`, `prefetch` ou o pré-aquecimento;
* números vêm só de `public/vitrine_publica.json` (contagens agregadas + resultados de fontes ALLOW/ATTRIB),
  saneado na leitura; arquivo ausente = "ainda não publicado" (nunca um número inventado);
* todo texto de dado passa por `html.escape`.
"""
from __future__ import annotations

import html
import os
from typing import Dict, Optional

import streamlit as st

from src.data_hub import license_policy as lic
from src.tools import vitrine_publica as VP
from src.ui.glossary import GLOSSARY

PRODUCTS_PUBLIC = [
    ("💬", "TIL Intelligence", "Assistente que responde perguntas de futebol com números conferidos e busca de jogos, "
     "times e jogadores.", True),
    ("🎯", "Scout", "Mercado e recrutamento: qualidade e potencial por função, viabilidade da contratação, janela de "
     "transferências.", True),
    ("🏟️", "MatchLab", "Partida por dentro: lances, xT, redes de passe, mapas de chutes, comparação de jogos e times.", True),
    ("📋", "SquadLab", "Escalação, pré-jogo contra o próximo rival, plano de jogo e carga recente dos atletas.", True),
    ("🗄️", "DataLab", "De onde vem cada número: fontes, frescor, cobertura e licenças.", True),
    ("🎓", "Academia", "Metodologia, glossário e cobertura da base — aberta a todos.", False),
]

METHODS = [
    ("Níveis de dado", "Cada partida tem um nível: 🟢 lances (cada ação com coordenadas), 📊 estatísticas (totais do "
     "jogo e por jogador) ou 📄 só placar. A tela sempre diz em que nível está — o que a fonte não mede aparece como "
     "lacuna, nunca como zero."),
    ("Mesma partida, várias fontes", "Um jogo pode vir de duas fontes. Consideramos a mesma partida quando a data bate "
     "(±1 dia) e os times são os mesmos. Quando as fontes discordam, a divergência é registrada; nunca tiramos média."),
    ("Coordenadas", "Lances no padrão 120 × 80 (StatsBomb), com o ataque sempre para a direita, para comparar jogos de "
     "fontes diferentes no mesmo campo."),
    ("Estimativa diz que é estimativa", "Previsões de placar (Poisson com correção de Dixon-Coles), notas e potenciais "
     "são modelos. Cada uma traz o método, a amostra e a margem — e o texto diz que é estimativa."),
    ("Números conferidos", "As respostas do Assistente passam por um verificador que confere cada número contra os "
     "dados do jogo; número que não confere sai do texto."),
    ("O que não medimos", "Nenhuma fonte aberta traz dados físicos de rastreamento (velocidade, distância, mapa de "
     "calor) da maioria das ligas. Quando a pergunta depende disso, a resposta diz que não há o dado."),
]


def _e(v) -> str:
    return html.escape(str(v if v is not None else "—"), quote=True)


def _fmt(n) -> str:
    return "—" if n is None else f"{int(n):,}".replace(",", ".")


def _hero(kicker: str, title: str, sub: str) -> None:
    st.markdown(f"<div class='til-vit-hero'><div class='k'>{_e(kicker)}</div><h1>{_e(title)}</h1>"
                f"<p>{_e(sub)}</p></div>", unsafe_allow_html=True)


CSS = """
<style>
.til-vit-hero { padding: 18px 20px; border: 1px solid #1E2A44; border-radius: 18px; margin: 6px 0 16px 0;
  background: linear-gradient(135deg, rgba(34,211,238,.10), rgba(59,130,246,.06) 55%, rgba(9,13,22,.9)); }
.til-vit-hero .k { color: #22D3EE; font-size: .78rem; letter-spacing: .08em; text-transform: uppercase; font-weight: 700; }
.til-vit-hero h1 { margin: 4px 0 6px 0; font-size: 1.9rem; color: #F5F7FB; }
.til-vit-hero p { color: #94A3B8; margin: 0; max-width: 760px; }
.til-vit-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin: 8px 0 16px 0; }
.til-vit-card { border: 1px solid #1E2A44; border-radius: 14px; padding: 12px 14px; background: #0F1626; }
.til-vit-card .t { font-weight: 800; color: #E2E8F0; } .til-vit-card .d { color: #94A3B8; font-size: .88rem; margin-top: 4px; }
.til-vit-card .b { display: inline-block; margin-top: 8px; font-size: .72rem; padding: 2px 8px; border-radius: 999px;
  border: 1px solid #1E2A44; color: #94A3B8; } .til-vit-card .b.pub { color: #22D3EE; border-color: #22D3EE; }
.til-vit-ficticio { border: 2px dashed #F59E0B; color: #FBBF24; border-radius: 12px; padding: 8px 12px; margin: 6px 0 12px 0;
  font-weight: 700; }
.til-vit-scroll { overflow-x: auto; max-width: 100%; }
.til-vit-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 6px 0 14px 0; }
.til-vit-kpi { border: 1px solid #1E2A44; border-radius: 14px; padding: 10px 12px; background: #0F1626; }
.til-vit-kpi .v { font-size: 1.4rem; font-weight: 800; color: #F5F7FB; } .til-vit-kpi .l { color: #94A3B8; font-size: .8rem; }
@media (max-width: 760px) { .til-vit-grid { grid-template-columns: 1fr; } .til-vit-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .til-vit-hero h1 { font-size: 1.35rem; } .til-vit-logo { margin-top: 2.4rem; }
  [data-testid="stPageLink"], [data-testid="stPageLink"] > * { width: auto !important; flex: 0 0 auto !important; } }
</style>
"""


def top_bar(pages: Dict[str, object]) -> None:
    """Barra da vitrine: só páginas públicas + Entrar. Nenhuma tela privada é listada para o anônimo."""
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("<div class='til-vit-logo' style='padding-top:4px;font-weight:800;color:#22D3EE'>⚽ Tactical Intelligence Lab</div>",
                unsafe_allow_html=True)
    # linha horizontal que QUEBRA sozinha no celular (as colunas se sobrepunham ao logo em 390 px)
    with st.container(horizontal=True, gap="small"):
        for key, label, icon in (("inicio", "Início", "🏠"), ("academia", "Academia", "🎓"),
                                 ("cobertura", "Cobertura", "📊"), ("demonstracao", "Demonstração", "🧪"),
                                 ("entrar", "Entrar", "🔐")):
            if pages.get(key) is not None:
                st.page_link(pages[key], label=label, icon=icon)
    st.markdown('<div class="til-glow"></div>', unsafe_allow_html=True)


def login_banner(pages: Dict[str, object]) -> None:
    """Acima do formulário do gate: diz que a área é restrita e oferece a volta à vitrine."""
    st.markdown(CSS, unsafe_allow_html=True)
    st.info("🔐 Esta área do laboratório exige login. Dados de fontes de uso pessoal (estatísticas, escalações, "
            "Scout) só aparecem para contas autorizadas.")
    if pages.get("inicio") is not None:
        st.page_link(pages["inicio"], label="← Voltar à vitrine pública", icon="🏠")


def _contact() -> str:
    v = os.getenv("TIL_VITRINE_CONTATO", "")
    if not v:
        try:
            v = str(st.secrets.get("TIL_VITRINE_CONTATO", "") or "")
        except Exception:                                 # noqa: BLE001
            v = ""
    return v.strip()[:200]


def render_home(pages: Dict[str, object]) -> None:
    _hero("Laboratório de análise tática de futebol", "Tactical Intelligence Lab",
          "Um laboratório pessoal que junta várias fontes abertas de futebol e responde perguntas táticas com números "
          "conferidos — sem inventar dado: lacuna aparece como lacuna, e estimativa diz que é estimativa.")
    st.markdown("#### O que o laboratório faz")
    cards = "".join(
        f"<div class='til-vit-card'><div class='t'>{ic} {_e(n)}</div><div class='d'>{_e(d)}</div>"
        f"<span class='b{'' if lock else ' pub'}'>{'🔐 exige login' if lock else '🌐 aberto'}</span></div>"
        for ic, n, d, lock in PRODUCTS_PUBLIC)
    st.markdown(f"<div class='til-vit-grid'>{cards}</div>", unsafe_allow_html=True)
    st.markdown("#### Como trabalhamos")
    for t, d in METHODS[:4]:
        st.markdown(f"- **{_e(t)}** — {_e(d)}")
    st.markdown("#### Veja um exemplo")
    a, b, c = st.columns(3)
    for col, key, label, icon in ((a, "demonstracao", "Demonstração com dados abertos", "🧪"),
                                  (b, "cobertura", "Tamanho e cobertura da base", "📊"),
                                  (c, "academia", "Metodologia e glossário", "🎓")):
        if pages.get(key) is not None:
            col.page_link(pages[key], label=label, icon=icon, width="stretch")
    st.markdown("#### Como pedir acesso")
    contact = _contact()
    st.markdown("A área completa (Assistente, Scout, Escalação, jogos com estatísticas) usa dados de fontes de **uso "
                "pessoal**, que não podem ser abertos ao público. Por isso ela exige uma conta autorizada pelo dono do "
                "laboratório (normalmente com código de convite)."
                + (f" Contato: {_e(contact)}." if contact else " Peça o convite a quem administra o laboratório."))
    st.caption("Fontes e licenças: a parte aberta mostra só dados de licença aberta (CC0, CC BY com crédito) e contagens "
               "agregadas da base. Veja a Academia › Fontes e licenças.")


def render_academia(pages: Dict[str, object]) -> None:
    _hero("Academia", "Metodologia e glossário", "Como cada número do laboratório é feito, em linguagem de futebol.")
    st.markdown("#### Metodologia")
    for t, d in METHODS:
        with st.expander(t):
            st.markdown(_e(d))
    st.markdown("#### Glossário")
    for term, text in GLOSSARY.items():
        st.markdown(f"**{_e(term)}** — {_e(text)}")
    st.markdown("#### Fontes e licenças")
    rows = "".join(f"<tr><td>{_e(r['nome'])}</td><td>{_e(r['licenca'])}</td><td>{_e(r['uso'])}</td>"
                   f"<td>{'sim' if r['nivel'] in lic.PUBLIC else 'não'}</td></tr>"
                   for r in lic.registry_rows(lic.PROFILE_PUBLIC))
    st.markdown("<div class='til-vit-scroll'><table class='fm-facts'><tr><th>Fonte</th><th>Licença</th><th>Uso no "
                f"laboratório</th><th>Aparece na parte aberta?</th></tr>{rows}</table></div>", unsafe_allow_html=True)
    for src, credit in lic.ATTRIBUTION.items():
        st.caption(f"Crédito obrigatório ({src}): {credit}")


def _ficticio(data: dict) -> None:
    if data.get("ficticio"):
        st.markdown("<div class='til-vit-ficticio'>⚠️ DADOS FICTÍCIOS — arquivo de teste, não é a base real.</div>",
                    unsafe_allow_html=True)


def _missing(what: str) -> None:
    st.info(f"{what} ainda não foram publicadas nesta vitrine. O dono gera o arquivo público com "
            "`python -m src.tools.vitrine_publica` (só contagens e fontes abertas).")


def render_cobertura(pages: Dict[str, object], data: Optional[dict] = None) -> None:
    _hero("Cobertura", "O tamanho real da base", "Quantas partidas o laboratório tem, de quais fontes e em que nível.")
    data = VP.load() if data is None else data
    if not data:
        _missing("As contagens da base")
        return
    _ficticio(data)
    cov = data.get("cobertura") or {}
    kpis = [("Registros de partida", cov.get("total_registros")), ("Com lances", cov.get("com_lances")),
            ("Com estatísticas", cov.get("com_estatisticas")), ("Só placar", cov.get("so_placar"))]
    st.markdown("<div class='til-vit-kpis'>" + "".join(
        f"<div class='til-vit-kpi'><div class='v'>{_fmt(v)}</div><div class='l'>{_e(l)}</div></div>" for l, v in kpis)
        + "</div>", unsafe_allow_html=True)
    st.caption(f"Contagem feita pelo laboratório em {_e(data.get('gerado_em'))} · origem: {_e(data.get('origem'))}. "
               "São registros de partida: a mesma partida vinda de duas fontes conta duas vezes. Só números "
               "agregados — nenhum dado das partidas (times, placares, jogadores) de fonte de uso pessoal é mostrado.")
    reg = {r["fonte"]: r for r in lic.REGISTRY}
    st.markdown("#### Por fonte")
    rows = "".join(
        f"<tr><td>{_e((reg.get(r['fonte']) or {}).get('nome', r['fonte']))}</td>"
        f"<td>{_e((reg.get(r['fonte']) or {}).get('licenca', 'licença não conferida'))}</td>"
        f"<td style='text-align:right'>{_fmt(r['registros'])}</td><td>{_e(r.get('ultima'))}</td></tr>"
        for r in cov.get("por_fonte") or [])
    st.markdown("<div class='til-vit-scroll'><table class='fm-facts'><tr><th>Fonte</th><th>Licença</th>"
                f"<th>Registros</th><th>Última partida</th></tr>{rows}</table></div>", unsafe_allow_html=True)
    st.markdown("#### Por competição (maiores)")
    rows = "".join(
        f"<tr><td>{_e(r['competicao'])}</td><td style='text-align:right'>{_fmt(r['registros'])}</td>"
        f"<td style='text-align:right'>{_fmt(r['com_lances'])}</td>"
        f"<td style='text-align:right'>{_fmt(r['com_estatisticas'])}</td><td>{_e(', '.join(r['fontes']) or '—')}</td></tr>"
        for r in cov.get("por_competicao") or [])
    st.markdown("<div class='til-vit-scroll'><table class='fm-facts'><tr><th>Competição</th><th>Registros</th>"
                f"<th>Com lances</th><th>Com estatísticas</th><th>Fontes</th></tr>{rows}</table></div>",
                unsafe_allow_html=True)


def render_demo(pages: Dict[str, object], data: Optional[dict] = None) -> None:
    _hero("Demonstração", "Resultados de fontes abertas",
          "Uma amostra do que o laboratório lê, só com fontes de licença aberta (CC0 e CC BY com crédito).")
    data = VP.load() if data is None else data
    rows = [r for r in ((data or {}).get("demonstracao") or {}).get("resultados") or []
            if VP.is_public_source(r.get("fonte"))]                     # 2ª barreira (o arquivo já vem saneado)
    if not data or not rows:
        _missing("As demonstrações")
        return
    _ficticio(data)
    reg = {r["fonte"]: r for r in lic.REGISTRY}
    body = "".join(
        f"<tr><td>{_e(r.get('data'))}</td><td>{_e(r.get('competicao'))}</td><td>{_e(r['mandante'])}</td>"
        f"<td style='text-align:center;font-weight:800'>{int(r['gols_mandante'])} x {int(r['gols_visitante'])}</td>"
        f"<td>{_e(r['visitante'])}</td><td>{_e((reg.get(r['fonte']) or {}).get('nome', r['fonte']))}</td></tr>"
        for r in rows)
    st.markdown("<div class='til-vit-scroll'><table class='fm-facts'><tr><th>Data</th><th>Competição</th>"
                f"<th>Mandante</th><th>Placar</th><th>Visitante</th><th>Fonte</th></tr>{body}</table></div>",
                unsafe_allow_html=True)
    used = sorted({r["fonte"] for r in rows})
    for s in used:
        r = reg.get(s) or {}
        credit = lic.ATTRIBUTION.get(s) or f"{r.get('nome', s)} — {r.get('licenca', 'licença não conferida')}"
        st.caption(f"Fonte: {credit}" + (f" · {r['url']}" if r.get("url") else ""))
    st.caption("Análises completas (lances, xT, redes de passe, Scout) usam também fontes de uso pessoal e ficam na "
               "área com login.")


RENDER = {"inicio": render_home, "academia": render_academia, "cobertura": render_cobertura,
          "demonstracao": render_demo}


def render(kind: str, pages: Dict[str, object]) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    RENDER.get(kind, render_home)(pages)
