import gzip
import re
import shutil
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

DB_PATH = Path("data/olist_analytics.db")
DB_GZ_PATH = Path("data/olist_analytics.db.gz")
SQL_DIR = Path("sql_queries") if Path("sql_queries").exists() else Path(".")

st.set_page_config(
    page_title="Olist E-Commerce SQL & BI Analytics",
    page_icon="📊",
    layout="wide",
)

INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_customers_unique_id ON customers(customer_unique_id)",
    "CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders(customer_id)",
    "CREATE INDEX IF NOT EXISTS idx_orders_purchase_ts ON orders(order_purchase_timestamp)",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(order_status)",
    "CREATE INDEX IF NOT EXISTS idx_items_order_id ON order_items(order_id)",
    "CREATE INDEX IF NOT EXISTS idx_items_product_id ON order_items(product_id)",
    "CREATE INDEX IF NOT EXISTS idx_items_seller_id ON order_items(seller_id)",
    "CREATE INDEX IF NOT EXISTS idx_payments_order_id ON order_payments(order_id)",
    "CREATE INDEX IF NOT EXISTS idx_reviews_order_id ON order_reviews(order_id)",
]

SEGMENT_PLAYBOOK = {
    "Champions": "VIP perks, early-access launches, referral rewards",
    "Loyal Repeat Buyers": "Win-back bundle offers & tiered loyalty cashback",
    "High-Value Recent": "Urgent 30-day second-order coupon to convert to repeat",
    "Recent Regulars": "Cross-sell email flow based on first-order category",
    "Big Spenders at Risk": "High-priority reactivation campaign + free shipping",
    "Needs Attention": "Category reminder + limited-time discount nudge",
    "Hibernating": "Low-cost automated re-engagement or suppress paid ads",
}


def ensure_database() -> Path:
    """Supports raw .db (local), single .db.gz, or split olist_db.part* (cloud deploy)."""
    if DB_PATH.exists():
        return DB_PATH

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    part_files = sorted(
        DB_PATH.parent.glob("olist_db.part*"),
        key=lambda p: int(p.suffix.replace(".part", "")),
    )

    if not DB_GZ_PATH.exists() and not part_files:
        st.error(
            "Database file nahi mili (`data/olist_analytics.db` ya `data/olist_db.part*`). "
            "Pehle `db_setup.py` ya `compress_db.py` run karein."
        )
        st.stop()

    temp_gz = DB_PATH.parent / "_tmp_olist.db.gz"
    temp_db = DB_PATH.parent / "_tmp_olist.db"

    with st.spinner("First-time setup: decompressing SQLite database & building indexes..."):
        try:
            if part_files:
                with open(temp_gz, "wb") as out_f:
                    for part in part_files:
                        with open(part, "rb") as in_f:
                            shutil.copyfileobj(in_f, out_f)
                gz_source = temp_gz
            else:
                gz_source = DB_GZ_PATH

            with gzip.open(gz_source, "rb") as f_in, open(temp_db, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)

            conn = sqlite3.connect(temp_db)
            try:
                for stmt in INDEX_SQL:
                    conn.execute(stmt)
                conn.commit()
                conn.execute("ANALYZE;")
            finally:
                conn.close()

            temp_db.replace(DB_PATH)
        finally:
            if temp_gz.exists():
                temp_gz.unlink()
            if temp_db.exists():
                temp_db.unlink()

    return DB_PATH


def _strip_sql_comments(query: str) -> str:
    query = re.sub(r"--[^\n]*", "", query)
    query = re.sub(r"/\*.*?\*/", "", query, flags=re.DOTALL)
    return query.strip()


def run_readonly_sql(query: str) -> tuple[pd.DataFrame, float]:
    db_file = ensure_database()
    uri = f"{db_file.resolve().as_uri()}?mode=ro"
    start = time.perf_counter()
    conn = sqlite3.connect(uri, uri=True)
    try:
        df = pd.read_sql_query(query, conn)
    finally:
        conn.close()
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
    return df, elapsed_ms


