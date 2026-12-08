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
print("\nAbsorbed islands:")
print(r["islands"].to_string() if len(r["islands"]) else "none")
print("\nOutages with absorbed islands:")
o = r["gaps"][r["gaps"]["n_islands"] > 0]
for _, row in o.iterrows():
    print(f"  {row['start']} to {row['end']}: {row['duration_minutes'] / 1440:.1f} days, "
          f"{row['n_islands']} islands ({row['island_minutes']:.0f} min)")
c = r["coverage"]
print(f"Usable coverage: {c['usable_share_including_islands']:.4%} including islands, "
      f"{c['usable_share_of_expected']:.4%} strict")
print("\nOutages:")
print(r["gaps"][r["gaps"]["gap_type"] == "OUTAGE"].to_string())
