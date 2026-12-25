"""Clean, validate, answer the 12 questions and export every result to outputs/."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zippto import config, pipeline  # noqa: E402


def markdown_table(frame):
    head = "| " + " | ".join(map(str, frame.columns)) + " |\n|" + "---|" * len(frame.columns) + "\n"
    return head + "".join("| " + " | ".join(map(str, row)) + " |\n" for row in frame.itertuples(index=False))


def main():
    r = pipeline.run()
    out = config.OUTPUT_DIR
    out.mkdir(exist_ok=True)
    print("\nROW COUNTS (before -> after)\n" + r["funnel"].to_string(index=False))
    print("\nDATA QUALITY LOG\n" + r["issues"][["issue", "rows_affected"]].to_string(index=False))
    answers = ["# Answer table: the 12 business questions\n"]
    for a in r["answers"]:
        print(f"\n{a['id']}: {a['question']}\n{a['result'].to_string(index=False)}")
        a["result"].to_csv(out / f"{a['id']}.csv", index=False)
        answers.append(f"## {a['id']}. {a['question']}\n\n{markdown_table(a['result'])}\n```sql\n{a['sql']}```\n")
    (out / "answers.md").write_text("\n".join(answers), encoding="utf-8")
    names = {"funnel": "row_counts", "issues": "data_quality_log", "randomisation": "experiment_randomisation",
             "effects": "experiment_effects", "weekly": "experiment_weekly", "habit": "habit_segments",
             "forecast_daily": "forecast_daily", "forecast_weekly": "forecast_weekly", "backtest": "forecast_backtest",
             "by_band": "unit_economics_hour_band", "by_city": "unit_economics_city",
             "scorecard": "store_scorecard", "scenarios": "decision_scenarios"}
    for key, name in names.items():
        r[key].to_csv(out / f"{name}.csv", index=False)
    print(f"\nSaved results to {out}")


if __name__ == "__main__":
    main()
