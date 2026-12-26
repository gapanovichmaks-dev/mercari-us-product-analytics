from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

# Шляхи відносно кореня проєкту (скрипт лежить у scripts/make_charts.py)
BASE_DIR = Path(__file__).resolve().parent.parent
REPORTS_DIR = BASE_DIR / "reports"
CHARTS_DIR = BASE_DIR / "charts"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

SMALL_SAMPLE_THRESHOLD = 100

plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["axes.grid"] = True
plt.rcParams["grid.alpha"] = 0.25
plt.rcParams["font.family"] = "DejaVu Sans"

COLORS = {
    "may": "#4C78A8",
    "oct": "#F58518",
    "views": "#4C78A8",
    "starts": "#72B7B2",
    "buys": "#E45756",
    "neutral": "#4C78A8",
    "dark": "#1F2937",
    "muted": "#6B7280",
    "box_bg": "#F3F6FA",
    "box_edge": "#93A8C1",
}


def fmt_int(value: float) -> str:
    return f"{int(round(float(value))):,}".replace(",", " ")


def format_month_ua(ym: str) -> str:
    months = {
        "01": "Січень",
        "02": "Лютий",
        "03": "Березень",
        "04": "Квітень",
        "05": "Травень",
        "06": "Червень",
        "07": "Липень",
        "08": "Серпень",
        "09": "Вересень",
        "10": "Жовтень",
        "11": "Листопад",
        "12": "Грудень",
    }
    parts = str(ym).split("-")
    if len(parts) == 2 and parts[1] in months:
        return f"{months[parts[1]]} {parts[0]}"
    return str(ym)


def plot_pipeline_diagram() -> Path:
    """Схема пайплайна в 5 кроків: Сирі дані -> Очистка -> Вітрини -> Аналіз -> Статистика."""
    steps = [
        ("1. Сирі дані", "merrec_raw\n(TSV-події)", "#E8EEF7", "#4C78A8"),
        ("2. Очистка", "clean_events\n+ dim_item\n(DuckDB)", "#E6F4F1", "#2A9D8F"),
        ("3. Вітрини", "funnel / retention\n/ category marts\n(SQL)", "#FFF3E0", "#F58518"),
        ("4. Аналіз", "графіки й розрізи\n(pandas +\nmatplotlib)", "#F0ECF8", "#7B61FF"),
        ("5. Статистика", "CI, z-test, chi2\n(stat_tests.py)", "#FDECEC", "#E45756"),
    ]

    fig, ax = plt.subplots(figsize=(13.2, 3.3))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 2.7)
    ax.axis("off")

    ax.text(
        5.0,
        2.32,
        "Пайплайн дослідження (5 кроків)",
        ha="center",
        va="center",
        fontsize=14,
        fontweight="bold",
        color=COLORS["dark"],
    )

    box_w = 1.62
    box_h = 1.38
    gap = 0.34
    start_x = (10 - (len(steps) * box_w + (len(steps) - 1) * gap)) / 2
    y0 = 0.56

    for i, (title, subtitle, face, edge) in enumerate(steps):
        x0 = start_x + i * (box_w + gap)
        rect = FancyBboxPatch(
            (x0, y0),
            box_w,
            box_h,
            boxstyle="round,pad=0.05,rounding_size=0.14",
            linewidth=2,
            edgecolor=edge,
            facecolor=face,
        )
        ax.add_patch(rect)
        ax.text(
            x0 + box_w / 2,
            y0 + box_h * 0.71,
            title,
            ha="center",
            va="center",
            fontsize=10.5,
            fontweight="bold",
            color=COLORS["dark"],
        )
        ax.text(
            x0 + box_w / 2,
            y0 + box_h * 0.33,
            subtitle,
            ha="center",
            va="center",
            fontsize=8.6,
            color="#374151",
            linespacing=1.35,
        )

        if i < len(steps) - 1:
            ax.annotate(
                "",
                xy=(x0 + box_w + gap - 0.04, y0 + box_h / 2),
                xytext=(x0 + box_w + 0.06, y0 + box_h / 2),
                arrowprops=dict(arrowstyle="-|>", lw=2.2, color=COLORS["muted"]),
            )

    ax.text(
        5.0,
        0.18,
        "Швидке відтворення без сирих даних: готові CSV у reports/ дозволяють одразу запускати кроки 4 і 5.",
        ha="center",
        va="center",
        fontsize=9,
        color=COLORS["muted"],
    )

    out = CHARTS_DIR / "00_pipeline_diagram.png"
    plt.tight_layout()
    plt.savefig(out, dpi=160, bbox_inches="tight")
    plt.close()
    return out


