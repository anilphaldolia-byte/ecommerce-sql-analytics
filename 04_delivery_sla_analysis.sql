-- 04_delivery_sla_analysis.sql
-- Delivery Delay vs. Customer Review Score Impact

WITH order_review_agg AS (
    SELECT
        order_id,
        AVG(review_score) AS avg_order_review,
        MAX(CASE WHEN review_score = 1 THEN 1.0 ELSE 0.0 END) AS has_1_star,
        MAX(CASE WHEN review_score = 5 THEN 1.0 ELSE 0.0 END) AS has_5_star
    FROM order_reviews
    WHERE review_score IS NOT NULL
    GROUP BY order_id
),
sla_calc AS (
    SELECT
        o.order_id,
        CAST(ROUND(julianday(date(o.order_delivered_customer_date)) - julianday(date(o.order_estimated_delivery_date)), 0) AS INTEGER) AS delay_days,
        julianday(o.order_delivered_customer_date) - julianday(o.order_purchase_timestamp) AS actual_delivery_days,
        r.avg_order_review,
        r.has_1_star,
        r.has_5_star
    FROM orders o
    INNER JOIN order_review_agg r
        ON o.order_id = r.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_purchase_timestamp IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
),
bucketed AS (
    SELECT
        CASE
            WHEN delay_days <= -7 THEN 'Early (7+ days)'
            WHEN delay_days BETWEEN -6 AND -1 THEN 'Early (1-6 days)'
            WHEN delay_days = 0 THEN 'On Time'
            WHEN delay_days BETWEEN 1 AND 3 THEN 'Late (1-3 days)'
            WHEN delay_days BETWEEN 4 AND 7 THEN 'Late (4-7 days)'
            ELSE 'Very Late (8+ days)'
        END AS delivery_bucket,
        CASE
            WHEN delay_days <= -7 THEN 1
            WHEN delay_days BETWEEN -6 AND -1 THEN 2
            WHEN delay_days = 0 THEN 3
            WHEN delay_days BETWEEN 1 AND 3 THEN 4
            WHEN delay_days BETWEEN 4 AND 7 THEN 5
            ELSE 6
        END AS sort_order,
        actual_delivery_days,
        avg_order_review,
        has_1_star,
        has_5_star
    FROM sla_calc
)
SELECT
    delivery_bucket,
    COUNT(*) AS order_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
    ROUND(AVG(actual_delivery_days), 1) AS avg_delivery_days,
    ROUND(AVG(avg_order_review), 2) AS avg_review_score,
    ROUND(AVG(has_1_star) * 100.0, 2) AS pct_1_star,
    ROUND(AVG(has_5_star) * 100.0, 2) AS pct_5_star
FROM bucketed
GROUP BY delivery_bucket, sort_order
ORDER BY sort_order;