# Olist E-Commerce SQL & BI Analytics Dashboard
**Live Demo:** [https://ecommerce-sql-analytics-cdqmvr4axoe8oemrnaotpo.streamlit.app](https://ecommerce-sql-analytics-cdqmvr4axoe8oemrnaotpo.streamlit.app)
An end-to-end relational SQL analytics and Business Intelligence platform built on the **Olist Brazilian E-Commerce dataset** (7 normalized tables, 99,441 total orders, 96,478 delivered orders, 96,096 unique customers). Engineered with **SQLite, pure analytical SQL (CTEs, Window Functions, Cohort Retention, RFM Scoring, Pareto Deciles), Python, Plotly, and Streamlit**.

## Key Business Findings (Verified via SQL)

* **Revenue & Acquisition Dependency (2017-01 to 2018-08):** **R$ 15.37M GMV** across **96,211 delivered orders** (**R$ 159.79 AOV**), scaling to ~R$ 1.0M/month by mid-2018. Across all 93,358 delivered unique customers, overall repeat buyer rate is only **3.00%** (2,801 buyers).
* **Cohort Retention Bottleneck:** Next-month (`M+1`) retention averages **0.48%** (peak **0.72%** across 2017–2018 cohorts), confirming a predominantly one-and-done marketplace.
* **RFM Reactivation Opportunity:** Repeat segments (`Champions`: 983 buyers / 1.05%; `Loyal Repeat Buyers`: 1,818 buyers / 1.95%) account for 5.61% of revenue, while **`Big Spenders at Risk`** (13,782 high-value single-order buyers) represent **R$ 4.24M (27.51% of total revenue)**.
* **Delivery SLA Review Penalty:** 1-star review rate spikes **10.7x** from **6.52%** on early deliveries (7+ days ahead, avg rating **4.31**) to **69.87%** on severely late orders (8+ days late, avg rating **1.70**).
* **Seller Pareto (80/20 Rule):** The **top 10% of sellers** (297 sellers) generate **66.29%** of GMV (R$ 10.22M), and the **top 20%** (594 sellers) generate **81.62%** cumulatively.

## Dashboard Modules

1. **Executive Overview:** Monthly GMV, MoM growth (`LAG()`), running cumulative GMV, AOV, and timeline filters.
2. **Cohort Retention Matrix:** Acquisition cohort heatmap (`M+1` to `M+12`) keyed on `customer_unique_id`.
3. **RFM Customer Segments:** Customer vs. revenue share, recency-vs-spend bubble plot, and actionable retention playbook.
4. **SLA & Seller Pareto:** Late-delivery rating impact charts and revenue-decile Pareto curve.
5. **Live Read-Only SQL Explorer:** Interactive SQLite query editor (`mode=ro`, single `SELECT`/`WITH` guardrails), schema browser, and CSV export.

## SQL Engineering Highlights

* **Pre-aggregated CTEs** at `order_id` grain before joining payments/reviews to eliminate M:N join fan-out and revenue double-counting.
* **True Repeat Identity:** Uses `customer_unique_id` rather than transactional `customer_id` for Cohort and RFM tracking.
* **Tie-Safe RFM Scoring:** Uses `NTILE(5)` with deterministic tie-breaking for Recency/Monetary and explicit rule-based buckets for Frequency (since ~97% of buyers order once).
* **Cloud Deployment Compression:** Strips indexes, vacuums, gzips (`95.15 MB` -> `28.59 MB`), and splits into GitHub-safe parts (`18.00 MB` + `10.59 MB`). `app.py` automatically reconstructs and re-indexes the SQLite database on first boot.

## Tech Stack

* **Database & Analytics:** SQLite3 (CTEs, Window Functions, `LAG`, `NTILE`, B-Tree Indexes)
* **Backend & Data:** Python, Pandas, NumPy
* **Visualization & Web App:** Plotly, Streamlit

## Project Structure

    ecommerce-sql-analytics/
    ├── app.py
    ├── db_setup.py
    ├── compress_db.py
    ├── validate_sql.py
    ├── requirements.txt
    ├── data/
    │   ├── olist_db.part1
    │   └── olist_db.part2
    └── sql_queries/
        ├── 01_kpi_summary.sql
        ├── 02_cohort_retention.sql
        ├── 03_rfm_segmentation.sql
        ├── 04_delivery_sla_analysis.sql
        └── 05_seller_pareto.sql

## Local Setup

Download the Kaggle dataset (`olistbr/brazilian-ecommerce`) and place the 8 CSVs (excluding geolocation) into `data/raw/`, then run:

    git clone https://github.com/anilphaldolia-byte/ecommerce-sql-analytics.git
    cd ecommerce-sql-analytics
    python -m venv venv
    .\venv\Scripts\activate
    python -m pip install -r requirements.txt
    python db_setup.py
    python validate_sql.py
    python -m streamlit run app.py
