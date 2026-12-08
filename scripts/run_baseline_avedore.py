import pandas as pd
from qc_time import check_timestamps_and_gaps
from qc_floor import label_floor_runs
from qc_baseline import check_baseline

COLUMNS = {
    "time": "time_utc",
    "BIOLOGY.LINE 3 TANK 1.N2O value": "n2o_mg_n_l",
    "BIOLOGY.LINE 3 TANK 1.N2O quality": "quality_flag",
}
df = pd.read_csv("data/raw/avedore/aved_raw.csv", usecols=list(COLUMNS)).rename(columns=COLUMNS)
df = df[df["n2o_mg_n_l"].notna() | df["quality_flag"].notna()]

r = check_timestamps_and_gaps(df)
threshold_s = 1.5 * r["interval_minutes"] * 60 + 15
series, runs, floor = label_floor_runs(r["series"], "n2o_mg_n_l", r["interval_minutes"], threshold_s)
b = check_baseline(series, "n2o_mg_n_l", r["interval_minutes"], floor.get("resolution"))

pd.set_option("display.width", 200)
print("Day status:", b["status_counts"])
print(f"Noise scale: {b['noise']:.5f} mg N/L   Negative-offset limit: {b['negative_limit']:.5f} mg N/L")
print("\nSteps:")
print(b["steps"].to_string() if len(b["steps"]) else "none")
print(f"Above-zero limit: {b['above_zero_limit']:.5f} mg N/L")
print("\nCandidate steps (review):")
print(b["candidate_steps"].to_string() if len(b["candidate_steps"]) else "none")
print("\nTrends of the low end between steps:")
print(b["trends"].round(5).to_string() if len(b["trends"]) else "none")
print("\nNegative offset periods:")
print(b["negative_offset_periods"].to_string() if len(b["negative_offset_periods"]) else "none")
d = b["daily"]
print("\nMonthly median baseline (known days) and day status:")
m = d.groupby(d.index.strftime("%Y-%m")).agg(
    low_end=("baseline_low_end", "median"),
    known=("status", lambda x: (x == "KNOWN").sum()),
    above_zero=("status", lambda x: (x == "ABOVE_ZERO").sum()),
    censored=("status", lambda x: (x == "BASELINE_CENSORED").sum()),
    unknown=("status", lambda x: x.isin(["BASELINE_UNKNOWN", "NO_DATA"]).sum()))
print(m.round(4).to_string())
