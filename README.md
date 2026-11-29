# Kitab mağazası: data pipeline

Kiçik onlayn kitab mağazasının CSV fayllarını təmizləyib PostgreSQL-ə yükləyən, təkrar işə salına bilən pipeline.

## Layihənin quruluşu

```
data/                  # mənbə CSV faylları
pipeline/load.py       # təmizləmə və yükləmə skripti
sql/schema.sql         # cədvəllərin strukturu
sql/q1_...q5_*.sql     # 5 analitik sorğu
docker-compose.yml     # PostgreSQL 16
requirements.txt
```

## Necə işə salmaq

Tələblər: Docker Desktop, Python 3.10+.

```bash
# 1) Verilənlər bazasını işə salın
docker compose up -d
docker compose ps            # bookstore_db "healthy" olmalıdır

# 2) Asılılıqları quraşdırın
pip install -r requirements.txt

# 3) Məlumatı təmizləyib yükləyin
python pipeline/load.py
```

Skript təkrar işə salına bilər: ikinci işə salmada sətir sayları dəyişmir.
Bağlantı parametrləri default olaraq `docker-compose.yml` ilə üst-üstə düşür
(`localhost:5432`, istifadəçi/parol/baza: `bookstore`). Lazım olsa `DB_HOST`, `DB_PORT`,
`DB_NAME`, `DB_USER`, `DB_PASSWORD` mühit dəyişənləri ilə dəyişmək olar.

**Bonus: inkremental yükləmə.** 1 noyabr faylını mövcud məlumatın üzərinə yükləmək üçün:

```bash
python pipeline/load.py --incremental orders_2026_11_01.csv
```

Yeni sifarişlər əlavə olunur, statusu dəyişmiş köhnə sifarişlər yenilənir. Aşağıdakı
"Bonus" bölməsinə baxın.

SQL sorğusunu işlətmək üçün (PowerShell):

```powershell
Get-Content sql/q1_monthly_revenue.sql | docker exec -i bookstore_db psql -U bookstore -d bookstore
```

Linux/Mac:

```bash
docker exec -i bookstore_db psql -U bookstore -d bookstore < sql/q1_monthly_revenue.sql
```

## Model

Ulduz sxemi: bir fakt cədvəli, iki ölçü cədvəli və bir karantin cədvəli.

| Cədvəl | Rol | Qeyd |
|---|---|---|
| `fact_orders` | Fakt: hər sətir bir sifariş | `revenue = quantity * unit_price` (avtomatik hesablanan sütun), `order_date` ay üzrə qruplaşdırma üçün |
| `dim_customers` | Ölçü: müştərilər | `customer_id` açardır |
| `dim_products` | Ölçü: kitablar | `product_id` açardır |
| `rejected_orders` | Karantin: etibarlı olmayan sifarişlər | `reject_reason` sütununda səbəb yazılır, dəyərlər xam mətn kimi saxlanır |

Niyə belə:
- **Ulduz sxemi** analitik sorğuları sadə edir: fakt cədvəli ölçü cədvəllərinə `JOIN` olunur.
- **Məhdudiyyətlər** (`PRIMARY KEY`, `FOREIGN KEY`, `CHECK`) təmizləmədə səhv buraxılsa belə çirkli sətrin bazaya düşməsinin qarşısını alır (məsələn, `quantity > 0`, status yalnız `completed/cancelled/refunded`).
- **Karantin cədvəli** sətirləri sakitcə atmaq əvəzinə saxlayır, beləliklə nəyin kənarda qaldığı və niyə qaldığı görünür.
- Ayrıca tarix ölçüsü (`dim_date`) qurmadım: məlumat 3 aydır və `order_date` sütunu kifayətdir.

## Tapdığım məlumat problemləri və qərarlarım

### customers.csv (326 sətir, 320 unikal müştəri)

