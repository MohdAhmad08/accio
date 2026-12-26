#!/usr/bin/env python3
"""Rebuild cleaned analytical tables from the supplied source_dataset.zip."""
from pathlib import Path
import zipfile, json
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ZIP = DATA / "source_dataset.zip"

def main():
    z = zipfile.ZipFile(ZIP)
    orders = pd.read_csv(z.open("orders.csv"))
    stores = pd.read_csv(z.open("stores.csv"))
    assignments = pd.read_csv(z.open("experiment_assignment.csv"))
    customers = pd.read_csv(z.open("customers.csv"))
    rider_costs = pd.read_csv(z.open("cost_rider_by_hour.csv"))
    costs = json.loads(z.read("cost_sheet.json").decode("utf-8"))

    orders["is_utc"] = orders["created_at"].astype(str).str.endswith("Z")
    orders["naive_dt"] = pd.to_datetime(
        orders["created_at"].astype(str).str.replace("Z", "", regex=False),
        format="mixed", errors="coerce"
    )
    orders["dt"] = orders["naive_dt"]
    utc = orders["is_utc"]
    orders.loc[utc, "dt"] = orders.loc[utc, "naive_dt"] + pd.Timedelta(hours=5, minutes=30)

    city_map = {
        "bombay": "Mumbai", "mumbai": "Mumbai",
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "gurgaon": "Gurugram", "gurugram": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad"
    }
    orders["city_norm"] = orders["city"].astype(str).str.strip().str.lower().map(city_map)

    raw_rows = len(orders)
    duplicate_rows = int(orders.duplicated("order_id").sum())
    orders = orders.drop_duplicates("order_id", keep="first").copy()
    test_removed = int(orders["is_test"].astype(bool).sum())
    orders = orders[~orders["is_test"].astype(bool)].copy()

    refunds = orders[orders["status"].eq("REFUNDED")].copy()
    refunds["base_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
    refund_by_order = refunds.groupby("base_order_id")["gmv"].sum().abs()

    delivered = orders[orders["status"].eq("DELIVERED")].copy()
    delivered["refund_gmv"] = delivered["order_id"].map(refund_by_order).fillna(0.0)
    delivered["hour"] = delivered["dt"].dt.hour
    delivered["is_night"] = delivered["hour"].between(0, 3)
    delivered["rider_cost"] = delivered["hour"].map(rider_costs.set_index("hour")["rider_cost_per_order"])
    delivered["net_rev"] = costs["gross_margin_on_goods"] * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
    delivered["variable_cm"] = delivered["net_rev"] - delivered["rider_cost"] - costs["packaging_cost_per_order"]
    delivered = delivered.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
    delivered["hour_band"] = pd.cut(
        delivered["hour"], [-1, 3, 7, 11, 15, 19, 23],
        labels=["00-03 Night", "04-07", "08-11", "12-15", "16-19", "20-23"]
    ).astype(str)
    delivered["week_num"] = ((delivered["dt"] - pd.Timestamp("2026-08-03")).dt.days // 7 + 1).astype(int)
    delivered["week_from_launch"] = np.where(
        delivered["dt"].ge(pd.Timestamp("2026-09-28")),
        ((delivered["dt"] - pd.Timestamp("2026-09-28")).dt.days // 7 + 1), 0
    ).astype(int)
    delivered["on_time"] = delivered["delivered_minutes"].le(delivered["promised_minutes"])
    delivered["order_date"] = delivered["dt"].dt.strftime("%Y-%m-%d")
    delivered = delivered.merge(assignments[["customer_id", "experiment_group"]].drop_duplicates(),
                                on="customer_id", how="left")
    delivered["experiment_group"] = delivered["experiment_group"].fillna("unassigned")

    cols = ["order_id", "customer_id", "store_id", "rider_id", "city_norm", "dt", "order_date",
            "hour", "hour_band", "week_num", "week_from_launch", "is_night", "gmv", "discount",
            "delivery_fee", "refund_gmv", "net_rev", "rider_cost", "variable_cm", "promised_minutes",
            "delivered_minutes", "on_time", "experiment_group", "night_enabled"]
    delivered[cols].to_csv(DATA / "cleaned_delivered_orders.csv", index=False)

    launch_night = delivered[(delivered["dt"] >= pd.Timestamp("2026-09-28")) & delivered["is_night"]]
    night_stores = stores[stores["night_enabled"].astype(bool)][["store_id", "city"]]
    dates = pd.date_range("2026-09-28", "2026-11-22", freq="D")
    calendar = pd.MultiIndex.from_product([night_stores["store_id"], dates],
                                          names=["store_id", "date"]).to_frame(index=False)
    calendar = calendar.merge(night_stores, on="store_id", how="left")
    calendar["date"] = calendar["date"].dt.strftime("%Y-%m-%d")
    calendar["week_num"] = ((pd.to_datetime(calendar["date"]) - pd.Timestamp("2026-08-03")).dt.days // 7 + 1).astype(int)
    counts = launch_night.groupby(["store_id", "order_date"]).size().rename("delivered_orders").reset_index()
    calendar = calendar.merge(counts, left_on=["store_id", "date"], right_on=["store_id", "order_date"], how="left")
    calendar = calendar.drop(columns=["order_date"])
    calendar["delivered_orders"] = calendar["delivered_orders"].fillna(0).astype(int)
    calendar["night_store_cost_inr"] = costs["night_store_cost_per_store_per_night_inr"]
    calendar.to_csv(DATA / "night_store_calendar.csv", index=False)

    launch = delivered[delivered["dt"] >= pd.Timestamp("2026-09-28")]
    city_fixed = night_stores.groupby("city")["store_id"].nunique() * len(dates) * costs["night_store_cost_per_store_per_night_inr"]
    rows = []
    for city in sorted(launch["city_norm"].dropna().unique()):
        for band in ["00-03 Night", "04-07", "08-11", "12-15", "16-19", "20-23"]:
            part = launch[(launch["city_norm"] == city) & (launch["hour_band"] == band)]
            fixed = float(city_fixed.get(city, 0)) if band == "00-03 Night" else 0.0
            rows.append({
                "city": city, "hour_band": band, "orders": len(part),
                "variable_contribution_inr": part["variable_cm"].sum(),
                "night_store_cost_inr": fixed,
                "contribution_margin_per_order_inr": (part["variable_cm"].sum() - fixed) / len(part) if len(part) else np.nan
            })
    pd.DataFrame(rows).to_csv(DATA / "city_hour_band_unit_economics.csv", index=False)

    exp = assignments[["customer_id", "experiment_group"]].drop_duplicates().copy()
    exp["city"] = exp["customer_id"].map(customers.set_index("customer_id")["city"])
    pre = delivered[delivered["dt"] < pd.Timestamp("2026-09-28")].groupby("customer_id").size()
    exp["pre_launch_delivered_orders"] = exp["customer_id"].map(pre).fillna(0)
    night = launch[launch["is_night"]]
    ng = night.groupby("customer_id").agg(
        night_orders=("order_id", "size"), night_gmv=("gmv", "sum"),
        night_variable_margin=("variable_cm", "sum")
    )
    exp = exp.merge(ng, left_on="customer_id", right_index=True, how="left")
    for col in ["night_orders", "night_gmv", "night_variable_margin"]:
        exp[col] = exp[col].fillna(0)
    exp["night_conversion"] = (exp["night_orders"] > 0).astype(int)
    exp["night_orders_per_assigned_user"] = exp["night_orders"]
    exp["mean_night_order_aov"] = exp["customer_id"].map(night.groupby("customer_id")["gmv"].mean())
    exp["night_variable_margin_per_assigned_user"] = exp["night_variable_margin"]
    exp.to_csv(DATA / "experiment_customer_outcomes.csv", index=False)

    print(f"Raw rows: {raw_rows:,}; duplicate rows removed: {duplicate_rows:,}; test rows removed after dedupe: {test_removed:,}")
    print(f"Clean delivered orders: {len(delivered):,}; launch delivered orders: {len(launch):,}; launch night orders: {len(launch_night):,}")
    print("All timestamps parsed with format='mixed'; UTC rows shifted to IST (+05:30).")

if __name__ == "__main__":
    main()
