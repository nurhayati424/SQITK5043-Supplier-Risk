"""Supplier Risk Intelligence • Version 2
Run from PowerShell with python -m streamlit run app.py
Keep this script beside supplier.db. It never changes the database.
"""
from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone
from urllib.request import urlopen
from urllib.parse import urlencode
from io import BytesIO
import json
import os
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Supplier Intelligence | FY25/26", layout="wide")
BASE = Path(__file__).resolve().parent
DB = BASE / "supplier.db"
MONTHS = pd.date_range("2025-10-01", periods=12, freq="MS")
TEAL, NAVY, RED = "#078678", "#315994", "#C04C39"
COLORS = {"High": RED, "Medium": "#D59A29", "Low": TEAL}
st.markdown("""<style>
.block-container {padding-top:3.2rem;max-width:1450px}
[data-testid="stMetric"] {border:1px solid #8497a84d;border-radius:12px;
padding:13px 16px;border-top:3px solid #078678}
[data-testid="stMetricValue"] {font-size:1.55rem}
h1,h2,h3 {letter-spacing:-.025em}
</style>""", unsafe_allow_html=True)


# 1. Read the results already calculated by risk_model.py.
# The timestamp changes when the database is rebuilt, so the cache refreshes.
@st.cache_data
def read_tables(modified):
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as con:
        tables = set(pd.read_sql("SELECT name FROM sqlite_master WHERE type='table'", con).name)
        def read(name):
            return pd.read_sql(f'SELECT * FROM "{name}"', con)
        risk = read("risk_results") if "risk_results" in tables else pd.DataFrame()
        origin = "SQLite • risk_results"
        if not {"wsm_rank", "capped_wsm_rank", "primary_risk_driver", "eligible"} <= set(risk):
            files = [p for folder in [BASE, BASE/"output", BASE/"outputs", BASE/"results"]
                     for p in folder.glob("Supplier_Risk_Results*.xlsx")]
            if not files:
                raise ValueError("Run risk_model.py or place Supplier_Risk_Results.xlsx beside app.py.")
            file = max(files, key=lambda p: p.stat().st_mtime)
            risk = pd.read_excel(file, sheet_name="All Suppliers")
            origin = "Excel fallback • " + file.name
        data = {name: read(name) for name in [
            "historical_ppv", "supplier_quality", "supplier_master",
            "supplier_otd", "item_supplier_master", "invalid_quality"] if name in tables}
    return risk, data, origin


def cards(pairs):
    for col, (label, value) in zip(st.columns(len(pairs)), pairs):
        col.metric(label, value)


def chart(fig, height=330):
    fig.update_layout(height=height, margin=dict(t=15, b=15, l=10, r=10),
                      legend=dict(orientation="h", y=-0.22), font_size=13)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def table(frame, filename=None):
    st.dataframe(frame.round(3), hide_index=True, width="stretch")
    if filename:
        st.download_button("Download table · CSV", frame.to_csv(index=False).encode("utf-8-sig"),
                           filename, "text/csv", key=filename)


# Handle Excel text months such as Apr-26 and SQLite ISO timestamps.
def month_start(values):
    text = values.astype("string").str.strip()
    dates = pd.to_datetime(text, format="%b-%y", errors="coerce")
    dates = dates.fillna(pd.to_datetime(text, format="mixed", errors="coerce"))
    return dates.dt.to_period("M").dt.to_timestamp()


if not DB.is_file():
    st.error("Place app.py beside supplier.db. Run data_cleaning.py and then risk_model.py first.")
    st.stop()
try:
    risk, data, origin = read_tables(DB.stat().st_mtime_ns)
    ppv = data["historical_ppv"].copy()
    ppv["month"] = month_start(ppv.report_month)
    ppv["ppv_amount"] = pd.to_numeric(ppv.ppv_amount, errors="coerce")
    ppv["commodity_flag"] = ppv.commodity_flag.astype("string").str.strip()
    excluded = (~ppv.month.isin(MONTHS) | ppv.ppv_amount.isna()).sum()
    ppv = ppv[ppv.month.isin(MONTHS) & ppv.ppv_amount.notna()].copy()
    if ppv.empty:
        raise ValueError("Check historical_ppv.report_month and ppv_amount for Oct 2025 to Sep 2026.")
    if risk.supplier_id.duplicated().any():
        raise ValueError("Expected one risk_results row per supplier. Check the category join.")
    ranked = risk[risk.wsm_rank.notna()].sort_values("wsm_rank").copy()
    if ranked.empty:
        raise ValueError("Run risk_model.py to generate the supplier ranks.")
    otd, quality = data["supplier_otd"], data["supplier_quality"]
