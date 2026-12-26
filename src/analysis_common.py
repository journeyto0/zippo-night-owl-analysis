from pathlib import Path

import pandas as pd


ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "outputs"
CLEAN_ORDERS_PATH = OUTPUT_DIR / "cleaned_orders.csv"
IST = "Asia/Kolkata"
NIGHT_START_HOUR = 0
NIGHT_END_HOUR = 4
LAUNCH_DATE = pd.Timestamp("2026-09-28", tz=IST)


def ensure_unique(frame: pd.DataFrame, column: str, label: str) -> None:
    duplicates = frame.loc[frame[column].duplicated(keep=False), column]
    assert duplicates.empty, (
        f"{label} must be unique on {column}; "
        f"duplicate values include {duplicates.head(5).tolist()}"
    )


def load_cleaned_orders() -> pd.DataFrame:
    if not CLEAN_ORDERS_PATH.is_file():
        raise FileNotFoundError(
            f"Required cleaned order input is missing: {CLEAN_ORDERS_PATH}"
        )

    orders = pd.read_csv(CLEAN_ORDERS_PATH, keep_default_na=False)
    required = {
        "order_id",
        "base_order_id",
        "customer_id",
        "store_id",
        "city_clean",
        "created_at_ist",
        "status",
        "gmv",
        "discount",
        "delivery_fee",
        "promised_minutes",
        "delivered_minutes",
        "is_test",
        "is_refund",
        "local_date",
        "local_hour",
        "is_night",
    }
    missing = required.difference(orders.columns)
    assert not missing, f"Cleaned order file is missing columns: {sorted(missing)}"

    ensure_unique(orders, "order_id", "Cleaned order rows")
    orders["created_at_ist"] = pd.to_datetime(
        orders["created_at_ist"], format="mixed", utc=True, errors="raise"
    ).dt.tz_convert(IST)
    for column in (
        "gmv",
        "discount",
        "delivery_fee",
        "promised_minutes",
        "delivered_minutes",
        "local_hour",
    ):
        orders[column] = pd.to_numeric(orders[column], errors="raise")
    for column in ("is_test", "is_refund", "is_night"):
        if orders[column].dtype == object:
            orders[column] = orders[column].map({"True": True, "False": False})
        assert orders[column].notna().all(), f"{column} contains invalid boolean values"

    assert not orders["is_test"].any(), "Test orders remain in cleaned data"
    assert orders["status"].isin({"DELIVERED", "CANCELLED", "REFUNDED"}).all()
    return orders
