"""Build a small, consistent sample of the Olist dataset for CI.

CI cannot download the dataset from Kaggle, so it runs on a sample committed to the
repository. The sample keeps referential integrity: every item, payment and review
points to a sampled order, and every seller, product and customer is one that a
sampled order uses. It also forces in the edge cases of the OTIF rule.

Usage (from the repository root, with the full CSVs in data/raw):
    python scripts/make_ci_sample.py
    python scripts/make_ci_sample.py --orders 1000 --seed 7
"""

import argparse
from pathlib import Path

import pandas as pd

FILES = {
    "orders": "olist_orders_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}

# casos de borda da regra de OTIF que a amostra precisa ter, mesmo que o sorteio não pegue
EDGE_CASES_PER_STATUS = 20


def read(source: Path, table: str) -> pd.DataFrame:
    # tudo como texto: a amostra sai com os valores exatamente iguais ao arquivo original
    return pd.read_csv(source / FILES[table], dtype=str)


def pick_orders(orders: pd.DataFrame, n_orders: int, seed: int) -> pd.DataFrame:
    """Edge cases first, then a random sample of the rest up to n_orders."""
    delivered_without_date = orders[
        (orders["order_status"] == "delivered") & orders["order_delivered_customer_date"].isna()
    ]
    # embaralha e pega as primeiras N de cada status: um sorteio por status, sem groupby.apply
    other_statuses = (
        orders[orders["order_status"] != "delivered"]
        .sample(frac=1, random_state=seed)
        .groupby("order_status")
        .head(EDGE_CASES_PER_STATUS)
    )
    forced = pd.concat([delivered_without_date, other_statuses]).drop_duplicates("order_id")

    remaining = orders[~orders["order_id"].isin(forced["order_id"])]
    n_random = max(n_orders - len(forced), 0)
    sampled = remaining.sample(min(n_random, len(remaining)), random_state=seed)
    return pd.concat([forced, sampled]).sort_values("order_id")


def build_sample(source: Path, n_orders: int, seed: int) -> dict[str, pd.DataFrame]:
    orders = pick_orders(read(source, "orders"), n_orders, seed)
    order_ids = set(orders["order_id"])

    def by_order(table: str) -> pd.DataFrame:
        df = read(source, table)
        return df[df["order_id"].isin(order_ids)]

    order_items = by_order("order_items")
    customers = read(source, "customers")
    sellers = read(source, "sellers")
    products = read(source, "products")

    return {
        "orders": orders,
        "order_items": order_items,
        "payments": by_order("payments"),
        "reviews": by_order("reviews"),
        "customers": customers[customers["customer_id"].isin(orders["customer_id"])],
        "sellers": sellers[sellers["seller_id"].isin(order_items["seller_id"])],
        "products": products[products["product_id"].isin(order_items["product_id"])],
        # tabela pequena de referência: vai inteira
        "category_translation": read(source, "category_translation"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=Path("data/raw"), help="folder with the full CSVs")
    parser.add_argument("--target", type=Path, default=Path("ci/sample"), help="folder for the sample CSVs")
    parser.add_argument("--orders", type=int, default=500, help="number of orders in the sample")
    parser.add_argument("--seed", type=int, default=42, help="random seed, for a reproducible sample")
    args = parser.parse_args()

    missing = [name for name in FILES.values() if not (args.source / name).exists()]
    if missing:
        raise SystemExit(f"Missing files in {args.source}: {', '.join(missing)}")

    sample = build_sample(args.source, args.orders, args.seed)

    args.target.mkdir(parents=True, exist_ok=True)
    for table, df in sample.items():
        df.to_csv(args.target / FILES[table], index=False)
        print(f"{FILES[table]:42} {len(df):>6} rows")


if __name__ == "__main__":
    main()