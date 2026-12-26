from pathlib import Path
import time
import duckdb

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_TSV_PATH = (BASE_DIR / "merrec_raw_clean_delim.tsv").as_posix()

t0 = time.time()
con = duckdb.connect(str(BASE_DIR / "merrec.duckdb"))

print("1/6: Читання сирих даних і створення dim_item...")
con.execute(f"""
    CREATE OR REPLACE TABLE raw_events AS
    SELECT * FROM read_csv(
        '{RAW_TSV_PATH}',
        delim='\t', header=false,
        columns={{
            'user_id':'UBIGINT','stime':'TIMESTAMP','session_id':'VARCHAR','sequence_id':'VARCHAR',
            'sequence_length':'USMALLINT','event_id':'VARCHAR','item_id':'UINTEGER','product_id':'VARCHAR',
            'name':'VARCHAR','price':'DOUBLE','c0_name':'VARCHAR','c0_id':'USMALLINT',
            'c1_name':'VARCHAR','c1_id':'USMALLINT','c2_name':'VARCHAR','c2_id':'USMALLINT',
            'brand_name':'VARCHAR','brand_id':'UINTEGER','item_condition_id':'UTINYINT',
            'item_condition_name':'VARCHAR','size_name':'VARCHAR','size_id':'USMALLINT',
            'color':'VARCHAR','shipper_id':'UTINYINT','shipper_name':'VARCHAR'
        }}
    );
""")

con.execute("""
    CREATE OR REPLACE TABLE dim_item AS
    SELECT
        item_id,
        MAX(product_id) AS product_id,
        MAX(name) AS name,
        MAX(price) AS price,
        MAX(c0_id) AS c0_id,
        MAX(c0_name) AS c0_name,
        MAX(c1_id) AS c1_id,
        COALESCE(MAX(c1_name), 'Unknown') AS c1_name,
        MAX(c2_id) AS c2_id,
        COALESCE(MAX(c2_name), 'Unknown') AS c2_name,
        MAX(brand_id) AS brand_id,
        CASE WHEN MAX(brand_id) = 0 THEN 'Unbranded' ELSE COALESCE(MAX(brand_name), 'Unknown') END AS brand_name,
        MAX(item_condition_id) AS item_condition_id,
        CASE WHEN MAX(item_condition_id) = 0 THEN 'Unknown' ELSE COALESCE(MAX(item_condition_name), 'Unknown') END AS item_condition_name,
        MAX(size_id) AS size_id,
        MAX(size_name) AS size_name,
        MAX(color) AS color,
        MAX(shipper_id) AS shipper_id,
        MAX(shipper_name) AS shipper_name
    FROM raw_events
    GROUP BY item_id;
""")

print("2/6: Створення clean_events...")
con.execute("""
    CREATE OR REPLACE TABLE clean_events AS
    SELECT DISTINCT
        user_id,
        stime,
        CAST(stime AS DATE) AS event_date,
        strftime(stime, '%Y-%m') AS event_ym,
        session_id,
        sequence_id,
        sequence_length,
        event_id,
        item_id,
        price,
        c0_id,
        c1_id,
        brand_id,
        item_condition_id,
        shipper_id
    FROM raw_events;
""")

print("3/6: Створення mart_user_summary...")
con.execute("""
    CREATE OR REPLACE TABLE mart_user_summary AS
    SELECT
        user_id,
        MIN(event_date) AS first_seen_dt,
        strftime(MIN(event_date), '%Y-%m') AS first_seen_ym,
        CASE WHEN strftime(MIN(event_date), '%Y-%m') = '2023-05' THEN 1 ELSE 0 END AS is_left_truncated,
        COUNT(*) AS total_events,
        COUNT(DISTINCT event_ym) AS active_months,
        COUNT(DISTINCT session_id) AS distinct_sessions_within_user,
        SUM(CASE WHEN event_id = 'buy_comp' THEN 1 ELSE 0 END) AS buy_events,
        COUNT(DISTINCT CASE WHEN event_id = 'buy_comp' THEN item_id END) AS items_bought,
        COUNT(DISTINCT CASE WHEN event_id = 'buy_comp' THEN event_ym END) AS buy_months,
        COALESCE(SUM(CASE WHEN event_id = 'buy_comp' THEN price END), 0.00) AS listed_gmv_usd
    FROM clean_events
    GROUP BY user_id;
""")

