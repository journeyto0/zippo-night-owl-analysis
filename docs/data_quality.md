# Data Quality Findings

| Issue | Rows affected | Before → after | Fix |
|---|---:|---|---|
| Duplicate order rows | 3,702 extra rows (7,404 rows belong to duplicate IDs; 3,702 repeated IDs) | 340,249 → 336,547 | Deduplicate by `order_id`, prefer `app`, keep raw order as tie-break |
| Test orders | 900 rows | 336,547 → 335,647 | Remove `is_test=True` after deduplication |
| Noncanonical city spelling | 102,359 rows across 13 observed spellings | 340,249 → 340,249 rows, but 4 canonical labels | Normalize to Bengaluru, Mumbai, Gurugram, Hyderabad; per-spelling counts are in `outputs/data_quality_city_spellings.csv` |
| Z-stamped UTC timestamps | 102,224 rows | 340,249 → 340,249 | Count `Z` before parsing; convert to IST for local date/hour |
| Offset-free timestamps | 238,025 rows | 340,249 → 340,249 | Per user clarification, interpret as UTC then convert to IST; this assumption is material near midnight |
| Negative refund events | 10,005 rows | 10,005 → 10,005 preserved | Keep negative `-R` rows; verify all suffix-stripped IDs resolve to delivered orders |
| Customer IDs absent from dimension | 917 raw order rows | 340,249 → 340,249 | Do not silently discard; experiment night rows match assignment and Q8 groups directly on order customer IDs |

The full count reconciliation table is generated from the source at `outputs/data_quality_counts.csv`.

## Before/after reconciliation

- Raw rows: 340,249
- Duplicate excess rows removed: 3,702
- Test rows removed: 900
- Clean rows: 335,647
- Clean delivered orders: 316,981
- Refund rows preserved: 10,005
- All 10,005 refund-to-delivered base-order links verified
- Since-launch delivered orders: 174,470
- Night/day classification: `[00:00, 04:00)` IST; 04:00 belongs to day
