"""The eight dashboard pages."""
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from zippto import analytics, config, db, experiment, forecast, memo
from zippto.assistant import SUGGESTED, Assistant

from .common import COLORS, NIGHT, chart, filtered, filters, load, money, need_rows, table

BANDS = [b[0] for b in config.HOUR_BANDS]
UE_FORMATS = {c: "%.2f" for c in ["gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "packaging",
                                  "night_store", "cm_per_order", "refunds", "cm_after_refunds"]}


def overview():
    data, o, extra = filtered()
    st.title("Overview")
    need_rows(o)
    k = analytics.kpis(o, extra)
    cards = [("Delivered orders", f"{k['orders']:,}"), ("Net GMV", f"₹{k['net_gmv'] / 1e7:,.2f} Cr"),
             ("Average order value", f"₹{k['aov']:,.0f}"), ("Margin / order", money(k["cm_per_order"], 2)),
             ("Repeat rate", f"{k['repeat_pct']:.1f}%"), ("On-time", f"{k['on_time_pct']:.1f}%")]
    for col, (label, value) in zip(st.columns(6), cards):
        col.metric(label, value)
    st.caption("Actual results. Margin = net revenue − rider − packaging − night store cost (refunds excluded). "
               "Repeat rate = customers in this selection with 2+ orders.")
    st.divider()

    left, right = st.columns(2)
    with left:
        band = analytics.unit_economics(o, "hour_band")
        band["color"] = band.cm_per_order.map(lambda v: "Loss" if v < 0 else "Profit")
        chart(px.bar(band, x="hour_band", y="cm_per_order", color="color", title="Margin per order by hour band (₹)",
                     category_orders={"hour_band": BANDS}, color_discrete_map={"Loss": "#b42318", "Profit": "#0f766e"},
                     labels={"hour_band": "", "cm_per_order": "₹ per order"}).update_traces(texttemplate="%{y:.1f}"))
    with right:
        trend = o.groupby(["week", "daypart"]).size().rename("orders").reset_index()
        fig = px.line(trend, x="week", y="orders", color="daypart", facet_row="daypart", markers=True,
                      title="Weekly orders: day and night (separate scales)", color_discrete_map=COLORS)
        fig.update_yaxes(matches=None, title="", rangemode="tozero")
        fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
        chart(fig)
    left, right = st.columns(2)
    with left:
        city = analytics.drilldown(o, "city").sort_values("net_gmv", ascending=False)
        chart(px.bar(city, x="city", y="net_gmv", title="Net GMV by city (₹)", color_discrete_sequence=[NIGHT],
                     labels={"city": "", "net_gmv": "Net GMV"}))
    with right:
        st.markdown("**Night versus day since launch**")
        since = o[o.since_launch]
        if len(since):
            comp = since.groupby("daypart").agg(Orders=("order_id", "size"), AOV=("gmv", "mean"),
                                                Margin=("contribution_margin", "mean"), OnTime=("on_time", "mean"),
                                                Refunds=("refund_amount", "sum"), GMV=("gmv", "sum"))
            comp["OnTime"] *= 100
            comp["Refund rate %"] = 100 * comp.Refunds / comp.GMV
            comp = comp.drop(columns=["Refunds", "GMV"]).rename(
                columns={"AOV": "AOV ₹", "Margin": "Margin / order ₹", "OnTime": "On-time %"})
            st.dataframe(comp.T.map(lambda v: f"{v:,.2f}"), width="stretch")
        else:
            st.info("No orders since launch in this selection.")

    st.divider()
    st.subheader("Drill-down: City → Store → Week")
    c1, c2 = st.columns(2)
    city_pick = c1.selectbox("City", ["All cities"] + sorted(o.city.unique()))
    scope = o if city_pick == "All cities" else o[o.city == city_pick]
    store_pick = c2.selectbox("Store", ["All stores"] + sorted(scope.store_id.unique()),
                              disabled=city_pick == "All cities")
    if city_pick == "All cities":
        level = "city"
    elif store_pick == "All stores":
        level = "store_id"
    else:
        level, scope = "week", scope[scope.store_id == store_pick]
    table(analytics.drilldown(scope, level), net_gmv="₹%.0f", aov="₹%.2f", cm="₹%.0f", cm_per_order="₹%.2f",
          on_time_pct="%.1f")