def plot_funnel_may_vs_oct(df_funnel: pd.DataFrame) -> Path:
    """Наочна схема воронки: Перегляд -> Оформлення -> Покупка (Травень vs Жовтень поруч)."""
    df = df_funnel.sort_values("event_ym").copy()

    first_ym = "2023-05" if "2023-05" in df["event_ym"].values else df["event_ym"].iloc[0]
    last_ym = "2023-10" if "2023-10" in df["event_ym"].values else df["event_ym"].iloc[-1]

    row_a = df[df["event_ym"] == first_ym].iloc[0]
    row_b = df[df["event_ym"] == last_ym].iloc[0]

    label_a = format_month_ua(first_ym)
    label_b = format_month_ua(last_ym)

    stages = [
        ("item_views", "1. Перегляд\n(item_view)"),
        ("buy_starts", "2. Оформлення\n(buy_start)"),
        ("buy_comps", "3. Покупка\n(buy_comp)"),
    ]

    fig, ax = plt.subplots(figsize=(12.6, 5.1))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4.4)
    ax.axis("off")

    ax.text(
        5.0,
        4.05,
        f"Воронка Mercari US: {label_a} vs {label_b}",
        ha="center",
        va="center",
        fontsize=14.5,
        fontweight="bold",
        color=COLORS["dark"],
    )
    ax.text(
        5.0,
        3.68,
        "Кількість подій на кожному кроці та конверсія між сусідніми етапами",
        ha="center",
        va="center",
        fontsize=10,
        color=COLORS["muted"],
    )

    xs = [0.4, 3.85, 7.3]
    box_w = 2.3
    y_bot, box_h = 1.05, 2.15

    for i, ((col, title), x0) in enumerate(zip(stages, xs)):
        val_a = float(row_a[col])
        val_b = float(row_b[col])
        delta_pct = ((val_b - val_a) / val_a * 100.0) if val_a > 0 else 0.0
        delta_color = "#1B7A43" if delta_pct >= 0 else "#C0392B"

        rect = FancyBboxPatch(
            (x0, y_bot),
            box_w,
            box_h,
            boxstyle="round,pad=0.05,rounding_size=0.14",
            linewidth=1.8,
            edgecolor=COLORS["box_edge"],
            facecolor=COLORS["box_bg"],
        )
        ax.add_patch(rect)

        ax.text(
            x0 + box_w / 2,
            y_bot + box_h - 0.36,
            title,
            ha="center",
            va="center",
            fontsize=11,
            fontweight="bold",
            color=COLORS["dark"],
        )

        ax.text(
            x0 + 0.16,
            y_bot + 1.15,
            label_a.split()[0],
            ha="left",
            va="center",
            fontsize=9.5,
            color=COLORS["may"],
            fontweight="bold",
        )
        ax.text(
            x0 + box_w - 0.16,
            y_bot + 1.15,
            fmt_int(val_a),
            ha="right",
            va="center",
            fontsize=10.5,
            color=COLORS["dark"],
            fontweight="bold",
        )

        ax.text(
            x0 + 0.16,
            y_bot + 0.72,
            label_b.split()[0],
            ha="left",
            va="center",
            fontsize=9.5,
            color=COLORS["oct"],
            fontweight="bold",
        )
        ax.text(
            x0 + box_w - 0.16,
            y_bot + 0.72,
            fmt_int(val_b),
            ha="right",
            va="center",
            fontsize=10.5,
            color=COLORS["dark"],
            fontweight="bold",
        )

        ax.plot(
            [x0 + 0.16, x0 + box_w - 0.16],
            [y_bot + 0.45, y_bot + 0.45],
            color="#CBD5E1",
            lw=1.1,
        )
        ax.text(
            x0 + box_w / 2,
            y_bot + 0.22,
            f"Зміна: {delta_pct:+.1f}%",
            ha="center",
            va="center",
            fontsize=10,
            fontweight="bold",
            color=delta_color,
        )

        if i < 2:
            next_col = stages[i + 1][0]
            conv_a = (float(row_a[next_col]) / val_a * 100.0) if val_a > 0 else 0.0
            conv_b = (float(row_b[next_col]) / val_b * 100.0) if val_b > 0 else 0.0
            pp_diff = conv_b - conv_a

            x_arrow_start = x0 + box_w + 0.08
            x_arrow_end = xs[i + 1] - 0.08
            x_mid = (x_arrow_start + x_arrow_end) / 2
            y_mid = y_bot + box_h / 2

            ax.annotate(
                "",
                xy=(x_arrow_end, y_mid),
                xytext=(x_arrow_start, y_mid),
                arrowprops=dict(arrowstyle="-|>", lw=2.5, color="#475569"),
            )
            ax.text(
                x_mid,
                y_mid + 0.42,
                "Конверсія",
                ha="center",
                va="center",
                fontsize=8.3,
                color=COLORS["muted"],
            )
            ax.text(
                x_mid,
                y_mid + 0.20,
                f"{conv_a:.2f}% → {conv_b:.2f}%" if i == 0 else f"{conv_a:.1f}% → {conv_b:.1f}%",
                ha="center",
                va="center",
                fontsize=8.5,
                fontweight="bold",
                color=COLORS["dark"],
            )
            ax.text(
                x_mid,
                y_mid - 0.26,
                f"{pp_diff:+.2f} в.п." if i == 0 else f"{pp_diff:+.1f} в.п.",
                ha="center",
                va="center",
                fontsize=9.0,
                fontweight="bold",
                color="#1B7A43" if pp_diff >= 0 else "#C0392B",
            )

    end_to_end_a = (float(row_a["buy_comps"]) / float(row_a["item_views"]) * 100.0) if float(row_a["item_views"]) > 0 else 0.0
    end_to_end_b = (float(row_b["buy_comps"]) / float(row_b["item_views"]) * 100.0) if float(row_b["item_views"]) > 0 else 0.0

    summary_rect = FancyBboxPatch(
        (0.4, 0.24),
        9.2,
        0.52,
        boxstyle="round,pad=0.04,rounding_size=0.10",
        linewidth=1.2,
        edgecolor="#CBD5E1",
        facecolor="#F8FAFC",
    )
    ax.add_patch(summary_rect)
    ax.text(
        5.0,
        0.50,
        f"Наскрізна конверсія (item_view → buy_comp): "
        f"{label_a}: {end_to_end_a:.3f}%   |   {label_b}: {end_to_end_b:.3f}%   |   "
        f"Різниця: {end_to_end_b - end_to_end_a:+.3f} в.п.",
        ha="center",
        va="center",
        fontsize=9.6,
        fontweight="bold",
        color=COLORS["dark"],
    )

    out = CHARTS_DIR / "00_funnel_may_vs_oct.png"
    plt.tight_layout()
    plt.savefig(out, dpi=160, bbox_inches="tight")
    plt.close()
    return out


