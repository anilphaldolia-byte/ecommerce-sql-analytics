import sqlite3
from pathlib import Path
import pandas as pd

RAW_DIR = Path("data/raw")
DB_PATH = Path("data/olist_analytics.db")

REQUIRED_FILES = {
    "customers": "olist_customers_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translations": "product_category_name_translation.csv",
}


def format_timestamps(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """ISO-8601 strings (YYYY-MM-DD HH:MM:SS) taaki SQLite strftime() cleanly chale."""
    for col in cols:
        if col in df.columns:
            dt = pd.to_datetime(df[col], errors="coerce")
            df[col] = dt.dt.strftime("%Y-%m-%d %H:%M:%S").where(dt.notna(), None)
    return df


def verify_raw_files() -> None:
    missing = [fname for fname in REQUIRED_FILES.values() if not (RAW_DIR / fname).exists()]
    if missing:
        raise FileNotFoundError(
            "data/raw/ mein yeh CSV files missing hain:\n- " + "\n- ".join(missing)
        )


def load_and_clean_tables() -> dict[str, pd.DataFrame]:
    customers = pd.read_csv(
        RAW_DIR / REQUIRED_FILES["customers"],
        dtype={"customer_zip_code_prefix": str},
    ).drop_duplicates(subset=["customer_id"])

    orders = pd.read_csv(RAW_DIR / REQUIRED_FILES["orders"]).drop_duplicates(
        subset=["order_id"]
    )
    orders = format_timestamps(
        orders,
        [
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
    )

    order_items = pd.read_csv(RAW_DIR / REQUIRED_FILES["order_items"])
    order_items = format_timestamps(order_items, ["shipping_limit_date"])
    order_items["price"] = pd.to_numeric(order_items["price"], errors="coerce")
    order_items["freight_value"] = pd.to_numeric(
        order_items["freight_value"], errors="coerce"
    )

    order_payments = pd.read_csv(RAW_DIR / REQUIRED_FILES["order_payments"])
    order_payments["payment_installments"] = pd.to_numeric(
        order_payments["payment_installments"], errors="coerce"
    )
    order_payments["payment_value"] = pd.to_numeric(
        order_payments["payment_value"], errors="coerce"
    )

    # Bulky Portuguese comment columns drop kar rahe hain taaki DB lightweight rahe
    order_reviews = pd.read_csv(
        RAW_DIR / REQUIRED_FILES["order_reviews"],
        usecols=[
            "review_id",
            "order_id",
            "review_score",
            "review_creation_date",
            "review_answer_timestamp",
        ],
    ).drop_duplicates(subset=["review_id", "order_id"])
    order_reviews = format_timestamps(
        order_reviews, ["review_creation_date", "review_answer_timestamp"]
    )
    order_reviews["review_score"] = pd.to_numeric(
        order_reviews["review_score"], errors="coerce"
    )

    products_raw = pd.read_csv(
        RAW_DIR / REQUIRED_FILES["products"],
        usecols=[
            "product_id",
            "product_category_name",
            "product_photos_qty",
            "product_weight_g",
        ],
    )
    translations = pd.read_csv(RAW_DIR / REQUIRED_FILES["translations"])
    products_raw["product_category_name"] = (
        products_raw["product_category_name"].astype("string").str.strip()
    )
    translations["product_category_name"] = (
        translations["product_category_name"].astype("string").str.strip()
    )

    products = products_raw.merge(translations, on="product_category_name", how="left")
    products["category"] = (
        products["product_category_name_english"]
        .fillna(products["product_category_name"])
        .fillna("unknown")
    )
    products = products[
        ["product_id", "category", "product_photos_qty", "product_weight_g"]
    ].drop_duplicates(subset=["product_id"])

    sellers = pd.read_csv(
        RAW_DIR / REQUIRED_FILES["sellers"],
        dtype={"seller_zip_code_prefix": str},
    ).drop_duplicates(subset=["seller_id"])

    return {
        "customers": customers,
        "orders": orders,
        "order_items": order_items,
        "order_payments": order_payments,
        "order_reviews": order_reviews,
        "products": products,
        "sellers": sellers,
    }


def build_database() -> None:
    verify_raw_files()
    tables = load_and_clean_tables()

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    with sqlite3.connect(DB_PATH) as conn:
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="replace", index=False)

        indexes = [
            "CREATE INDEX idx_customers_unique_id ON customers(customer_unique_id)",
            "CREATE INDEX idx_orders_customer_id ON orders(customer_id)",
            "CREATE INDEX idx_orders_purchase_ts ON orders(order_purchase_timestamp)",
            "CREATE INDEX idx_orders_status ON orders(order_status)",
            "CREATE INDEX idx_items_order_id ON order_items(order_id)",
            "CREATE INDEX idx_items_product_id ON order_items(product_id)",
            "CREATE INDEX idx_items_seller_id ON order_items(seller_id)",
            "CREATE INDEX idx_payments_order_id ON order_payments(order_id)",
            "CREATE INDEX idx_reviews_order_id ON order_reviews(order_id)",
        ]
        for idx_sql in indexes:
            conn.execute(idx_sql)

        conn.execute("VACUUM")
        conn.execute("ANALYZE")

        print("=== SQLite Database Ready ===")
        for name in tables:
            count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            print(f"  {name:<16}: {count:,} rows")

        date_min, date_max = conn.execute(
            "SELECT MIN(order_purchase_timestamp), MAX(order_purchase_timestamp) FROM orders"
        ).fetchone()
        delivered = conn.execute(
            "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered'"
        ).fetchone()[0]
        uniq_cust = conn.execute(
            "SELECT COUNT(DISTINCT customer_unique_id) FROM customers"
        ).fetchone()[0]

    size_mb = DB_PATH.stat().st_size / (1024 * 1024)
    print(f"\nDate Range      : {date_min}  to  {date_max}")
    print(f"Delivered Orders: {delivered:,}")
    print(f"Unique Customers: {uniq_cust:,}")
    print(f"DB File Size    : {size_mb:.2f} MB ({DB_PATH})")
    if size_mb > 24:
        print(
            "Note: DB 24 MB se badi hai — GitHub browser upload se pehle hum ise .db.gz compress kar lenge."
        )


if __name__ == "__main__":
    build_database()