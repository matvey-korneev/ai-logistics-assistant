import pandas as pd

from logistics_assistant.analytics import summary_metrics
from logistics_assistant.business_rules import enrich_deliveries


def test_late_delivery_open_overdue_and_due_today_rules() -> None:
    data = pd.DataFrame({
        "order_id": ["late", "on-time", "overdue-open", "due-today", "unknown-actual", "cancelled"],
        "customer": ["C"] * 6, "driver": ["D"] * 6, "city": ["Kazan"] * 6,
        "created_at": pd.to_datetime(["2026-10-01"] * 6),
        "planned_delivery_at": pd.to_datetime(["2026-10-10", "2026-11-20", "2026-11-20", "2026-11-21", "2026-11-20", "2026-11-01"]),
        "actual_delivery_at": pd.to_datetime(["2026-10-13", "2026-11-20", None, None, None, None]),
        "status": ["Delivered", "Delivered", "In Transit", "Pending", "Delivered", "Cancelled"],
        "delivery_cost": [1] * 6,
    })
    result = enrich_deliveries(data, as_of="2026-11-21")
    by_id = result.set_index("order_id")
    assert by_id.loc["late", "delay_days"] == 3
    assert bool(by_id.loc["late", "is_late_delivered"])
    assert pd.isna(by_id.loc["late", "overdue_days"])
    assert bool(by_id.loc["on-time", "is_on_time"])
    assert bool(by_id.loc["overdue-open", "is_overdue_open"])
    assert by_id.loc["overdue-open", "overdue_days"] == 1
    assert not bool(by_id.loc["due-today", "is_overdue_open"])
    assert by_id.loc["due-today", "overdue_days"] == 0
    assert bool(by_id.loc["unknown-actual", "is_delivered"])
    assert not bool(by_id.loc["unknown-actual", "on_time_known"])
    assert bool(by_id.loc["cancelled", "is_cancelled"])
    assert not bool(by_id.loc["cancelled", "is_open"])
    assert not bool(by_id.loc["cancelled", "is_overdue_open"])


def test_summary_metrics_and_empty_dataset() -> None:
    empty = pd.DataFrame(columns=["order_id", "driver", "is_delivered", "is_late_delivered", "is_overdue_open",
                                  "is_open", "on_time_known", "is_on_time", "delay_days"])
    assert summary_metrics(empty)["total_orders"] == 0
    one = empty.iloc[:0].copy()
    row = {column: False for column in one.columns}
    row.update(order_id="1", driver="D", delay_days=0)
    frame = pd.DataFrame([row])
    assert summary_metrics(frame)["total_orders"] == 1
    assert summary_metrics(frame)["on_time_rate"] == 0
