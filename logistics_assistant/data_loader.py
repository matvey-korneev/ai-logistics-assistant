"""File reading, column normalization, and safe delivery-data validation."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import re
from typing import BinaryIO

import pandas as pd


REQUIRED_COLUMNS = (
    "order_id", "customer", "driver", "city", "created_at",
    "planned_delivery_at", "actual_delivery_at", "status", "delivery_cost",
)
DATE_COLUMNS = ("created_at", "planned_delivery_at", "actual_delivery_at")
NON_NULL_COLUMNS = (
    "order_id", "customer", "driver", "city", "created_at",
    "planned_delivery_at", "status", "delivery_cost",
)

COLUMN_ALIASES = {
    "order_id": {"order_id", "order id", "id", "заказ", "id заказа", "номер заказа"},
    "customer": {"customer", "client", "клиент", "заказчик"},
    "driver": {"driver", "водитель"},
    "city": {"city", "destination city", "город", "город назначения"},
    "created_at": {"created_at", "creation date", "created date", "дата создания"},
    "planned_delivery_at": {"planned_delivery_at", "planned date", "planned delivery date", "плановая дата доставки"},
    "actual_delivery_at": {"actual_delivery_at", "actual date", "actual delivery date", "фактическая дата доставки"},
    "status": {"status", "order status", "статус", "статус заказа"},
    "delivery_cost": {"delivery_cost", "delivery cost", "cost", "стоимость доставки", "цена доставки"},
}


@dataclass(frozen=True)
class LoadResult:
    """A validated table plus human-readable notes about discarded rows."""

    data: pd.DataFrame
    issues: tuple[str, ...]


class DataFileError(ValueError):
    """Raised when a file cannot be read or has no usable schema."""


def _normalize_header(value: object) -> str:
    text = str(value).strip().lower().replace("ё", "е")
    return re.sub(r"[\s\-]+", " ", text)


def _read_file(file: BinaryIO | bytes, filename: str) -> pd.DataFrame:
    content = file if isinstance(file, bytes) else file.read()
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".csv":
            try:
                return pd.read_csv(BytesIO(content), encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(BytesIO(content), encoding="cp1251")
        if suffix in {".xlsx", ".xlsm"}:
            return pd.read_excel(BytesIO(content), engine="openpyxl")
    except (ValueError, OSError, ImportError, UnicodeError) as exc:
        raise DataFileError(f"Could not read {filename}: {exc}") from exc
    raise DataFileError("Unsupported file type. Upload a CSV or XLSX file.")


def validate_deliveries(raw: pd.DataFrame) -> LoadResult:
    """Normalize the expected schema, report problems, and keep usable rows.

    The first row for a duplicate order ID is retained. Invalid required dates,
    missing required fields, and invalid costs discard their rows. A bad optional
    actual delivery date is treated as missing and reported.
    """
    if raw.empty:
        raise DataFileError("The uploaded file contains no rows.")

    alias_lookup = {
        _normalize_header(alias): canonical
        for canonical, aliases in COLUMN_ALIASES.items()
        for alias in aliases
    }
    renamed: dict[object, str] = {}
    for column in raw.columns:
        normalized = _normalize_header(column)
        renamed[column] = alias_lookup.get(normalized, normalized.replace(" ", "_"))
    data = raw.rename(columns=renamed).copy()

    # Duplicate input headers can map to the same canonical field. Keep the first.
    data = data.loc[:, ~data.columns.duplicated()]
    missing = [column for column in REQUIRED_COLUMNS if column not in data.columns]
    if missing:
        raise DataFileError("Missing required columns: " + ", ".join(missing))

    data = data.loc[:, list(REQUIRED_COLUMNS)]
    issues: list[str] = []
    for column in ("order_id", "customer", "driver", "city", "status"):
        data[column] = data[column].astype("string").str.strip()
        data[column] = data[column].replace("", pd.NA)

    invalid_counts: dict[str, int] = {}
    for column in DATE_COLUMNS:
        original = data[column]
        parsed = pd.to_datetime(original, errors="coerce", dayfirst=False, format="mixed")
        # Empty cells are allowed only in the actual-date column.
        invalid = original.notna() & original.astype("string").str.strip().ne("") & parsed.isna()
        invalid_counts[column] = int(invalid.sum())
        data[column] = parsed.dt.normalize()
    if invalid_counts["actual_delivery_at"]:
        issues.append(f"{invalid_counts['actual_delivery_at']} invalid actual delivery date(s) treated as missing.")

    original_cost = data["delivery_cost"]
    data["delivery_cost"] = pd.to_numeric(original_cost, errors="coerce")
    invalid_cost = data["delivery_cost"].isna()
    if invalid_cost.any():
        issues.append(f"{int(invalid_cost.sum())} row(s) with missing or invalid delivery cost removed.")

    missing_required = data.loc[:, list(NON_NULL_COLUMNS)].isna().any(axis=1)
    invalid_required_date = data["created_at"].isna() | data["planned_delivery_at"].isna()
    # A populated but unparsable date also lands in invalid_required_date.
    bad_required_rows = missing_required | invalid_required_date
    if bad_required_rows.any():
        issues.append(f"{int(bad_required_rows.sum())} row(s) with missing required values or invalid required dates removed.")
        data = data.loc[~bad_required_rows].copy()

    if data["delivery_cost"].lt(0).any():
        negative = data["delivery_cost"].lt(0)
        issues.append(f"{int(negative.sum())} row(s) with negative delivery cost removed.")
        data = data.loc[~negative].copy()

    duplicate_mask = data["order_id"].duplicated(keep="first")
    if duplicate_mask.any():
        issues.append(f"{int(duplicate_mask.sum())} duplicate order(s) removed; the first occurrence was kept.")
        data = data.loc[~duplicate_mask].copy()

    if data.empty:
        raise DataFileError("No valid orders remain after validation. Check the required fields and date formats.")
    return LoadResult(data.reset_index(drop=True), tuple(issues))


def load_deliveries(file: BinaryIO | bytes, filename: str) -> LoadResult:
    """Read and validate a CSV or XLSX upload."""
    return validate_deliveries(_read_file(file, filename))
