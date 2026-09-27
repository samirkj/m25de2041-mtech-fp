import duckdb

con = duckdb.connect("agentic_dataops.duckdb")

tables = {
    "customers": "data/raw/olist_customers_dataset.csv",
    "orders": "data/raw/olist_orders_dataset.csv",
    "order_items": "data/raw/olist_order_items_dataset.csv",
    "products": "data/raw/olist_products_dataset.csv",
    "payments": "data/raw/olist_order_payments_dataset.csv",
}

for table_name, csv_path in tables.items():
    con.execute(f"""
        CREATE OR REPLACE TABLE {table_name} AS
        SELECT * FROM read_csv_auto('{csv_path}')
    """)
    row_count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
    print(f"{table_name}: {row_count} rows loaded")

print("\n--- Sample join: orders + customers + payments ---")
sample = con.execute("""
    SELECT o.order_id, c.customer_state, o.order_status, p.payment_value
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN payments p ON o.order_id = p.order_id
    LIMIT 5
""").fetchdf()
print(sample)

con.close()