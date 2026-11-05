import json
import duckdb
import great_expectations as gx
from load_data import DB_PATH, TABLES

gxe = gx.expectations
RULES_PATH = "ge_rules.json"
# Rule-based tools need a human to name which columns are categorical
CATEGORICAL_COLUMNS = {"products": ["product_category_name"], "orders": ["order_status"], "payments": ["payment_type"]}

TYPE_MAP = {
    "expect_table_columns_to_match_set": "SCHEMA DRIFT",
    "expect_column_values_to_be_of_type": "TYPE MISMATCH",
    "expect_table_row_count_to_be_between": "VOLUME DROP",
    "expect_column_values_to_not_be_null": "NULL SPIKE",
    "expect_column_distinct_values_to_be_in_set": "CATEGORICAL INCONSISTENCY",
}

def _load_df(table):
    con = duckdb.connect(DB_PATH)
    df = con.execute(f"SELECT * FROM {table}").fetchdf()
    con.close()
    return df

def build_rules():
    """Run once while the pipeline is healthy."""
    rules = {}
    for table in TABLES:
        df = _load_df(table)
        rules[table] = {
            "columns": list(df.columns),
            "dtypes": {c: str(df[c].dtype) for c in df.columns},
            "row_count": int(len(df)),
            "null_fraction": {c: float(df[c].isna().mean()) for c in df.columns},
            "categories": {c: sorted(df[c].dropna().unique().tolist())
                           for c in CATEGORICAL_COLUMNS.get(table, [])},
        }
    with open(RULES_PATH, "w") as f:
        json.dump(rules, f)
    print(f"GE rules built for {len(rules)} tables -> {RULES_PATH}")

def _make_suite(table, rules, df):
    r = rules[table]
    suite = gx.ExpectationSuite(name=f"{table}_suite")
    suite.add_expectation(gxe.ExpectTableColumnsToMatchSet(column_set=r["columns"], exact_match=True))
    suite.add_expectation(gxe.ExpectTableRowCountToBeBetween(min_value=int(r["row_count"] * 0.9)))
    for col in r["columns"]:
        if col not in df.columns:
            continue  # a missing column is already caught by the column-set rule
        suite.add_expectation(gxe.ExpectColumnValuesToBeOfType(column=col, type_=r["dtypes"][col].lower()))
        suite.add_expectation(gxe.ExpectColumnValuesToNotBeNull(
            column=col, mostly=max(0.0, 1 - r["null_fraction"][col] - 0.05)))
    for col, values in r["categories"].items():
        if col in df.columns:
            suite.add_expectation(gxe.ExpectColumnDistinctValuesToBeInSet(column=col, value_set=values))
    return suite

def validate_table(table, rules):
    df = _load_df(table)
    context = gx.get_context(mode="ephemeral")
    source = context.data_sources.add_pandas("pandas")
    asset = source.add_dataframe_asset(name=table)
    batch_def = asset.add_batch_definition_whole_dataframe("whole")
    batch = batch_def.get_batch(batch_parameters={"dataframe": df})
    result = batch.validate(_make_suite(table, rules, df))
    found = set()
    for r in result.results:
        if not r.success:
            found.add(TYPE_MAP.get(r.expectation_config.type, r.expectation_config.type))
    return [{"table": table, "type": t} for t in sorted(found)]

def run_ge_checks():
    with open(RULES_PATH) as f:
        rules = json.load(f)
    failures = []
    for table in TABLES:
        failures.extend(validate_table(table, rules))
    return failures