def stores():
    data = load()
    f = filters()
    o = analytics.apply_filters(data["tables"]["orders"], **f)
    st.title("Store Scorecard")
    need_rows(o)
    card = analytics.store_scorecard(o, data["tables"]["store_nights"], data["tables"]["stores"],
                                     f["cities"], f["weeks"])
    night = card[card.night_enabled].sort_values("night_cm", ascending=False)
    if f["bands"] or (f["groups"] and len(f["groups"]) == 1):
        st.warning("Store cost is charged in full per store-night, while the hour-band / group filter keeps only "
                   "part of the orders. Night margin here is therefore not a like-for-like store P&L.")
    a, b, c = st.columns(3)
    a.metric("Night stores shown", len(night))
    b.metric("Loss-making at night", int((night.night_cm < 0).sum()))
    c.metric("Total night margin", money(night.night_cm.sum() / 1e5, 2) + " lakh")
    if len(night):
        fig = px.bar(night, x="store_id", y="night_cm", color="status", title="Night margin by store (₹), ranked",
                     color_discrete_map={"Loss-making at night": "#b42318", "Profitable at night": "#0f766e"},
                     category_orders={"store_id": night.store_id.tolist()}, hover_data=["city", "night_orders"])
        chart(fig)
    show = card[["store_id", "city", "status", "night_orders", "orders_per_store_night", "breakeven_orders_per_night",
                 "night_store_cost", "night_cm", "night_cm_per_order", "store_total_cm", "on_time_pct",
                 "night_on_time_pct", "night_repeat_pct"]].sort_values("night_cm")
    styled = show.style.apply(lambda row: ["background-color: rgba(180,35,24,.14)" if row.status.startswith("Loss")
                                           else ""] * len(row), axis=1).format(precision=1, na_rep="–")
    st.dataframe(styled, hide_index=True, width="stretch")
    st.caption("Night margin = night net revenue − rider − packaging − ₹2,300 per store-night. "
               "Break-even = night orders per store-night needed to cover the store cost.")


def what_if():
    data = load()
    f = filters()
    o = analytics.apply_filters(data["tables"]["orders"], cities=f["cities"], weeks=f["weeks"], groups=f["groups"])
    night = o[o.is_night & o.since_launch]
    st.title("What-if Analysis")
    st.caption("City, week and group filters apply. The hour-band filter does not: this page is night only.")
    need_rows(night, "No night orders in this selection. Night delivery starts in week 9.")
    sn = data["tables"]["store_nights"]
    if f["cities"]:
        sn = sn[sn.city.isin(f["cities"])]
    if f["weeks"]:
        sn = sn[sn.week.between(*f["weeks"])]
    share = 1.0
    if f["groups"] and len(f["groups"]) == 1:
        share = 0.5
        st.warning("One experiment group selected: half of the night store cost is charged to it.")
    sn = sn.assign(store_cost=sn.store_cost * share)

    c1, c2 = st.columns(2)
    rider = c1.slider("Rider cost change (%)", -30, 30, 0)
    fee = c1.slider("Delivery fee change per night order (₹)", -25, 40, 0)
    cost = c2.slider("Night store cost per store per night (₹)", 1000, 3500, 2300, step=50)
    volume = c2.slider("Night order volume change (%)", -50, 100, 0)
    end_free = st.toggle("End free night delivery (free group pays ₹25 and orders like the control group)")
    factor = analytics.free_group_volume_factor(data["tables"]["orders"], data["tables"]["customers"])
    actual = analytics.scenario(night, sn, store_cost=2300 * share)
    sim = analytics.scenario(night, sn, rider, fee, cost * share, volume, end_free, factor)

    st.divider()
    for title, r, base in [("Actual", actual, None), ("Simulated scenario", sim, actual)]:
        st.markdown(f"**{title}**")
        cols = st.columns(4)
        for col, (label, key, fmt) in zip(cols, [("Night orders", "orders", "{:,.0f}".format),
                                                 ("Store cost", "store_cost", money),
                                                 ("Night profit / loss", "total_cm", money),
                                                 ("Margin per order", "cm_per_order", lambda v: money(v, 2))]):
            delta = None if base is None else f"{r[key] - base[key]:+,.2f}"
            col.metric(label, fmt(r[key]), delta,
                       delta_color="inverse" if key == "store_cost" else ("off" if delta == "+0.00" else "normal"))
    chart(go.Figure(go.Bar(x=["Actual", "Simulated"], y=[actual["total_cm"], sim["total_cm"]],
                           marker_color=["#8a8f98", NIGHT])).update_layout(title="Night profit / loss (₹)"), 280)
    st.caption("Simple model: a fee change does not by itself change demand (use the volume slider for that).")
    st.divider()
    st.subheader("Decision options (all data, same 8 weeks)")
    table(data["scenarios"], orders="%.0f", variable_cm="₹%.0f", store_cost="₹%.0f", total_cm="₹%.0f",
          cm_per_order="₹%.2f")


