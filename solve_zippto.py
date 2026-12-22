import json
from pathlib import Path
import numpy as np
import pandas as pd

BASE = Path(".")

orders = pd.read_csv(BASE / "orders.csv")
customers = pd.read_csv(BASE / "customers.csv")
stores = pd.read_csv(BASE / "stores.csv")
riders = pd.read_csv(BASE / "riders.csv")
cost_rider_hour = pd.read_csv(BASE / "cost_rider_by_hour.csv")
exp_assign = pd.read_csv(BASE / "experiment_assignment.csv")
with open(BASE / "cost_sheet.json", "r", encoding="utf-8") as f:
    cost_sheet = json.load(f)

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

def norm_city(series):
    cleaned = series.astype(str).str.strip().str.lower()
    return cleaned.map(CITY_MAP).fillna(series.astype(str).str.strip().str.title())

def pick_col(df, candidates):
    cols_lower = {c.lower(): c for c in df.columns}
    for cand in candidates:
        if cand.lower() in cols_lower:
            return cols_lower[cand.lower()]
    return None

ts_col = pick_col(orders, ["order_timestamp", "created_at", "order_time", "timestamp", "placed_at", "order_ts"])
order_id_col = pick_col(orders, ["order_id", "id"])
status_col = pick_col(orders, ["status", "order_status"])
gmv_col = pick_col(orders, ["gmv", "order_value", "gross_amount", "subtotal", "amount"])
disc_col = pick_col(orders, ["discount", "promo_discount", "discount_amount"])
fee_col = pick_col(orders, ["delivery_fee", "shipping_fee"])
ref_col = pick_col(orders, ["refund_amount", "refund", "refunds"])
city_col = pick_col(orders, ["city", "city_name"])
store_col = pick_col(orders, ["store_id"])
cust_col = pick_col(orders, ["customer_id", "user_id"])
test_col = pick_col(orders, ["is_test"])

# Q11: Raw rows with UTC timestamps
ts_raw = orders[ts_col].astype(str)
utc_mask = ts_raw.str.contains(r"Z|UTC|\+00:00", regex=True, na=False)
utc_rows_count = int(utc_mask.sum())

# Q10: Duplicate rows removed (exact + Order_id)
before_dedup = len(orders)
orders = orders.drop_duplicates().copy()
if order_id_col:
    orders = orders.drop_duplicates(subset=[order_id_col], keep="first").copy()
dup_removed = before_dedup - len(orders)

# Parse timestamps to IST
utc_mask_d = orders[ts_col].astype(str).str.contains(r"Z|UTC|\+00:00", regex=True, na=False)
dt_utc = pd.to_datetime(orders[ts_col], utc=True, errors="coerce").dt.tz_convert("Asia/Kolkata")
dt_naive = pd.to_datetime(orders[ts_col], errors="coerce").dt.tz_localize(
    "Asia/Kolkata", nonexistent="shift_forward", ambiguous="NaT"
)
orders["order_ts_ist"] = np.where(utc_mask_d, dt_utc, dt_naive)
orders["order_ts_ist"] = pd.to_datetime(orders["order_ts_ist"], utc=True).dt.tz_convert("Asia/Kolkata")

# Remove test orders
if test_col:
    is_test_mask = orders[test_col].astype(str).str.strip().str.lower().isin(["true", "1", "yes"])
    orders = orders[~is_test_mask].copy()

# City cleanup
if city_col:
    orders["city_clean"] = norm_city(orders[city_col])
else:
    store_city_col = pick_col(stores, ["city", "city_name"])
    stores["city_clean"] = norm_city(stores[store_city_col])
    orders = orders.merge(stores[[store_col, "city_clean"]].drop_duplicates(), on=store_col, how="left")

stores["city_clean"] = norm_city(stores[pick_col(stores, ["city", "city_name"])])

