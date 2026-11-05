import argparse
import csv
import random
import time
import duckdb
import pandas as pd

from failure_injectors import (inject_schema_drift, inject_null_spike, inject_type_mismatch,
                               inject_volume_drop, inject_categorical_inconsistency, revert_table)
from load_data import DB_PATH, TABLES
from detectors import run_health_checks
from baseline_ge import run_ge_checks
from agent import app
from forecast import forecast_next

HUMAN_RESPONSE_SEC = 900   # assumed human response time for the alert-only baseline; state in the paper

TRUTH = {
    "SCHEMA DRIFT": "rename_column_back",
    "NULL SPIKE": "impute_nulls",
    "TYPE MISMATCH": "cast_type_back",
    "VOLUME DROP": "reingest_table",
    "CATEGORICAL INCONSISTENCY": "normalize_categories",
}

DRIFT = [("customers", "customer_id", "cust_id"), ("customers", "customer_city", "city"),
         ("orders", "order_status", "status"), ("payments", "payment_type", "pay_type"),
         ("order_items", "price", "item_price"), ("products", "product_category_name", "category")]
NULLS = [("payments", "payment_value"), ("order_items", "freight_value"), ("products", "product_weight_g"),
         ("orders", "order_status"), ("customers", "customer_city")]
TYPES = [("order_items", "price"), ("order_items", "freight_value"), ("payments", "payment_value"),
         ("payments", "payment_installments"), ("products", "product_weight_g")]
DROPS = ["orders", "order_items", "payments", "customers"]
CATS = [("products", "product_category_name"), ("orders", "order_status"), ("payments", "payment_type")]

FIELDS = ["trial", "failure", "variant", "gate_on", "agent_fp", "ge_fp", "ge_detected", "ge_type_ok",
          "ge_detect_sec", "agent_detected", "agent_type_ok", "action", "action_correct", "gate_decision",
          "resolved", "exact_restore", "agent_mttr_sec", "cost_usd", "error"]
BOOLS = ["agent_detected", "agent_type_ok", "ge_detected", "ge_type_ok", "action_correct", "resolved", "exact_restore"]

def sample_case(failure, rng):
    """Returns (inject_fn, table, description) with randomized parameters."""
    if failure == "SCHEMA DRIFT":
        table, col, new = rng.choice(DRIFT)
        return (lambda: inject_schema_drift(table, col, new)), table, f"{table}.{col}->{new}"
    if failure == "NULL SPIKE":
        table, col = rng.choice(NULLS)
        frac = round(rng.uniform(0.10, 0.40), 2)
        return (lambda: inject_null_spike(table, col, frac)), table, f"{table}.{col} frac={frac}"
    if failure == "TYPE MISMATCH":
        table, col = rng.choice(TYPES)
        return (lambda: inject_type_mismatch(table, col)), table, f"{table}.{col}"
    if failure == "VOLUME DROP":
        table = rng.choice(DROPS)
        frac = round(rng.uniform(0.15, 0.60), 2)
        return (lambda: inject_volume_drop(table, frac)), table, f"{table} frac={frac}"
    table, col = rng.choice(CATS)
    frac = round(rng.uniform(0.10, 0.40), 2)
    return (lambda: inject_categorical_inconsistency(table, col, frac)), table, f"{table}.{col} frac={frac}"

def exact_restore(table):
    """True if the table is identical to the source CSV (same rows, same values)."""
    try:
        con = duckdb.connect(DB_PATH)
        src = f"read_csv_auto('{TABLES[table]}')"
        n_cur = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        n_src = con.execute(f"SELECT COUNT(*) FROM {src}").fetchone()[0]
        diff = con.execute(f"SELECT COUNT(*) FROM (SELECT * FROM {table} EXCEPT SELECT * FROM {src})").fetchone()[0]
        con.close()
        return n_cur == n_src and diff == 0
    except Exception:
        return False

