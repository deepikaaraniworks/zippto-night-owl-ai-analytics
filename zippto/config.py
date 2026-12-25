"""Paths and business constants used by every module."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_ZIP = ROOT / "data" / "raw" / "zippto_night_owl_v1.1.zip"
SQL_DIR = ROOT / "sql"
DOCS_DIR = ROOT / "docs"
OUTPUT_DIR = ROOT / "outputs"
REPORT_DIR = ROOT / "reports"

DATA_START = "2026-08-03"   # Monday of week 1
LAUNCH = "2026-09-28"       # night delivery and experiment start (week 9)
NIGHT_END_HOUR = 4          # night = 00:00 <= IST time < 04:00

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

# (name, first hour, last hour exclusive). Night is exactly the official window.
HOUR_BANDS = [
    ("00-04 Night", 0, 4), ("04-10 Morning", 4, 10), ("10-14 Midday", 10, 14),
    ("14-18 Afternoon", 14, 18), ("18-22 Evening", 18, 22), ("22-24 Late", 22, 24),
]
