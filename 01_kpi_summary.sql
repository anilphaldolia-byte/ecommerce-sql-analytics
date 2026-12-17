-- 01_kpi_summary.sql
-- Monthly Executive KPIs: Orders, Customers, GMV, AOV, MoM Growth, Cumulative Revenue

WITH order_revenue AS (
    SELECT
        order_id,
        SUM(price) AS item_value,
        SUM(freight_value) AS freight_total,
        SUM(price + freight_value) AS order_gmv
    FROM order_items
    GROUP BY order_id
),
monthly_metrics AS (
    SELECT
        strftime('%Y-%m', o.order_purchase_timestamp) AS order_month,
        COUNT(DISTINCT o.order_id) AS total_orders,
        COUNT(DISTINCT c.customer_unique_id) AS active_customers,
        ROUND(SUM(r.order_gmv), 2) AS total_revenue,
        ROUND(SUM(r.item_value), 2) AS total_item_sales,
        ROUND(SUM(r.freight_total), 2) AS total_freight,
        ROUND(SUM(r.order_gmv) * 1.0 / NULLIF(COUNT(DISTINCT o.order_id), 0), 2) AS aov
    FROM orders o
    INNER JOIN customers c
        ON o.customer_id = c.customer_id
    INNER JOIN order_revenue r
        ON o.order_id = r.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_purchase_timestamp IS NOT NULL
    GROUP BY order_month
)
SELECT
    order_month,
    total_orders,
    active_customers,
    total_revenue,
    total_item_sales,
    total_freight,
    aov,
    LAG(total_revenue) OVER (ORDER BY order_month) AS prev_month_revenue,
    ROUND(
        (total_revenue - LAG(total_revenue) OVER (ORDER BY order_month)) * 100.0
        / NULLIF(LAG(total_revenue) OVER (ORDER BY order_month), 0),
        2
    ) AS mom_growth_pct,
    ROUND(
        SUM(total_revenue) OVER (
            ORDER BY order_month
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ),
        2
    ) AS cumulative_revenue
FROM monthly_metrics
ORDER BY order_month;