from failure_injectors import (inject_schema_drift, inject_null_spike, inject_type_mismatch,
                               inject_volume_drop, inject_categorical_inconsistency, revert_table)
from agent import app

CASES = [
    ("schema drift", inject_schema_drift, "customers"),
    ("null spike", inject_null_spike, "payments"),
    ("type mismatch", inject_type_mismatch, "order_items"),
    ("volume drop", inject_volume_drop, "orders"),
    ("categorical inconsistency", inject_categorical_inconsistency, "products"),
]

for name, inject, table in CASES:
    print(f"\n########## {name.upper()} ##########")
    inject()
    app.invoke({"issues": [], "records": []})
    revert_table(table)