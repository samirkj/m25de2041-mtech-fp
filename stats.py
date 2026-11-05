import duckdb
from load_data import DB_PATH, TABLES

MAX_TRACKED_VALUES = 500   # keep the value list only for low-cardinality text columns

def compute_table_stats(table, db_path=DB_PATH):
    con = duckdb.connect(db_path)
    columns_df = con.execute(f"DESCRIBE {table}").fetchdf()
    row_count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    columns = dict(zip(columns_df.column_name, columns_df.column_type))
    null_fractions, distinct_counts, distinct_values = {}, {}, {}

    for col, dtype in columns.items():
        null_count = con.execute(f'SELECT COUNT(*) FROM {table} WHERE "{col}" IS NULL').fetchone()[0]
        null_fractions[col] = null_count / row_count if row_count else 0
        if dtype == "VARCHAR":
            n = con.execute(f'SELECT COUNT(DISTINCT "{col}") FROM {table}').fetchone()[0]
            distinct_counts[col] = n
            if n <= MAX_TRACKED_VALUES:
                rows = con.execute(
                    f'SELECT DISTINCT "{col}" FROM {table} WHERE "{col}" IS NOT NULL ORDER BY 1').fetchall()
                distinct_values[col] = [r[0] for r in rows]

    con.close()
    return {
        "columns": columns,
        "row_count": row_count,
        "null_fractions": null_fractions,
        "distinct_counts": distinct_counts,
        "distinct_values": distinct_values,
    }