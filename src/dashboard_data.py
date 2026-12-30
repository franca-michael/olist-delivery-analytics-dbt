"""Data layer of the OTIF dashboard.

Reads only the dbt marts and turns them into the tables each chart needs.
Business rules (what is finalized, on time, in full) live in dbt, never here:
this module only filters, groups and counts the flags the marts already carry.
"""

from dataclasses import dataclass

import pandas as pd
from sqlalchemy import text

from db_connection import get_olap_engine

SCHEMA = "analytics"

ORDERS_QUERY = f"""
    select
        order_id,
        order_status,
        delivery_state,
        purchased_at,
        estimated_delivery_at,
        is_finalized,
        is_on_time,
        is_in_full,
        is_otif,
        delivery_delay_days
    from {SCHEMA}.fct_orders
"""

SELLERS_QUERY = f"""
    select
        otif.seller_id,
        sellers.seller_city,
        sellers.seller_state,
        otif.reference_month,
        otif.orders_finalized,
        otif.orders_otif
    from {SCHEMA}.mart_otif_by_seller_month as otif
    left join {SCHEMA}.dim_sellers as sellers
        on otif.seller_id = sellers.seller_id
"""

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def load_orders() -> pd.DataFrame:
    """One row per order, with the OTIF flags and the reference month (month of the promise)."""
    with get_olap_engine().connect() as conn:
        df = pd.read_sql(text(ORDERS_QUERY), conn)
    df["purchased_at"] = pd.to_datetime(df["purchased_at"])
    df["estimated_delivery_at"] = pd.to_datetime(df["estimated_delivery_at"])
    # o mês de referência do OTIF é o mês da promessa, a mesma regra do mart
    df["reference_month"] = df["estimated_delivery_at"].dt.to_period("M").dt.to_timestamp()
    return df


def load_seller_months() -> pd.DataFrame:
    """One row per seller and reference month, straight from the OTIF mart."""
    with get_olap_engine().connect() as conn:
        df = pd.read_sql(text(SELLERS_QUERY), conn)
    df["reference_month"] = pd.to_datetime(df["reference_month"])
    return df


def complete_months(orders: pd.DataFrame, min_share: float = 0.3) -> pd.Series:
    """Reference months with a real volume of finalized orders.

    The dataset ends in 2018, but some promises fall after that: those months have
    only a handful of orders and would look like a collapse in every chart.
    """
    volume = orders[orders["is_finalized"]].groupby("reference_month").size()
    return pd.Series(volume[volume >= min_share * volume.median()].index)


