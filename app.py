"""
app.py
------
Streamlit dashboard: Factory-to-Customer Shipping Route Efficiency Analysis
for Nassau Candy Distributor (Real-Time Feed Enabled).
"""

import time
import streamlit as st
import pandas as pd
import plotly.express as px

from data_processing import (
    load_and_clean_data,
    compute_kpis,
    get_route_stats,
    get_state_stats,
    get_region_stats,
    get_ship_mode_stats,
)

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Nassau Candy | Shipping Route Efficiency",
    page_icon="🚚",
    layout="wide",
)


# Unified visual system
st.markdown("""<style>
.stApp {background: radial-gradient(ellipse at 85% 0%, #162b49 0%, #080f20 55%); color:#eaf2ff;}
[data-testid="stSidebar"] {background:#101b30; border-right:1px solid #29405e;}
[data-testid="stHeader"] {background:transparent;}
.block-container {padding-top:3rem; max-width:1600px;}
[data-testid="stMetric"] {background:linear-gradient(145deg,#192d46,#101b30); border:1px solid #304b66; border-top:2px solid #22d3ee; border-radius:16px; padding:18px 14px; min-height:125px; box-shadow:0 8px 24px #0003;}
[data-testid="stMetricValue"] {color:#eaf2ff; font-size:clamp(18px,2vw,30px);}
[data-testid="stMetricLabel"] {color:#b8cbe3;}
[data-testid="stPlotlyChart"] {background:#101b30; border:1px solid #263c58; border-radius:16px; padding:12px;}
.stTabs [data-baseweb="tab-list"] {gap:8px; flex-wrap:wrap; background:#101b30; border-radius:12px; padding:8px;}
.stTabs [data-baseweb="tab"] {padding:12px; border-radius:8px; color:#c5d5eb;}
.stTabs [aria-selected="true"] {background:#203c54; color:#67e8f9;}
.hero {padding:26px 30px; border:1px solid #35516f; border-radius:20px; background:linear-gradient(115deg,#14243d,#123b50); margin-bottom:24px;}
.hero h1 {font-size:clamp(25px,3vw,42px); margin:8px 0; color:#f0f7ff;}
.hero p {color:#c4d8eb; margin:0;}
.eyebrow {font-size:12px; font-weight:700; letter-spacing:3px; color:#67e8f9;}
.stDownloadButton button {border:1px solid #22d3ee; color:#a5f3fc; border-radius:10px;}
</style>""", unsafe_allow_html=True)

import plotly.io as pio
pio.templates.default = "plotly_dark"

def show_chart(fig):
    fig.update_layout(paper_bgcolor="#101b30", plot_bgcolor="#101b30",
                      font=dict(color="#dbeafe", family="Arial", size=12),
                      colorway=["#22d3ee", "#818cf8", "#34d399", "#fbbf24", "#fb7185"],
                      hoverlabel=dict(bgcolor="#203c54", font_color="#ffffff"))
    fig.update_xaxes(gridcolor="#263c58", zerolinecolor="#263c58")
    fig.update_yaxes(gridcolor="#263c58", zerolinecolor="#263c58")
    st.plotly_chart(fig, use_container_width=True, theme=None, config={"displaylogo":False})

@st.cache_data
def get_data() -> pd.DataFrame:
    return load_and_clean_data()


df_full = get_data()

# ---------------------------------------------------------------------------
# Sidebar — Global Filters & Real-Time Controls
# ---------------------------------------------------------------------------
st.sidebar.markdown("### ◈ NASSAU / INTELLIGENCE")
st.sidebar.caption("Factory-to-Customer Shipping Route Efficiency Analysis")
st.sidebar.divider()

# --- Real-Time Stream Simulation ---
st.sidebar.subheader("⚡ Live Stream Feed")
live_stream = st.sidebar.toggle("Enable Live Ingestion", value=False)
stream_speed = st.sidebar.slider("Ingestion Interval (sec)", min_value=1, max_value=5, value=2)

if live_stream:
    if "stream_cursor" not in st.session_state:
        st.session_state.stream_cursor = 1000  # Start with initial 1,000 orders

    # Ingest next batch of orders each refresh cycle
    st.session_state.stream_cursor = min(st.session_state.stream_cursor + 50, len(df_full))
    df_raw = df_full.iloc[: st.session_state.stream_cursor].copy()
    st.sidebar.success(f"Simulation active: {len(df_raw):,} / {len(df_full):,} records")
    st.sidebar.progress(len(df_raw) / len(df_full))
else:
    df_raw = df_full

st.sidebar.divider()

