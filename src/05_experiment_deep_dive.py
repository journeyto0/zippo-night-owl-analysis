import math

import pandas as pd

from analysis_common import (
    DATA_DIR,
    LAUNCH_DATE,
    OUTPUT_DIR,
    load_cleaned_orders,
)


Z_95 = 1.96


def two_sided_p_value(z_score: float) -> float:
    return 2 * (1 - 0.5 * (1 + math.erf(abs(z_score) / math.sqrt(2))))


def welch_effect(
    treatment: pd.Series, control: pd.Series
) -> tuple[float, float, float, float, float]:
    treatment = treatment.astype(float)
    control = control.astype(float)
    effect = float(treatment.mean() - control.mean())
    standard_error = math.sqrt(
        float(treatment.var(ddof=1)) / len(treatment)
        + float(control.var(ddof=1)) / len(control)
    )
    z_score = effect / standard_error if standard_error else 0.0
    return (
        effect,
        effect - Z_95 * standard_error,
        effect + Z_95 * standard_error,
        two_sided_p_value(z_score),
        z_score,
    )


def proportion_effect(
    treatment_success: int,
    treatment_n: int,
    control_success: int,
    control_n: int,
) -> tuple[float, float, float, float, float]:
    treatment_rate = treatment_success / treatment_n
    control_rate = control_success / control_n
    effect = treatment_rate - control_rate
    standard_error = math.sqrt(
        treatment_rate * (1 - treatment_rate) / treatment_n
        + control_rate * (1 - control_rate) / control_n
    )
    pooled = (treatment_success + control_success) / (
        treatment_n + control_n
    )
    test_standard_error = math.sqrt(
        pooled * (1 - pooled) * (1 / treatment_n + 1 / control_n)
    )
    z_score = effect / test_standard_error if test_standard_error else 0.0
    return (
        effect,
        effect - Z_95 * standard_error,
        effect + Z_95 * standard_error,
        two_sided_p_value(z_score),
        z_score,
    )


def effect_row(
    metric: str,
    treatment: pd.Series,
    control: pd.Series,
    unit: str,
) -> dict:
    effect, low, high, p_value, z_score = welch_effect(treatment, control)
    return {
        "metric": metric,
        "control": float(control.mean()),
        "free_delivery": float(treatment.mean()),
        "effect_free_minus_control": effect,
        "effect_unit": unit,
        "ci95_low": low,
        "ci95_high": high,
        "p_value_normal_approx": p_value,
        "z_score": z_score,
        "control_user_n": len(control),
        "free_delivery_user_n": len(treatment),
    }


