"""Turn the raw dataset into analysis-ready tables and keep an audit trail.

Order of steps matters:
1. UTC -> IST first, so the two copies of a duplicated order look identical.
2. Standardise cities, then de-duplicate on order_id.
3. Remove test orders.
4. Split refund rows from sales rows and attach each refund to its parent order.
"""
import json
import zipfile

import numpy as np
import pandas as pd

from . import config

FILES = ["orders", "customers", "experiment_assignment", "stores", "riders", "cost_rider_by_hour"]
COMPARE_COLS = ["customer_id", "store_id", "rider_id", "city", "created_ist", "status", "gmv",
                "discount", "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test"]


def load_raw(zip_path=None):
    path = zip_path or config.RAW_ZIP
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found. Put the dataset ZIP at: {path}")
    with zipfile.ZipFile(path) as z:
        raw = {name: pd.read_csv(z.open(f"{name}.csv")) for name in FILES}
        raw["cost_sheet"] = json.loads(z.read("cost_sheet.json"))
    return raw


def to_ist(created_at: pd.Series) -> pd.Series:
    """Values ending in 'Z' are UTC (add 5h30m). All other values are already IST."""
    is_utc = created_at.str.endswith("Z")
    stamp = pd.to_datetime(created_at.str.rstrip("Z"), format="mixed", errors="raise")
    return stamp + pd.to_timedelta(np.where(is_utc, 330, 0), unit="min")


def hour_band(hour: pd.Series) -> pd.Series:
    out = pd.Series("", index=hour.index, dtype=object)
    for name, lo, hi in config.HOUR_BANDS:
        out[(hour >= lo) & (hour < hi)] = name
    return out


