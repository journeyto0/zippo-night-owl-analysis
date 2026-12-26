# Zippto Night Owl — Round 2 Results

All answers below are calculated by the pandas scripts and saved CSVs. Monetary values are INR. The complete query/code snippets are recorded in [`queries_manifest.json`](../outputs/queries_manifest.json).

| Q | Answer | Primary output | Pandas logic used |
|---|---|---|---|
| Q1 | **316,981** delivered orders after cleaning across all weeks. | [`q1_delivered_orders.csv`](../outputs/q1_delivered_orders.csv) | `q1_count = len(delivered)` |
| Q2 | **Ranked net GMV since launch:** 1. Bengaluru — **32,268,435.27**; 2. Mumbai — **29,292,680.89**; 3. Gurugram — **17,101,998.29**; 4. Hyderabad — **16,890,448.13**. | [`q2_net_gmv_by_city.csv`](../outputs/q2_net_gmv_by_city.csv) | `city_net_gmv = city_gmv.add(city_refunds, fill_value=0).rename("net_gmv")` |
| Q3 | **24.68%** of delivered orders since launch were night orders (43,062 / 174,470). | [`q3_night_order_share.csv`](../outputs/q3_night_order_share.csv) | `night_order_share_pct = launch_night_count / launch_order_count * 100` |
| Q4 | **Night AOV: 554.33**; **day AOV: 559.89**. | [`q4_aov_night_day.csv`](../outputs/q4_aov_night_day.csv) | `aov_gmv=("gmv", "mean")` within `groupby("period").agg(...)` |
| Q5 | **Night on-time: 68.82%**; **day on-time: 68.91%**. | [`q5_on_time_night_day.csv`](../outputs/q5_on_time_night_day.csv) | `on_time_pct=("on_time", "mean")`; multiply by 100. |
| Q6 | **Night CM/order: 20.04**; **day CM/order: 92.24**. Night CM includes the full enabled-store-night cost domain. | [`q6_cm_per_order_night_day.csv`](../outputs/q6_cm_per_order_night_day.csv) | `night_cm_per_order = night_cm_total / night_order_count` |
| Q7 | **Hyderabad** had the most negative night contribution margin: **-0.40 per night order**. | [`q7_night_cm_by_city.csv`](../outputs/q7_night_cm_by_city.csv) | `q7["contribution_margin_per_night_order"] = q7["contribution_margin_total"] / q7["night_order_count"].where(q7["night_order_count"].gt(0))` |
| Q8 | **48.23%** night repeat rate (11,405 / 23,645 customers with at least one night order). | [`q8_night_repeat_rate.csv`](../outputs/q8_night_repeat_rate.csv) | `night_repeat_rate_pct = repeat_customers / customers_with_night_order * 100` |
| Q9 | **Night refund rate: 1.87%**; **day refund rate: 1.96%**. | [`q9_refund_rate_night_day.csv`](../outputs/q9_refund_rate_night_day.csv) | `q9["refund_rate_pct"] = q9["refunded_gmv"] / q9["gmv"] * 100` |
| Q10 | **3,702** duplicate order rows removed. | [`q10_duplicates_removed.csv`](../outputs/q10_duplicates_removed.csv) | `duplicate_rows_removed = len(raw) - len(deduplicated)` after stable `order_id` deduplication. |
| Q11 | **102,224** raw rows had a `created_at` value ending in `Z`, counted before timezone conversion. | [`q11_utc_stamped_rows.csv`](../outputs/q11_utc_stamped_rows.csv) | `q11_count = int(raw_utc_stamped.sum())` |
| Q12 | **Control: 1.0092** night orders/assigned user; **free delivery: 1.0412**; **lift: +3.18%**. Assigned users: 20,902 control and 21,098 free-delivery. | [`q12_experiment_night_orders_per_user.csv`](../outputs/q12_experiment_night_orders_per_user.csv) | `night_orders_per_assigned_user=("night_orders", "mean")`; `(free_delivery_mean - control_mean) / control_mean * 100` |

## Audit notes and assumptions

