from pathlib import Path

import pandas as pd
import streamlit as st


DATA_PATH = Path(__file__).resolve().parent / "outputs" / "dashboard_orders.csv"


@st.cache_data
def load_orders() -> pd.DataFrame:
    if not DATA_PATH.is_file():
        raise FileNotFoundError(f"Dashboard data file not found: {DATA_PATH}")

    orders = pd.read_csv(DATA_PATH)
    required_columns = {
        "order_id",
        "customer_id",
        "city_clean",
        "local_date",
        "week_start",
        "local_hour",
        "period",
        "experiment_group",
        "gmv",
        "contribution_margin",
        "on_time",
    }
    missing = required_columns.difference(orders.columns)
    if missing:
        raise ValueError(f"Dashboard data is missing columns: {sorted(missing)}")
    if orders["order_id"].duplicated().any():
        raise ValueError("Dashboard data contains duplicate order IDs.")

    orders["local_date"] = pd.to_datetime(
        orders["local_date"], format="%Y-%m-%d", errors="raise"
    )
    orders["local_hour"] = pd.to_numeric(orders["local_hour"], errors="raise")
    for column in ("gmv", "contribution_margin"):
        orders[column] = pd.to_numeric(orders[column], errors="raise")
    if orders["on_time"].dtype != bool:
        values = orders["on_time"].map({"True": True, "False": False})
        if values.isna().any():
            raise ValueError("Dashboard data contains invalid on-time values.")
        orders["on_time"] = values
    return orders


def customer_repeat_rate(orders: pd.DataFrame) -> float:
    if orders.empty:
        return 0.0
    orders_per_customer = orders.groupby("customer_id")["order_id"].size()
    return float(orders_per_customer.ge(2).mean() * 100)


st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
st.title("Zippto Night Owl Dashboard")
st.caption("Delivered-order performance by city, IST hour, week, and experiment group.")

try:
    all_orders = load_orders()
except (FileNotFoundError, ValueError, pd.errors.ParserError) as error:
    st.error(f"Could not load dashboard data: {error}")
    st.stop()

with st.sidebar:
    st.header("Filters")
    cities = ["All"] + sorted(all_orders["city_clean"].dropna().unique().tolist())
    city = st.selectbox("City", cities)
    period = st.selectbox("IST time", ["All", "Night", "Day"])
    groups = [
        "All",
        *sorted(all_orders["experiment_group"].dropna().unique().tolist()),
    ]
    experiment_group = st.selectbox("Experiment group", groups)
    min_date = all_orders["local_date"].min().date()
    max_date = all_orders["local_date"].max().date()
    date_range = st.date_input(
        "Date range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )
    breakdown = st.selectbox(
        "Breakdown",
        ["City", "IST hour", "Week", "Experiment group"],
    )

if isinstance(date_range, tuple):
    start_date = date_range[0]
    end_date = date_range[-1]
else:
    start_date = end_date = date_range

filtered = all_orders.loc[
    all_orders["local_date"].dt.date.between(start_date, end_date)
].copy()
if city != "All":
    filtered = filtered.loc[filtered["city_clean"].eq(city)]
if period != "All":
    filtered = filtered.loc[filtered["period"].eq(period.lower())]
if experiment_group != "All":
    filtered = filtered.loc[
        filtered["experiment_group"].eq(experiment_group)
    ]

if filtered.empty:
    st.info("No orders match the selected filters.")
    st.stop()

orders_count = len(filtered)
gmv = float(filtered["gmv"].sum())
cm_per_order = float(filtered["contribution_margin"].mean())
on_time_pct = float(filtered["on_time"].mean() * 100)
repeat_pct = customer_repeat_rate(filtered)

metric_columns = st.columns(6)
metric_columns[0].metric("Delivered orders", f"{orders_count:,}")
metric_columns[1].metric("GMV", f"₹{gmv:,.2f}")
metric_columns[2].metric("AOV", f"₹{gmv / orders_count:,.2f}")
metric_columns[3].metric("CM per order", f"₹{cm_per_order:,.2f}")
metric_columns[4].metric("Repeat rate (2+ orders)", f"{repeat_pct:.2f}%")
metric_columns[5].metric("On-time", f"{on_time_pct:.2f}%")

breakdown_columns = {
    "City": "city_clean",
    "IST hour": "local_hour",
    "Week": "week_start",
    "Experiment group": "experiment_group",
}
dimension = breakdown_columns[breakdown]
summary = (
    filtered.groupby(dimension, dropna=False)
    .agg(
        orders=("order_id", "size"),
        gmv=("gmv", "sum"),
        aov=("gmv", "mean"),
        cm_per_order=("contribution_margin", "mean"),
        on_time_pct=("on_time", "mean"),
    )
)
summary["on_time_pct"] *= 100
repeat_by_group = (
    filtered.groupby([dimension, "customer_id"])["order_id"]
    .size()
    .ge(2)
    .groupby(level=0)
    .mean()
    .mul(100)
)
summary["repeat_rate_pct"] = repeat_by_group
summary = summary.reset_index().rename(columns={dimension: breakdown})
if breakdown == "IST hour":
    summary[breakdown] = summary[breakdown].astype(int)
    summary = summary.sort_values(breakdown)
else:
    summary = summary.sort_values(breakdown)

st.subheader(f"Breakdown by {breakdown.lower()}")
chart_data = summary.set_index(breakdown)[["orders"]]
st.bar_chart(chart_data)
st.dataframe(
    summary,
    use_container_width=True,
    hide_index=True,
    column_config={
        "gmv": st.column_config.NumberColumn(format="₹%.2f"),
        "aov": st.column_config.NumberColumn(format="₹%.2f"),
        "cm_per_order": st.column_config.NumberColumn(format="₹%.2f"),
        "on_time_pct": st.column_config.NumberColumn(format="%.2f%%"),
        "repeat_rate_pct": st.column_config.NumberColumn(format="%.2f%%"),
    },
)
st.caption(
    "Night is 00:00-03:59 IST. Metrics update with the selected filters."
)