orders["gmv_num"] = pd.to_numeric(orders[gmv_col], errors="coerce").fillna(0.0) if gmv_col else 0.0
orders["disc_num"] = pd.to_numeric(orders[disc_col], errors="coerce").fillna(0.0) if disc_col else 0.0
orders["fee_num"] = pd.to_numeric(orders[fee_col], errors="coerce").fillna(0.0) if fee_col else 0.0

if ref_col:
    orders["refund_num"] = pd.to_numeric(orders[ref_col], errors="coerce").fillna(0.0)
else:
    orders["refund_num"] = np.where(
        orders[status_col].astype(str).str.lower().str.contains("refund"),
        orders["gmv_num"].abs(),
        0.0,
    )

orders["hour_ist"] = orders["order_ts_ist"].dt.hour
orders["date_ist"] = orders["order_ts_ist"].dt.date
orders["period"] = np.where(orders["hour_ist"].between(0, 3), "night", "day")

delivered = orders[orders[status_col].astype(str).str.upper() == "DELIVERED"].copy()
launch_ist = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
orders_post = orders[orders["order_ts_ist"] >= launch_ist].copy()
deliv_post = delivered[delivered["order_ts_ist"] >= launch_ist].copy()

# Q1 - Q5, Q8 - Q9
q1_delivered = len(delivered)
orders_post["net_gmv"] = np.where(
    orders_post[status_col].astype(str).str.upper() == "REFUNDED",
    -orders_post["gmv_num"].abs(),
    orders_post["gmv_num"],
)
q2_net_gmv_city = orders_post.groupby("city_clean", dropna=False)["net_gmv"].sum().sort_values(ascending=False)
q3_night_share = orders_post["period"].eq("night").mean() * 100 if len(orders_post) else 0.0
q4_aov = deliv_post.groupby("period")["gmv_num"].mean().round(2).to_dict()

promised_col = pick_col(delivered, ["promised_mins", "promised_minutes", "sla_mins", "eta_promise_mins"])
actual_col = pick_col(delivered, ["actual_mins", "delivery_mins", "actual_minutes", "delivered_minutes"])
if promised_col and actual_col:
    deliv_post["on_time"] = deliv_post[actual_col] <= deliv_post[promised_col]
    q5_ontime = (deliv_post.groupby("period")["on_time"].mean() * 100).round(2).to_dict()
else:
    q5_ontime = "Check promised/actual columns"

night_cust = orders_post[orders_post["period"] == "night"].groupby(cust_col)[order_id_col].nunique()
q8_repeat = (night_cust >= 2).mean() * 100 if len(night_cust) else 0.0

q9_refund = {}
for p, g in orders_post.groupby("period"):
    pos_gmv = g.loc[g["gmv_num"] > 0, "gmv_num"].sum()
    ref_gmv = g.loc[g[status_col].astype(str).str.upper() == "REFUNDED", "gmv_num"].abs().sum()
    q9_refund[p] = round(float(ref_gmv / pos_gmv * 100), 2) if pos_gmv else 0.0

# Q6 & Q7: Contribution margin (including 0-order store-nights)
hour_col = pick_col(cost_rider_hour, ["hour"])
rcost_col = pick_col(cost_rider_hour, ["rider_cost_per_order", "cost"])
rider_map = dict(zip(cost_rider_hour[hour_col], cost_rider_hour[rcost_col]))

gm_rate = float(cost_sheet.get("gross_margin_on_goods", 0.22))
pkg_cost = float(cost_sheet.get("packaging_cost_per_order", 7.0))
night_store_cost_rate = float(cost_sheet.get("night_store_cost_per_night_inr", 2300.0))

deliv_post["rider_cost"] = deliv_post["hour_ist"].map(rider_map).fillna(0.0)
deliv_post["net_rev"] = gm_rate * (deliv_post["gmv_num"] - deliv_post["disc_num"]) + deliv_post["fee_num"]
deliv_post["order_cm"] = deliv_post["net_rev"] - deliv_post["rider_cost"] - pkg_cost

