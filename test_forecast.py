from forecast import load_history, evaluate, forecast_next

hist = load_history()
print(f"History: {len(hist)} days, spend ${hist['y'].min():.1f} to ${hist['y'].max():.1f}, mean ${hist['y'].mean():.1f}\n")
evaluate()
print("\nNext 7 days:")
print(forecast_next().to_string(index=False))