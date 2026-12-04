# Reporting Agent Demo

A standalone, local-first CLI for delivery and sales reporting. This is an independent portfolio prototype with fictional orders, people, products and sales targets. It is not connected to any employer systems or to the Streamlit dashboard in this repository.

## Run it

Python 3.10+ and a terminal; no third-party packages are needed.

```bash
python portfolio/reporting_agent/reporting_agent.py
python portfolio/reporting_agent/reporting_agent.py --test
python portfolio/reporting_agent/reporting_agent.py --save-report
python portfolio/reporting_agent/reporting_agent.py --daily 09:00 --utc-offset=+03:00
```

The interactive examples are in Russian:

1. «Покажи продажи Ростова за неделю»
2. «А только по ресторанам?»
3. «Сравни с предыдущей неделей»
4. «Какие три позиции сильнее всего повлияли на прибыль?»

Other examples: «Продажи по менеджерам Ростова», «План-факт по Анне», «Продажи Ростова по дням за последние 14 дней», and «Где вчера сорвали сроки в Ростове?». Type `сброс` to clear the filters. An empty line exits.

## How it works

| Responsibility | Code |
| --- | --- |
| Read CLI flags and dispatch interactive or scheduled work | `main()` |
| Route questions and keep explicit follow-up filters in memory | `ReportSession.ask()`, `is_sales_query()` |
| Turn text into supported filters | `sales_plan()`, `offline_plan()`, `parse_days()` |
| Validate an optional model response as a limited report plan | `call_model()`, `sales_ai_plan()`, `ai_plan()` |
| Filter fictional data and compute reliable metrics | `filter_sales()`, `metrics()`, `segment()` |
| Render standard, per-day, comparison and manager reports | `sales_answer()`, `daily_sales()`, `comparison_answer()`, `manager_report()` |
| Generate and save one local report per run date | `daily_tick()`, `emit_report_once()` |

**The model does not calculate the numbers.** The default parser uses fixed rules. Optional `--ai` sends the question, not the sample sales table, to the OpenAI API and expects an enumerated JSON plan; Python validates the response and runs the same local computations. The extension requires `OPENAI_API_KEY` and `OPENAI_MODEL` as environment variables. Use fictional queries only. A live API connection has not been verified. Many follow-up and scheduled operations use deterministic parsing even when interactive AI mode is available.

## Rules and trade-offs

- Sales quantity, revenue and gross profit are net of returns. Gross profit is revenue minus cost of goods, not net profit. A positive net quantity for at least one product qualifies a customer for the distinct-buyer count.
- A licensed organization is classified by an explicit fixture flag, not by whether its business type is a hotel, bar or restaurant. An unknown flag is kept separate where applicable.
- Period comparisons rank product contributions by absolute change in gross profit and retain the sign. This shows which products accounted for the change, not why demand changed.
- Targets are fictional weekly revenue targets, keyed by branch and manager. They are not apportioned to days or product categories.
- The scheduler is a foreground process. It saves text under `reports/` by default, does not send anything, and has no missed-day backfill. Each output folder is for one report configuration; a second run for the same date will not replace the first file. Scheduled output uses local filesystems that support hard links.
- A production pilot would replace the fixtures with one approved read-only source, reconcile results with the existing report, and add authentication, report-level access control, and operational monitoring before introducing real data.

The scope is deliberately one script, an optional API adapter, and built-in checks. It is a runnable demonstration, not a production or multi-tenant deployment.