| Problem | Qərar | Səbəb |
|---|---|---|
| 6 `customer_id` iki dəfə yazılıb, fərq yalnız ad registrindədir (`Elnur Həsənli` / `ELNUR HƏSƏNLI`) | Hər id-dən bir sətir saxlandı, bütöv böyük hərflə yazılmış variant atıldı | Eyni müştəridir. Böyük hərfli variant formatlama səhvi kimi görünür |
| Şəhər adları 15 fərqli yazılışda (`Bakı`, `Baki`, `BAKU`, ` Bakı`, `baku `, `GANJA`, `Sheki`...) | Boşluqlar silindi, diakritiklər və registr sadələşdirildi, xəritə ilə 5 standart ada gətirildi: Bakı, Gəncə, Sumqayıt, Şəki, Lənkəran | Şəhər üzrə qruplaşdırma düzgün işləməsi üçün |
| 3 tarix formatı (`2024-07-04`, `19.06.2025`, `14/03/2025`) | `DATE` tipinə çevrildi. Nöqtəli və maillı formatlar gün.ay.il kimi oxundu | `31.12.2024` kimi nümunələr bunu təsdiqləyir |
| 21 müştərinin e-poçtu boşdur | `NULL` saxlandı | Dəyəri uydurmaq olmaz |

### products.csv (60 kitab)

| Problem | Qərar | Səbəb |
|---|---|---|
| Kateqoriyalar 11 fərqli yazılışda (`Biznes`, `biznes `, `TARIX`, `IT`, `texnologiya`, `BƏDİİ`...) | 5 kateqoriyaya gətirildi: Biznes, Tarix, Texnologiya, Uşaq kitabları, Bədii ədəbiyyat. `IT` Texnologiyaya aid edildi | Kateqoriya üzrə hesabat üçün. `IT` və `texnologiya` eyni mənadadır (fərziyyədir) |
| Qiymətlər `22 AZN`, `25,00`, `12.5 AZN` kimi yazılıb | `AZN` silindi, vergül nöqtəyə çevrildi, `NUMERIC(10,2)` | Rəqəm kimi hesablamaq üçün |
| P001 və P045-də qiymət boşdur | Sifarişlərdəki `unit_price` ilə dolduruldu (P001: 12.50, P045: 18.00) | Sifarişlərdə qiymət məhsul cədvəli ilə 0 uyğunsuzluqla üst-üstə düşür və hər məhsulun qiyməti sifarişlərdə eynidir |

### orders_2026_08_10.csv (2425 sətir)

| Problem | Qərar | Səbəb |
|---|---|---|
| 25 sətir tam təkrardır (eyni `order_id`, eyni məzmun) | Biri saxlandı | Saxlanılmasa gəlir iki dəfə sayılardı. Eyni id fərqli məzmunla təkrarlansaydı, skript dayanardı (belə hal yoxdur) |
| Status `completed`, `Completed`, `COMPLETED` | Kiçik hərfə salındı: `completed`, `cancelled`, `refunded` | Eyni mənadır |
| 3 vaxt formatı (`2026-10-28T03:29:40`, `2026-09-06 17:19:32`, `05.10.2026 22:15`) | `TIMESTAMP`-a çevrildi, nöqtəli format gün.ay.il oxundu | Tarixlər avqust-oktyabr arasındadır, `31.10.2026` kimi dəyərlər formatı təsdiqləyir |
| 44 sifarişdə `customer_id` boşdur | Sifariş saxlandı, `customer_id = NULL` | Gəlir realdır, müştərisi bəlli deyil deyə itirmək olmaz. Şəhər üzrə sorğuda "Naməlum" kimi göstərilir |
| 27 sətirdə `P999` kodu var, belə kitab `products.csv`-də yoxdur | `rejected_orders`-ə qoyuldu (`unknown_product`) | Kateqoriyası və adı bəlli deyil, hesabatları çirkləndirməsin. Alternativ "Naməlum kitab" kimi yükləmək idi, lakin mənşəyi bəlli olmayan sifarişin gəlirini rəqəmlərə qatmamağı seçdim |
| 18 sətirdə miqdar mənfidir (`-1`...`-4`), onlardan bir qismi `completed` | `rejected_orders`-ə qoyuldu (`non_positive_quantity`) | Səbəbi bəlli deyil (daxiletmə səhvi, yoxsa geri qaytarma?). Gümanla `abs()` etmək yanlış gəlir yarada bilər |

