"""Tests for the baseline and step check. Run: python t_baseline.py"""
import numpy as np, pandas as pd
from qc_time import check_timestamps_and_gaps
from qc_floor import label_floor_runs
from qc_baseline import check_baseline

results = []
def check(name, ok, msg):
    results.append(ok); print(f"{'PASS' if ok else 'FAIL'}  {name}: {msg}")

rng = np.random.default_rng(2)
def build(days, offset_fn, floor=-0.0237):
    n = days * 720
    t = pd.date_range("2023-06-01", periods=n, freq="2min", tz="UTC")
    hour = (t.hour + t.minute / 60).to_numpy()
    true = np.clip(0.06 * np.sin((hour - 6) / 24 * 2 * np.pi), 0, None) + rng.normal(0, 0.002, n).clip(0)
    reading = true + offset_fn(np.arange(n) / 720) + rng.normal(0, 0.0008, n)
    reading = np.maximum(np.round(reading / 0.001157403) * 0.001157403, floor)
    df = pd.DataFrame({"time_utc": t, "n2o_mg_n_l": reading, "quality_flag": 0})
    r = check_timestamps_and_gaps(df)
    s, runs, f = label_floor_runs(r["series"], "n2o_mg_n_l", r["interval_minutes"], 195)
    return check_baseline(s, "n2o_mg_n_l", r["interval_minutes"], f.get("resolution"))

# O: offset -0.010 that ends with a step on day 90
o = build(150, lambda d: np.where(d < 90, -0.010, 0.0))
st = o["steps"]
check("O one step found near day 90", len(st) == 1 and abs((pd.Timestamp(st["step_day"][0]) - pd.Timestamp("2023-08-30")).days) <= 1
      and abs(st["shift"][0] - 0.010) < 0.002, st[["step_day", "shift", "shift_in_noise_units"]].values.tolist() if len(st) else "no step")
check("O negative offset period before the step", len(o["negative_offset_periods"]) == 1,
      o["negative_offset_periods"][["start", "end", "median_smoothed_baseline"]].values.tolist())

# P: no offset, no step
p = build(150, lambda d: 0.0 * d)
check("P no step, no negative offset", p["steps"].empty and p["negative_offset_periods"].empty,
      f"{len(p['steps'])} steps, {len(p['negative_offset_periods'])} negative periods")

# Q: offset so large that most of each day sits on the floor -> BASELINE_UNKNOWN, not a fake baseline
q = build(60, lambda d: np.full_like(d, -0.03))
check("Q floor-heavy days are BASELINE_UNKNOWN or CENSORED", (q["status_counts"].get("BASELINE_UNKNOWN or CENSORED", 0) + q["status_counts"].get("BASELINE_CENSORED", 0)) >= 55,
      q["status_counts"])

# R: two steps (down then back up)
r = build(200, lambda d: np.where((d >= 60) & (d < 130), -0.012, 0.0))
check("R two steps found", len(r["steps"]) == 2, r["steps"][["step_day", "shift"]].values.tolist() if len(r["steps"]) else "none")

# S: offset, then a stretch where the sensor sits on the floor, then the offset is gone
#    -> no detected step (no evidence), but a CANDIDATE_STEP across the gap
def s_offset(d):
    return np.where(d < 60, -0.010, np.where(d < 80, -0.05, 0.0))
sres = build(140, s_offset)
c = sres["candidate_steps"]
check("S candidate step across censored stretch", len(c) == 1 and abs(c["shift"][0] - 0.010) < 0.003,
      c[["gap_start", "gap_end", "shift"]].values.tolist() if len(c) else f"none; steps {sres['steps'][['step_day','shift']].values.tolist() if len(sres['steps']) else []}")

# T: steady upward drift of the zero after a reset -> POSSIBLE_DRIFT_OR_PROCESS, no step
tres = build(180, lambda d: 0.0001 * d)
tr = tres["trends"]
check("T drift reported as trend, not as a step", tres["steps"].empty and (tr["label"] == "POSSIBLE_DRIFT_OR_PROCESS").any(),
      tr[["start", "end", "slope_per_30_days", "label"]].round(4).values.tolist())

print(f"\n{sum(results)} of {len(results)} tests passed")
