# AI Judgment Record

## Where AI helped
AI accelerated schema discovery, duplicate detection, city normalization, reconciliation script structure, and the production of repeatable output manifests.

## How it was checked
- Schema and grain assertions precede joins.
- Duplicate keys, refund links, null rates, and numeric sums are reconciled in script output.
- All 12 metrics are present in the manifest and have source snippets and named outputs.
- The experiment script independently preserves the full assignment denominator and includes normal-approximation confidence intervals.

## One place AI was wrong
The initial implementation treated the night window as hours 0 through 3 conceptually but did not keep 04:00 visually explicit; the final code now explicitly uses `local_hour >= 0 and local_hour < 4`, and the report documents that 04:00 is day.
