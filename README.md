# Olist Delivery Analytics: OTIF with dbt

[![dbt CI](https://github.com/franca-michael/olist-delivery-analytics-dbt/actions/workflows/ci.yml/badge.svg)](https://github.com/franca-michael/olist-delivery-analytics-dbt/actions/workflows/ci.yml)

**dbt docs and lineage:** [franca-michael.github.io/olist-delivery-analytics-dbt](https://franca-michael.github.io/olist-delivery-analytics-dbt/)

An analytics engineering project that measures how often a marketplace keeps its delivery promise (**OTIF: On Time In Full**), by seller, state and month, using the public Olist e-commerce dataset.

## Key results

- **OTIF is above 91%** for finalized orders in 2017 (93.0%) and 2018 (91.4%).
- **But the average order arrives 11 to 12 days before the promised date.** The promise is padded, so a high OTIF reflects a conservative promise as much as a good operation. A better question than "did we deliver on time?" is "how good was the promise?".
- **Rule-level tests caught a bug that generic tests missed.** Counting items instead of orders inflated seller totals by 12,459 while every `unique` and `not_null` test still passed. A unit test and a reconciliation test now fail on that mistake before the table is built.

## Why this project

I have measured OTIF in a real supply-chain operation. This repository shows how I would build that indicator today: a business rule written down before the SQL, a dimensional model with declared grain, tests on the rule itself, documentation for every column people consume, and CI on every change.

## Architecture

```mermaid
flowchart LR
    CSV["Olist CSVs<br/>(Kaggle)"] --> OLTP["Postgres OLTP<br/>(simulates the source system)"]
    OLTP -->|"Python EL in batches"| RAW["Postgres OLAP<br/>raw schema"]
    RAW -->|dbt| STG[staging] --> INT[intermediate] --> MARTS["marts<br/>facts, dimensions, OTIF"]
    MARTS --> DASH["Streamlit<br/>(initial dashboard)"]
    MARTS --> DOCS["dbt docs<br/>GitHub Pages"]
    SAMPLE["500-order sample"] -.->|"every PR"| CI["GitHub Actions<br/>lint, build, tests, docs coverage"]
```

| Layer | Tooling |
|---|---|
| Infrastructure | Docker Compose (Postgres OLTP, Postgres OLAP, pgAdmin) |
| Ingestion | Python (`pandas`, `sqlalchemy`), batch load with a `_loaded_at` column |
| Transformation | dbt Core on Postgres, `dbt_utils` |
| Quality | Generic, singular and unit tests, source freshness, SQLFluff |
| CI/CD | GitHub Actions; dbt docs published to GitHub Pages on every merge |
| Environment | Python 3.12, Poetry |

## Data model

| Model | Grain | Purpose |
|---|---|---|
| `fct_orders` | One row per order | Order lifecycle dates with item, payment and review totals, and the real customer |
| `fct_order_items` | One row per item within an order | Price, freight and seller of each item |
| `dim_customers` | One row per real customer (`customer_unique_id`) | Location from the most recent order, first and last purchase, number of orders |
| `dim_sellers` | One row per seller | Seller location |
| `dim_products` | One row per product | Category in Portuguese and English, physical dimensions |
| `dim_date` | One row per calendar day (2016 to 2018) | Calendar attributes for time analysis |
| `mart_otif_by_seller_month` | One row per seller and reference month | OTIF, on time and in full counts, ready to consume |

## OTIF definition

| Term | Definition | Decision and reason |
|---|---|---|
| Finalized order | `order_status` is `delivered`, `canceled` or `unavailable` | Orders in transit are out of the denominator, so sellers still within the promise are not punished |
| On time | Delivered by the end of the promised day | Compared by date, not time: the promise to the customer is a day |
| In full | Status `delivered` with a delivery date | Olist has no ordered vs delivered quantity, so this is a proxy |
| OTIF | On time **and** in full | Canceled and unavailable orders count as failures |
| Reference month | Month of the promised delivery date | Measures the promises that came due in the period, as logistics teams do |
| Seller | Each seller in the order answers for the whole order | An order with items from two sellers counts once for each of them |

## Design decisions

| Decision | Why | Alternative considered |
|---|---|---|
| Write the OTIF rule as a table before writing SQL | The hard part of OTIF is the definition, not the query; a written rule can be reviewed by the business | Define the rule inside the SQL |
| Each seller answers for the whole order | The customer receives one order; a late item makes the order late | Split the order by item |
| Unit tests on the OTIF flags, one fictitious order per rule case | If someone changes the date comparison or the finalized statuses, the test fails before the model is built | Rely on generic tests only |
| Deliveries before purchase are a warning, not an error | The source is public and cannot be fixed, so the count is documented instead of hidden | Fail the build |
| CI runs on a versioned 500-order sample | Fast, free and reproducible, with referential integrity and the OTIF edge cases forced in | Run CI on the full dataset |
| 100% column documentation required for marts only | Marts are the layer people consume; staging and intermediate document the model and the columns that carry a rule | Require 100% everywhere |
| Date logic uses `dbt.*` macros, never `::date` | Keeps the SQL portable across warehouses | Postgres-only syntax |

## Data quality

| Test type | What it protects | Examples |
|---|---|---|
| Generic (native and `dbt_utils`) | Keys, nulls, relationships, accepted values and ranges | `unique`, `relationships`, `accepted_range` on `otif_pct` |
| Singular | Business rules on real data | Delivery before purchase (warning); mart total reconciles with source orders |
| Unit | The OTIF logic with known cases | Delivered at 23:00 on the promised day is on time; one order counts once per seller |
| Source freshness | Stale data | Warning after 7 days without a load, error after 30 |

### Known data issues

| Issue | Occurrences | Handling |
|---|---|---|
| Delivery recorded before purchase | 0 in the current data | Monitored by a warning-level singular test |
| Status `delivered` without a delivery date | 8 | Counted as an OTIF failure (no proof of delivery) |

## How to run

Prerequisites: Docker Desktop, Python 3.12 (dbt does not support newer versions yet), Poetry and Git.

1. **Clone and configure**
   ```bash
   git clone https://github.com/franca-michael/olist-delivery-analytics-dbt.git
   cd olist-delivery-analytics-dbt
   cp .env.example .env        # change the passwords if you want
   ```
2. **Get the data.** For a quick start, skip this step: the repository has a versioned sample of 500 orders in `ci/sample`. For the full dataset, download the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and extract the CSVs into `data/raw/`.
3. **Start the databases**
   ```bash
   docker compose up -d
   ```
4. **Install dependencies** (with Python 3.12)
   ```bash
   poetry env use 3.12.1    # use your 3.12 version (python --version)
   poetry install
   ```
5. **Load the data** (CSV → OLTP → `raw` schema of the OLAP database)
   ```bash
   poetry run python src/load_olist_data.py --data-dir ci/sample   # quick start
   # or: poetry run python src/load_olist_data.py                  # full dataset
   poetry run python src/el_pipeline.py
   ```
6. **Run dbt** (models and tests)
   ```bash
   set -a; source .env; set +a
   cd olist_delivery_analytics
   poetry run dbt deps
   poetry run dbt source freshness
   poetry run dbt build
   cd ..
   ```
7. **Open the dashboard**
   ```bash
   poetry run streamlit run src/dashboard.py
   ```

## What's next

- Rebuild the dashboard on top of `mart_otif_by_seller_month`, with no business logic in the BI layer.
- Turn `fct_order_items` into an incremental model.
- Track seller history with a snapshot (slowly changing dimension).
- An AI agent that answers business questions using the documented marts and the dbt manifest.

Development notes for every stage are in [DEVLOG.md](DEVLOG.md), and the plan is in the [v1.0 milestone](https://github.com/franca-michael/olist-delivery-analytics-dbt/milestones).

## Author

Michael França · [LinkedIn](https://www.linkedin.com/in/michael-franca-dados/)
