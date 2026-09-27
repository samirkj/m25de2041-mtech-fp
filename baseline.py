import json
from stats import compute_table_stats
from load_data import TABLES

BASELINE_PATH = "baseline.json"

def capture_baseline():
    baseline = {table: compute_table_stats(table) for table in TABLES}
    with open(BASELINE_PATH, "w") as f:
        json.dump(baseline, f, indent=2)
    print(f"Baseline captured for {len(baseline)} tables -> {BASELINE_PATH}")

if __name__ == "__main__":
    capture_baseline()