@st.cache_data(show_spinner=False)
def load_query_file(filename: str) -> tuple[pd.DataFrame, float, str]:
    sql_text = (SQL_DIR / filename).read_text(encoding="utf-8")
    df, ms = run_readonly_sql(sql_text)
    return df, ms, sql_text


@st.cache_data(show_spinner=False)
def load_schema_info() -> dict[str, pd.DataFrame]:
    tables_df, _ = run_readonly_sql(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
    )
    schema = {}
    for table_name in tables_df["name"].tolist():
        cols_df, _ = run_readonly_sql(f"SELECT * FROM {table_name} LIMIT 0;")
        count_df, _ = run_readonly_sql(f"SELECT COUNT(*) AS row_count FROM {table_name};")
        schema[table_name] = pd.DataFrame(
            {
                "Column": cols_df.columns,
                "Total Rows": int(count_df["row_count"].iloc[0]),
            }
        )
    return schema


# Ensure database is unpacked & indexed BEFORE cached queries execute
ensure_database()

# Load all 5 core SQL queries (single source of truth)
df_kpi_raw, kpi_ms, _ = load_query_file("01_kpi_summary.sql")
df_cohort, cohort_ms, _ = load_query_file("02_cohort_retention.sql")
df_rfm, rfm_ms, _ = load_query_file("03_rfm_segmentation.sql")
df_sla, sla_ms, _ = load_query_file("04_delivery_sla_analysis.sql")
df_pareto, pareto_ms, _ = load_query_file("05_seller_pareto.sql")

# ---------------- SIDEBAR ----------------
with st.sidebar:
    st.title("📊 Olist Analytics BI")
    st.caption("SQLite • Pure SQL (CTEs & Window Functions) • Plotly")

    st.divider()
    st.subheader("Executive Timeline Filter")
    include_2016 = st.toggle(
        "Include 2016 Ramp-up Months",
        value=False,
        help="2016-09 aur 2016-12 mein sirf 1-1 delivered order tha, jo MoM% chart ko distort karta hai.",
    )

    df_kpi_scope = df_kpi_raw.copy()
    if not include_2016:
        df_kpi_scope = df_kpi_scope[df_kpi_scope["order_month"] >= "2017-01"].reset_index(drop=True)
        df_kpi_scope.loc[0, "mom_growth_pct"] = np.nan

    all_months = df_kpi_scope["order_month"].tolist()
    month_range = st.select_slider(
        "Select Month Range",
        options=all_months,
        value=(all_months[0], all_months[-1]),
    )
    df_kpi = df_kpi_scope[
        (df_kpi_scope["order_month"] >= month_range[0])
        & (df_kpi_scope["order_month"] <= month_range[1])
    ].copy()
    if not df_kpi.empty:
        df_kpi["filtered_cum_revenue"] = df_kpi["total_revenue"].cumsum()

    st.divider()
    st.subheader("Cohort Heatmap Option")
    hide_m0 = st.toggle(
        "Hide Month 0 (100%)",
        value=True,
        help="Repeat-rate variation (0.1%–0.6%) ko saaf dekhne ke liye Month 0 hide karein.",
    )

    st.divider()
    st.caption(
        f"**Query Cache Timings**\n"
        f"- KPI: `{kpi_ms} ms`\n"
        f"- Cohort: `{cohort_ms} ms`\n"
        f"- RFM: `{rfm_ms} ms`\n"
        f"- SLA: `{sla_ms} ms`\n"
        f"- Pareto: `{pareto_ms} ms`"
    )

# ---------------- MAIN HEADER ----------------
st.title("Olist E-Commerce SQL & BI Analytics Dashboard")
st.caption(
    "Relational SQLite database • 7 normalized tables • Pre-aggregated CTEs & Window Functions • Live Read-Only SQL Explorer"
)

tab_exec, tab_cohort, tab_rfm, tab_ops, tab_sql = st.tabs(
    [
        "📈 Executive Overview",
        "🔁 Cohort Retention",
        "🎯 RFM Segments",
        "🚚 SLA & Seller Pareto",
        "💻 Live SQL Explorer",
    ]
)

