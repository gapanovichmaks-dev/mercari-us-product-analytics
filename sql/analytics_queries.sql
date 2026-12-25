-- Mercari US Event Analytics (May - Oct 2023)
-- Engine: DuckDB

-- 1. Місячна воронка та GMV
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
    ROUND(
        100.0 * SUM(CASE WHEN event_id = 'buy_comp' THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN event_id = 'buy_start' THEN 1 ELSE 0 END), 0),
        2
    ) AS checkout_comp_pct,
    ROUND(COALESCE(SUM(CASE WHEN event_id = 'buy_comp' THEN price END), 0.00), 2) AS listed_gmv_usd
FROM clean_events
GROUP BY event_ym
ORDER BY event_ym;

-- 2. Когортний Retention (PIVOT за місяцями)
PIVOT mart_first_seen_retention
ON month_num
USING MAX(retention_pct)
GROUP BY cohort_ym, is_left_truncated, m0_users
ORDER BY cohort_ym;

-- 3. Топ-10 категорій за GMV та конверсією чекауту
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
LIMIT 10;

-- 4. Ефективність за ціновими діапазонами
SELECT
    price_band,
    SUM(item_views) AS views,
    SUM(buy_starts) AS buy_starts,
    SUM(buy_comps) AS buy_comps,
    ROUND(100.0 * SUM(buy_comps) / NULLIF(SUM(item_views), 0), 3) AS view_to_buy_pct,
    ROUND(SUM(listed_gmv_usd), 2) AS gmv_usd
FROM mart_category_shipping_perf
GROUP BY price_band
ORDER BY price_band;

-- 5. Вплив моделі доставки (Buyer vs Seller pays)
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
ORDER BY gmv_usd DESC;

-- 6. Вплив стану товару (item_condition)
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
ORDER BY item_condition_id;

-- 7. Перевірка гіпотези mix-shift (структура buy_start по місяцях)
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
ORDER BY event_ym;

-- 8. Частка покупок через офери (offer_make) та без попереднього перегляду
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
ORDER BY has_offer DESC, has_view DESC;