"""Tests for the sensor floor check. Run: python t_floor.py"""
import numpy as np, pandas as pd
from qc_time import check_timestamps_and_gaps
from qc_floor import label_floor_runs

results = []
def check(name, ok, msg):
    results.append(ok); print(f"{'PASS' if ok else 'FAIL'}  {name}: {msg}")

rng = np.random.default_rng(0)
def make(values, flags=None):
    n = len(values)
    df = pd.DataFrame({"time_utc": pd.date_range("2023-01-01", periods=n, freq="2min", tz="UTC"),
                       "n2o_mg_n_l": np.round(values, 4), "quality_flag": 0 if flags is None else flags})
    r = check_timestamps_and_gaps(df)
    return label_floor_runs(r["series"], "n2o_mg_n_l", r["interval_minutes"], 195)

# K: real signal (rounded to 0.0001) clipped at -0.0237 during long low periods
n = 5000
signal = 0.05 + 0.04 * np.sin(np.arange(n) / 120) + rng.normal(0, 0.003, n)
signal[1000:1100] = -0.05          # 200 minutes below the floor
signal[3000:3003] = -0.05          # 6 minutes below the floor
k = np.maximum(signal, -0.0237)
s, runs, f = make(k)
check("K floor found", f["floor_value"] == -0.0237 and f["count_ratio"] >= 10, f"floor {f['floor_value']}, ratio {f.get('count_ratio')}")
check("K long run = SENSOR_FLOOR, short = SHORT_FLOOR_RUN",
      f["n_sensor_floor_runs"] == 1 and f["n_short_floor_runs"] == 1 and f["records_sensor_floor"] == 100,
      f"{f['n_sensor_floor_runs']} floor runs ({f['records_sensor_floor']} rec), {f['n_short_floor_runs']} short")

# L: no floor in a continuous signal
s, runs, f = make(0.1 + rng.normal(0, 0.02, 5000))
check("L no floor in continuous data", f["floor_value"] is None, f"floor {f['floor_value']}")

# M: floor values with bad flags are not used to detect, only counted
flags = np.zeros(5000, dtype=int); flags[2000:2500] = 3
m = 0.05 + 0.04 * np.sin(np.arange(5000) / 120) + rng.normal(0, 0.003, 5000)
m[2000:2500] = -0.0237             # only while flagged bad
s, runs, f = make(m, flags)
check("M bad-flag floor ignored for detection", f["floor_value"] is None,
      f"floor {f['floor_value']} (bad-flag records at floor are diagnostic only)")

# N: a real low but varying period is not a floor
low = 0.05 + 0.04 * np.sin(np.arange(5000) / 120) + rng.normal(0, 0.003, 5000)
low[1000:1300] = rng.normal(0.001, 0.0008, 300)
s, runs, f = make(low)
check("N varying low values are not a floor", f["floor_value"] is None, f"floor {f['floor_value']}")

print(f"\n{sum(results)} of {len(results)} tests passed")
