{% docs __overview__ %}
# Olist Delivery Analytics

Delivery performance (**OTIF: On Time In Full**) of the sellers of Olist, a Brazilian e-commerce
marketplace, modeled with dbt on Postgres.

**Start here**
- `mart_otif_by_seller_month`: the final metric, one row per seller and month.
- `fct_orders` and `fct_order_items`: the facts, at order and item grain.
- Open the lineage graph (blue button, bottom right) to follow an order from the raw source to the dashboard.

**Layers**

| Layer | Materialization | Role |
|---|---|---|
| staging | view | One model per source table: rename, cast, standardize. No joins |
| intermediate | view | Reusable steps: roll items, payments and reviews up to the order; OTIF flags |
| marts | table | Facts, dimensions and the OTIF mart, the only layer the dashboard reads |

Source code, business rule and known data issues: [GitHub repository](https://github.com/franca-michael/olist-delivery-analytics-dbt).
{% enddocs %}