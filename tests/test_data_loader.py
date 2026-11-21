from io import BytesIO

import pandas as pd
import pytest

from logistics_assistant.data_loader import DataFileError, load_deliveries, validate_deliveries


def sample_frame() -> pd.DataFrame:
    return pd.DataFrame({
        "Order ID": ["A1", "A2"], "Customer": ["Client A", "Client B"],
        "Driver": ["Driver 1", "Driver 2"], "City": ["Kazan", "Perm"],
        "Creation Date": ["2026-01-01", "2026-01-02"],
        "Planned Date": ["2026-01-03", "2026-01-04"],
        "Actual Date": ["2026-01-03", ""], "Status": ["Delivered", "Pending"],
        "Delivery Cost": [1200, 900],
    })


def test_load_csv_normalizes_columns_and_dates() -> None:
    content = sample_frame().to_csv(index=False).encode("utf-8")
    result = load_deliveries(content, "orders.csv")
    assert list(result.data.columns) == [
        "order_id", "customer", "driver", "city", "created_at", "planned_delivery_at",
        "actual_delivery_at", "status", "delivery_cost",
    ]
    assert len(result.data) == 2
    assert result.data.loc[0, "actual_delivery_at"] == pd.Timestamp("2026-01-03")
    assert pd.isna(result.data.loc[1, "actual_delivery_at"])


def test_load_xlsx() -> None:
    output = BytesIO()
    sample_frame().to_excel(output, index=False)
    result = load_deliveries(output.getvalue(), "orders.xlsx")
    assert len(result.data) == 2


def test_missing_required_values_and_bad_required_dates_are_removed() -> None:
    frame = sample_frame()
    frame.loc[0, "Creation Date"] = "not a date"
    frame.loc[1, "Customer"] = None
    valid = sample_frame().iloc[[0]].copy()
    valid.loc[:, "Order ID"] = "A3"
    frame = pd.concat([frame, valid], ignore_index=True)
    result = validate_deliveries(frame)
    assert result.data["order_id"].tolist() == ["A3"]
    assert any("required values" in issue for issue in result.issues)


def test_optional_invalid_date_is_reported_and_treated_as_missing() -> None:
    frame = sample_frame()
    frame.loc[0, "Actual Date"] = "bad date"
    result = validate_deliveries(frame)
    assert pd.isna(result.data.loc[0, "actual_delivery_at"])
    assert any("actual delivery date" in issue for issue in result.issues)


def test_duplicate_order_ids_keep_first_row() -> None:
    frame = pd.concat([sample_frame(), sample_frame().iloc[[0]]], ignore_index=True)
    result = validate_deliveries(frame)
    assert len(result.data) == 2
    assert any("duplicate" in issue for issue in result.issues)


def test_missing_invalid_and_negative_costs_are_removed() -> None:
    frame = sample_frame()
    frame.loc[0, "Delivery Cost"] = None
    frame.loc[1, "Delivery Cost"] = -20
    with pytest.raises(DataFileError, match="No valid orders remain"):
        validate_deliveries(frame)


def test_missing_columns_and_empty_data_raise_helpful_errors() -> None:
    with pytest.raises(DataFileError, match="Missing required columns"):
        validate_deliveries(pd.DataFrame({"order_id": ["A"]}))
    with pytest.raises(DataFileError, match="no rows"):
        validate_deliveries(pd.DataFrame(columns=["order_id"]))


def test_russian_headers_are_supported() -> None:
    frame = sample_frame()
    frame.columns = ["ID заказа", "Клиент", "Водитель", "Город назначения", "Дата создания",
                     "Плановая дата доставки", "Фактическая дата доставки", "Статус заказа", "Стоимость доставки"]
    result = validate_deliveries(frame)
    assert len(result.data) == 2