def run_trial(i, failure, gate_on, forecasts):
    rng = random.Random(f"{failure}-{i}")
    inject, table, desc = sample_case(failure, rng)
    row = {"trial": i, "failure": failure, "variant": desc, "gate_on": gate_on, "error": ""}
    revert_table(table)
    row["agent_fp"] = len(run_health_checks())
    row["ge_fp"] = len(run_ge_checks())
    inject()

    t = time.time()
    ge_types = {f["type"] for f in run_ge_checks()}
    row["ge_detect_sec"] = round(time.time() - t, 2)
    row["ge_detected"] = failure in ge_types
    row["ge_type_ok"] = ge_types == {failure}

    state = {"issues": [], "records": [], "gate_enabled": gate_on}
    if gate_on:
        state["forecast_spend"] = float(forecasts.iloc[i % len(forecasts)]["forecast"])
    t = time.time()
    out = app.invoke(state)
    row["agent_mttr_sec"] = round(time.time() - t, 2)

    types = {x["type"] for x in out["issues"]}
    row["agent_detected"] = failure in types
    row["agent_type_ok"] = types == {failure}
    recs = [r for r in out["records"] if r["issue"]["type"] == failure]
    if recs:
        r = recs[0]
        row["action"] = r["action"]
        row["action_correct"] = r["action"] == TRUTH[failure]
        row["gate_decision"] = r["gate"]
        row["resolved"] = r["resolved"]
        row["cost_usd"] = r["est_cost"] if r["status"] == "APPLIED" else 0.0
    row["exact_restore"] = exact_restore(table)
    revert_table(table)
    return row

def _flag(s):
    return s.astype(str).map({"True": 1.0, "False": 0.0})

def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return c - h, c + h

def summarize(path):
    df = pd.read_csv(path)
    bad = int(df["error"].notna().sum())
    ok = df[df["error"].isna()].copy()
    for c in BOOLS:
        ok[c] = _flag(ok[c])
    g = ok.groupby("failure")
    s = pd.DataFrame({
        "n": g.size(),
        "agent_detect": g["agent_detected"].mean(),
        "ge_detect": g["ge_detected"].mean(),
        "agent_fp": g["agent_fp"].sum(),
        "ge_fp": g["ge_fp"].sum(),
        "action_acc": g["action_correct"].mean(),
        "resolved": g["resolved"].mean(),
        "exact": g["exact_restore"].mean(),
        "agent_mttr_s": g["agent_mttr_sec"].mean(),
        "ge_detect_s": g["ge_detect_sec"].mean(),
        "cost_usd": g["cost_usd"].mean(),
    }).round(2)
    print("\n", s.to_string())
    print(f"\nOverall, n={len(ok)} trials (95% Wilson CI):")
    for c in ["agent_detected", "ge_detected", "action_correct", "resolved", "exact_restore"]:
        col = ok[c].dropna()
        k, n = int(col.sum()), len(col)
        lo, hi = wilson(k, n)
        print(f"  {c:15s} {k}/{n} = {k / n:.1%}   CI [{lo:.1%}, {hi:.1%}]")
    det = ok["ge_detect_sec"].mean()
    print("\nGE MTTR = detection + assumed human response (GE auto-resolves 0%):")
    print("  " + ", ".join(f"{h}s -> {det + h:.0f}s" for h in (60, 300, HUMAN_RESPONSE_SEC)))
    print(f"Agent MTTR (measured, all-in): {ok['agent_mttr_sec'].mean():.1f}s")
    print(f"Trials with errors: {bad} of {len(df)}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--gate", choices=["on", "off"], default="off")
    ap.add_argument("--out", default="results.csv")
    a = ap.parse_args()
    gate_on = a.gate == "on"
    forecasts = forecast_next(7)

    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for failure in TRUTH:
            for i in range(a.trials):
                try:
                    row = run_trial(i, failure, gate_on, forecasts)
                except Exception as e:
                    row = {"trial": i, "failure": failure, "gate_on": gate_on, "error": str(e)[:150]}
                    for t in TABLES:
                        revert_table(t)
                w.writerow({k: row.get(k, "") for k in FIELDS})
                f.flush()
                print(f"{failure} trial {i + 1}/{a.trials} done")
                time.sleep(1.5)
    summarize(a.out)