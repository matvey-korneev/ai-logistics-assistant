from io import BytesIO

import pandas as pd
import pytest

from logistics_assistant.analytics import city_summary, driver_summary, filter_deliveries
from logistics_assistant.business_rules import enrich_deliveries
from logistics_assistant.reports import export_csv, export_excel, report_csv


def enriched_sample() -> pd.DataFrame:
    frame = pd.DataFrame({
        "order_id": ["A", "B", "C"], "customer": ["One", "Two", "Three"],
        "driver": ["D1", "D1", "D2"], "city": ["Kazan", "Kazan", "Perm"],
        "created_at": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
        "planned_delivery_at": pd.to_datetime(["2026-01-03", "2026-01-04", "2026-01-05"]),
        "actual_delivery_at": pd.to_datetime(["2026-01-04", "2026-01-04", None]),
        "status": ["Delivered", "Delivered", "In Transit"], "delivery_cost": [100, 200, 300],
    })
    return enrich_deliveries(frame, "2026-01-10")


def test_filters_are_combined_and_date_end_is_inclusive() -> None:
    data = enriched_sample()
    result = filter_deliveries(data, statuses={"Delivered"}, cities={"Kazan"},
                               created_from="2026-01-01", created_to="2026-01-02")
    assert result["order_id"].tolist() == ["A", "B"]


def test_grouped_reports() -> None:
    data = enriched_sample()
    drivers = driver_summary(data).set_index("driver")
    cities = city_summary(data).set_index("city")
    assert drivers.loc["D1", "orders"] == 2
    assert drivers.loc["D1", "late_deliveries"] == 1
    assert cities.loc["Kazan", "orders"] == 2


def test_csv_and_excel_exports_open_successfully() -> None:
    data = enriched_sample()
    csv_bytes = export_csv(data)
    assert b"order_id" in csv_bytes
    assert b"driver" in report_csv(data, "Drivers")
    workbook = pd.ExcelFile(BytesIO(export_excel(data)))
    assert workbook.sheet_names == ["Orders", "Drivers", "Cities"]


def test_unknown_report_type_fails_clearly() -> None:
    with pytest.raises(ValueError, match="report_type"):
        report_csv(enriched_sample(), "Other")


def test_empty_grouped_report_has_headers() -> None:
    data = enriched_sample().iloc[0:0]
    assert list(driver_summary(data).columns)[0] == "driver"
    assert list(city_summary(data).columns)[0] == "city"