Nəticə: 2425 sətirdən təkrarlar çıxdıqdan sonra 2400 unikal sifariş qalır. 2357-si
`fact_orders`-ə, 43-ü `rejected_orders`-ə düşüb (25 naməlum məhsul, 17 mənfi miqdar, 1 hər ikisi).

## Gəlir qərarı

Gəlirə **yalnız `completed`** sifarişlər daxildir. Ləğv olunmuş sifarişdə pul alınmır,
geri qaytarılmış sifarişdə pul geri verilir.

## SQL sualları və nəticələr

Aşağıdakı nəticələr **əsas yükləmədən** (ilk 3 fayl, `python pipeline/load.py`) sonrakı vəziyyətə aiddir.
Bütün nəticələr `completed` sifarişlər üzrədir (4-cü sual istisnadır, aşağıda qeyd olunub).
Aylıq gəlirlərin cəmi də, şəhər gəlirlərinin cəmi də **45 239.00 AZN** edir.

### 1. Aylıq gəlir və sifariş sayı (`sql/q1_monthly_revenue.sql`)

| Ay | Gəlir (AZN) | Sifariş sayı |
|---|---|---|
| 2026-08 | 15 406.60 | 649 |
| 2026-09 | 14 678.80 | 608 |
| 2026-10 | 15 153.60 | 669 |

### 2. Gəlirə görə top 5 kitab (`sql/q2_top5_books.sql`)

| Kitab | Kateqoriya | Gəlir (AZN) |
|---|---|---|
| Kitab 38 (P038) | Tarix | 2 100.00 |
| Kitab 22 (P022) | Texnologiya | 1 680.00 |
| Kitab 7 (P007) | Biznes | 1 505.00 |
| Kitab 53 (P053) | Tarix | 1 435.20 |
| Kitab 6 (P006) | Biznes | 1 375.40 |

### 3. Şəhər üzrə gəlir və müştəri sayı (`sql/q3_city_revenue.sql`)

`musteri_sayi`: şəhərdə qeydiyyatda olan müştərilər. `alan_musteri_sayi`: ən azı bir
`completed` sifariş verənlər. Müştərisi bəlli olmayan sifarişlər "Naməlum" sətrindədir ki, cəm gəlir 1-ci sorğu ilə üst-üstə düşsün.

| Şəhər | Gəlir (AZN) | Müştəri sayı | Alan müştəri sayı |
|---|---|---|---|
| Bakı | 25 098.40 | 182 | 181 |
| Gəncə | 7 404.40 | 55 | 55 |
| Sumqayıt | 6 885.00 | 51 | 51 |
| Şəki | 3 358.20 | 21 | 21 |
| Lənkəran | 1 626.80 | 11 | 11 |
| Naməlum | 866.20 | 0 | 0 |

### 4. 1-dən çox sifariş verən müştərilər (`sql/q4_repeat_customers.sql`)

Statusdan asılı olmayaraq bütün verilmiş sifarişlər sayıldı (sifariş verilib, sonradan ləğv olunması bunu dəyişmir).
Məxrəc: bütün 320 müştəri.

| Ümumi müştəri | 1-dən çox sifariş verən | Faiz |
|---|---|---|
| 320 | 318 | 99.4% |

Məlumat uydurmadır və hər müştəriyə orta hesabla təxminən 7 sifariş düşür, buna görə faiz yüksəkdir.

### 5. Hər kateqoriyada gəlirə görə 1-ci kitab (`sql/q5_top_book_per_category.sql`)

Window function: `RANK() OVER (PARTITION BY category ORDER BY gelir DESC)`.

| Kateqoriya | Kitab | Gəlir (AZN) |
|---|---|---|
| Biznes | Kitab 7 (P007) | 1 505.00 |
| Bədii ədəbiyyat | Kitab 29 (P029) | 1 232.00 |
| Tarix | Kitab 38 (P038) | 2 100.00 |
| Texnologiya | Kitab 22 (P022) | 1 680.00 |
| Uşaq kitabları | Kitab 3 (P003) | 1 144.00 |

