"""Four-week forecast of daily night orders, with a hold-out backtest."""
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

HORIZON = 28
MODELS = {
    "Holt-Winters, damped trend": dict(trend="add", damped_trend=True, seasonal="add", seasonal_periods=7),
    "Holt-Winters, level + weekday": dict(trend=None, seasonal="add", seasonal_periods=7),
}


def daily_night_orders(orders):
    night = orders[orders.is_night & orders.since_launch]
    s = night.groupby("date").size()
    end = orders.date.max()
    start = night.date.min() if len(night) else end
    return s.reindex(pd.date_range(start, end), fill_value=0).astype(float)


def _fit(series, spec):
    return ExponentialSmoothing(series, initialization_method="estimated", **spec).fit()


def _naive(train, h):
    return np.resize(train.to_numpy()[-7:], h)


def backtest(series, holdout=14):
    train, test = series.iloc[:-holdout], series.iloc[-holdout:]
    preds = {name: _fit(train, spec).forecast(holdout).to_numpy() for name, spec in MODELS.items()}
    preds["Seasonal naive (repeat last week)"] = _naive(train, holdout)
    rows = [{"model": k, "mae": np.mean(np.abs(test.to_numpy() - v)),
             "mape_pct": 100 * np.mean(np.abs(test.to_numpy() - v) / test.to_numpy())} for k, v in preds.items()]
    return pd.DataFrame(rows).sort_values("mae").reset_index(drop=True)


def forecast(orders, horizon=HORIZON, seed=42):
    """Return (history, daily forecast, weekly forecast, backtest) using the best smoothing model."""
    series = daily_night_orders(orders)
    if len(series) < 35 or series.mean() < 1:
        raise ValueError("Not enough night history for this selection (need 5+ weeks of night orders).")
    scores = backtest(series)
    best = next(m for m in scores.model if m in MODELS)
    fit = _fit(series, MODELS[best])
    index = pd.date_range(series.index[-1] + pd.Timedelta(days=1), periods=horizon)
    point = fit.forecast(horizon).to_numpy()
    sims = fit.simulate(horizon, repetitions=2000, error="add",
                        rng=np.random.default_rng(seed)).to_numpy()
    sims = np.clip(sims, 0, None)
    daily = pd.DataFrame({"date": index, "forecast": point,
                          "low_80": np.quantile(sims, 0.10, axis=1), "high_80": np.quantile(sims, 0.90, axis=1),
                          "low_95": np.quantile(sims, 0.025, axis=1), "high_95": np.quantile(sims, 0.975, axis=1)})
    weekly = []
    for i in range(horizon // 7):
        block = sims[i * 7:(i + 1) * 7].sum(axis=0)
        weekly.append({"forecast_week": i + 1, "start": index[i * 7], "forecast": point[i * 7:(i + 1) * 7].sum(),
                       "low_95": np.quantile(block, 0.025), "high_95": np.quantile(block, 0.975)})
    scores["used_for_forecast"] = scores.model == best
    return series, daily, pd.DataFrame(weekly), scores