except Exception as error:
    st.error(f"Could not load the project. Check supplier.db and the result workbook. {error}")
    st.stop()

with st.sidebar:
    st.caption("PROCUREMENT    /    FY 25–26")
    st.title("Supplier risk")
    page = st.radio("Workspace", ["Overview", "Supplier analysis", "PPV & markets", "Data & methods"])
    st.divider()
    st.caption("01 Oct 2025 – 30 Sep 2026  ·  Single division")
    st.caption(origin)
    if st.button("Reload local data"):
        read_tables.clear()
        st.rerun()
    st.caption("V2   /   Internal analysis • Masked IDs")

st.caption("SUPPLIER RISK INTELLIGENCE     /     FY 2025–26")
if excluded:
    st.warning(f"{excluded} PPV rows excluded for invalid amounts or dates outside the fiscal year.")
if origin.startswith("Excel"):
    st.warning("Using the latest local results workbook. Check that it matches the database run.")

actions = {"Delivery": "Review late orders and agree a recovery schedule.",
           "Quality": "Verify defect records and request a corrective action plan.",
           "Lead Time": "Check long-lead items and discuss earlier order releases.",
           "MOQ": "Review minimum order quantities against prior consumption."}

# 2. Portfolio indicators use sums, so small suppliers do not dominate the rates.
if page == "Overview":
    st.title("Procurement overview")
    deliveries = otd.total_deliveries.sum()
    late = otd.late_deliveries.sum()

    cards([("Suppliers", len(risk)), ("Ranked", len(ranked)),
           ("High priority", int((ranked.risk_level == "High").sum())),
           ("On time", f"{1-late/deliveries:.2%}" if deliveries else "—"),
           ("Net PPV · MYR", f"{ppv.ppv_amount.sum()/1e6:,.2f}M")])
    st.caption(f"{late:,.0f} late deliveries out of {deliveries:,.0f}  ·  "
               f"{len(risk)-len(ranked)} suppliers have incomplete indicators. Positive PPV is unfavourable.")
    left, right = st.columns([2, 3])
    with left:
        st.subheader("Priority mix")
        counts = ranked.risk_level.value_counts().reset_index()
        chart(px.pie(counts, names="risk_level", values="count", hole=.62,
                     color="risk_level", color_discrete_map=COLORS).update_traces(textinfo="label+value"))
    with right:
        st.subheader("First 10 suppliers to review")
        chart(px.bar(ranked.head(10).iloc[::-1], x="wsm_score", y="supplier_id",
                     orientation="h", color_discrete_sequence=[NAVY],
                     hover_data=["primary_risk_driver"], labels={"supplier_id":"","wsm_score":"Weighted risk points"}))
    st.subheader("Monthly performance")
    a, b = st.columns(2)
    with a:
        m = otd.groupby("fiscal_month")[["total_deliveries","late_deliveries"]].sum()
        m.index = pd.to_numeric(m.index, errors="coerce")
        m = m.reindex(range(1,13))
        m["month"] = MONTHS
        m["OTD %"] = 100*(1-m.late_deliveries/m.total_deliveries)
        chart(px.line(m, x="month", y="OTD %", markers=True, color_discrete_sequence=[TEAL])
              .update_xaxes(title="", tickformat="%b"), 235)
    with b:
        q = quality.groupby(month_start(quality.report_month))[["defective_qty","received_qty"]].sum().reindex(MONTHS)
        q["Defect %"] = 100*q.defective_qty/q.received_qty
        chart(px.line(q, x=q.index, y="Defect %", markers=True, color_discrete_sequence=[RED])
              .update_xaxes(title="", tickformat="%b"), 235)
    st.subheader("High priority follow-up")
    high = ranked.loc[ranked.risk_level=="High", ["supplier_id","wsm_rank","primary_risk_driver","net_ppv"]].copy()
    high["Suggested review"] = high.primary_risk_driver.map(actions)
    table(high, "priority_review.csv")