# ---------------- TAB 1: EXECUTIVE OVERVIEW ----------------
with tab_exec:
    total_rev = float(df_kpi["total_revenue"].sum())
    total_orders = int(df_kpi["total_orders"].sum())
    weighted_aov = total_rev / total_orders if total_orders else 0.0

    total_delivered_cust = int(df_rfm["customer_count"].sum())
    repeat_cust = int(
        df_rfm.loc[
            df_rfm["customer_segment"].isin(["Champions", "Loyal Repeat Buyers"]),
            "customer_count",
        ].sum()
    )
    repeat_rate = (repeat_cust / total_delivered_cust * 100.0) if total_delivered_cust else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total GMV (Selected)", f"R$ {total_rev / 1e6:.2f}M", f"R$ {total_rev:,.0f}", delta_color="off")
    c2.metric("Delivered Orders", f"{total_orders:,}", f"{len(df_kpi)} active months", delta_color="off")
    c3.metric("Avg Order Value (AOV)", f"R$ {weighted_aov:.2f}", "Item + Freight", delta_color="off")
    c4.metric(
        "Repeat Buyer Rate",
        f"{repeat_rate:.2f}%",
        f"{repeat_cust:,} / {total_delivered_cust:,} unique",
        delta_color="off",
    )

    col_left, col_right = st.columns([1.4, 1])

    with col_left:
        fig_rev = make_subplots(specs=[[{"secondary_y": True}]])
        fig_rev.add_trace(
            go.Bar(
                x=df_kpi["order_month"],
                y=df_kpi["total_revenue"],
                name="Monthly Revenue (R$)",
                marker_color="#2563EB",
            ),
            secondary_y=False,
        )
        fig_rev.add_trace(
            go.Scatter(
                x=df_kpi["order_month"],
                y=df_kpi["mom_growth_pct"],
                name="MoM Growth (%)",
                mode="lines+markers",
                line=dict(color="#F97316", width=2.5),
            ),
            secondary_y=True,
        )
        fig_rev.update_layout(
            title="Monthly GMV & Month-over-Month Growth (%)",
            hovermode="x unified",
            height=410,
            legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="center", x=0.5),
            margin=dict(l=20, r=20, t=55, b=65),
        )
        fig_rev.update_yaxes(title_text="Revenue (R$)", secondary_y=False)
        fig_rev.update_yaxes(title_text="MoM Growth (%)", secondary_y=True)
        st.plotly_chart(fig_rev, use_container_width=True)

    with col_right:
        fig_cum = px.area(
            df_kpi,
            x="order_month",
            y="filtered_cum_revenue",
            title="Cumulative GMV Trend (R$)",
            labels={"order_month": "Month", "filtered_cum_revenue": "Cumulative GMV (R$)"},
            color_discrete_sequence=["#10B981"],
        )
        fig_cum.update_layout(height=410, margin=dict(l=20, r=20, t=55, b=20))
        st.plotly_chart(fig_cum, use_container_width=True)

    st.info(
        "**Key Takeaway:** Monthly GMV scaled rapidly through 2017 to stabilize around **~R$ 1.0M/month** "
        "in mid-2018. However, overall repeat buyer rate across delivered unique customers is only "
        f"**{repeat_rate:.2f}%**—meaning growth is almost entirely acquisition-driven."
    )

    with st.expander("View Monthly KPI Table (`01_kpi_summary.sql`)"):
        st.dataframe(df_kpi.drop(columns=["filtered_cum_revenue"]), use_container_width=True, hide_index=True)

