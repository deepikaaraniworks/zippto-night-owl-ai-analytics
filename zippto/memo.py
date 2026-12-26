"""Text of the one-page CFO memo, built from computed results (used by the PDF and the dashboard)."""


def _row(frame, key, value):
    return frame[frame[key] == value].iloc[0]


def build(r):
    ans = {a["id"]: a["result"] for a in r["answers"]}
    cm = ans["Q06"].set_index("daypart")
    city = ans["Q07"].set_index("city")
    exp = r["effects"].set_index("metric")
    lift = exp.loc["Night orders per assigned user"]
    margin = exp.loc["Night margin per assigned user before store cost (Rs)"]
    total = exp.loc["All margin per assigned user before store cost (Rs)"]
    day = exp.loc["Day orders per assigned user"]
    nov = r["novelty"]
    sc = r["scenarios"].total_cm.tolist()
    night = r["scorecard"][r["scorecard"].night_enabled]
    losing = int((night.night_cm < 0).sum())
    weeks = len(r["weekly"])
    last = r["weekly"].iloc[-1]
    night_total = cm.loc["Night", "cm_per_order"] * cm.loc["Night", "orders"]

    decision = ("Do not expand nights in their current form. (1) End free night delivery now. (2) Stop night "
                "service in Gurugram and Hyderabad. (3) Keep Bengaluru and Mumbai on a 4-week trial with the "
                "Rs 25 fee, and close them too if they are not margin-positive.")
    evidence = [
        ("Night orders lose money today.",
         f"Contribution margin is Rs {cm.loc['Night', 'cm_per_order']:.2f} per night order against "
         f"Rs {cm.loc['Day', 'cm_per_order']:.2f} by day, about Rs {abs(night_total) / 1e5:.2f} lakh lost in "
         f"{weeks} weeks. Before the Rs 2,300 store-night charge a night order makes money; store cost is what "
         f"turns it negative, and {losing} of {len(night)} night stores are below zero."),
        ("Free delivery buys orders at a loss, and the lift has faded.",
         f"Night orders per user rose {lift.lift_pct:.1f}% (95% CI {lift.lift_ci_low:.1f} to "
         f"{lift.lift_ci_high:.1f}%), yet night margin per assigned user fell Rs {abs(margin.difference):.2f}. "
         f"The lift was {r['weekly'].iloc[0].lift_pct:.0f}% in week 1 and {abs(last.lift_pct):.0f}% "
         f"in week {weeks} (first four weeks {nov['early_lift_pct']:.0f}%, last four {nov['late_lift_pct']:.0f}%)."),
        ("The evidence does not show a new daytime habit.",
         f"Day orders per user did not change significantly with free delivery ({day.lift_pct:+.1f}%, "
         f"p = {day.p_value:.2f}), and total margin per user fell Rs {abs(total.difference):.2f} "
         f"(p = {total.p_value:.3f}). Night customers do repeat at night "
         f"({ans['Q08'].night_repeat_pct[0]:.1f}%), but that has not paid for the cost."),
    ]
    financial = [
        ["Option (same 8 weeks)", "Night contribution"],
        ["Actual", f"Rs {sc[0] / 1e5:+.2f} lakh"],
        ["End free delivery, keep 4 cities (simulated)", f"Rs {sc[1] / 1e5:+.2f} lakh"],
        ["End free delivery, Bengaluru + Mumbai only (simulated)", f"Rs {sc[2] / 1e5:+.2f} lakh"],
        ["Close nights (simulated)", "Rs 0.00 lakh"],
    ]
    risks = [
        f"Recommended option is only slightly positive (Rs {sc[2] / 1e5:.2f} lakh in 8 weeks); a small drop in "
        "volume or rise in rider cost removes it. Bengaluru carries it; Mumbai alone is about break-even.",
        "Simulations assume everyone behaves like the control group and that store cost stops when night service "
        "stops. Contract exit costs are not in the data.",
        f"8 weeks of data only. Refunds are not in the headline margin; night refunds are higher "
        f"({ans['Q09'].refund_rate_pct[0]:.2f}% vs {ans['Q09'].refund_rate_pct[1]:.2f}%).",
        f"Closing Gurugram (Rs {city.loc['Gurugram', 'cm_per_night_order']:.0f} per night order) and Hyderabad "
        f"(Rs {city.loc['Hyderabad', 'cm_per_night_order']:.0f}) may lose some customers; the data cannot say how many.",
    ]
    actions = ["This week: charge Rs 25 at night for everyone.",
               "Next 2 weeks: wind down Gurugram and Hyderabad nights; watch day orders of their night customers.",
               "4-week gate for Bengaluru and Mumbai: margin per night order above zero after store cost, and "
               "test a higher night fee or minimum basket."]
    return {"title": "CFO decision memo: Zippto night delivery", "decision": decision, "evidence": evidence,
            "financial": financial, "risks": risks, "actions": actions}