# 3. Use saved scenarios to keep results consistent with the group report.
elif page == "Supplier analysis":
    st.title("Supplier analysis")
    scenarios = {"Baseline": "wsm_rank", "Delivery focus": "delivery_focus_rank",
                 "Quality focus": "quality_focus_rank", "Equal weights": "equal_weights_rank",
                 "Capped outliers": "capped_wsm_rank", "TOPSIS": "topsis_rank"}
    a,b = st.columns(2)
    scenario = a.selectbox("Compare ranking with", list(scenarios), index=1)
    tier = b.selectbox("Baseline priority", ["All","High","Medium","Low"])
    subset = ranked.copy() if tier=="All" else ranked[ranked.risk_level==tier].copy()
    subset["Selected rank"] = subset[scenarios[scenario]]
    subset["Places up"] = subset.wsm_rank - subset["Selected rank"]
    subset = subset.sort_values("Selected rank")
    if subset.empty:
        st.info("No suppliers in this group.")
        st.stop()
    supplier = st.selectbox("Inspect supplier", subset.sort_values("wsm_rank").supplier_id.tolist())
    row = subset[subset.supplier_id==supplier].iloc[0]
    cards([("Baseline rank", int(row.wsm_rank)), ("Selected rank", int(row["Selected rank"])),
           ("Baseline priority",row.risk_level), ("Main driver",row.primary_risk_driver)])
    st.info(actions.get(row.primary_risk_driver,"Review the supplier profile."))
    a,b = st.columns(2)
    with a:
        st.subheader("Baseline score breakdown")
        labels = ["Delivery","Quality","Lead Time","MOQ"]
        points = [row[x.lower().replace(" ","_")+"_risk_contribution"] for x in labels]
        chart(px.bar(x=points, y=labels, orientation="h", labels={"x":"Weighted points","y":""},
                     color_discrete_sequence=[TEAL]),260)
    with b:
        st.subheader("Rank by scenario")
        chart(px.bar(x=[row[v] for v in scenarios.values()], y=list(scenarios), orientation="h",
                     labels={"x":"Rank • 1 is highest priority","y":""},color_discrete_sequence=[NAVY]),260)
    cards([("OTD",f"{row.otd_pct:.2f}%"),("Defect rate",f"{row.quality_risk:.3f}%"),
           ("Mean lead time",f"{row.lead_time_risk:.1f} days"),("MOQ · months",f"{row.moq_risk:.3f}")])
    st.subheader("Rank comparison")
    st.caption("Positive places up means higher review priority. Filters preserve portfolio ranks and baseline tiers.")
    table(subset[["supplier_id","risk_level","wsm_rank","Selected rank","Places up","primary_risk_driver","net_ppv"]],
          "rank_comparison.csv")
    with st.expander("Inspect this supplier’s items"):
        items = data["item_supplier_master"]
        table(items.loc[items.supplier_id==supplier,["item_id","lead_time_days","moq","annual_demand"]])

# 4. September 2025 provides the prior month for October's percentage change.
# IMF Primary Commodity Prices via Federal Reserve Bank of St. Louis, FRED.
# https://fred.stlouisfed.org/data/PCOPPUSDM and /data/PTINUSDM
# Monthly USD per metric ton, rounded to cents. Snapshot through September 2026.
SERIES = {"Wire, Copper": ("Copper","PCOPPUSDM"), "Metal (Tin)": ("Tin","PTINUSDM")}
SNAPSHOT = {
    "PCOPPUSDM": [9994.77,10739.92,10812.03,11790.96,12986.61,12951.35,12528.71,
                  12890.69,13512.16,13552.04,13542.82,14331.26,14473.06],
    "PTINUSDM": [34528.06,36011.93,36963.22,41402.91,49133.78,48694.34,47323.68,
                 48566.26,53238.40,53036.55,52882.00,55360.31,53714.40]}
