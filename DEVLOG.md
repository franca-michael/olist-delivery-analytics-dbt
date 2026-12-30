# Devlog

## Stage 4: OTIF rule

**Overall check** (analyses/otif_overall_by_year.sql, finalized orders):

| Year | Orders | On time % | In full % | OTIF % | Avg delay (days) |
|---|---|---|---|---|---|
|           2016 |              297 |        89,6 |        88,9 |     87,9 |          -36,3 |
|           2017 |            39450 |        93,0 |        98,3 |     93,0 |          -12,2 |
|           2018 |            57965 |        91,4 |        99,1 |     91,4 |          -11,6 |

**Findings**
- Average delivery arrives 11-12 days before the promised date: the promise is conservative, so a high OTIF reflects the promise as much as the operation.
- 8 orders have status `delivered` but no delivery date. Counted as failures (no proof of delivery).
- Counting items instead of orders inflated seller totals by 12459 and every generic test still passed. Rule-level tests come in stage 5.

**Decisions**
- Orders in transit are out of the denominator.
- On time is compared by date, not time.
- Reference month is the month of the promised date.

## Stage 5: data quality

**What changed**
- 2 singular tests: deliveries before purchase (warn, 0 cases) and mart total reconciles with source orders.
- 2 unit tests: OTIF flags against the README rule (5 fictitious orders, one per case) and one order counted once per seller.
- Source freshness on `_loaded_at`: warn after 7 days, error after 30.

**Findings**
- Removing the `distinct` from the seller mart, which passed every test in stage 4, now fails the unit test before the table is built, and the reconciliation test fails on real data.
- Comparing delivery by time instead of date turns an order delivered at 23:00 on the promised day into a late one. The unit test catches it.

**Decisions**
- Deliveries before purchase are a warning, not an error: the source is public and cannot be fixed, so the count is documented instead.
- Unit tests run in development and CI, not in production runs (`--exclude-resource-type unit_test`): the logic does not change between runs.

## Stage 6: documentation and lineage

**What changed**
- Every column of the marts has a description: coverage went from 28.8% to 100% (scripts/check_docs_coverage.py).
- Doc blocks for columns repeated across models and for the OTIF rule, written once and reused.
- Landing page with where to start, and the Streamlit dashboard as an exposure at the end of the lineage.
- Static dbt docs published on GitHub Pages.

**Decisions**
- 100% column coverage is required for marts only: they are the layer people consume. Staging and intermediate document the model and the columns that carry a rule.
- The exposure depends on fct_orders, which is what the dashboard reads today. It moves to the OTIF mart in stage 8.
- Docs are generated locally for now: `dbt docs generate` needs a database connection, which only exists in CI from stage 7.

## Stage 7: CI

**What changed**
- GitHub Actions runs on every PR: SQL lint, source freshness, dbt build and 100% docs coverage of the marts.
- CI runs the real ingestion path (CSV → OLTP → raw) on a versioned sample of 500 orders.
- dbt docs are generated and published to GitHub Pages on every merge to main.
- main is protected: merge only with a green check.

**Decisions**
- The sample keeps referential integrity and always includes the OTIF edge cases (every non-delivered status, delivered without a date), with a fixed seed so it is reproducible.
- One space before `as` instead of aligned aliases: alignment does not work with dbt macros, because the linter reads the compiled SQL.
- ST06 (simple columns before calculated ones) is disabled: columns in the facts are grouped by subject, which reads better for consumers.
- Lint runs before the build, so a style error fails in seconds.

## Stage 8: Dashboard

**What changed**
- New Streamlit dashboard with a dark theme: KPI cards with monthly trend, outcome of finalized orders by month, an OTIF bridge (from finalized orders to OTIF), purchase heatmap, OTIF by state and the sellers with the lowest OTIF.
- Filters by period (6, 12, 24 months or all) and delivery state; KPIs compare with the previous period of the same length.
- The OTIF flags (`is_finalized`, `is_on_time`, `is_in_full`, `is_otif`, `delivery_delay_days`) are now columns of `fct_orders`, documented and tested.
- The code is split in three modules: data (`dashboard_data.py`), charts (`dashboard_charts.py`) and layout (`dashboard.py`).
- The exposure now lists the three marts the dashboard reads.

**Decisions**
- No business rule in the BI layer: the dashboard only filters and aggregates the flags calculated in dbt. If the OTIF rule changes, it changes in one place.
- The reference month is the promised month, the same one used in the OTIF mart.
- The last months are cut when their volume is below 30% of the median: their promises fall after the end of the data, so they would show a false drop.
- Sellers and states need a minimum number of finalized orders (10 and 30) so one late order does not put a small seller at the top of the list.

