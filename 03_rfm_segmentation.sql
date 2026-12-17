-- 03_rfm_segmentation.sql
-- RFM Customer Segmentation (tie-safe NTILE for R/M + explicit buckets for F)

WITH snapshot AS (
    SELECT date(MAX(order_purchase_timestamp), '+1 day') AS ref_date
    FROM orders
    WHERE order_status = 'delivered'
),
order_totals AS (
    SELECT
        order_id,
        SUM(price + freight_value) AS order_gmv
    FROM order_items
    GROUP BY order_id
),
customer_rfm AS (
    SELECT
        c.customer_unique_id,
        CAST(ROUND(julianday(s.ref_date) - julianday(date(MAX(o.order_purchase_timestamp))), 0) AS INTEGER) AS recency_days,
        COUNT(DISTINCT o.order_id) AS frequency,
        ROUND(SUM(ot.order_gmv), 2) AS monetary_value
    FROM orders o
    INNER JOIN customers c
        ON o.customer_id = c.customer_id
    INNER JOIN order_totals ot
        ON o.order_id = ot.order_id
    CROSS JOIN snapshot s
    WHERE o.order_status = 'delivered'
      AND o.order_purchase_timestamp IS NOT NULL
    GROUP BY c.customer_unique_id, s.ref_date
),
rfm_scored AS (
    SELECT
        customer_unique_id,
        recency_days,
        frequency,
        monetary_value,
        NTILE(5) OVER (ORDER BY recency_days DESC, customer_unique_id) AS r_score,
        CASE
            WHEN frequency >= 4 THEN 5
            WHEN frequency = 3 THEN 4
            WHEN frequency = 2 THEN 3
            ELSE 1
        END AS f_score,
        NTILE(5) OVER (ORDER BY monetary_value ASC, customer_unique_id) AS m_score
    FROM customer_rfm
),
segmented AS (
    SELECT
        *,
        CASE
            WHEN frequency >= 2 AND r_score >= 4 AND m_score >= 4 THEN 'Champions'
            WHEN frequency >= 2 THEN 'Loyal Repeat Buyers'
            WHEN r_score >= 4 AND m_score >= 4 THEN 'High-Value Recent'
            WHEN r_score >= 4 THEN 'Recent Regulars'
            WHEN r_score <= 2 AND m_score >= 4 THEN 'Big Spenders at Risk'
            WHEN r_score = 3 THEN 'Needs Attention'
            ELSE 'Hibernating'
        END AS customer_segment
    FROM rfm_scored
)
SELECT
    customer_segment,
    COUNT(*) AS customer_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS customer_share_pct,
    ROUND(SUM(monetary_value), 2) AS total_revenue,
    ROUND(SUM(monetary_value) * 100.0 / SUM(SUM(monetary_value)) OVER (), 2) AS revenue_share_pct,
    ROUND(AVG(recency_days), 1) AS avg_recency_days,
    ROUND(AVG(frequency), 2) AS avg_frequency,
    ROUND(AVG(monetary_value), 2) AS avg_monetary_value,
    ROUND(AVG(r_score), 2) AS avg_r_score,
    ROUND(AVG(m_score), 2) AS avg_m_score
FROM segmented
GROUP BY customer_segment
ORDER BY total_revenue DESC;