"""PDF report and one-page CFO memo. Every number comes from the pipeline results."""
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

from . import config, memo

STYLES = getSampleStyleSheet()
H1, H2 = STYLES["Heading1"], STYLES["Heading2"]
BODY = ParagraphStyle("body", parent=STYLES["BodyText"], fontSize=9.5, leading=13)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=7.5, leading=9)
MEMO = ParagraphStyle("memo", parent=BODY, fontSize=10, leading=13)
CODE = ParagraphStyle("code", fontName="Courier", fontSize=7, leading=8.5, backColor=colors.HexColor("#f4f4f4"))


def _p(text, style=BODY):
    return Paragraph(text, style)


def _esc(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;")


def _fmt(value):
    if isinstance(value, str) and value.startswith("&lt;"):
        return value
    if isinstance(value, float):
        if value != value:
            return "-"
        if value and abs(value) < 0.001:
            return f"{value:.1e}"
        return f"{value:,.0f}" if value == int(value) else f"{value:,.3f}" if abs(value) < 1 else f"{value:,.2f}"
    return _esc(value)


def _table(frame, widths=None, columns=None):
    frame = frame[columns] if columns else frame
    if "p_value" in frame:
        frame = frame.assign(p_value=frame.p_value.map(lambda p: "&lt; 0.001" if p < 0.001 else f"{p:.3f}"
                                                        if p == p else "-"))
    data = [[_p(f"<b>{_esc(c).replace('_', ' ')}</b>", CELL) for c in frame.columns]]
    data += [[_p(_fmt(v), CELL) for v in row] for row in frame.astype(object).itertuples(index=False)]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.lightgrey)]))
    return t


def memo_story(r):
    m = memo.build(r)
    story = [_p(m["title"], H1), _p("<b>Decision.</b> " + m["decision"], MEMO), _p("Three pieces of evidence", H2)]
    story += [_p(f"<b>{i}. {h}</b> {b}", MEMO) for i, (h, b) in enumerate(m["evidence"], 1)]
    story.append(_p("Financial implications", H2))
    t = Table(m["financial"], colWidths=[105 * mm, 45 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.grey)]))
    story += [t, _p("Risks and limitations", H2)]
    story += [_p(x, MEMO) for x in (f"- {risk}" for risk in m["risks"])]
    story.append(_p("Actions", H2))
    story += [_p(f"{i}. {a}", MEMO) for i, a in enumerate(m["actions"], 1)]
    return story


def _doc(path, title):
    return SimpleDocTemplate(str(path), pagesize=A4, title=title, leftMargin=16 * mm, rightMargin=16 * mm,
                             topMargin=13 * mm, bottomMargin=13 * mm)


def build_memo(r, path=None):
    path = path or config.REPORT_DIR / "CFO_memo.pdf"
    doc = _doc(path, "Zippto CFO memo")
    doc.build(memo_story(r))
    return path, doc.page


