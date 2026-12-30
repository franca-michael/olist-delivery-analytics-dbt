"""Plotly figures of the OTIF dashboard, all with the same dark theme."""

import pandas as pd
import plotly.graph_objects as go

# paleta: o roxo é a marca do dashboard; verde e coral só para bom e ruim
PURPLE = "#7C6CF2"
GREEN = "#2BB39A"
CORAL = "#F07A4A"
GREY = "#5B6275"
TEXT = "#C9CEDA"
MUTED = "#8A91A3"
GRID = "rgba(255, 255, 255, 0.06)"

FONT = dict(family="Inter, Segoe UI, sans-serif", size=12, color=TEXT)


def _base_layout(fig: go.Figure, height: int, legend: bool = False) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=FONT,
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=MUTED)),
        hoverlabel=dict(bgcolor="#1B1F2A", bordercolor="#2A2F3C", font=FONT),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=GRID, tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED))
    return fig


def monthly_outcomes_chart(monthly: pd.DataFrame) -> go.Figure:
    """Stacked area: finalized orders per month, split by outcome."""
    fig = go.Figure()
    for outcome, color in [("OTIF", PURPLE), ("Late", CORAL), ("Not delivered", GREY)]:
        fig.add_trace(
            go.Scatter(
                x=monthly.index,
                y=monthly[outcome],
                name=outcome,
                mode="lines",
                stackgroup="orders",
                line=dict(width=1.5, color=color),
                hovertemplate=f"{outcome}: %{{y:,}} orders<extra></extra>",
            )
        )
    fig.update_xaxes(dtick="M2", tickformat="%b %y")
    _base_layout(fig, height=340, legend=True)
    fig.update_layout(legend=dict(traceorder="normal"))
    return fig


def otif_bridge_chart(bridge: pd.DataFrame) -> go.Figure:
    """Waterfall from finalized orders to OTIF orders."""
    fig = go.Figure(
        go.Waterfall(
            x=bridge["step"],
            y=bridge["value"],
            measure=bridge["measure"],
            text=[f"{abs(v):,}" for v in bridge["value"]],
            textposition="outside",
            textfont=dict(color=TEXT),
            increasing=dict(marker=dict(color=PURPLE)),
            decreasing=dict(marker=dict(color=CORAL)),
            totals=dict(marker=dict(color=GREEN)),
            connector=dict(line=dict(color=GRID, width=1)),
            hovertemplate="%{x}: %{text} orders<extra></extra>",
        )
    )
    fig.update_yaxes(rangemode="tozero")
    fig.update_xaxes(tickangle=0, tickfont=dict(size=11))
    return _base_layout(fig, height=340)


def purchase_heatmap_chart(heatmap: pd.DataFrame) -> go.Figure:
    """Orders by weekday and hour of purchase."""
    fig = go.Figure(
        go.Heatmap(
            z=heatmap.values,
            x=[f"{h:02d}:00" for h in heatmap.columns],
            y=heatmap.index,
            colorscale=[[0, "#1E1B3A"], [0.5, "#4B3FC0"], [1, "#B9B1FF"]],
            xgap=2,
            ygap=2,
            showscale=False,
            hovertemplate="%{y} %{x}: %{z:,} orders<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(dtick=2)
    return _base_layout(fig, height=270)


def otif_by_state_chart(states: pd.DataFrame) -> go.Figure:
    """Horizontal bars, worst state at the top, colored by distance to the overall OTIF."""
    overall = (states["otif_pct"] * states["finalized"]).sum() / states["finalized"].sum()
    colors = [CORAL if v < overall else PURPLE for v in states["otif_pct"]]
    fig = go.Figure(
        go.Bar(
            x=states["otif_pct"],
            y=states.index,
            orientation="h",
            marker=dict(color=colors),
            text=[f"{v:.1f}%" for v in states["otif_pct"]],
            textposition="outside",
            textfont=dict(color=TEXT),
            customdata=states[["finalized", "days_early"]].values,
            hovertemplate=(
                "%{y}: %{x:.1f}% OTIF<br>%{customdata[0]:,} finalized orders"
                "<br>%{customdata[1]:.1f} days early on average<extra></extra>"
            ),
        )
    )
    fig.add_vline(x=overall, line=dict(color=MUTED, dash="dot", width=1))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(range=[max(0, states["otif_pct"].min() - 10), 100], ticksuffix="%")
    return _base_layout(fig, height=max(260, 26 * len(states)))
