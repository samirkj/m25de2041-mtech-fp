import duckdb
from load_data import DB_PATH, load_table
import time
from cost_model import log_action

def _columns(con, table):
    df = con.execute(f"DESCRIBE {table}").fetchdf()
    return dict(zip(df.column_name, df.column_type))

def rename_column_back(issue):
    if issue["type"] != "SCHEMA DRIFT":
        return "REJECTED", "Not applicable: not a schema drift issue"
    if len(issue["missing"]) != 1 or len(issue["new"]) != 1:
        return "ESCALATED", "Ambiguous schema change; needs human review"
    old, new, table = issue["missing"][0], issue["new"][0], issue["table"]
    con = duckdb.connect(DB_PATH)
    con.execute(f'ALTER TABLE {table} RENAME COLUMN "{new}" TO "{old}"')
    con.close()
    return "APPLIED", f"Renamed {table}.{new} back to {old}"

def cast_type_back(issue):
    if issue["type"] != "TYPE MISMATCH":
        return "REJECTED", "Not applicable: not a type mismatch issue"
    table, col, dtype = issue["table"], issue["column"], issue["expected_type"]
    con = duckdb.connect(DB_PATH)
    con.execute(f'ALTER TABLE {table} ALTER COLUMN "{col}" SET DATA TYPE {dtype} USING TRY_CAST("{col}" AS {dtype})')
    con.close()
    return "APPLIED", f"Cast {table}.{col} back to {dtype}"

def impute_nulls(issue):
    if issue["type"] != "NULL SPIKE":
        return "REJECTED", "Not applicable: not a null spike issue"
    table, col = issue["table"], issue["column"]
    con = duckdb.connect(DB_PATH)
    dtype = _columns(con, table)[col]
    if any(k in dtype for k in ("INT", "DOUBLE", "FLOAT", "DECIMAL")):
        fill = con.execute(f'SELECT median("{col}") FROM {table}').fetchone()[0]
        con.execute(f'UPDATE {table} SET "{col}" = {fill} WHERE "{col}" IS NULL')
        detail = f"Filled nulls in {table}.{col} with median {fill}"
    elif dtype == "VARCHAR":
        con.execute(f"""UPDATE {table} SET "{col}" = 'unknown' WHERE "{col}" IS NULL""")
        detail = f"Filled nulls in {table}.{col} with 'unknown'"
    else:
        con.close()
        return "ESCALATED", f"No safe imputation for type {dtype}"
    con.close()
    return "APPLIED", detail

def reingest_table(issue):
    count = load_table(issue["table"])
    return "APPLIED", f"Re-ingested {issue['table']} from source ({count} rows)"

def normalize_categories(issue):
    if issue["type"] != "CATEGORICAL INCONSISTENCY":
        return "REJECTED", "Not applicable: not a categorical issue"
    table, col = issue["table"], issue["column"]
    con = duckdb.connect(DB_PATH)
    con.execute(f"""UPDATE {table} SET "{col}" = LOWER(REPLACE("{col}", ' ', '_')) WHERE "{col}" IS NOT NULL""")
    con.close()
    return "APPLIED", f"Normalized casing/format in {table}.{col}"

def escalate_to_human(issue):
    return "ESCALATED", "Flagged for human review"

ACTIONS = {
    "rename_column_back": {"func": rename_column_back, "desc": "Rename the unexpected new column back to the original name (schema drift)"},
    "cast_type_back": {"func": cast_type_back, "desc": "Cast a column back to its expected data type (type mismatch)"},
    "impute_nulls": {"func": impute_nulls, "desc": "Fill null values with the column median, or 'unknown' for text (null spike)"},
    "normalize_categories": {"func": normalize_categories, "desc": "Standardize casing and formatting of category values (categorical inconsistency)"},
    "reingest_table": {"func": reingest_table, "desc": "Re-load the whole table from the source extract. Heavy and costly; use when rows are missing or no targeted fix applies"},
    "escalate_to_human": {"func": escalate_to_human, "desc": "Flag for a human instead of acting. Use when unsure or the fix could be destructive"},
}

def execute_action(name, issue):
    start = time.time()
    try:
        status, detail = ACTIONS[name]["func"](issue)
    except Exception as e:
        status, detail = "FAILED", str(e)
    log_action(name, issue["table"], time.time() - start)
    return status, detail