"""Filters, KPIs, unit economics, store scorecard and what-if scenarios."""
import numpy as np
import pandas as pd

from . import config

NIGHT_BAND = config.HOUR_BANDS[0][0]


def apply_filters(orders, cities=None, bands=None, weeks=None, groups=None):
    """An empty or None selection means 'all'."""
    m = pd.Series(True, index=orders.index)
    if cities:
        m &= orders.city.isin(cities)
    if bands:
        m &= orders.hour_band.isin(bands)
    if weeks:
        m &= orders.week.between(*weeks)
    if groups:
        m &= orders.experiment_group.isin(groups)
    return orders[m]


def empty_store_night_cost(store_nights, cities=None, bands=None, weeks=None, groups=None):
    """Cost of store-nights with no orders at all. It has no order to sit on, so it is added separately."""
    if (bands and NIGHT_BAND not in bands) or (groups and len(groups) < 2):
        return 0.0
    sn = store_nights[store_nights.orders == 0]
    if cities:
        sn = sn[sn.city.isin(cities)]
    if weeks:
        sn = sn[sn.week.between(*weeks)]
    return float(sn.store_cost.sum())


def repeat_rate(orders):
    per_customer = orders.groupby("customer_id").size()
    return 100 * (per_customer >= 2).mean() if len(per_customer) else np.nan


def kpis(orders, extra_cost=0.0):
    n = len(orders)
    if n == 0:
        return {k: np.nan for k in ["orders", "net_gmv", "aov", "cm_per_order", "repeat_pct", "on_time_pct"]}
    return {"orders": n, "net_gmv": (orders.gmv - orders.refund_amount).sum(), "aov": orders.gmv.mean(),
            "cm_per_order": (orders.contribution_margin.sum() - extra_cost) / n,
            "repeat_pct": repeat_rate(orders), "on_time_pct": 100 * orders.on_time.mean()}


def unit_economics(orders, by):
    """Per-order margin build-up: GMV -> net revenue -> rider -> packaging -> store -> margin."""
    g = orders.groupby(by, observed=True).agg(
        orders=("order_id", "size"), gmv=("gmv", "mean"), discount=("discount", "mean"),
        delivery_fee=("delivery_fee", "mean"), net_revenue=("net_revenue", "mean"),
        rider_cost=("rider_cost", "mean"), packaging=("packaging_cost", "mean"),
        night_store=("night_store_cost", "mean"), cm_per_order=("contribution_margin", "mean"),
        refunds=("refund_amount", "mean"), total_cm=("contribution_margin", "sum"))
    g["cm_after_refunds"] = g.cm_per_order - g.refunds
    return g.reset_index()


def drilldown(orders, level):
    """level is 'city', 'store_id' or 'week'."""
    g = orders.groupby(level).agg(
        orders=("order_id", "size"), gmv=("gmv", "sum"), refunds=("refund_amount", "sum"),
        aov=("gmv", "mean"), cm=("contribution_margin", "sum"), on_time=("on_time", "mean"))
    g["net_gmv"] = g.gmv - g.refunds
    g["cm_per_order"] = g.cm / g.orders
    g["on_time_pct"] = 100 * g.on_time
    return g[["orders", "net_gmv", "aov", "cm", "cm_per_order", "on_time_pct"]].reset_index()