def month_window(months: pd.Series, n_months: int | None) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Last n months that have data (inclusive). None means the whole history."""
    last = months.max()
    if n_months is None:
        return months.min(), last
    return last - pd.DateOffset(months=n_months - 1), last


def previous_window(start: pd.Timestamp, end: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    """The window of the same length right before [start, end]."""
    n_months = (end.year - start.year) * 12 + (end.month - start.month) + 1
    prev_end = start - pd.DateOffset(months=1)
    return prev_end - pd.DateOffset(months=n_months - 1), prev_end


def filter_orders(
    orders: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, states: list[str]
) -> pd.DataFrame:
    in_window = orders["reference_month"].between(start, end)
    in_states = orders["delivery_state"].isin(states) if states else True
    return orders[in_window & in_states]


@dataclass(frozen=True)
class Kpis:
    finalized: int
    otif_pct: float | None
    on_time_pct: float | None
    in_full_pct: float | None
    days_early: float | None


def compute_kpis(orders: pd.DataFrame) -> Kpis:
    """Headline numbers for a set of orders. Percentages over finalized orders only."""
    finalized = orders[orders["is_finalized"]]
    n = len(finalized)
    if n == 0:
        return Kpis(0, None, None, None, None)

    delivered_delay = finalized["delivery_delay_days"].dropna()
    return Kpis(
        finalized=n,
        otif_pct=100 * finalized["is_otif"].mean(),
        on_time_pct=100 * finalized["is_on_time"].mean(),
        in_full_pct=100 * finalized["is_in_full"].mean(),
        # delay negativo = chegou antes; aqui mostramos a folga como número positivo
        days_early=-delivered_delay.mean() if len(delivered_delay) else None,
    )


def monthly_outcomes(orders: pd.DataFrame) -> pd.DataFrame:
    """Finalized orders per reference month, split into OTIF, late and not delivered."""
    finalized = orders[orders["is_finalized"]].copy()
    finalized["outcome"] = "Not delivered"
    finalized.loc[finalized["is_in_full"] & ~finalized["is_on_time"], "outcome"] = "Late"
    finalized.loc[finalized["is_otif"], "outcome"] = "OTIF"

    table = (
        finalized.groupby(["reference_month", "outcome"]).size()
        .unstack(fill_value=0)
        .reindex(columns=["OTIF", "Late", "Not delivered"], fill_value=0)
        .sort_index()
    )
    table["finalized"] = table.sum(axis=1)
    table["otif_pct"] = 100 * table["OTIF"] / table["finalized"]
    table["on_time_pct"] = 100 * finalized.groupby("reference_month")["is_on_time"].mean()
    table["days_early"] = -finalized.groupby("reference_month")["delivery_delay_days"].mean()
    return table


def otif_bridge(orders: pd.DataFrame) -> pd.DataFrame:
    """From finalized orders to OTIF orders, one step per reason an order fails the rule."""
    finalized = orders[orders["is_finalized"]]
    canceled = (finalized["order_status"] == "canceled").sum()
    unavailable = (finalized["order_status"] == "unavailable").sum()
    no_date = ((finalized["order_status"] == "delivered") & ~finalized["is_in_full"]).sum()
    late = (finalized["is_in_full"] & ~finalized["is_on_time"]).sum()

    return pd.DataFrame(
        {
            "step": ["Finalized", "Canceled", "Unavailable", "No delivery<br>date", "Late", "OTIF"],
            "value": [len(finalized), -canceled, -unavailable, -no_date, -late, finalized["is_otif"].sum()],
            "measure": ["relative", "relative", "relative", "relative", "relative", "total"],
        }
    )


def purchase_heatmap(orders: pd.DataFrame) -> pd.DataFrame:
    """Orders by weekday (rows, Mon to Sun) and hour of purchase (columns, 0 to 23)."""
    purchased = orders["purchased_at"]
    table = (
        pd.crosstab(purchased.dt.dayofweek, purchased.dt.hour)
        .reindex(index=range(7), columns=range(24), fill_value=0)
    )
    table.index = WEEKDAYS
    return table


def otif_by_state(orders: pd.DataFrame, min_orders: int) -> pd.DataFrame:
    """OTIF per delivery state, only states with enough finalized orders to rank."""
    finalized = orders[orders["is_finalized"]]
    table = finalized.groupby("delivery_state").agg(
        finalized=("order_id", "count"),
        otif_pct=("is_otif", "mean"),
        days_early=("delivery_delay_days", "mean"),
    )
    table["otif_pct"] *= 100
    table["days_early"] *= -1
    return table[table["finalized"] >= min_orders].sort_values("otif_pct")


def worst_sellers(
    seller_months: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    states: list[str],
    min_orders: int,
    top_n: int = 10,
) -> pd.DataFrame:
    """Sellers with the lowest OTIF in the window, with their monthly OTIF as a trend."""
    rows = seller_months[seller_months["reference_month"].between(start, end)]
    if states:
        rows = rows[rows["seller_state"].isin(states)]
    if rows.empty:
        return pd.DataFrame()

    totals = rows.groupby(["seller_id", "seller_city", "seller_state"], dropna=False).agg(
        orders=("orders_finalized", "sum"), otif=("orders_otif", "sum")
    )
    totals = totals[totals["orders"] >= min_orders].reset_index()
    if totals.empty:
        return totals
    totals["otif_pct"] = 100 * totals["otif"] / totals["orders"]

    rows = rows.sort_values("reference_month")
    trend = rows.groupby("seller_id").apply(
        lambda g: (100 * g["orders_otif"] / g["orders_finalized"]).round(1).tolist(),
        include_groups=False,
    ).rename("trend")

    worst = totals.nsmallest(top_n, "otif_pct").merge(trend, on="seller_id", how="left")
    worst["seller"] = worst["seller_id"].str[:8]
    return worst[["seller", "seller_city", "seller_state", "orders", "otif_pct", "trend"]]
