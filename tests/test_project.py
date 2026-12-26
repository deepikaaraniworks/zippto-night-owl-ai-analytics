"""Run with: python -m pytest -q"""
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from zippto import analytics, assistant, config, pipeline, report


@pytest.fixture(scope="session")
def r():
    return pipeline.run()


@pytest.fixture(scope="session")
def answers(r):
    return {a["id"]: a["result"] for a in r["answers"]}


@pytest.fixture(scope="session")
def independent():
    """The 12 answers recomputed from the raw files, without using zippto's cleaning or SQL."""
    with zipfile.ZipFile(config.RAW_ZIP) as z:
        read = lambda n: pd.read_csv(io.BytesIO(z.read(n)))
        raw, groups, stores = read("orders.csv"), read("experiment_assignment.csv"), read("stores.csv")
    utc = raw.created_at.str[-1] == "Z"
    ts = pd.to_datetime(raw.created_at.str.replace("Z", "").str.replace("T", " "))
    ts = ts.where(~utc, ts + pd.Timedelta("5h30min"))
    o = raw.assign(ts=ts).drop_duplicates("order_id")
    o = o[~o.is_test]
    refunds = o[o.status == "REFUNDED"]
    refunds = pd.Series(-refunds.gmv.values, index=refunds.order_id.str[:-2])
    d = o[o.status == "DELIVERED"].copy()
    d["refund"] = d.order_id.map(refunds).fillna(0)
    d["night"] = d.ts.dt.hour.isin([0, 1, 2, 3])
    s = d[d.ts >= "2026-09-28"].copy()
    prefix = s.store_id.str[1:4]
    s["town"] = prefix.map({"BEN": "Bengaluru", "MUM": "Mumbai", "GUR": "Gurugram", "HYD": "Hyderabad"})
    hour = s.ts.dt.hour
    rider = np.select([hour < 4, (hour < 6) | (hour >= 22)], [58, 42], 34)
    s["var_cm"] = 0.22 * (s.gmv - s.discount) + s.delivery_fee - rider - 7
    nights = (s.ts.dt.normalize().max() - pd.Timestamp("2026-09-28")).days + 1
    night_stores = stores[stores.night_enabled]
    by_city_cost = night_stores.groupby("city").size() * nights * 2300
    n, day = s[s.night], s[~s.night]
    city_cm = (n.groupby("town").var_cm.sum() - by_city_cost) / n.groupby("town").size()
    per_customer = n.groupby("customer_id").size()
    per_user = n.merge(groups, on="customer_id").groupby("experiment_group").size() \
        / groups.groupby("experiment_group").size()
    return {
        "delivered": len(d), "net_gmv": (s.gmv - s.refund).groupby(s.town).sum(),
        "share": 100 * s.night.mean(), "aov": (n.gmv.mean(), day.gmv.mean()),
        "on_time": tuple(100 * (x.delivered_minutes <= x.promised_minutes).mean() for x in (n, day)),
        "cm": ((n.var_cm.sum() - by_city_cost.sum()) / len(n), day.var_cm.mean()),
        "worst_city": city_cm.idxmin(), "repeat": 100 * (per_customer >= 2).mean(),
        "refund": tuple(100 * x.refund.sum() / x.gmv.sum() for x in (n, day)),
        "dups": int(raw.order_id.duplicated().sum()), "utc": int(utc.sum()),
        "per_user": per_user, "lift": 100 * (per_user["free_delivery"] / per_user["control"] - 1),
    }


def test_twelve_answers_match_independent_calculation(answers, independent):
    a, x = answers, independent
    close = lambda got, want: np.testing.assert_allclose(got, want, atol=0.0051)
    assert a["Q01"].delivered_orders[0] == x["delivered"]
    q2 = a["Q02"].set_index("city").net_gmv
    close(q2.sort_index(), x["net_gmv"].sort_index())
    assert list(q2.index) == list(x["net_gmv"].sort_values(ascending=False).index)
    close(a["Q03"].night_share_pct[0], x["share"])
    close(a["Q04"].aov_gmv, x["aov"])
    close(a["Q05"].on_time_pct, x["on_time"])
    close(a["Q06"].cm_per_order, x["cm"])
    assert a["Q07"].city[0] == x["worst_city"]
    close(a["Q08"].night_repeat_pct[0], x["repeat"])
    close(a["Q09"].refund_rate_pct, x["refund"])
    assert a["Q10"].duplicate_rows_removed[0] == x["dups"]
    assert a["Q11"].utc_rows[0] == x["utc"]
    q12 = a["Q12"].set_index("experiment_group")
    np.testing.assert_allclose(q12.night_orders_per_user, x["per_user"][q12.index], atol=0.00006)
    close(q12.lift_pct["free_delivery"], x["lift"])