WINDOW = pd.date_range("2025-09-01", periods=13, freq="MS")


def fetch_market(code):
    """Only the public series code, date range and optional FRED credential leave the app."""
    key = os.getenv("FRED_API_KEY","").strip()
    if key:
        params = urlencode(dict(series_id=code, api_key=key, file_type="json",
                                observation_start="2025-09-01", observation_end="2026-09-30"))
        url = "https://api.stlouisfed.org/fred/series/observations?" + params
        with urlopen(url, timeout=10) as response:
            frame = pd.DataFrame(json.load(response)["observations"])
        dates, values = frame.date, frame.value
        source = "FRED JSON API"
    else:
        url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + code
        with urlopen(url, timeout=10) as response:
            frame = pd.read_csv(BytesIO(response.read()))
        dates, values = frame.iloc[:,0], frame[code]
        source = "FRED CSV download"
    prices = pd.Series(pd.to_numeric(values, errors="coerce").to_numpy(),
                       index=pd.to_datetime(dates)).reindex(WINDOW)
    if not ((prices > 0) & (prices < float("inf"))).all():
        raise ValueError("Incomplete market series")
    stamp = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
    return prices, f"{source} · retrieved {stamp}"


if page == "PPV & markets":
    st.title("PPV & commodity markets")
    st.caption("Positive = unfavourable  /  Negative = favourable  ·  All purchase price variance in MYR")
    groups = sorted(ppv.commodity_flag.dropna().unique(), key=lambda v:(v!="Wire, Copper",v))
    group = st.selectbox("Commodity flag", groups)
    part = ppv[ppv.commodity_flag==group]
    value = part.ppv_amount
    cards([("Postings",f"{len(part):,}"),("Unfavourable",f"{value.clip(lower=0).sum():,.0f}"),
           ("Favourable",f"{value.clip(upper=0).sum():,.0f}"),("Net PPV",f"{value.sum():,.0f}")])
    monthly = part.groupby("month").ppv_amount.sum().reindex(MONTHS).to_frame("Net PPV (MYR)")
    monthly.index.name = "Month"
    monthly["PPV change (MYR)"] = monthly["Net PPV (MYR)"].diff()
    if group in SERIES:
        metal, code = SERIES[group]
        st.subheader(f"{metal} benchmark and monthly PPV")
        st.caption(f"[IMF via FRED · {code}](https://fred.stlouisfed.org/series/{code})  ·  "
                   "Monthly average USD per metric ton. The fiscal window stays fixed on refresh.")
        if st.button("Refresh market data", type="primary"):
            try:
                with st.spinner("Checking FRED…"):
                    st.session_state[code] = fetch_market(code)
            except Exception:
                # Never display request URLs containing a private API key.
                st.warning("Refresh failed or returned incomplete data. Keeping the last available series.")
        prices, source = st.session_state.get(code, (pd.Series(SNAPSHOT[code],index=WINDOW),
                                                     "Offline snapshot · Sep 2025 – Sep 2026"))
        st.caption(source + ("  /  Refresh via JSON API" if os.getenv("FRED_API_KEY") else "  /  Refresh via public CSV"))
        monthly["USD / metric ton"] = prices
        monthly["Market change %"] = prices.pct_change(fill_method=None)*100
        chart(px.line(monthly, x=monthly.index, y="USD / metric ton", markers=True,
                      color_discrete_sequence=[NAVY]).update_xaxes(title="",tickformat="%b",dtick="M1"),235)
    else:
        st.info("Internal PPV only. No direct benchmark configured for this category.")
    bars = px.bar(monthly,x=monthly.index,y="Net PPV (MYR)")
    bars.update_traces(marker_color=[RED if v>0 else TEAL for v in monthly["Net PPV (MYR)"]])
    chart(bars.update_xaxes(title="",tickformat="%b",dtick="M1"),245)
    st.caption("A blank month means no postings. Changes compare consecutive calendar months.")
    if group in SERIES:
        flag = (monthly["Market change %"]<=0) & (monthly["PPV change (MYR)"]>0) & (monthly["Net PPV (MYR)"]>0)
        if flag.any():
            st.warning("Review " + ", ".join(monthly.index[flag].strftime("%b %Y")) +
                       " — unfavourable net PPV increased while the benchmark was flat or falling.")
        st.write("Check order volumes, exchange rates, contract pricing lags and product mix. "
                 "PPV measures total variance in MYR, while the benchmark measures raw metal in USD per ton. "
                 "These movements alone cannot establish overcharging or savings.")
    table(monthly.rename(index=lambda d:d.strftime("%Y-%m")).reset_index(), "monthly_review.csv")
    st.subheader("Which suppliers should we review?")
    period = st.selectbox("Posting period", ["Full year"]+list(MONTHS.strftime("%b %Y")))
    detail = part if period=="Full year" else part[part.month.dt.strftime("%b %Y")==period]
    totals = detail.groupby("supplier_id",as_index=False).ppv_amount.sum()
    joined = totals.merge(risk[["supplier_id","risk_level","wsm_score","primary_risk_driver"]],
                          how="left",on="supplier_id",validate="one_to_one")
    plot = joined.dropna(subset=["wsm_score"])
    if not plot.empty:
        chart(px.scatter(plot,x="wsm_score", y="ppv_amount",color="risk_level",hover_name="supplier_id",
                         color_discrete_map=COLORS,labels={"wsm_score":"Annual operational risk points",
                         "ppv_amount":"Selected PPV (MYR)","risk_level":"Priority"})
              .update_traces(marker_size=12).add_hline(y=0,line_dash="dot"))
    st.caption("Unranked suppliers appear only in the table. Annual risk scores stay fixed when you filter PPV.")
    table(joined.sort_values("ppv_amount",ascending=False), "supplier_ppv.csv")