# ---------------- TAB 2: COHORT RETENTION ----------------
with tab_cohort:
    st.subheader("Monthly Customer Cohort Retention Matrix")
    st.caption(
        "Keyed on `customer_unique_id` (kyunki Olist mein har order par naya `customer_id` generate hota hai)."
    )

    pivot_pct = df_cohort.pivot(
        index="cohort_month", columns="month_index", values="retention_pct"
    )
    pivot_cnt = (
        df_cohort.pivot(index="cohort_month", columns="month_index", values="active_customers")
        .reindex(index=pivot_pct.index, columns=pivot_pct.columns)
    )

    if hide_m0 and 0 in pivot_pct.columns:
        pivot_pct = pivot_pct.drop(columns=[0])
        pivot_cnt = pivot_cnt.drop(columns=[0])

    x_labels = [f"M+{c}" for c in pivot_pct.columns]
    y_labels = pivot_pct.index.tolist()
    text_vals = [
        [f"{val:.2f}%" if pd.notna(val) else "" for val in row]
        for row in pivot_pct.values
    ]
    cnt_vals = np.where(pd.notna(pivot_cnt.values), pivot_cnt.values, 0).astype(int)

    fig_heat = go.Figure(
        data=go.Heatmap(
            z=pivot_pct.values,
            x=x_labels,
            y=y_labels,
            customdata=cnt_vals,
            text=text_vals,
            texttemplate="%{text}",
            textfont=dict(size=10),
            colorscale="Blues",
            hoverongaps=False,
            hovertemplate=(
                "Cohort: %{y}<br>"
                "Period: %{x}<br>"
                "Retention: %{z:.2f}%<br>"
                "Returning Customers: %{customdata}<extra></extra>"
            ),
        )
    )
    fig_heat.update_layout(
        title=(
            "Repeat Retention % (Months M+1 to M+12)"
            if hide_m0
            else "Customer Retention % (Including M+0 = 100%)"
        ),
        xaxis_title="Months Since First Purchase",
        yaxis_title="Acquisition Cohort",
        yaxis=dict(autorange="reversed"),
        height=600,
        margin=dict(l=20, r=20, t=55, b=20),
    )
    st.plotly_chart(fig_heat, use_container_width=True)

    m1_avg = df_cohort[df_cohort["month_index"] == 1]["retention_pct"].mean()
    m1_max = df_cohort[df_cohort["month_index"] == 1]["retention_pct"].max()
    cohort_sizes_df = (
        df_cohort[["cohort_month", "cohort_size"]]
        .drop_duplicates()
        .sort_values("cohort_month")
    )

    k1, k2, k3 = st.columns(3)
    k1.metric("Avg M+1 Retention", f"{m1_avg:.2f}%", "All 2017–2018 cohorts", delta_color="off")
    k2.metric("Best M+1 Retention", f"{m1_max:.2f}%", "Peak monthly cohort", delta_color="off")
    k3.metric("Largest Cohort", f"{int(cohort_sizes_df['cohort_size'].max()):,}", "New buyers in 1 month", delta_color="off")

    st.warning(
        "**Strategic Diagnosis:** Across 2017–2018 cohorts, fewer than **1% of buyers** return in the "
        "following month. Shifting even 5% of marketing spend from cold acquisition toward post-delivery "
        "email/coupon reactivation (Day 14–45) offers much higher ROI leverage."
    )

