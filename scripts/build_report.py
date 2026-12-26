"""Create reports/CFO_memo.pdf and reports/Zippto_Night_Owl_Report.pdf."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zippto import config, pipeline, report  # noqa: E402


def main():
    config.REPORT_DIR.mkdir(exist_ok=True)
    r = pipeline.run()
    path, pages = report.build_memo(r)
    if pages != 1:
        raise SystemExit(f"CFO memo is {pages} pages; it must be 1")
    print(f"Saved {path} (1 page)")
    print(f"Saved {report.build_report(r)}")


if __name__ == "__main__":
    main()