def store_scorecard(orders, store_nights, stores, cities=None, weeks=None):
    """One row per store. Night columns use only post-launch night orders."""
    night = orders[orders.is_night & orders.since_launch]
    sn = store_nights
    if weeks:
        sn = sn[sn.week.between(*weeks)]
    g = night.groupby("store_id").agg(night_orders=("order_id", "size"), night_variable_cm=("variable_cm", "sum"),
                                      night_on_time_pct=("on_time", "mean"))
    g["night_on_time_pct"] *= 100
    g["night_repeat_pct"] = night.groupby("store_id").apply(repeat_rate, include_groups=False) \
        if len(night) else np.nan
    a = orders.groupby("store_id").agg(all_orders=("order_id", "size"), on_time_pct=("on_time", "mean"),
                                       store_total_cm=("variable_cm", "sum"))
    a["on_time_pct"] *= 100
    cost = sn.groupby("store_id").agg(store_nights=("date", "size"), night_store_cost=("store_cost", "sum"))
    out = stores.set_index("store_id").join([a, g, cost])
    if cities:
        out = out[out.city.isin(cities)]
    out = out.fillna({"night_orders": 0, "night_variable_cm": 0, "night_store_cost": 0, "store_nights": 0,
                      "all_orders": 0, "store_total_cm": 0})
    out["night_cm"] = out.night_variable_cm - out.night_store_cost
    out["store_total_cm"] -= out.night_store_cost
    out["night_cm_per_order"] = out.night_cm / out.night_orders.replace(0, np.nan)
    out["orders_per_store_night"] = out.night_orders / out.store_nights.replace(0, np.nan)
    margin = out.night_variable_cm / out.night_orders.replace(0, np.nan)
    out["breakeven_orders_per_night"] = (out.night_store_cost / out.store_nights.replace(0, np.nan)) \
        / margin.where(margin > 0)
    out["status"] = np.where(~out.night_enabled, "No night service",
                             np.where(out.night_cm < 0, "Loss-making at night", "Profitable at night"))
    return out.reset_index().sort_values(["night_enabled", "night_cm"], ascending=[False, True])


def free_group_volume_factor(orders, customers):
    """Control night orders per user / free-delivery night orders per user (from the experiment)."""
    night = orders[orders.is_night & orders.since_launch]
    rate = night.groupby("experiment_group").size() / customers.groupby("experiment_group").size()
    return float(rate["control"] / rate["free_delivery"])


def scenario(night, store_nights, rider_pct=0.0, fee_change=0.0, store_cost=2300.0, volume_pct=0.0,
             end_free_delivery=False, volume_factor=1.0, night_fee=25.0, closed_cities=()):
    """Night profit under changed assumptions. With default arguments it returns the actuals."""
    night = night[~night.city.isin(closed_cities)]
    sn = store_nights[~store_nights.city.isin(closed_cities)]
    weight = np.ones(len(night))
    fee = night.delivery_fee.to_numpy(dtype=float)
    if end_free_delivery:
        free = (night.experiment_group == "free_delivery").to_numpy()
        fee = np.where(free, night_fee, fee)
        weight = np.where(free, volume_factor, 1.0)
    fee = np.clip(fee + fee_change, 0, None)
    weight = weight * (1 + volume_pct / 100)
    revenue = night.net_revenue.to_numpy() - night.delivery_fee.to_numpy() + fee
    rider = night.rider_cost.to_numpy() * (1 + rider_pct / 100)
    variable = float(((revenue - rider - night.packaging_cost.to_numpy()) * weight).sum())
    orders = float(weight.sum())
    fixed = float(len(sn) * store_cost)
    total = variable - fixed
    return {"orders": orders, "variable_cm": variable, "store_cost": fixed, "total_cm": total,
            "cm_per_order": total / orders if orders else np.nan}


def decision_scenarios(orders, store_nights, customers):
    """The options the CFO can choose between, all on the same 8 weeks."""
    night = orders[orders.is_night & orders.since_launch]
    factor = free_group_volume_factor(orders, customers)
    weak = ("Gurugram", "Hyderabad")
    options = [
        ("Actual (half of users get free night delivery)", {}),
        ("End free delivery, all four cities", dict(end_free_delivery=True)),
        ("End free delivery, night only in Bengaluru and Mumbai", dict(end_free_delivery=True, closed_cities=weak)),
        ("Close night operations", dict(closed_cities=("Bengaluru", "Mumbai", *weak))),
    ]
    rows = []
    for name, kw in options:
        r = scenario(night, store_nights, volume_factor=factor, **kw)
        r["option"], r["type"] = name, "Actual" if not kw else "Simulated"
        rows.append(r)
    return pd.DataFrame(rows)[["option", "type", "orders", "variable_cm", "store_cost", "total_cm", "cm_per_order"]]
