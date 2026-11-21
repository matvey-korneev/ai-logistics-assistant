# Architecture

## Data flow

```text
CSV / XLSX upload or deterministic demo generator
                    |
                    v
             data_loader.py
                    |
                    v
             business_rules.py
                    |
                    v
                analytics.py -----> local rule-based insights
                    |
                    +-------------> reports.py -----> CSV / XLSX
                    |
                    v
              app.py / Streamlit
```

The UI is intentionally thin: it selects the source, calls the domain functions, and renders their outputs. Parsing and delivery rules can be tested without starting Streamlit.

## Modules

- `data_loader`: reads CSV/XLSX bytes; maps English/Russian header aliases to canonical snake_case; parses dates and numeric costs; removes rows that cannot support analysis; reports discarded data in `LoadResult`.
- `business_rules`: creates derived flags and delay values on a copy of the input DataFrame. The supplied `as_of` date makes deadline behavior testable.
- `analytics`: provides filtering, KPI aggregation, driver/city summaries, and deterministic insight text.
- `demo_data`: builds fake records using a fixed NumPy seed. The date window uses an explicit/current date, so values are reproducible for a given date.
- `reports`: creates downloadable CSV and multi-sheet Excel files from filtered, enriched records.
- `app.py`: Streamlit navigation, upload flow, filters, cards, charts, tables, and downloads.

## Key decisions and limits

There is no database because the requested workflow can be completed from an uploaded file and there is no requirement to retain data between sessions. Cancelled orders are not considered active/open workload. The app does not call an LLM or transmit uploaded data. `AI assistant` is a clearly labeled local analytics area. A real LLM adapter would need explicit opt-in, secret management, input minimization, and review of data handling before deployment.

The date filter is based on order creation date. The app currently assumes date-only values in the user's local/business context; it does not implement timezone conversions. Delivery status labels are a small configurable set, not a universal logistics standard.