def habit():
    data = load()
    f = filters()
    st.title("Habit Check")
    st.caption("City, week and group filters apply. Segments compare each customer's behaviour before and after "
               "launch, so the hour-band filter does not apply.")
    tables = dict(data["tables"])
    tables["orders"] = analytics.apply_filters(tables["orders"], cities=f["cities"], groups=f["groups"])
    users = data["users"]
    if f["cities"]:
        users = users[users.city.isin(f["cities"])]
    if f["groups"]:
        users = users[users.experiment_group.isin(f["groups"])]
    need_rows(tables["orders"])
    seg, did, weekly = experiment.habit_analysis(tables, experiment.user_table(tables)
                                                 .loc[lambda u: u.customer_id.isin(users.customer_id)])
    night = tables["orders"][tables["orders"].is_night & tables["orders"].since_launch]
    a, b, c = st.columns(3)
    a.metric("Night repeat rate", f"{analytics.repeat_rate(night):.1f}%" if len(night) else "–")
    night_row = seg[seg.segment == "Ordered at night"]
    b.metric("Day orders per night customer (8 weeks after)",
             f"{night_row.post_day_orders.iloc[0]:.2f}" if len(night_row) else "–")
    c.metric("Day-order change vs non-night", f"{did['difference']:+.3f}",
             help=f"95% CI {did['ci_low']:.3f} to {did['ci_high']:.3f}, p = {did['p_value']:.3f}")
    table(seg, pre_day_orders="%.2f", post_day_orders="%.2f", night_orders="%.2f", day_change="%.3f",
          day_change_pct="%.2f")
    lo, hi = f["weeks"] or (1, 16)
    fig = px.line(weekly[weekly.week.between(lo, hi)], x="week", y="day_orders_per_user", color="segment",
                  markers=True, color_discrete_map=COLORS, title="Daytime orders per customer by week",
                  labels={"day_orders_per_user": "Day orders per customer"})
    fig.add_vline(x=8.5, line_dash="dot", line_color="gray", annotation_text="Launch")
    chart(fig)
    st.info("How to read this: night customers chose to order at night, so this comparison is descriptive, not "
            "proof of cause. The randomised test of habit is 'Day orders per assigned user' on the Experiment page.")


def experiment_page():
    data = load()
    f = filters()
    st.title("Experiment Analysis: free delivery vs control")
    st.caption("Randomised by customer at launch. City and week filters apply; hour-band and group filters do not "
               "(the test compares both groups on night orders). Per-user metrics include users who never ordered.")
    tables, users = dict(data["tables"]), data["users"]
    o = tables["orders"]
    lo, hi = f["weeks"] or (1, 16)
    if f["cities"] or (lo, hi) != (int(o.week.min()), int(o.week.max())):
        o = analytics.apply_filters(o, cities=f["cities"])
        o = o[~o.since_launch | o.week.between(lo, hi)]
        tables["orders"] = o
        if not (o.since_launch & o.is_night).any():
            st.info("Choose a week range that includes week 9 or later.")
            return
        users = experiment.user_table(tables)
        if f["cities"]:
            users = users[users.city.isin(f["cities"])]
        effects = experiment.effects(tables, users)
        weekly = experiment.weekly_effects(tables, users)
        checks = experiment.randomisation_checks(users)
        st.warning("Filtered view: smaller samples, and many comparisons can produce false positives. "
                   "The headline decision uses the unfiltered test.")
    else:
        effects, weekly, checks = data["effects"], data["weekly"], data["randomisation"]
    st.metric("Assigned users", f"{len(users):,}")
    st.subheader("Randomisation checks")
    table(checks, free_delivery="%.2f", control="%.2f", std_mean_diff="%.3f", p_value="%.3f")
    st.caption("Standardised differences under 0.1 are negligible. Signup tenure has a small p-value but a tiny "
               "difference; the covariate-adjusted estimate below confirms it does not change the result.")
    st.subheader("Effects with 95% confidence intervals")
    table(effects, **{c: "%.3f" for c in ["free_delivery", "control", "difference", "ci_low", "ci_high"]},
          lift_pct="%.2f", lift_ci_low="%.2f", lift_ci_high="%.2f", p_value="%.4f")
    st.subheader("Novelty effect")
    fig = go.Figure(go.Scatter(x=weekly.launch_week, y=weekly.lift_pct, mode="lines+markers", line_color=NIGHT,
                               error_y=dict(type="data", symmetric=False,
                                            array=weekly.lift_ci_high - weekly.lift_pct,
                                            arrayminus=weekly.lift_pct - weekly.lift_ci_low)))
    fig.add_hline(y=0, line_dash="dot", line_color="gray")
    fig.update_layout(title="Lift in night orders per user by week since launch (%)", xaxis_title="Week after launch")
    chart(fig)
    if not f["cities"] and (lo, hi) == (int(data["tables"]["orders"].week.min()), 16):
        n = data["novelty"]
        st.markdown(f"Lift in the first four weeks **{n['early_lift_pct']:.1f}%**, last four weeks "
                    f"**{n['late_lift_pct']:.1f}%**. The fall between halves is significant "
                    f"(p = {n['p_value']:.1e}), so the early lift should not be projected forward.")


