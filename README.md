# Zippto Night Owl dataset (v1.1)

India AI Open, Round 2, Data Analyst (Build).

- `orders.csv`: about 340,000 raw order rows over 16 weeks (from 3 August 2026), with promo codes, delivery fees, promised and delivered minutes, refunds (negative rows, status REFUNDED) and real-world mess: duplicates, city spellings, UTC and IST timestamps mixed (`source_system`), test orders.
- `customers.csv`, `stores.csv`, `riders.csv`: dimensions.
- `experiment_assignment.csv`: each customer's group (`free_delivery` or `control`) for the night free-delivery experiment.
- `cost_sheet.json`, `cost_rider_by_hour.csv`: margin, packaging, night store and rider costs.
- `questions.md`: the 12 business questions and the definitions to use.

v1.1 adds `questions.md` and this README. The data files are unchanged from v1.

## Public submission checklist

- Repository: publish this workspace as a public GitHub repository.
- Report: publish `docs/report_draft.md` as a public PDF or Google Doc and place the public URL in this README.
- SQL/notebook: this repository provides pandas scripts in `src/`.
- Dashboard: serve `dashboard/index.html` locally with `python -m http.server 8000`, or publish the `dashboard/` folder with GitHub Pages.
- Live dashboard URL: add the public URL here when published.
- Public report HTML: [`docs/report.html`](docs/report.html)
