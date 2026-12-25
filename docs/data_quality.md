# Data Quality Findings

| Issue | Count | Fix |
|---|---:|---|
| Raw duplicate order IDs | 7404 rows; 3702 duplicate-ID values; 3702 extra rows removed | Stable deduplicate by `order_id`, prefer `app`, preserve raw event order for the tie-break |
| Test rows | 900 | Remove test rows after deduplication |
| City spelling variants | 13 raw spellings/variants observed | Canonical map to Bengaluru, Mumbai, Gurugram, Hyderabad |
| UTC/IST ambiguity | 102224 Z-suffixed UTC rows; 238025 offset-free rows | Count Z rows before conversion; interpret offset-free rows as UTC, then convert to IST |
| Refund negative rows | 10005 rows | Preserve negative rows and link `O...-R` to the delivered `O...` base order |
| Customer IDs absent from dimensions | 917 raw order rows | Leave unmatched customer joins explicit; experiment and repeat logic use assignment/order IDs directly |

## Before/after reconciliation

- Raw rows: 340,249
- Duplicate excess rows removed: 3,702
- Test rows removed: 900
- Clean rows: 335,647
- Clean delivered orders: 316,981
- Refund rows preserved: 10,005
