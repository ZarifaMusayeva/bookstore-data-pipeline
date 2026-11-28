import os
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
SCHEMA = BASE / "sql" / "schema.sql"

DB = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    dbname=os.getenv("DB_NAME", "bookstore"),
    user=os.getenv("DB_USER", "bookstore"),
    password=os.getenv("DB_PASSWORD", "bookstore"),
)


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.strip())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s.replace("ı", "i").replace("İ", "I").lower()


def map_value(raw: str, mapping: dict, what: str) -> str:
    key = fold(raw)
    if key not in mapping:
        raise ValueError(f"Naməlum {what}: {raw!r}")
    return mapping[key]


CITY_MAP = {
    "baki": "Bakı", "baku": "Bakı",
    "gence": "Gəncə", "gəncə": "Gəncə", "ganja": "Gəncə",
    "sumqayit": "Sumqayıt", "sumgait": "Sumqayıt",
    "seki": "Şəki", "səki": "Şəki", "sheki": "Şəki",
    "lenkeran": "Lənkəran", "lənkəran": "Lənkəran",
}

CATEGORY_MAP = {
    "biznes": "Biznes",
    "tarix": "Tarix",
    "texnologiya": "Texnologiya", "it": "Texnologiya",
    "usaq kitablari": "Uşaq kitabları",
    "bədii": "Bədii ədəbiyyat", "bədii ədəbiyyat": "Bədii ədəbiyyat",
}

STATUSES = {"completed", "cancelled", "refunded"}


def parse_date(s: str):
    s = s.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return pd.to_datetime(s, format="%Y-%m-%d").date()
    if re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", s):
        return pd.to_datetime(s, format="%d.%m.%Y").date()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", s):
        return pd.to_datetime(s, format="%d/%m/%Y").date()
    raise ValueError(f"Naməlum tarix formatı: {s!r}")


def parse_ts(s: str):
    s = s.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", s):
        return pd.to_datetime(s, format="%Y-%m-%dT%H:%M:%S")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", s):
        return pd.to_datetime(s, format="%Y-%m-%d %H:%M:%S")
    if re.fullmatch(r"\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}", s):
        return pd.to_datetime(s, format="%d.%m.%Y %H:%M")
    raise ValueError(f"Naməlum vaxt formatı: {s!r}")


def parse_price(s: str):
    s = s.replace("AZN", "").replace(",", ".").strip()
    return float(s) if s else None


def read_csv(name: str) -> pd.DataFrame:
    df = pd.read_csv(DATA / name, dtype=str, keep_default_na=False)
    return df.apply(lambda col: col.str.strip())