print("4/6: Створення mart_monthly_funnel...")
con.execute("""
    CREATE OR REPLACE TABLE mart_monthly_funnel AS
    SELECT
        event_ym,
        COUNT(DISTINCT event_date) AS days_observed,
        COUNT(*) AS total_events,
        COUNT(DISTINCT user_id) AS uniq_users,
        COUNT(DISTINCT user_id || '_' || session_id) AS uniq_user_sessions,
        SUM(CASE WHEN event_id = 'item_view' THEN 1 ELSE 0 END) AS item_views,
        SUM(CASE WHEN event_id = 'item_like' THEN 1 ELSE 0 END) AS item_likes,
        SUM(CASE WHEN event_id = 'item_add_to_cart_tap' THEN 1 ELSE 0 END) AS cart_taps,
        SUM(CASE WHEN event_id = 'offer_make' THEN 1 ELSE 0 END) AS offers_made,
        SUM(CASE WHEN event_id = 'buy_start' THEN 1 ELSE 0 END) AS buy_starts,
        SUM(CASE WHEN event_id = 'buy_comp' THEN 1 ELSE 0 END) AS buy_comps,
        ROUND(100.0 * SUM(CASE WHEN event_id = 'buy_comp' THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN event_id = 'buy_start' THEN 1 ELSE 0 END), 0), 2) AS checkout_comp_pct,
        ROUND(COALESCE(SUM(CASE WHEN event_id = 'buy_comp' THEN price END), 0.00), 2) AS listed_gmv_usd
    FROM clean_events
    GROUP BY event_ym
    ORDER BY event_ym;
""")

print("5/6: Створення mart_first_seen_retention...")
con.execute("""
    CREATE OR REPLACE TABLE mart_first_seen_retention AS
    WITH um AS (
        SELECT DISTINCT user_id, event_ym,
               CAST(event_ym || '-01' AS DATE) AS ym_dt
        FROM clean_events
    ),
    coh AS (
        SELECT
            u.first_seen_ym AS cohort_ym,
            u.is_left_truncated,
            (YEAR(um.ym_dt) - YEAR(CAST(u.first_seen_ym || '-01' AS DATE))) * 12 +
            (MONTH(um.ym_dt) - MONTH(CAST(u.first_seen_ym || '-01' AS DATE))) AS month_num,
            COUNT(DISTINCT um.user_id) AS active_users
        FROM mart_user_summary u
        JOIN um ON um.user_id = u.user_id
        GROUP BY 1, 2, 3
    ),
    base AS (
        SELECT cohort_ym, active_users AS m0_users
        FROM coh
        WHERE month_num = 0
    )
    SELECT
        c.cohort_ym,
        c.is_left_truncated,
        b.m0_users,
        c.month_num,
        c.active_users,
        ROUND(100.0 * c.active_users / b.m0_users, 2) AS retention_pct
    FROM coh c
    JOIN base b ON b.cohort_ym = c.cohort_ym
    ORDER BY c.cohort_ym, c.month_num;
""")

print("6/6: Створення mart_category_shipping_perf...")
con.execute("""
    CREATE OR REPLACE TABLE mart_category_shipping_perf AS
    SELECT
        e.event_ym,
        d.c0_name,
        d.shipper_name,
        d.item_condition_id,
        d.item_condition_name,
        CASE
            WHEN e.price < 15  THEN '01_under_15'
            WHEN e.price < 30  THEN '02_15_to_29'
            WHEN e.price < 60  THEN '03_30_to_59'
            WHEN e.price < 120 THEN '04_60_to_119'
            ELSE '05_120_plus'
        END AS price_band,
        COUNT(*) AS events,
        SUM(CASE WHEN e.event_id = 'item_view' THEN 1 ELSE 0 END) AS item_views,
        SUM(CASE WHEN e.event_id = 'item_like' THEN 1 ELSE 0 END) AS item_likes,
        SUM(CASE WHEN e.event_id = 'offer_make' THEN 1 ELSE 0 END) AS offers_made,
        SUM(CASE WHEN e.event_id = 'buy_start' THEN 1 ELSE 0 END) AS buy_starts,
        SUM(CASE WHEN e.event_id = 'buy_comp' THEN 1 ELSE 0 END) AS buy_comps,
        ROUND(COALESCE(SUM(CASE WHEN e.event_id = 'buy_comp' THEN e.price END), 0.00), 2) AS listed_gmv_usd
    FROM clean_events e
    JOIN dim_item d ON d.item_id = e.item_id
    GROUP BY 1, 2, 3, 4, 5, 6;
""")

print("\n--- КОНТРОЛЬНА ЗВІРКА ---")
for tbl in [
    'raw_events',
    'clean_events',
    'dim_item',
    'mart_user_summary',
    'mart_monthly_funnel',
    'mart_first_seen_retention',
    'mart_category_shipping_perf',
]:
    cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    print(f"{tbl:30s}: {cnt:,}")

print(f"\nГОТОВО! Усе зібрано в merrec.duckdb за {time.time() - t0:.1f} сек.")
con.close()