"""Ortak Plotly grafikleri (koyu tema uyumlu)."""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

PALETTE = ["#00C896", "#3498DB", "#FFB020", "#FF4B4B", "#A66CFF", "#2ED3E6"]
GRID = "#262a35"


def _style(fig, height=380, legend=True):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#E0E6ED"),
        height=height, margin=dict(l=10, r=10, t=40, b=10), showlegend=legend,
        legend=dict(orientation="h", y=-0.18),
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID)
    return fig


def radar(names, criteria, util, title="Kriter performansı (1 = en iyi)"):
    fig = go.Figure()
    cats = list(criteria) + [criteria[0]]
    for i, n in enumerate(names):
        if np.isnan(util[i]).any():
            continue
        vals = list(util[i]) + [util[i][0]]
        fig.add_trace(go.Scatterpolar(r=vals, theta=cats, fill="toself", name=n, opacity=0.55,
                                      line=dict(color=PALETTE[i % len(PALETTE)])))
    fig.update_layout(title=title, polar=dict(
        bgcolor="rgba(0,0,0,0)",
        radialaxis=dict(range=[0, 1], gridcolor=GRID, tickfont=dict(size=9)),
        angularaxis=dict(gridcolor=GRID)))
    return _style(fig, 400)


def score_bar(names, scores, title="TOPSIS uygunluk skoru"):
    s = np.asarray(scores, float)
    order = np.argsort(-np.nan_to_num(s, nan=-1.0))
    xs = [0.0 if np.isnan(s[i]) else float(s[i]) for i in order]
    text = ["Elendi" if np.isnan(s[i]) else f"{s[i]:.3f}" for i in order]
    colors = [PALETTE[0] if (k == 0 and not np.isnan(s[i])) else "#3b4a5a" for k, i in enumerate(order)]
    fig = go.Figure(go.Bar(x=xs[::-1], y=[names[i] for i in order][::-1], orientation="h",
                           text=text[::-1], textposition="outside", marker_color=colors[::-1]))
    fig.update_xaxes(range=[0, 1.12])
    fig.update_layout(title=title)
    return _style(fig, 300, legend=False)


def sweep_chart(grid, S, names, crit_name, current_w):
    fig = go.Figure()
    for j, n in enumerate(names):
        if np.all(np.isnan(S[:, j])):
            continue
        fig.add_trace(go.Scatter(x=grid, y=S[:, j], mode="lines", name=n,
                                 line=dict(color=PALETTE[j % len(PALETTE)], width=3)))
    fig.add_vline(x=current_w, line_dash="dash", line_color="#FFB020",
                  annotation_text="mevcut ağırlık", annotation_position="top")
    fig.update_layout(title=f"Duyarlılık: '{crit_name}' ağırlığı değişirse skorlar",
                      xaxis_title=f"{crit_name} ağırlığı", yaxis_title="TOPSIS skoru")
    return _style(fig, 380)


def winprob_bar(names, probs, title="Ağırlık belirsizliği altında 1. gelme olasılığı"):
    p = np.asarray(probs, float) * 100
    fig = go.Figure(go.Bar(x=list(names), y=p, text=[f"%{v:.0f}" for v in p], textposition="outside",
                           marker_color=[PALETTE[i % len(PALETTE)] for i in range(len(names))]))
    fig.update_yaxes(range=[0, 112], title="olasılık (%)")
    fig.update_layout(title=title)
    return _style(fig, 340, legend=False)


def donut(labels, values, title="AHP ağırlıkları"):
    fig = go.Figure(go.Pie(labels=list(labels), values=[float(v) for v in values], hole=0.6,
                           marker=dict(colors=PALETTE[:len(labels)]), textinfo="label+percent"))
    fig.update_layout(title=title)
    return _style(fig, 300, legend=False)


def finish(fig, height=380, legend=True):
    """Sayfalarda özel çizilen şekillere aynı temayı uygular."""
    return _style(fig, height, legend)
