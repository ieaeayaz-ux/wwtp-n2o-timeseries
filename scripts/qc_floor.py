"""Sensor floor check (second layer of the QC module).

Design (Isil Eda Ayaz):
  1. Look only at strict usable records (good flag, value present, not an
     absorbed island), the same records later used for baselines and emissions.
     Bad-flagged records at the same value are counted for diagnosis only.
  2. Find the floor from the data, with no fixed value: a histogram bin whose
     count is at least `ratio_threshold` times the median count of its 20 nearest
     non-empty bins, at the bottom of the distribution (almost no mass below it).
  3. Label runs at the floor by duration, not by number of records: at least
     `min_run_minutes` -> SENSOR_FLOOR, shorter -> SHORT_FLOOR_RUN. A genuine low
     concentration still varies; the sensor responds in about a minute, so ten
     minutes at one repeated value is not a real reading.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class FloorConfig:
    bin_width: float | None = None      # None: inferred from the data's resolution
    n_neighbour_bins: int = 20
    ratio_threshold: float = 10.0
    max_share_below: float = 0.001      # "little or no mass below" the floor
    min_run_minutes: float = 10.0


def _resolution(values: np.ndarray) -> float:
    """Smallest common step between distinct values (the logger's resolution)."""
    u = np.unique(np.round(values, 9))
    if len(u) < 2:
        return 1e-6
    d = np.diff(u)
    d = d[d > 1e-12]
    # most common step, robust to a few odd values
    steps, counts = np.unique(np.round(d, 9), return_counts=True)
    return float(steps[np.argmax(counts)])


def detect_floor(values: pd.Series, config: FloorConfig | None = None) -> dict:
    """Return the detected floor and the evidence for it, or floor_value=None."""
    config = config or FloorConfig()
    v = values.dropna().to_numpy(dtype=float)
    width = config.bin_width or _resolution(v)

    bins = np.floor(v / width + 0.5).astype(np.int64)        # bin = nearest multiple of width
    bin_ids, counts = np.unique(bins, return_counts=True)
    n = len(v)

    m = len(bin_ids)
    w = config.n_neighbour_bins
    if m <= w:
        return {"floor_value": None, "floor_tolerance": width, "n_values": n}

    # The 20 nearest non-empty bins: 10 below and 10 above, shifted at the edges
    # so there are always 20 (e.g. the lowest bin uses the 20 bins above it).
    k = np.arange(m)
    start = np.clip(k - w // 2, 0, m - w - 1)
    idx = start[:, None] + np.arange(w + 1)[None, :]
    neighbour_counts = np.where(idx == k[:, None], np.nan, counts[idx].astype(float))
    local_median = np.nanmedian(neighbour_counts, axis=1)
    ratio = counts / local_median
    share_below = np.r_[0, np.cumsum(counts)[:-1]] / n

    ok = (ratio >= config.ratio_threshold) & (share_below <= config.max_share_below)
    best = None
    if ok.any():
        j = np.flatnonzero(ok)[np.argmax(ratio[ok])]
        best = {"bin": bin_ids[j], "floor_count": int(counts[j]),
                "local_median_count": float(local_median[j]),
                "count_ratio": float(ratio[j]), "share_below": float(share_below[j])}

    if best is None:
        return {"floor_value": None, "floor_tolerance": width, "n_values": n}

    in_bin = v[bins == best["bin"]]
    exact, exact_counts = np.unique(np.round(in_bin, 9), return_counts=True)
    floor_value = float(exact[np.argmax(exact_counts)])
    return {
        "floor_value": floor_value,
        # half a step: only values in the floor's own bin, not the next value up
        "floor_tolerance": width / 2,
        "resolution": width,
        "floor_count": best["floor_count"],
        "local_median_count": best["local_median_count"],
        "count_ratio": round(best["count_ratio"], 1),
        "share_below_floor": best["share_below"],
        "share_at_floor": best["floor_count"] / n,
        "n_values": n,
    }


def label_floor_runs(series: pd.DataFrame, value_column: str, interval_minutes: float,
                     gap_threshold_seconds: float, config: FloorConfig | None = None):
    """Label strict usable records at the floor; return (series, runs, summary)."""
    config = config or FloorConfig()
    series = series.copy()
    usable = series["usable"].to_numpy()
    floor = detect_floor(series.loc[usable, value_column], config)
    series["floor_label"] = ""

    if floor["floor_value"] is None:
        floor.update({"n_sensor_floor_runs": 0, "n_short_floor_runs": 0,
                      "records_sensor_floor": 0, "records_short_floor_run": 0,
                      "bad_flag_records_at_floor": 0})
        return series, pd.DataFrame(), floor

    values = series[value_column].to_numpy(dtype=float)
    at_floor = np.abs(values - floor["floor_value"]) <= floor["floor_tolerance"]
    floor["bad_flag_records_at_floor"] = int((at_floor & ~usable & ~np.isnan(values)).sum())

    # Runs: consecutive strict usable records at the floor, broken by any other
    # record or by missing time between records.
    t = series["time_utc"]
    step = t.diff().dt.total_seconds().fillna(0).to_numpy()
    on = at_floor & usable
    starts = on & ~(np.r_[False, on[:-1]] & (step <= gap_threshold_seconds))
    run_id = np.cumsum(starts)
    run_id[~on] = 0

    rows = []
    if on.any():
        df = pd.DataFrame({"run": run_id[on], "time": t[on].to_numpy()})
        g = df.groupby("run")["time"].agg(["min", "max", "size"])
        for rid, row in g.iterrows():
            minutes = (row["max"] - row["min"]).total_seconds() / 60 + interval_minutes
            label = "SENSOR_FLOOR" if minutes >= config.min_run_minutes else "SHORT_FLOOR_RUN"
            rows.append({"start": row["min"], "end": row["max"], "records": int(row["size"]),
                         "duration_minutes": minutes, "label": label, "run": rid})
    runs = pd.DataFrame(rows)
    label_of_run = dict(zip(runs["run"], runs["label"])) if len(runs) else {}
    series.loc[on, "floor_label"] = [label_of_run[r] for r in run_id[on]]

    floor.update({
        "n_sensor_floor_runs": int((runs["label"] == "SENSOR_FLOOR").sum()) if len(runs) else 0,
        "n_short_floor_runs": int((runs["label"] == "SHORT_FLOOR_RUN").sum()) if len(runs) else 0,
        "records_sensor_floor": int((series["floor_label"] == "SENSOR_FLOOR").sum()),
        "records_short_floor_run": int((series["floor_label"] == "SHORT_FLOOR_RUN").sum()),
    })
    return series, runs.drop(columns="run") if len(runs) else runs, floor
