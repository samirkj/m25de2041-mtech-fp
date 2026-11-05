import json
from datetime import datetime
from baseline import BASELINE_PATH

PROD_SCALE = 500           # emulates production-size tables relative to this local dataset
VM_RATE_PER_SEC = 0.0005   # USD per compute-second (about $1.80/hour)
SCAN_COST_PER_M = 0.05     # USD per million rows read/written (storage I/O and request costs)
DEFAULT_DURATION_SEC = 0.3
DAILY_BUDGET = 33.0   # USD per day the pipeline may spend (forecast baseline + remediation)
GATE_MIN_COST = 1.0   # actions cheaper than this skip the gate
TELEMETRY_PATH = "telemetry.jsonl"

# Fraction of a table's data each action reads or writes.
# reingest reloads the whole table from object storage; the fixes work in place on a single column.
COST_WEIGHT = {
    "reingest_table": 1.0,
    "cast_type_back": 0.15,
    "impute_nulls": 0.15,
    "normalize_categories": 0.15,
    "rename_column_back": 0.0,
    "escalate_to_human": 0.0,
}

def _table_rows(table):
    with open(BASELINE_PATH) as f:
        return json.load(f)[table]["row_count"]

def estimate_cost(action, table, duration_sec=DEFAULT_DURATION_SEC):
    rows = _table_rows(table) * COST_WEIGHT.get(action, 0.0)
    compute = duration_sec * PROD_SCALE * VM_RATE_PER_SEC
    data = rows * PROD_SCALE / 1e6 * SCAN_COST_PER_M
    return round(compute + data, 4)

def log_action(action, table, duration_sec):
    cost = estimate_cost(action, table, duration_sec)
    record = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "action": action,
        "table": table,
        "duration_sec": round(duration_sec, 4),
        "cost_usd": cost,
    }
    with open(TELEMETRY_PATH, "a") as f:
        f.write(json.dumps(record) + "\n")
    return cost