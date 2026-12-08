-- =============================================================================
-- Analytical SQL Views & Business Queries for Retail Analytics
-- =============================================================================
USE retail_analytics_db;

-- Denormalized Transaction View combining all 4 relational tables
CREATE OR REPLACE VIEW vw_retail_transactions AS
SELECT
    o.order_id,
    o.order_date,
    c.customer_id,
    c.customer_name,
    c.email,
    c.city,
    c.registration_date,
    p.product_id,
    p.product_name,
    p.category,
    oi.item_id,
    oi.quantity,
    oi.unit_price,
    oi.discount,
    ROUND(oi.quantity * oi.unit_price * (1 - oi.discount), 2) AS total_amount,
    o.region,
    o.payment_method
FROM OrderItems oi
INNER JOIN Orders o ON oi.order_id = o.order_id
INNER JOIN Customers c ON o.customer_id = c.customer_id
INNER JOIN Products p ON oi.product_id = p.product_id;

-- Monthly Revenue & Order Summary
SELECT
    DATE_FORMAT(order_date, '%Y-%m') AS sales_month,
    COUNT(DISTINCT order_id) AS total_orders,
    SUM(quantity) AS total_units,
    ROUND(SUM(total_amount), 2) AS total_revenue
FROM vw_retail_transactions
GROUP BY DATE_FORMAT(order_date, '%Y-%m')
ORDER BY sales_month;

-- Category Performance Summary
SELECT
    category,
    COUNT(DISTINCT product_id) AS product_count,
    SUM(quantity) AS units_sold,
    ROUND(SUM(total_amount), 2) AS revenue,
    ROUND(AVG(discount) * 100, 2) AS avg_discount_pct
FROM vw_retail_transactions
GROUP BY category
ORDER BY revenue DESC;

-- Customer RFM Base Metrics
SELECT
    customer_id,
    customer_name,
    DATEDIFF((SELECT MAX(order_date) FROM Orders), MAX(order_date)) AS recency_days,
    COUNT(DISTINCT order_id) AS frequency,
    ROUND(SUM(total_amount), 2) AS monetary_value
FROM vw_retail_transactions
GROUP BY customer_id, customer_name
ORDER BY monetary_value DESC;