def main() -> None:
    assignment = pd.read_csv(
        DATA_DIR / "experiment_assignment.csv",
        dtype=str,
        keep_default_na=False,
    )
    assert assignment["customer_id"].is_unique
    assert assignment["experiment_group"].isin(
        {"control", "free_delivery"}
    ).all()
    customers = pd.read_csv(
        DATA_DIR / "customers.csv",
        dtype=str,
        keep_default_na=False,
    )
    assert set(customers.columns) == {"customer_id", "city", "signup_date"}
    assert customers["customer_id"].is_unique
    assert customers["city"].isin(
        {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
    ).all()
    baseline_users = assignment.merge(
        customers,
        on="customer_id",
        how="left",
        validate="one_to_one",
        indicator=True,
    )
    assert baseline_users["_merge"].eq("both").all(), (
        "An assigned experiment user is missing from customers.csv"
    )
    baseline_users = baseline_users.drop(columns="_merge")
    baseline_users["signup_date"] = pd.to_datetime(
        baseline_users["signup_date"], format="%Y-%m-%d", errors="raise"
    )
    baseline_users["signup_tenure_days"] = (
        LAUNCH_DATE.tz_localize(None) - baseline_users["signup_date"]
    ).dt.days
    prelaunch_orders = load_cleaned_orders()
    prelaunch_orders = prelaunch_orders.loc[
        prelaunch_orders["status"].eq("DELIVERED")
        & prelaunch_orders["created_at_ist"].lt(LAUNCH_DATE)
    ]
    baseline_history = (
        prelaunch_orders.groupby("customer_id", as_index=False)
        .agg(
            prelaunch_delivered_orders=("order_id", "size"),
            prelaunch_night_orders=("is_night", "sum"),
            prelaunch_gmv=("gmv", "sum"),
        )
    )
    baseline_users = baseline_users.merge(
        baseline_history,
        on="customer_id",
        how="left",
        validate="one_to_one",
    )
    baseline_columns = (
        "prelaunch_delivered_orders",
        "prelaunch_night_orders",
        "prelaunch_gmv",
    )
    baseline_users[list(baseline_columns)] = baseline_users[
        list(baseline_columns)
    ].fillna(0)
    assert len(baseline_users) == len(assignment)
    assert baseline_users["customer_id"].is_unique

    balance_rows = []
    balance_means = [
        "signup_tenure_days",
        *baseline_columns,
        *[f"city_{city}" for city in sorted(customers["city"].unique())],
    ]
    for city in sorted(customers["city"].unique()):
        baseline_users[f"city_{city}"] = baseline_users["city"].eq(city).astype(int)
    control_baseline = baseline_users.loc[
        baseline_users["experiment_group"].eq("control")
    ]
    treatment_baseline = baseline_users.loc[
        baseline_users["experiment_group"].eq("free_delivery")
    ]
    for metric in balance_means:
        control_values = control_baseline[metric].astype(float)
        treatment_values = treatment_baseline[metric].astype(float)
        control_mean = float(control_values.mean())
        treatment_mean = float(treatment_values.mean())
        difference = treatment_mean - control_mean
        pooled_scale = math.sqrt(
            (float(control_values.var(ddof=0))
             + float(treatment_values.var(ddof=0))) / 2
        )
        smd = difference / pooled_scale if pooled_scale else 0.0
        balance_rows.append(
            {
                "baseline_metric": metric,
                "control_mean": control_mean,
                "free_delivery_mean": treatment_mean,
                "difference_free_minus_control": difference,
                "standardized_mean_difference": smd,
                "abs_smd_below_0_1": abs(smd) < 0.1,
                "control_user_n": len(control_baseline),
                "free_delivery_user_n": len(treatment_baseline),
            }
        )
    balance = pd.DataFrame(balance_rows)
    assert balance["baseline_metric"].is_unique
    assert balance["standardized_mean_difference"].notna().all()

    dashboard_path = OUTPUT_DIR / "dashboard_orders.csv"
    if not dashboard_path.is_file():
        raise FileNotFoundError(
            "Run src/03_unit_economics_retention.py first to create "
            "outputs/dashboard_orders.csv"
        )
    orders = pd.read_csv(dashboard_path, keep_default_na=False)
    required_order_columns = {
        "order_id",
        "customer_id",
        "local_date",
        "week_start",
        "period",
        "experiment_group",
        "gmv",
        "contribution_margin",
    }
    assert required_order_columns.issubset(orders.columns)
    assert orders["order_id"].is_unique
    orders = orders.loc[
        orders["period"].eq("night")
        & pd.to_datetime(orders["local_date"]).ge(LAUNCH_DATE.tz_localize(None))
    ].copy()
    assert orders["experiment_group"].isin(
        {"control", "free_delivery"}
    ).all(), "A qualifying night-order customer lacks experiment assignment"

    order_user = (
        orders.groupby("customer_id", as_index=False)
        .agg(
            night_orders=("order_id", "size"),
            night_gmv=("gmv", "sum"),
            night_aov=("gmv", "mean"),
            night_margin=("contribution_margin", "sum"),
            night_margin_per_order=("contribution_margin", "mean"),
        )
    )
    users = assignment.merge(
        order_user,
        on="customer_id",
        how="left",
        validate="one_to_one",
    )
    users["night_orders"] = users["night_orders"].fillna(0).astype(int)
    users["night_gmv"] = users["night_gmv"].fillna(0.0)
    users["night_margin"] = users["night_margin"].fillna(0.0)
    users["converted"] = users["night_orders"].gt(0)
    assert len(users) == len(assignment)
    assert users["customer_id"].is_unique
    assert users["night_orders"].sum() == len(orders)
    assert users["night_margin"].notna().all()

    control = users.loc[users["experiment_group"].eq("control")]
    treatment = users.loc[users["experiment_group"].eq("free_delivery")]
    assert len(control) > 0 and len(treatment) > 0

    converted_control = int(control["converted"].sum())
    converted_treatment = int(treatment["converted"].sum())
    conversion = proportion_effect(
        converted_treatment,
        len(treatment),
        converted_control,
        len(control),
    )
    effects = [
        {
            "metric": "night_order_conversion",
            "control": float(control["converted"].mean()),
            "free_delivery": float(treatment["converted"].mean()),
            "effect_free_minus_control": conversion[0],
            "effect_unit": "absolute_rate_difference",
            "ci95_low": conversion[1],
            "ci95_high": conversion[2],
            "p_value_normal_approx": conversion[3],
            "z_score": conversion[4],
            "control_user_n": len(control),
            "free_delivery_user_n": len(treatment),
        },
        effect_row(
            "night_orders_per_assigned_user",
            treatment["night_orders"],
            control["night_orders"],
            "orders_per_assigned_user",
        ),
        effect_row(
            "night_aov_per_purchasing_user",
            treatment.loc[treatment["converted"], "night_aov"],
            control.loc[control["converted"], "night_aov"],
            "INR_per_purchasing_user",
        ),
        effect_row(
            "night_margin_per_order_per_purchasing_user",
            treatment.loc[treatment["converted"], "night_margin_per_order"],
            control.loc[control["converted"], "night_margin_per_order"],
            "INR_per_purchasing_user",
        ),
        effect_row(
            "night_margin_per_assigned_user",
            treatment["night_margin"],
            control["night_margin"],
            "INR_per_assigned_user",
        ),
    ]
    effects_df = pd.DataFrame(effects)
    effects_df["causal_interpretation"] = [
        "Intent-to-treat user-level conversion",
        "Intent-to-treat user-level frequency; zero-order users included",
        "Conditional on at least one night order; user-level mean order GMV",
        "Conditional on at least one night order; user-level mean CM/order",
        "Intent-to-treat user-level CM; zero-order users assigned zero",
    ]
    effects_df["lift_pct_vs_control"] = (
        effects_df["effect_free_minus_control"]
        / effects_df["control"].replace(0, pd.NA)
        * 100
    )

    group_readout = (
        users.groupby("experiment_group", as_index=False)
        .agg(
            assigned_users=("customer_id", "size"),
            converted_users=("converted", "sum"),
            users_with_zero_night_orders=("night_orders", lambda x: x.eq(0).sum()),
            night_orders=("night_orders", "sum"),
            night_orders_per_assigned_user=("night_orders", "mean"),
            night_margin_per_assigned_user=("night_margin", "mean"),
        )
    )
    purchaser_metrics = (
        users.loc[users["converted"]]
        .groupby("experiment_group", as_index=False)
        .agg(
            purchasing_users=("customer_id", "size"),
            aov_per_purchasing_user=("night_aov", "mean"),
            cm_per_order_per_purchasing_user=("night_margin_per_order", "mean"),
        )
    )
    group_readout = group_readout.merge(
        purchaser_metrics,
        on="experiment_group",
        how="left",
        validate="one_to_one",
    )
    group_readout["conversion_rate"] = (
        group_readout["converted_users"] / group_readout["assigned_users"]
    )
    group_readout["exact_1_to_1_assignment"] = len(control) == len(treatment)

    week_starts = sorted(orders["week_start"].unique())
    assert week_starts
    user_weeks = assignment.assign(_key=1).merge(
        pd.DataFrame({"week_start": week_starts, "_key": 1}),
        on="_key",
        how="inner",
    ).drop(columns="_key")
    weekly_user_orders = (
        orders.groupby(["customer_id", "week_start"], as_index=False)
        .agg(night_orders=("order_id", "size"))
    )
    user_weeks = user_weeks.merge(
        weekly_user_orders,
        on=["customer_id", "week_start"],
        how="left",
        validate="one_to_one",
    )
    user_weeks["night_orders"] = user_weeks["night_orders"].fillna(0).astype(int)
    user_weeks["converted"] = user_weeks["night_orders"].gt(0)
    assert len(user_weeks) == len(assignment) * len(week_starts)

    weekly_rows = []
    for week_start, week_group in user_weeks.groupby("week_start", sort=True):
        ctl = week_group.loc[week_group["experiment_group"].eq("control")]
        trt = week_group.loc[week_group["experiment_group"].eq("free_delivery")]
        week_effect = welch_effect(trt["night_orders"], ctl["night_orders"])
        week_conversion = proportion_effect(
            int(trt["converted"].sum()),
            len(trt),
            int(ctl["converted"].sum()),
            len(ctl),
        )
        weekly_rows.append(
            {
                "week_start": week_start,
                "control_assigned_users": len(ctl),
                "free_delivery_assigned_users": len(trt),
                "control_night_orders": int(ctl["night_orders"].sum()),
                "free_delivery_night_orders": int(trt["night_orders"].sum()),
                "control_orders_per_assigned_user": float(ctl["night_orders"].mean()),
                "free_delivery_orders_per_assigned_user": float(trt["night_orders"].mean()),
                "frequency_effect": week_effect[0],
                "frequency_ci95_low": week_effect[1],
                "frequency_ci95_high": week_effect[2],
                "frequency_p_value": week_effect[3],
                "control_conversion_rate": float(ctl["converted"].mean()),
                "free_delivery_conversion_rate": float(trt["converted"].mean()),
                "conversion_effect": week_conversion[0],
                "conversion_ci95_low": week_conversion[1],
                "conversion_ci95_high": week_conversion[2],
                "conversion_p_value": week_conversion[3],
            }
        )
    novelty = pd.DataFrame(weekly_rows)

    early_weeks = week_starts[: min(4, len(week_starts))]
    late_weeks = week_starts[-min(4, len(week_starts)) :]
    early = user_weeks.loc[user_weeks["week_start"].isin(early_weeks)]
    late = user_weeks.loc[user_weeks["week_start"].isin(late_weeks)]
    early_user = (
        early.groupby(["customer_id", "experiment_group"])["night_orders"]
        .mean()
        .rename("early_weekly_orders")
        .reset_index()
    )
    late_user = (
        late.groupby(["customer_id", "experiment_group"])["night_orders"]
        .mean()
        .rename("late_weekly_orders")
        .reset_index()
    )
    period_change = early_user.merge(
        late_user,
        on=["customer_id", "experiment_group"],
        how="inner",
        validate="one_to_one",
    )
    period_change["late_minus_early"] = (
        period_change["late_weekly_orders"]
        - period_change["early_weekly_orders"]
    )
    novelty_effect = welch_effect(
        period_change.loc[
            period_change["experiment_group"].eq("free_delivery"),
            "late_minus_early",
        ],
        period_change.loc[
            period_change["experiment_group"].eq("control"),
            "late_minus_early",
        ],
    )
    novelty_summary = pd.DataFrame(
        [
            {
                "early_weeks": "|".join(early_weeks),
                "late_weeks": "|".join(late_weeks),
                "early_week_count": len(early_weeks),
                "late_week_count": len(late_weeks),
                "early_and_late_user_n": len(period_change),
                "treatment_minus_control_change_in_weekly_frequency": novelty_effect[0],
                "ci95_low": novelty_effect[1],
                "ci95_high": novelty_effect[2],
                "p_value_normal_approx": novelty_effect[3],
                "interpretation": "Negative effect is consistent with treatment lift fading; this is exploratory.",
            }
        ]
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    effects_df.to_csv(
        OUTPUT_DIR / "experiment_effects_with_uncertainty.csv", index=False
    )
    group_readout.to_csv(
        OUTPUT_DIR / "experiment_group_readout.csv", index=False
    )
    novelty.to_csv(OUTPUT_DIR / "experiment_novelty_by_week.csv", index=False)
    novelty_summary.to_csv(
        OUTPUT_DIR / "experiment_novelty_summary.csv", index=False
    )
    balance.to_csv(
        OUTPUT_DIR / "experiment_randomization_balance.csv", index=False
    )

    assert int(group_readout["assigned_users"].sum()) == len(assignment)
    assert int(group_readout["night_orders"].sum()) == len(orders)
    assert int(group_readout["users_with_zero_night_orders"].sum()) == int(
        users["night_orders"].eq(0).sum()
    )
    assert int(novelty["control_assigned_users"].sum()) == len(control) * len(
        week_starts
    )
    assert int(novelty["free_delivery_assigned_users"].sum()) == len(treatment) * len(
        week_starts
    )
    print(
        "CoVe experiment deep dive:",
        {
            "assignment_rows": len(assignment),
            "control_users": len(control),
            "free_delivery_users": len(treatment),
            "exact_1_to_1_assignment": len(control) == len(treatment),
            "zero_order_assigned_users": int(users["night_orders"].eq(0).sum()),
            "night_orders_reconciled": int(users["night_orders"].sum()),
            "weekly_user_rows": len(user_weeks),
            "weekly_frequency_effects": len(novelty),
            "baseline_balance_metrics": len(balance),
            "baseline_max_abs_smd": float(
                balance["standardized_mean_difference"].abs().max()
            ),
            "baseline_metrics_abs_smd_below_0_1": int(
                balance["abs_smd_below_0_1"].sum()
            ),
            "early_vs_late_user_change_effect": novelty_effect[0],
            "early_vs_late_ci95": novelty_effect[1:3],
        },
    )
    print(
        "Experiment effect estimates:",
        effects_df[
            [
                "metric",
                "effect_free_minus_control",
                "ci95_low",
                "ci95_high",
                "p_value_normal_approx",
            ]
        ].to_dict(orient="records"),
    )


if __name__ == "__main__":
    main()
