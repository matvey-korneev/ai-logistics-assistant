"""Deterministic, fictional demo deliveries."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd


CITIES = ["Moscow", "Kazan", "Yekaterinburg", "Novosibirsk", "Samara", "Perm", "Tula", "Sochi"]


def generate_demo_data(as_of: date | None = None, rows: int = 750) -> pd.DataFrame:
    """Create reproducible synthetic records relative to a supplied/current day."""
    if rows < 1:
        raise ValueError("rows must be at least 1")
    today = pd.Timestamp(as_of or date.today()).normalize()
    rng = np.random.default_rng(20250308)
    statuses = np.array(["Delivered", "In Transit", "Pending", "Cancelled"])
    probabilities = [0.68, 0.16, 0.12, 0.04]
    result: list[dict[str, object]] = []
    for index in range(rows):
        created = today - pd.Timedelta(value=int(rng.integers(0, 121)), unit="D")
        planned = created + pd.Timedelta(value=int(rng.integers(1, 9)), unit="D")
        status = str(rng.choice(statuses, p=probabilities))
        actual: pd.Timestamp | pd.NaT
        if status == "Delivered":
            planned = min(planned, today)
            actual = planned + pd.Timedelta(
                value=int(rng.choice([-2, -1, 0, 0, 1, 2, 3, 5], p=[.08, .12, .28, .17, .14, .10, .07, .04])),
                unit="D",
            )
            actual = min(actual, today)
        else:
            actual = pd.NaT
        result.append({
            "order_id": f"ORD-{index + 1:05d}", "customer": f"Client {int(rng.integers(1, 181)):03d}",
            "driver": f"Driver {int(rng.integers(1, 26)):02d}", "city": str(rng.choice(CITIES)),
            "created_at": created, "planned_delivery_at": planned,
            "actual_delivery_at": actual, "status": status,
            "delivery_cost": round(float(rng.uniform(500, 18000)), 2),
        })
    return pd.DataFrame(result)
