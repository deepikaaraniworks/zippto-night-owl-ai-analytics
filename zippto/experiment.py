"""Free delivery vs control: randomisation, effects with uncertainty, novelty.

The unit of randomisation is the customer, so every test is either run on one
row per customer or uses standard errors clustered by customer.
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest

from . import config

T, C = "free_delivery", "control"
LAUNCH = pd.Timestamp(config.LAUNCH)


def user_table(tables):
    """One row per assigned customer, including customers who never ordered."""
    o, u = tables["orders"], tables["customers"].copy()
    post, pre = o[o["since_launch"]], o[~o["since_launch"]]
    night = post[post["is_night"]].groupby("customer_id").agg(
        night_orders=("order_id", "size"), night_variable_cm=("variable_cm", "sum"),
        night_loaded_cm=("contribution_margin", "sum"), night_refunds=("refund_amount", "sum"))
    day = post[~post["is_night"]].groupby("customer_id").agg(
        day_orders=("order_id", "size"), day_cm=("variable_cm", "sum"), day_refunds=("refund_amount", "sum"))
    before = pre.groupby("customer_id").agg(pre_orders=("order_id", "size"), pre_gmv=("gmv", "sum"))
    u = u.set_index("customer_id").join([night, day, before]).fillna(
        {c: 0 for c in [*night.columns, *day.columns, *before.columns]})
    u["converted"] = (u["night_orders"] > 0).astype(int)
    u["total_cm"] = u["night_variable_cm"] + u["day_cm"]
    u["total_orders"] = u["night_orders"] + u["day_orders"]
    u["tenure_days"] = (LAUNCH - pd.to_datetime(u["signup_date"])).dt.days
    return u.reset_index()


def randomisation_checks(u):
    """Sample-ratio mismatch plus balance of pre-experiment characteristics."""
    t, c = u[u.experiment_group == T], u[u.experiment_group == C]
    rows = [{"check": "Group sizes (expected 50/50)", "free_delivery": len(t), "control": len(c),
             "std_mean_diff": np.nan, "p_value": stats.binomtest(len(t), len(u), 0.5).pvalue}]
    city = stats.chi2_contingency(pd.crosstab(u.city, u.experiment_group))
    rows.append({"check": "City mix (chi-square)", "free_delivery": np.nan, "control": np.nan,
                 "std_mean_diff": np.nan, "p_value": city.pvalue})
    for label, col in [("Days since signup", "tenure_days"), ("Pre-launch orders per user", "pre_orders"),
                       ("Pre-launch GMV per user", "pre_gmv")]:
        smd = (t[col].mean() - c[col].mean()) / np.sqrt((t[col].var() + c[col].var()) / 2)
        rows.append({"check": label, "free_delivery": t[col].mean(), "control": c[col].mean(),
                     "std_mean_diff": smd, "p_value": stats.ttest_ind(t[col], c[col], equal_var=False).pvalue})
    return pd.DataFrame(rows)


def _welch(metric, t, c):
    diff = t.mean() - c.mean()
    res = stats.ttest_ind(t, c, equal_var=False)
    ci = res.confidence_interval(0.95)
    # 95% CI for the relative lift (delta method on the ratio of two independent means)
    ratio = t.mean() / c.mean()
    se = abs(ratio) * np.sqrt(t.var() / len(t) / t.mean() ** 2 + c.var() / len(c) / c.mean() ** 2)
    return {"metric": metric, "free_delivery": t.mean(), "control": c.mean(), "difference": diff,
            "ci_low": ci.low, "ci_high": ci.high, "lift_pct": 100 * diff / abs(c.mean()),
            "lift_ci_low": 100 * (ratio - 1 - 1.96 * se), "lift_ci_high": 100 * (ratio - 1 + 1.96 * se),
            "p_value": res.pvalue}


def _clustered(metric, frame, col):
    """Per-order metric with standard errors clustered by customer."""
    d = frame[["customer_id", "experiment_group", col]].copy()
    d["treat"] = (d.experiment_group == T).astype(int)
    fit = smf.ols(f"{col} ~ treat", data=d).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(d.customer_id)[0]})
    base, diff = fit.params["Intercept"], fit.params["treat"]
    lo, hi = fit.conf_int().loc["treat"]
    return {"metric": metric, "free_delivery": base + diff, "control": base, "difference": diff,
            "ci_low": lo, "ci_high": hi, "lift_pct": 100 * diff / abs(base),
            "lift_ci_low": np.nan, "lift_ci_high": np.nan, "p_value": fit.pvalues["treat"]}


def effects(tables, u=None):
    u = user_table(tables) if u is None else u
    t, c = u[u.experiment_group == T], u[u.experiment_group == C]
    o = tables["orders"]
    night = o[o.since_launch & o.is_night]

    k = np.array([t.converted.sum(), c.converted.sum()])
    n = np.array([len(t), len(c)])
    lo, hi = confint_proportions_2indep(k[0], n[0], k[1], n[1], method="wald")
    rows = [{"metric": "Night conversion (% of assigned users)", "free_delivery": 100 * t.converted.mean(),
             "control": 100 * c.converted.mean(), "difference": 100 * (t.converted.mean() - c.converted.mean()),
             "ci_low": 100 * lo, "ci_high": 100 * hi, "lift_pct": 100 * (t.converted.mean() / c.converted.mean() - 1),
             "lift_ci_low": np.nan, "lift_ci_high": np.nan, "p_value": proportions_ztest(k, n)[1]}]
    rows += [
        _welch("Night orders per assigned user", t.night_orders, c.night_orders),
        _welch("Night orders per converted user (frequency)", t.night_orders[t.converted == 1],
               c.night_orders[c.converted == 1]),
        _clustered("Night AOV, GMV (Rs)", night, "gmv"),
        _clustered("Margin per night order before store cost (Rs)", night, "variable_cm"),
        _clustered("Margin per night order after store cost (Rs)", night, "contribution_margin"),
        _welch("Night margin per assigned user before store cost (Rs)", t.night_variable_cm, c.night_variable_cm),
        _welch("Day orders per assigned user", t.day_orders, c.day_orders),
        _welch("All orders per assigned user", t.total_orders, c.total_orders),
        _welch("All margin per assigned user before store cost (Rs)", t.total_cm, c.total_cm),
        _welch("All margin per user, net of refunds (Rs)", t.total_cm - t.night_refunds - t.day_refunds,
               c.total_cm - c.night_refunds - c.day_refunds),
    ]
    # Robustness: adjust for pre-launch behaviour, because signup tenure differs very slightly by group
    d = u.assign(treat=(u.experiment_group == T).astype(int))
    fit = smf.ols("night_orders ~ treat + tenure_days + pre_orders + pre_gmv + city", data=d).fit(cov_type="HC1")
    lo, hi = fit.conf_int().loc["treat"]
    base = c.night_orders.mean()
    rows.append({"metric": "Night orders per user, covariate-adjusted", "free_delivery": base + fit.params["treat"],
                 "control": base, "difference": fit.params["treat"], "ci_low": lo, "ci_high": hi,
                 "lift_pct": 100 * fit.params["treat"] / base, "lift_ci_low": 100 * lo / base,
                 "lift_ci_high": 100 * hi / base, "p_value": fit.pvalues["treat"]})
    return pd.DataFrame(rows)


def weekly_effects(tables, u=None):
    """Night orders per assigned user, by group, for each week after launch."""
    u = user_table(tables) if u is None else u
    o = tables["orders"]
    night = o[o.since_launch & o.is_night]
    wide = night.groupby(["customer_id", "week"]).size().unstack(fill_value=0)
    wide = wide.reindex(u.customer_id, fill_value=0)
    group = u.experiment_group.to_numpy()
    rows = []
    for week in sorted(wide.columns):
        values = wide[week].to_numpy()
        row = _welch("night orders per user", pd.Series(values[group == T]), pd.Series(values[group == C]))
        row.update(week=int(week), launch_week=int(week) - 8)
        rows.append(row)
    return pd.DataFrame(rows).drop(columns="metric")


def novelty_test(tables, u=None):
    """Did the lift shrink? Compare each user's (last 4 weeks - first 4 weeks) between groups."""
    u = user_table(tables) if u is None else u
    o = tables["orders"]
    night = o[o.since_launch & o.is_night]
    half = np.where(night.week <= 12, "early", "late")
    wide = night.groupby(["customer_id", half]).size().unstack(fill_value=0)
    wide = wide.reindex(u.customer_id, fill_value=0)
    change = (wide["late"] - wide["early"]).to_numpy()
    group = u.experiment_group.to_numpy()
    res = stats.ttest_ind(change[group == T], change[group == C], equal_var=False)
    ci = res.confidence_interval()
    out = {"difference_in_change": change[group == T].mean() - change[group == C].mean(),
           "ci_low": ci.low, "ci_high": ci.high, "p_value": res.pvalue}
    for name, col in [("early", wide["early"].to_numpy()), ("late", wide["late"].to_numpy())]:
        out[f"{name}_lift_pct"] = 100 * (col[group == T].mean() / col[group == C].mean() - 1)
    weekly = weekly_effects(tables, u)
    fit = stats.linregress(weekly.launch_week, weekly.lift_pct)
    out.update(lift_slope_pts_per_week=fit.slope, slope_p_value=fit.pvalue)
    return out


