"""Export filtered delivery data and summaries to portable formats."""

from __future__ import annotations

from io import BytesIO, StringIO

import pandas as pd

from .analytics import city_summary, driver_summary


def export_csv(data: pd.DataFrame) -> bytes:
    """Return a UTF-8-with-BOM CSV suitable for Excel and Cyrillic text."""
    return data.to_csv(index=False).encode("utf-8-sig")


def export_excel(data: pd.DataFrame) -> bytes:
    """Return an XLSX workbook with orders, driver summary, and city summary."""
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name="Orders", index=False)
        driver_summary(data).to_excel(writer, sheet_name="Drivers", index=False)
        city_summary(data).to_excel(writer, sheet_name="Cities", index=False)
    return output.getvalue()


def report_csv(data: pd.DataFrame, report_type: str) -> bytes:
    """Export one of the supported grouped reports as CSV."""
    if report_type == "Drivers":
        report = driver_summary(data)
    elif report_type == "Cities":
        report = city_summary(data)
    else:
        raise ValueError("report_type must be 'Drivers' or 'Cities'")
    return export_csv(report)
