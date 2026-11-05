from failure_injectors import inject_volume_drop, revert_table
from forecast import forecast_next
from agent import app

days = forecast_next(7)
for _, row in days.iterrows():
    f = float(row["forecast"])
    inject_volume_drop()
    out = app.invoke({"issues": [], "records": [], "forecast_spend": f, "gate_enabled": True})
    r = out["records"][0]
    print(f"\n>>> {row['ds'].date()} forecast ${f:.2f} | reingest est ${r['est_cost']:.2f} | {r['gate']} | resolved={r['resolved']}")
    revert_table("orders")