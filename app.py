import json
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl — CFO Brief", layout="wide")
BASE = Path(".")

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


def norm_city(series: pd.Series) -> pd.Series:
    s = series.astype(str).str.strip()
    return s.str.lower().map(CITY_MAP).fillna(s.str.title())


def pick_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    cols = {c.lower(): c for c in df.columns}
    for c in candidates:
        if c.lower() in cols:
            return cols[c.lower()]
    return None


@st.cache_data
def load_inputs():
    data = {}
    for name in [
        "orders.csv",
        "stores.csv",
        "cost_rider_by_hour.csv",
        "experiment_assignment.csv",
        "answers_table.csv",
    ]:
        p = BASE / name
        data[name] = pd.read_csv(p) if p.exists() else None
    cost_p = BASE / "cost_sheet.json"
    data["cost_sheet"] = json.loads(cost_p.read_text(encoding="utf-8")) if cost_p.exists() else {
        "gross_margin_on_goods": 0.22,
        "packaging_cost_per_order": 7.0,
        "night_store_cost_per_night_inr": 2300.0,
    }
    return data


def clean_orders(orders: pd.DataFrame, stores: pd.DataFrame | None):
    ts_col = pick_col(orders, ["created_at", "order_timestamp", "order_time", "timestamp"])
    oid_col = pick_col(orders, ["order_id", "id"])
    status_col = pick_col(orders, ["status", "order_status"])
    gmv_col = pick_col(orders, ["gmv", "order_value", "gross_amount", "amount"])
    disc_col = pick_col(orders, ["discount", "promo_discount", "discount_amount"])
    fee_col = pick_col(orders, ["delivery_fee", "shipping_fee"])
    city_col = pick_col(orders, ["city", "city_name"])
    store_col = pick_col(orders, ["store_id"])
    test_col = pick_col(orders, ["is_test"])

    raw_count = len(orders)
    ts_raw = orders[ts_col].astype(str) if ts_col else pd.Series("", index=orders.index)
    utc_rows = int(ts_raw.str.contains(r"Z|UTC|\+00:00", regex=True, na=False).sum())

    df = orders.drop_duplicates().copy()
    if oid_col:
        df = df.drop_duplicates(subset=[oid_col], keep="first").copy()
    dup_removed = raw_count - len(df)

    if test_col:
        is_test = df[test_col].astype(str).str.strip().str.lower().isin(["true", "1", "yes"])
        df = df[~is_test].copy()

    if ts_col:
        raw_d = df[ts_col].astype(str)
        utc_mask = raw_d.str.contains(r"Z|UTC|\+00:00", regex=True, na=False)
        dt_utc = pd.to_datetime(df[ts_col], utc=True, errors="coerce").dt.tz_convert("Asia/Kolkata")
        dt_naive = pd.to_datetime(df[ts_col], errors="coerce").dt.tz_localize(
            "Asia/Kolkata", nonexistent="shift_forward", ambiguous="NaT"
        )
        df["ts_ist"] = pd.to_datetime(np.where(utc_mask, dt_utc, dt_naive), utc=True).dt.tz_convert("Asia/Kolkata")
    else:
        df["ts_ist"] = pd.NaT

    if city_col:
        df["city_clean"] = norm_city(df[city_col])
    elif stores is not None and store_col and pick_col(stores, ["city", "city_name"]):
        sc = pick_col(stores, ["city", "city_name"])
        st_map = stores[[store_col, sc]].drop_duplicates().copy()
        st_map["city_clean"] = norm_city(st_map[sc])
        df = df.merge(st_map[[store_col, "city_clean"]], on=store_col, how="left")
    else:
        df["city_clean"] = "Unknown"

    df["gmv_num"] = pd.to_numeric(df[gmv_col], errors="coerce").fillna(0.0) if gmv_col else 0.0
    df["disc_num"] = pd.to_numeric(df[disc_col], errors="coerce").fillna(0.0) if disc_col else 0.0
    df["fee_num"] = pd.to_numeric(df[fee_col], errors="coerce").fillna(0.0) if fee_col else 0.0
    df["status_up"] = df[status_col].astype(str).str.upper() if status_col else ""

    df["hour_ist"] = df["ts_ist"].dt.hour
    df["week_ist"] = df["ts_ist"].dt.to_period("W").astype(str)
    df["date_ist"] = df["ts_ist"].dt.date
    df["period"] = np.where(df["hour_ist"].between(0, 3), "night", "day")
    df["is_post_launch"] = df["ts_ist"] >= pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")

    return df, {
        "raw_rows": raw_count,
        "utc_rows": utc_rows,
        "dup_removed": dup_removed,
        "clean_rows": len(df),
    }


st.title("Zippto Night Owl — Executive Decision Dashboard")
st.caption("Post-launch audit (2026-09-28 IST) | Night = 00:00–03:59 IST | Includes 0-order store-nights")

data = load_inputs()
costs = data["cost_sheet"]

with st.sidebar:
    st.header("Filters")
    period_filter = st.multiselect("Hour Band", ["night", "day"], default=["night", "day"])
    exp_filter = st.multiselect("Experiment Group", ["control", "free_delivery"], default=["control", "free_delivery"])

