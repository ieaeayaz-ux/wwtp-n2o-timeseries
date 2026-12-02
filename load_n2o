"""Load and time-normalise the Avedøre N2O dataset.

Steps 1-3:
1. Load only the columns needed for the first N2O question.
2. Convert timestamps to UTC.
3. Add a Copenhagen local-time hour column for daily-pattern analysis.
"""

from pathlib import Path

import pandas as pd

RAW_PATH = Path("data/raw/avedore/aved_raw.csv")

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
    df = pd.read_csv(
        path,
        usecols=list(COLUMNS),
    )
    return df.rename(columns=COLUMNS)


def normalise_time(df: pd.DataFrame) -> pd.DataFrame:
    """Convert timestamps to UTC and add Copenhagen local hour."""
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)

    is_sorted = df["time_utc"].is_monotonic_increasing
    print(f"Timestamps already sorted: {is_sorted}")

    duplicate_timestamps = df["time_utc"].duplicated().sum()
    print(f"Duplicate timestamps: {duplicate_timestamps:,}")

    df = df.sort_values("time_utc").reset_index(drop=True)

    df["time_copenhagen"] = df["time_utc"].dt.tz_convert(LOCAL_TIMEZONE)
    df["local_hour"] = df["time_copenhagen"].dt.hour
    df["local_date"] = df["time_copenhagen"].dt.date

    return df


def main() -> None:
    df = load_raw_data(RAW_PATH)
    df = normalise_time(df)

    n2o_not_na = df["n2o_mg_n_l"].notna().sum()

    print(f"Rows loaded: {len(df):,}")
    print(f"N2O values that are not NaN: {n2o_not_na:,}")
    print(f"Time range: {df['time_utc'].min()} to {df['time_utc'].max()}")
    print(df[["time_utc", "time_copenhagen", "local_hour"]].head())
    print(df[["time_utc", "time_copenhagen", "local_hour"]].tail())


if __name__ == "__main__":
    main()
