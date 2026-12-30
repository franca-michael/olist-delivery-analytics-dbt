"""OTIF dashboard: how often the marketplace keeps its delivery promise.

Run from the repository root:
    poetry run streamlit run src/dashboard.py

Reads fct_orders, mart_otif_by_seller_month and dim_sellers (see the otif_dashboard
exposure in dbt). No business rule is calculated here.
"""

import pandas as pd
import streamlit as st

import dashboard_charts as charts
import dashboard_data as data

st.set_page_config(page_title="OTIF · Olist Delivery Analytics", page_icon="📦", layout="wide")

PERIODS = {"6M": 6, "12M": 12, "24M": 24, "All": None}
MIN_STATE_ORDERS = 30
MIN_SELLER_ORDERS = 10
PLOTLY_CONFIG = {"displayModeBar": False}


@st.cache_data(ttl=3600, show_spinner="Loading the marts...")
def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    return data.load_orders(), data.load_seller_months()


def fmt_pct(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f}%"


def delta(current: float | None, previous: float | None, unit: str) -> str | None:
    if current is None or previous is None:
        return None
    return f"{current - previous:+.1f} {unit}"


def header(title: str, subtitle: str) -> None:
    st.markdown(f"**{title}**")
    st.caption(subtitle)


try:
    orders, seller_months = load()
except Exception as error:  # banco fora do ar ou dbt ainda não rodado
    st.error(
        "Could not read the marts. Start the databases (`docker compose up -d`) "
        f"and run `dbt build` first.\n\n`{error}`"
    )
    st.stop()

# ---------- cabeçalho e filtros ----------
title_col, filter_col = st.columns([3, 2], vertical_alignment="bottom")
with title_col:
    st.title("📦 Delivery promise · OTIF")
    st.caption("On Time In Full by promised month · Olist public dataset · built on dbt marts")

with filter_col:
    period_col, state_col = st.columns([4, 5])
    period = period_col.segmented_control("Period", list(PERIODS), default="12M") or "12M"
    states = state_col.multiselect(
        "Delivery state",
        sorted(orders["delivery_state"].dropna().unique()),
        placeholder="All states",
    )

start, end = data.month_window(data.complete_months(orders), PERIODS[period])
if PERIODS[period] is None:
    # "All" começa no primeiro mês com pedidos, mesmo os meses de pouco volume de 2016
    start = orders["reference_month"].min()
prev_start, prev_end = data.previous_window(start, end)

current = data.filter_orders(orders, start, end, states)
previous = data.filter_orders(orders, prev_start, prev_end, states)

if current["is_finalized"].sum() == 0:
    st.warning("No finalized orders for this filter.")
    st.stop()

kpis = data.compute_kpis(current)
prev_kpis = data.compute_kpis(previous)
monthly = data.monthly_outcomes(current)
has_previous = PERIODS[period] is not None and prev_kpis.finalized > 0
vs = "vs. previous period" if has_previous else None

# ---------- KPIs ----------
st.markdown("#### Delivery performance")
k1, k2, k3, k4 = st.columns(4)
k1.metric(
    "OTIF",
    fmt_pct(kpis.otif_pct),
    delta(kpis.otif_pct, prev_kpis.otif_pct, "pts") if has_previous else None,
    delta_description=vs,
    chart_data=monthly["otif_pct"].round(1).tolist(),
    chart_type="area",
    border=True,
    help="Finalized orders delivered on time and in full. Rule documented in dbt docs.",
)
k2.metric(
    "On time",
    fmt_pct(kpis.on_time_pct),
    delta(kpis.on_time_pct, prev_kpis.on_time_pct, "pts") if has_previous else None,
    delta_description=vs,
    chart_data=monthly["on_time_pct"].round(1).tolist(),
    chart_type="area",
    border=True,
    help="Delivered by the end of the promised day.",
)
k3.metric(
    "Days of slack",
    "–" if kpis.days_early is None else f"{kpis.days_early:.1f} days",
    delta(kpis.days_early, prev_kpis.days_early, "days") if has_previous else None,
    delta_color="off",
    delta_description=vs,
    chart_data=monthly["days_early"].round(1).tolist(),
    chart_type="bar",
    border=True,
    help="How many days before the promised date the average order arrives. "
    "A large slack means a padded promise, not only a fast operation.",
)
k4.metric(
    "Finalized orders",
    f"{kpis.finalized:,}",
    f"{100 * (kpis.finalized / prev_kpis.finalized - 1):+.1f}%" if has_previous else None,
    delta_color="off",
    delta_description=vs,
    chart_data=monthly["finalized"].tolist(),
    chart_type="bar",
    border=True,
    help="Denominator: delivered, canceled or unavailable. Orders in transit are out.",
)

# ---------- tendência e ponte ----------
trend_col, bridge_col = st.columns([3, 2])
with trend_col, st.container(border=True):
    header("Outcome of finalized orders", "Orders per promised month, by result")
    st.plotly_chart(charts.monthly_outcomes_chart(monthly), config=PLOTLY_CONFIG)
with bridge_col, st.container(border=True):
    header("OTIF bridge", "From finalized orders to OTIF: where orders fail the rule")
    st.plotly_chart(charts.otif_bridge_chart(data.otif_bridge(current)), config=PLOTLY_CONFIG)

# ---------- mapa de calor ----------
with st.container(border=True):
    header("When customers buy", "Orders by weekday and hour of purchase (lighter = more orders), for the filters above")
    st.plotly_chart(charts.purchase_heatmap_chart(data.purchase_heatmap(current)), config=PLOTLY_CONFIG)

# ---------- estados e vendedores ----------
state_col, seller_col = st.columns([2, 3])
with state_col, st.container(border=True):
    header("OTIF by state", f"States with at least {MIN_STATE_ORDERS} finalized orders; dotted line = overall")
    by_state = data.otif_by_state(current, MIN_STATE_ORDERS)
    if by_state.empty:
        st.info("Not enough orders per state for this filter.")
    else:
        st.plotly_chart(charts.otif_by_state_chart(by_state), config=PLOTLY_CONFIG)

with seller_col, st.container(border=True):
    header("Sellers with the lowest OTIF", f"At least {MIN_SELLER_ORDERS} finalized orders in the period")
    worst = data.worst_sellers(seller_months, start, end, states, MIN_SELLER_ORDERS)
    if worst.empty:
        st.info("No seller reaches the minimum number of orders for this filter.")
    else:
        st.dataframe(
            worst,
            hide_index=True,
            column_config={
                "seller": st.column_config.TextColumn("Seller", help="First 8 characters of seller_id"),
                "seller_city": "City",
                "seller_state": "State",
                "orders": st.column_config.NumberColumn("Orders", format="%d"),
                "otif_pct": st.column_config.ProgressColumn(
                    "OTIF", format="%.1f%%", min_value=0, max_value=100
                ),
                "trend": st.column_config.LineChartColumn("Monthly OTIF", y_min=0, y_max=100),
            },
        )

st.caption(
    f"Period: {start:%b %Y} to {end:%b %Y}. Reference month = month of the promised delivery date. "
    "Source: dbt marts fct_orders and mart_otif_by_seller_month."
)
