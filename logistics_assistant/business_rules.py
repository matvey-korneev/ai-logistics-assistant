"""Business rules used to classify deliveries and calculate delays."""

from __future__ import annotations

from datetime import date

import pandas as pd


DELIVERED_STATUSES = {"delivered", "completed", "доставлен", "доставлено", "выполнен", "завершен"}
CANCELLED_STATUSES = {"cancelled", "canceled", "отменен", "отменено", "аннулирован"}


def enrich_deliveries(data: pd.DataFrame, as_of: date | pd.Timestamp | None = None) -> pd.DataFrame:
    """Add normalized dates and derived delivery metrics without mutating input.

    Delivered means the normalized status says the order is complete. A completed
    order without an actual date remains completed, but is excluded from the
    on-time denominator. Open orders are overdue only when planned date is before
    ``as_of``; an order due today is not overdue. Delay is positive whole days late.
    """
    result = data.copy()
    today = pd.Timestamp(as_of or date.today()).normalize()
    for column in ("created_at", "planned_delivery_at", "actual_delivery_at"):
        result[column] = pd.to_datetime(result[column], errors="coerce").dt.normalize()

    normalized_status = result["status"].astype("string").str.strip().str.lower().str.replace("ё", "е")
    result["is_delivered"] = normalized_status.isin(DELIVERED_STATUSES)
    result["is_cancelled"] = normalized_status.isin(CANCELLED_STATUSES)
    result["is_open"] = ~result["is_delivered"] & ~result["is_cancelled"]
    result["delay_days"] = (result["actual_delivery_at"] - result["planned_delivery_at"]).dt.days.clip(lower=0)
    result["overdue_days"] = (today - result["planned_delivery_at"]).dt.days.clip(lower=0).where(result["is_open"])
    has_actual = result["actual_delivery_at"].notna()
    result["is_late_delivered"] = result["is_delivered"] & has_actual & (
        result["actual_delivery_at"] > result["planned_delivery_at"]
    )
    result["is_overdue_open"] = result["is_open"] & (result["planned_delivery_at"] < today)
    result["is_overdue"] = result["is_late_delivered"] | result["is_overdue_open"]
    result["on_time_known"] = result["is_delivered"] & has_actual
    result["is_on_time"] = result["on_time_known"] & (
        result["actual_delivery_at"] <= result["planned_delivery_at"]
    )
    return result
