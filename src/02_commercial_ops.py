import math

import pandas as pd

from analysis_common import LAUNCH_DATE, OUTPUT_DIR, load_cleaned_orders


def main() -> None:
    orders = load_cleaned_orders()
    delivered = orders.loc[orders["status"].eq("DELIVERED")].copy()
    refunds = orders.loc[orders["status"].eq("REFUNDED")].copy()
    assert delivered["gmv"].gt(0).all()
    assert refunds["gmv"].lt(0).all()
    assert delivered["city_clean"].isin(
        {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
    ).all()

    delivered["period"] = delivered["is_night"].map({True: "night", False: "day"})
    delivered_since_launch = delivered.loc[
        delivered["created_at_ist"].ge(LAUNCH_DATE)
    ].copy()
    base_index = delivered.set_index("order_id")
    linked_refunds = refunds.merge(
        delivered[
            [
                "order_id",
                "city_clean",
                "created_at_ist",
                "is_night",
                "period",
                "gmv",
            ]
        ],
        left_on="base_order_id",
        right_on="order_id",
        how="left",
        validate="many_to_one",
        suffixes=("_refund", "_order"),
        indicator=True,
    )
    assert linked_refunds["_merge"].eq("both").all(), (
        "Refund rows must link to a delivered base order"
    )
    assert linked_refunds["city_clean_refund"].eq(
        linked_refunds["city_clean_order"]
    ).all(), "Refund city differs from its base order after normalization"
    assert linked_refunds["created_at_ist_order"].notna().all()
    linked_refunds["period"] = linked_refunds["is_night_order"].map(
        {True: "night", False: "day"}
    )
    linked_refunds_since_launch = linked_refunds.loc[
        linked_refunds["created_at_ist_order"].ge(LAUNCH_DATE)
    ].copy()

    city_gmv = delivered_since_launch.groupby("city_clean")["gmv"].sum()
    city_refunds = linked_refunds_since_launch.groupby("city_clean_order")[
        "gmv_refund"
    ].sum()
    city_net_gmv = city_gmv.add(city_refunds, fill_value=0).rename("net_gmv")
    q2 = (
        city_net_gmv.rename_axis("city")
        .sort_values(ascending=False)
        .reset_index()
    )
    q2.insert(0, "rank", range(1, len(q2) + 1))

    launch_night_count = int(delivered_since_launch["is_night"].sum())
    launch_order_count = len(delivered_since_launch)
    assert launch_order_count > 0
    night_order_share_pct = launch_night_count / launch_order_count * 100
    q3 = pd.DataFrame(
        [
            {
                "night_orders": launch_night_count,
                "delivered_orders_since_launch": launch_order_count,
                "night_order_share_pct": night_order_share_pct,
            }
        ]
    )

    q4 = (
        delivered_since_launch.groupby("period", as_index=False)
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "sum"),
            aov_gmv=("gmv", "mean"),
        )
        .sort_values("period")
    )
    delivered_since_launch["on_time"] = (
        delivered_since_launch["delivered_minutes"]
        <= delivered_since_launch["promised_minutes"]
    )
    q5 = (
        delivered_since_launch.groupby("period", as_index=False)
        .agg(
            delivered_orders=("order_id", "size"),
            on_time_orders=("on_time", "sum"),
            on_time_pct=("on_time", "mean"),
        )
        .sort_values("period")
    )
    q5["on_time_pct"] = q5["on_time_pct"] * 100

    refund_totals = (
        linked_refunds_since_launch.assign(
            refunded_gmv=-linked_refunds_since_launch["gmv_refund"]
        )
        .groupby("period", as_index=False)
        .agg(refunded_gmv=("refunded_gmv", "sum"))
    )
    order_totals = (
        delivered_since_launch.groupby("period", as_index=False)
        .agg(gmv=("gmv", "sum"), delivered_orders=("order_id", "size"))
    )
    q9 = order_totals.merge(
        refund_totals, on="period", how="left", validate="one_to_one"
    )
    q9["refunded_gmv"] = q9["refunded_gmv"].fillna(0)
    q9["refund_rate_pct"] = q9["refunded_gmv"] / q9["gmv"] * 100
    q9 = q9.sort_values("period")

    assert set(q2["city"]) == set(delivered_since_launch["city_clean"])
    assert math.isclose(
        float(q2["net_gmv"].sum()),
        float(delivered_since_launch["gmv"].sum())
        + float(linked_refunds_since_launch["gmv_refund"].sum()),
        rel_tol=1e-12,
        abs_tol=1e-6,
    ), "Q2 city net GMV does not reconcile to delivered GMV plus refunds"
    assert int(q4["orders"].sum()) == launch_order_count
    assert math.isclose(
        float(q4["gmv"].sum()),
        float(delivered_since_launch["gmv"].sum()),
        rel_tol=1e-12,
        abs_tol=1e-6,
    ), "Q4 night/day GMV does not reconcile"
    assert int(q5["delivered_orders"].sum()) == launch_order_count
    assert int(q5["on_time_orders"].sum()) + int(
        (q5["delivered_orders"] - q5["on_time_orders"]).sum()
    ) == launch_order_count
    assert int(linked_refunds_since_launch.shape[0]) <= len(linked_refunds)
    assert q9["refunded_gmv"].ge(0).all()
    assert q9["period"].is_unique
    assert base_index.index.is_unique

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    q2.to_csv(OUTPUT_DIR / "q2_net_gmv_by_city.csv", index=False)
    q3.to_csv(OUTPUT_DIR / "q3_night_order_share.csv", index=False)
    q4.to_csv(OUTPUT_DIR / "q4_aov_night_day.csv", index=False)
    q5.to_csv(OUTPUT_DIR / "q5_on_time_night_day.csv", index=False)
    q9.to_csv(OUTPUT_DIR / "q9_refund_rate_night_day.csv", index=False)

    print(
        "CoVe Q2/Q3/Q4/Q5/Q9:",
        {
            "clean_order_ids_unique": orders["order_id"].is_unique,
            "clean_order_id_duplicates": int(
                orders["order_id"].duplicated().sum()
            ),
            "delivered_since_launch": launch_order_count,
            "night_plus_day_orders": int(q4["orders"].sum()),
            "linked_refund_rows_total": len(linked_refunds),
            "refund_join_row_count_reconciles": (
                len(linked_refunds) == len(refunds)
            ),
            "linked_refund_rows_since_launch": len(linked_refunds_since_launch),
            "Q2_city_net_gmv_sum": round(float(q2["net_gmv"].sum()), 2),
            "delivered_gmv_since_launch": round(
                float(delivered_since_launch["gmv"].sum()), 2
            ),
            "refund_gmv_since_launch": round(
                float(linked_refunds_since_launch["gmv_refund"].sum()), 2
            ),
            "Q5_on_time_orders": int(q5["on_time_orders"].sum()),
            "missing_delivered_minutes": int(
                delivered_since_launch["delivered_minutes"].isna().sum()
            ),
        },
    )
    print(
        "CoVe null rates:",
        {
            "delivered_since_launch": delivered_since_launch.isna()
            .mean()
            .round(6)
            .to_dict(),
            "linked_refunds_since_launch": linked_refunds_since_launch.isna()
            .mean()
            .round(6)
            .to_dict(),
        },
    )
    print("Wrote Q2, Q3, Q4, Q5, and Q9 CSVs.")


if __name__ == "__main__":
    main()
