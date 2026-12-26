-- Demo 1: Correlated count. Compare repeated order lookups with a grouped join.
SELECT u.user_id, u.email,
       (SELECT COUNT(*) FROM orders o
        WHERE o.user_id = u.user_id AND o.total_amount > 1000) AS high_value_orders
FROM users u
WHERE u.tier = 'ENTERPRISE' AND u.user_id <= 200;

-- Demo 2: Date expression and sort. Look for a range predicate and index suggestion.
SELECT order_id, user_id, total_amount, order_date
FROM orders
WHERE EXTRACT(YEAR FROM order_date) = EXTRACT(YEAR FROM CURRENT_DATE)
  AND status = 'PENDING'
ORDER BY total_amount DESC
LIMIT 50;

-- Demo 3: Join and aggregation across the four tables.
SELECT u.country, p.category,
       COUNT(DISTINCT o.order_id) AS total_orders,
       SUM(oi.quantity * oi.unit_price) AS revenue
FROM users u
JOIN orders o ON o.user_id = u.user_id
JOIN order_items oi ON oi.order_id = o.order_id
JOIN products p ON p.product_id = oi.product_id
WHERE u.country = 'India'
  AND o.status = 'COMPLETED'
  AND p.category = 'Electronics'
GROUP BY u.country, p.category;
