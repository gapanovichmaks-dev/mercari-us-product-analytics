from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent

import duckdb
import os

os.makedirs(str(BASE_DIR / "reports"), exist_ok=True)
con = duckdb.connect(str(BASE_DIR / "merrec.duckdb"), read_only=True)

print("=== 1. ДОСТАВКА: BUYER vs SELLER PAYS ===")
df_ship = con.execute("""
    SELECT
        shipper_name,
        SUM(item_views) AS views,
        SUM(buy_starts) AS buy_starts,
        SUM(buy_comps) AS buy_comps,
        ROUND(100.0 * SUM(buy_comps) / NULLIF(SUM(buy_starts), 0), 2) AS checkout_conv_pct,
        ROUND(100.0 * SUM(buy_comps) / NULLIF(SUM(item_views), 0), 3) AS view_to_buy_pct,
        ROUND(SUM(listed_gmv_usd), 2) AS gmv_usd
    FROM mart_category_shipping_perf
    GROUP BY shipper_name
    ORDER BY gmv_usd DESC
""").df()
print(df_ship.to_string(index=False))
df_ship.to_csv(BASE_DIR / "reports" / "shipping_perf.csv", index=False)

print("\n=== 2. СТАН ТОВАРУ (item_condition) ===")
df_cond = con.execute("""
    SELECT
        item_condition_id,
        item_condition_name,
        SUM(item_views) AS views,
        SUM(buy_starts) AS buy_starts,
        SUM(buy_comps) AS buy_comps,
        ROUND(100.0 * SUM(buy_comps) / NULLIF(SUM(buy_starts), 0), 2) AS checkout_conv_pct,
        ROUND(100.0 * SUM(buy_comps) / NULLIF(SUM(item_views), 0), 3) AS view_to_buy_pct,
        ROUND(SUM(listed_gmv_usd), 2) AS gmv_usd
    FROM mart_category_shipping_perf
    GROUP BY item_condition_id, item_condition_name
    ORDER BY item_condition_id
""").df()
print(df_cond.to_string(index=False))
df_cond.to_csv(BASE_DIR / "reports" / "condition_perf.csv", index=False)

print("\n=== 3. ЧОМУ ВПАВ ЧЕКАУТ: СТРУКТУРА BUY_START ПО МІСЯЦЯХ ===")
df_mix = con.execute("""
    SELECT
        event_ym,
        SUM(buy_starts) AS total_buy_starts,
        SUM(buy_comps) AS total_buy_comps,
        ROUND(100.0 * SUM(buy_comps) / NULLIF(SUM(buy_starts), 0), 2) AS overall_conv_pct,
        ROUND(100.0 * SUM(CASE WHEN price_band = '05_120_plus' THEN buy_starts ELSE 0 END) / NULLIF(SUM(buy_starts), 0), 2) AS pct_starts_120_plus,
        ROUND(100.0 * SUM(CASE WHEN c0_name = 'Electronics' THEN buy_starts ELSE 0 END) / NULLIF(SUM(buy_starts), 0), 2) AS pct_starts_electronics,
        ROUND(100.0 * SUM(CASE WHEN shipper_name = 'Seller' THEN buy_starts ELSE 0 END) / NULLIF(SUM(buy_starts), 0), 2) AS pct_starts_seller_pays
    FROM mart_category_shipping_perf
    GROUP BY event_ym
    ORDER BY event_ym
""").df()
print(df_mix.to_string(index=False))
df_mix.to_csv(BASE_DIR / "reports" / "checkout_mix_by_month.csv", index=False)

print("\n=== 4. ЧАСТКА ПОКУПОК ЧЕРЕЗ ОФФЕРИ (offer_make) ТА БЕЗ ПЕРЕГЛЯДУ ===")
df_offers = con.execute("""
    WITH item_user_flags AS (
        SELECT
            user_id,
            item_id,
            MAX(CASE WHEN event_id = 'item_view' THEN 1 ELSE 0 END) AS has_view,
            MAX(CASE WHEN event_id = 'offer_make' THEN 1 ELSE 0 END) AS has_offer,
            MAX(CASE WHEN event_id = 'buy_start' THEN 1 ELSE 0 END) AS has_buy_start,
            MAX(CASE WHEN event_id = 'buy_comp' THEN 1 ELSE 0 END) AS has_buy_comp
        FROM clean_events
        GROUP BY user_id, item_id
    )
    SELECT
        has_offer,
        has_view,
        COUNT(*) AS user_item_pairs,
        SUM(has_buy_start) AS buy_starts,
        SUM(has_buy_comp) AS buy_comps,
        ROUND(100.0 * SUM(has_buy_comp) / NULLIF(COUNT(*), 0), 2) AS pair_to_buy_pct
    FROM item_user_flags
    WHERE has_buy_comp = 1 OR has_offer = 1
    GROUP BY has_offer, has_view
    ORDER BY has_offer DESC, has_view DESC
""").df()
print(df_offers.to_string(index=False))
df_offers.to_csv(BASE_DIR / "reports" / "offers_vs_views.csv", index=False)

print("\nГОТОВО! Усі додаткові звіти збережено в reports/")
con.close()