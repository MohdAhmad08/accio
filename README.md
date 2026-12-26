# Zippto Night Owl — Data Analyst Submission

This repository is a reproducible analysis of the supplied Zippto Night Owl v1.1 case dataset.

## Submission contents

- `docs/Zippto_Night_Owl_Analysis_Report.pdf` — full report covering M1–M7 and bonus analysis.
- `docs/CFO_Decision_Memo.pdf` — one-page CFO decision memo.
- `streamlit_app.py` — interactive dashboard with city, hour-band, week and experiment-group filters, KPIs and order drill-down.
- `src/prepare_data.py` — rebuilds the cleaned analytical CSVs from `data/source_dataset.zip`.
- `src/load_to_duckdb.py` — loads the raw and cleaned tables into DuckDB.
- `sql/12_business_questions.sql` — SQL for all 12 questions.
- `sql/unit_economics_by_city_hour.sql` — contribution margin by city and hour band.
- `data/answer_table.csv` — each business question, answer and query.
- `data/city_hour_band_unit_economics.csv` — unit economics detail.
- `data/experiment_inference.csv`, `data/experiment_weekly_lift.csv` — experiment estimates and weekly novelty/decay check.
- `data/night_store_calendar.csv` — all 16 night-enabled stores × 56 launch nights, including zero-order store-nights.
- `data/source_dataset.zip` — original supplied dataset for reproducibility.

## Key results

| KPI | Result |
|---|---:|
| Clean delivered orders, all 16 weeks | 316,981 |
| Delivered orders since launch | 173,726 |
| Night order share | 16.89% |
| Night AOV / Day AOV | ₹475.08 / ₹575.30 |
| Night on-time / Day on-time | 80.31% / 66.58% |
| Night CM/order / Day CM/order | −₹21.52 / ₹97.17 |
| Night repeat rate | 85.72% |
| Free-delivery experiment frequency lift | 14.85% |

## Reproduce the cleaned data

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python src/prepare_data.py
python src/load_to_duckdb.py
```

The cleaning script deliberately uses `pd.to_datetime(..., format="mixed")` because `orders.csv` mixes space-separated app timestamps and ISO UTC timestamps ending in `Z`. UTC rows are shifted by +05:30 to IST before the night window is classified.

## Run the dashboard locally

```bash
streamlit run streamlit_app.py
```

Dashboard filters: city, hour band, dataset week and experiment group. The Overview tab contains orders, GMV, AOV, margin/order, repeat rate, on-time percentage and order drill-down. Unit economics includes city × hour-band margin. Experiment includes treatment/control outcomes and weekly lift. The Ask the data tab is a deterministic, rule-based demo, not an external LLM integration.

## Publish the public repository and dashboard

1. Create a **new public GitHub repository after the case brief unlocks**.
2. Upload/push the contents of this folder to the repository root. Do not upload the parent ZIP as the only repository content.
3. On Streamlit Community Cloud, choose **New app**, select the public repository, branch `main`, and file path `streamlit_app.py`.
4. Deploy and copy the public Streamlit URL into your submission form.
5. The public report URL is the PDF path in the GitHub repository, for example `https://github.com/<your-user>/<your-repo>/blob/main/docs/Zippto_Night_Owl_Analysis_Report.pdf`.

A public GitHub repository and live dashboard are not created automatically by this package. They require your GitHub account, the brief-unlock timing requirement and deployment authorization.

## Metric definitions and assumptions

- Delivered-order metrics exclude test orders, duplicate order IDs, cancelled rows and refund rows. Refunds are linked to the original delivered order using the `-R` suffix.
- Night means local IST hour 00, 01, 02 or 03. Day is every other hour.
- Launch means `dt >= 2026-09-28 00:00:00` IST.
- Net revenue follows the supplied cost sheet exactly: 22% × (GMV − discount) + delivery fee.
- Variable contribution subtracts rider cost by IST hour and ₹7 packaging per delivered order.
- Fully loaded night CM additionally subtracts ₹2,300 for each night-enabled store-night (16 stores × 56 nights = ₹2,060,800), including zero-order store-nights.
- Experiment margin is reported as variable margin per assigned user, excluding shared night-store fixed overhead because that fixed cost is not randomized at the customer level. Overall night CM includes fixed store cost.
- Experiment CIs are bootstrap 95% intervals on customer-level outcomes. Conversion significance uses a two-proportion z-test; frequency, AOV and margin use customer-level comparisons. Interpret the eight-week novelty trend as descriptive, not proof of a causal novelty mechanism.

## AI judgment

AI assisted with code scaffolding, SQL drafting, report structure and interpretation. Outputs were checked against row counts, source-system timestamp counts, status counts, refund linkage, store-night cost totals and customer-level experiment calculations. An initial timestamp parse using automatic inference silently dropped many app timestamps as `NaT`; this was detected by reconciling parsed timestamps to source-system counts and corrected using mixed-format parsing. The report uses the corrected results.
