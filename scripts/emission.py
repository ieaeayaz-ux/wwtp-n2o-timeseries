"""
Calculate dissolved N2O emissions from Avedøre WWTP Tank 1.

This first version loads the required signals and pairs valid N2O
observations with the nearest airflow and temperature observations.
"""

import pandas as pd

from load_n2o import RAW_PATH

COLUMNS = {
    "time": "time_utc",
    "BIOLOGY.LINE 3 TANK 1.N2O value": "n2o_mg_n_l",
    "BIOLOGY.LINE 3 TANK 1.N2O quality": "n2o_quality",
    "BIOLOGY.LINE 3 TANK 1.Q.AIRFLOW value": "airflow_nm3_h",
    "BIOLOGY.LINE 3 TANK 1.TEMPERATURE value": "temperature_c",
}

AIRFLOW_TOLERANCE = pd.Timedelta("2min")
TEMPERATURE_TOLERANCE = pd.Timedelta("1h")


def load_emission_inputs() -> pd.DataFrame:
    """Read only the columns needed for emissions and convert time to UTC."""
    df = pd.read_csv(RAW_PATH, usecols=list(COLUMNS)).rename(columns=COLUMNS)
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    return df.sort_values("time_utc").reset_index(drop=True)


def make_valid_n2o(df: pd.DataFrame) -> pd.DataFrame:
    """Return valid N2O observations: value present and quality 0."""
    keep = df["n2o_mg_n_l"].notna() & (df["n2o_quality"] == 0)
    return df.loc[keep, ["time_utc", "n2o_mg_n_l"]].copy()


def make_signal(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows where one signal (airflow or temperature) has a value."""
    return df.loc[df[column].notna(), ["time_utc", column]].copy()


def pair_emission_inputs(
    n2o: pd.DataFrame,
    airflow: pd.DataFrame,
    temperature: pd.DataFrame,
) -> pd.DataFrame:
    """Pair each valid N2O value with the nearest airflow and temperature."""
    paired = pd.merge_asof(
        n2o, airflow, on="time_utc", direction="nearest", tolerance=AIRFLOW_TOLERANCE
    )
    paired = pd.merge_asof(
        paired, temperature, on="time_utc", direction="nearest", tolerance=TEMPERATURE_TOLERANCE
    )
    return paired


def main() -> None:
    df = load_emission_inputs()

    n2o = make_valid_n2o(df)
    airflow = make_signal(df, "airflow_nm3_h")
    temperature = make_signal(df, "temperature_c")

    print(f"Airflow values: {len(airflow):,}")
    print(f"Temperature values: {len(temperature):,}")

    paired = pair_emission_inputs(n2o, airflow, temperature)

    n_n2o = len(paired)
    n_airflow = paired["airflow_nm3_h"].notna().sum()
    n_temperature = paired["temperature_c"].notna().sum()

    print(f"Valid N2O rows: {n_n2o:,}")
    print(f"Paired with airflow within 2 min: {n_airflow:,} ({n_airflow / n_n2o:.1%})")
    print(f"Paired with temperature within 1 h: {n_temperature:,} ({n_temperature / n_n2o:.1%})")


if __name__ == "__main__":
    main()
