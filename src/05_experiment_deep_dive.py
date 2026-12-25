import math
import json

import pandas as pd

from analysis_common import DATA_DIR, LAUNCH_DATE, OUTPUT_DIR, load_cleaned_orders


def normal_two_sided_ci(mean, std, n, confidence=0.95):
    z = 1.96
    se = std / math.sqrt(n)
    return mean - z * se, mean + z * se


def normal_two_sided_mean_test(mean_a, std_a, n_a, mean_b, std_b, n_b):
    se = math.sqrt((std_a * std_a / n_a) + (std_b * std_b / n_b))
    diff = mean_a - mean_b
    z = diff / se if se else 0.0
    p = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
    return diff, z, p


def proportion_test(success_a, n_a, success_b, n_b):
    p_a = success_a / n_a
    p_b = success_b / n_b
    pooled = (success_a + success_b) / (n_a + n_b)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z = (p_a - p_b) / se if se else 0.0
    p = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
    diff = p_a - p_b
    se_diff = math.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)
    return diff, z, p, diff - 1.96 * se_diff, diff + 1.96 * se_diff


def main():
    orders = load_cleaned_orders()
    assignment = pd.read_csv(
        DATA_DIR / "experiment_assignment.csv",
        dtype=str,
        keep_default_na=False,
    )
    assert assignment["customer_id"].is_unique
    assert set(assignment["experiment_group"]) == {"control", "free_delivery"}

    base = orders.loc[
        orders["status"].eq("DELIVERED")
        & orders["created_at_ist"].ge(LAUNCH_DATE)
    ].copy()
    base = base.merge(
        assignment,
        on="customer_id",
        how="left",
        validate="many_to_one",
        indicator=True,
    )
    assert base["_merge"].eq("both").all()
    base = base.drop(columns="_merge")

    night = base.loc[base["is_night"]].copy()
    assigned_night_count = (
        night.groupby("customer_id", as_index=False)
        .agg(night_orders=("order_id", "size"))
    )
    user = assignment.merge(
        assigned_night_count,
        on="customer_id",
        how="left",
        validate="one_to_one",
    )
    user["night_orders"] = user["night_orders"].fillna(0).astype(int)
    user["converted"] = user["night_orders"].gt(0)

    conversion_rows = []
    frequency_rows = []
    aov_rows = []
    margin_rows = []
    for group in ("control", "free_delivery"):
        group_users = user.loc[user["experiment_group"].eq(group)]
        converted = int(group_users["converted"].sum())
        n_users = len(group_users)
        diff, z, p, ci_low, ci_hi = proportion_test(
            converted,
            n_users,
            int(
                user.loc[
                    user["experiment_group"].eq("free_delivery"), "converted"
                ].sum()
            ),
            int(
                user["experiment_group"].eq("free_delivery").sum()
            ),
        )
        conversion_rows.append(
            {
                "group": group,
                "assigned_users": n_users,
                "converted_users": converted,
                "conversion_rate": converted / n_users,
            }
        )
        freq = group_users["night_orders"]
        ci_low_f, ci_hi_f = normal_two_sided_ci(
            float(freq.mean()), float(freq.std(ddof=1)), len(freq)
        )
        frequency_rows.append(
            {
                "group": group,
                "mean_night_orders_per_user": float(freq.mean()),
                "ci95_low": ci_low_f,
                "ci95_high": ci_hi_f,
            }
        )

        group_night = night.loc[night["experiment_group"].eq(group)]
        ci_low_a, ci_hi_a = normal_two_sided_ci(
            float(group_night["gmv"].mean()),
            float(group_night["gmv"].std(ddof=1)),
            len(group_night),
        )
        aov_rows.append(
            {
                "group": group,
                "night_orders": len(group_night),
                "night_aov_gmv": float(group_night["gmv"].mean()),
                "ci95_low": ci_low_a,
                "ci95_high": ci_hi_a,
            }
        )

    control_users = user.loc[user["experiment_group"].eq("control")]
    free_users = user.loc[user["experiment_group"].eq("free_delivery")]
    control_conversion = int(control_users["converted"].sum())
    free_conversion = int(free_users["converted"].sum())
    conv_diff, conv_z, conv_p, conv_ci_low, conv_ci_high = proportion_test(
        free_conversion,
        len(free_users),
        control_conversion,
        len(control_users),
    )

    control_freq = control_users["night_orders"]
    free_freq = free_users["night_orders"]
    freq_diff, freq_z, freq_p = normal_two_sided_mean_test(
        float(free_freq.mean()),
        float(free_freq.std(ddof=1)),
        len(free_freq),
        float(control_freq.mean()),
        float(control_freq.std(ddof=1)),
        len(control_freq),
    )

    with (DATA_DIR / "cost_sheet.json").open(encoding="utf-8") as stream:
        cost_sheet = json.load(stream)
    gross_margin = float(cost_sheet["gross_margin_on_goods"])
    packaging_cost = float(cost_sheet["packaging_cost_per_order"])
    night_store_cost = float(
        cost_sheet["night_store_cost_per_store_per_night_inr"]
    )
    rider_cost = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv")
    stores = pd.read_csv(DATA_DIR / "stores.csv")
    stores["night_enabled"] = stores["night_enabled"].astype(str).map(
        {"True": True, "False": False}
    )
    night = night.merge(rider_cost, left_on="local_hour", right_on="hour", how="left")
    assert night["rider_cost_per_order"].notna().all()
    night = night.merge(
        stores[["store_id", "night_enabled"]],
        on="store_id",
        how="left",
        validate="many_to_one",
    )
    night["net_revenue"] = (
        gross_margin * (night["gmv"] - night["discount"]) + night["delivery_fee"]
    )
    night["allocated_store_night_cost"] = 0.0
    enabled = night["night_enabled"].eq(True)
    counts = (
        night.loc[enabled]
        .groupby(["store_id", "local_date"], as_index=False)
        .agg(order_count=("order_id", "size"))
        .rename(columns={"order_count": "_order_count"})
    )
    night = night.merge(
        counts,
        on=["store_id", "local_date"],
        how="left",
        validate="many_to_one",
    )
    night["allocated_store_night_cost"] = night["_order_count"].map(
        lambda count: night_store_cost / count if pd.notna(count) and count > 0 else 0.0
    )
    night["night_margin"] = (
        night["net_revenue"]
        - night["rider_cost_per_order"]
        - packaging_cost
        - night["allocated_store_night_cost"]
    )
    for group in ("control", "free_delivery"):
        values = night.loc[night["experiment_group"].eq(group), "night_margin"]
        ci_low_m, ci_hi_m = normal_two_sided_ci(
            float(values.mean()), float(values.std(ddof=1)), len(values)
        )
        margin_rows.append(
            {
                "group": group,
                "night_orders": len(values),
                "night_margin_per_order": float(values.mean()),
                "ci95_low": ci_low_m,
                "ci95_high": ci_hi_m,
            }
        )

    control_margin = night.loc[night["experiment_group"].eq("control"), "night_margin"]
    free_margin = night.loc[night["experiment_group"].eq("free_delivery"), "night_margin"]
    margin_diff, margin_z, margin_p = normal_two_sided_mean_test(
        float(free_margin.mean()),
        float(free_margin.std(ddof=1)),
        len(free_margin),
        float(control_margin.mean()),
        float(control_margin.std(ddof=1)),
        len(control_margin),
    )

    control_aov = night.loc[night["experiment_group"].eq("control"), "gmv"]
    free_aov = night.loc[night["experiment_group"].eq("free_delivery"), "gmv"]
    aov_diff, aov_z, aov_p = normal_two_sided_mean_test(
        float(free_aov.mean()),
        float(free_aov.std(ddof=1)),
        len(free_aov),
        float(control_aov.mean()),
        float(control_aov.std(ddof=1)),
        len(control_aov),
    )

    experimental = (
        pd.DataFrame(conversion_rows)
        .merge(pd.DataFrame(frequency_rows), on="group")
        .merge(pd.DataFrame(aov_rows), on="group")
        .merge(pd.DataFrame(margin_rows), on="group")
    )

    novelty = night.copy()
    novelty["week"] = pd.to_datetime(novelty["local_date"]).dt.to_period("W-SUN")
    novelty = (
        novelty.groupby(["week", "experiment_group"], as_index=False)
        .agg(night_orders=("order_id", "size"), assigned_users=("customer_id", "nunique"))
    )
    novelty["night_orders_per_active_user"] = (
        novelty["night_orders"] / novelty["assigned_users"]
    )

    lift_frequency = (
        float(free_freq.mean()) - float(control_freq.mean())
    ) / float(control_freq.mean()) * 100
    lift_night_aov = (
        float(free_aov.mean()) - float(control_aov.mean())
    ) / float(control_aov.mean()) * 100

    readout = pd.DataFrame(
        [
            {
                "metric": "conversion_at_least_one_night_order",
                "control": control_conversion / len(control_users),
                "free_delivery": free_conversion / len(free_users),
                "effect": conv_diff,
                "effect_unit": "absolute_rate_difference",
                "ci95_low": conv_ci_low,
                "ci95_high": conv_ci_high,
                "p_value_normal_approx": conv_p,
            },
            {
                "metric": "night_orders_per_assigned_user",
                "control": float(control_freq.mean()),
                "free_delivery": float(free_freq.mean()),
                "effect": freq_diff,
                "effect_unit": "orders_per_user",
                "ci95_low": float(free_freq.mean()) - float(control_freq.mean()) - 1.96 * math.sqrt(free_freq.var(ddof=1) / len(free_freq) + control_freq.var(ddof=1) / len(control_freq)),
                "ci95_high": float(free_freq.mean()) - float(control_freq.mean()) + 1.96 * math.sqrt(free_freq.var(ddof=1) / len(free_freq) + control_freq.var(ddof=1) / len(control_freq)),
                "p_value_normal_approx": freq_p,
            },
            {
                "metric": "night_aov_gmv",
                "control": float(control_aov.mean()),
                "free_delivery": float(free_aov.mean()),
                "effect": aov_diff,
                "effect_unit": "INR_per_order",
                "ci95_low": aov_diff - 1.96 * math.sqrt(control_aov.var(ddof=1) / len(control_aov) + free_aov.var(ddof=1) / len(free_aov)),
                "ci95_high": aov_diff + 1.96 * math.sqrt(control_aov.var(ddof=1) / len(control_aov) + free_aov.var(ddof=1) / len(free_aov)),
                "p_value_normal_approx": aov_p,
            },
            {
                "metric": "night_margin_per_order",
                "control": float(control_margin.mean()),
                "free_delivery": float(free_margin.mean()),
                "effect": margin_diff,
                "effect_unit": "INR_per_order",
                "ci95_low": margin_diff - 1.96 * math.sqrt(control_margin.var(ddof=1) / len(control_margin) + free_margin.var(ddof=1) / len(free_margin)),
                "ci95_high": margin_diff + 1.96 * math.sqrt(control_margin.var(ddof=1) / len(control_margin) + free_margin.var(ddof=1) / len(free_margin)),
                "p_value_normal_approx": margin_p,
            },
        ]
    )
    readout["lift_pct"] = [
        conv_diff / (control_conversion / len(control_users)) * 100,
        lift_frequency,
        lift_night_aov,
        margin_diff / abs(float(control_margin.mean())) * 100
        if float(control_margin.mean()) != 0
        else 0.0,
    ]

    experimental.to_csv(
        OUTPUT_DIR / "experiment_group_readout.csv", index=False
    )
    readout.to_csv(
        OUTPUT_DIR / "experiment_effects_with_uncertainty.csv", index=False
    )
    novelty.to_csv(
        OUTPUT_DIR / "experiment_novelty_by_week.csv", index=False
    )
    print("CoVe experiment deep dive:")
    print(
        {
            "assignment_users": len(user),
            "control_users": len(control_users),
            "free_delivery_users": len(free_users),
            "night_orders": len(night),
            "conversion_control": control_conversion / len(control_users),
            "conversion_free_delivery": free_conversion / len(free_users),
            "frequency_lift_pct": lift_frequency,
            "aov_lift_pct": lift_night_aov,
            "novelty_rows": len(novelty),
        }
    )


if __name__ == "__main__":
    main()
