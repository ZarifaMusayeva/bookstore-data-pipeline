-- Sual 2: Gəlirə görə ən çox satan 5 kitab (yalnız 'completed' sifarişlər).
SELECT
    p.product_id,
    p.title,
    p.category,
    SUM(f.revenue) AS gelir
FROM fact_orders f
JOIN dim_products p USING (product_id)
WHERE f.status = 'completed'
GROUP BY p.product_id, p.title, p.category
ORDER BY gelir DESC, p.product_id
LIMIT 5;
