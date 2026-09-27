import duckdb
from load_data import load_table, DB_PATH

def inject_schema_drift(table="customers", old_col="customer_id", new_col="cust_id", db_path=DB_PATH):
    con = duckdb.connect(db_path)
    con.execute(f"ALTER TABLE {table} RENAME COLUMN {old_col} TO {new_col}")
    print(f"Injected schema drift: {table}.{old_col} -> {table}.{new_col}")
    con.close()

def inject_null_spike(table="payments", column="payment_value", fraction=0.2, db_path=DB_PATH):
    con = duckdb.connect(db_path)
    con.execute(f"UPDATE {table} SET {column} = NULL WHERE random() < {fraction}")
    null_count = con.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL").fetchone()[0]
    total = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"Injected null spike: {table}.{column} now has {null_count}/{total} nulls ({null_count/total:.1%})")
    con.close()

def inject_type_mismatch(table="order_items", column="price", db_path=DB_PATH):
    con = duckdb.connect(db_path)
    con.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DATA TYPE VARCHAR")
    dtype = con.execute(f"DESCRIBE {table}").fetchdf()
    new_type = dtype[dtype.column_name == column].column_type.values[0]
    print(f"Injected type mismatch: {table}.{column} is now type {new_type}")
    con.close()

def inject_volume_drop(table="orders", fraction=0.3, db_path=DB_PATH):
    con = duckdb.connect(db_path)
    before = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    con.execute(f"DELETE FROM {table} WHERE random() < {fraction}")
    after = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"Injected volume drop: {table} went from {before} to {after} rows ({(before-after)/before:.1%} dropped)")
    con.close()

def inject_categorical_inconsistency(table="products", column="product_category_name", fraction=0.2, db_path=DB_PATH):
    con = duckdb.connect(db_path)
    con.execute(f"UPDATE {table} SET {column} = UPPER(REPLACE({column}, '_', ' ')) WHERE random() < {fraction}")
    distinct_count = con.execute(f"SELECT COUNT(DISTINCT {column}) FROM {table}").fetchone()[0]
    print(f"Injected categorical inconsistency: {table}.{column} now has {distinct_count} distinct values")
    con.close()

def revert_table(table, db_path=DB_PATH):
    """Generic revert for ANY injector - reloads the table fresh from its source CSV."""
    count = load_table(table, db_path)
    print(f"Reverted {table}: reloaded {count} rows from source")

def check_schema(table, db_path=DB_PATH):
    con = duckdb.connect(db_path)
    columns = con.execute(f"DESCRIBE {table}").fetchdf()
    print(columns[["column_name", "column_type"]])
    con.close()

if __name__ == "__main__":
    print("=== Schema drift on customers ===")
    inject_schema_drift()
    check_schema("customers")
    revert_table("customers")

    print("\n=== Null spike on payments.payment_value ===")
    inject_null_spike()
    revert_table("payments")

    print("\n=== Type mismatch on order_items.price ===")
    inject_type_mismatch()
    revert_table("order_items")

    print("\n=== Volume drop on orders ===")
    inject_volume_drop()
    revert_table("orders")

    print("\n=== Categorical inconsistency on products.product_category_name ===")
    inject_categorical_inconsistency()
    revert_table("products")

    print("\nAll 5 failure types tested and reverted.")