elif page == "Data & methods":
    st.title("Data quality & methods")
    master = data["supplier_master"]
    missing = risk[~risk.supplier_id.isin(master.supplier_id)]
    invalid = data.get("invalid_quality",pd.DataFrame())
    cards([("Master IDs",master.supplier_id.nunique()),("Missing from master",len(missing)),
           ("Unranked",len(risk)-len(ranked)),("Quality exclusions",len(invalid) if "invalid_quality" in data else "—")])
    st.subheader("Model checks")
    # Pearson correlation of two rank columns gives rank agreement for these ordinal rankings.
    for col,label in [("topsis_rank","TOPSIS"),("capped_wsm_rank","Capped WSM")]:
        corr = ranked.wsm_rank.rank().corr(ranked[col].rank())
        st.write(f"Baseline vs {label} · Spearman rank correlation **{corr:.4f}**")
    st.write("The weighted sum model (WSM) combines scaled delivery, quality, lead time and MOQ risk. "
             "Rank 1 has the highest priority. TOPSIS compares distances to ideal profiles. "
             "Closer agreement to +1 means more similar ordering. It does not validate future performance.")
    st.write("Only suppliers with four indicators are scored. High priority represents roughly the top fifth "
             "of eligible suppliers. PPV and market prices are separate commercial indicators. "
             "MOQ months = 12 × MOQ ÷ prior-year consumption, averaged over items with positive consumption. Fiscal month 1 is October.")
    st.caption("Scores, tiers and scenarios come from risk_model.py. All source tables are assumed to cover the same division and fiscal year.")
    st.subheader("Records to investigate")
    with st.expander("Missing from supplier master", expanded=True):
        table(missing[["supplier_id","available_criteria","risk_level"]])
    with st.expander("Excluded quality rows"):
        if "invalid_quality" in data:
            table(invalid)
        else:
            st.info("Audit table unavailable.")
    with st.expander("Incomplete indicators"):
        table(risk.loc[risk.wsm_rank.isna(),["supplier_id","late_deliveries","delivery_risk","quality_risk","lead_time_risk","moq_risk"]],
              "missing_indicators.csv")
    with st.expander("Source checks"):
        st.write(f"{(master.supplier_id.value_counts()>1).sum()} suppliers have several master rows. "
                 "Check category assignments before joining.")
        st.write(f"{len(ppv):,} PPV postings included. {ppv.duplicated().sum()} potential repeated rows retained for review.")
        st.write(f"{(data['item_supplier_master'].annual_demand==0).sum()} items have zero prior consumption.")
