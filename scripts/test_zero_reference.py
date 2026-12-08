"""Practical test of the zero-reference rule on Avedoere Tank 1, after the 2 Dec 2023 step.

Question: in records where O2 >= setpoint - tolerance and NH4 is low, is N2O close to zero?
Uses strict usable, non-floor N2O records from the QC module, and process signals
with quality flag 0, paired to the nearest N2O timestamp within 5 minutes.
"""
import numpy as np
import pandas as pd
from qc_time import check_timestamps_and_gaps
from qc_floor import label_floor_runs

RAW = "data/raw/avedore/aved_raw.csv"
P = "BIOLOGY.LINE 3 TANK 1."
TZ = "Europe/Copenhagen"

# --- N2O after the QC layers
n2o = pd.read_csv(RAW, usecols=["time", P + "N2O value", P + "N2O quality"]).rename(
    columns={"time": "time_utc", P + "N2O value": "n2o", P + "N2O quality": "quality_flag"})
n2o = n2o[n2o["n2o"].notna() | n2o["quality_flag"].notna()]
r = check_timestamps_and_gaps(n2o, value_column="n2o")
s, _, floor = label_floor_runs(r["series"], "n2o", r["interval_minutes"], 1.5 * r["interval_minutes"] * 60 + 15)
s = s[s["usable"] & (s["floor_label"] == "")][["time_utc", "n2o"]]

# --- process signals (quality 0 where a quality column exists)
def signal(stem, name):
    cols = pd.read_csv(RAW, nrows=0).columns
    use = ["time", P + stem + " value"] + ([P + stem + " quality"] if P + stem + " quality" in cols else [])
    d = pd.read_csv(RAW, usecols=use)
    if len(use) == 3:
        d = d[d[P + stem + " quality"] == 0]
    d = d[d[P + stem + " value"].notna()]
    d["time_utc"] = pd.to_datetime(d["time"], utc=True)
    return d[["time_utc", P + stem + " value"]].rename(columns={P + stem + " value": name}).sort_values("time_utc")

pairs = s.sort_values("time_utc")
for stem, name in [("O2", "o2"), ("O2.SETPOINT", "o2_sp"), ("NH4", "nh4")]:
    pairs = pd.merge_asof(pairs, signal(stem, name), on="time_utc", direction="nearest",
                          tolerance=pd.Timedelta("5min"))
pairs = pairs.dropna()

after = pairs[(pairs["time_utc"] >= "2023-12-03") & (pairs["time_utc"] < "2024-06-01")].copy()
print(f"Paired records after the step (3 Dec 2023 - 31 May 2024): {len(after):,}")
print(f"Sensor resolution: {floor.get('resolution', float('nan')):.5f} mg N/L")
print("\nNH4 distribution in that period (mg N/L):")
print(after["nh4"].describe(percentiles=[.05, .1, .25, .5]).round(2).to_string())

print("\nN2O in zero-reference records, for different rule settings:")
rows = []
for o2_tol in (0.0, 0.2):
    for nh4_max in (0.3, 0.5, 1.0, 2.0):
        ref = after[(after["o2"] >= after["o2_sp"] - o2_tol) & (after["nh4"] <= nh4_max)]
        rows.append({"O2 >= setpoint -": o2_tol, "NH4 <=": nh4_max, "records": len(ref),
                     "days with >=20": int((ref.groupby(ref["time_utc"].dt.tz_convert(TZ).dt.date).size() >= 20).sum()),
                     "N2O p5": ref["n2o"].quantile(.05), "N2O median": ref["n2o"].median(),
                     "N2O p95": ref["n2o"].quantile(.95)})
print(pd.DataFrame(rows).round(4).to_string(index=False))

print("\nFor comparison, all records in the same period:")
print(f"  N2O p5 {after['n2o'].quantile(.05):.4f}   median {after['n2o'].median():.4f}   p95 {after['n2o'].quantile(.95):.4f}")

ref = after[(after["o2"] >= after["o2_sp"] - 0.2) & (after["nh4"] <= 1.0)]
print("\nMonthly, rule O2 >= setpoint - 0.2 and NH4 <= 1.0:")
m = ref.groupby(ref["time_utc"].dt.tz_convert(TZ).dt.strftime("%Y-%m"))["n2o"]
print(pd.DataFrame({"records": m.size(), "p5": m.quantile(.05), "median": m.median()}).round(4).to_string())
