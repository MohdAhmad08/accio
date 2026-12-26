import json
from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.express as px

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
st.title("🌙 Zippto Night Owl | Night Delivery Analytics")
st.caption("Cleaned delivered orders · IST-normalized · Launch date: 28 Sep 2026")

@st.cache_data
def load_data():
    orders = pd.read_csv(DATA / "cleaned_delivered_orders.csv", parse_dates=["dt"])
    calendar = pd.read_csv(DATA / "night_store_calendar.csv")
    experiment = pd.read_csv(DATA / "experiment_customer_outcomes.csv")
    quality = json.loads((DATA / "data_quality_summary.json").read_text())
    weekly = pd.read_csv(DATA / "experiment_weekly_lift.csv")
    forecast = pd.read_csv(DATA / "night_demand_forecast.csv")
    return orders, calendar, experiment, quality, weekly, forecast

orders, calendar, experiment, quality, weekly, forecast = load_data()

tab_overview, tab_economics, tab_experiment, tab_quality, tab_ask = st.tabs(
    ["Overview", "Unit economics", "Experiment", "Data quality", "Ask the data"]
)

with st.sidebar:
    st.header("Dashboard filters")
    cities = sorted(orders.city_norm.dropna().unique().tolist())
    city_filter = st.multiselect("City", cities, default=cities)
    bands = ["00-03 Night", "04-07", "08-11", "12-15", "16-19", "20-23"]
    band_filter = st.multiselect("Hour band", bands, default=bands)
    weeks = sorted(orders.week_num.unique().tolist())
    week_filter = st.multiselect("Week (1–16)", weeks, default=weeks)
    groups = sorted(orders.experiment_group.dropna().unique().tolist())
    group_filter = st.multiselect("Experiment group", groups, default=groups)

# Filter base population for the selected city/week; used to allocate shared fixed night cost.
scope = orders[
    orders.city_norm.isin(city_filter) &
    orders.week_num.isin(week_filter)
].copy()
selected = scope[
    scope.hour_band.isin(band_filter) &
    scope.experiment_group.isin(group_filter)
].copy()

# Allocate shared night store costs to the selected experiment group in proportion to its share
# of night orders in the same selected city/week scope. Zero-order store-nights remain in calendar.
night_in_scope = scope[scope.is_night]
night_selected = night_in_scope[night_in_scope.experiment_group.isin(group_filter)]
if len(night_in_scope):
    selected_group_share = len(night_selected) / len(night_in_scope)
else:
    selected_group_share = 0.0

cal = calendar[
    calendar.city.isin(city_filter) &
    calendar.week_num.isin(week_filter)
]
fixed_cost_total = float(cal.night_store_cost_inr.sum())
fixed_cost_allocated = fixed_cost_total * selected_group_share if "00-03 Night" in band_filter else 0.0

def calc_metrics(df, fixed_cost):
    n = len(df)
    if n == 0:
        return {"orders":0,"gmv":0,"aov":0,"margin":0,"repeat":0,"ontime":0}
    customer_counts = df.groupby("customer_id").size()
    repeat = (customer_counts.ge(2).sum() / len(customer_counts) * 100) if len(customer_counts) else 0
    margin = (df.variable_cm.sum() - fixed_cost) / n
    return {
        "orders":n, "gmv":float(df.gmv.sum()), "aov":float(df.gmv.mean()),
        "margin":float(margin), "repeat":float(repeat),
        "ontime":float(df.on_time.mean()*100)
    }

m = calc_metrics(selected, fixed_cost_allocated)

with tab_overview:
    st.subheader("Operating snapshot")
    c1,c2,c3,c4,c5,c6 = st.columns(6)
    c1.metric("Delivered orders", f"{m['orders']:,}")
    c2.metric("GMV", f"₹{m['gmv']:,.0f}")
    c3.metric("AOV", f"₹{m['aov']:,.2f}")
    c4.metric("CM / order", f"₹{m['margin']:,.2f}")
    c5.metric("Repeat rate", f"{m['repeat']:.1f}%")
    c6.metric("On-time", f"{m['ontime']:.1f}%")
    if not selected.empty:
        left,right=st.columns(2)
        with left:
            by_week=selected.groupby("week_num").agg(orders=("order_id","count"),gmv=("gmv","sum")).reset_index()
            st.plotly_chart(px.line(by_week,x="week_num",y="orders",markers=True,title="Delivered orders by dataset week"),use_container_width=True)
        with right:
            by_city=selected.groupby("city_norm").agg(orders=("order_id","count"),gmv=("gmv","sum")).reset_index()
            st.plotly_chart(px.bar(by_city,x="city_norm",y="gmv",title="GMV by city"),use_container_width=True)
        st.subheader("Order-level drill-down")
        st.dataframe(selected[["order_id","customer_id","city_norm","dt","hour_band","gmv","discount","delivery_fee","refund_gmv","variable_cm","experiment_group","on_time"]]
                     .sort_values("dt",ascending=False),use_container_width=True,height=360)
    else:
        st.info("No orders match the current filters.")

