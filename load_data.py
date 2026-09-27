import duckdb

DB_PATH = "agentic_dataops.duckdb"

TABLES = {
    "customers": "data/raw/olist_customers_dataset.csv",
    "orders": "data/raw/olist_orders_dataset.csv",
    "order_items": "data/raw/olist_order_items_dataset.csv",
    "products": "data/raw/olist_products_dataset.csv",
    "payments": "data/raw/olist_order_payments_dataset.csv",
}

def load_table(table_name, db_path=DB_PATH):
    """(Re)loads a single table fresh from its source CSV - also used as a reset/revert mechanism."""
    csv_path = TABLES[table_name]
    con = duckdb.connect(db_path)
    con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM read_csv_auto('{csv_path}')")
    row_count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
    con.close()
    return row_count

def load_all():
    for table_name in TABLES:
        count = load_table(table_name)
        print(f"{table_name}: {count} rows loaded")

if __name__ == "__main__":
    load_all()