# Date range filter
min_date, max_date = df_raw["Order Date"].min(), df_raw["Order Date"].max()
date_range = st.sidebar.date_input(
    "Order Date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)

# Region / State selector
regions = sorted(df_raw["Region"].unique())
selected_regions = st.sidebar.multiselect("Region", regions, default=regions)

available_states = sorted(df_raw[df_raw["Region"].isin(selected_regions)]["State/Province"].unique())
selected_states = st.sidebar.multiselect("State / Province", available_states, default=available_states)

# Ship Mode filter
ship_modes = sorted(df_raw["Ship Mode"].unique())
selected_modes = st.sidebar.multiselect("Ship Mode", ship_modes, default=ship_modes)

# Lead-time threshold slider (drives Delay Frequency KPI everywhere)
lt_min, lt_max = int(df_raw["Lead_Time"].min()), int(df_raw["Lead_Time"].max())
default_threshold = int(df_raw["Lead_Time"].median())
delay_threshold = st.sidebar.slider(
    "Delay threshold (days)",
    min_value=lt_min, max_value=lt_max, value=default_threshold,
    help="Shipments with Lead Time above this value count as 'delayed'.",
)

st.sidebar.divider()
st.sidebar.caption(
    f"⚠️ Data note: Ship Date values in this dataset run several years past "
    f"Order Date (avg lead time ≈ {int(df_raw['Lead_Time'].mean())} days), and "
    f"barely vary by Ship Mode. Metrics below still use the literal "
    f"Ship Date − Order Date definition."
)

# ---------------------------------------------------------------------------
# Apply filters (Type-cast to pd.DataFrame to prevent Pylance warnings)
# ---------------------------------------------------------------------------
if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date, end_date = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
else:
    start_date, end_date = min_date, max_date

mask = (
    (df_raw["Order Date"] >= start_date)
    & (df_raw["Order Date"] <= end_date)
    & (df_raw["Region"].isin(selected_regions))
    & (df_raw["State/Province"].isin(selected_states))
    & (df_raw["Ship Mode"].isin(selected_modes))
)
df: pd.DataFrame = pd.DataFrame(df_raw.loc[mask])

# ---------------------------------------------------------------------------
# Header + KPI cards
# ---------------------------------------------------------------------------
st.markdown("""<div class="hero"><div class="eyebrow">NASSAU INTELLIGENCE / LOGISTICS CONTROL CENTER</div><h1>Shipping Route Intelligence</h1><p>Factory-to-customer analytics · Route performance · Operational insights</p></div>""", unsafe_allow_html=True)
st.caption(f"{'SIMULATED LIVE FEED' if live_stream else 'FULL DATASET'}  /  {len(df):,} matching records")

if df.empty:
    st.warning("No shipments match the selected filters. Try widening your filter selection.")
    st.stop()

kpis = compute_kpis(df, delay_threshold)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Shipments", f"{kpis['total_orders']:,}")
c2.metric("Avg Lead Time", f"{kpis['avg_lead_time']} days")
c3.metric("Delayed Shipments", f"{kpis['delayed_orders']:,}")
c4.metric("Delay Rate", f"{kpis['delay_percentage']}%")
c5.metric("Active Routes", f"{kpis['total_routes']}")

st.download_button("↓ Export filtered shipments (CSV)", df.to_csv(index=False).encode("utf-8"), "nassau_filtered.csv", "text/csv")
st.divider()

# ---------------------------------------------------------------------------
# Tabs — Dashboard Modules
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs([
    "🏆 Route Efficiency Overview",
    "🗺️ Geographic Shipping Map",
    "🚢 Ship Mode Comparison",
    "🔍 Route Drill-Down",
])

# ===== TAB 1: Route Efficiency Overview ====================================
with tab1:
    route_stats = get_route_stats(df)

    st.subheader("Top 15 Bottleneck Routes (highest avg lead time)")
    worst = route_stats.sort_values("Avg_Lead_Time", ascending=False).head(15)
    fig_bar = px.bar(
        worst, x="Avg_Lead_Time", y="Route", orientation="h",
        color="Avg_Lead_Time", color_continuous_scale=["#334155", "#f59e0b", "#fb7185"],
        labels={"Avg_Lead_Time": "Avg Lead Time (days)"},
    )
    fig_bar.update_layout(yaxis={"categoryorder": "total ascending"}, margin=dict(l=0, r=0, t=10, b=0))
    show_chart(fig_bar)

    st.subheader("Route Performance Leaderboard")
    lcol, rcol = st.columns(2)
    with lcol:
        st.markdown("**🟢 Top 10 Most Efficient Routes**")
        top10 = route_stats.sort_values("Efficiency_Score", ascending=False).head(10)
        st.dataframe(
            top10[["Route", "Total_Shipments", "Avg_Lead_Time", "Efficiency_Score"]],
            hide_index=True, use_container_width=True,
        )
    with rcol:
        st.markdown("**🔴 Bottom 10 Least Efficient Routes**")
        bottom10 = route_stats.sort_values("Efficiency_Score", ascending=True).head(10)
        st.dataframe(
            bottom10[["Route", "Total_Shipments", "Avg_Lead_Time", "Efficiency_Score"]],
            hide_index=True, use_container_width=True,
        )

# ===== TAB 2: Geographic Shipping Map =======================================
with tab2:
    state_stats = get_state_stats(df)

    st.subheader("US Heatmap — Average Lead Time by State")
    if state_stats.empty:
        st.info("No US shipments in the current filter selection.")
    else:
        fig_map = px.choropleth(
            state_stats, locations="State_Abbr", locationmode="USA-states",
            color="Avg_Lead_Time", scope="usa",
            color_continuous_scale=["#22d3ee", "#818cf8", "#fb7185"],
            hover_name="State/Province",
            hover_data={"State_Abbr": False, "Total_Shipments": True},
            labels={"Avg_Lead_Time": "Avg Lead Time (days)"},
        )
        fig_map.update_geos(bgcolor="#101b30", landcolor="#24364e", lakecolor="#101b30", subunitcolor="#64748b")
        fig_map.update_layout(margin=dict(l=0, r=0, t=10, b=0))
        show_chart(fig_map)

    st.subheader("Regional Bottleneck Analysis")
    region_stats = get_region_stats(df)
    fig_region = px.bar(
        region_stats, x="Region", y="Avg_Lead_Time", color="Avg_Lead_Time",
        color_continuous_scale=["#164e63", "#22d3ee"], text="Total_Shipments",
        labels={"Avg_Lead_Time": "Avg Lead Time (days)"},
    )
    fig_region.update_traces(texttemplate="%{text} shipments", textposition="outside")
    fig_region.update_layout(margin=dict(l=0, r=0, t=10, b=0))
    show_chart(fig_region)

# ===== TAB 3: Ship Mode Comparison ==========================================
with tab3:
    mode_stats = get_ship_mode_stats(df, delay_threshold)

    st.subheader("Lead Time Distribution by Ship Mode")
    fig_box = px.box(
        df, x="Ship Mode", y="Lead_Time", color="Ship Mode",
        points=False, labels={"Lead_Time": "Lead Time (days)"},
    )
    fig_box.update_layout(margin=dict(l=0, r=0, t=10, b=0), showlegend=False)
    show_chart(fig_box)

    col1, col2 = st.columns([1, 1])
    with col1:
        st.subheader("Delay Rate by Ship Mode")
        fig_delay = px.bar(
            mode_stats, x="Ship Mode", y="Delay_Pct", color="Delay_Pct",
            color_continuous_scale=["#334155", "#f59e0b", "#fb7185"], labels={"Delay_Pct": "Delay Rate (%)"},
        )
        fig_delay.update_layout(margin=dict(l=0, r=0, t=10, b=0))
        show_chart(fig_delay)
    with col2:
        st.subheader("Cost vs. Lead Time Tradeoff")
        fig_scatter = px.scatter(
            mode_stats, x="Avg_Lead_Time", y="Avg_Cost", size="Total_Shipments",
            color="Ship Mode", text="Ship Mode",
            labels={"Avg_Lead_Time": "Avg Lead Time (days)", "Avg_Cost": "Avg Cost ($)"},
        )
        fig_scatter.update_traces(textposition="top center")
        fig_scatter.update_layout(margin=dict(l=0, r=0, t=10, b=0), showlegend=False)
        show_chart(fig_scatter)

    st.subheader("Ship Mode Summary Table")
    st.dataframe(mode_stats, hide_index=True, use_container_width=True)

# ===== TAB 4: Route Drill-Down ===============================================
with tab4:
    st.subheader("State-Level Performance Insights")

    drill_state = st.selectbox("Choose a state to drill into", sorted(df["State/Province"].unique()))
    state_df = df[df["State/Province"] == drill_state]

    d1, d2, d3 = st.columns(3)
    d1.metric("Shipments", f"{len(state_df):,}")
    d2.metric("Avg Lead Time", f"{round(state_df['Lead_Time'].mean(), 1)} days")
    d3.metric(
        "Delay Rate",
        f"{round((state_df['Lead_Time'] > delay_threshold).mean() * 100, 1)}%",
    )

    st.markdown(f"**Avg lead time by factory shipping into {drill_state}:**")
    factory_breakdown = (
        state_df.groupby("Factory", as_index=False)["Lead_Time"].mean().round(2)
        .sort_values("Lead_Time")
    )
    st.dataframe(factory_breakdown, hide_index=True, use_container_width=True)

    st.subheader("Order-Level Shipment Timeline")
    sample = state_df.sort_values("Order Date").head(30).copy()
    sample["Order_Label"] = sample["Order ID"].astype(str) + " · " + sample["Product Name"]
    if not sample.empty:
        fig_timeline = px.timeline(
            sample, x_start="Order Date", x_end="Ship Date", y="Order_Label",
            color="Ship Mode",
            labels={"Order_Label": "Order"},
        )
        fig_timeline.update_yaxes(autorange="reversed")
        fig_timeline.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=600)
        show_chart(fig_timeline)
        st.caption("Showing the first 30 orders (by Order Date) for the selected state.")
    else:
        st.info("No orders to display for this state with the current filters.")

    with st.expander("View raw order rows for this state"):
        st.dataframe(
            state_df[["Order ID", "Order Date", "Ship Date", "Ship Mode",
                      "Product Name", "Factory", "Lead_Time"]].sort_values("Order Date"),
            hide_index=True, use_container_width=True,
        )

# ---------------------------------------------------------------------------
# Auto-refresh cycle for Live Streaming
# ---------------------------------------------------------------------------
if live_stream and st.session_state.stream_cursor < len(df_full):
    time.sleep(stream_speed)
    st.rerun()