def forecast_page():
    data = load()
    f = filters()
    st.title("Four-week night demand forecast")
    st.caption("City and experiment group filters apply. Week and hour-band filters do not: the model needs the "
               "full night history.")
    o = analytics.apply_filters(data["tables"]["orders"], cities=f["cities"], groups=f["groups"])
    try:
        history, daily, weekly, scores = forecast.forecast(o)
    except ValueError as error:
        st.info(str(error))
        return
    fig = go.Figure()
    fig.add_scatter(x=daily.date, y=daily.high_95, line_width=0, showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=daily.date, y=daily.low_95, fill="tonexty", line_width=0, fillcolor="rgba(59,63,140,.18)",
                    name="95% interval")
    fig.add_scatter(x=history.index, y=history.values, name="Actual", line_color="#8a8f98")
    fig.add_scatter(x=daily.date, y=daily.forecast, name="Forecast", line_color=NIGHT)
    fig.update_layout(title="Daily night orders", yaxis_rangemode="tozero")
    chart(fig, 380)
    table(weekly.assign(start=weekly.start.dt.date), forecast="%.0f", low_95="%.0f", high_95="%.0f")
    st.markdown("**Backtest on the last 14 days**")
    table(scores, mae="%.1f", mape_pct="%.1f")
    st.markdown("""**Assumptions and limitations**
- Weekly pattern and current level continue; no holidays, weather, price or store changes.
- Only 8 weeks of night history, so yearly seasonality cannot be learned and intervals are likely too narrow.
- The history includes free delivery for half of users. Ending it would lower demand.""")


@st.cache_resource(show_spinner="Preparing the assistant...")
def assistant():
    return Assistant(load()["tables"])


def ask():
    st.title("Ask the Data")
    bot = assistant()
    st.caption(f"Numbers come from DuckDB queries. Retrieval: {bot.docs.backend}. "
               "Sidebar filters do not apply here: each answer shows its own SQL.")
    official = {f"Q{i}. {db.question_text(path)}": db.question_text(path)
                for i, path in enumerate(db.question_files(), 1)}

    def use_official():
        if st.session_state["official"]:
            st.session_state["question"] = official[st.session_state["official"]]

    st.selectbox("The 12 business questions", list(official), index=None, key="official",
                 placeholder="Pick a question", on_change=use_official)
    for i, q in enumerate(SUGGESTED):
        if st.button(q, key=f"s{i}"):
            st.session_state["question"] = q
    question = st.text_input("Your question", key="question", max_chars=300)
    if not question:
        return
    r = bot.ask(question)
    st.markdown(r["answer"].replace("$", "\\$"))
    st.caption(f"Source: {r['source']}. Local LLM used: {'yes' if r['llm_used'] else 'no'}.")
    if r["sql"]:
        st.code(r["sql"], language="sql")
    if r["data"] is not None:
        st.dataframe(r["data"], hide_index=True, width="stretch")
    with st.expander("Retrieved definitions"):
        for chunk in r["context"]:
            st.markdown(chunk)


def cfo():
    data = load()
    m = memo.build(data)
    st.title("CFO Report")
    st.caption("Fixed company-wide decision; sidebar filters do not change it.")
    pdf = config.REPORT_DIR / "CFO_memo.pdf"
    if pdf.exists():
        st.download_button("Download one-page memo (PDF)", pdf.read_bytes(), "Zippto_CFO_memo.pdf")
    full = config.REPORT_DIR / "Zippto_Night_Owl_Report.pdf"
    if full.exists():
        st.download_button("Download full report (PDF)", full.read_bytes(), "Zippto_Night_Owl_Report.pdf")
    st.subheader("Recommendation")
    st.markdown(m["decision"])
    st.subheader("Evidence")
    for i, (head, body) in enumerate(m["evidence"], 1):
        st.markdown(f"**{i}. {head}** {body}")
    st.subheader("Financial implications")
    st.table({m["financial"][0][0]: [r[0] for r in m["financial"][1:]],
              m["financial"][0][1]: [r[1] for r in m["financial"][1:]]})
    st.subheader("Risks and limitations")
    st.markdown("\n".join(f"- {x}" for x in m["risks"]))
    st.subheader("Actions")
    st.markdown("\n".join(f"{i}. {x}" for i, x in enumerate(m["actions"], 1)))