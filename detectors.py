import json
from stats import compute_table_stats
from load_data import TABLES
from baseline import BASELINE_PATH

def _issue(kind, table, detail, **extra):
    return {"type": kind, "table": table, "message": f"[{table}] {kind}: {detail}", **extra}

def _normalize(v):
    return v.lower().replace(" ", "_")

def run_health_checks():
    with open(BASELINE_PATH) as f:
        baseline = json.load(f)

    issues = []
    for table in TABLES:
        current = compute_table_stats(table)
        base = baseline[table]

        missing = sorted(set(base["columns"]) - set(current["columns"]))
        new = sorted(set(current["columns"]) - set(base["columns"]))
        if missing or new:
            issues.append(_issue("SCHEMA DRIFT", table, f"missing={missing}, new={new}", missing=missing, new=new))

        for col in set(base["columns"]) & set(current["columns"]):
            if base["columns"][col] != current["columns"][col]:
                issues.append(_issue("TYPE MISMATCH", table,
                    f"{col} changed {base['columns'][col]} -> {current['columns'][col]}",
                    column=col, expected_type=base["columns"][col]))

        if current["row_count"] < base["row_count"] * 0.9:
            drop = (base["row_count"] - current["row_count"]) / base["row_count"]
            issues.append(_issue("VOLUME DROP", table, f"{drop:.1%} fewer rows than baseline"))

        for col, base_null in base["null_fractions"].items():
            cur_null = current["null_fractions"].get(col, 0)
            if cur_null - base_null > 0.05:
                issues.append(_issue("NULL SPIKE", table,
                    f"{col} null rate {base_null:.1%} -> {cur_null:.1%}", column=col))

        for col, base_d in base["distinct_counts"].items():
            cur_d = current["distinct_counts"].get(col, base_d)
            if cur_d > base_d * 1.2:
                detail = f"{col} distinct values {base_d} -> {cur_d}"
                known = set(base.get("distinct_values", {}).get(col, []))
                cur_vals = current.get("distinct_values", {}).get(col)
                if known and cur_vals is not None:
                    new_vals = [v for v in cur_vals if v not in known]
                    variants = [v for v in new_vals if _normalize(v) in known]
                    detail += (f" ({len(new_vals)} new values; {len(variants)} are casing/format "
                               f"variants of known values; examples: {new_vals[:3]})")
                issues.append(_issue("CATEGORICAL INCONSISTENCY", table, detail, column=col))
    return issues

if __name__ == "__main__":
    found = run_health_checks()
    if found:
        print(f"Detected {len(found)} issue(s):")
        for i in found:
            print(" -", i["message"])
    else:
        print("No issues detected - pipeline healthy.")