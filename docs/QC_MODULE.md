# Sensor data quality control for dissolved N₂O

An automated quality-control (QC) step for online N₂O sensor data from wastewater treatment plants, tested on two years of SCADA data from Avedøre WWTP, line 3, tank 1 (June 2022 to June 2024, 520,546 records).

A digital twin can only be as good as the sensor data it is fed. In this dataset, the sensor's own quality flag marked 77,864 values as good that were in fact sitting on the sensor's lower limit, and the sensor zero moved several times. This module finds such problems from the data itself, reports them with the evidence, and never changes a measured value.

## Design principles

1. **No value from one installation is hard-coded.** The sampling interval, the logger's resolution, the sensor floor and the noise level are all estimated from the data. Only rules are configured (for example, "a floor run lasts at least 10 minutes").
2. **Nothing is moved or deleted.** Every original timestamp and value stays in the output, with labels explaining what was found.
3. **Report, don't correct.** Where the data cannot separate a sensor problem from a real process change, the module says so. Corrections are applied in a separate step, based on outside evidence such as the sensor manufacturer's explanation.
4. **Every rule is tested.** Each layer has small test cases with injected faults (22 tests in total).

## The three layers

### 1. Timestamps and gaps (`qc_time.py`, tests: `t.py`)

- Reads timestamps with or without UTC offsets and handles both clock changes (repeated hour in October, missing hour in March) explicitly.
- Flags out-of-order records and resolves duplicate timestamps, keeping an audit table of removed copies.
- Infers the sampling interval and checks that it is stable.
- Finds gaps from the steps between records, not from a fixed grid. A record logged one minute early or late is reported as timing jitter, not as a gap. One missing record is a gap.
- Merges bad quality flags and missing time into gap periods (short gap, long gap, outage).
- Absorbs a short island of good records inside a long outage (at most 5% of the shorter neighbouring outage) and reports it.

**Why no regular time grid:** at Avedøre the logger keeps a 2-minute interval, but about 3,600 records arrive one minute off the usual timing, so even and odd minutes alternate. A fixed grid silently discarded a third of the data (321,719 records), and a grid per timing segment still left 22% outside its tolerance. A safety rule now stops the module if more than 1% of records would be discarded.

### 2. Sensor floor (`qc_floor.py`, tests: `t_floor.py`)

- Uses only strict usable records (good flag, value present, not an absorbed island).
- Finds the floor as a histogram bin with at least 10 times the median count of its 20 nearest non-empty bins, at the bottom of the distribution (at most 0.1% of values below it).
- Labels runs at the floor by duration: at least 10 minutes is `SENSOR_FLOOR`, shorter is `SHORT_FLOOR_RUN`. The sensor responds in about a minute, so a real concentration does not stay at one repeated value for 10 minutes.
- Floor records are censored: the true concentration is unknown, at or below the floor. They count as zero in the main (lower-bound) emission estimate, never as the negative floor value.

### 3. Baseline, offset, steps and drift (`qc_baseline.py`, tests: `t_baseline.py`)

- Daily baseline: 5th percentile of non-censored records per local (Danish) day.
- A day with at least 5% of its records on the floor is `BASELINE_CENSORED`: its true 5th percentile cannot be estimated. A day with too few records is `BASELINE_UNKNOWN`.
- Noise: robust spread of day-to-day baseline changes, never smaller than one resolution step.
- Steps: the median baseline in the 14 days before a day is compared with the 14 days after it. A step needs at least 5 noise units and 7 known days on each side; the exact day is the best split between two levels.
- `ABOVE_ZERO` days: when the low end is clearly above zero, the 5th percentile follows real N₂O production, not the sensor zero. These days are kept out of step detection.
- `CANDIDATE_STEP`: a level change across a stretch of at least 5 days without a usable baseline, reported for review.
- `POSSIBLE_DRIFT_OR_PROCESS`: a robust (Theil–Sen) trend of the low end between steps that changes it by more than 5 noise units.
- Negative offset periods: where the 7-day rolling median baseline is clearly below zero.

**Zero-reference test.** A process-based zero reference was tested before deciding to report rather than correct: records with oxygen at its setpoint and low ammonium, where ammonia oxidisers should not produce N₂O (`test_zero_reference.py`). At Avedøre these records did not have near-zero N₂O (median 0.041 mg N/L with NH₄ ≤ 1 mg N/L, against 0.023 for all records), so the dataset contains no reliable process-based zero. Possible reasons: dissolved N₂O remains in the liquid after it is produced, N₂O is often highest at the end of nitrification, and one ammonium probe may not represent the whole tank.

## Results for Avedøre

| What | Result |
|---|---|
| Sampling interval | 2 minutes, stable for 98.6% of steps |
| Usable coverage | 86.0% of the two years |
| Outages | 17, the longest 1 July to 3 October 2022 (94.2 days, bad quality flags, 2 absorbed islands of 6 and 3 minutes) |
| Logger resolution | 0.00116 mg N/L |
| Sensor floor | −0.023727 mg N/L, 77,864 records (17.2% of usable records), found without being given the value |
| Floor periods | October 2022 to May 2023, and November to early December 2023 |
| Offset history | +0.005 before the 2022 outage; about −0.020 after it (candidate step); −0.006 to −0.015 (monthly medians) from May to October 2023; a detected step to −0.020 on 23 October 2023; back near zero on 25 to 27 November 2023, on the floor again from 28 November to 1 December, and near zero (about −0.002) from 2 December |
| After the reset | low end rises by 0.0025 mg N/L per 30 days until June 2024, flagged `POSSIBLE_DRIFT_OR_PROCESS` |

Two findings that were not visible before the module:

- **The negative offset appeared during the 2022 outage.** The sensor came back from the July to October 2022 outage with a low end about 0.025 mg N/L lower than before.
- **The offset did not end in one step.** After the floor-heavy days of mid-November 2023, the baseline was back near zero on 25 to 27 November. From 28 November to 1 December the sensor sat on its floor again (up to 79% of a day's records), and only from 2 December did the baseline stay near zero. The module reports the change as a candidate step across the censored days; 2 December, the date of the earlier manual estimate, is when it became permanent.

## Open questions

1. Was the sensor serviced, repaired or replaced during the July to October 2022 outage?
2. Is a rise of about 0.003 mg N/L per month after a service a typical zero drift for this sensor, or real seasonal N₂O?
3. What happened between 28 November and 1 December 2023, when the sensor returned to its floor for four days before the baseline settled near zero?
4. On floor-censored days the offset was at least as large as the floor, so the upper bound of the true concentration cannot be computed from this data. Does the manufacturer know the offset in those periods?

## Not yet included

- Frozen-value check (a constant reading that is not the floor). At Avedøre the only stuck value was the floor.
- Spike check (changes too fast for the sensor's response time).
- Emission totals with the strict and sensitivity masks from this module.

## How to run

```bash
python scripts/t.py                     # timestamps and gaps: 10 tests
python scripts/t_floor.py               # sensor floor: 5 tests
python scripts/t_baseline.py            # baseline, steps and drift: 7 tests
python scripts/run_qc_avedore.py        # layer 1 on Avedøre
python scripts/run_floor_avedore.py     # layers 1 and 2
python scripts/run_baseline_avedore.py  # layers 1 to 3
python scripts/test_zero_reference.py   # the zero-reference test
```

The Avedøre data is not in this repository; see the main README for its source.
