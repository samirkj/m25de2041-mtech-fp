import time
from baseline_ge import build_rules, run_ge_checks
from failure_injectors import (inject_schema_drift, inject_null_spike, inject_type_mismatch,
                               inject_volume_drop, inject_categorical_inconsistency, revert_table)

build_rules()
print("Healthy check (expect no failures):", run_ge_checks())

CASES = [
    ("SCHEMA DRIFT", inject_schema_drift, "customers"),
    ("NULL SPIKE", inject_null_spike, "payments"),
    ("TYPE MISMATCH", inject_type_mismatch, "order_items"),
    ("VOLUME DROP", inject_volume_drop, "orders"),
    ("CATEGORICAL INCONSISTENCY", inject_categorical_inconsistency, "products"),
]

for expected, inject, table in CASES:
    inject()
    start = time.time()
    found = run_ge_checks()
    elapsed = time.time() - start
    types = sorted({f["type"] for f in found})
    verdict = "CORRECT" if types == [expected] else "CHECK"
    print(f"{expected}: GE flagged {types} in {elapsed:.1f}s -> {verdict}")
    revert_table(table)