orders_raw = data["orders.csv"]
if orders_raw is not None:
    df, audit = clean_orders(orders_raw, data["stores.csv"])

    cities = sorted(df["city_clean"].dropna().unique().tolist())
    weeks = sorted([w for w in df["week_ist"].dropna().unique().tolist() if w != "NaT"])
    with st.sidebar:
        city_filter = st.multiselect("City", cities, default=cities)
        week_filter = st.multiselect("Week (IST)", weeks, default=weeks[-4:] if len(weeks) > 4 else weeks)

    filtered = df[
        df["period"].isin(period_filter)
        & df["city_clean"].isin(city_filter if cities else [df["city_clean"].iloc[0]])
        & (df["week_ist"].isin(week_filter) if week_filter else True)
    ].copy()

    delivered_cnt = int((filtered["status_up"] == "DELIVERED").sum())
    gm_rate = float(costs.get("gross_margin_on_goods", 0.22))
    pkg_cost = float(costs.get("packaging_cost_per_order", 7.0))
    store_night_rate = float(costs.get("night_store_cost_per_night_inr", 2300.0))

    rider_df = data["cost_rider_by_hour.csv"]
    if rider_df is not None:
        h_col = pick_col(rider_df, ["hour"])
        c_col = pick_col(rider_df, ["rider_cost_per_order", "cost"])
        r_map = dict(zip(rider_df[h_col], rider_df[c_col])) if h_col and c_col else {}
    else:
        r_map = {}

    deliv = filtered[filtered["status_up"] == "DELIVERED"].copy()
    deliv["rider_cost"] = deliv["hour_ist"].map(r_map).fillna(0.0)
    deliv["net_rev"] = gm_rate * (deliv["gmv_num"] - deliv["disc_num"]) + deliv["fee_num"]
    deliv["order_cm"] = deliv["net_rev"] - deliv["rider_cost"] - pkg_cost

    stores_df = data["stores.csv"]
    night_stores_cnt = 0
    if stores_df is not None:
        nf = pick_col(stores_df, ["night_enabled"])
        sc = pick_col(stores_df, ["city", "city_name"])
        if nf:
            ns = stores_df[stores_df[nf].astype(str).str.lower() == "true"].copy()
            if sc:
                ns["city_clean"] = norm_city(ns[sc])
                ns = ns[ns["city_clean"].isin(city_filter)]
            night_stores_cnt = len(ns)

    post_nights = int(filtered[filtered["is_post_launch"] & (filtered["period"] == "night")]["date_ist"].nunique())
    store_overhead = night_stores_cnt * post_nights * store_night_rate
    total_cm = float(deliv["order_cm"].sum()) - store_overhead
    cm_per_order = total_cm / max(len(deliv), 1)

    promised_col = pick_col(deliv, ["promised_mins", "promised_minutes", "sla_mins"])
    actual_col = pick_col(deliv, ["actual_mins", "delivery_mins", "actual_minutes", "delivered_minutes"])
    on_time_pct = (
        float((deliv[actual_col] <= deliv[promised_col]).mean() * 100)
        if promised_col and actual_col and len(deliv)
        else np.nan
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Clean Orders", f"{len(filtered):,}")
    c2.metric("Delivered Orders", f"{delivered_cnt:,}")
    c3.metric("AOV (GMV)", f"₹{deliv['gmv_num'].mean() if len(deliv) else 0:,.2f}")
    c4.metric("On-Time %", f"{on_time_pct:.1f}%" if not np.isnan(on_time_pct) else "N/A")
    c5.metric("Net CM / Order (incl. store-nights)", f"₹{cm_per_order:,.2f}")

    st.subheader("Data Quality Audit (Before / After)")
    st.json(audit)

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**GMV by City & Period**")
        st.bar_chart(filtered.pivot_table(index="city_clean", columns="period", values="gmv_num", aggfunc="sum", fill_value=0))
    with col_b:
        st.markdown("**Weekly Order Trend (IST)**")
        st.line_chart(filtered.groupby(["week_ist", "period"]).size().unstack(fill_value=0))

    exp_df = data["experiment_assignment.csv"]
    cust_col = pick_col(filtered, ["customer_id", "user_id"])
    oid_col = pick_col(filtered, ["order_id", "id"])
    if exp_df is not None and cust_col and oid_col:
        u_col = pick_col(exp_df, ["customer_id", "user_id"])
        g_col = pick_col(exp_df, ["experiment_group", "group", "variant", "arm"])
        night_orders = (
            filtered[(filtered["is_post_launch"]) & (filtered["period"] == "night")]
            .groupby(cust_col)[oid_col]
            .nunique()
        )
        m = exp_df.drop_duplicates(subset=[u_col]).copy()
        m["night_orders"] = m[u_col].map(night_orders).fillna(0)
        m = m[m[g_col].isin(exp_filter)]
        summary = m.groupby(g_col)["night_orders"].agg(["count", "mean", "std"]).reset_index()
        summary["se"] = summary["std"] / np.sqrt(summary["count"].clip(lower=1))
        summary["ci95_low"] = summary["mean"] - 1.96 * summary["se"]
        summary["ci95_high"] = summary["mean"] + 1.96 * summary["se"]
        st.subheader("Experiment Readout (Night Orders / User + 95% CI)")
        st.dataframe(summary, use_container_width=True)
else:
    st.warning("Repo mein CSV files nahi hain; niche `answers_table.csv` (agar ho) aur CFO summary dikh rahi hai.")

if data["answers_table.csv"] is not None:
    st.subheader("12-Question Answers Table")
    st.dataframe(data["answers_table.csv"], use_container_width=True)

st.subheader("CFO Decision Memo (Summary)")
st.markdown(
    "- **Decision:** Pause / gate un-gated Night Owl expansion in low-density cities until net CM after 0-order store-nights turns positive.\n"
    "- **Cost stack:** `0.22 * (GMV - discount) + delivery_fee - rider_cost_by_hour - ₹7 packaging - ₹2,300/night` per `night_enabled=True` store.\n"
    "- **Risks:** Novelty/cannibalization from free delivery, timestamp/dedup leakage, and fixed store-night drag."
)
