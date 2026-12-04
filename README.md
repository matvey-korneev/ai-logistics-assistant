# AI Logistics Assistant

An independent, portfolio learning project for delivery monitoring and logistics analytics. It is not an official product of Simple or any other employer.

The Streamlit app accepts delivery tables in CSV and XLSX formats, validates and normalizes their columns, computes delivery status and delay metrics, and provides driver/city reports with Excel and CSV downloads. A seeded synthetic dataset makes the dashboard usable without customer information.

## Portfolio demo: reporting agent

The [standalone reporting agent](portfolio/reporting_agent/README.md) demonstrates Russian-language report requests, follow-up filters, sales and delivery metrics, and scheduled local text exports using fictional data. It runs independently of the Streamlit dashboard.

## Features

- CSV and XLSX upload with English and Russian column aliases.
- Validation for required columns/values, invalid dates and costs, negative costs, and duplicate order IDs. Invalid rows are explained and excluded; the first duplicate order is kept.
- Dashboard cards, interactive Plotly charts, and filters for dates, status, city, and driver.
- Driver and city summaries plus filtered Excel and CSV exports.
- Local, deterministic insights based on the selected data. **No LLM is connected.** No customer data is sent to an external service.
- 750 reproducible fictional demo orders (fixed random seed; dates are relative to the selected/current day).

## Requirements

- Python 3.12
- Windows, macOS, or Linux

## Run locally (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

If PowerShell blocks virtual-environment activation, run `Set-ExecutionPolicy -Scope Process Bypass` in that terminal and activate again. Alternatively, call `.\.venv\Scripts\python.exe -m streamlit run app.py` without activation.

## Run tests

```powershell
python -m pytest -q
```

## Expected input columns

The required headers are `order_id`, `customer`, `driver`, `city`, `created_at`, `planned_delivery_at`, `actual_delivery_at`, `status`, and `delivery_cost`. The actual delivery date may be blank. Common English and Russian header names are recognized; see `logistics_assistant/data_loader.py` for the mapping. Dates should be unambiguous ISO dates (`YYYY-MM-DD`) where possible. The app uses the first worksheet in an XLSX file.

## Business rules

- A delivery is complete when its status matches a recognized completed label (English and Russian labels are supported).
- Completed orders without an actual delivery date remain completed but do not count in the on-time-rate denominator.
- Delivered late means actual date is later than planned date. Delay is reported as positive whole days; an early/on-time delivery has zero delay.
- Active overdue orders also show the number of days past the plan as of the analysis date.
- An active unfinished order is overdue if its planned date is before the analysis date. Cancelled orders are excluded from open-order workload. A due-today order is not overdue.
- The on-time rate is the number of completed, date-known orders delivered on/before plan divided by all completed orders with an actual date.
- Date filters use order creation date and include both endpoint days.

## Project map

```text
app.py                         Streamlit UI and page routing
logistics_assistant/
  data_loader.py               File reading and validation
  business_rules.py            Delivery state and lateness rules
  analytics.py                 Metrics, filters, and grouped summaries
  demo_data.py                 Synthetic sample generator
  reports.py                   CSV/XLSX exports
tests/                         Automated checks
docs/ARCHITECTURE.md           Module and data-flow overview
.github/workflows/tests.yml    Python 3.12 CI
```

## Roadmap

- Add a locally configured SQLite persistence layer if saved history is needed.
- Add an optional LLM adapter behind explicit opt-in, with data minimization and a privacy boundary. The current local insights must not be presented as LLM answers.
- Add richer status mapping and configurable timezone/currency rules for a defined production setting.

See `docs/ARCHITECTURE.md` for the module boundaries and data flow.
