from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent

import duckdb
import os

os.makedirs(str(BASE_DIR / "reports"), exist_ok=True)
con = duckdb.connect(str(BASE_DIR / "merrec.duckdb"), read_only=True)

print("=== 1. МІСЯЧНА ВОРОНКА ТА GMV (mart_monthly_funnel) ===")
df_funnel = con.execute("SELECT * FROM mart_monthly_funnel ORDER BY event_ym").df()
print(df_funnel.to_string(index=False))
df_funnel.to_csv(BASE_DIR / "reports" / "monthly_funnel.csv", index=False)

print("\n=== 2. КОГОРТНИЙ RETENTION (mart_first_seen_retention) ===")
df_ret = con.execute("""
    PIVOT mart_first_seen_retention
    ON month_num
    USING MAX(retention_pct)
    GROUP BY cohort_ym, is_left_truncated, m0_users
    ORDER BY cohort_ym
""").df()
print(df_ret.to_string(index=False))
df_ret.to_csv(BASE_DIR / "reports" / "cohort_retention.csv", index=False)

print("\n=== 3. ТОП-10 КАТЕГОРІЙ ЗА GMV ===")
df_cat = con.execute("""
    SELECT
        c0_name,
        SUM(item_views) AS views,
        SUM(buy_starts) AS buy_starts,
        SUM(buy_comps) AS buy_comps,
        ROUND(100.0 * SUM(buy_comps) / NULLIF(SUM(buy_starts), 0), 2) AS checkout_conv_pct,
        ROUND(SUM(listed_gmv_usd), 2) AS gmv_usd
    FROM mart_category_shipping_perf
    GROUP BY c0_name
    ORDER BY gmv_usd DESC
    LIMIT 10
""").df()
print(df_cat.to_string(index=False))
df_cat.to_csv(BASE_DIR / "reports" / "top_categories.csv", index=False)

print("\n=== 4. ЕФЕКТИВНІСТЬ ЗА ЦІНОВИМИ ДІАПАЗОНАМИ ===")
df_price = con.execute("""
    SELECT
        price_band,
        SUM(item_views) AS views,
        SUM(buy_starts) AS buy_starts,
        SUM(buy_comps) AS buy_comps,
        ROUND(100.0 * SUM(buy_comps) / NULLIF(SUM(item_views), 0), 3) AS view_to_buy_pct,
        ROUND(SUM(listed_gmv_usd), 2) AS gmv_usd
    FROM mart_category_shipping_perf
    GROUP BY price_band
    ORDER BY price_band
""").df()
print(df_price.to_string(index=False))
df_price.to_csv(BASE_DIR / "reports" / "price_bands.csv", index=False)

print("\nГОТОВО! Усі звіти збережено в reports/")
con.close()