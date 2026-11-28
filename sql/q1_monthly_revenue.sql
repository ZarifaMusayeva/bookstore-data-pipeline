-- Sual 1: Hər ay üzrə ümumi gəlir və sifariş sayı.
-- Qərar: gəlirə yalnız 'completed' sifarişlər daxildir (ləğv və geri qaytarılan
-- sifarişlərdə pul mağazada qalmır). Sifariş sayı da yalnız tamamlanmışları göstərir.
SELECT
    date_trunc('month', order_date)::date AS ay,
    SUM(revenue)                          AS gelir,
    COUNT(*)                              AS sifaris_sayi
FROM fact_orders
WHERE status = 'completed'
GROUP BY 1
ORDER BY 1;
