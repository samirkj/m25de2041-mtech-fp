import pandas as pd
from benchmark import summarize as summarize_main
from benchmark_hard import summarize as summarize_hard

for path in ("results_gate_off.csv", "results_gate_on.csv"):
    print(f"\n===== {path} =====")
    summarize_main(path)

on = pd.read_csv("results_gate_on.csv")
off = pd.read_csv("results_gate_off.csv")
vd = on[(on["failure"] == "VOLUME DROP") & on["error"].isna()]
print("\nVolume-drop gate decisions (gate on):")
print(vd["gate_decision"].value_counts().to_string())
print(f"Mean remediation spend per trial: gate off ${off['cost_usd'].mean():.2f}, gate on ${on['cost_usd'].mean():.2f}")

print("\n===== results_hard.csv =====")
summarize_hard("results_hard.csv")