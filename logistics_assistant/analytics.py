"""Aggregations for dashboard cards, charts, and assistant insights."""

from __future__ import annotations

import pandas as pd

from .business_rules import enrich_deliveries


def filter_deliveries(
    data: pd.DataFrame,
    statuses: set[str] | None = None,
    cities: set[str] | None = None,
    drivers: set[str] | None = None,
    created_from: str | pd.Timestamp | None = None,
    created_to: str | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Filter orders by optional categorical selections and inclusive dates."""
    selected = data.copy()
    for column, values in (("status", statuses), ("city", cities), ("driver", drivers)):
        if values is not None:
            selected = selected.loc[selected[column].astype(str).isin(values)]
    created = pd.to_datetime(selected["created_at"], errors="coerce")
    if created_from is not None:
        selected = selected.loc[created >= pd.Timestamp(created_from)]
        created = created.loc[selected.index]
    if created_to is not None:
        selected = selected.loc[created < pd.Timestamp(created_to).normalize() + pd.Timedelta(value=1, unit="D")]
    return selected.copy()


def summary_metrics(data: pd.DataFrame) -> dict[str, int | float]:
    """Return dashboard metrics for an already enriched dataset."""
    total = len(data)
    completed = int(data["is_delivered"].sum()) if total else 0
    on_time_base = int(data["on_time_known"].sum()) if total else 0
    on_time_count = int(data["is_on_time"].sum()) if total else 0
    late_values = data.loc[data["is_late_delivered"], "delay_days"].dropna() if total else pd.Series(dtype=float)
    return {
        "total_orders": total,
        "delivered_orders": completed,
        "late_delivered_orders": int(data["is_late_delivered"].sum()) if total else 0,
        "overdue_open_orders": int(data["is_overdue_open"].sum()) if total else 0,
        "open_orders": int(data["is_open"].sum()) if total else 0,
        "on_time_rate": (on_time_count / on_time_base * 100) if on_time_base else 0.0,
        "average_delay_days": float(late_values.mean()) if not late_values.empty else 0.0,
        "drivers": int(data["driver"].nunique()) if total else 0,
    }


def driver_summary(data: pd.DataFrame) -> pd.DataFrame:
    """Summarize total, active, late, and on-time deliveries by driver."""
    if data.empty:
        return pd.DataFrame(columns=["driver", "orders", "open_orders", "late_deliveries", "on_time_rate"])
    return (
        data.groupby("driver", dropna=False)
        .agg(orders=("order_id", "count"), open_orders=("is_open", "sum"),
             late_deliveries=("is_late_delivered", "sum"),
             completed_known=("on_time_known", "sum"), on_time=("is_on_time", "sum"))
        .assign(on_time_rate=lambda frame: frame["on_time"].div(frame["completed_known"])
                .where(frame["completed_known"].ne(0), 0).mul(100).round(1))
        .drop(columns=["completed_known", "on_time"])
        .reset_index()
        .sort_values(["orders", "driver"], ascending=[False, True])
    )


def city_summary(data: pd.DataFrame) -> pd.DataFrame:
    """Summarize delivery volume and lateness by destination city."""
    if data.empty:
        return pd.DataFrame(columns=["city", "orders", "late_deliveries", "overdue_open_orders", "average_delay_days"])
    return (
        data.groupby("city", dropna=False)
        .agg(orders=("order_id", "count"), late_deliveries=("is_late_delivered", "sum"),
             overdue_open_orders=("is_overdue_open", "sum"), average_delay_days=("delay_days", "mean"))
        .assign(average_delay_days=lambda frame: frame["average_delay_days"].fillna(0).round(1))
        .reset_index()
        .sort_values(["late_deliveries", "orders"], ascending=[False, False])
    )


def assistant_insights(data: pd.DataFrame) -> list[str]:
    """Create deterministic, data-grounded observations; this is not an LLM."""
    if data.empty:
        return ["Upload a file or select the demo dataset to see insights."]
    enriched = data if "is_delivered" in data.columns else enrich_deliveries(data)
    metrics = summary_metrics(enriched)
    insights = [f"{metrics['delivered_orders']} of {metrics['total_orders']} orders are marked delivered."]
    if metrics["late_delivered_orders"]:
        drivers = driver_summary(enriched).query("late_deliveries > 0")
        cities = city_summary(enriched).query("late_deliveries > 0")
        if not drivers.empty:
            top = drivers.iloc[0]
            insights.append(f"{top['driver']} has the most late deliveries ({int(top['late_deliveries'])}).")
        if not cities.empty:
            top_city = cities.iloc[0]
            insights.append(f"{top_city['city']} has the most late deliveries ({int(top_city['late_deliveries'])}).")
    if metrics["overdue_open_orders"]:
        insights.append(f"Review {metrics['overdue_open_orders']} open order(s) past their planned date first.")
    if metrics["on_time_rate"]:
        insights.append(f"The on-time rate for completed orders with an actual date is {metrics['on_time_rate']:.1f}%.")
    return insights
