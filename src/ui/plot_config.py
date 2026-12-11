"""
Rodada 20 — gráficos sem barra de ferramentas e sem zoom.

A barra do Plotly (câmera, lupa, setas, casinha) aparecia por cima dos títulos e, no celular, qualquer toque
arrastava/ampliava o campinho. Aqui o `plotly_chart` do Streamlit é envolvido UMA vez: toda figura sai sem a barra,
sem zoom por rolagem/duplo toque e com os eixos travados (o passar do dedo/mouse continua mostrando os valores).
"""

from __future__ import annotations

NO_TOOLS = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False, "showTips": False}


def polar_hover(scale_max: float) -> str:
    """Rodada 28m: o radar mostrava 'r=100 θ=Finalização' sem explicação."""
    if scale_max <= 10.5:
        unit = "%{r:.1f} de 10"
    elif scale_max <= 20.5:
        unit = "%{r:.0f} de 20 (atributo 1–20 medido nos jogos)"
    else:
        unit = ("%{r:.0f} de 100 — percentil: melhor que %{r:.0f}% dos jogadores da mesma posição "
                "(100 = o melhor da régua)")
    return "<b>%{theta}</b><br>" + unit + "<extra>%{fullData.name}</extra>"


def explain_polar(fig) -> None:
    try:
        rng = getattr(fig.layout.polar.radialaxis, "range", None)
        top = float(rng[1]) if rng else None
    except Exception:
        top = None
    for tr in fig.data:
        if getattr(tr, "type", "") != "scatterpolar" or getattr(tr, "hovertemplate", None):
            continue
        try:
            vals = [float(v) for v in (tr.r or []) if v is not None]
        except Exception:
            vals = []
        tr.hovertemplate = polar_hover(top if top else (max(vals) if vals else 100))


def lock_figure(figure):
    try:
        import plotly.graph_objects as go

        fig = go.Figure(figure)
        fig.update_layout(dragmode=False)
        fig.update_xaxes(fixedrange=True)
        fig.update_yaxes(fixedrange=True)
        explain_polar(fig)
        return fig
    except Exception:
        return figure


def install() -> None:
    import streamlit as st
    from streamlit.delta_generator import DeltaGenerator

    if getattr(DeltaGenerator.plotly_chart, "_til_locked", False):
        return
    original = DeltaGenerator.plotly_chart

    def plotly_chart(self, figure_or_data, *args, **kwargs):
        cfg = dict(kwargs.pop("config", None) or {})
        for k, v in NO_TOOLS.items():
            cfg.setdefault(k, v)
        kwargs["config"] = cfg
        return original(self, lock_figure(figure_or_data), *args, **kwargs)

    plotly_chart._til_locked = True
    DeltaGenerator.plotly_chart = plotly_chart
    st.plotly_chart = lambda *a, **k: plotly_chart(st._main, *a, **k)
