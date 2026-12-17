-- 05_seller_pareto.sql
-- Seller Revenue Concentration (Pareto 80/20 Deciles)

WITH order_review_agg AS (
    SELECT
        order_id,
        AVG(review_score) AS avg_order_review
    FROM order_reviews
    WHERE review_score IS NOT NULL
    GROUP BY order_id
),
seller_stats AS (
    SELECT
        oi.seller_id,
        s.seller_state,
        COUNT(DISTINCT oi.order_id) AS total_orders,
        ROUND(SUM(oi.price + oi.freight_value), 2) AS seller_gmv,
        AVG(r.avg_order_review) AS avg_review_score
    FROM order_items oi
    INNER JOIN orders o
        ON oi.order_id = o.order_id
    INNER JOIN sellers s
        ON oi.seller_id = s.seller_id
    LEFT JOIN order_review_agg r
        ON oi.order_id = r.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY oi.seller_id, s.seller_state
),
seller_deciles AS (
    SELECT
        *,
        NTILE(10) OVER (ORDER BY seller_gmv DESC, seller_id) AS revenue_decile
    FROM seller_stats
),
decile_summary AS (
    SELECT
        revenue_decile,
        COUNT(*) AS seller_count,
        ROUND(SUM(seller_gmv), 2) AS decile_revenue,
        ROUND(AVG(seller_gmv), 2) AS avg_gmv_per_seller,
        ROUND(AVG(total_orders), 1) AS avg_orders_per_seller,
        ROUND(AVG(avg_review_score), 2) AS avg_review_score
    FROM seller_deciles
    GROUP BY revenue_decile
)
SELECT
    'Top ' || (revenue_decile * 10) || '% (Decile ' || revenue_decile || ')' AS seller_tier,
    seller_count,
    decile_revenue,
    ROUND(decile_revenue * 100.0 / SUM(decile_revenue) OVER (), 2) AS revenue_share_pct,
    ROUND(
        SUM(seller_count) OVER (ORDER BY revenue_decile) * 100.0
        / SUM(seller_count) OVER (),
        2
    ) AS cumulative_seller_pct,
    ROUND(
        SUM(decile_revenue) OVER (ORDER BY revenue_decile) * 100.0
        / SUM(decile_revenue) OVER (),
        2
    ) AS cumulative_revenue_pct,
    avg_gmv_per_seller,
    avg_orders_per_seller,
    avg_review_score
FROM decile_summary
ORDER BY revenue_decile;