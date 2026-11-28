-- Sual 5: Hər kateqoriyada gəlirə görə 1-ci yerdə olan kitab (window function).
-- Yalnız 'completed' sifarişlər. RANK() bərabərlik halında hər iki kitabı göstərir.
WITH kitab AS (
    SELECT p.category, p.product_id, p.title, SUM(f.revenue) AS gelir
    FROM fact_orders f
    JOIN dim_products p USING (product_id)
    WHERE f.status = 'completed'
    GROUP BY p.category, p.product_id, p.title
),
sirali AS (
    SELECT *, RANK() OVER (PARTITION BY category ORDER BY gelir DESC) AS yer
    FROM kitab
)
SELECT category, product_id, title, gelir
FROM sirali
WHERE yer = 1
ORDER BY category, product_id;
