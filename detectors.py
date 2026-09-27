import json
from stats import compute_table_stats
from load_data import TABLES
from baseline import BASELINE_PATH

def run_health_checks():
    with open(BASELINE_PATH) as f:
        baseline = json.load(f)

    issues = []
    for table in TABLES:
        current = compute_table_stats(table)
        base = baseline[table]

        # Schema drift: columns added/removed vs baseline
        missing_cols = set(base["columns"]) - set(current["columns"])
        new_cols = set(current["columns"]) - set(base["columns"])
        if missing_cols or new_cols:
            issues.append(f"[{table}] SCHEMA DRIFT: missing={missing_cols}, new={new_cols}")

        # Type mismatch: shared columns whose type changed
        for col in set(base["columns"]) & set(current["columns"]):
            if base["columns"][col] != current["columns"][col]:
                issues.append(f"[{table}] TYPE MISMATCH: {col} changed {base['columns'][col]} -> {current['columns'][col]}")

        # Volume drop: row count dropped more than 10% vs baseline
        if current["row_count"] < base["row_count"] * 0.9:
            drop_pct = (base["row_count"] - current["row_count"]) / base["row_count"]
            issues.append(f"[{table}] VOLUME DROP: {drop_pct:.1%} fewer rows than baseline")

        # Null spike: any column's null fraction rose more than 5 points vs baseline
        for col, base_null in base["null_fractions"].items():
            current_null = current["null_fractions"].get(col, 0)
            if current_null - base_null > 0.05:
                issues.append(f"[{table}] NULL SPIKE: {col} null rate {base_null:.1%} -> {current_null:.1%}")

        # Categorical inconsistency: distinct value count rose more than 20% vs baseline
        for col, base_distinct in base["distinct_counts"].items():
            current_distinct = current["distinct_counts"].get(col, base_distinct)
            if current_distinct > base_distinct * 1.2:
                issues.append(f"[{table}] CATEGORICAL INCONSISTENCY: {col} distinct values {base_distinct} -> {current_distinct}")

    return issues

if __name__ == "__main__":
    found = run_health_checks()
    if found:
        print(f"Detected {len(found)} issue(s):")
        for i in found:
            print(" -", i)
    else:
        print("No issues detected - pipeline healthy.")