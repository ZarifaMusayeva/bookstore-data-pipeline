-- Sual 4: Müştərilərin neçə faizi 1-dən çox sifariş verib?
-- Qərar: sifarişin statusundan asılı olmayaraq verilmiş sifarişlər sayılır
-- (müştəri sifariş verib, sonradan ləğv edilməsi bunu dəyişmir).
-- Məxrəc: dim_customers-dəki bütün müştərilər (heç sifariş verməyənlər də daxil).
WITH say AS (
    SELECT c.customer_id, COUNT(f.order_id) AS sifaris_sayi
    FROM dim_customers c
    LEFT JOIN fact_orders f USING (customer_id)
    GROUP BY c.customer_id
)
SELECT
    COUNT(*)                                       AS umumi_musteri,
    COUNT(*) FILTER (WHERE sifaris_sayi > 1)       AS tekrar_musteri,
    ROUND(100.0 * COUNT(*) FILTER (WHERE sifaris_sayi > 1) / COUNT(*), 1) AS faiz
FROM say;
