# Zippto Night Owl dataset (v1.1)

India AI Open, Round 2, Data Analyst (Build).

- `orders.csv`: about 340,000 raw order rows over 16 weeks (from 3 August 2026), with promo codes, delivery fees, promised and delivered minutes, refunds (negative rows, status REFUNDED) and real-world mess: duplicates, city spellings, UTC and IST timestamps mixed (`source_system`), test orders.
- `customers.csv`, `stores.csv`, `riders.csv`: dimensions.
- `experiment_assignment.csv`: each customer's group (`free_delivery` or `control`) for the night free-delivery experiment.
- `cost_sheet.json`, `cost_rider_by_hour.csv`: margin, packaging, night store and rider costs.
- [`docs/questions.md`](docs/questions.md): the 12 business questions and definitions.

The source data files are unchanged from v1.

## Public submission checklist

- Repository: publish this workspace as a public GitHub repository.
- Report: publish `docs/report_draft.md` as a public PDF or Google Doc and place the public URL in this README.
- SQL/notebook: this repository provides pandas scripts in `src/`.
- Dashboard: deploy `streamlit_app.py` from the `master` branch using Streamlit Community Cloud. Dependencies are listed in `requirements.txt`.
- We run the Dashbaord via Streamlit (`https://zippo-night-owl-analysis-r2.streamlit.app/`.
- Live dashboard URL: add the public Streamlit app URL here when published.
- Public report HTML: [`docs/report.html`](docs/report.html)
- Detailed answer table and reproducible output links: [`docs/report_draft.md`](docs/report_draft.md)
- Experiment statistics and zero-inclusive weekly novelty: `outputs/experiment_effects_with_uncertainty.csv`, `outputs/experiment_novelty_by_week.csv`, and `outputs/experiment_novelty_summary.csv`
- Experiment assignment balance diagnostics: `outputs/experiment_randomization_balance.csv`
- City × IST-hour contribution margin and dashboard source data: `outputs/q6_cm_by_city_hour.csv` and `outputs/dashboard_orders.csv`
- Data-quality counts: `outputs/data_quality_counts.csv` and `outputs/data_quality_city_spellings.csv`
