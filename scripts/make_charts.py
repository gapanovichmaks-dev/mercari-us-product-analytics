from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent

import os
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

# Налаштування стилю графіків
sns.set_theme(style="whitegrid")
plt.rcParams["figure.dpi"] = 150
plt.rcParams["font.size"] = 10

REPORTS_DIR = str(BASE_DIR / "reports")
CHARTS_DIR = str(BASE_DIR / "charts")
os.makedirs(CHARTS_DIR, exist_ok=True)

# ------------------------------------------------------------------
# 1. Динаміка трафіку та конверсії чекауту (monthly_funnel.csv)
# ------------------------------------------------------------------
df_funnel = pd.read_csv(f"{REPORTS_DIR}/monthly_funnel.csv")

fig, ax1 = plt.subplots(figsize=(10, 5))
ax2 = ax1.twinx()

ax1.bar(
    df_funnel["event_ym"], df_funnel["buy_starts"],
    color="#4C72B0", alpha=0.75, label="Buy Starts (кількість)"
)
ax2.plot(
    df_funnel["event_ym"], df_funnel["checkout_comp_pct"],
    color="#C44E52", marker="o", linewidth=2.5, markersize=8,
    label="Конверсія чекауту (%)"
)

for x, y in zip(df_funnel["event_ym"], df_funnel["checkout_comp_pct"]):
    ax2.annotate(f"{y:.1f}%", (x, y), textcoords="offset points", xytext=(0, 8),
                 ha="center", fontweight="bold", color="#C44E52")

ax1.set_title("Зростання Buy Starts vs Падіння конверсії чекауту (Травень–Жовтень 2023)", fontsize=13, fontweight="bold", pad=12)
ax1.set_xlabel("Місяць")
ax1.set_ylabel("Кількість Buy Starts", color="#4C72B0")
ax2.set_ylabel("Конверсія buy_start → buy_comp (%)", color="#C44E52")
ax2.set_ylim(28, 48)

lines1, labels1 = ax1.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")

plt.tight_layout()
plt.savefig(f"{CHARTS_DIR}/01_funnel_conversion_trend.png")
plt.close()

# ------------------------------------------------------------------
# 2. Когортний Retention (cohort_retention.csv)
# ------------------------------------------------------------------
df_ret = pd.read_csv(f"{REPORTS_DIR}/cohort_retention.csv")
# Виключаємо травневу когорту (left-truncated) для чесного порівняння
df_ret_clean = df_ret[df_ret["is_left_truncated"] == 0].copy()
df_ret_clean.set_index("cohort_ym", inplace=True)
ret_cols = [c for c in ["0", "1", "2", "3", "4", "5"] if c in df_ret_clean.columns]
heatmap_data = df_ret_clean[ret_cols]

plt.figure(figsize=(8, 4.5))
sns.heatmap(
    heatmap_data, annot=True, fmt=".1f", cmap="YlGnBu",
    cbar_kws={"label": "Retention (%)"}, linewidths=0.5, vmin=25, vmax=100
)
plt.title("Когортний Retention нових користувачів (Червень–Жовтень 2023)", fontsize=13, fontweight="bold", pad=12)
plt.xlabel("Місяць життя когорти (Month N)")
plt.ylabel("Когорта (перший місяць активності)")
plt.tight_layout()
plt.savefig(f"{CHARTS_DIR}/02_cohort_retention_heatmap.png")
plt.close()

# ------------------------------------------------------------------
# 3. Топ-10 категорій: GMV vs Конверсія чекауту (top_categories.csv)
# ------------------------------------------------------------------
df_cat = pd.read_csv(f"{REPORTS_DIR}/top_categories.csv").sort_values("gmv_usd", ascending=True)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5.5), sharey=True)

ax1.barh(df_cat["c0_name"], df_cat["gmv_usd"], color="#55A868", alpha=0.85)
ax1.set_title("GMV за категоріями ($)", fontweight="bold")
ax1.set_xlabel("GMV (USD)")
for i, v in enumerate(df_cat["gmv_usd"]):
    ax1.text(v + 400, i, f"${v:,.0f}", va="center", fontsize=8.5)

colors = ["#C44E52" if c == "Electronics" else "#4C72B0" for c in df_cat["c0_name"]]
ax2.barh(df_cat["c0_name"], df_cat["checkout_conv_pct"], color=colors, alpha=0.85)
ax2.set_title("Конверсія чекауту (%)", fontweight="bold")
ax2.set_xlabel("buy_start → buy_comp (%)")
ax2.set_xlim(0, 52)
for i, v in enumerate(df_cat["checkout_conv_pct"]):
    ax2.text(v + 0.6, i, f"{v:.1f}%", va="center", fontsize=8.5)

plt.suptitle("Топ-10 категорій: GMV vs Конверсія чекауту", fontsize=14, fontweight="bold", y=1.02)
plt.tight_layout()
plt.savefig(f"{CHARTS_DIR}/03_top_categories_gmv_vs_conv.png", bbox_inches="tight")
plt.close()

# ------------------------------------------------------------------
# 4. Вплив доставки (Buyer vs Seller) та стану товару
# ------------------------------------------------------------------
df_ship = pd.read_csv(f"{REPORTS_DIR}/shipping_perf.csv")
df_cond = pd.read_csv(f"{REPORTS_DIR}/condition_perf.csv")
df_cond = df_cond[df_cond["item_condition_id"] > 0]  # прибираємо Unknown

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))

sns.barplot(data=df_ship, x="shipper_name", y="view_to_buy_pct", palette=["#8172B3", "#55A868"], ax=ax1)
ax1.set_title("View → Buy за моделлю доставки", fontweight="bold")
ax1.set_xlabel("Хто платить за доставку")
ax1.set_ylabel("Конверсія View → Buy (%)")
for p in ax1.patches:
    ax1.annotate(f"{p.get_height():.3f}%", (p.get_x() + p.get_width() / 2., p.get_height()),
                 ha="center", va="bottom", fontweight="bold", xytext=(0, 3), textcoords="offset points")

sns.barplot(data=df_cond, x="item_condition_name", y="gmv_usd", palette="Blues_d", ax=ax2)
ax2.set_title("GMV за станом товару ($)", fontweight="bold")
ax2.set_xlabel("Стан товару")
ax2.set_ylabel("GMV (USD)")
for p in ax2.patches:
    ax2.annotate(f"${p.get_height():,.0f}", (p.get_x() + p.get_width() / 2., p.get_height()),
                 ha="center", va="bottom", fontsize=8.5, xytext=(0, 3), textcoords="offset points")

plt.suptitle("Ключові драйвери конверсії та GMV", fontsize=14, fontweight="bold", y=1.02)
plt.tight_layout()
plt.savefig(f"{CHARTS_DIR}/04_shipping_and_condition.png", bbox_inches="tight")
plt.close()

print(f"ГОТОВО! Усі 4 графіки збережено в {CHARTS_DIR}")