"""Timestamp and gap checks for SCADA sensor data (first layer of the QC module).

Design (Isil Eda Ayaz):
  1. Parse timestamps without pretending local time is UTC.
  2. Flag out-of-order records, resolve duplicates (kept copy + audit table).
  3. Infer the sampling interval and check that it is stable.
  4. Keep every original timestamp: no regular grid, nothing moved or dropped.
     Gaps come from the steps between records; a step longer than
     1.5 intervals plus the jitter tolerance is missing time. A record logged half an
     interval late (step 180 s, then 60 s at a 2-min interval) is reported, not
     counted as a gap; one missing record (step 240 s) is a gap.
  5. Runs of unusable records (bad quality flag, missing value) and missing time
     are merged into periods and classified as short gap, long gap or outage.
  6. A short island of usable records between two outages (e.g. 6 minutes of good
     flags inside a 94-day outage) is absorbed into the outage if it is at most
     `island_max_share` of the shorter neighbouring outage. Its records are kept
     and reported: `usable` is the strict mask (islands excluded), and
     `usable_including_islands` is the mask for the sensitivity result.

Why no grid: at Avedoere the logger keeps a 2-minute interval, but about 7,000
records over two years arrive one minute off the usual timing, so even and odd
minutes alternate. A fixed grid, or a grid per timing segment, left 22-33% of
the records outside its tolerance.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class TimeGridConfig:
    source_timezone: str = "Europe/Copenhagen"
    expected_interval_minutes: float | None = None
    good_quality_flags: tuple[int, ...] = (0,)
    duplicate_policy: str = "keep_first"          # "keep_first" or "keep_last"
    grid_tolerance_seconds: float = 15.0          # allowed jitter of one timestamp
    interval_resolution_seconds: float = 60.0     # inferred interval is rounded to this
    interval_stability_share: float = 0.95
    gap_threshold_intervals: float = 1.5          # step > 1.5 intervals + tolerance = missing time
    island_max_share: float = 0.05                # absorb a usable island between two outages
                                                  # if it is <= 5% of the shorter outage
    short_gap_minutes: float = 10.0
    outage_minutes: float = 60.0


GAP_COLUMNS = ["start", "end", "duration_minutes", "n_unusable_records",
               "missing_minutes", "gap_type", "primary_cause"]


def _issue_rows(times, issue: str, **extra) -> pd.DataFrame:
    out = pd.DataFrame({"time_utc": pd.Series(times).reset_index(drop=True)})
    out["issue"] = issue
    for key, value in extra.items():
        out[key] = value
    return out


# ---------------------------------------------------------------- 1. parsing
def _parse_times(raw: pd.DataFrame, time_column: str, config: TimeGridConfig):
    """Return UTC times, whether the input was naive, and timestamp issues."""
    text = raw[time_column].astype(str).str.strip()
    has_offset = text.str.contains(r"(?:[+-]\d{2}:?\d{2}|Z)$", regex=True)
    issues = []

    if has_offset.all():
        # Each timestamp carries its own UTC offset (+01:00 winter, +02:00 summer).
        times = pd.to_datetime(text, errors="coerce", utc=True)
        time_was_naive = False
        bad = times.isna()
        if bad.any():
            issues.append(_issue_rows(raw.loc[bad, time_column], "INVALID_TIMESTAMP"))
    elif has_offset.any():
        raise ValueError("Some timestamps have a UTC offset and some do not.")
    else:
        parsed = pd.to_datetime(text, errors="coerce")
        time_was_naive = True
        if parsed.notna().any() and parsed.dt.tz is not None:
            times = parsed.dt.tz_convert("UTC")
        else:
            local = parsed.dt.tz_localize(config.source_timezone,
                                          ambiguous="NaT", nonexistent="NaT")
            # Ambiguous autumn times: resolve with the record order where possible.
            try:
                inferred = parsed.dt.tz_localize(config.source_timezone,
                                                 ambiguous="infer", nonexistent="NaT")
                ambiguous = local.isna() & inferred.notna()
                if ambiguous.any():
                    issues.append(pd.DataFrame([{
                        "issue": "DST_AMBIGUOUS_RESOLVED_BY_ORDER",
                        "n_records": int(ambiguous.sum()),
                        "first_local_time": parsed[ambiguous].min(),
                        "last_local_time": parsed[ambiguous].max(),
                    }]))
                local = inferred
            except Exception:
                unresolved = local.isna() & parsed.notna()
                issues.append(_issue_rows(raw.loc[unresolved, time_column],
                                          "DST_AMBIGUOUS_UNRESOLVED"))
            nonexistent = local.isna() & parsed.notna()
            if nonexistent.any():
                issues.append(_issue_rows(raw.loc[nonexistent, time_column],
                                          "DST_NONEXISTENT"))
            invalid = parsed.isna()
            if invalid.any():
                issues.append(_issue_rows(raw.loc[invalid, time_column],
                                          "INVALID_TIMESTAMP"))
            times = local.dt.tz_convert("UTC")

    issues = pd.concat(issues, ignore_index=True) if issues else pd.DataFrame()
    return times, time_was_naive, issues


# ------------------------------------------------------- 2. order, duplicates
def _out_of_order(df: pd.DataFrame, order_column: str) -> pd.DataFrame:
    arrival = df.sort_values(order_column, kind="stable")
    late = arrival["time_utc"].diff() < pd.Timedelta(0)
    if not late.any():
        return pd.DataFrame()
    return _issue_rows(arrival.loc[late, "time_utc"], "NON_MONOTONIC_TIMESTAMP")


def _resolve_duplicates(df: pd.DataFrame, value_column: str, config: TimeGridConfig):
    """One row per UTC timestamp. Removed copies go to the audit table only."""
    df = df.copy()
    df["qc_status"] = "valid"
    df["qc_reason"] = ""
    dup_mask = df.duplicated(subset=["time_utc"], keep=False)
    audit = df.loc[dup_mask].copy()

    keep = "last" if config.duplicate_policy == "keep_last" else "first"
    working = df.drop_duplicates(subset=["time_utc"], keep=keep).copy()

    if not audit.empty:
        for timestamp, group in audit.groupby("time_utc"):
            values = group[value_column].dropna().to_numpy(dtype=float)
            identical = len(values) <= 1 or np.all(np.abs(values - values[0]) <= 1e-9)
            mask = working["time_utc"] == timestamp
            if identical:
                working.loc[mask, "qc_reason"] = "DUPLICATE_IDENTICAL_KEPT"
            else:
                working.loc[mask, "qc_status"] = "suspect"
                working.loc[mask, "qc_reason"] = "DUPLICATE_CONFLICT_REPRESENTATIVE"
        audit["duplicate_role"] = np.where(audit.index.isin(working.index),
                                           "kept", "removed_copy")
    return working, audit


# ------------------------------------------------------------- 3. interval
def _infer_interval(times: pd.Series, config: TimeGridConfig):
    diffs = times.sort_values().diff().dt.total_seconds().dropna()
    diffs = diffs[diffs > 0]
    if diffs.empty:
        raise ValueError("Not enough timestamps to infer a sampling interval.")

    median = diffs.median()
    res = config.interval_resolution_seconds
    inferred = max(res, round(median / res) * res)

    # Stability: among ordinary steps (not gaps), most must be within
    # twice the grid tolerance of the interval. Jitter of +-tol on two
    # neighbouring records can move a difference by up to 2*tol.
    ordinary = diffs[diffs <= 1.5 * inferred]
    stable = ((ordinary - inferred).abs() <= 2 * config.grid_tolerance_seconds).mean()
    if stable < config.interval_stability_share:
        raise ValueError(
            f"Sampling interval is not stable: only {stable:.1%} of ordinary steps "
            f"are within {2 * config.grid_tolerance_seconds:.0f} s of {inferred:.0f} s."
        )
    return inferred / 60.0, stable


# ------------------------------------------------------------ 4. timing
def _threshold(interval_s: float, config: TimeGridConfig) -> float:
    """Longest step that still counts as no data missing."""
    return config.gap_threshold_intervals * interval_s + config.grid_tolerance_seconds


def _timing_report(times: pd.Series, interval_s: float, config: TimeGridConfig):
    """Count the steps between records in multiples of the interval."""
    step = times.diff().dt.total_seconds()
    tol = config.grid_tolerance_seconds
    on_time = (step - interval_s).abs() <= 2 * tol
    report = pd.DataFrame({
        "step_seconds": step.round(),
    }).dropna().value_counts().rename("n_steps").reset_index()
    report = report.sort_values("step_seconds").reset_index(drop=True)
    summary = {
        "n_records": int(len(times)),
        "n_steps_on_interval": int(on_time.sum()),
        # A record one interval/2 early or late shows up as a short and a long step.
        "n_short_steps": int((step < interval_s - 2 * tol).sum()),
        "n_long_steps_within_threshold": int(((step > interval_s + 2 * tol) &
                                              (step <= _threshold(interval_s, config))).sum()),
        "n_missing_time_steps": int((step > _threshold(interval_s, config)).sum()),
    }
    return report, summary


def _gap_type(minutes: float, config: TimeGridConfig) -> str:
    if minutes >= config.outage_minutes:
        return "OUTAGE"
    if minutes > config.short_gap_minutes:
        return "LONG_GAP"
    return "SHORT_GAP"


# ------------------------------------------------------------- 5. gaps
def _find_gaps(series: pd.DataFrame, interval_s: float, config: TimeGridConfig):
    """Merge unusable records and missing time into contiguous periods."""
    t = series["time_utc"]
    step_next = (t.shift(-1) - t).dt.total_seconds()
    interval = pd.Timedelta(seconds=interval_s)
    threshold = _threshold(interval_s, config)

    pieces = []
    # (a) each unusable record covers one interval
    bad = ~series["usable"]
    if bad.any():
        pieces.append(pd.DataFrame({
            "start": t[bad], "end": t[bad] + interval,
            "cause": series.loc[bad, "nonusable_reason"],
            "n_unusable_records": 1, "missing_seconds": 0.0,
        }))
    # (b) missing time between two records
    missing = step_next > threshold
    if missing.any():
        pieces.append(pd.DataFrame({
            "start": t[missing] + interval, "end": t.shift(-1)[missing],
            "cause": "MISSING_TIMESTAMP", "n_unusable_records": 0,
            "missing_seconds": step_next[missing] - interval_s,
        }))
    if not pieces:
        return pd.DataFrame(columns=GAP_COLUMNS)

    p = pd.concat(pieces, ignore_index=True).sort_values("start").reset_index(drop=True)
    p["seconds"] = (p["end"] - p["start"]).dt.total_seconds()
    # A new period starts where a piece begins after everything before it has ended
    # (allowing one interval plus jitter between them).
    running_end = p["end"].cummax().shift()
    new = p["start"] > running_end + interval + pd.Timedelta(seconds=2 * config.grid_tolerance_seconds)
    p["period"] = new.cumsum()

    def main_cause(group):
        return group.groupby("cause")["seconds"].sum().idxmax()

    gaps = p.groupby("period").agg(
        start=("start", "min"), end=("end", "max"),
        n_unusable_records=("n_unusable_records", "sum"),
        missing_seconds=("missing_seconds", "sum"),
    )
    gaps["primary_cause"] = p.groupby("period").apply(main_cause, include_groups=False)
    gaps["duration_minutes"] = (gaps["end"] - gaps["start"]).dt.total_seconds() / 60
    gaps["missing_minutes"] = gaps.pop("missing_seconds") / 60
    gaps["gap_type"] = [_gap_type(m, config) for m in gaps["duration_minutes"]]
    return gaps[GAP_COLUMNS].reset_index(drop=True)



# ------------------------------------------------------------- 6. islands
def _absorb_islands(gaps: pd.DataFrame, series: pd.DataFrame, config: TimeGridConfig):
    """Merge outages separated by a short usable island; report each island."""
    if len(gaps) < 2:
        return gaps, pd.DataFrame(), np.zeros(len(series), dtype=bool)

    t = series["time_utc"]
    absorbed_mask = np.zeros(len(series), dtype=bool)
    islands, merged = [], [gaps.iloc[0].to_dict()]
    merged[0]["parts"] = [merged[0]["duration_minutes"]]

    for _, nxt in gaps.iloc[1:].iterrows():
        cur = merged[-1]
        island_min = (nxt["start"] - cur["end"]).total_seconds() / 60
        shorter = min(cur["parts"][-1], nxt["duration_minutes"])
        both_outages = cur["gap_type"] == "OUTAGE" and nxt["gap_type"] == "OUTAGE"
        if both_outages and island_min <= config.island_max_share * shorter:
            in_island = ((t >= cur["end"]) & (t < nxt["start"])).to_numpy()
            absorbed_mask |= in_island
            islands.append({
                "start": cur["end"], "end": nxt["start"],
                "duration_minutes": island_min,
                "preceding_outage_minutes": cur["parts"][-1],
                "following_outage_minutes": nxt["duration_minutes"],
                "absorbed_record_count": int(in_island.sum()),
                "absorption_rule": (f"island {island_min:.0f} min <= {config.island_max_share:.0%} "
                                    f"of shorter outage ({shorter:.0f} min)"),
            })
            cur["end"] = nxt["end"]
            cur["n_unusable_records"] += nxt["n_unusable_records"]
            cur["missing_minutes"] += nxt["missing_minutes"]
            cur["parts"].append(nxt["duration_minutes"])
            cur["n_islands"] = cur.get("n_islands", 0) + 1
            cur["island_minutes"] = cur.get("island_minutes", 0.0) + island_min
        else:
            row = nxt.to_dict()
            row["parts"] = [row["duration_minutes"]]
            merged.append(row)

    out = pd.DataFrame(merged)
    out["duration_minutes"] = (out["end"] - out["start"]).dt.total_seconds() / 60
    for col in ("n_islands", "island_minutes"):
        out[col] = out[col].fillna(0) if col in out else 0
    out["n_islands"] = out["n_islands"].astype(int)
    out = out.drop(columns="parts")
    return out, pd.DataFrame(islands), absorbed_mask


# ------------------------------------------------------------- main entry
def check_timestamps_and_gaps(
    raw: pd.DataFrame,
    time_column: str = "time_utc",
    value_column: str = "n2o_mg_n_l",
    quality_column: str = "quality_flag",
    ingestion_column: str | None = None,
    config: TimeGridConfig | None = None,
) -> dict:
    """Validate timestamps, report timing behaviour, find gaps.

    Returns a dict with: series (one row per original record), gaps, islands,
    timing_steps, timing_summary, coverage, duplicate_audit, issues,
    interval_minutes, interval_stability, time_was_naive.
    """
    config = config or TimeGridConfig()
    missing = {time_column, value_column, quality_column}.difference(raw.columns)
    if missing:
        raise KeyError(f"Missing required columns: {sorted(missing)}")

    raw = raw.copy()
    raw["_row_order"] = np.arange(len(raw))
    times, time_was_naive, issues = _parse_times(raw, time_column, config)
    raw["time_utc"] = times
    raw = raw.loc[raw["time_utc"].notna()].copy()
    if raw.empty:
        raise ValueError("No valid timestamps.")
    issue_list = [issues]

    order_column = ingestion_column if ingestion_column in raw.columns else "_row_order"
    issue_list.append(_out_of_order(raw, order_column))

    working, duplicate_audit = _resolve_duplicates(raw, value_column, config)
    if not duplicate_audit.empty:
        n_conflict = (working["qc_reason"] == "DUPLICATE_CONFLICT_REPRESENTATIVE").sum()
        issue_list.append(pd.DataFrame([{
            "issue": "DUPLICATES_RESOLVED",
            "n_removed_copies": int((duplicate_audit["duplicate_role"] == "removed_copy").sum()),
            "n_conflicting_timestamps": int(n_conflict),
        }]))
    series = working.sort_values("time_utc").reset_index(drop=True)

    inferred_min, stability = _infer_interval(series["time_utc"], config)
    interval_min = config.expected_interval_minutes or inferred_min
    if (config.expected_interval_minutes is not None and
            abs(inferred_min - config.expected_interval_minutes) > 1e-9):
        issue_list.append(pd.DataFrame([{
            "issue": "CONFIGURED_INTERVAL_DISAGREES_WITH_DATA",
            "inferred_interval_minutes": inferred_min,
            "configured_interval_minutes": config.expected_interval_minutes,
        }]))
    interval_s = interval_min * 60

    series["step_seconds"] = series["time_utc"].diff().dt.total_seconds()
    good_flag = series[quality_column].isin(config.good_quality_flags)
    value_present = series[value_column].notna()
    series["usable"] = good_flag & value_present
    series["nonusable_reason"] = np.select(
        [~good_flag, good_flag & ~value_present],
        ["BAD_QUALITY_FLAG", "MISSING_VALUE"], default="")
    series["qc_status"] = series["qc_status"].where(series["usable"], "rejected")

    timing_steps, timing_summary = _timing_report(series["time_utc"], interval_s, config)
    gaps = _find_gaps(series, interval_s, config)
    usable_before = int(series["usable"].sum())
    gaps, islands, absorbed = _absorb_islands(gaps, series, config)
    series["usable_including_islands"] = series["usable"]
    series["absorbed_island"] = absorbed
    series.loc[absorbed, "usable"] = False
    series.loc[absorbed, "nonusable_reason"] = "ABSORBED_ISLAND"
    series.loc[absorbed, "qc_status"] = "suspect"

    span_min = (series["time_utc"].iloc[-1] - series["time_utc"].iloc[0]).total_seconds() / 60 + interval_min
    expected_records = span_min / interval_min
    coverage = {
        "span_days": round(span_min / 1440, 1),
        "expected_records": int(round(expected_records)),
        "records": int(len(series)),
        "usable_records_including_islands": usable_before,
        "usable_records": int(series["usable"].sum()),
        "usable_share_including_islands": float(usable_before / expected_records),
        "usable_share_of_expected": float(series["usable"].sum() / expected_records),
    }

    issue_list = [x for x in issue_list if x is not None and not x.empty]
    return {
        "series": series.drop(columns="_row_order"),
        "gaps": gaps,
        "islands": islands,
        "timing_steps": timing_steps,
        "timing_summary": timing_summary,
        "coverage": coverage,
        "duplicate_audit": duplicate_audit,
        "issues": pd.concat(issue_list, ignore_index=True) if issue_list else pd.DataFrame(),
        "interval_minutes": interval_min,
        "interval_stability": stability,
        "time_was_naive": time_was_naive,
    }
