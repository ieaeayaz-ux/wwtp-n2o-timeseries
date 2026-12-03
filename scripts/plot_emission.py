"""Figure: monthly N2O-N emission from Avedøre Tank 1, June 2023 to May 2024.

Input:  results/emission_monthly_2023_24.csv (from scripts/emission.py)
Output: figures/n2o_emission_monthly.png
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

# 1. Read data
df = pd.read_csv("results/emission_monthly_2023_24.csv")

labels = [pd.Period(str(m), freq="M").strftime("%b %Y") for m in df["month"]]
values = df["emission_kg_n"].astype(float).tolist()

# Title numbers are computed from the data, so they update if the results change
total = sum(values)
jun_jul_share = (values[0] + values[1]) / total

# 2. Plot setup
fig, ax = plt.subplots(figsize=(10, 5.4), dpi=300)

bars = ax.bar(labels, values, color="#257de0", width=0.62, zorder=3)
ax.axhline(0, color="#333333", linewidth=0.8, zorder=4)

# 3. Value annotations above bars (below for negative values)
y_range = max(values) - min(values)
offset = y_range * 0.02

for bar, val in zip(bars, values):
    x = bar.get_x() + bar.get_width() / 2
    rounded_val = f"{round(val):,}"

    if val < 0:
        ax.text(x, val - offset, rounded_val, ha="center", va="top", fontsize=8.5, color="#222222")
        ax.annotate(
            "negative: sensor zero offset",
            xy=(bar.get_x() + bar.get_width(), val / 2),
            xytext=(10, -4),
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=8.5,
            style="italic",
            color="#444444",
            arrowprops=dict(arrowstyle="-", color="#666666", lw=0.8),
        )
    else:
        ax.text(x, val + offset, rounded_val, ha="center", va="bottom", fontsize=8.5, color="#222222")

# 4. Formatting, titles, and source line
ax.set_ylabel("kg N₂O-N per month", fontsize=10, labelpad=8)
ax.set_ylim(min(values) - y_range * 0.14, max(values) + y_range * 0.14)
ax.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)

ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.spines["left"].set_color("#888888")
ax.spines["bottom"].set_color("#888888")
ax.tick_params(axis="x", rotation=35, labelsize=9)
ax.tick_params(axis="y", labelsize=9)

LEFT = 0.08
fig.subplots_adjust(left=LEFT, right=0.98, top=0.84, bottom=0.2)
fig.text(
    LEFT, 0.95,
    f"June and July 2023 emit {jun_jul_share:.0%} of the year's N₂O from Tank 1",
    ha="left", fontsize=13, fontweight="bold",
)
fig.text(
    LEFT, 0.895,
    f"Avedøre WWTP, upper-bound estimate, total {total:,.0f} kg N₂O-N, June 2023 to May 2024",
    ha="left", fontsize=9.5, color="#444444",
)
fig.text(
    LEFT, 0.02,
    "Data: Hansen et al. (2024), Mendeley Data, doi:10.17632/xmbxhscgpr.4 (CC BY 4.0). "
    "Method and assumptions: see README.",
    fontsize=8, color="#666666",
)

# 5. Save output
out_path = Path("figures/n2o_emission_monthly.png")
out_path.parent.mkdir(parents=True, exist_ok=True)
plt.savefig(out_path, dpi=300)
plt.close(fig)
print(f"Saved {out_path}")
