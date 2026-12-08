import pandas as pd
from qc_time import check_timestamps_and_gaps
from qc_floor import label_floor_runs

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

pd.set_option("display.width", 200)
print("Floor evidence:")
for k, v in floor.items():
    print(f"  {k}: {v}")
if len(runs):
    print("\nFloor runs by label:")
    print(runs.groupby("label")["duration_minutes"].describe().round(1).to_string())
    print("\nFloor records per month (SENSOR_FLOOR):")
    f = series[series["floor_label"] == "SENSOR_FLOOR"]
    print(f.groupby(f["time_utc"].dt.strftime("%Y-%m")).size().to_string())
    print("\nFive longest floor runs:")
    print(runs.sort_values("duration_minutes", ascending=False).head(5).to_string())