## Idempotentlik (təkrar işə salma)

İki səviyyədə təmin olunur:
1. Hər cədvəldə `PRIMARY KEY` var (`order_id`, `customer_id`, `product_id`).
2. Skript `INSERT ... ON CONFLICT DO UPDATE` (upsert) ilə yazır: eyni açar varsa sətir yenilənir, əlavə olunmur.

Bütün yükləmə tək tranzaksiyadadır: ortada xəta olsa, hamısı geri qaytarılır.

Tam yükləmə (`python pipeline/load.py`) sifariş cədvəllərini (`fact_orders`, `rejected_orders`) əvvəlcə
təmizləyib sıfırdan yenidən qurur. Bu qərarın səbəbi: tam yükləməni inkremental yükləmədən sonra təkrar
işlətsək, upsert 8 yenilənmiş statusu köhnə fayldakı `completed`-ə qaytarardı, 60 yeni sifariş isə
qalardı və baza qarışıq vəziyyətdə olardı. Beləliklə tam yükləmə həmişə eyni nəticə verir.

## Bonus: inkremental yükləmə

`orders_2026_11_01.csv` faylında 68 sətir var: 60 yeni sifariş və 8 köhnə sifariş (statusu `completed`-dən
`refunded`-ə dəyişib, digər sütunlar eynidir).

```bash
python pipeline/load.py --incremental orders_2026_11_01.csv
```

Skript fayla eyni təmizləmə qaydalarını tətbiq edir, müştəri və kitab siyahısını bazadan oxuyur, sonra
`order_id` üzrə upsert edir. Çıxış:

```
  yeni sifariş: 60
  statusu dəyişən sifariş: 8
    O000610: completed -> refunded
    ... (cəmi 8)
  rədd olunan: 0
  fact_orders cəmi: 2417 sətir
```

Eyni əmri ikinci dəfə işlətsəniz: `yeni sifariş: 0`, `statusu dəyişən sifariş: 0`, `fact_orders` yenə 2417
(ikiləşmə yoxdur).

İnkremental yükləmədən sonra gəlir dəyişir (8 sifariş gəlirdən çıxdı, yeni sifarişlər əlavə olundu):

| Ay | Gəlir (AZN) | Sifariş sayı |
|---|---|---|
| 2026-08 | 15 369.60 | 647 |
| 2026-09 | 14 630.30 | 605 |
| 2026-10 | 15 102.60 | 666 |
| 2026-11 | 941.10 | 50 |

Ümumi `completed` gəlir 45 239.00-dan 46 043.60 AZN-ə dəyişdi. Top 5 kitabın ardıcıllığı da dəyişdi:
Kitab 6 (1 465.10) beşinci yerdən dördüncüyə, Kitab 53 (1 435.20) dördüncüdən beşinciyə düşdü.
Kateqoriya liderləri dəyişmədi, yalnız gəlir rəqəmləri artdı.

## Daha çox vaxtım olsaydı

- `P999` və mənfi miqdarlı sətirlərin səbəbini məlumatın sahibindən soruşardım.
- Yükləmədən sonra avtomatik məlumat keyfiyyəti yoxlamaları əlavə edərdim.
- Təmizləmə funksiyaları üçün testlər yazardım.
- Skripti də Docker-ə qoyardım ki, hər şey bir əmrlə (`docker compose up`) işə düşsün.

## Sərf olunan vaxt və AI istifadəsi

- Tapşırığa təxminən 4-5 saat sərf etdim.
- - AI alətlərindən (Claude) istifadə etdim: məlumat fayllarındakı problemləri araşdırmaq, təmizləmə skriptini, SQL sorğularını və README-ni hazırlamaq, həmçinin kodu addım-addım başa düşmək üçün. Təmizləmə qərarlarını (məsələn, mənfi miqdar və P999 sətirlərinin karantinə qoyulması, gəlirə yalnız completed sifarişlərin daxil edilməsi) özüm seçdim və kodu işlədib nəticələri yoxladım.
