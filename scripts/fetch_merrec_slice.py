from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import time
import duckdb
from huggingface_hub import HfApi, hf_hub_download, try_to_load_from_cache

REPO_ID = "mercari-us/merrec"
MONTHS = ["20230501", "20230601", "20230701", "20230801", "20230901", "20231001"]

# Фіксоване вікно user_id -> нерозрізані 6-місячні історії
LOW_UID = 3_400_000
HIGH_UID = 3_650_000

# Паралельне читання лише футерів Parquet (десятки КБ на файл)
META_WORKERS = 6
MAX_RETRIES = 3

# Перевіряємо футери всіх 6 місяців, щоб не пропустити жоден перемішаний шард
SCAN_ALL_MONTHS = True

BASE_DIR = Path(__file__).resolve().parent
LOCAL_MAY_18 = BASE_DIR / "000000000018.parquet"
META_CACHE_PATH = BASE_DIR / "merrec_metadata_cache.json"
OUT_PARQUET = BASE_DIR / "merrec_6m_slice.parquet"
REPORT_PATH = BASE_DIR / "merrec_6m_check.txt"


def to_duck_path(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/").replace("'", "''")


def get_local_cached_path(fname: str) -> Path | None:
    if fname == "20230501/000000000018.parquet" and LOCAL_MAY_18.exists():
        return LOCAL_MAY_18
    cached = try_to_load_from_cache(repo_id=REPO_ID, filename=fname, repo_type="dataset")
    if isinstance(cached, str):
        p = Path(cached)
        if p.exists():
            return p
    return None


def load_meta_cache() -> dict:
    if META_CACHE_PATH.exists():
        try:
            return json.loads(META_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_meta_cache(cache: dict) -> None:
    META_CACHE_PATH.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")


def query_user_id_bounds(cur, uri: str) -> tuple[int | None, int | None, bool]:
    row = cur.execute(f"""
        SELECT
            COUNT(*) AS rg_count,
            MIN(COALESCE(TRY_CAST(stats_min_value AS BIGINT), TRY_CAST(stats_min AS BIGINT))) AS min_uid,
            MAX(COALESCE(TRY_CAST(stats_max_value AS BIGINT), TRY_CAST(stats_max AS BIGINT))) AS max_uid,
            BOOL_OR(
                COALESCE(TRY_CAST(stats_min_value AS BIGINT), TRY_CAST(stats_min AS BIGINT)) IS NULL
                OR COALESCE(TRY_CAST(stats_max_value AS BIGINT), TRY_CAST(stats_max AS BIGINT)) IS NULL
            ) AS has_null_stats
        FROM parquet_metadata('{uri}')
        WHERE path_in_schema = 'user_id'
    """).fetchone()
    rg_count, min_uid, max_uid, has_null_stats = row
    missing = (rg_count == 0) or bool(has_null_stats) or (min_uid is None) or (max_uid is None)
    return min_uid, max_uid, missing


def pick_remote_scheme(main_con, sample_fname: str) -> str:
    candidates = [
        f"hf://datasets/{REPO_ID}/{sample_fname}",
        f"https://huggingface.co/datasets/{REPO_ID}/resolve/main/{sample_fname}",
    ]
    last_err = None
    for uri in candidates:
        try:
            mn, mx, missing = query_user_id_bounds(main_con, uri)
            if mn is not None and mx is not None and not missing:
                scheme = "hf" if uri.startswith("hf://") else "https"
                print(f"Remote metadata probe OK via {scheme}:// ({sample_fname} -> [{mn:,} .. {mx:,}])")
                return scheme
            raise RuntimeError(f"Probe returned incomplete stats for {uri}: min={mn}, max={mx}, missing={missing}")
        except Exception as exc:
            last_err = exc
            print(f"Probe failed for {uri}: {exc}")
    raise RuntimeError(f"Could not read remote Parquet metadata via hf:// or https://. Last error: {last_err}")


def make_remote_uri(fname: str, scheme: str) -> str:
    if scheme == "hf":
        return f"hf://datasets/{REPO_ID}/{fname}"
    return f"https://huggingface.co/datasets/{REPO_ID}/resolve/main/{fname}"


def scan_shard_metadata(main_con, fname: str, scheme: str) -> tuple[str, list]:
    local_p = get_local_cached_path(fname)
    uri = to_duck_path(local_p) if local_p is not None else make_remote_uri(fname, scheme)

    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        cur = main_con.cursor()
        try:
            mn, mx, missing = query_user_id_bounds(cur, uri)
            return fname, [mn, mx, missing]
        except Exception as exc:
            last_err = exc
            if attempt < MAX_RETRIES:
                time.sleep(1.5 * attempt)
        finally:
            cur.close()
    raise RuntimeError(f"Failed metadata scan for {fname} after {MAX_RETRIES} attempts: {last_err}")


def main():
    main_con = duckdb.connect()
    main_con.execute("INSTALL httpfs;")
    main_con.execute("LOAD httpfs;")

    api = HfApi()
    all_files = api.list_repo_files(REPO_ID, repo_type="dataset")
    month_files = {
        m: sorted(f for f in all_files if f.startswith(f"{m}/") and f.endswith(".parquet"))
        for m in MONTHS
    }

    target_months = MONTHS if SCAN_ALL_MONTHS else ["20231001"]
    meta_cache = load_meta_cache()

    to_scan = [
        f
        for m in target_months
        for f in month_files[m]
        if f not in meta_cache
    ]

    if to_scan:
        probe_candidate = next((f for f in to_scan if get_local_cached_path(f) is None), None)
        scheme = pick_remote_scheme(main_con, probe_candidate) if probe_candidate else "hf"

        print(f"Scanning Parquet footers for {len(to_scan)} shards (workers={META_WORKERS})...")
        done = 0
        failed = []
        t0 = time.time()

        with ThreadPoolExecutor(max_workers=META_WORKERS) as ex:
            futures = {ex.submit(scan_shard_metadata, main_con, f, scheme): f for f in to_scan}
            for fut in as_completed(futures):
                fname = futures[fut]
                try:
                    f_key, val = fut.result()
                    meta_cache[f_key] = val
                except Exception as exc:
                    failed.append((fname, str(exc)))
                done += 1
                if done % 25 == 0 or done == len(to_scan):
                    save_meta_cache(meta_cache)
                    elapsed = time.time() - t0
                    print(f"  Progress: {done}/{len(to_scan)} shards ({elapsed:.1f}s), errors={len(failed)}")

        save_meta_cache(meta_cache)
        if failed:
            sample_err = "\n".join(f"  - {f}: {e}" for f, e in failed[:5])
            raise RuntimeError(
                f"{len(failed)} shard metadata scans failed (progress saved to {META_CACHE_PATH.name}; "
                f"just re-run the script to retry remaining files):\n{sample_err}"
            )
    else:
        print(f"All metadata loaded from {META_CACHE_PATH.name}!")

    selected_paths = []
    month_logs = []
    missing_stats_files = []

    for m in MONTHS:
        matched_fnames = []
        for f in month_files[m]:
            if f not in meta_cache:
                continue
            mn, mx, missing = meta_cache[f]
            if missing or mn is None or mx is None:
                missing_stats_files.append(f)
                continue
            if mx >= LOW_UID and mn <= HIGH_UID:
                matched_fnames.append(f)

        if not matched_fnames:
            raise RuntimeError(f"No shards found covering [{LOW_UID:,} .. {HIGH_UID:,}] in {m}")

        print(f"\n=== Month {m}: {len(matched_fnames)} matching shard(s) ===")
        for f in matched_fnames:
            mn, mx, _ = meta_cache[f]
            local_p = get_local_cached_path(f)
            if local_p is not None:
                print(f"  [cache] {f} -> [{mn:,} .. {mx:,}]")
            else:
                print(f"  [download] {f} -> [{mn:,} .. {mx:,}]")
                local_p = Path(hf_hub_download(repo_id=REPO_ID, filename=f, repo_type="dataset"))
            selected_paths.append(to_duck_path(local_p))

        month_logs.append(f"{m}: {', '.join(Path(x).name for x in matched_fnames)}")

    if missing_stats_files:
        print(f"\nWARNING: {len(missing_stats_files)} shard(s) had missing user_id footer stats:")
        for f in missing_stats_files[:10]:
            print(f"  - {f}")

    paths_sql = "[" + ", ".join(f"'{p}'" for p in selected_paths) + "]"
    print(f"\nFiltering {len(selected_paths)} shards into {OUT_PARQUET.name} ...")
    main_con.execute(f"""
        COPY (
            SELECT *
            FROM read_parquet({paths_sql})
            WHERE user_id BETWEEN {LOW_UID} AND {HIGH_UID}
        ) TO '{to_duck_path(OUT_PARQUET)}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """)

    size_mb = OUT_PARQUET.stat().st_size / (1024 * 1024)
    main_con.execute(f"CREATE VIEW merrec6 AS SELECT * FROM read_parquet('{to_duck_path(OUT_PARQUET)}')")

    out = [
        f"Target user_id window: [{LOW_UID:,} .. {HIGH_UID:,}]",
        f"Output file: {OUT_PARQUET.name} ({size_mb:.1f} MB)",
        f"Shards with missing user_id footer stats: {len(missing_stats_files)}",
        "Matched shards per month:",
        *("  " + line for line in month_logs),
    ]

    def run_section(title, sql):
        out.append("\n" + "=" * 72)
        out.append(title)
        out.append("=" * 72)
        rel = main_con.sql(sql)
        out.append(" | ".join(rel.columns))
        out.append("-" * 72)
        for row in rel.fetchall():
            out.append(" | ".join("NULL" if v is None else str(v) for v in row))

    run_section("1. MONTHLY VOLUME & BUY COUNTS (6 MONTHS)", """
        SELECT
            STRFTIME(stime, '%Y-%m') AS ym,
            COUNT(*) AS events,
            COUNT(DISTINCT user_id) AS uniq_users,
            MIN(user_id) AS min_uid,
            MAX(user_id) AS max_uid,
            COUNT(DISTINCT session_id) AS uniq_sessions,
            COUNT(DISTINCT item_id) AS uniq_items,
            COUNT(*) FILTER (WHERE event_id = 'buy_comp') AS buy_comp_events,
            COUNT(DISTINCT user_id) FILTER (WHERE event_id = 'buy_comp') AS buyers,
            ROUND(SUM(price) FILTER (WHERE event_id = 'buy_comp'), 2) AS listed_gmv_usd
        FROM merrec6
        GROUP BY 1
        ORDER BY 1
    """)

    run_section("2. TOTAL SLICE SIZE & QUALITY", """
        SELECT
            COUNT(*) AS total_rows,
            COUNT(DISTINCT user_id) AS uniq_users,
            COUNT(DISTINCT session_id) AS uniq_sessions,
            COUNT(DISTINCT item_id) AS uniq_items,
            COUNT(*) FILTER (WHERE event_id = 'buy_comp') AS buy_comp_total,
            COUNT(DISTINCT user_id) FILTER (WHERE event_id = 'buy_comp') AS uniq_buyers,
            COUNT(*) FILTER (WHERE item_condition_id = 0) AS cond_zero_rows,
            ROUND(100.0 * COUNT(*) FILTER (WHERE brand_id = 0) / COUNT(*), 2) AS pct_brand_zero,
            ROUND(100.0 * COUNT(*) FILTER (WHERE shipper_name = 'Seller') / COUNT(*), 2) AS pct_seller_pays
        FROM merrec6
    """)

    run_section("3. PRICE STABILITY ACROSS ALL 6 MONTHS (MAY-OCT)", """
        WITH ip AS (
            SELECT item_id, COUNT(DISTINCT price) AS n_prices
            FROM merrec6
            GROUP BY item_id
        )
        SELECT
            COUNT(*) AS uniq_items,
            COUNT(*) FILTER (WHERE n_prices > 1) AS items_price_changed,
            ROUND(100.0 * COUNT(*) FILTER (WHERE n_prices > 1) / NULLIF(COUNT(*), 0), 4) AS pct_changed
        FROM ip
    """)

    run_section("4. ACTIVE-MONTH RETENTION PREVIEW (COHORT = FIRST MONTH SEEN)", """
        WITH user_months AS (
            SELECT DISTINCT user_id, STRFTIME(stime, '%Y-%m') AS ym,
                   EXTRACT(YEAR FROM stime) * 12 + EXTRACT(MONTH FROM stime) AS m_idx
            FROM merrec6
        ),
        first_m AS (
            SELECT user_id, MIN(ym) AS cohort_ym, MIN(m_idx) AS cohort_idx
            FROM user_months
            GROUP BY user_id
        ),
        coh AS (
            SELECT f.cohort_ym, (u.m_idx - f.cohort_idx) AS month_num, COUNT(DISTINCT u.user_id) AS users
            FROM first_m f
            JOIN user_months u ON u.user_id = f.user_id
            GROUP BY 1, 2
        ),
        base AS (
            SELECT cohort_ym, users AS m0_users FROM coh WHERE month_num = 0
        )
        SELECT
            c.cohort_ym,
            b.m0_users,
            c.month_num,
            c.users,
            ROUND(100.0 * c.users / b.m0_users, 1) AS retention_pct
        FROM coh c
        JOIN base b ON b.cohort_ym = c.cohort_ym
        ORDER BY 1, 3
    """)

    run_section("5. QUICK CHECK: REPEAT BUYERS & MULTI-MONTH BUYERS", """
        WITH ub AS (
            SELECT
                user_id,
                COUNT(*) AS buy_events,
                COUNT(DISTINCT item_id) AS items_bought,
                COUNT(DISTINCT STRFTIME(stime, '%Y-%m')) AS buy_months
            FROM merrec6
            WHERE event_id = 'buy_comp'
            GROUP BY user_id
        )
        SELECT
            COUNT(*) AS total_buyers,
            COUNT(*) FILTER (WHERE items_bought >= 2) AS buyers_2plus_items,
            ROUND(100.0 * COUNT(*) FILTER (WHERE items_bought >= 2) / NULLIF(COUNT(*), 0), 1) AS pct_repeat_buyers,
            COUNT(*) FILTER (WHERE buy_months >= 2) AS buyers_2plus_months
        FROM ub
    """)

    report = "\n".join(out)
    print("\n" + report)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(f"\nSaved report to: {REPORT_PATH}")


if __name__ == "__main__":
    main()