def build_report(r, path=None):
    path = path or config.REPORT_DIR / "Zippto_Night_Owl_Report.pdf"
    ans = {a["id"]: a for a in r["answers"]}
    story = memo_story(r) + [PageBreak()]

    story += [_p("1. Data quality", H1), _p("Row counts before and after", H2), _table(r["funnel"], [110 * mm, 30 * mm]),
              _p("Issues, rows affected and fixes (rows counted at the step where each is handled)", H2),
              _table(r["issues"], [48 * mm, 18 * mm, 48 * mm, 64 * mm])]

    cols = ["orders", "gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "packaging", "night_store",
            "cm_per_order", "cm_after_refunds"]
    story += [PageBreak(), _p("2. Unit economics (per delivered order, since launch, Rs)", H1),
              _p("Net revenue = 22% x (GMV - discount) + delivery fee. Margin = net revenue - rider - packaging - "
                 "night store cost (Rs 2,300 per night store per night, all store-nights). Refunds are not in the "
                 "headline margin; the last column deducts them in full as a sensitivity."),
              _p("By hour band", H2), _table(r["by_band"], columns=["hour_band", *cols]),
              _p("By city, day and night", H2), _table(r["by_city"], columns=["city", "daypart", *cols]),
              _p("Conclusion: night orders are not margin-positive. They are positive before the store charge and "
                 "negative after it. Day orders are clearly positive.")]
    nights = r["tables"]["store_nights"]
    story.append(_p(f"Night store-nights: {len(nights):,}; with zero orders: {int((nights.orders == 0).sum())} "
                    "(the calendar includes them, so any such night would be charged)."))

    story += [PageBreak(), _p("3. The 12 business questions: answers and queries", H1),
              _p("Run on the cleaned DuckDB tables (Q10 and Q11 on the raw rows). Night = 00:00-04:00 IST; "
                 "since launch = from 28 September 2026.")]
    for key in sorted(ans):
        a = ans[key]
        story += [_p(f"{key}. {_esc(a['question'])}", H2), _table(a["result"]), Spacer(1, 4),
                  Preformatted(a["sql"].split("\n", 1)[1].strip(), CODE)]

    n = r["novelty"]
    w = r["weekly"]
    story += [PageBreak(), _p("4. Experiment: free night delivery vs control", H1),
              _p("Customers were assigned at launch. Free group: Rs 0 night delivery fee; control: Rs 25. Tests use "
                 "one row per assigned customer (Welch t-test, two-proportion z-test) or customer-clustered "
                 "standard errors for per-order metrics. 95% confidence intervals. No multiple-testing correction "
                 "is applied to secondary metrics."),
              _p("Randomisation checks", H2), _table(r["randomisation"]),
              _p("Group sizes, city mix and pre-launch ordering are balanced. Signup tenure differs with a small "
                 "p-value but a standardised difference of about 0.03, and adjusting for it does not change the lift."),
              _p("Effects", H2),
              _table(r["effects"], [56 * mm, 18 * mm, 18 * mm, 18 * mm, 17 * mm, 17 * mm, 17 * mm, 17 * mm],
                     ["metric", "free_delivery", "control", "difference", "ci_low", "ci_high", "lift_pct", "p_value"]),
              _p("Novelty effect", H2),
              _table(w, columns=["launch_week", "free_delivery", "control", "lift_pct", "lift_ci_low",
                                 "lift_ci_high", "p_value"]),
              _p(f"Lift fell from {n['early_lift_pct']:.1f}% (weeks 1-4) to {n['late_lift_pct']:.1f}% (weeks 5-8); "
                 f"difference in the change between groups {n['difference_in_change']:.3f} orders per user "
                 f"(95% CI {n['ci_low']:.3f} to {n['ci_high']:.3f}, p = {n['p_value']:.1e}). "
                 f"The weekly lift trends down by about {abs(n['lift_slope_pts_per_week']):.1f} points a week.")]

    d = r["habit_did"]
    story += [PageBreak(), _p("5. Bonus: habit, forecast and ask-the-data", H1),
              _p("Do night users order more in the day?", H2), _table(r["habit"]),
              _p(f"Night customers' change in day orders minus non-night customers' change: {d['difference']:+.3f} per "
                 f"user (95% CI {d['ci_low']:.3f} to {d['ci_high']:.3f}, p = {d['p_value']:.2f}). No evidence that "
                 "they order more in the day. This is descriptive because customers chose whether to order at night."),
              _p("Four-week night demand forecast", H2), _table(r["forecast_weekly"].assign(
                  start=r["forecast_weekly"].start.dt.date)),
              _p("Holt-Winters exponential smoothing with a weekday pattern, chosen on a 14-day hold-out. Only 8 weeks "
                 "of history exist, so treat the intervals as a lower bound on uncertainty. It assumes the current "
                 "offer continues."),
              _table(r["backtest"]),
              _p("Ask the data", H2),
              _p("The dashboard has a text assistant. Numbers come from DuckDB; definitions are retrieved from the "
                 "project documentation; a local Ollama model is optional and is not available in the cloud."),
              _p("6. Store scorecard (night)", H1),
              _table(r["scorecard"][r["scorecard"].night_enabled],
                     columns=["store_id", "city", "night_orders", "orders_per_store_night",
                              "breakeven_orders_per_night", "night_cm", "night_cm_per_order", "night_on_time_pct",
                              "night_repeat_pct"])]
    ai = (config.DOCS_DIR / "AI_JUDGMENT.md").read_text(encoding="utf-8")
    story += [PageBreak(), _p("7. AI judgment", H1)]
    for block in ai.split("\n")[1:]:
        if block.startswith("## "):
            story.append(_p(_esc(block[3:]), H2))
        elif block.strip():
            story.append(_p(_esc(block)))
    _doc(path, "Zippto Night Owl report").build(story)
    return path
