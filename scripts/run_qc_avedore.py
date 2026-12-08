import pandas as pd
from qc_time import check_timestamps_and_gaps

COLUMNS = {
    "time": "time_utc",
    "BIOLOGY.LINE 3 TANK 1.N2O value": "n2o_mg_n_l",
    "BIOLOGY.LINE 3 TANK 1.N2O quality": "quality_flag",
}

df = pd.read_csv("data/raw/avedore/aved_raw.csv", usecols=list(COLUMNS)).rename(columns=COLUMNS)
df = df[df["n2o_mg_n_l"].notna() | df["quality_flag"].notna()]

r = check_timestamps_and_gaps(df)

pd.set_option("display.width", 200)
print("Interval:", r["interval_minutes"], "minutes", f"(stability {r['interval_stability']:.1%})")
print("Coverage:", r["coverage"])
print("Timing:", r["timing_summary"])
print("\nIssues:")
print(r["issues"]["issue"].value_counts() if len(r["issues"]) else "none")
print("\nGap types:")
print(r["gaps"]["gap_type"].value_counts())
print("\nOutages:")
print(r["gaps"][r["gaps"]["gap_type"] == "OUTAGE"].to_string())
