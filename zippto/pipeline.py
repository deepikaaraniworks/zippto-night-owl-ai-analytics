"""One call that runs cleaning + SQL answers + experiment + forecast."""
from . import analytics, cleaning, db, experiment, forecast


def run(zip_path=None):
    tables, issues, funnel = cleaning.clean(cleaning.load_raw(zip_path))
    con = db.connect(tables)
    r = {"tables": tables, "issues": issues, "funnel": funnel, "answers": db.run_questions(con)}
    o = tables["orders"]
    users = experiment.user_table(tables)
    r["users"] = users
    r["randomisation"] = experiment.randomisation_checks(users)
    r["effects"] = experiment.effects(tables, users)
    r["weekly"] = experiment.weekly_effects(tables, users)
    r["novelty"] = experiment.novelty_test(tables, users)
    r["habit"], r["habit_did"], r["habit_weekly"] = experiment.habit_analysis(tables, users)
    _, r["forecast_daily"], r["forecast_weekly"], r["backtest"] = forecast.forecast(o)
    r["by_band"] = analytics.unit_economics(o[o.since_launch], "hour_band")
    r["by_city"] = analytics.unit_economics(o[o.since_launch], ["city", "daypart"])
    r["scorecard"] = analytics.store_scorecard(o, tables["store_nights"], tables["stores"])
    r["scenarios"] = analytics.decision_scenarios(o, tables["store_nights"], tables["customers"])
    return r
