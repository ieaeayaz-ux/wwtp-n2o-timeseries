"""Put the N2O signal next to the process signals of Tank 1 (and Tank 2 for sludge).

Question: does the January-February 2024 N2O peak follow the cold-season chain
reported for Amsterdam West (TU Delft): temperature drops, ammonium rises,
operators raise the oxygen setpoint, and N2O peaks 6 to 7 weeks later?
And was Tank 1 run at a different sludge concentration (SS) than Tank 2?

Uses values with quality flag 0 where a quality column exists.
Output: figures/n2o_process_context.png, results/process_context_monthly.csv,
results/process_context_daily.csv
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from load_n2o import RAW_PATH

TZ = "Europe/Copenhagen"
PREFIX = "BIOLOGY.LINE 3 "
SIGNALS = {  # column stem in the raw file: (short name, unit)
    "TANK 1.N2O": ("n2o", "mg N/L"),
    "TANK 1.TEMPERATURE": ("temp", "°C"),
    "TANK 1.NH4": ("nh4", "mg N/L"),
    "TANK 1.NO3": ("no3", "mg N/L"),
    "TANK 1.O2": ("o2", "mg/L"),
    "TANK 1.O2.SETPOINT": ("o2_setpoint", "mg/L"),
    "TANK 1.SS": ("ss_tank1", "g/L"),
    "TANK 2.SS": ("ss_tank2", "g/L"),
}


def load_signals() -> pd.DataFrame:
    """Load the selected signals; set values with a bad quality flag to NaN."""
    header = pd.read_csv(RAW_PATH, nrows=0).columns
    value_cols = {f"{PREFIX}{s} value": name for s, (name, _) in SIGNALS.items()}
    quality_cols = {f"{PREFIX}{s} quality": name for s, (name, _) in SIGNALS.items()
                    if f"{PREFIX}{s} quality" in header}
    df = pd.read_csv(RAW_PATH, usecols=["time", *value_cols, *quality_cols])
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert(TZ)

    out = pd.DataFrame({"time": df["time"]})
    for col, name in value_cols.items():
        values = df[col]
        q_col = next((q for q, n in quality_cols.items() if n == name), None)
        if q_col is not None:
            values = values.where(df[q_col] == 0)
        out[name] = values
    print("Quality flag used for:", ", ".join(quality_cols.values()) or "none")
    print("No quality column for:", ", ".join(
        n for n in value_cols.values() if n not in quality_cols.values()) or "none")
    return out.set_index("time").sort_index()


def main() -> None:
    df = load_signals()
    daily = df.resample("D").mean()
    monthly = df.resample("MS").mean()
    monthly.index = monthly.index.strftime("%Y-%m")

    Path("results").mkdir(exist_ok=True)
    daily.to_csv("results/process_context_daily.csv")
    monthly.to_csv("results/process_context_monthly.csv")
    print("\nMonthly means, line 3:")
    print(monthly.round(2).to_string())

    names = [v for v in SIGNALS.values() if v[0] != "ss_tank2"]
    fig, axes = plt.subplots(len(names), 1, figsize=(12, 2.0 * len(names)), sharex=True)
    for ax, (name, unit) in zip(axes, names):
        ax.plot(daily.index, daily[name], lw=0.9, color="#005293", label="Tank 1")
        if name == "ss_tank1":
            ax.plot(daily.index, daily["ss_tank2"], lw=0.9, color="#9ecae1", label="Tank 2")
            ax.legend(fontsize=8, frameon=False, loc="upper left")
        ax.set_ylabel(f"{name}\n({unit})", fontsize=8)
        ax.grid(alpha=0.3)
        for start, end in [("2022-11-01", "2023-04-30"), ("2023-11-01", "2024-04-30")]:
            ax.axvspan(pd.Timestamp(start, tz=TZ), pd.Timestamp(end, tz=TZ),
                       color="#eeeeee", zorder=0)
    axes[0].set_title("Avedøre line 3: daily means of N₂O and process signals "
                      "(grey = November to April)", fontsize=10)
    fig.tight_layout()
    Path("figures").mkdir(exist_ok=True)
    fig.savefig("figures/n2o_process_context.png", dpi=200)
    print("\nSaved figures/n2o_process_context.png and results/process_context_*.csv")


if __name__ == "__main__":
    main()
