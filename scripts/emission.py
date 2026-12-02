"""
Calculate dissolved N2O emissions from Avedøre WWTP Tank 1.

This first version loads the required signals and pairs valid N2O
observations with the nearest airflow and temperature observations.
"""

from pathlib import Path

import numpy as np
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

# Henry's law solubility constant at 298.15 K [mol/(m^3*Pa)] and van 't Hoff
# temperature dependence [K], from Sander (2023) / Burkholder et al. (2019).
H_298 = 2.4e-4
H_TEMP_K = 2600.0
T_REF_K = 298.15
C_TO_K = 273.15

P_ATM = 101_325.0         # standard atmospheric pressure [Pa]
MOL_PER_NM3 = 44.6        # mol of gas per normal m^3 (0 degC, 1 atm)
G_N_PER_MOL_N2O = 28.0    # 2 x 14 g N per mol N2O


def emission_rate_g_n_h(n2o_mg_n_l, temperature_c, airflow_nm3_h):
    """N2O emission rate in g N/h, assuming bubbles leave in equilibrium with the liquid.

    This is an upper bound: real bubbles leave before they reach equilibrium.
    Works on single values and on whole columns.
    """
    temp_k = temperature_c + C_TO_K
    h_t = H_298 * np.exp(H_TEMP_K * (1.0 / temp_k - 1.0 / T_REF_K))

    c_aq_mol_m3 = n2o_mg_n_l / G_N_PER_MOL_N2O   # 1 mg N/L = 1 g N/m^3
    p_n2o_pa = c_aq_mol_m3 / h_t                  # equilibrium partial pressure [Pa]
    y_n2o = p_n2o_pa / P_ATM                      # mole fraction in the off-gas [-]

    gas_mol_h = airflow_nm3_h * MOL_PER_NM3
    return gas_mol_h * y_n2o * G_N_PER_MOL_N2O


# Check against the hand calculation: 0.1 mg N/L, 15 degC, 2,000 Nm^3/h -> 270.8 g N/h
CHECK = emission_rate_g_n_h(0.1, 15.0, 2000.0)
assert abs(CHECK - 270.8) < 0.5, CHECK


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


def annual_emission(paired: pd.DataFrame, tz: str = "Europe/Copenhagen"):
    """Annual N2O-N emission (kg N/yr) for 1 June 2023 to 31 May 2024.

    Each month's mean rate is multiplied by the hours in that month, so missing
    minutes are assumed to behave like the observed minutes of the same month.
    """
    df = paired.dropna(subset=["rate_g_n_h"]).copy()
    df["local_time"] = df["time_utc"].dt.tz_convert(tz)

    start_local = pd.Timestamp("2023-06-01", tz=tz)
    end_local = pd.Timestamp("2024-06-01", tz=tz)
    df = df.loc[(df["local_time"] >= start_local) & (df["local_time"] < end_local)]

    month_period = df["local_time"].dt.tz_localize(None).dt.to_period("M")
    monthly = (
        df.groupby(month_period)["rate_g_n_h"]
        .agg(mean_rate_g_n_h="mean", count="count")
        .rename_axis("month")
    )
    monthly["hours_in_month"] = monthly.index.map(lambda p: p.days_in_month * 24)
    monthly["coverage"] = monthly["count"] / (monthly["hours_in_month"] * 30)  # 30 two-minute slots per hour
    monthly["emission_kg_n"] = monthly["mean_rate_g_n_h"] * monthly["hours_in_month"] / 1000.0

    annual_kg_n = monthly["emission_kg_n"].sum()

    print("\nMonthly N2O-N emission, Tank 1 (upper bound):")
    print(monthly.round({"mean_rate_g_n_h": 1, "coverage": 3, "emission_kg_n": 1}).to_string())
    print(f"\nAnnual N2O-N emission (1 Jun 2023 - 31 May 2024): {annual_kg_n:,.0f} kg N/yr")

    Path("results").mkdir(exist_ok=True)
    monthly.to_csv("results/emission_monthly_2023_24.csv")
    return annual_kg_n, monthly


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

    print(f"\nCheck against hand calculation: {CHECK:.1f} g N/h (expected 270.8)")
    paired["rate_g_n_h"] = emission_rate_g_n_h(
        paired["n2o_mg_n_l"], paired["temperature_c"], paired["airflow_nm3_h"]
    )
    print("\nEmission rate per paired value (g N2O-N/h, upper bound):")
    print(paired["rate_g_n_h"].describe().round(1).to_string())

    annual_emission(paired)


if __name__ == "__main__":
    main()
