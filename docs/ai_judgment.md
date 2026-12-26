# AI Judgment Record

## Where AI helped
AI accelerated schema discovery, duplicate detection, city normalization, reconciliation script structure, and the production of repeatable output manifests.

## How it was checked
- Schema and grain assertions precede joins.
- Duplicate keys, refund links, null rates, and numeric sums are reconciled in script output.
- All 12 metrics are present in the manifest and have source snippets and named outputs.
- The experiment script independently preserves the full assignment denominator and includes normal-approximation confidence intervals.

## One place AI was wrong
The first experiment deep-dive draft treated each order as an independent sample for AOV and margin and calculated weekly orders per active ordering customer. That overstates inferential precision and drops zero-order assigned users. The corrected analysis aggregates outcomes to the randomized customer, uses all assigned users for intent-to-treat metrics, limits purchaser-only AOV/CM comparisons explicitly, and creates a full customer-week grid with zero orders. Its confidence intervals are still normal approximations, so they should be described as approximate rather than definitive.
