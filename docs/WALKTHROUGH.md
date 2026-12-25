# Walkthrough preparation (20 minutes)

## Suggested timing
| Minutes | Topic |
|---|---|
| 0-2 | Question and answer: nights lose money; stop free delivery, stop Gurugram and Hyderabad nights, trial the rest |
| 2-6 | Cleaning |
| 6-10 | Margin build-up |
| 10-15 | Experiment and uncertainty |
| 15-18 | Dashboard and Ask the Data demo |
| 18-20 | Limitations and next steps |

## Workflow

```mermaid
flowchart LR
  Z[Dataset ZIP] --> C[cleaning.py]
  C --> D[(DuckDB)]
  D --> Q[12 SQL queries]
  C --> E[experiment.py]
  C --> F[forecast.py]
  Q --> P[PDF report and CFO memo]
  E --> P
  D --> S[Streamlit dashboard]
  E --> S
  F --> S
  D --> A[Ask the Data]
  K[Definitions] --> A
  L[Ollama, optional] -.-> A
```

## Module by module

| Module | What and why | Tool and how it works | What it tells us | Say this |
|---|---|---|---|---|
| Cleaning | Raw data has duplicates, mixed time zones, test rows | pandas: convert time, map cities, de-duplicate, drop tests, attach refunds | 340,249 rows become 316,981 delivered orders | "Time zone first, so duplicate copies match." |
| SQL | Answers must be traceable | DuckDB runs one file per question | The 12 answers | "Every number has a query." |
| Unit economics | Is a night order profitable? | Per-order columns, store cost shared over that store-night's orders | Rs -21.52 night, Rs 97.17 day | "Store cost turns nights negative." |
| Experiment | Did free delivery work? | SciPy and Statsmodels on one row per user | Lift 14.85%, fading to 0 | "More orders, less money, no lasting effect." |
| Habit | Growth's claim | Before and after comparison | No extra daytime orders | "Night users repeat at night, not more by day." |
| Forecast | Demand for 4 weeks | Holt-Winters with weekday pattern | About 3,500 orders a week | "Flat, with wide uncertainty." |
| Dashboard | Let others explore | Streamlit re-runs the page when a filter changes | Actual results and clearly labelled simulations | Show City -> Store -> Week. |
| Ask the Data | Plain-language access | Match the question, run SQL, retrieve definitions; optional LLM wording | Answer plus SQL | "The model never supplies a number." |
| Report | Decision for the CFO | ReportLab from the same results | One-page memo | "Numbers cannot drift." |

## Cleaning decisions to know
- **UTC and IST:** values ending in `Z` are UTC, add 5:30. Without this 17,710 raw rows land in the wrong night/day bucket.
- **Cities:** 13 spellings mapped to 4, checked against each store's city.
- **Duplicates:** 3,702 extra `order_id` rows; copies agree once time and city are fixed.
- **Test orders:** 917 raw rows (900 after de-duplication), customer `C_TEST_QA`, GMV Rs 1.
- **Refunds:** negative rows stamped 6 hours after the order; counted with the parent order.

## Margin, step by step (average night order)
Net revenue Rs 113.71 = 22% x (GMV - discount) + delivery fee
minus rider Rs 58.00, minus packaging Rs 7.00, gives Rs 48.71
minus night store cost Rs 70.23 (Rs 2,300 x 896 store-nights / 29,343 orders)
= **Rs -21.52**

Break-even at today's mix: about 2,300 / 48.71 = 47 orders per store per night. The average is about 33.

## Experiment method
- Unit: customer. 21,098 free, 20,902 control. Sample-ratio test p = 0.34.
- Balance: city and pre-launch orders match. Signup tenure differs slightly (p = 0.009, standardised difference 0.03); adjusting for it leaves the lift unchanged.
- Primary metric: night orders per assigned user. Difference 0.097, 95% CI 0.067 to 0.126.
- Conversion did not move significantly; frequency did. AOV did not move.
- Novelty: weekly lift 37% -> 0%; early-vs-late difference significant.

## Uncertainty in plain words
A 95% confidence interval is produced by a method that captures the true value in 95 of 100 repeated experiments. A p-value is the chance of a gap at least this large if there were truly no difference. A small p-value does not say the gap is large or will last.

## Likely questions
**Could the experiment result be wrong?** The average lift is solid, but it is not stable: it fell to zero. Other risks: free and control users share stores and riders, many secondary metrics were tested, and only 8 weeks were observed.

**Why not just end free delivery?** Simulated, nights still lose about Rs 3.6 lakh in 8 weeks, because store cost remains.

**Why close Gurugram and Hyderabad?** About 21 orders per store-night even at control-group demand, against roughly 37 needed with the fee charged.

**Why is Hyderabad "worst" when Gurugram lost slightly more rupees?** Question 7 asks per order: Hyderabad -52.14, Gurugram -50.65.

**Refunds are not in your margin. Why?** The cost sheet defines net revenue without them. Including them gives Rs -34.44 per night order, so the conclusion is the same.

**Is night on-time better?** Yes, 80.3% against 66.6%. Service is not the problem; cost is.

**How does Ask the Data avoid invented numbers?** Numbers come from SQL; model text with a number not found in the evidence is discarded. The check cannot catch a real number used wrongly, so the table and SQL are shown.

**What did AI do?** See docs/AI_JUDGMENT.md. Be ready to say it in your own words.

## Limitations
8 weeks only; no holiday or weather data; closure effects on demand unknown; scenarios assume control-group behaviour; MiniLM and Ollama must be tested on your machine.
