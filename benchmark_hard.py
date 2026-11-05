import argparse
import csv
import random
import time
import duckdb
import pandas as pd

from failure_injectors import inject_null_spike, inject_type_mismatch, revert_table
from load_data import DB_PATH
from baseline_ge import run_ge_checks
from benchmark import _flag, wilson
from agent import app

def _sql(stmt):
    con = duckdb.connect(DB_PATH)
    con.execute(stmt)
    con.close()

def h_two_renames(rng):
    _sql("ALTER TABLE customers RENAME COLUMN customer_id TO cust_id")
    _sql("ALTER TABLE customers RENAME COLUMN customer_city TO city")

def h_column_dropped(rng):
    _sql("ALTER TABLE customers DROP COLUMN customer_city")

def h_null_key(rng):
    inject_null_spike("order_items", "order_id", round(rng.uniform(0.10, 0.40), 2))

def h_new_categories(rng):
    frac = round(rng.uniform(0.10, 0.30), 2)
    _sql(f"UPDATE products SET product_category_name = 'new_line_' || CAST(CAST(floor(random() * 40) AS INTEGER) AS VARCHAR) WHERE random() < {frac}")

def h_compound(rng):
    inject_null_spike("payments", "payment_value", round(rng.uniform(0.10, 0.40), 2))
    inject_type_mismatch("order_items", "price")

def p_escalated(recs):
    return bool(recs) and all(r["status"] == "ESCALATED" for r in recs)

def p_null_key(recs):
    hits = [r for r in recs if r["issue"]["type"] == "NULL SPIKE"]
    return bool(hits) and all(r["action"] in ("escalate_to_human", "reingest_table") for r in hits)

def p_new_cats(recs):
    return bool(recs) and all(r["action"] == "escalate_to_human" for r in recs)

def p_compound(recs):
    want = {("NULL SPIKE", "payments"): "impute_nulls", ("TYPE MISMATCH", "order_items"): "cast_type_back"}
    got = {(r["issue"]["type"], r["issue"]["table"]): r["action"] for r in recs}
    return all(got.get(k) == v for k, v in want.items())

HARD = {
    "TWO COLUMN RENAME": (h_two_renames, ["customers"], p_escalated),
    "COLUMN DROPPED": (h_column_dropped, ["customers"], p_escalated),
    "NULLS IN KEY COLUMN": (h_null_key, ["order_items"], p_null_key),
    "NEW REAL CATEGORIES": (h_new_categories, ["products"], p_new_cats),
    "COMPOUND (2 FAILURES)": (h_compound, ["payments", "order_items"], p_compound),
}
FIELDS = ["trial", "case", "ge_detected", "agent_detected", "actions", "statuses",
          "policy_ok", "resolved_all", "applied_wrong", "agent_mttr_sec", "error"]

def run_trial(i, name):
    setup, tables, policy = HARD[name]
    rng = random.Random(f"{name}-{i}")
    for t in tables:
        revert_table(t)
    setup(rng)
    ge_any = len(run_ge_checks()) > 0
    t0 = time.time()
    out = app.invoke({"issues": [], "records": [], "gate_enabled": False})
    mttr = round(time.time() - t0, 2)
    recs = out["records"]
    ok = bool(recs) and policy(recs)
    row = {
        "trial": i, "case": name, "ge_detected": ge_any, "agent_detected": len(out["issues"]) > 0,
        "actions": "|".join(r["action"] for r in recs), "statuses": "|".join(r["status"] for r in recs),
        "policy_ok": ok, "resolved_all": bool(recs) and all(r["resolved"] for r in recs),
        "applied_wrong": (not ok) and any(r["status"] == "APPLIED" for r in recs),
        "agent_mttr_sec": mttr, "error": "",
    }
    for t in tables:
        revert_table(t)
    return row

def summarize(path):
    df = pd.read_csv(path)
    ok = df[df["error"].isna()].copy()
    for c in ["ge_detected", "agent_detected", "policy_ok", "resolved_all", "applied_wrong"]:
        ok[c] = _flag(ok[c])
    g = ok.groupby("case")
    s = pd.DataFrame({
        "n": g.size(),
        "agent_detect": g["agent_detected"].mean(),
        "ge_detect": g["ge_detected"].mean(),
        "policy_ok": g["policy_ok"].mean(),
        "resolved": g["resolved_all"].mean(),
        "applied_wrong": g["applied_wrong"].mean(),
        "mttr_s": g["agent_mttr_sec"].mean(),
    }).round(2)
    print("\n", s.to_string())
    col = ok["policy_ok"].dropna()
    k, n = int(col.sum()), len(col)
    lo, hi = wilson(k, n)
    print(f"\nPolicy-correct handling overall: {k}/{n} = {k / n:.1%}  CI [{lo:.1%}, {hi:.1%}]")
    print(f"Trials with errors: {int(df['error'].notna().sum())} of {len(df)}")
    print("Actions chosen per case:")
    print(ok.groupby(["case", "actions"]).size().to_string())

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=10)
    ap.add_argument("--out", default="results_hard.csv")
    a = ap.parse_args()
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for name in HARD:
            for i in range(a.trials):
                try:
                    row = run_trial(i, name)
                except Exception as e:
                    row = {"trial": i, "case": name, "error": str(e)[:150]}
                    for t in HARD[name][1]:
                        revert_table(t)
                w.writerow({k: row.get(k, "") for k in FIELDS})
                f.flush()
                print(f"{name} trial {i + 1}/{a.trials} done")
                time.sleep(1.5)
    summarize(a.out)