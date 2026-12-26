import math
import re

import pandas as pd

from analysis_common import DATA_DIR, NIGHT_END_HOUR, NIGHT_START_HOUR, OUTPUT_DIR


ORDERS_PATH = DATA_DIR / "orders.csv"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

CITY_MAP = {
    "blr": "Bengaluru",
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "gurgaon": "Gurugram",
    "gurugram": "Gurugram",
    "hyd": "Hyderabad",
    "hyderabad": "Hyderabad",
}
STATUSES = {"DELIVERED", "CANCELLED", "REFUNDED"}
NUMERIC_COLUMNS = (
    "gmv",
    "discount",
    "delivery_fee",
    "promised_minutes",
    "delivered_minutes",
)
ECONOMIC_AND_CUSTOMER_FIELDS = (
    "customer_id",
    "store_id",
    "rider_id",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
)


def main() -> None:
    raw = pd.read_csv(ORDERS_PATH, dtype=str, keep_default_na=False)
    expected_columns = {
        "order_id",
        "customer_id",
        "store_id",
        "rider_id",
        "city",
        "created_at",
        "source_system",
        "status",
        "gmv",
        "discount",
        "delivery_fee",
        "promo_code",
        "promised_minutes",
        "delivered_minutes",
        "is_test",
    }
    assert set(raw.columns) == expected_columns, (
        "orders.csv schema changed; "
        f"missing={sorted(expected_columns - set(raw.columns))}, "
        f"unexpected={sorted(set(raw.columns) - expected_columns)}"
    )
    raw["_raw_row"] = range(len(raw))

    assert raw["order_id"].ne("").all(), "Raw order_id contains blank values"
    assert raw["status"].isin(STATUSES).all(), (
        f"Unexpected status values: {sorted(set(raw['status']) - STATUSES)}"
    )
    assert raw["source_system"].isin({"app", "legacy_pos"}).all()
    raw["is_test"] = raw["is_test"].map({"True": True, "False": False})
    assert raw["is_test"].notna().all(), "is_test contains values other than True/False"
    for column in NUMERIC_COLUMNS:
        raw[column] = pd.to_numeric(raw[column].replace("", pd.NA), errors="raise")

    raw["city_key"] = raw["city"].str.strip().str.casefold()
    unexpected_cities = set(raw["city_key"]) - set(CITY_MAP)
    assert not unexpected_cities, f"Unmapped order city spellings: {sorted(unexpected_cities)}"
    raw["city_clean"] = raw["city_key"].map(CITY_MAP)
    city_variant_audit = (
        raw.groupby("city", dropna=False)
        .agg(
            rows=("order_id", "size"),
            normalized_city=("city_clean", "first"),
        )
        .reset_index()
        .rename(columns={"city": "observed_city"})
        .sort_values(["normalized_city", "observed_city"])
    )
    raw_utc_stamped = raw["created_at"].str.endswith("Z")
    has_numeric_offset = raw["created_at"].str.contains(
        re.compile(r"[+-]\d{2}:?\d{2}$"), regex=True
    )
    assert not has_numeric_offset.any(), "Unexpected numeric timezone offsets in created_at"
    assert raw.loc[raw_utc_stamped, "source_system"].eq("legacy_pos").all()
    assert raw.loc[~raw_utc_stamped, "source_system"].eq("app").all()
    raw["raw_utc_stamped"] = raw_utc_stamped
    raw["created_at_utc"] = pd.to_datetime(
        raw["created_at"], format="mixed", utc=True, errors="raise"
    )
    raw["created_at_ist"] = raw["created_at_utc"].dt.tz_convert("Asia/Kolkata")
    assert raw["created_at_utc"].notna().all()

    duplicated = raw.loc[raw["order_id"].duplicated(keep=False)]
    for column in (*ECONOMIC_AND_CUSTOMER_FIELDS, "city_clean"):
        distinct_counts = duplicated.groupby("order_id", dropna=False)[column].nunique(
            dropna=False
        )
        assert distinct_counts.le(1).all(), (
            f"Repeated order_id values disagree on {column}; "
            f"examples={distinct_counts[distinct_counts.gt(1)].head(5).to_dict()}"
        )

    duplicate_rows = raw.loc[raw["order_id"].duplicated(keep="first")].copy()
    raw["_source_priority"] = raw["source_system"].map(
        {"app": 0, "legacy_pos": 1}
    )
    deduplicated = (
        raw.sort_values(
            ["order_id", "_source_priority", "_raw_row"], kind="mergesort"
        )
        .drop_duplicates("order_id", keep="first")
        .sort_values("_raw_row", kind="mergesort")
        .copy()
    )
    assert deduplicated["order_id"].is_unique
    duplicate_rows_removed = len(raw) - len(deduplicated)
    assert duplicate_rows_removed == len(duplicate_rows)
    assert math.isclose(
        raw["gmv"].sum(),
        deduplicated["gmv"].sum() + duplicate_rows["gmv"].sum(),
        rel_tol=1e-12,
        abs_tol=1e-6,
    ), "Raw GMV does not reconcile to deduplicated plus removed duplicate rows"

    refunds = deduplicated.loc[deduplicated["status"].eq("REFUNDED")].copy()
    non_refunds = deduplicated.loc[~deduplicated["status"].eq("REFUNDED")].copy()
    assert refunds["order_id"].str.endswith("-R").all(), (
        "Refund order IDs must use the observed -R suffix"
    )
    assert pd.to_numeric(refunds["gmv"], errors="raise").lt(0).all()
    assert pd.to_numeric(
        non_refunds.loc[non_refunds["status"].eq("DELIVERED"), "gmv"],
        errors="raise",
    ).gt(0).all()
    refunds["base_order_id"] = refunds["order_id"].str.removesuffix("-R")
    non_refunds["base_order_id"] = non_refunds["order_id"]
    deduplicated["base_order_id"] = deduplicated["order_id"].where(
        ~deduplicated["status"].eq("REFUNDED"),
        deduplicated["order_id"].str.removesuffix("-R"),
    )
    base_by_id = non_refunds.set_index("order_id")
    assert refunds["base_order_id"].isin(base_by_id.index).all(), (
        "Refund rows have unmatched base order IDs"
    )
    linked = refunds["base_order_id"].map(base_by_id["status"])
    assert linked.eq("DELIVERED").all(), "A refund does not link to a delivered order"
    for column in ("customer_id", "store_id", "rider_id", "is_test", "city_clean"):
        refund_values = refunds[column].reset_index(drop=True)
        base_values = refunds["base_order_id"].map(base_by_id[column]).reset_index(drop=True)
        assert refund_values.eq(base_values).all(), (
            f"Refund/base order linkage disagrees on {column}"
        )

    test_rows = deduplicated.loc[deduplicated["is_test"]]
    clean = deduplicated.loc[~deduplicated["is_test"]].copy()
    assert math.isclose(
        deduplicated["gmv"].sum(),
        clean["gmv"].sum() + test_rows["gmv"].sum(),
        rel_tol=1e-12,
        abs_tol=1e-6,
    ), "Deduplicated GMV does not reconcile to clean plus test rows"
    clean["is_refund"] = clean["status"].eq("REFUNDED")
    clean["local_date"] = clean["created_at_ist"].dt.strftime("%Y-%m-%d")
    clean["local_hour"] = clean["created_at_ist"].dt.hour
    clean["is_night"] = (
        clean["local_hour"].ge(NIGHT_START_HOUR)
        & clean["local_hour"].lt(NIGHT_END_HOUR)
    )
    assert clean["is_night"].equals(
        clean["local_hour"].between(NIGHT_START_HOUR, NIGHT_END_HOUR - 1)
    )

    delivered = clean.loc[clean["status"].eq("DELIVERED")].copy()
    assert delivered["promised_minutes"].notna().all()
    assert delivered["delivered_minutes"].notna().all()
    assert clean["order_id"].is_unique
    assert not clean["is_test"].any()
    assert refunds["order_id"].nunique() == len(refunds)
    assert refunds["gmv"].lt(0).all(), "Negative refund rows were lost or changed"

    q1_count = len(delivered)
    q10_count = duplicate_rows_removed
    q11_count = int(raw_utc_stamped.sum())
    q1_export = pd.DataFrame(
        [
            {
                "question": "Q1",
                "metric": "delivered_orders_all_weeks",
                "value": q1_count,
            }
        ]
    )
    q10_export = pd.DataFrame(
        [
            {
                "question": "Q10",
                "metric": "duplicate_order_rows_removed",
                "value": q10_count,
            }
        ]
    )
    q11_export = pd.DataFrame(
        [
            {
                "question": "Q11",
                "metric": "raw_utc_stamped_rows",
                "value": q11_count,
            }
        ]
    )
    assert int(q1_export["value"].iloc[0]) == int(
        q1_count
    )
    assert int(q10_export["value"].iloc[0]) == q10_count
    assert int(q11_export["value"].iloc[0]) == q11_count

    data_quality_counts = pd.DataFrame(
        [
            {
                "issue": "duplicate_order_rows",
                "rows_before": len(raw),
                "rows_after": len(deduplicated),
                "rows_affected": duplicate_rows_removed,
                "fix": "Deduplicate by order_id; prefer app source",
            },
            {
                "issue": "test_order_rows",
                "rows_before": len(deduplicated),
                "rows_after": len(clean),
                "rows_affected": len(test_rows),
                "fix": "Remove is_test=True after deduplication",
            },
            {
                "issue": "noncanonical_city_rows",
                "rows_before": len(raw),
                "rows_after": len(raw),
                "rows_affected": int(raw["city"].ne(raw["city_clean"]).sum()),
                "fix": "Normalize 13 observed raw spellings to four canonical cities",
            },
            {
                "issue": "Z_stamped_UTC_rows",
                "rows_before": len(raw),
                "rows_after": len(raw),
                "rows_affected": int(raw_utc_stamped.sum()),
                "fix": "Count raw Z suffix, parse UTC, convert to IST for local date/hour",
            },
            {
                "issue": "offset_free_timestamp_rows",
                "rows_before": len(raw),
                "rows_after": len(raw),
                "rows_affected": int((~raw_utc_stamped).sum()),
                "fix": "Interpret as UTC per user clarification, then convert to IST",
            },
            {
                "issue": "refund_rows_preserved",
                "rows_before": len(refunds),
                "rows_after": len(clean.loc[clean["is_refund"]]),
                "rows_affected": len(refunds),
                "fix": "Keep negative -R rows; link via base_order_id",
            },
            {
                "issue": "refund_links_verified",
                "rows_before": len(refunds),
                "rows_after": len(refunds),
                "rows_affected": int(refunds["base_order_id"].isin(base_by_id.index).sum()),
                "fix": "Assert each refund base_order_id resolves to delivered order",
            },
        ]
    )

    output_columns = [
        column
        for column in (
            *raw.columns,
            "base_order_id",
            "is_refund",
            "local_date",
            "local_hour",
            "is_night",
        )
        if column in clean.columns and not column.startswith("_")
    ]
    clean.loc[:, output_columns].to_csv(
        OUTPUT_DIR / "cleaned_orders.csv", index=False
    )
    q1_export.to_csv(OUTPUT_DIR / "q1_delivered_orders.csv", index=False)
    q10_export.to_csv(OUTPUT_DIR / "q10_duplicates_removed.csv", index=False)
    q11_export.to_csv(OUTPUT_DIR / "q11_utc_stamped_rows.csv", index=False)
    city_variant_audit.to_csv(
        OUTPUT_DIR / "data_quality_city_spellings.csv", index=False
    )
    data_quality_counts.to_csv(
        OUTPUT_DIR / "data_quality_counts.csv", index=False
    )

    print(
        "CoVe Q1/Q10/Q11:",
        {
            "raw_rows": len(raw),
            "rows_with_duplicate_order_id": int(
                raw["order_id"].duplicated(keep=False).sum()
            ),
            "duplicate_order_id_values": int(
                raw.loc[raw["order_id"].duplicated(keep=False), "order_id"].nunique()
            ),
            "duplicate_rows_removed": q10_count,
            "post_dedup_unique_order_ids": int(deduplicated["order_id"].nunique()),
            "test_rows_removed": len(test_rows),
            "clean_rows": len(clean),
            "delivered_orders_Q1": q1_count,
            "raw_utc_stamped_rows_Q11": q11_count,
            "refund_rows_preserved": len(refunds),
            "raw_gmv_sum": round(float(raw["gmv"].sum()), 2),
            "deduplicated_gmv_sum": round(float(deduplicated["gmv"].sum()), 2),
            "clean_gmv_sum": round(float(clean["gmv"].sum()), 2),
        },
    )
    print("Clean-data null rates:", clean.isna().mean().round(6).to_dict())
    print(
        "Wrote outputs/cleaned_orders.csv, "
        "outputs/q1_delivered_orders.csv, "
        "outputs/q10_duplicates_removed.csv, and "
        "outputs/q11_utc_stamped_rows.csv and data-quality count audits"
    )


if __name__ == "__main__":
    main()