- Night is implemented as the half-open local IST window `[00:00, 04:00)` (`local_hour >= 0 and local_hour < 4`), so 04:00:00 is day, not night. This matches the wording “between 00:00 and 04:00” in [`questions.md`](./questions.md) while avoiding silently changing the existing 0–3 hour implementation.
- Offset-free timestamps were interpreted as UTC because that was the requested clarification; all parsed timestamps were then converted to Asia/Kolkata. The raw source has `app` timestamps without an offset and `legacy_pos` timestamps ending in `Z`; the README says timestamp conventions vary by `source_system`. Cross-source duplicate pairs can differ by 5 hours 30 minutes. The resulting night/day and since-launch figures are therefore **conditional on the UTC interpretation of offset-free app values**.
- Duplicate rows are removed by raw `order_id` before test filtering. When a repeated ID has both source systems, the `app` row is retained; the economic/customer fields and normalized city agree, but some timestamps differ. Exact raw IDs ending in `-R` are refunds; the suffix is removed into a separate `base_order_id` for linkage, and negative refund rows remain in the cleaned file.
- There were 14,455 since-launch night orders at stores whose `night_enabled` value is false. Per the cost-sheet field and note, night store costs are charged only for enabled stores; those orders still incur rider and packaging costs.
- The night cost domain contains 16 enabled stores × 57 calendar nights = 912 store-nights, totaling 2,097,600. The complete domain is left-joined to activity; this dataset has zero zero-order store-nights.
- The assignment groups are not exactly 1:1: 20,902 control users versus 21,098 free-delivery users. Q12 uses each group's actual assigned-user denominator, keeps all assigned users (including zero-order users), and reports the imbalance rather than silently forcing equal denominators.
- Randomization diagnostics compare signup tenure, pre-launch delivered order count, pre-launch night orders, pre-launch GMV, and customer-city shares between assigned groups. All eight standardized mean differences are below 0.1 (maximum absolute SMD 0.0256); this supports baseline balance but does not prove random assignment was implemented correctly.
- Experiment uncertainty is calculated at the assigned-customer unit. Conversion changed 56.12% to 56.47% (effect +0.36 percentage points; approximate 95% CI -0.59 to +1.30, p=0.463). Night frequency increased +0.032 orders/user (95% CI +0.0086 to +0.0555, p=0.0075). Purchaser-conditional user-mean night AOV difference was +1.90 INR (95% CI -3.83 to +7.63, p=0.515). Purchaser-conditional user-mean CM/order difference was -3.82 INR (95% CI -5.15 to -2.50, approximate p<0.001). Night CM per assigned user, including zero-order users as zero, differed by -4.47 INR (95% CI -5.79 to -3.14, approximate p<0.001).
- Weekly novelty analysis uses all 42,000 assigned users in every observed week, with zero-order users included. The treatment-minus-control change from the first four to the last four weekly frequencies was -0.0037 orders per user-week (95% CI -0.0083 to +0.0009, p=0.112); exploratory evidence does not establish a novelty fade.
- Contribution margin by city and IST hour is available in [`q6_cm_by_city_hour.csv`](../outputs/q6_cm_by_city_hour.csv). Store-night fixed cost is allocated across all night orders in its city over the full launch horizon, so city/hour margins sum back to city night CM and include zero-activity store-night cost.
- 917 raw order rows have customer IDs absent from `customers.csv`; however, the Q12 eligible post-launch night-order rows all matched assignments. Q8 uses customer IDs from cleaned delivered orders directly and does not require a customer-dimension join.

## Reproducible outputs

- Cleaned row-level data: [`cleaned_orders.csv`](../outputs/cleaned_orders.csv)
- Q1/Q10/Q11 sequence exports: [`q1_delivered_orders.csv`](../outputs/q1_delivered_orders.csv), [`q10_duplicates_removed.csv`](../outputs/q10_duplicates_removed.csv), [`q11_utc_stamped_rows.csv`](../outputs/q11_utc_stamped_rows.csv)
- Commercial outputs: [`q2_net_gmv_by_city.csv`](../outputs/q2_net_gmv_by_city.csv), [`q3_night_order_share.csv`](../outputs/q3_night_order_share.csv), [`q4_aov_night_day.csv`](../outputs/q4_aov_night_day.csv), [`q5_on_time_night_day.csv`](../outputs/q5_on_time_night_day.csv), [`q9_refund_rate_night_day.csv`](../outputs/q9_refund_rate_night_day.csv)
- Unit economics and retention: [`q6_cm_per_order_night_day.csv`](../outputs/q6_cm_per_order_night_day.csv), [`q6_store_night_cost_audit.csv`](../outputs/q6_store_night_cost_audit.csv), [`q7_night_cm_by_city.csv`](../outputs/q7_night_cm_by_city.csv), [`q8_night_repeat_rate.csv`](../outputs/q8_night_repeat_rate.csv)
- Experiment: [`q12_experiment_night_orders_per_user.csv`](../outputs/q12_experiment_night_orders_per_user.csv), [`q12_assigned_user_denominator_audit.csv`](../outputs/q12_assigned_user_denominator_audit.csv)
- Experiment uncertainty and novelty: [`experiment_effects_with_uncertainty.csv`](../outputs/experiment_effects_with_uncertainty.csv), [`experiment_novelty_by_week.csv`](../outputs/experiment_novelty_by_week.csv)
- Experiment novelty summary: [`experiment_novelty_summary.csv`](../outputs/experiment_novelty_summary.csv)
- Experiment baseline balance: [`experiment_randomization_balance.csv`](../outputs/experiment_randomization_balance.csv)
- Contribution margin by city and hour: [`q6_cm_by_city_hour.csv`](../outputs/q6_cm_by_city_hour.csv)
- Data-quality counts and spelling impact: [`data_quality_counts.csv`](../outputs/data_quality_counts.csv), [`data_quality_city_spellings.csv`](../outputs/data_quality_city_spellings.csv)
- Dashboard source rows: [`dashboard_orders.csv`](../outputs/dashboard_orders.csv)

## Additional submissions

- **CFO memo:** [`cfo_memo.md`](./cfo_memo.md)
- **AI judgment:** [`ai_judgment.md`](./ai_judgment.md)
- **Data-quality findings:** [`data_quality.md`](./data_quality.md)
- **Static dashboard:** [`index.html`](../dashboard/index.html). Serve locally from the repository root, for example: `python -m http.server 8000`, then open `http://localhost:8000/dashboard/`.
