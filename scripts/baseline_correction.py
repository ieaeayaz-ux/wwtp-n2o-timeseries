"""Correct the sensor zero offset and check how it changes the emission result.

Background: Unisense Environment (M. H. Andersen, pers. comm., December 2026)
explained that their own copy of these data had a small offset of about 1% of
the sensor's dynamic range, caused by the 4-20 mA analog-to-digital conversion,
and that they corrected it by shifting the baseline. The Mendeley dataset used
here (Hansen et al., 2024) was extracted separately and is not corrected.

This script compares three versions of the June 2023 to May 2024 result:
  original  the uncorrected data, as in emission.py
  monthly   each month from June to November 2023 shifted up by its own
            median daily 5th-percentile baseline (the estimate in the README)
  period    one constant shift for the whole period before the December 2023
            step, as Unisense describes (baseline shifted)

Positive baselines after the step are not corrected: in winter and spring the
tank may truly hold some dissolved N2O at all times.

Output: results/baseline_correction_comparison.csv and a summary in the terminal.
Does not overwrite results/emission_monthly_2023_24.csv.
"""

from pathlib import Path

import pandas as pd

from emission import (
    emission_rate_g_n_h,
    load_emission_inputs,
    make_signal,
    make_valid_n2o,
    pair_emission_inputs,
)

TZ = "Europe/Copenhagen"
START = pd.Timestamp("2023-06-01", tz=TZ)
END = pd.Timestamp("2024-06-01", tz=TZ)
OFFSET_MONTHS = ["2023-06", "2023-07", "2023-08", "2023-09", "2023-10", "2023-11"]
OUT = Path("results/baseline_correction_comparison.csv")


def daily_baseline(n2o: pd.DataFrame) -> pd.Series:
    """Daily 5th percentile of valid N2O, by Copenhagen date (same as plot_baseline.py)."""
    local_date = n2o["time_utc"].dt.tz_convert(TZ).dt.date
    p5 = n2o.groupby(local_date)["n2o_mg_n_l"].quantile(0.05)
    p5.index = pd.to_datetime(p5.index)
    return p5


def find_step_date(p5: pd.Series, days: int = 7) -> pd.Timestamp:
    """First day after 15 Nov 2023 from which the baseline stays above -0.003 mg/L
    for `days` days in a row (a short rise of 2 to 3 days is not counted as the step)."""
    window = p5.loc["2023-11-15":"2024-01-31"]
    above = (window > -0.003).astype(int)
    run_complete = above.rolling(days).sum() == days
    step = run_complete[run_complete].index[0] - pd.Timedelta(days=days - 1)
    print("\nDaily baseline around the step (mg N2O-N/L):")
    print(p5.loc[step - pd.Timedelta("10D"): step + pd.Timedelta("6D")].round(4).to_string())
    print(f"Detected step: {step.date()}")
    return step


def corrected_versions(n2o: pd.DataFrame, p5: pd.Series, step: pd.Timestamp) -> dict:
    """Return the N2O table with three concentration columns: original, monthly, period."""
    df = n2o.copy()
    local = df["time_utc"].dt.tz_convert(TZ)
    month = local.dt.tz_localize(None).dt.to_period("M").astype(str)

    # Monthly shift: minus the month's median daily baseline, only for Jun-Nov 2023 and only if negative
    monthly_p5 = p5.groupby(p5.index.to_period("M").astype(str)).median()
    monthly_shift = (-monthly_p5.loc[OFFSET_MONTHS]).clip(lower=0).rename_axis("month")
    df["monthly"] = df["n2o_mg_n_l"] + month.map(monthly_shift).fillna(0.0)

    # Period shift: one constant for everything before the step (Unisense-style)
    before = p5.loc[START.tz_localize(None):step - pd.Timedelta("1D")]
    period_shift = max(0.0, -before.median())
    is_before = local.dt.tz_localize(None) < step
    df["period"] = df["n2o_mg_n_l"] + is_before * period_shift

    print("\nMonthly shifts (mg N2O-N/L):")
    print(monthly_shift.round(4).to_string())
    print(f"Period shift before {step.date()}: {period_shift:.4f} mg N2O-N/L")
    return df.rename(columns={"n2o_mg_n_l": "original"})


def monthly_emission(paired: pd.DataFrame, column: str) -> pd.Series:
    """Monthly emission (kg N) for one concentration column, same method as emission.py."""
    rate = emission_rate_g_n_h(paired[column], paired["temperature_c"], paired["airflow_nm3_h"])
    local = paired["time_utc"].dt.tz_convert(TZ)
    keep = rate.notna() & (local >= START) & (local < END)
    month = local[keep].dt.tz_localize(None).dt.to_period("M")
    mean_rate = rate[keep].groupby(month).mean()
    hours = mean_rate.index.map(lambda p: p.days_in_month * 24)
    return (mean_rate * hours / 1000.0).rename(column)


def shares(monthly: pd.Series) -> dict:
    """Seasonal shares of the annual total."""
    m = monthly.copy()
    m.index = m.index.astype(str)
    total = m.sum()
    pick = lambda months: m.loc[months].sum() / total
    return {
        "annual_kg_n": total,
        "jun_jul_share": pick(["2023-06", "2023-07"]),
        "aug_dec_share": pick(["2023-08", "2023-09", "2023-10", "2023-11", "2023-12"]),
        "jan_may_share": pick(["2024-01", "2024-02", "2024-03", "2024-04", "2024-05"]),
        "mar_jul_share": pick(["2024-03", "2024-04", "2024-05", "2023-06", "2023-07"]),
    }


def main() -> None:
    df = load_emission_inputs()
    n2o = make_valid_n2o(df)
    p5 = daily_baseline(n2o)
    step = find_step_date(p5)

    versions = corrected_versions(n2o, p5, step)
    paired = pair_emission_inputs(
        versions, make_signal(df, "airflow_nm3_h"), make_signal(df, "temperature_c")
    )

    table = pd.concat(
        [monthly_emission(paired, c) for c in ("original", "monthly", "period")], axis=1
    )
    table.index = table.index.astype(str).rename("month")
    OUT.parent.mkdir(exist_ok=True)
    table.to_csv(OUT, index_label="month")

    print("\nMonthly N2O-N emission, Tank 1 (kg N, upper bound):")
    print(table.round(1).to_string())

    summary = pd.DataFrame({c: shares(table[c]) for c in table.columns})
    print("\nAnnual total and seasonal shares:")
    print(summary.T.round(3).to_string())
    for c in ("monthly", "period"):
        change = table[c].sum() / table["original"].sum() - 1
        print(f"Change in annual total, {c} vs original: {change:+.1%}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
