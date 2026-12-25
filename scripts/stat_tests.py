from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm

BASE_DIR = Path(__file__).resolve().parent.parent
REPORTS_DIR = BASE_DIR / "reports"


def two_prop_z_test(x1: int, n1: int, x2: int, n2: int, label: str = "") -> None:
    p1, p2 = x1 / n1, x2 / n2
    p_pool = (x1 + x2) / (n1 + n2)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    z = (p1 - p2) / se_pool
    p_val = 2 * norm.sf(abs(z))

    se_diff = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    diff = p1 - p2
    ci_low = diff - 1.96 * se_diff
    ci_high = diff + 1.96 * se_diff

    print(f"\n[{label}]")
    print(f"  p1 = {p1*100:.2f}% ({x1}/{n1}) | p2 = {p2*100:.2f}% ({x2}/{n2})")
    print(f"  diff = {diff*100:+.2f} p.p. | 95% CI: [{ci_low*100:+.2f}, {ci_high*100:+.2f}] p.p.")
    print(f"  z = {z:.2f}, p-value = {p_val:.3e}")


if __name__ == "__main__":
    funnel = pd.read_csv(REPORTS_DIR / "monthly_funnel.csv")
    may = funnel[funnel["event_ym"].astype(str).str.startswith("2023-05")].iloc[0]
    oct_ = funnel[funnel["event_ym"].astype(str).str.startswith("2023-10")].iloc[0]

    # 1. Воронка чекаута: май vs октябрь 2023
    two_prop_z_test(
        int(may["buy_comps"]), int(may["buy_starts"]),
        int(oct_["buy_comps"]), int(oct_["buy_starts"]),
        "Checkout Conv: 2023-05 vs 2023-10",
    )

    # Контрфактуал и глубина трафика
    may_rate = may["buy_comps"] / may["buy_starts"]
    counterfactual_extra = oct_["buy_starts"] * may_rate - oct_["buy_comps"]
    print("\n[Counterfactual & Traffic Depth]")
    print(f"  Extra buys at May rate: +{counterfactual_extra:.0f}")
    print(f"  Views/user: {may['item_views']/may['uniq_users']:.1f} (May) -> {oct_['item_views']/oct_['uniq_users']:.1f} (Oct)")
    print(f"  Buys/100 users: {may['buy_comps']/may['uniq_users']*100:.2f} (May) -> {oct_['buy_comps']/oct_['uniq_users']*100:.2f} (Oct)")

    # 2. Доставка: Seller pays vs Buyer pays
    ship = pd.read_csv(REPORTS_DIR / "shipping_perf.csv")
    seller = ship[ship["shipper_name"].str.contains("Seller", case=False)].iloc[0]
    buyer = ship[ship["shipper_name"].str.contains("Buyer", case=False)].iloc[0]
    two_prop_z_test(
        int(seller["buy_comps"]), int(seller["buy_starts"]),
        int(buyer["buy_comps"]), int(buyer["buy_starts"]),
        "Checkout Conv: Seller pays vs Buyer pays",
    )
    two_prop_z_test(
        int(seller["buy_comps"]), int(seller["views"]),
        int(buyer["buy_comps"]), int(buyer["views"]),
        "View->Buy: Seller pays vs Buyer pays",
    )

    # 3. Electronics vs ВСЕ остальные категории (через общий итог shipping_perf)
    cat = pd.read_csv(REPORTS_DIR / "top_categories.csv")
    el = cat[cat["c0_name"].str.contains("Electronics", case=False)].iloc[0]
    total_comps = int(ship["buy_comps"].sum())
    total_starts = int(ship["buy_starts"].sum())
    two_prop_z_test(
        int(el["buy_comps"]), int(el["buy_starts"]),
        total_comps - int(el["buy_comps"]),
        total_starts - int(el["buy_starts"]),
        "Checkout Conv: Electronics vs ALL Other Categories",
    )

    # 4. M1 Retention: когорта июнь vs сентябрь 2023
    ret = pd.read_csv(REPORTS_DIR / "cohort_retention.csv").set_index("cohort_ym")

    def m1(c: str) -> tuple[int, int]:
        n = int(ret.loc[c, "m0_users"])
        x = int(round(n * ret.loc[c, "1"] / 100))
        return x, n

    two_prop_z_test(*m1("2023-06"), *m1("2023-09"), "M1 Retention: 2023-06 vs 2023-09")

    # 5. Декомпозиция mix-shift (первого порядка: Δдоли × (конв. сегмента − общая конв.))
    mix = pd.read_csv(REPORTS_DIR / "checkout_mix_by_month.csv").set_index("event_ym")
    overall = ship["buy_comps"].sum() / ship["buy_starts"].sum()
    price = pd.read_csv(REPORTS_DIR / "price_bands.csv").set_index("price_band")
    segs = {
        "pct_starts_120_plus": price.loc["05_120_plus", "buy_comps"] / price.loc["05_120_plus", "buy_starts"],
        "pct_starts_electronics": el["buy_comps"] / el["buy_starts"],
        "pct_starts_seller_pays": seller["buy_comps"] / seller["buy_starts"],
    }
    print("\n[Mix-shift decomposition (first-order: May -> Oct)]")
    for col, conv in segs.items():
        d_share = (mix.loc["2023-10", col] - mix.loc["2023-05", col]) / 100
        print(f"  {col}: {d_share * (conv - overall) * 100:+.2f} p.p.")