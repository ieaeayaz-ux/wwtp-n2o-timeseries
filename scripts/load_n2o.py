"""Load and time-normalise the Avedøre N2O dataset.

1. Load only the columns needed for the first N2O question.
2. Convert timestamps to UTC and check the time index.
3. Add a Copenhagen local-time hour column for daily-pattern analysis.
4. Keep N2O values with a good-quality flag (quality 0).
"""

from pathlib import Path

import pandas as pd

RAW_PATH = Path("data/raw/avedore/aved_raw.csv")
EXPECTED_ROWS = 525_600  # two years at one value every 2 minutes

COLUMNS = {
    "time": "time_utc",
    "BIOLOGY.LINE 3 TANK 1.N2O value": "n2o_mg_n_l",
    "BIOLOGY.LINE 3 TANK 1.N2O quality": "n2o_quality",
    "BIOLOGY.LINE 3 TANK 1.PROCESSPHASE value": "process_phase",
    "BIOLOGY.LINE 3 TANK 1.PROCESSPHASE quality": "process_phase_quality",
}

LOCAL_TIMEZONE = "Europe/Copenhagen"


def load_raw_data(path: Path) -> pd.DataFrame:
    """Read only the selected columns from the raw CSV."""
    df = pd.read_csv(path, usecols=list(COLUMNS))
    return df.rename(columns=COLUMNS)


def normalise_time(df: pd.DataFrame) -> pd.DataFrame:
    """Convert timestamps to UTC, check the order, add Copenhagen local hour."""
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    print(f"Sorted in the raw file: {df['time_utc'].is_monotonic_increasing}")
    print(f"Duplicate timestamps: {df['time_utc'].duplicated().sum()}")
    df = df.sort_values("time_utc").reset_index(drop=True)

    df["time_copenhagen"] = df["time_utc"].dt.tz_convert(LOCAL_TIMEZONE)
    df["local_hour"] = df["time_copenhagen"].dt.hour
    df["local_date"] = df["time_copenhagen"].dt.date
    return df


def filter_valid_n2o(df: pd.DataFrame) -> pd.DataFrame:
    """Keep N2O rows with a value and quality 0 (good).

    Rows with a NaN quality flag are excluded because their quality cannot be verified.
    """
    has_value = df["n2o_mg_n_l"].notna()
    print("N2O quality counts (rows with a value only):")
    print(df.loc[has_value, "n2o_quality"].value_counts(dropna=False))

    df_valid = df[has_value & (df["n2o_quality"] == 0)].copy()
    print(f"Valid N2O rows: {len(df_valid):,}")
    print(f"Share of {EXPECTED_ROWS:,} expected timestamps: {len(df_valid) / EXPECTED_ROWS:.1%}")
    print(f"Bad share: {1 - len(df_valid) / has_value.sum():.1%}")

    bad_share_by_month = (
        df.loc[has_value]
        .groupby(df["time_utc"].dt.to_period("M"))["n2o_quality"]
        .mean()
    )
    print("\nBad-quality share by month (among N2O values that are not NaN):")
    print(bad_share_by_month.rename("bad_share").map("{:.1%}".format).to_string())
    return df_valid


def monthly_summary(df_valid: pd.DataFrame) -> pd.DataFrame:
    """Summarise valid N2O observations for June 2023 to May 2024.

    The summary uses Copenhagen local time, groups observations by month,
    and reports the number of valid observations, median, mean and 95th
    percentile of dissolved N2O concentration.
    """
    start = pd.Timestamp("2023-06-01", tz=LOCAL_TIMEZONE)
    end = pd.Timestamp("2024-06-01", tz=LOCAL_TIMEZONE)

    df_year = df_valid.loc[
        (df_valid["time_copenhagen"] >= start)
        & (df_valid["time_copenhagen"] < end)
    ].copy()

    summary = (
        df_year
        .groupby(df_year["time_copenhagen"].dt.to_period("M"))["n2o_mg_n_l"]
        .agg(
            count="count",
            median="median",
            mean="mean",
            p95=lambda s: s.quantile(0.95),
            share_negative=lambda s: (s < 0).mean(),
            share_at_floor=lambda s: (s.round(4) == -0.0237).mean(),
        )
        .rename_axis("month")
    )

    print("\nMonthly dissolved N2O, June 2023 to May 2024 (mg N2O-N/L):")
    print(summary.round(3).to_string())

    results_dir = Path("results")
    results_dir.mkdir(exist_ok=True)
    output_path = results_dir / "n2o_monthly_2023_24.csv"
    summary.to_csv(output_path, index_label="month")
    print(f"\nSaved monthly summary to: {output_path}")

    return summary


def main() -> None:
    df = load_raw_data(RAW_PATH)
    df = normalise_time(df)

    print(f"Rows loaded: {len(df):,}")
    print(f"N2O values that are not NaN: {df['n2o_mg_n_l'].notna().sum():,}")
    print(f"Time range: {df['time_utc'].min()} to {df['time_utc'].max()}")

    df_valid = filter_valid_n2o(df)
    monthly_summary(df_valid)


if __name__ == "__main__":
    main()