def plot_monthly_funnel(df_funnel: pd.DataFrame) -> Path:
    """Динаміка воронки: зліва індекс росту, справа конверсія чекауту з віссю Y від 0%."""
    df = df_funnel.sort_values("event_ym").copy()

    if "checkout_comp_pct" not in df.columns:
        df["checkout_comp_pct"] = (df["buy_comps"] / df["buy_starts"].replace(0, np.nan)) * 100.0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.9))
    fig.suptitle(
        "Динаміка воронки та конверсії чекауту по місяцях",
        fontsize=13.5,
        fontweight="bold",
        color=COLORS["dark"],
    )

    base_views = float(df["item_views"].iloc[0])
    base_starts = float(df["buy_starts"].iloc[0])
    base_buys = float(df["buy_comps"].iloc[0])

    ax1.plot(
        df["event_ym"],
        df["item_views"] / base_views * 100.0,
        marker="o",
        linewidth=2.3,
        color=COLORS["views"],
        label="Перегляди (item_view)",
    )
    ax1.plot(
        df["event_ym"],
        df["buy_starts"] / base_starts * 100.0,
        marker="^",
        linewidth=2.0,
        linestyle="--",
        color=COLORS["starts"],
        label="Старт чекауту (buy_start)",
    )
    ax1.plot(
        df["event_ym"],
        df["buy_comps"] / base_buys * 100.0,
        marker="s",
        linewidth=2.3,
        color=COLORS["buys"],
        label="Покупки (buy_comp)",
    )
    ax1.axhline(100, color="gray", linestyle=":", linewidth=1.2)
    ax1.set_title(f"Індекс зростання ({df['event_ym'].iloc[0]} = 100)", fontsize=11, fontweight="bold")
    ax1.set_ylabel("Індекс (%)")
    ax1.tick_params(axis="x", rotation=20)
    ax1.legend(frameon=True, facecolor="white")

    # Правий графік: конверсія чекауту СТРОГО ВІД 0%
    conv = df["checkout_comp_pct"].astype(float)
    ax2.plot(
        df["event_ym"],
        conv,
        marker="o",
        linewidth=2.5,
        color=COLORS["buys"],
    )
    ax2.fill_between(df["event_ym"], conv, 0, color=COLORS["buys"], alpha=0.09)
    y_max = max(60.0, float(conv.max()) * 1.25)
    ax2.set_ylim(0, y_max)
    ax2.set_title(
        "Конверсія чекауту (buy_start → buy_comp)\nВісь Y починається з 0% (без обрізання масштабу)",
        fontsize=11,
        fontweight="bold",
    )
    ax2.set_ylabel("Конверсія чекауту (%)")
    ax2.tick_params(axis="x", rotation=20)

    offset = y_max * 0.03
    for x, y in zip(df["event_ym"], conv):
        ax2.text(
            x,
            y + offset,
            f"{y:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9.2,
            fontweight="bold",
            color=COLORS["dark"],
        )

    out = CHARTS_DIR / "01_monthly_funnel.png"
    plt.tight_layout()
    plt.savefig(out, dpi=160, bbox_inches="tight")
    plt.close()
    return out