with tab_economics:
    st.subheader("Contribution margin by city and hour band")
    st.caption("Net revenue = 22% × (GMV − discount) + delivery fee. Variable CM subtracts rider and ₹7 packaging. Shared night store costs are allocated by selected group share and include zero-order store-nights.")
    econ_rows=[]
    for city in city_filter:
        city_scope=scope[scope.city_norm.eq(city)]
        city_night_all=city_scope[city_scope.is_night]
        city_night_sel=city_night_all[city_night_all.experiment_group.isin(group_filter)]
        share=len(city_night_sel)/len(city_night_all) if len(city_night_all) else 0
        city_calendar=cal[cal.city.eq(city)]
        fixed_city=float(city_calendar.night_store_cost_inr.sum())*share if "00-03 Night" in band_filter else 0
        for band in band_filter:
            part=selected[(selected.city_norm==city)&(selected.hour_band==band)]
            fixed=fixed_city if band=="00-03 Night" else 0
            econ_rows.append({"City":city,"Hour band":band,"Orders":len(part),
                              "Night store cost allocated (₹)":fixed,
                              "CM / order (₹)":(part.variable_cm.sum()-fixed)/len(part) if len(part) else None})
    econ=pd.DataFrame(econ_rows)
    st.dataframe(econ,use_container_width=True)
    if not econ.empty:
        st.plotly_chart(px.bar(econ,x="Hour band",y="CM / order (₹)",color="City",barmode="group",
                               title="Contribution margin per order by city and hour band"),use_container_width=True)

with tab_experiment:
    st.subheader("Free delivery vs control")
    e=experiment.groupby("experiment_group").agg(
        assigned_users=("customer_id","count"),
        converters=("night_conversion","sum"),
        conversion=("night_conversion","mean"),
        night_orders=("night_orders","sum"),
        orders_per_user=("night_orders","mean"),
        margin_per_user=("night_variable_margin","mean")
    ).reset_index()
    st.dataframe(e,use_container_width=True)
    st.plotly_chart(px.line(weekly,x="week_from_launch",y="lift_pct",markers=True,
                            title="Relative night-order lift by week"),use_container_width=True)
    st.dataframe(forecast,use_container_width=True)
    st.caption("Inference: conversion and AOV are not statistically significant; order frequency is higher in free delivery, while variable margin per assigned user is lower. See the PDF report for bootstrap CIs, p-values and randomization checks.")

with tab_quality:
    st.subheader("Cleaning audit")
    st.json(quality)
    st.caption("UTC timestamps were parsed as mixed formats and shifted to IST. 17,710 UTC rows would have changed night/day classification if treated as IST without conversion.")

with tab_ask:
    st.subheader("Ask the data")
    st.caption("A deterministic demo using precomputed metrics (no external LLM or API key).")
    question=st.text_input("Ask a question",placeholder="e.g. Which city has the worst night margin?")
    if question:
        q=question.lower()
        if "hyderabad" in q or "worst city" in q or "most negative" in q:
            st.write("Hyderabad has the most negative night contribution margin: **−₹52.14 per night order**.")
        elif "night margin" in q or "night contribution" in q:
            st.write("Fully loaded night contribution margin is **−₹21.52 per delivered night order**.")
        elif "day margin" in q:
            st.write("Day contribution margin is **₹97.17 per delivered order**.")
        elif "repeat" in q:
            st.write("Night repeat rate is **85.72%**.")
        elif "free delivery" in q or "experiment" in q or "lift" in q:
            st.write("Free delivery produced **0.7467** night orders per assigned user vs **0.6501** in control, a **14.85%** lift. Variable margin per assigned user fell by ₹12.48.")
        elif "on time" in q or "ontime" in q:
            st.write("On-time delivery was **80.31%** at night and **66.58%** during the day.")
        elif "night share" in q or "share" in q:
            st.write("Night orders were **16.89%** of delivered orders since launch.")
        else:
            st.info("Try asking about night margin, day margin, Hyderabad, repeat rate, experiment lift, on-time delivery or night share.")
