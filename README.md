# Zippto Night Owl: are late-night orders making or losing money?

**Answer: losing.** Since launch a night order has a contribution margin of **Rs -21.52**, against **Rs 97.17** by day.
Free night delivery lifted night orders 14.85% on average, but the lift faded to zero by week 8 and it lowered margin.

- Report (all 12 answers, data quality, unit economics, experiment): [reports/Zippto_Night_Owl_Report.pdf](reports/Zippto_Night_Owl_Report.pdf)
- One-page CFO memo: [reports/CFO_memo.pdf](reports/CFO_memo.pdf)
- SQL for the 12 questions: [sql/](sql/), with results in [outputs/answers.md](outputs/answers.md)

## How it works

    dataset ZIP -> pandas cleaning -> DuckDB tables -> SQL answers
                                                    -> experiment, habit, forecast (SciPy, Statsmodels)
                                                    -> Streamlit + Plotly dashboard, PDF report, Ask the Data

## Run it (Python 3.12 or 3.13)

    pip install -r requirements-dev.txt
    python scripts/run_pipeline.py
    python scripts/build_report.py
    python -m pytest -q
    streamlit run app.py

## Layout

| Path | What it holds |
|---|---|
| `zippto/` | cleaning, database, analytics, experiment, forecast, assistant, report |
| `sql/` | one query per business question |
| `views/`, `app.py` | dashboard pages |
| `scripts/` | pipeline and report builders |
| `tests/` | automated checks, including an independent recalculation of the 12 answers |
| `data/raw/` | the challenge dataset |
| `docs/` | definitions, AI judgment, walkthrough, deployment |

## Ask the Data

Works without any model (vetted queries, TF-IDF retrieval). Optional locally: `requirements-ai.txt` for MiniLM + FAISS, and Ollama for free-form questions.

## Limitations

8 weeks of night data; refunds are excluded from the headline margin (shown as a sensitivity); scenarios are simulations; no multiple-testing correction on secondary experiment metrics.