night_flag_col = pick_col(stores, ["night_enabled"])
night_stores = stores[stores[night_flag_col].astype(str).str.lower() == "true"][[store_col, "city_clean"]].drop_duplicates()
post_dates = sorted(orders_post["date_ist"].dropna().unique())
store_nights = pd.MultiIndex.from_product(
    [night_stores[store_col].tolist(), post_dates],
    names=[store_col, "date_ist"],
).to_frame(index=False).merge(night_stores, on=store_col, how="left")
store_nights["store_night_cost"] = night_store_cost_rate

total_store_night_cost = float(store_nights["store_night_cost"].sum())
cm_period = deliv_post.groupby("period")["order_cm"].sum().to_dict()
cnt_period = deliv_post["period"].value_counts().to_dict()

night_cm_net = cm_period.get("night", 0.0) - total_store_night_cost
day_cm_net = cm_period.get("day", 0.0)
q6_cm = {
    "night_per_order": round(night_cm_net / max(cnt_period.get("night", 1), 1), 2),
    "day_per_order": round(day_cm_net / max(cnt_period.get("day", 1), 1), 2),
    "night_total_inr": round(night_cm_net, 2),
    "day_total_inr": round(day_cm_net, 2),
}

night_deliv = deliv_post[deliv_post["period"] == "night"]
city_night_cm = night_deliv.groupby("city_clean")["order_cm"].sum()
city_store_cost = store_nights.groupby("city_clean")["store_night_cost"].sum()
city_night_orders = night_deliv.groupby("city_clean")[order_id_col].nunique()
city_cm_per_order = ((city_night_cm - city_store_cost) / city_night_orders).sort_values()
q7_worst_city = {
    "city": city_cm_per_order.index[0] if len(city_cm_per_order) else None,
    "cm_per_night_order": round(float(city_cm_per_order.iloc[0]), 2) if len(city_cm_per_order) else None,
}

# Q12: Experiment
user_col = pick_col(exp_assign, ["customer_id", "user_id"])
grp_col = pick_col(exp_assign, ["experiment_group", "group", "variant", "arm"])
night_cnt = orders_post[orders_post["period"] == "night"].groupby(cust_col)[order_id_col].nunique()
exp_df = exp_assign.drop_duplicates(subset=[user_col]).copy()
exp_df["night_orders"] = exp_df[user_col].map(night_cnt).fillna(0)
exp_means = exp_df.groupby(grp_col)["night_orders"].mean().to_dict()
ctrl = exp_means.get("control", 0.0)
trt = exp_means.get("free_delivery", 0.0)
lift_pct = round(((trt - ctrl) / ctrl) * 100, 2) if ctrl else None
q12_exp = {"control": round(ctrl, 4), "free_delivery": round(trt, 4), "lift_pct": lift_pct}

rows = [
    ("1", "Delivered orders (16w)", q1_delivered),
    ("2", "Net GMV by city since launch", q2_net_gmv_city.round(2).to_dict()),
    ("3", "Night order share (%)", round(q3_night_share, 2)),
    ("4", "AOV night vs day", q4_aov),
    ("5", "On-time % night vs day", q5_ontime),
    ("6", "Contribution margin (incl. 0-order store-nights)", q6_cm),
    ("7", "Most negative CM city (night)", q7_worst_city),
    ("8", "Night repeat rate (%)", round(q8_repeat, 2)),
    ("9", "Refund rate (% GMV)", q9_refund),
    ("10", "Duplicates removed", dup_removed),
    ("11", "UTC raw rows", utc_rows_count),
    ("12", "Experiment night orders/user & lift", q12_exp),
]

out_df = pd.DataFrame(rows, columns=["q_no", "metric", "value"])
out_df.to_csv(BASE / "answers_table.csv", index=False)
out_df.to_markdown(BASE / "answers_table.md", index=False)
print("\n=== ANSWERS SUMMARY ===")
print(out_df.to_string(index=False))