def test_cleaning(r):
    o = r["tables"]["orders"]
    assert o.order_id.is_unique
    assert set(o.city) == {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
    assert not o.customer_id.str.contains("TEST").any()
    assert (o.gmv > 0).all() and (o.refund_amount <= o.gmv + 0.01).all()
    assert not (o.is_night & ~o.since_launch).any()
    assert list(r["funnel"].rows) == sorted(r["funnel"].rows, reverse=True)


def test_unit_economics_reconcile(r):
    o, sn = r["tables"]["orders"], r["tables"]["store_nights"]
    assert o.night_store_cost.sum() + sn[sn.orders == 0].store_cost.sum() == pytest.approx(sn.store_cost.sum())
    parts = o.net_revenue - o.rider_cost - o.packaging_cost - o.night_store_cost
    np.testing.assert_allclose(o.contribution_margin, parts)


def test_empty_store_night_is_still_charged():
    sn = pd.DataFrame({"city": ["Mumbai"], "week": [9], "orders": [0], "store_cost": [2300.0]})
    assert analytics.empty_store_night_cost(sn) == 2300
    assert analytics.empty_store_night_cost(sn, cities=["Gurugram"]) == 0


def test_experiment(r):
    e = r["effects"].set_index("metric")
    row = e.loc["Night orders per assigned user"]
    assert row.ci_low < row.difference < row.ci_high
    assert len(r["weekly"]) == 8
    assert r["novelty"]["early_lift_pct"] > r["novelty"]["late_lift_pct"]


def test_filters(r):
    o = r["tables"]["orders"]
    f = analytics.apply_filters(o, ["Mumbai"], ["00-04 Night"], (9, 10), ["control"])
    assert len(f) and set(f.city) == {"Mumbai"} and set(f.experiment_group) == {"control"}
    assert f.week.between(9, 10).all() and f.is_night.all()
    assert len(analytics.apply_filters(o)) == len(o)


def test_what_if(r):
    t = r["tables"]
    night = t["orders"][t["orders"].is_night]
    base = analytics.scenario(night, t["store_nights"])
    assert base["total_cm"] == pytest.approx(night.contribution_margin.sum())
    dearer = analytics.scenario(night, t["store_nights"], rider_pct=10)
    assert base["total_cm"] - dearer["total_cm"] == pytest.approx(night.rider_cost.sum() * 0.10)
    more = analytics.scenario(night, t["store_nights"], volume_pct=10)
    assert more["orders"] == pytest.approx(1.1 * base["orders"]) and more["store_cost"] == base["store_cost"]


def test_forecast(r):
    d = r["forecast_daily"]
    assert len(d) == 28 and len(r["forecast_weekly"]) == 4
    assert (d.low_95 <= d.high_95).all() and (d.forecast > 0).all()


def test_reports(r, tmp_path):
    _, pages = report.build_memo(r, tmp_path / "memo.pdf")
    assert pages == 1
    assert report.build_report(r, tmp_path / "report.pdf").stat().st_size > 10_000


def test_assistant_offline(r, monkeypatch):
    monkeypatch.setattr(assistant, "ollama_available", lambda: False)
    bot = assistant.Assistant(r["tables"])
    for question in assistant.SUGGESTED:
        out = bot.ask(question)
        assert out["source"] == "vetted query" and len(out["data"])
    assert bot.ask("tell me a joke")["sql"] is None
    with pytest.raises(Exception):
        bot.con.execute("SELECT * FROM read_csv('/etc/passwd')")


@pytest.mark.parametrize("sql", ["DROP TABLE orders", "SELECT 1; DELETE FROM orders", "COPY orders TO 'x.csv'"])
def test_sql_guard(sql):
    with pytest.raises(ValueError):
        assistant.safe_sql(sql)


def test_number_guard():
    assert assistant.numbers_supported("Margin is -21.52", "cm_per_order -21.52")
    assert not assistant.numbers_supported("Margin is -35", "cm_per_order -21.52")


def test_ollama_path_with_stand_in_server(r, monkeypatch):
    """Checks the HTTP plumbing with a fake server. It does not test a real model."""
    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, body):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            self._send({"models": []})

        def do_POST(self):
            prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["prompt"]
            text = "SELECT COUNT(*) AS n FROM stores" if prompt.startswith("Write one") else "There are 999 stores."
            self._send({"response": text})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(assistant, "OLLAMA_URL", f"http://127.0.0.1:{server.server_port}")
    out = assistant.Assistant(r["tables"]).ask("count the shops please")
    server.shutdown()
    assert out["data"].n[0] == 28
    assert "999" not in out["answer"]  # invented number rejected


PAGES = ["overview", "stores", "what_if", "habit", "experiment_page", "forecast_page", "ask", "cfo"]


def _render(page):
    from views import common, pages
    common.sidebar()
    getattr(pages, page)()


@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("state", [{}, {"f_city": ["Mumbai"], "f_week": (10, 14), "f_group": ["control"]},
                                   {"f_band": ["10-14 Midday"], "f_week": (1, 4)}],
                         ids=["all", "city-week-group", "prelaunch-day"])
def test_every_page_renders(page, state):
    at = AppTest.from_function(_render, args=(page,), default_timeout=300)
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def test_filters_change_kpis_and_clear():
    at = AppTest.from_function(_render, args=("overview",), default_timeout=300)
    at.run()
    before = at.metric[0].value
    at.multiselect(key="f_city").set_value(["Mumbai"]).run()
    assert at.metric[0].value != before
    at.button[0].click().run()
    assert at.metric[0].value == before
