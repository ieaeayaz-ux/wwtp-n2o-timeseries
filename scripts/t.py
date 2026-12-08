"""Small fault tests for qc_time.check_timestamps_and_gaps. Run: python t.py"""
import pandas as pd, numpy as np
from qc_time import check_timestamps_and_gaps

results = []
def check(name, df, expect, **kw):
    try:
        r = check_timestamps_and_gaps(df, **kw)
        ok, msg = expect(r)
    except Exception as e:
        ok, msg = False, f"ERROR {type(e).__name__}: {e}"
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {msg}")

def gaps(r):
    g = r["gaps"]
    return [(str(a.time())[:5], c, round(d)) for a, c, d in zip(g["start"], g["primary_cause"], g["duration_minutes"])]

t = pd.date_range("2023-06-01 00:00", periods=60, freq="1min", tz="UTC")
base = pd.DataFrame({"time_utc": t, "n2o_mg_n_l": np.linspace(0.01, 0.2, 60), "quality_flag": 0})

# A: missing 5 records, two bad flags, one identical and one conflicting duplicate
a = base.drop(index=range(20, 25)).copy()
a.loc[30:31, "quality_flag"] = 1
a = pd.concat([a, a.loc[[10]], a.loc[[40]].assign(n2o_mg_n_l=0.9)], ignore_index=True)
check("A mixed faults", a, lambda r: (gaps(r) == [("00:20", "MISSING_TIMESTAMP", 5), ("00:30", "BAD_QUALITY_FLAG", 2)]
      and len(r["series"]) == 55, f"gaps {gaps(r)}, records {len(r['series'])}"))

# B: clean data
check("B clean", base, lambda r: (r["gaps"].empty, f"{len(r['gaps'])} gaps"))

# C: +-10 s jitter on every record
c = base.copy(); c["time_utc"] += pd.to_timedelta(np.tile([0, 10, -10, 5], 15), unit="s")
check("C jitter", c, lambda r: (r["gaps"].empty and r["interval_minutes"] == 1, f"interval {r['interval_minutes']}, {len(r['gaps'])} gaps"))

# D: naive local time over the autumn clock change, one record missing
loc = pd.date_range("2023-10-29 01:00", periods=180, freq="1min", tz="Europe/Copenhagen").tz_localize(None)
d = pd.DataFrame({"time_utc": loc, "n2o_mg_n_l": 0.05, "quality_flag": 0}).drop(index=[150])
check("D autumn DST, naive", d, lambda r: ("DST_AMBIGUOUS_RESOLVED_BY_ORDER" in r["issues"]["issue"].tolist()
      and len(r["gaps"]) == 1, f"gaps {gaps(r)}, issues {r['issues']['issue'].tolist()}"))

# E: different value column name
check("E column name", base.rename(columns={"n2o_mg_n_l": "n2o"}), lambda r: (r["gaps"].empty, "ok"), value_column="n2o")

# F: explicit +01:00 / +02:00 offsets across the spring clock change
f_t = ["2023-03-26 01:56:00+01:00", "2023-03-26 01:58:00+01:00", "2023-03-26 03:00:00+02:00",
       "2023-03-26 03:02:00+02:00", "2023-03-26 03:04:00+02:00", "2023-03-26 03:06:00+02:00"]
check("F UTC offsets", pd.DataFrame({"time_utc": f_t, "n2o_mg_n_l": 0.1, "quality_flag": 0}),
      lambda r: (r["gaps"].empty and r["interval_minutes"] == 2, f"interval {r['interval_minutes']}, {len(r['gaps'])} gaps"))

# G: Avedoere-like timing: 2-min interval, single records one minute late, a phase switch,
#    and a 2-hour logger stop
g = pd.date_range("2023-12-04 10:01", periods=300, freq="2min", tz="UTC").append(
    pd.date_range("2023-12-04 22:04", periods=300, freq="2min", tz="UTC"))
g = pd.Series(g)
g[[20, 100, 400]] += pd.Timedelta(minutes=1)        # three one-off late records
g[200:300] += pd.Timedelta(minutes=1)               # switch to the other minute for a while
gdf = pd.DataFrame({"time_utc": g, "n2o_mg_n_l": 0.05, "quality_flag": 0})
check("G Avedoere-like timing", gdf, lambda r: (len(r["gaps"]) == 1 and r["gaps"]["gap_type"][0] == "OUTAGE",
      f"gaps {gaps(r)}, timing {r['timing_summary']}"))

# H: naive local time in the hour that does not exist in spring
h = pd.DataFrame({"time_utc": ["2023-03-26 01:58:00", "2023-03-26 02:00:00", "2023-03-26 03:00:00",
                               "2023-03-26 03:02:00", "2023-03-26 03:04:00", "2023-03-26 03:06:00"],
                  "n2o_mg_n_l": 0.1, "quality_flag": 0})
check("H spring DST, naive", h, lambda r: ("DST_NONEXISTENT" in r["issues"]["issue"].tolist(), f"issues {r['issues']['issue'].tolist()}"))

# I: 6 minutes of good flags between two multi-day bad-flag outages -> absorbed, reported
i_t = pd.date_range("2022-07-01", periods=4000, freq="2min", tz="UTC")
i = pd.DataFrame({"time_utc": i_t, "n2o_mg_n_l": 0.05, "quality_flag": 3})
i.loc[2000:2002, "quality_flag"] = 0
check("I island in long outage", i, lambda r: (len(r["gaps"]) == 1 and len(r["islands"]) == 1
      and r["islands"]["absorbed_record_count"][0] == 3 and r["series"]["usable"].sum() == 0
      and r["series"]["usable_including_islands"].sum() == 3,
      f"{len(r['gaps'])} outage, islands {r['islands'][['duration_minutes','absorbed_record_count']].values.tolist()}"))

# J: 10 minutes of good data between two 1-hour gaps -> not absorbed
j = pd.DataFrame({"time_utc": pd.date_range("2023-01-01", periods=200, freq="2min", tz="UTC"),
                  "n2o_mg_n_l": 0.05, "quality_flag": 0})
j.loc[50:79, "quality_flag"] = 3      # 60 min bad
j.loc[85:114, "quality_flag"] = 3     # 60 min bad, island of 5 records (10 min) between
check("J island between 1-h gaps", j, lambda r: (len(r["gaps"]) == 2 and r["islands"].empty,
      f"{len(r['gaps'])} gaps, {len(r['islands'])} islands"))

print(f"\n{sum(results)} of {len(results)} tests passed")
