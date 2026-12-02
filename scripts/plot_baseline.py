"""Plot the daily 5th-percentile N2O baseline for the Avedøre dataset.

The daily P5 is used to detect a persistent sensor zero-point offset:
it is less sensitive to isolated spikes or glitches than the daily minimum.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from load_n2o import (
    RAW_PATH,
    filter_valid_n2o,
    load_raw_data,
    normalise_time,
)

FIGURE_PATH = Path("figures/n2o_daily_baseline.png")


def calculate_daily_baseline(df_valid: pd.DataFrame) -> pd.Series:
    """Calculate the daily 5th percentile of valid N2O concentrations.

    Days without valid data stay as NaN, so the outage shows as a gap in the plot.
    """
    baseline = (
        df_valid
        .groupby("local_date")["n2o_mg_n_l"]
        .quantile(0.05)
        .rename("n2o_p5_mg_n_l")
    )
    baseline.index = pd.to_datetime(baseline.index)
    return baseline.asfreq("D")


def plot_daily_baseline(baseline: pd.Series) -> None:
    """Plot the daily N2O baseline with a zero-reference line."""
    fig, ax = plt.subplots(figsize=(12, 5))

    ax.plot(baseline.index, baseline.values, color="#005293", lw=1.0)
    ax.axhline(0, color="#999999", lw=0.8)

    ax.set_title(
        "Daily 5th-percentile dissolved N₂O baseline\n"
        "Avedøre WWTP, June 2022–June 2024"
    )
    ax.set_xlabel("Date")
    ax.set_ylabel("N₂O-N concentration (mg N/L)")
    ax.grid(True, alpha=0.3)

    fig.tight_layout()

    FIGURE_PATH.parent.mkdir(exist_ok=True)
    fig.savefig(FIGURE_PATH, dpi=200)
    plt.close(fig)

    print(f"Saved figure to: {FIGURE_PATH}")


def main() -> None:
    df = load_raw_data(RAW_PATH)
    df = normalise_time(df)
    df_valid = filter_valid_n2o(df)
    print(df_valid["n2o_mg_n_l"].round(4).value_counts().head(5))
  

    baseline = calculate_daily_baseline(df_valid)
    print("\nMedian daily baseline per month (mg N2O-N/L):")
    print(baseline.groupby(baseline.index.to_period("M")).median().round(3).to_string())
    plot_daily_baseline(baseline)


if __name__ == "__main__":
    main()
