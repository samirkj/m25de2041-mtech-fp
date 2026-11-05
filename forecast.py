import logging
import os
import numpy as np
import pandas as pd
from xgboost import XGBRegressor

logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
logging.getLogger("prophet").setLevel(logging.WARNING)
try:
    from prophet import Prophet
    HAS_PROPHET = True
except Exception as e:
    HAS_PROPHET = False
    print("Prophet unavailable, using XGBoost only:", e)

HISTORY_PATH = "spend_history.csv"
FEATS = ["lag7", "lag14", "roll7", "dow", "month_end"]

def make_history(days=120, seed=42):
    """Synthetic daily pipeline spend (USD): trend + weekly pattern + month-end bump + spikes + noise."""
    rng = np.random.default_rng(seed)
    ds = pd.date_range(end=pd.Timestamp.today().normalize() - pd.Timedelta(days=1), periods=days)
    t = np.arange(days)
    weekly = np.array([2.0, 2.5, 3.0, 2.5, 1.5, -4.0, -5.5])[ds.dayofweek]
    month_end = np.where(ds.day >= 28, 3.0, 0.0)
    spikes = np.zeros(days)
    spikes[rng.choice(days, size=4, replace=False)] = 6.0
    y = 24 + 0.04 * t + weekly + month_end + spikes + rng.normal(0, 1.0, days)
    df = pd.DataFrame({"ds": ds, "y": y.round(2)})
    df.to_csv(HISTORY_PATH, index=False)
    return df

def load_history():
    if not os.path.exists(HISTORY_PATH):
        make_history()
    return pd.read_csv(HISTORY_PATH, parse_dates=["ds"])

def _xgb_frame(df):
    d = df.copy()
    d["lag7"] = d["y"].shift(7)       # features only use data at least 7 days old,
    d["lag14"] = d["y"].shift(14)     # so every forecast is a genuine 7-day-ahead forecast
    d["roll7"] = d["y"].shift(7).rolling(7).mean()
    d["dow"] = d["ds"].dt.dayofweek
    d["month_end"] = (d["ds"].dt.day >= 28).astype(int)
    return d

def _fit_xgb(train_df):
    d = _xgb_frame(train_df).dropna(subset=FEATS + ["y"])
    model = XGBRegressor(n_estimators=200, max_depth=3, learning_rate=0.05, random_state=0)
    model.fit(d[FEATS], d["y"])
    return model

def _prophet_forecast(train_df, periods):
    m = Prophet(weekly_seasonality=True, yearly_seasonality=False, daily_seasonality=False)
    m.add_seasonality(name="monthly", period=30.5, fourier_order=3)
    m.fit(train_df[["ds", "y"]])
    future = m.make_future_dataframe(periods=periods)
    return m.predict(future)["yhat"].tail(periods).values

def mape(actual, predicted):
    actual, predicted = np.asarray(actual), np.asarray(predicted)
    return float(np.mean(np.abs((actual - predicted) / actual)) * 100)

def evaluate(test_days=28, horizon=7):
    """Rolling-origin evaluation: refit every 7 days, forecast the next 7, compare to actuals."""
    hist = load_history()
    n = len(hist)
    frame = _xgb_frame(hist)
    actual, x_preds, p_preds = [], [], []
    for b in range(n - test_days, n, horizon):
        end = min(b + horizon, n)
        train = hist.iloc[:b]
        actual.extend(hist.iloc[b:end]["y"].values)
        x_preds.extend(_fit_xgb(train).predict(frame.iloc[b:end][FEATS]))
        if HAS_PROPHET:
            p_preds.extend(_prophet_forecast(train, end - b))
    results = {"xgboost": mape(actual, x_preds)}
    if HAS_PROPHET:
        results["prophet"] = mape(actual, p_preds)
        results["ensemble"] = mape(actual, (np.array(x_preds) + np.array(p_preds)) / 2)
    for name, value in results.items():
        print(f"{name:9s} MAPE: {value:.2f}%")
    return results

def forecast_next(horizon=7):
    hist = load_history()
    future_ds = pd.date_range(hist["ds"].max() + pd.Timedelta(days=1), periods=horizon)
    full = pd.concat([hist, pd.DataFrame({"ds": future_ds, "y": np.nan})], ignore_index=True)
    out = pd.DataFrame({"ds": future_ds})
    out["xgboost"] = _fit_xgb(hist).predict(_xgb_frame(full).iloc[len(hist):][FEATS])
    if HAS_PROPHET:
        out["prophet"] = _prophet_forecast(hist, horizon)
        out["forecast"] = out[["xgboost", "prophet"]].mean(axis=1)
    else:
        out["forecast"] = out["xgboost"]
    num = out.select_dtypes("number").columns
    out[num] = out[num].round(2)
    return out