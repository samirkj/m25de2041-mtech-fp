import duckdb
from load_data import DB_PATH, TABLES

def compute_table_stats(table, db_path=DB_PATH):
    con = duckdb.connect(db_path)
    columns_df = con.execute(f"DESCRIBE {table}").fetchdf()
    row_count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    columns = dict(zip(columns_df.column_name, columns_df.column_type))
    null_fractions = {}
    distinct_counts = {}

    for col, dtype in columns.items():
        null_count = con.execute(f'SELECT COUNT(*) FROM {table} WHERE "{col}" IS NULL').fetchone()[0]
        null_fractions[col] = null_count / row_count if row_count else 0
        if dtype == "VARCHAR":
            distinct_counts[col] = con.execute(f'SELECT COUNT(DISTINCT "{col}") FROM {table}').fetchone()[0]

    con.close()
    return {
        "columns": columns,
        "row_count": row_count,
        "null_fractions": null_fractions,
        "distinct_counts": distinct_counts,
    }