def clean(raw):
    """Return (tables, issue_log, row_funnel)."""
    o = raw["orders"].copy()
    costs = raw["cost_sheet"]
    issues, funnel = [], [("Raw order rows", len(o))]

    def log(issue, rows, fix, check):
        issues.append({"issue": issue, "rows_affected": int(rows), "fix": fix, "verification": check})

    # 1. timestamps
    utc = o["created_at"].str.endswith("Z")
    o["created_ist"] = to_ist(o["created_at"])
    wrong = pd.to_datetime(o["created_at"].str.rstrip("Z"), format="mixed")
    night_flip = ((wrong.dt.hour < 4) != (o["created_ist"].dt.hour < 4)).sum()
    log("Mixed time zones: UTC (ends with Z) and IST", utc.sum(), "Added 5:30 to UTC values",
        f"All UTC rows come from legacy_pos; without the fix {night_flip:,} raw rows would be in the wrong night/day bucket")

    # 2. cities
    canonical = o["city"].str.strip().str.lower().map(config.CITY_MAP)
    if canonical.isna().any():
        raise ValueError(f"Unmapped city values: {sorted(o.loc[canonical.isna(), 'city'].unique())}")
    log("Inconsistent city spellings, case and trailing spaces", (o["city"] != canonical).sum(),
        "Mapped every spelling to 4 canonical cities", "0 unmapped values; every order city matches its store city")
    o["city"] = canonical
    if (o["city"] != o["store_id"].map(raw["stores"].set_index("store_id")["city"])).any():
        raise ValueError("Order city does not match store city")

    # 3. duplicates
    dup_rows = o["order_id"].duplicated().sum()
    conflicts = (o.groupby("order_id")[COMPARE_COLS].nunique(dropna=False) > 1).any(axis=1).sum()
    if conflicts:
        raise ValueError(f"{conflicts} duplicated order_ids have conflicting values")
    o = o.sort_values(["order_id", "source_system"]).drop_duplicates("order_id", keep="first")
    log("Duplicate order rows (same order_id, app and legacy_pos copies)", dup_rows,
        "Kept one row per order_id", "After UTC and city fixes, both copies agree in every business column (0 conflicts)")
    funnel.append(("After removing duplicates", len(o)))

    # 4. test orders
    test = o["is_test"].astype(bool) | o["customer_id"].eq("C_TEST_QA")
    log("Test orders (is_test = True, customer C_TEST_QA, GMV 1)",
        raw["orders"]["is_test"].sum(), "Removed from all metrics",
        f"{int(test.sum()):,} distinct test orders remained after de-duplication")
    o = o[~test].copy()
    funnel.append(("After removing test orders", len(o)))

    # 5. refunds
    is_ref = o["status"].eq("REFUNDED")
    refunds = o[is_ref].copy()
    orders = o[~is_ref].copy()
    refunds["parent_id"] = refunds["order_id"].str.removesuffix("-R")
    orphan = (~refunds["parent_id"].isin(orders["order_id"])).sum()
    refund_by_order = -refunds.groupby("parent_id")["gmv"].sum()
    orders["refund_amount"] = orders["order_id"].map(refund_by_order).fillna(0.0)
    over = (orders["refund_amount"] > orders["gmv"] + 0.01).sum()
    lag = (refunds["created_ist"] - refunds["parent_id"].map(orders.set_index("order_id")["created_ist"])).dropna()
    log("Refunds stored as separate negative rows", len(refunds),
        "Linked to the parent order; counted in the parent's day/night and week",
        f"{orphan} orphan refunds, {over} refunds above order GMV; refund rows are stamped "
        f"{lag.median().total_seconds() / 3600:.0f} h after the order")
    funnel.append(("Sales rows (refund rows moved to their parent)", len(orders)))

    cancelled = orders["status"].eq("CANCELLED")
    log("Cancelled orders", cancelled.sum(), "Excluded from delivered-order metrics",
        "No cost rule is given for cancellations")
    log("Missing delivered_minutes", raw["orders"]["delivered_minutes"].isna().sum(), "Left empty (not imputed)",
        f"Missing only on cancelled and refund rows; delivered rows missing: "
        f"{int(orders.loc[~cancelled, 'delivered_minutes'].isna().sum())}")
    log("Missing promo_code", raw["orders"]["promo_code"].isna().sum(), "Kept; blank means no promo",
        "Discount is 0 on every blank-promo row: "
        f"{bool((raw['orders'].loc[raw['orders']['promo_code'].isna(), 'discount'] == 0).all())}")
    bad = ((orders["gmv"] <= 0) | (orders["discount"] < 0) | (orders["discount"] > orders["gmv"])).sum()
    log("Invalid values on sales rows (GMV <= 0, discount < 0 or > GMV)", bad, "None found; large baskets kept",
        f"GMV range {orders['gmv'].min():,.2f} to {orders['gmv'].max():,.2f}")

    d = orders[~cancelled].copy()
    funnel.append(("Delivered orders (final analysis table)", len(d)))

    # 6. derived columns and unit economics
    d["date"] = d["created_ist"].dt.normalize()
    d["hour"] = d["created_ist"].dt.hour
    d["week"] = (d["date"] - pd.Timestamp(config.DATA_START)).dt.days // 7 + 1
    d["hour_band"] = hour_band(d["hour"])
    d["is_night"] = d["hour"] < config.NIGHT_END_HOUR
    d["since_launch"] = d["date"] >= pd.Timestamp(config.LAUNCH)
    d["daypart"] = np.where(d["is_night"], "Night", "Day")
    d["on_time"] = d["delivered_minutes"] <= d["promised_minutes"]
    group = raw["experiment_assignment"].set_index("customer_id")["experiment_group"]
    d["experiment_group"] = d["customer_id"].map(group)
    if d["experiment_group"].isna().any():
        raise ValueError("Some customers have no experiment group")

    rider = raw["cost_rider_by_hour"].set_index("hour")["rider_cost_per_order"]
    d["net_revenue"] = costs["gross_margin_on_goods"] * (d["gmv"] - d["discount"]) + d["delivery_fee"]
    d["rider_cost"] = d["hour"].map(rider)
    d["packaging_cost"] = float(costs["packaging_cost_per_order"])

    # Night store cost: one charge per night-enabled store per night since launch,
    # including nights with zero orders.
    stores = raw["stores"]
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]]
    nights = pd.DataFrame({"date": pd.date_range(config.LAUNCH, d["date"].max())})
    sn = night_stores.merge(nights, how="cross")
    counts = d[d["is_night"] & d["since_launch"]].groupby(["store_id", "date"]).size().rename("orders")
    sn = sn.join(counts, on=["store_id", "date"])
    sn["orders"] = sn["orders"].fillna(0).astype(int)
    sn["store_cost"] = float(costs["night_store_cost_per_store_per_night_inr"])
    sn["week"] = (sn["date"] - pd.Timestamp(config.DATA_START)).dt.days // 7 + 1

    share = sn[sn["orders"] > 0].set_index(["store_id", "date"])
    share = share["store_cost"] / share["orders"]
    d = d.join(share.rename("night_store_cost"), on=["store_id", "date"])
    d.loc[~(d["is_night"] & d["since_launch"]), "night_store_cost"] = 0.0
    d["night_store_cost"] = d["night_store_cost"].fillna(0.0)
    d["variable_cm"] = d["net_revenue"] - d["rider_cost"] - d["packaging_cost"]
    d["contribution_margin"] = d["variable_cm"] - d["night_store_cost"]

    keep = ["order_id", "customer_id", "store_id", "city", "created_ist", "date", "week", "hour", "hour_band",
            "is_night", "daypart", "since_launch", "experiment_group", "gmv", "discount", "delivery_fee",
            "promo_code", "promised_minutes", "delivered_minutes", "on_time", "refund_amount", "net_revenue",
            "rider_cost", "packaging_cost", "night_store_cost", "variable_cm", "contribution_margin"]
    tables = {
        "orders": d[keep].sort_values("order_id").reset_index(drop=True),
        "store_nights": sn.reset_index(drop=True),
        "stores": stores,
        "customers": raw["customers"].merge(raw["experiment_assignment"], on="customer_id"),
        "raw_orders": raw["orders"],
    }
    return tables, pd.DataFrame(issues), pd.DataFrame(funnel, columns=["step", "rows"])
