import json
import math

import pandas as pd

from analysis_common import (
    DATA_DIR,
    LAUNCH_DATE,
    NIGHT_END_HOUR,
    OUTPUT_DIR,
    load_cleaned_orders,
)


def read_night_enabled(values: pd.Series) -> pd.Series:
    if values.dtype == object:
        values = values.map({"True": True, "False": False})
    assert values.notna().all(), "stores.night_enabled contains invalid values"
    return values.astype(bool)


def main() -> None:
    orders = load_cleaned_orders()
    with (DATA_DIR / "cost_sheet.json").open(encoding="utf-8") as stream:
        cost_sheet = json.load(stream)
    expected_cost_fields = {
        "gross_margin_on_goods",
        "packaging_cost_per_order",
        "night_store_cost_per_store_per_night_inr",
        "notes",
    }
    assert set(cost_sheet) == expected_cost_fields, (
        "Unexpected cost_sheet.json schema: "
        f"missing={sorted(expected_cost_fields - set(cost_sheet))}, "
        f"unexpected={sorted(set(cost_sheet) - expected_cost_fields)}"
    )
    gross_margin = float(cost_sheet["gross_margin_on_goods"])
    packaging_cost = float(cost_sheet["packaging_cost_per_order"])
    store_night_cost = float(
        cost_sheet["night_store_cost_per_store_per_night_inr"]
    )
    assert 0 <= gross_margin <= 1
    assert packaging_cost >= 0 and store_night_cost >= 0

    rider_costs = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv")
    assert set(rider_costs.columns) == {"hour", "rider_cost_per_order"}
    rider_costs["hour"] = pd.to_numeric(rider_costs["hour"], errors="raise")
    rider_costs["rider_cost_per_order"] = pd.to_numeric(
        rider_costs["rider_cost_per_order"], errors="raise"
    )
    assert rider_costs["hour"].is_unique
    assert set(rider_costs["hour"]) == set(range(24)), (
        "Hourly rider costs must cover each hour from 0 through 23 exactly once"
    )
    assert rider_costs["rider_cost_per_order"].notna().all()

    stores = pd.read_csv(DATA_DIR / "stores.csv")
    assert set(stores.columns) == {"store_id", "city", "night_enabled"}
    assert stores["store_id"].is_unique
    stores["night_enabled"] = read_night_enabled(stores["night_enabled"])
    assert stores["city"].isin(
        {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
    ).all()

    delivered = orders.loc[
        orders["status"].eq("DELIVERED")
        & orders["created_at_ist"].ge(LAUNCH_DATE)
    ].copy()
    delivered_order_count = len(delivered)
    delivered["period"] = delivered["is_night"].map({True: "night", False: "day"})
    delivered["hour"] = delivered["local_hour"].astype(int)
    delivered = delivered.merge(
        rider_costs,
        on="hour",
        how="left",
        validate="many_to_one",
        indicator=True,
    )
    assert delivered["_merge"].eq("both").all(), (
        "A delivered order did not match its rider cost by hour"
    )
    delivered = delivered.drop(columns="_merge")
    assert len(delivered) == delivered_order_count, (
        "Hourly cost merge changed the delivered-order grain"
    )
    store_context = stores[["store_id", "city", "night_enabled"]].rename(
        columns={"city": "store_city"}
    )
    delivered = delivered.merge(
        store_context,
        on="store_id",
        how="left",
        validate="many_to_one",
        indicator=True,
    )
    assert delivered["_merge"].eq("both").all(), (
        "A delivered order did not match stores.csv"
    )
    delivered = delivered.drop(columns="_merge")
    assert len(delivered) == delivered_order_count, (
        "Store dimension merge changed the delivered-order grain"
    )
    assert delivered["city_clean"].eq(delivered["store_city"]).all(), (
        "Order city does not reconcile to its store city after normalization"
    )
    assert delivered["order_id"].is_unique
    assert delivered["promised_minutes"].notna().all()
    assert delivered["delivered_minutes"].notna().all()
    delivered["net_revenue"] = gross_margin * (
        delivered["gmv"] - delivered["discount"]
    ) + delivered["delivery_fee"]
    delivered["packaging_cost"] = packaging_cost
    delivered["pre_store_cm"] = (
        delivered["net_revenue"]
        - delivered["rider_cost_per_order"]
        - delivered["packaging_cost"]
    )

    end_date = pd.to_datetime(orders["local_date"], format="%Y-%m-%d").max()
    launch_date = LAUNCH_DATE.date()
    assert end_date.date() >= launch_date, "No post-launch dates exist in cleaned data"
    calendar = pd.DataFrame(
        {
            "local_date": pd.date_range(
                start=launch_date, end=end_date.date(), freq="D"
            ).strftime("%Y-%m-%d")
        }
    )
    night_enabled_stores = stores.loc[
        stores["night_enabled"], ["store_id", "city"]
    ].rename(columns={"city": "city_clean"})
    assert not night_enabled_stores.empty
    store_nights = night_enabled_stores.merge(calendar, how="cross")
    assert not store_nights.duplicated(["store_id", "local_date"]).any()
    night_orders = delivered.loc[delivered["is_night"]].copy()
    enabled_store_ids = set(night_enabled_stores["store_id"])
    enabled_night_orders = night_orders.loc[
        night_orders["store_id"].isin(enabled_store_ids)
    ]
    night_order_counts = (
        enabled_night_orders.groupby(["store_id", "local_date"], as_index=False)
        .agg(night_order_count=("order_id", "size"))
    )
    store_nights = store_nights.merge(
        night_order_counts,
        on=["store_id", "local_date"],
        how="left",
        validate="one_to_one",
    )
    store_nights["night_order_count"] = (
        store_nights["night_order_count"].fillna(0).astype(int)
    )
    store_nights["night_store_cost_inr"] = store_night_cost
    store_nights["allocated_cost_per_order_inr"] = (
        store_night_cost / store_nights["night_order_count"].where(
            store_nights["night_order_count"].gt(0)
        )
    )
    expected_store_nights = len(night_enabled_stores) * len(calendar)
    assert len(store_nights) == expected_store_nights
    assert store_nights[["store_id", "local_date"]].duplicated().sum() == 0
    assert int(store_nights["night_order_count"].sum()) == len(enabled_night_orders)
    assert store_nights["night_store_cost_inr"].eq(store_night_cost).all()

    store_cost_total = float(store_nights["night_store_cost_inr"].sum())
    night_pre_store_cm = float(
        night_orders["pre_store_cm"].sum()
    )
    day_orders = delivered.loc[~delivered["is_night"]]
    day_cm_total = float(day_orders["pre_store_cm"].sum())
    night_cm_total = night_pre_store_cm - store_cost_total
    night_order_count = len(night_orders)
    day_order_count = len(day_orders)
    assert night_order_count > 0 and day_order_count > 0
    night_cm_per_order = night_cm_total / night_order_count
    day_cm_per_order = day_cm_total / day_order_count
    q6 = pd.DataFrame(
        [
            {
                "period": "night",
                "orders": night_order_count,
                "net_revenue": float(night_orders["net_revenue"].sum()),
                "rider_cost": float(night_orders["rider_cost_per_order"].sum()),
                "packaging_cost": float(night_orders["packaging_cost"].sum()),
                "night_store_cost": store_cost_total,
                "contribution_margin_total": night_cm_total,
                "contribution_margin_per_order": night_cm_per_order,
            },
            {
                "period": "day",
                "orders": day_order_count,
                "net_revenue": float(day_orders["net_revenue"].sum()),
                "rider_cost": float(day_orders["rider_cost_per_order"].sum()),
                "packaging_cost": float(day_orders["packaging_cost"].sum()),
                "night_store_cost": 0.0,
                "contribution_margin_total": day_cm_total,
                "contribution_margin_per_order": day_cm_per_order,
            },
        ]
    )

    night_order_city = (
        night_orders.groupby("city_clean", as_index=False)
        .agg(
            night_order_count=("order_id", "size"),
            night_pre_store_cm=("pre_store_cm", "sum"),
        )
    )
    store_cost_city = (
        store_nights.groupby("city_clean", as_index=False)
        .agg(night_store_cost=("night_store_cost_inr", "sum"))
    )
    all_cities = pd.DataFrame(
        {"city_clean": sorted(stores["city"].unique())}
    )
    q7 = all_cities.merge(
        night_order_city, on="city_clean", how="left", validate="one_to_one"
    ).merge(
        store_cost_city, on="city_clean", how="left", validate="one_to_one"
    )
    q7["night_order_count"] = q7["night_order_count"].fillna(0).astype(int)
    q7["night_pre_store_cm"] = q7["night_pre_store_cm"].fillna(0)
    q7["night_store_cost"] = q7["night_store_cost"].fillna(0)
    q7["contribution_margin_total"] = (
        q7["night_pre_store_cm"] - q7["night_store_cost"]
    )
    q7["contribution_margin_per_night_order"] = (
        q7["contribution_margin_total"]
        / q7["night_order_count"].where(q7["night_order_count"].gt(0))
    )
    q7 = q7.sort_values(
        "contribution_margin_per_night_order", na_position="last"
    ).reset_index(drop=True)
    q7.insert(0, "rank", range(1, len(q7) + 1))
    assert q7["contribution_margin_per_night_order"].notna().any()
    worst_city = q7["contribution_margin_per_night_order"].dropna().iloc[0]

    city_night_counts = night_orders.groupby("city_clean")["order_id"].size()
    city_night_store_cost = store_cost_city.set_index("city_clean")[
        "night_store_cost"
    ]
    city_store_cost_per_order = city_night_store_cost.div(city_night_counts)
    delivered["allocated_night_store_cost"] = 0.0
    night_mask = delivered["is_night"]
    delivered.loc[night_mask, "allocated_night_store_cost"] = (
        delivered.loc[night_mask, "city_clean"]
        .map(city_store_cost_per_order)
        .fillna(0)
    )
    delivered["contribution_margin"] = (
        delivered["pre_store_cm"] - delivered["allocated_night_store_cost"]
    )
    delivered["on_time"] = (
        delivered["delivered_minutes"] <= delivered["promised_minutes"]
    )

    city_hour_metrics = (
        delivered.groupby(["city_clean", "local_hour"], as_index=False)
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost_per_order", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            allocated_night_store_cost=("allocated_night_store_cost", "sum"),
            contribution_margin=("contribution_margin", "sum"),
            on_time_orders=("on_time", "sum"),
        )
    )
    city_hour_domain = pd.DataFrame(
        {"city_clean": sorted(stores["city"].unique())}
    ).merge(pd.DataFrame({"local_hour": range(24)}), how="cross")
    q6_city_hour = city_hour_domain.merge(
        city_hour_metrics,
        on=["city_clean", "local_hour"],
        how="left",
        validate="one_to_one",
    )
    q6_city_hour["orders"] = q6_city_hour["orders"].fillna(0).astype(int)
    for column in (
        "gmv",
        "net_revenue",
        "rider_cost",
        "packaging_cost",
        "allocated_night_store_cost",
        "contribution_margin",
        "on_time_orders",
    ):
        q6_city_hour[column] = q6_city_hour[column].fillna(0)
    q6_city_hour["hour_band"] = q6_city_hour["local_hour"].map(
        lambda hour: "Night (00-03)" if hour < NIGHT_END_HOUR else "Day (04-23)"
    )
    q6_city_hour["contribution_margin_per_order"] = (
        q6_city_hour["contribution_margin"]
        / q6_city_hour["orders"].where(q6_city_hour["orders"].gt(0))
    )
    q6_city_hour["on_time_pct"] = (
        q6_city_hour["on_time_orders"]
        / q6_city_hour["orders"].where(q6_city_hour["orders"].gt(0))
        * 100
    )
    assert int(q6_city_hour["orders"].sum()) == delivered_order_count
    assert math.isclose(
        float(q6_city_hour["contribution_margin"].sum()),
        float(q7["contribution_margin_total"].sum())
        + float(day_orders["pre_store_cm"].sum()),
        rel_tol=1e-12,
        abs_tol=1e-6,
    ), "City/hour CM does not reconcile to net night and day contribution"

    assignments = pd.read_csv(
        DATA_DIR / "experiment_assignment.csv",
        dtype=str,
        keep_default_na=False,
    )
    assert assignments["customer_id"].is_unique
    dashboard_orders = delivered.merge(
        assignments[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    dashboard_orders["experiment_group"] = dashboard_orders[
        "experiment_group"
    ].fillna("unassigned")
    dashboard_orders["week_start"] = (
        pd.to_datetime(dashboard_orders["local_date"])
        .dt.to_period("W-SUN")
        .dt.start_time.dt.strftime("%Y-%m-%d")
    )
    dashboard_columns = [
        "order_id",
        "customer_id",
        "city_clean",
        "local_date",
        "week_start",
        "local_hour",
        "period",
        "experiment_group",
        "gmv",
        "contribution_margin",
        "on_time",
    ]
    assert dashboard_orders["order_id"].is_unique
    dashboard_orders.loc[:, dashboard_columns].to_csv(
        OUTPUT_DIR / "dashboard_orders.csv", index=False
    )

    night_repeaters = night_orders.loc[
        night_orders["created_at_ist"].ge(LAUNCH_DATE)
    ]
    customer_night_counts = night_repeaters.groupby("customer_id").size()
    customers_with_night_order = int(customer_night_counts.size)
    repeat_customers = int(customer_night_counts.ge(2).sum())
    assert customers_with_night_order > 0
    night_repeat_rate_pct = (
        repeat_customers / customers_with_night_order * 100
    )
    q8 = pd.DataFrame(
        [
            {
                "customers_with_night_order": customers_with_night_order,
                "customers_with_2plus_night_orders": repeat_customers,
                "night_repeat_rate_pct": night_repeat_rate_pct,
            }
        ]
    )

    q6_order_total = int(q6["orders"].sum())
    assert q6_order_total == len(delivered)
    assert math.isclose(
        float(q6.loc[q6["period"].eq("night"), "contribution_margin_total"].iloc[0]),
        night_pre_store_cm - store_cost_total,
        rel_tol=1e-12,
        abs_tol=1e-6,
    )
    assert math.isclose(
        float(q6.loc[q6["period"].eq("day"), "contribution_margin_total"].iloc[0]),
        day_cm_total,
        rel_tol=1e-12,
        abs_tol=1e-6,
    )
    assert math.isclose(
        store_cost_total,
        len(store_nights) * store_night_cost,
        rel_tol=1e-12,
        abs_tol=1e-6,
    ), "Night store costs do not reconcile to the full store-night domain"
    assert q7["night_order_count"].sum() == night_order_count
    assert math.isclose(
        float(q7["contribution_margin_total"].sum()),
        night_cm_total,
        rel_tol=1e-12,
        abs_tol=1e-6,
    ), "City contribution margins do not reconcile to the night total"

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    q6.to_csv(OUTPUT_DIR / "q6_cm_per_order_night_day.csv", index=False)
    q7.to_csv(OUTPUT_DIR / "q7_night_cm_by_city.csv", index=False)
    q8.to_csv(OUTPUT_DIR / "q8_night_repeat_rate.csv", index=False)
    store_nights.to_csv(OUTPUT_DIR / "q6_store_night_cost_audit.csv", index=False)
    q6_city_hour.to_csv(
        OUTPUT_DIR / "q6_cm_by_city_hour.csv", index=False
    )

    print(
        "CoVe Q6/Q7/Q8:",
        {
            "delivered_orders_since_launch": len(delivered),
            "clean_order_id_duplicates": int(
                orders["order_id"].duplicated().sum()
            ),
            "rider_cost_hour_key_duplicates": int(
                rider_costs["hour"].duplicated().sum()
            ),
            "store_id_key_duplicates": int(stores["store_id"].duplicated().sum()),
            "delivered_order_count_after_cost_joins": delivered_order_count,
            "night_orders": night_order_count,
            "day_orders": day_order_count,
            "enabled_stores": len(night_enabled_stores),
            "calendar_nights_since_launch": len(calendar),
            "store_night_rows_including_zero_orders": len(store_nights),
            "zero_order_store_nights": int(
                store_nights["night_order_count"].eq(0).sum()
            ),
            "enabled_store_night_orders": int(
                store_nights["night_order_count"].sum()
            ),
            "night_orders_at_non_enabled_stores": int(
                (~night_orders["store_id"].isin(enabled_store_ids)).sum()
            ),
            "night_store_cost_total_inr": round(store_cost_total, 2),
            "worst_city_night_cm_per_order": float(worst_city),
            "city_hour_cells": len(q6_city_hour),
            "city_hour_orders": int(q6_city_hour["orders"].sum()),
            "city_hour_cm_total": round(
                float(q6_city_hour["contribution_margin"].sum()), 2
            ),
            "dashboard_order_rows": len(dashboard_orders),
            "dashboard_unassigned_orders": int(
                dashboard_orders["experiment_group"].eq("unassigned").sum()
            ),
            "repeat_customers_plus_denominator": (
                repeat_customers,
                customers_with_night_order,
            ),
            "pre_store_cm_sum": round(
                float(delivered["pre_store_cm"].sum()), 2
            ),
        },
    )
    print(
        "CoVe null rates:",
        {
            "delivered_since_launch": delivered.isna().mean().round(6).to_dict(),
            "rider_hour_costs": rider_costs.isna().mean().round(6).to_dict(),
            "store_night_domain": store_nights.isna().mean().round(6).to_dict(),
        },
    )
    print("Wrote Q6, Q7, Q8, and store-night audit CSVs.")


if __name__ == "__main__":
    main()
