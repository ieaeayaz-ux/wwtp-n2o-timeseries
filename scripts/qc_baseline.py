"""Baseline, negative offset and step check (third layer of the QC module).

Design (Isil Eda Ayaz):
  1. Daily low-end baseline = 5th percentile of records that are strict usable
     AND not floor-censored. Floor records stay in the data and in emission
     accounting, but never set the baseline: on a floor-heavy day the 5th
     percentile would otherwise be the sensor limit, not the zero offset.
  2. A day with too few non-censored records is BASELINE_UNKNOWN. A day where
     at least 5% of usable records sit on the floor is BASELINE_CENSORED: its true
     5th percentile is at or below the floor, so it cannot be estimated, and the
     5th percentile of the remaining records would be biased upwards.
  3. Noise scale from the data: robust spread (MAD x 1.4826) of day-to-day
     baseline changes, but never smaller than one resolution step of the logger
     (quantised baselines often do not change at all from day to day).
     No fixed threshold such as -0.003 mg/L.
  4. Step: compare the median baseline in the `window_days` before a day with
     the median in the `window_days` from that day on. A step is a local
     maximum of |after - before| that exceeds `k_noise` noise units, with at
     least `min_known_days` known days on each side. The exact day is then the
     split with the smallest total absolute deviation from the two medians
     within one window either side. Several steps can be found; two steps must
     be at least one window apart.
  5. Negative offset: periods where the 7-day rolling median of the baseline is
     below zero by more than max(2 resolution steps, 3 noise units); pieces less
     than a week apart are merged.
  6. Report, do not correct (decision after the zero-reference test at Avedoere:
     records with O2 at setpoint and low NH4 did not have near-zero N2O, so no
     process-based zero reference exists in this dataset). Therefore:
     - days whose low end is clearly above zero are ABOVE_ZERO: the 5th
       percentile then follows real N2O production (or an upward offset) and is
       not used for step detection;
     - a level change across a stretch of censored or unknown days is reported
       as a CANDIDATE_STEP for review, not as a detected step;
     - a steady trend of the low end between steps is reported as
       POSSIBLE_DRIFT_OR_PROCESS, with its slope;
     - the module never changes the N2O values. Corrections come from outside
       evidence (e.g. the sensor manufacturer), applied in a separate step.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from qc_floor import _resolution


@dataclass
class BaselineConfig:
    day_timezone: str = "Europe/Copenhagen"   # nightly minimum must not be split at UTC midnight
    percentile: float = 5.0
    min_share_noncensored: float = 0.25       # of the records a full day should have
    window_days: int = 14
    min_known_days: int = 7
    k_noise: float = 5.0
    bridge_min_gap_days: int = 5          # stretch of non-KNOWN days to bridge
    bridge_search_days: int = 30
    min_trend_days: int = 30


def daily_baseline(series: pd.DataFrame, value_column: str, interval_minutes: float,
                   config: BaselineConfig | None = None) -> pd.DataFrame:
    config = config or BaselineConfig()
    s = series.copy()
    s["day"] = s["time_utc"].dt.tz_convert(config.day_timezone).dt.date
    s["noncensored"] = s["usable"] & (s.get("floor_label", "") == "")
    per_day = 24 * 60 / interval_minutes

    g = s.groupby("day")
    daily = pd.DataFrame({
        "n_records": g.size(),
        "n_usable": g["usable"].sum(),
        "n_noncensored": g["noncensored"].sum(),
        "n_floor": g["usable"].sum() - g["noncensored"].sum(),
    })
    base = s[s["noncensored"]].groupby("day")[value_column].quantile(config.percentile / 100)
    daily["baseline"] = base
    enough = daily["n_noncensored"] >= config.min_share_noncensored * per_day
    censored = daily["n_floor"] >= (config.percentile / 100) * daily["n_usable"]
    daily.loc[~enough | censored, "baseline"] = np.nan
    daily["status"] = np.select([~enough, censored], ["BASELINE_UNKNOWN", "BASELINE_CENSORED"], "KNOWN")
    daily.index = pd.to_datetime(daily.index)
    # one row per calendar day, including days with no records at all
    full = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    daily = daily.reindex(full)
    daily["status"] = daily["status"].fillna("NO_DATA")
    daily.index.name = "day"
    return daily


def noise_scale(baseline: pd.Series, resolution: float | None = None) -> float:
    d = baseline.dropna().diff().dropna()
    if len(d) < 5:
        return np.nan
    mad = float(1.4826 * np.median(np.abs(d - np.median(d))))
    return max(mad, resolution or 0.0, 1e-9)


def _best_split(b: pd.Series, lo: int, hi: int) -> int:
    """Index in [lo, hi) that best splits b[lo:hi] into two constant levels (L1 cost)."""
    seg = b.iloc[lo:hi]
    vals = seg.to_numpy()
    known = ~np.isnan(vals)
    best, best_cost = None, np.inf
    for j in range(1, len(vals)):
        left, right = vals[:j][known[:j]], vals[j:][known[j:]]
        if len(left) < 3 or len(right) < 3:
            continue
        cost = np.abs(left - np.median(left)).sum() + np.abs(right - np.median(right)).sum()
        if cost < best_cost:
            best, best_cost = j, cost
    return lo + best if best is not None else None


def detect_steps(daily: pd.DataFrame, config: BaselineConfig | None = None,
                 resolution: float | None = None):
    config = config or BaselineConfig()
    b = daily["baseline"]
    noise = noise_scale(b, resolution)
    w = config.window_days
    rows = []
    for i in range(len(b)):
        before = b.iloc[max(0, i - w):i].dropna()
        after = b.iloc[i:i + w].dropna()
        if len(before) < config.min_known_days or len(after) < config.min_known_days:
            rows.append(np.nan)
            continue
        rows.append(after.median() - before.median())
    shift = pd.Series(rows, index=b.index)
    score = shift.abs() / noise

    steps = []
    candidates = score[score >= config.k_noise].sort_values(ascending=False)
    taken = []
    for day, sc in candidates.items():
        if any(abs((day - t).days) < w for t in taken):
            continue
        c = b.index.get_loc(day)
        i = _best_split(b, max(0, c - w), min(len(b), c + w))
        if i is None:
            i = c
        day = b.index[i]
        if any(abs((day - t).days) < w for t in taken):
            continue
        taken.append(day)
        steps.append({
            "step_day": day.date(),
            "baseline_before": float(b.iloc[max(0, i - w):i].median()),
            "baseline_after": float(b.iloc[i:i + w].median()),
            "shift": float(b.iloc[i:i + w].median() - b.iloc[max(0, i - w):i].median()),
            "shift_in_noise_units": round(float(abs(b.iloc[i:i + w].median()
                                                    - b.iloc[max(0, i - w):i].median()) / noise), 1),
            "known_days_before": int(b.iloc[max(0, i - w):i].notna().sum()),
            "known_days_after": int(b.iloc[i:i + w].notna().sum()),
        })
    steps = pd.DataFrame(steps)
    if len(steps):
        steps = steps.sort_values("step_day").reset_index(drop=True)
    return steps, noise, shift


def negative_offset_periods(daily: pd.DataFrame, noise: float, resolution: float | None,
                            max_break_days: int = 7):
    """Periods where the 7-day rolling median baseline is clearly below zero.

    Pieces separated by at most `max_break_days` days are merged: a baseline that
    hovers around the limit should not split one offset into many short periods.
    """
    limit = -max(2 * (resolution or 0.0), 3 * noise)
    smooth = daily["baseline"].rolling(7, center=True, min_periods=3).median()
    neg = (smooth < limit).to_numpy()
    days = daily.index[neg]
    if len(days) == 0:
        return pd.DataFrame(), limit
    new = np.r_[True, np.diff(days.to_numpy()).astype("timedelta64[D]").astype(int) > max_break_days + 1]
    group = np.cumsum(new)
    rows = []
    for g in np.unique(group):
        d = days[group == g]
        part = daily.loc[d.min():d.max()]
        kn = part["baseline"].dropna()
        if len(kn) < 3:          # a period needs at least 3 days with a known baseline
            continue
        sm = smooth.loc[d.min():d.max()].dropna()
        rows.append({"start": d.min().date(), "end": d.max().date(), "days": len(part),
                     "known_days": len(kn), "median_smoothed_baseline": float(sm.median()),
                     "min_baseline": float(kn.min()) if len(kn) else np.nan})
    return pd.DataFrame(rows), limit

def candidate_steps(daily: pd.DataFrame, steps: pd.DataFrame, noise: float,
                    config: BaselineConfig) -> pd.DataFrame:
    """Level changes across stretches without a usable baseline (for review)."""
    known = daily["status"] == "KNOWN"
    run = (known != known.shift()).cumsum()
    detected = [pd.Timestamp(d) for d in steps["step_day"]] if len(steps) else []
    rows = []
    for _, part in daily[~known].groupby(run[~known]):
        if len(part) < config.bridge_min_gap_days:
            continue
        start, end = part.index.min(), part.index.max()
        before = daily.loc[start - pd.Timedelta(days=config.bridge_search_days):start, "baseline"]
        after = daily.loc[end:end + pd.Timedelta(days=config.bridge_search_days), "baseline"]
        before, after = before[known].dropna().tail(7), after[known].dropna().head(7)
        if len(before) < 3 or len(after) < 3:
            continue
        diff = after.median() - before.median()
        if abs(diff) < config.k_noise * noise:
            continue
        if any(start - pd.Timedelta(days=config.window_days) <= d <= end + pd.Timedelta(days=config.window_days)
               for d in detected):
            continue
        rows.append({"gap_start": start.date(), "gap_end": end.date(), "gap_days": len(part),
                     "gap_status": ", ".join(f"{k} {v}" for k, v in part["status"].value_counts().items()),
                     "level_before": float(before.median()), "level_after": float(after.median()),
                     "shift": float(diff), "shift_in_noise_units": round(abs(diff) / noise, 1),
                     "label": "CANDIDATE_STEP (review: insufficient baseline coverage)"})
    return pd.DataFrame(rows)


def _theil_sen(x: np.ndarray, y: np.ndarray) -> float:
    i, j = np.triu_indices(len(x), k=1)
    dx = x[j] - x[i]
    ok = dx != 0
    return float(np.median((y[j] - y[i])[ok] / dx[ok]))


def trends(daily: pd.DataFrame, breaks: list, noise: float, config: BaselineConfig) -> pd.DataFrame:
    """Robust trend of the low end between steps (KNOWN and ABOVE_ZERO days)."""
    b = daily["baseline_low_end"]
    edges = [daily.index.min()] + sorted(pd.Timestamp(d) for d in breaks) + [daily.index.max() + pd.Timedelta(days=1)]
    rows = []
    for a, z in zip(edges[:-1], edges[1:]):
        seg = b[(b.index >= a) & (b.index < z)].dropna()
        if len(seg) < config.min_trend_days:
            continue
        x = (seg.index - seg.index[0]).days.to_numpy(dtype=float)
        slope = _theil_sen(x, seg.to_numpy())
        change = slope * x[-1]
        flagged = abs(change) >= config.k_noise * noise
        rows.append({"start": seg.index[0].date(), "end": seg.index[-1].date(), "days_used": len(seg),
                     "slope_per_30_days": slope * 30, "change_over_segment": change,
                     "label": "POSSIBLE_DRIFT_OR_PROCESS" if flagged else "STABLE"})
    return pd.DataFrame(rows)


def check_baseline(series: pd.DataFrame, value_column: str, interval_minutes: float,
                   resolution: float | None = None, config: BaselineConfig | None = None) -> dict:
    config = config or BaselineConfig()
    if not resolution:
        resolution = _resolution(series.loc[series["usable"], value_column].dropna().to_numpy(dtype=float))
    daily = daily_baseline(series, value_column, interval_minutes, config)
    daily["baseline_low_end"] = daily["baseline"]          # diagnostic, N2O-only low end

    # Days whose low end is clearly above zero follow production, not the sensor zero.
    pre_noise = noise_scale(daily["baseline"], resolution)
    upper = max(2 * resolution, 3 * pre_noise)
    above = daily["baseline"] > upper
    daily.loc[above, "status"] = "ABOVE_ZERO"
    daily.loc[above, "baseline"] = np.nan

    steps, noise, shift = detect_steps(daily, config, resolution)
    candidates = candidate_steps(daily, steps, noise, config)
    negative, limit = negative_offset_periods(daily, noise, resolution)
    breaks = list(steps["step_day"]) if len(steps) else []
    breaks += list(candidates["gap_end"]) if len(candidates) else []
    trend = trends(daily, breaks, noise, config)
    daily["shift_score"] = shift.abs() / noise
    return {"daily": daily, "steps": steps, "candidate_steps": candidates, "trends": trend,
            "noise": noise, "negative_offset_periods": negative, "negative_limit": limit,
            "above_zero_limit": upper,
            "status_counts": daily["status"].value_counts().to_dict()}
