import math

import pandas as pd

from analysis_common import DATA_DIR, LAUNCH_DATE, OUTPUT_DIR, load_cleaned_orders


def main() -> None:
    orders = load_cleaned_orders()
    assignment_path = DATA_DIR / "experiment_assignment.csv"
    assignments = pd.read_csv(assignment_path, dtype=str, keep_default_na=False)
    assert set(assignments.columns) == {
        "customer_id",
        "experiment_group",
        "assigned_at",
    }, "experiment_assignment.csv schema changed"
    assert assignments["customer_id"].ne("").all()
    assert assignments["customer_id"].is_unique, (
        "Each experiment customer_id must have exactly one assignment"
    )
    assert assignments["experiment_group"].isin(
        {"control", "free_delivery"}
    ).all()
    assigned_at = pd.to_datetime(
        assignments["assigned_at"], format="%Y-%m-%d", errors="raise"
    )
    assert assigned_at.notna().all()
    assert assigned_at.eq(LAUNCH_DATE.tz_localize(None)).all(), (
        "Experiment assignment dates do not match the locked launch date"
    )

    group_sizes = assignments.groupby("experiment_group").size()
    assert set(group_sizes.index) == {"control", "free_delivery"}
    control_users = int(group_sizes["control"])
    free_delivery_users = int(group_sizes["free_delivery"])
    exact_1_to_1 = control_users == free_delivery_users

    delivered_night = orders.loc[
        orders["status"].eq("DELIVERED")
        & orders["is_night"]
        & orders["created_at_ist"].ge(LAUNCH_DATE),
        ["order_id", "customer_id"],
    ].copy()
    assignment_ids = set(assignments["customer_id"])
    unassigned_order_rows = delivered_night.loc[
        ~delivered_night["customer_id"].isin(assignment_ids)
    ]
    assigned_night_orders = delivered_night.loc[
        delivered_night["customer_id"].isin(assignment_ids)
    ]
    night_orders_by_customer = (
        assigned_night_orders.groupby("customer_id", as_index=False)
        .agg(night_orders=("order_id", "size"))
    )
    assert night_orders_by_customer["customer_id"].is_unique

    assignment_users = assignments.merge(
        night_orders_by_customer,
        on="customer_id",
        how="left",
        validate="one_to_one",
        indicator=True,
    )
    zero_order_users = int(assignment_users["_merge"].eq("left_only").sum())
    assignment_users["night_orders"] = (
        assignment_users["night_orders"].fillna(0).astype(int)
    )
    assert len(assignment_users) == len(assignments), (
        "Left join changed the assigned-user denominator"
    )
    assert assignment_users["customer_id"].is_unique
    assert assignment_users["night_orders"].ge(0).all()
    assert int(assignment_users["night_orders"].sum()) == len(assigned_night_orders)

    q12 = (
        assignment_users.groupby("experiment_group", as_index=False)
        .agg(
            assigned_users=("customer_id", "size"),
            users_with_zero_night_orders=("night_orders", lambda s: s.eq(0).sum()),
            total_night_orders=("night_orders", "sum"),
            night_orders_per_assigned_user=("night_orders", "mean"),
        )
        .sort_values("experiment_group")
        .reset_index(drop=True)
    )
    control_mean = float(
        q12.loc[
            q12["experiment_group"].eq("control"),
            "night_orders_per_assigned_user",
        ].iloc[0]
    )
    free_delivery_mean = float(
        q12.loc[
            q12["experiment_group"].eq("free_delivery"),
            "night_orders_per_assigned_user",
        ].iloc[0]
    )
    assert control_mean > 0, "Control group has no night orders; lift is undefined"
    lift_pct = (free_delivery_mean - control_mean) / control_mean * 100
    q12["lift_vs_control_pct"] = pd.NA
    q12.loc[
        q12["experiment_group"].eq("free_delivery"), "lift_vs_control_pct"
    ] = lift_pct
    q12["exact_1_to_1_assignment"] = exact_1_to_1
    q12["control_to_free_delivery_user_ratio"] = (
        control_users / free_delivery_users
    )
    q12["lift_vs_control_pct"] = pd.to_numeric(
        q12["lift_vs_control_pct"], errors="raise"
    )

    assert int(q12["assigned_users"].sum()) == len(assignments)
    assert int(q12["assigned_users"].nunique()) > 0
    assert int(q12["total_night_orders"].sum()) == len(assigned_night_orders)
    assert int(q12["users_with_zero_night_orders"].sum()) == zero_order_users
    assert math.isclose(
        float(q12.loc[q12["experiment_group"].eq("free_delivery"), "lift_vs_control_pct"].iloc[0]),
        lift_pct,
        rel_tol=1e-12,
        abs_tol=1e-9,
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    q12.to_csv(OUTPUT_DIR / "q12_experiment_night_orders_per_user.csv", index=False)
    assignment_users.drop(columns="_merge").to_csv(
        OUTPUT_DIR / "q12_assigned_user_denominator_audit.csv", index=False
    )

    print(
        "CoVe Q12:",
        {
            "assignment_rows": len(assignments),
            "duplicate_assignment_customer_ids": int(
                assignments["customer_id"].duplicated().sum()
            ),
            "clean_order_id_duplicates": int(
                orders["order_id"].duplicated().sum()
            ),
            "control_users": control_users,
            "free_delivery_users": free_delivery_users,
            "exact_1_to_1_assignment": exact_1_to_1,
            "control_to_free_delivery_ratio": control_users / free_delivery_users,
            "assigned_users_after_left_join": len(assignment_users),
            "assigned_users_with_zero_night_orders": zero_order_users,
            "assigned_night_order_rows": len(assigned_night_orders),
            "night_order_rows_without_assignment": len(unassigned_order_rows),
            "night_orders_in_user_counts": int(assignment_users["night_orders"].sum()),
            "group_means_and_lift_pct": q12[
                [
                    "experiment_group",
                    "night_orders_per_assigned_user",
                    "lift_vs_control_pct",
                ]
            ].to_dict(orient="records"),
        },
    )
    if not exact_1_to_1:
        print(
            "WARNING: assignment is not exactly 1:1; group-specific user "
            "denominators are retained for the experiment means."
        )
    print(
        "Assigned-user null rates:",
        assignment_users.drop(columns="_merge").isna().mean().round(6).to_dict(),
    )
    print("Wrote Q12 experiment CSVs.")


if __name__ == "__main__":
    main()
