"""Japan Economy Monitor - Streamlit dashboard.

Data come from primary sources (BoJ, MOF, U.S. Treasury, OECD compiling
Japanese national statistics). See refresh.py and pipeline/sources.py.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import refresh
from pipeline.sources import BOJ_CREDIT

DATA = Path(__file__).parent / "data"
STALE_HOURS = 12          # app refreshes itself if the snapshot is older than this
DISPLAY_TZ = ZoneInfo("America/Chicago")

# Palette (validated reference categorical slots 1-2 + neutral reference ink)
C1, C2, REF, GRID = "#257de0", "#f47230", "#8a8a8a", "rgba(128,128,128,0.18)"

st.set_page_config(page_title="Japan Economy Monitor", page_icon="🇯🇵", layout="wide")


# ---------------------------------------------------------------------------
# Data loading & refresh
# ---------------------------------------------------------------------------
def read_meta() -> dict:
    p = DATA / "metadata.json"
    return json.loads(p.read_text()) if p.exists() else {"series": {}}


def snapshot_age_hours(meta: dict) -> float:
    ts = meta.get("last_successful_refresh_utc")
    if not ts:
        return float("inf")
    return (datetime.now(timezone.utc) - datetime.fromisoformat(ts)).total_seconds() / 3600


@st.cache_data(ttl=60 * 60, show_spinner=False)
def load(name: str, _stamp: str) -> pd.DataFrame:
    p = DATA / f"{name}.csv"
    if not p.exists():
        return pd.DataFrame(columns=["date", "value"])
    return pd.read_csv(p, parse_dates=["date"])


meta = read_meta()
if snapshot_age_hours(meta) > STALE_HOURS and "auto_refreshed" not in st.session_state:
    st.session_state["auto_refreshed"] = True
    with st.spinner("Data snapshot is stale - pulling the latest releases from source..."):
        refresh.run()
    meta = read_meta()

stamp = meta.get("last_successful_refresh_utc", "none")


def fmt_ts(iso: str | None) -> str:
    if not iso:
        return "never"
    t = datetime.fromisoformat(iso)
    return f"{t.astimezone(DISPLAY_TZ):%b %d, %Y %H:%M %Z} ({t:%H:%M} UTC)"


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Controls")
    start_year = st.slider("Chart start year", 2005, 2025, 2012,
                           help="Full sample begins January 2005.")
    if st.button("Refresh data now", type="primary", width="stretch"):
        with st.spinner("Downloading from BoJ, MOF, U.S. Treasury and OECD..."):
            result = refresh.run()
        st.cache_data.clear()
        st.success(f"{result['ok']} series refreshed, {result['failed']} failed.")
        st.rerun()
    st.divider()
    st.markdown("**Refresh schedule**  \nGitHub Actions runs `refresh.py` twice daily "
                "(01:30 and 13:30 UTC). The app also re-pulls on load when its snapshot "
                f"is older than {STALE_HOURS} h.")
    log_path = DATA / "refresh_log.csv"
    if log_path.exists():
        with st.expander("Refresh log (latest run)"):
            log = pd.read_csv(log_path)
            last_run = log[log["run_started_utc"] == log["run_started_utc"].max()]
            st.dataframe(last_run[["series", "status", "latest_observation", "message"]],
                         hide_index=True, width="stretch")
    st.divider()
    st.caption(BOJ_CREDIT)

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("Japan Economy Monitor")
st.markdown(
    "**Question:** Is Japan's economy strong enough - with inflation sustainably near 2% - for the "
    "Bank of Japan to keep normalising policy, and how is that showing up in rate differentials and the yen?"
)
c1, c2 = st.columns(2)
c1.info(f"**Last successful data refresh:** {fmt_ts(meta.get('last_successful_refresh_utc'))}")
if not meta.get("last_attempt_ok", True):
    c2.warning(f"Last attempt ({fmt_ts(meta.get('last_attempt_utc'))}) had failures; "
               "affected series show their previous values. See the refresh log in the sidebar.")
else:
    c2.success(f"Last refresh attempt: {fmt_ts(meta.get('last_attempt_utc'))} - all series OK")

gdp = load("gdp", stamp)
cpi = load("cpi", stamp)
une = load("unemployment", stamp)
ip = load("industrial_production", stamp)
call = load("call_rate", stamp)
target = load("policy_target", stamp)
spread = load("yield_differential", stamp)
fx = load("usdjpy", stamp)

if gdp.empty and fx.empty:
    st.error("No data yet. Click **Refresh data now** in the sidebar.")
    st.stop()


def latest(df, col="value"):
    d = df.dropna(subset=[col])
    return d.iloc[-1] if not d.empty else None


def delta(df, col="value", lag=1):
    d = df.dropna(subset=[col])
    return d[col].iloc[-1] - d[col].iloc[-1 - lag] if len(d) > lag else None


# KPI strip
k = st.columns(7)
specs = [
    ("Real GDP (q/q saar)", gdp, "value", "%", "Q"),
    ("CPI inflation (y/y)", cpi, "value", "%", "M"),
    ("Unemployment", une, "value", "%", "M"),
    ("Industrial prod.", ip, "value", "", "M"),
    ("Call rate", call, "value", "%", "D"),
    ("UST-JGB 10y", spread, "value", " pp", "D"),
    ("USD/JPY", fx, "value", "", "D"),
]
for col, (label, df, c, unit, freq) in zip(k, specs):
    row = latest(df, c)
    if row is None:
        col.metric(label, "n/a")
        continue
    d = delta(df, c)
    when = row["date"].strftime("%Y-Q") + str((row["date"].month - 1) // 3 + 1) if freq == "Q" else (
        row["date"].strftime("%b %Y") if freq == "M" else row["date"].strftime("%b %d, %Y"))
    col.metric(label, f"{row[c]:.2f}{unit}", None if d is None else f"{d:+.2f}",
               delta_color="off", help=f"Latest observation: {when}")

st.caption("KPI deltas are changes versus the previous observation. Hover a metric for its date.")


# ---------------------------------------------------------------------------
# Chart helpers
# ---------------------------------------------------------------------------
def base_layout(fig: go.Figure, ytitle: str, height=340):
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        yaxis=dict(title=ytitle, gridcolor=GRID, zerolinecolor=REF),
        xaxis=dict(gridcolor="rgba(0,0,0,0)", showspikes=True, spikethickness=1, spikedash="dot"),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def clip(df):
    return df[df["date"] >= f"{start_year}-01-01"]


def meta_table(units, freq, source, latest_obs, notes, transform="None"):
    st.markdown(
        f"<div style='font-size:0.82rem;line-height:1.45;opacity:0.85'>"
        f"<b>Units:</b> {units} &nbsp;|&nbsp; <b>Frequency:</b> {freq} &nbsp;|&nbsp; "
        f"<b>Latest observation:</b> {latest_obs}<br>"
        f"<b>Source:</b> {source}<br><b>Transformation:</b> {transform}<br>{notes}</div>",
        unsafe_allow_html=True,
    )


def lo(df, fmt="%b %d, %Y", col="value"):
    r = latest(df, col)
    return "n/a" if r is None else r["date"].strftime(fmt)


def quarter_label(df):
    r = latest(df)
    return "n/a" if r is None else f"{r['date'].year} Q{(r['date'].month - 1) // 3 + 1}"


tab_macro, tab_policy, tab_data = st.tabs(["Real economy", "Policy, rates & the yen", "Data tables"])

# ---------------------------------------------------------------------------
# Real economy
# ---------------------------------------------------------------------------
with tab_macro:
    a, b = st.columns(2)
    with a:
        st.subheader("1. Real GDP growth")
        d = clip(gdp)
        fig = go.Figure()
        fig.add_bar(x=d["date"], y=d["qoq_saar"], name="q/q, seasonally adj. annualised rate",
                    marker_color=C1, marker_line_width=0,
                    hovertemplate="%{y:.1f}%<extra>q/q saar</extra>")
        fig.add_scatter(x=d["date"], y=d["yoy"], name="y/y", mode="lines",
                        line=dict(color=C2, width=2), hovertemplate="%{y:.1f}%<extra>y/y</extra>")
        fig.add_hline(y=0, line_color=REF, line_width=1)
        st.plotly_chart(base_layout(fig, "percent"), width="stretch")
        meta_table("Percent", "Quarterly", "Cabinet Office (ESRI) Quarterly GDP Estimates, via OECD Quarterly "
                   "National Accounts API (Japan, real GDP, chain-linked volume, seasonally adjusted)",
                   quarter_label(gdp),
                   "Bars plot the quarter's start date. Japan headlines the annualised figure.",
                   "OECD supplies q/q % change (G1) and y/y % change (GY). Annualised rate computed here as "
                   "((1 + q/q/100)^4 - 1) x 100.")
    with b:
        st.subheader("2. CPI inflation")
        d = clip(cpi)
        fig = go.Figure()
        fig.add_scatter(x=d["date"], y=d["value"], name="Headline CPI, y/y", mode="lines",
                        line=dict(color=C1, width=2), hovertemplate="%{y:.1f}%<extra></extra>")
        fig.add_hline(y=2, line_color=REF, line_dash="dash", line_width=1,
                      annotation_text="BoJ 2% target", annotation_position="top left")
        fig.add_hline(y=0, line_color=REF, line_width=1)
        st.plotly_chart(base_layout(fig, "percent, y/y"), width="stretch")
        meta_table("Percent change from a year earlier", "Monthly",
                   "Statistics Bureau of Japan (MIC) Consumer Price Index, all items, national, via OECD "
                   "Prices API (COICOP 2018)", lo(cpi, "%B %Y"),
                   "Not seasonally adjusted (y/y comparison removes seasonality). Includes the 2014 and "
                   "2019 consumption-tax increases.",
                   "Index level (2015=100) downloaded; y/y computed here as (CPI_t / CPI_t-12 - 1) x 100.")
    a, b = st.columns(2)
    with a:
        st.subheader("3. Unemployment rate")
        d = clip(une)
        fig = go.Figure()
        fig.add_scatter(x=d["date"], y=d["value"], name="Unemployment rate", mode="lines",
                        line=dict(color=C1, width=2), hovertemplate="%{y:.1f}%<extra></extra>")
        st.plotly_chart(base_layout(fig, "percent of labour force"), width="stretch")
        meta_table("Percent of labour force, age 15+", "Monthly",
                   "Statistics Bureau of Japan (MIC) Labour Force Survey, via OECD Infra-annual Labour "
                   "Statistics API", lo(une, "%B %Y"), "Seasonally adjusted.")
    with b:
        st.subheader("4. Industrial production")
        d = clip(ip)
        fig = go.Figure()
        fig.add_scatter(x=d["date"], y=d["value"], name="Monthly index", mode="lines",
                        line=dict(color=C1, width=1.5), opacity=0.6,
                        hovertemplate="%{y:.1f}<extra>index</extra>")
        fig.add_scatter(x=d["date"], y=d["ma3"], name="3-month average", mode="lines",
                        line=dict(color=C2, width=2), hovertemplate="%{y:.1f}<extra>3m avg</extra>")
        fig.add_hline(y=100, line_color=REF, line_dash="dot", line_width=1)
        st.plotly_chart(base_layout(fig, "index, 2015 = 100"), width="stretch")
        meta_table("Index, 2015 = 100", "Monthly",
                   "METI Indices of Industrial Production (mining & manufacturing), via OECD Short-term "
                   "Economic Statistics API (industry excl. construction)", lo(ip, "%B %Y"),
                   "Seasonally and calendar adjusted. METI publishes on a 2020=100 base; the OECD rebases to "
                   "2015=100, which changes the level but not growth rates.",
                   "3-month trailing moving average computed here.")

# ---------------------------------------------------------------------------
# Policy, rates & the yen
# ---------------------------------------------------------------------------
with tab_policy:
    st.subheader("5. Bank of Japan policy rate")
    d, t = clip(call), clip(target)
    fig = go.Figure()
    fig.add_scatter(x=t["date"], y=t["value"], name="Policy-rate guideline (target)", mode="lines",
                    line=dict(color=C2, width=2, shape="hv"), connectgaps=False,
                    hovertemplate="%{y:.2f}%<extra>target</extra>")
    fig.add_scatter(x=d["date"], y=d["value"], name="Uncollateralised overnight call rate (actual)",
                    mode="lines", line=dict(color=C1, width=1.5),
                    hovertemplate="%{y:.3f}%<extra>call rate</extra>")
    fig.add_hline(y=0, line_color=REF, line_width=1)
    st.plotly_chart(base_layout(fig, "percent per annum", 360), width="stretch")
    meta_table("Percent per annum", "Daily (business days)",
               "Bank of Japan Time-Series Data Search API, series FM01 STRDCLUCON (call rate, daily average). "
               "Target line from BoJ Statements on Monetary Policy (data/boj_policy_decisions.csv).",
               lo(call),
               "Gap in the target line = no interest-rate target (QE 2001-06, QQE monetary-base targeting "
               "2013-16). Ranges (0-0.1%) are plotted at their midpoint; 2016-24 shows the -0.1% rate on "
               "policy-rate balances. The target table is updated by hand after each BoJ meeting; the "
               "dashboard warns if the actual rate drifts away from it.")
    r_call, r_tgt = latest(call), latest(target)
    if r_call is not None and r_tgt is not None and abs(r_call["value"] - r_tgt["value"]) > 0.15:
        st.warning(f"Call rate ({r_call['value']:.3f}%) differs from the recorded target "
                   f"({r_tgt['value']:.2f}%) by more than 15 bp - check for a new BoJ decision.")

    a, b = st.columns(2)
    with a:
        st.subheader("6. US-Japan 10-year yield differential")
        d = clip(spread)
        fig = go.Figure()
        fig.add_scatter(x=d["date"], y=d["value"], name="UST 10y minus JGB 10y", mode="lines",
                        line=dict(color=C1, width=2), fill="tozeroy", fillcolor="rgba(37,125,224,0.10)",
                        hovertemplate="%{y:.2f} pp<extra></extra>")
        st.plotly_chart(base_layout(fig, "percentage points"), width="stretch")
        with st.expander("Show the two yields"):
            fig2 = go.Figure()
            fig2.add_scatter(x=d["date"], y=d["ust10"], name="US Treasury 10y", mode="lines",
                             line=dict(color=C1, width=2), hovertemplate="%{y:.2f}%<extra>UST</extra>")
            fig2.add_scatter(x=d["date"], y=d["jgb10"], name="JGB 10y", mode="lines",
                             line=dict(color=C2, width=2), hovertemplate="%{y:.2f}%<extra>JGB</extra>")
            st.plotly_chart(base_layout(fig2, "percent", 280), width="stretch")
        meta_table("Percentage points", "Daily (dates both markets report)",
                   "U.S. Treasury Daily Par Yield Curve Rates (10 Yr); Ministry of Finance Japan JGB "
                   "benchmark yields (10Y)", lo(spread),
                   "Positive = U.S. yields above Japanese. Tokyo and New York closes are ~14 h apart.",
                   "Differential computed here = UST 10y - JGB 10y, matched on calendar date.")
    with b:
        st.subheader("7. USD/JPY exchange rate")
        d = clip(fx)
        fig = go.Figure()
        fig.add_scatter(x=d["date"], y=d["value"], name="USD/JPY", mode="lines",
                        line=dict(color=C1, width=1.5), hovertemplate="¥%{y:.2f}<extra></extra>")
        st.plotly_chart(base_layout(fig, "yen per U.S. dollar"), width="stretch")
        meta_table("Yen per U.S. dollar", "Daily (Tokyo business days)",
                   "Bank of Japan Time-Series Data Search API, series FM08 FXERD04 "
                   "(USD/JPY spot rate at 17:00 JST, Tokyo market, central rate)", lo(fx),
                   "<b>Quotation convention:</b> JPY per 1 USD. A <b>higher</b> number means a "
                   "<b>weaker yen</b> / stronger dollar.")

# ---------------------------------------------------------------------------
# Data tables
# ---------------------------------------------------------------------------
with tab_data:
    st.markdown("Latest observation and refresh status for every series (from `data/metadata.json`).")
    rows = [{"series": k, **v} for k, v in meta.get("series", {}).items()]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    choice = st.selectbox("Inspect a series", ["gdp", "cpi", "unemployment", "industrial_production",
                                               "call_rate", "policy_target", "yield_differential", "usdjpy"])
    df = load(choice, stamp)
    st.dataframe(df.sort_values("date", ascending=False), hide_index=True, width="stretch")
    st.download_button("Download CSV", df.to_csv(index=False), f"{choice}.csv", "text/csv")

st.divider()
st.caption("Sources: Bank of Japan; Ministry of Finance Japan; U.S. Department of the Treasury; OECD Data Explorer "
           "(compiling Cabinet Office, Statistics Bureau of Japan/MIC and METI releases). "
           "Note: OECD-hosted series typically appear days to weeks after the Japanese agency's own release. "
           + BOJ_CREDIT)