# ---------------- TAB 3: RFM SEGMENTS ----------------
with tab_rfm:
    st.subheader("RFM Customer Segmentation & Revenue Concentration")
    st.caption(
        "Tie-safe `NTILE(5)` for Recency & Monetary + explicit rule-based buckets for Frequency."
    )

    rfm_melted = df_rfm.melt(
        id_vars="customer_segment",
        value_vars=["customer_share_pct", "revenue_share_pct"],
        var_name="Metric",
        value_name="Share (%)",
    )
    rfm_melted["Metric"] = rfm_melted["Metric"].map(
        {"customer_share_pct": "Customer Share (%)", "revenue_share_pct": "Revenue Share (%)"}
    )

    col_r1, col_r2 = st.columns(2)
    with col_r1:
        fig_rfm_bar = px.bar(
            rfm_melted,
            x="customer_segment",
            y="Share (%)",
            color="Metric",
            barmode="group",
            title="Customer Share vs. Revenue Share by Segment",
            color_discrete_sequence=["#64748B", "#2563EB"],
        )
        fig_rfm_bar.update_layout(
            xaxis_title="",
            xaxis_tickangle=-25,
            height=440,
            legend_title_text="",
            legend=dict(orientation="h", yanchor="top", y=-0.30, xanchor="center", x=0.5),
            margin=dict(l=20, r=20, t=55, b=85),
        )
        st.plotly_chart(fig_rfm_bar, use_container_width=True)

    with col_r2:
        text_positions = [
            "bottom center" if seg == "High-Value Recent" else "top center"
            for seg in df_rfm["customer_segment"]
        ]
        fig_rfm_scatter = px.scatter(
            df_rfm,
            x="avg_recency_days",
            y="avg_monetary_value",
            size="customer_count",
            color="customer_segment",
            text="customer_segment",
            size_max=55,
            title="Avg Recency (Days) vs. Avg Spend (R$) — Bubble = Customers",
            labels={
                "avg_recency_days": "Avg Days Since Last Order (Lower = Newer)",
                "avg_monetary_value": "Avg Spend per Customer (R$)",
            },
        )
        fig_rfm_scatter.update_traces(
            textposition=text_positions,
            textfont_size=10,
            cliponaxis=False,
        )
        fig_rfm_scatter.update_layout(
            showlegend=False,
            yaxis_range=[0, 445],
            height=440,
            margin=dict(l=20, r=20, t=55, b=20),
        )
        st.plotly_chart(fig_rfm_scatter, use_container_width=True)

    rfm_display = df_rfm.copy()
    rfm_display["Recommended Action"] = rfm_display["customer_segment"].map(SEGMENT_PLAYBOOK)
    st.subheader("Segment Metrics & Marketing Playbook")
    st.dataframe(rfm_display, use_container_width=True, hide_index=True)