def plot_conversion_drivers(df_ship: pd.DataFrame, df_cond: pd.DataFrame) -> Path:
    """Драйвери конверсії з окремих CSV: shipping_perf.csv та condition_perf.csv."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.1))
    fig.suptitle(
        "Драйвери конверсії чекауту (buy_start → buy_comp)",
        fontsize=13.5,
        fontweight="bold",
        color=COLORS["dark"],
    )

    # Лівий графік: доставка (shipping_perf.csv)
    ship = df_ship.copy()
    ship["shipper_name"] = ship["shipper_name"].fillna("Unknown").astype(str)
    if "checkout_conv_pct" not in ship.columns:
        ship["checkout_conv_pct"] = (ship["buy_comps"] / ship["buy_starts"].replace(0, np.nan)) * 100.0
    ship = ship.dropna(subset=["checkout_conv_pct"]).sort_values("checkout_conv_pct", ascending=True)

    bars1 = ax1.barh(ship["shipper_name"], ship["checkout_conv_pct"], color=COLORS["neutral"], height=0.52)
    x1_max = max(float(ship["checkout_conv_pct"].max()) * 1.38, 10.0)
    ax1.set_xlim(0, x1_max)
    ax1.set_title("Конверсія за платником доставки", fontsize=11, fontweight="bold")
    ax1.set_xlabel("Конверсія чекауту (%)")
    for b, n_starts in zip(bars1, ship["buy_starts"]):
        w = b.get_width()
        ax1.text(
            w + x1_max * 0.015,
            b.get_y() + b.get_height() / 2,
            f"{w:.2f}%  (n={fmt_int(n_starts)})",
            va="center",
            fontsize=8.9,
            fontweight="bold",
            color=COLORS["dark"],
        )

    # Правий графік: КОНВЕРСІЯ за станом товару (condition_perf.csv, а не GMV)
    cond = df_cond.copy()
    cond["item_condition_name"] = cond["item_condition_name"].fillna("Unknown").astype(str)
    if "checkout_conv_pct" not in cond.columns:
        cond["checkout_conv_pct"] = (cond["buy_comps"] / cond["buy_starts"].replace(0, np.nan)) * 100.0
    cond = cond.dropna(subset=["checkout_conv_pct"]).sort_values("checkout_conv_pct", ascending=True)

    bar_colors = [
        "#CBD5E1" if float(n) < SMALL_SAMPLE_THRESHOLD else COLORS["starts"]
        for n in cond["buy_starts"]
    ]
    bars2 = ax2.barh(cond["item_condition_name"], cond["checkout_conv_pct"], color=bar_colors, height=0.6)
    x2_max = max(float(cond["checkout_conv_pct"].max()) * 1.42, 10.0)
    ax2.set_xlim(0, x2_max)
    ax2.set_title(
        f"Конверсія за станом товару\n(частка завершених покупок; сірі: мала вибірка, n < {SMALL_SAMPLE_THRESHOLD})",
        fontsize=11,
        fontweight="bold",
    )
    ax2.set_xlabel("Конверсія чекауту (%)")
    for b, n_starts in zip(bars2, cond["buy_starts"]):
        w = b.get_width()
        note = "  [мала вибірка]" if float(n_starts) < SMALL_SAMPLE_THRESHOLD else ""
        ax2.text(
            w + x2_max * 0.015,
            b.get_y() + b.get_height() / 2,
            f"{w:.2f}%  (n={fmt_int(n_starts)}){note}",
            va="center",
            fontsize=8.6,
            fontweight="bold",
            color=COLORS["dark"],
        )

    out = CHARTS_DIR / "02_conversion_drivers.png"
    plt.tight_layout()
    plt.savefig(out, dpi=160, bbox_inches="tight")
    plt.close()
    return out


def plot_retention_heatmap(df_ret: pd.DataFrame) -> Path:
    """Когортний heatmap retention із широкого формату cohort_retention.csv (колонки '0', '1', ...)."""
    df = df_ret.copy()
    month_cols = sorted([c for c in df.columns if str(c).isdigit()], key=lambda x: int(x))
    if not month_cols:
        raise ValueError(f"У cohort_retention.csv не знайдено числових колонок місяців. Колонки: {list(df.columns)}")

    labels = []
    for _, row in df.iterrows():
        lbl = str(row["cohort_ym"])
        if "m0_users" in df.columns and pd.notna(row["m0_users"]):
            lbl += f"  (n={fmt_int(row['m0_users'])})"
        if "is_left_truncated" in df.columns and int(row["is_left_truncated"]) == 1:
            lbl += "\n[left-trunc.]"
        labels.append(lbl)

    data = df[month_cols].to_numpy(dtype=float)

    fig, ax = plt.subplots(figsize=(9.8, max(4.2, 0.95 * len(df) + 1.8)))
    im = ax.imshow(data, cmap="YlGnBu", aspect="auto", vmin=0, vmax=100)

    ax.set_xticks(range(len(month_cols)))
    ax.set_xticklabels([f"M+{c}" for c in month_cols], fontsize=10)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=9.5)
    ax.grid(False)

    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            val = data[i, j]
            if not np.isnan(val):
                text_color = "white" if val > 55 else COLORS["dark"]
                ax.text(
                    j,
                    i,
                    f"{val:.1f}%",
                    ha="center",
                    va="center",
                    color=text_color,
                    fontsize=9.8,
                    fontweight="bold",
                )

    cbar = plt.colorbar(im, ax=ax, shrink=0.88)
    cbar.set_label("Retention (%)")
    ax.set_title(
        "Когортне утримання користувачів (retention, %)\nПерша когорта зміщена через left-truncation (травень 2023)",
        fontsize=12.5,
        fontweight="bold",
        color=COLORS["dark"],
    )
    ax.set_xlabel("Місяць із моменту першої появи")
    ax.set_ylabel("Когорта")

    out = CHARTS_DIR / "03_retention_heatmap.png"
    plt.tight_layout()
    plt.savefig(out, dpi=160, bbox_inches="tight")
    plt.close()
    return out


def main():
    print(f"Збереження графіків у: {CHARTS_DIR}")

    print(f"[OK] {plot_pipeline_diagram().name}")

    funnel_path = REPORTS_DIR / "monthly_funnel.csv"
    df_funnel = pd.read_csv(funnel_path)
    print(f"[OK] {plot_funnel_may_vs_oct(df_funnel).name}  (з {funnel_path.name})")
    print(f"[OK] {plot_monthly_funnel(df_funnel).name}  (з {funnel_path.name})")

    ship_path = REPORTS_DIR / "shipping_perf.csv"
    cond_path = REPORTS_DIR / "condition_perf.csv"
    df_ship = pd.read_csv(ship_path)
    df_cond = pd.read_csv(cond_path)
    print(f"[OK] {plot_conversion_drivers(df_ship, df_cond).name}  (з {ship_path.name}, {cond_path.name})")

    ret_path = REPORTS_DIR / "cohort_retention.csv"
    df_ret = pd.read_csv(ret_path)
    print(f"[OK] {plot_retention_heatmap(df_ret).name}  (з {ret_path.name})")

    print("Готово! Усі 5 графіків успішно збережені.")


if __name__ == "__main__":
    main()