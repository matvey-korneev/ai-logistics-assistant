"""Streamlit entry point for AI Logistics Assistant."""

from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st

from logistics_assistant.analytics import assistant_insights, city_summary, driver_summary, filter_deliveries, summary_metrics
from logistics_assistant.business_rules import enrich_deliveries
from logistics_assistant.data_loader import DataFileError, load_deliveries
from logistics_assistant.demo_data import generate_demo_data
from logistics_assistant.reports import export_csv, export_excel, report_csv


st.set_page_config(page_title="AI Logistics Assistant", page_icon="📦", layout="wide")


@st.cache_data(show_spinner=False)
def _demo(as_of: date) -> pd.DataFrame:
    return generate_demo_data(as_of=as_of)


def _filtered_data(frame: pd.DataFrame) -> pd.DataFrame:
    st.sidebar.subheader("Filters")
    statuses = sorted(frame["status"].dropna().astype(str).unique())
    cities = sorted(frame["city"].dropna().astype(str).unique())
    drivers = sorted(frame["driver"].dropna().astype(str).unique())
    selected_statuses = st.sidebar.multiselect("Order status", statuses, default=statuses)
    selected_cities = st.sidebar.multiselect("Destination city", cities, default=cities)
    selected_drivers = st.sidebar.multiselect("Driver", drivers, default=drivers)
    date_values = pd.to_datetime(frame["created_at"]).dropna()
    if date_values.empty:
        date_range: tuple[date, date] | date = date.today()
    else:
        date_range = st.sidebar.date_input(
            "Creation date range", value=(date_values.min().date(), date_values.max().date()),
            min_value=date_values.min().date(), max_value=max(date_values.max().date(), date.today()),
        )
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start, end = date_range
    else:
        start, end = None, None
    return filter_deliveries(frame, set(selected_statuses), set(selected_cities), set(selected_drivers), start, end)


def _metric_row(metrics: dict[str, int | float]) -> None:
    columns = st.columns(7)
    cards = [
        ("Total orders", f"{metrics['total_orders']:,}"),
        ("Delivered", f"{metrics['delivered_orders']:,}"),
        ("Open orders", f"{metrics['open_orders']:,}"),
        ("Late delivered", f"{metrics['late_delivered_orders']:,}"),
        ("Open overdue", f"{metrics['overdue_open_orders']:,}"),
        ("On-time rate", f"{metrics['on_time_rate']:.1f}%"),
        ("Avg. delay", f"{metrics['average_delay_days']:.1f} days"),
    ]
    for column, (label, value) in zip(columns, cards):
        column.metric(label, value)


st.title("📦 AI Logistics Assistant")
st.caption("Delivery performance analytics built on your data. Independent learning project; not affiliated with any employer.")

with st.sidebar:
    st.header("Workspace")
    page = st.radio("Navigation", ["Dashboard", "Reports", "Data & validation", "AI assistant"], label_visibility="collapsed")
    source = st.radio("Data source", ["Demo dataset", "Upload CSV / XLSX"])
    uploaded_file = None
    if source == "Upload CSV / XLSX":
        uploaded_file = st.file_uploader("Choose a delivery file", type=["csv", "xlsx", "xlsm"])

issues: tuple[str, ...] = ()
if source == "Upload CSV / XLSX" and uploaded_file is not None:
    try:
        loaded = load_deliveries(uploaded_file.getvalue(), uploaded_file.name)
        base_data, issues = loaded.data, loaded.issues
        st.sidebar.success(f"Loaded {len(base_data):,} valid orders")
    except DataFileError as exc:
        st.error(str(exc))
        st.info("Showing the demo dataset until a valid file is uploaded.")
        base_data = _demo(date.today())
elif source == "Upload CSV / XLSX":
    st.sidebar.info("Upload a file to replace the demo data.")
    base_data = _demo(date.today())
else:
    base_data = _demo(date.today())

enriched = enrich_deliveries(base_data)
filtered = _filtered_data(enriched)
metrics = summary_metrics(filtered)

if page == "Dashboard":
    st.subheader("Delivery overview")
    _metric_row(metrics)
    st.caption(f"Showing {len(filtered):,} of {len(enriched):,} orders. Filters apply to all metrics and charts.")
    left, right = st.columns(2)
    with left:
        city_data = city_summary(filtered).head(10).sort_values("late_deliveries")
        st.plotly_chart(px.bar(city_data, x="late_deliveries", y="city", orientation="h", color="late_deliveries",
                               title="Late deliveries by city", labels={"late_deliveries": "Late deliveries", "city": "City"}),
                        width="stretch")
    with right:
        driver_data = driver_summary(filtered).head(12).sort_values("orders")
        st.plotly_chart(px.bar(driver_data, x="orders", y="driver", orientation="h", color="open_orders",
                               title="Orders by driver", labels={"orders": "Orders", "driver": "Driver", "open_orders": "Open orders"}),
                        width="stretch")
    st.subheader("Orders")
    show_columns = ["order_id", "customer", "driver", "city", "created_at", "planned_delivery_at",
                    "actual_delivery_at", "status", "delivery_cost", "delay_days", "overdue_days", "is_overdue"]
    st.dataframe(filtered.loc[:, show_columns].sort_values("planned_delivery_at", ascending=False),
                 width="stretch", hide_index=True)
elif page == "Reports":
    st.subheader("Reports")
    st.caption(f"Reports use the currently filtered data ({len(filtered):,} orders).")
    tab_drivers, tab_cities, tab_export = st.tabs(["Drivers", "Cities", "Export"])
    with tab_drivers:
        st.dataframe(driver_summary(filtered), width="stretch", hide_index=True)
        st.download_button("Download driver report (CSV)", report_csv(filtered, "Drivers"), "driver_report.csv", "text/csv")
    with tab_cities:
        st.dataframe(city_summary(filtered), width="stretch", hide_index=True)
        st.download_button("Download city report (CSV)", report_csv(filtered, "Cities"), "city_report.csv", "text/csv")
    with tab_export:
        st.download_button("Download filtered data (Excel)", export_excel(filtered), "delivery_report.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.download_button("Download filtered data (CSV)", export_csv(filtered), "delivery_report.csv", "text/csv")
elif page == "Data & validation":
    st.subheader("Data quality")
    st.write("Expected columns: `order_id`, `customer`, `driver`, `city`, `created_at`, `planned_delivery_at`, `actual_delivery_at`, `status`, `delivery_cost`.")
    if issues:
        for issue in issues:
            st.warning(issue)
    else:
        st.success("No validation issues were reported for the selected dataset.")
    st.write(f"**Rows in analysis:** {len(filtered):,}  ·  **Columns:** {len(filtered.columns)}")
    st.dataframe(filtered, width="stretch", hide_index=True)
    with st.expander("Business rules"):
        st.markdown("""
        - An order is delivered when its status is a recognized completed status.
        - A completed order without an actual date is excluded from the on-time-rate denominator.
        - An open order is overdue only if its planned date is earlier than today; an order due today is not overdue.
        - Completed lateness is measured as positive whole days after the planned date. Early deliveries have zero delay.
        """)
elif page == "AI assistant":
    st.subheader("Logistics insights")
    st.info("These observations are calculated locally from the selected dataset. No LLM is connected, and no customer data is sent to an external service.")
    for insight in assistant_insights(filtered):
        st.markdown(f"- {insight}")
    st.markdown("**LLM integration:** planned. A future optional provider adapter will require explicit configuration and a separate privacy review before any data can leave this app.")