def habit_analysis(tables, u=None):
    """Do night users also order more in the day? Descriptive, not causal."""
    u = user_table(tables) if u is None else u
    u = u.copy()
    u["segment"] = np.where(u.converted == 1, "Ordered at night", "Never ordered at night")
    seg = u.groupby("segment").agg(users=("customer_id", "size"), pre_day_orders=("pre_orders", "mean"),
                                   post_day_orders=("day_orders", "mean"), night_orders=("night_orders", "mean"))
    seg["day_change"] = seg.post_day_orders - seg.pre_day_orders
    seg["day_change_pct"] = 100 * seg.day_change / seg.pre_day_orders
    change = u.day_orders - u.pre_orders
    res = stats.ttest_ind(change[u.converted == 1], change[u.converted == 0], equal_var=False)
    ci = res.confidence_interval()
    did = {"difference": change[u.converted == 1].mean() - change[u.converted == 0].mean(),
           "ci_low": ci.low, "ci_high": ci.high, "p_value": res.pvalue}
    o = tables["orders"]
    day = o[~o.is_night].merge(u[["customer_id", "segment"]], on="customer_id")
    weekly = day.groupby(["week", "segment"]).size().rename("day_orders").reset_index()
    weekly = weekly.merge(seg.users.reset_index(), on="segment")
    weekly["day_orders_per_user"] = weekly.day_orders / weekly.users
    return seg.reset_index(), did, weekly