def clean_customers(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["city"] = df["city"].map(lambda v: map_value(v, CITY_MAP, "şəhər"))
    df["signup_date"] = df["signup_date"].map(parse_date)
    df["email"] = df["email"].replace("", None)
    df["_all_caps"] = df["full_name"] == df["full_name"].str.upper()
    df = df.sort_values(["customer_id", "_all_caps"]).drop_duplicates("customer_id")
    return df[["customer_id", "full_name", "city", "signup_date", "email"]]


def clean_products(df: pd.DataFrame, orders_raw: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["category"] = df["category"].map(lambda v: map_value(v, CATEGORY_MAP, "kateqoriya"))
    df["price"] = df["price"].map(parse_price)
    o = orders_raw.copy()
    o["unit_price"] = o["unit_price"].astype(float)
    for pid in df.loc[df["price"].isna(), "product_id"]:
        prices = o.loc[o["product_id"] == pid, "unit_price"].unique()
        if len(prices) != 1:
            raise ValueError(f"{pid} üçün qiyməti müəyyən etmək olmur: {prices}")
        df.loc[df["product_id"] == pid, "price"] = prices[0]
    return df[["product_id", "title", "category", "price"]]


def clean_orders(df: pd.DataFrame, product_ids: set, customer_ids: set):
    df = df.copy()
    df = df.drop_duplicates()
    if df["order_id"].duplicated().any():
        raise ValueError("Eyni order_id fərqli məzmunla təkrarlanır")

    df["status"] = df["status"].str.lower()
    bad = set(df["status"]) - STATUSES
    if bad:
        raise ValueError(f"Naməlum status: {bad}")

    qty = df["quantity"].astype(int)
    reasons = pd.Series("", index=df.index)
    reasons[qty <= 0] += "non_positive_quantity;"
    reasons[~df["product_id"].isin(product_ids)] += "unknown_product;"
    known_cust = df["customer_id"].isin(customer_ids) | (df["customer_id"] == "")
    reasons[~known_cust] += "unknown_customer;"

    rejected = df[reasons != ""].copy()
    rejected["reject_reason"] = reasons[reasons != ""].str.rstrip(";")

    ok = df[reasons == ""].copy()
    ok["order_ts"] = ok["order_ts"].map(parse_ts)
    ok["order_date"] = ok["order_ts"].dt.date
    ok["customer_id"] = ok["customer_id"].replace("", None)
    ok["quantity"] = ok["quantity"].astype(int)
    ok["unit_price"] = ok["unit_price"].astype(float)
    ok = ok[["order_id", "order_ts", "order_date", "customer_id", "product_id",
             "quantity", "unit_price", "status"]]
    return ok, rejected


def upsert(cur, table: str, df: pd.DataFrame, key: str, extra_update=None):
    cols = list(df.columns)
    updates = [c for c in cols if c != key]
    set_clause = ", ".join(f"{c} = EXCLUDED.{c}" for c in updates)
    if extra_update:
        set_clause += ", " + extra_update
    sql = (f"INSERT INTO {table} ({', '.join(cols)}) VALUES %s "
           f"ON CONFLICT ({key}) DO UPDATE SET {set_clause}")
    rows = [tuple(None if pd.isna(v) else v for v in r) for r in df.itertuples(index=False, name=None)]
    execute_values(cur, sql, rows, page_size=1000)


def incremental(filename: str):
    print(f"İnkremental yükləmə: {filename}")
    raw = read_csv(filename)
    conn = psycopg2.connect(**DB)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT product_id FROM dim_products")
            product_ids = {r[0] for r in cur.fetchall()}
            cur.execute("SELECT customer_id FROM dim_customers")
            customer_ids = {r[0] for r in cur.fetchall()}
            cur.execute("SELECT order_id, status FROM fact_orders")
            old_status = dict(cur.fetchall())

            orders, rejected = clean_orders(raw, product_ids, customer_ids)
            rejected = rejected.assign(source_file=filename)

            is_new = ~orders["order_id"].isin(old_status)
            changed = orders[~is_new & (orders["order_id"].map(old_status) != orders["status"])]
            print(f"  yeni sifariş: {int(is_new.sum())}")
            print(f"  statusu dəyişən sifariş: {len(changed)}")
            for _, r in changed.iterrows():
                print(f"    {r['order_id']}: {old_status[r['order_id']]} -> {r['status']}")
            print(f"  rədd olunan: {len(rejected)}")

            upsert(cur, "fact_orders", orders, "order_id")
            upsert(cur, "rejected_orders", rejected, "order_id", extra_update="loaded_at = now()")
            cur.execute("SELECT count(*) FROM fact_orders")
            print(f"  fact_orders cəmi: {cur.fetchone()[0]} sətir")
    finally:
        conn.close()
    print("Hazırdır.")


def main():
    print("Fayllar oxunur...")
    customers_raw = read_csv("customers.csv")
    products_raw = read_csv("products.csv")
    orders_raw = read_csv("orders_2026_08_10.csv")

    customers = clean_customers(customers_raw)
    products = clean_products(products_raw, orders_raw)
    orders, rejected = clean_orders(
        orders_raw, set(products["product_id"]), set(customers["customer_id"])
    )
    rejected = rejected.assign(source_file="orders_2026_08_10.csv")

    conn = psycopg2.connect(**DB)
    try:
        with conn, conn.cursor() as cur:
            cur.execute(SCHEMA.read_text(encoding="utf-8"))
            upsert(cur, "dim_customers", customers, "customer_id")
            upsert(cur, "dim_products", products, "product_id")
            cur.execute("TRUNCATE fact_orders, rejected_orders")
            upsert(cur, "fact_orders", orders, "order_id")
            upsert(cur, "rejected_orders", rejected, "order_id", extra_update="loaded_at = now()")
            for t in ["dim_customers", "dim_products", "fact_orders", "rejected_orders"]:
                cur.execute(f"SELECT count(*) FROM {t}")
                print(f"  {t}: {cur.fetchone()[0]} sətir")
    finally:
        conn.close()
    print("Hazırdır.")


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "--incremental":
            incremental(sys.argv[2])
        elif len(sys.argv) == 1:
            main()
        else:
            sys.exit("İstifadə: python pipeline/load.py [--incremental FAYL_ADI.csv]")
    except Exception as e:
        print(f"XƏTA: {e}", file=sys.stderr)
        sys.exit(1)