# ---------------- TAB 4: SLA & SELLER PARETO ----------------
with tab_ops:
    st.subheader("1. Delivery SLA Delay vs. Customer Review Penalty")

    col_s1, col_s2 = st.columns(2)
    with col_s1:
        fig_sla_score = px.bar(
            df_sla,
            x="delivery_bucket",
            y="avg_review_score",
            text="avg_review_score",
            color="avg_review_score",
            color_continuous_scale="RdYlGn",
            range_color=[1.5, 4.5],
            title="Average Review Score by Delivery Status (1–5)",
            labels={"delivery_bucket": "", "avg_review_score": "Avg Review Score"},
        )
        fig_sla_score.update_traces(texttemplate="%{text:.2f}", textposition="outside")
        fig_sla_score.update_layout(
            yaxis_range=[0, 5.2],
            coloraxis_showscale=False,
            height=420,
            margin=dict(l=20, r=20, t=55, b=80),
        )
        st.plotly_chart(fig_sla_score, use_container_width=True)

    with col_s2:
        sla_pct = df_sla.melt(
            id_vars="delivery_bucket",
            value_vars=["pct_1_star", "pct_5_star"],
            var_name="Rating",
            value_name="Orders (%)",
        )
        sla_pct["Rating"] = sla_pct["Rating"].map(
            {"pct_1_star": "1-Star Rate (%)", "pct_5_star": "5-Star Rate (%)"}
        )
        fig_sla_pct = px.bar(
            sla_pct,
            x="delivery_bucket",
            y="Orders (%)",
            color="Rating",
            barmode="group",
            title="1-Star vs. 5-Star Share by Delivery Delay",
            color_discrete_sequence=["#EF4444", "#10B981"],
        )
        fig_sla_pct.update_layout(
            xaxis_title="",
            height=420,
            legend_title_text="",
            legend=dict(orientation="h", yanchor="top", y=-0.28, xanchor="center", x=0.5),
            margin=dict(l=20, r=20, t=55, b=80),
        )
        st.plotly_chart(fig_sla_pct, use_container_width=True)

    with st.expander("View SLA Summary Table (`04_delivery_sla_analysis.sql`)"):
        st.dataframe(df_sla, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("2. Seller Revenue Concentration (Pareto 80/20 Deciles)")

    fig_pareto = make_subplots(specs=[[{"secondary_y": True}]])
    fig_pareto.add_trace(
        go.Bar(
            x=df_pareto["seller_tier"],
            y=df_pareto["decile_revenue"],
            name="Decile GMV (R$)",
            marker_color="#3B82F6",
        ),
        secondary_y=False,
    )
    fig_pareto.add_trace(
        go.Scatter(
            x=df_pareto["seller_tier"],
            y=df_pareto["cumulative_revenue_pct"],
            name="Cumulative Revenue (%)",
            mode="lines+markers+text",
            text=[f"{v:.1f}%" for v in df_pareto["cumulative_revenue_pct"]],
            textposition="top center",
            line=dict(color="#DC2626", width=2.5),
        ),
        secondary_y=True,
    )
    fig_pareto.add_hline(
        y=80,
        line_dash="dash",
        line_color="#16A34A",
        secondary_y=True,
    )
    fig_pareto.add_annotation(
        x=1,
        xref="paper",
        y=80,
        yref="y2",
        text="80% Revenue Threshold",
        showarrow=False,
        xanchor="right",
        yshift=-12,
        font=dict(color="#16A34A", size=11),
    )
    fig_pareto.update_layout(
        title="Seller GMV Deciles & Cumulative Revenue Curve (80/20 Rule)",
        hovermode="x unified",
        height=440,
        xaxis=dict(categoryorder="array", categoryarray=df_pareto["seller_tier"].tolist(), tickangle=-20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=20, r=20, t=55, b=30),
    )
    fig_pareto.update_yaxes(title_text="Decile GMV (R$)", secondary_y=False)
    fig_pareto.update_yaxes(title_text="Cumulative GMV (%)", range=[0, 108], secondary_y=True)
    st.plotly_chart(fig_pareto, use_container_width=True)

    with st.expander("View Pareto Decile Table (`05_seller_pareto.sql`)"):
        st.dataframe(df_pareto, use_container_width=True, hide_index=True)

# ---------------- TAB 5: LIVE SQL EXPLORER ----------------
with tab_sql:
    st.subheader("Live Read-Only SQL Explorer")
    st.caption(
        "Database strictly **read-only (`mode=ro`)** mode mein khulta hai — sirf single `SELECT` / `WITH` queries allowed hain."
    )

    sql_files = sorted([p.name for p in SQL_DIR.glob("*.sql")])
    selected_sql = st.selectbox("Load Saved Portfolio Query", sql_files)
    default_query = (SQL_DIR / selected_sql).read_text(encoding="utf-8")

    query_text = st.text_area(
        "Edit or Run SQL Query Live",
        value=default_query,
        height=260,
    )

    col_btn, col_info = st.columns([1, 3])
    run_clicked = col_btn.button("Run SQL Query", type="primary", use_container_width=True)

    if run_clicked:
        cleaned = _strip_sql_comments(query_text).rstrip(";").strip()
        if not cleaned:
            st.warning("Pehle ek SQL query likhein.")
        elif ";" in cleaned:
            st.error("Security check: Ek baar mein sirf single SQL statement run kar sakte hain.")
        elif not re.match(r"^(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
            st.error("Sirf read-only `SELECT` ya `WITH` queries allowed hain.")
        else:
            try:
                res_df, exec_ms = run_readonly_sql(query_text)
                col_info.success(f"✅ Returned **{len(res_df):,} rows** in **`{exec_ms} ms`**")
                st.dataframe(res_df.head(1000), use_container_width=True, hide_index=True)
                if len(res_df) > 1000:
                    st.caption("Showing first 1,000 rows in browser. Full result download karein neeche:")
                st.download_button(
                    "Download Result as CSV",
                    data=res_df.to_csv(index=False).encode("utf-8"),
                    file_name=f"{selected_sql.replace('.sql', '')}_output.csv",
                    mime="text/csv",
                )
            except Exception as e:
                st.error(f"SQL Error: {e}")

    with st.expander("Inspect Database Schema (7 Tables)"):
        schema_map = load_schema_info()
        cols = st.columns(4)
        for idx, (tbl_name, tbl_df) in enumerate(schema_map.items()):
            with cols[idx % 4]:
                st.markdown(f"**`{tbl_name}`** ({int(tbl_df['Total Rows'].iloc[0]):,} rows)")
                st.caption(", ".join(tbl_df["Column"].tolist()))
