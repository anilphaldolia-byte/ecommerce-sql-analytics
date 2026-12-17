import sqlite3
import time
from pathlib import Path
import pandas as pd

DB_PATH = Path("data/olist_analytics.db")
SQL_DIR = Path("sql_queries")

pd.set_option("display.max_columns", 20)
pd.set_option("display.width", 140)


def main() -> None:
    sql_files = sorted(SQL_DIR.glob("*.sql"))
    if not sql_files:
        raise FileNotFoundError(f"{SQL_DIR}/ mein koi .sql file nahi mili.")

    with sqlite3.connect(DB_PATH) as conn:
        for sql_file in sql_files:
            query = sql_file.read_text(encoding="utf-8")
            start = time.perf_counter()
            df = pd.read_sql_query(query, conn)
            elapsed_ms = (time.perf_counter() - start) * 1000.0

            print(f"\n=== {sql_file.name} | {len(df)} rows | {elapsed_ms:.1f} ms ===")
            if len(df) <= 12:
                print(df.to_string(index=False))
            else:
                print(df.head(5).to_string(index=False))
                print("...")
                print(df.tail(3).to_string(index=False))

            if sql_file.name == "01_kpi_summary.sql":
                delivered_all = conn.execute(
                    "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered'"
                ).fetchone()[0]
                print(
                    f"[Sanity Check] KPI orders sum = {int(df['total_orders'].sum()):,} "
                    f"vs delivered orders table = {delivered_all:,} "
                    f"| Total GMV = R$ {df['total_revenue'].sum():,.2f}"
                )


if __name__ == "__main__":
    main()