CREATE TABLE IF NOT EXISTS dim_customers (
    customer_id  TEXT PRIMARY KEY,
    full_name    TEXT NOT NULL,
    city         TEXT NOT NULL,
    signup_date  DATE NOT NULL,
    email        TEXT           
);

-- Ölçü: kitablar
CREATE TABLE IF NOT EXISTS dim_products (
    product_id  TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    category    TEXT NOT NULL,
    price       NUMERIC(10, 2) NOT NULL CHECK (price > 0)
);

CREATE TABLE IF NOT EXISTS fact_orders (
    order_id     TEXT PRIMARY KEY,
    order_ts     TIMESTAMP NOT NULL,
    order_date   DATE NOT NULL,                            -- ay üzrə qruplaşdırmanı asanlaşdırır
    customer_id  TEXT REFERENCES dim_customers (customer_id),  -- NULL ola bilər (44 sifariş)
    product_id   TEXT NOT NULL REFERENCES dim_products (product_id),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   NUMERIC(10, 2) NOT NULL CHECK (unit_price > 0),
    status       TEXT NOT NULL CHECK (status IN ('completed', 'cancelled', 'refunded')),
    revenue      NUMERIC(12, 2) GENERATED ALWAYS AS (quantity * unit_price) STORED
);

CREATE INDEX IF NOT EXISTS idx_fact_orders_date     ON fact_orders (order_date);
CREATE INDEX IF NOT EXISTS idx_fact_orders_customer ON fact_orders (customer_id);
CREATE INDEX IF NOT EXISTS idx_fact_orders_product  ON fact_orders (product_id);

CREATE TABLE IF NOT EXISTS rejected_orders (
    order_id       TEXT PRIMARY KEY,
    order_ts       TEXT,
    customer_id    TEXT,
    product_id     TEXT,
    quantity       TEXT,
    unit_price     TEXT,
    status         TEXT,
    reject_reason  TEXT NOT NULL,
    source_file    TEXT,
    loaded_at      TIMESTAMP NOT NULL DEFAULT now()
);
