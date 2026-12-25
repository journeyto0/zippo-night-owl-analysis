# Zippto Night Owl — Q1–Q12 Walkthrough Defense

Each answer has one safeguard and one difficult walkthrough question with a defense.

## Q1 — Delivered orders
- **Safeguard:** Count only cleaned `DELIVERED` rows after test filtering and raw-order deduplication; export the exact count to `outputs/q1_delivered_orders.csv`.
- **Hardest walkthrough question:** “Why not count rows with a positive GMV?” **Defense:** Status is authoritative; refunds and non-delivered statuses are not delivered orders.

## Q2 — Net GMV by city
- **Safeguard:** Preserve negative `REFUNDED` rows, map their `-R` IDs to delivered base orders, and attribute refund city/date from the base order before ranking.
- **Hardest walkthrough question:** “How do you know the refund is for this city's order?” **Defense:** All observed `-R` IDs map to delivered base IDs; normalized refund city matches the linked order city, and the join is validated many-to-one.

## Q3 — Night order share
- **Safeguard:** Convert the chosen UTC interpretation to IST before applying the fixed `[00:00, 04:00)` IST window (`local_hour >= 0 and local_hour < 4`); use delivered orders for both numerator and denominator.
- **Hardest walkthrough question:** “What if an order near midnight changes day after conversion?” **Defense:** The period uses the converted IST timestamp, never the raw timestamp's displayed hour.

## Q4 — Night/day AOV
- **Safeguard:** Average delivered-order GMV by the same IST night/day label; do not divide net GMV by an unrelated order count or include refunds as orders.
- **Hardest walkthrough question:** “Why is this not net revenue per order?” **Defense:** Q4 explicitly asks for AOV in GMV; discount and delivery fee are not substituted.

## Q5 — On-time delivery
- **Safeguard:** Compare `delivered_minutes <= promised_minutes` only on delivered orders and assert delivered/promise minutes are present.
- **Hardest walkthrough question:** “Does delivery exactly at the promise qualify?” **Defense:** Yes; the requirement says delivered within promised minutes, so the comparison is inclusive.

## Q6 — Contribution margin per order
- **Safeguard:** Read the three cost fields and 24-hour rider mapping from the supplied inputs; build the full enabled-store × calendar-night domain and left-join order activity before charging fixed costs.
- **Hardest walkthrough question:** “Were zero-order nights ignored, and why do some night orders have no store-night charge?” **Defense:** All enabled-store nights are costed even if they have zero orders; the data has no zero-order enabled-store nights. The cost sheet applies fixed cost only to `night_enabled` stores, while rider and packaging cost still apply to every delivered night order.

## Q7 — Worst night CM city
- **Safeguard:** Aggregate night-order pre-store CM by normalized city, subtract every enabled-store-night cost in that city, then divide by its night order count.
- **Hardest walkthrough question:** “Could a city look better because it had fewer enabled stores?” **Defense:** The numerator includes all of that city's enabled-store fixed costs for every night in the analysis horizon.

## Q8 — Night repeat rate
- **Safeguard:** Count distinct customer IDs with at least one qualifying night order, then count those with two or more; use delivered, non-test orders since launch.
- **Hardest walkthrough question:** “Why isn't the denominator all customers?” **Defense:** The question defines the cohort as customers with at least one night order.

## Q9 — Refund rate
- **Safeguard:** Use the absolute value of preserved negative refund GMV, link it to the original delivered order, and segment both refund and GMV by the base order's IST period.
- **Hardest walkthrough question:** “Why not classify a refund by its own timestamp?” **Defense:** The metric is refund rate for night/day orders; the original order determines which order cohort the refund offsets.

## Q10 — Duplicate rows removed
- **Safeguard:** Deduplicate raw records by `order_id` before test filtering; export to `outputs/q10_duplicates_removed.csv`, retain one refund row per distinct `-R` event ID, and assert cleaned IDs are unique.
- **Hardest walkthrough question:** “Wouldn't deduplication delete the refund because it references the same order?” **Defense:** Refund rows have a distinct `-R` suffix and are linked with a separate `base_order_id`; they remain negative rows.

## Q11 — Raw UTC-stamped rows
- **Safeguard:** Count raw `created_at` strings ending in `Z` before parsing or timezone conversion and export to `outputs/q11_utc_stamped_rows.csv`.
- **Hardest walkthrough question:** “Why not count all naive timestamps as UTC too?” **Defense:** Q11 asks for rows explicitly stamped in UTC; the raw timestamp marker is `Z`. Offset-free timestamps are handled separately using the stated assumption.

## Q12 — Experiment orders per assigned user
- **Safeguard:** Start from every assignment and left-join delivered night-order counts, fill unmatched counts with zero, and calculate group means with actual group sizes.
- **Hardest walkthrough question:** “Is the assignment exactly 1:1, and are zero-order users included?” **Defense:** The audit check reports the observed 20,902/21,098 split (not exactly 1:1); all 42,000 assigned users remain in their group's denominator.

## Cross-question caveat

The user selected UTC for offset-free `created_at` values. The raw `source_system` pattern and the README indicate mixed timestamp conventions; cross-source duplicate pairs differ by 5 hours 30 minutes. Time-dependent metrics are conditional on the selected assumption. See [`report_draft.md`](./report_draft.md) and the exact logic in [`queries_manifest.json`](../outputs/queries_manifest.json).
