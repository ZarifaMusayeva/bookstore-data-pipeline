-- Sual 3: Hər şəhər üzrə gəlir və müştəri sayı.
-- musteri_sayi        = şəhərdə qeydiyyatda olan müştərilər
-- alan_musteri_sayi   = həmin şəhərdən ən azı bir 'completed' sifariş verənlər
-- Müştərisi məlum olmayan sifarişlərin gəliri 'Naməlum' sətrində göstərilir ki,
-- cəm gəlir 1-ci sorğu ilə üst-üstə düşsün.
WITH gelir AS (
    SELECT c.city,
           SUM(f.revenue)                AS gelir,
           COUNT(DISTINCT f.customer_id) AS alan_musteri_sayi
    FROM fact_orders f
    LEFT JOIN dim_customers c USING (customer_id)
    WHERE f.status = 'completed'
    GROUP BY c.city
),
musteri AS (
    SELECT city, COUNT(*) AS musteri_sayi
    FROM dim_customers
    GROUP BY city
)
SELECT
    COALESCE(g.city, 'Naməlum')        AS seher,
    g.gelir,
    COALESCE(m.musteri_sayi, 0)        AS musteri_sayi,
    g.alan_musteri_sayi
FROM gelir g
FULL JOIN musteri m ON m.city = g.city
ORDER BY g.gelir DESC NULLS LAST;
