-- 02_cohort_retention.sql
-- Monthly Customer Cohort Retention using customer_unique_id

WITH customer_orders AS (
    SELECT DISTINCT
        c.customer_unique_id,
        strftime('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM orders o
    INNER JOIN customers c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
      AND o.order_purchase_timestamp IS NOT NULL
),
first_purchase AS (
    SELECT
        customer_unique_id,
        MIN(order_month) AS cohort_month
    FROM customer_orders
    GROUP BY customer_unique_id
),
cohort_activity AS (
    SELECT
        fp.cohort_month,
        (CAST(substr(co.order_month, 1, 4) AS INTEGER) - CAST(substr(fp.cohort_month, 1, 4) AS INTEGER)) * 12
        + (CAST(substr(co.order_month, 6, 2) AS INTEGER) - CAST(substr(fp.cohort_month, 6, 2) AS INTEGER)) AS month_index,
        COUNT(DISTINCT co.customer_unique_id) AS active_customers
    FROM customer_orders co
    INNER JOIN first_purchase fp
        ON co.customer_unique_id = fp.customer_unique_id
    WHERE fp.cohort_month BETWEEN '2017-01' AND '2018-08'
    GROUP BY fp.cohort_month, month_index
),
cohort_sizes AS (
    SELECT
        cohort_month,
        MAX(CASE WHEN month_index = 0 THEN active_customers END) AS cohort_size
    FROM cohort_activity
    GROUP BY cohort_month
)
SELECT
    ca.cohort_month,
    cs.cohort_size,
    ca.month_index,
    ca.active_customers,
    ROUND(ca.active_customers * 100.0 / NULLIF(cs.cohort_size, 0), 2) AS retention_pct
FROM cohort_activity ca
INNER JOIN cohort_sizes cs
    ON ca.cohort_month = cs.cohort_month
WHERE ca.month_index BETWEEN 0 AND 12
ORDER BY ca.cohort_month, ca.month_index;