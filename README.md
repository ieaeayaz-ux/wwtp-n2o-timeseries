# Dissolved N₂O and emissions at Avedøre WWTP, Tank 1

How does the N₂O that one aeration tank of a full-scale plant emits vary over time, and what annual emission and emission factor follow from two years of sensor data?

![Monthly N₂O-N emission, Avedøre Tank 1](figures/n2o_emission_monthly.png)

## Data

Two years (June 2022 to June 2024) of SCADA data from line 3 of Avedøre WWTP, Copenhagen (BIOFOS, about 370,000 PE), logged every 1 to 2 minutes: dissolved N₂O from a Unisense Environment Clark-type sensor in Tank 1, estimated tank airflow, temperature and process phase.

Hansen, L. D., Rani, A., Ortiz Arroyo, D. and Durdevic, P. (2024). *Time Series Dataset for Modeling and Forecasting of N₂O in Wastewater Treatment*. Mendeley Data, V4, doi:10.17632/xmbxhscgpr.4. Licence: CC BY 4.0. Description: arXiv:2407.05959.

The raw data (234 MB) is not included in this repository. Download it from Mendeley Data and place `aved_raw.csv` in `data/raw/avedore/`.

## Method

1. `scripts/load_n2o.py` loads N₂O and process phase, converts time to UTC (no duplicates at clock changes), keeps values with quality flag 0, and summarises June 2023 to May 2024 by month.
2. `scripts/plot_baseline.py` computes the daily 5th percentile of N₂O to detect sensor offsets.
3. `scripts/emission.py` pairs each valid N₂O value with the nearest airflow (within 2 minutes) and temperature (within 1 hour), and computes the emission rate assuming the air leaves in equilibrium with the liquid:
   emission = airflow × 44.6 mol/Nm³ × (C / H(T)) / 101,325 Pa, with H = 2.4 × 10⁻⁴ mol/(m³·Pa) at 25 °C and a temperature dependence of 2600 K (Sander, 2023).
   The code is checked against a hand calculation (0.1 mg N/L, 15 °C, 2,000 Nm³/h gives 270.8 g N/h). Monthly mean rates are multiplied by the hours in each month and summed.


## Data quality

The dataset's quality flag (0 = good, 1 = bad) marks sensor faults and values that stay constant over a fixed period. The checks below show what it does not catch. See `figures/n2o_daily_baseline.png`.

- **Sensor outage, July to September 2022.** 98.8% of N₂O values in July and 100% in August and September 2022 are flagged bad, so this period has almost no usable data. Across the full two years, 13% of N₂O values are flagged bad, nearly all of them in these three months.
- **Sensor floor at −0.0237 mg N₂O-N/L.** 77,864 values (17% of all good-flagged values) have exactly this value, mostly between October 2022 and March 2023. A concentration cannot be negative, so these values mark the sensor's lower limit, not a measurement. They are flagged good, which shows that the flag does not detect this problem.
- **Negative zero offset, recalibration and drift.** From June to November 2023, 14–85% of values in each month are negative, and the daily 5th-percentile baseline sits 0.006 to 0.023 mg/L below zero. In early December 2023 the baseline steps up to about zero, consistent with a recalibration or sensor replacement. Negative values then occur only as small noise around zero in December and January and almost disappear from February 2024. After the step, the baseline drifts upward to about 0.015 mg/L by June 2024. The offset therefore changes over time. The dataset contains no calibration records.
- **Effect on the annual result.** I use June 2023 to May 2024, the most recent complete 12-month window, which ends 11 days before the record ends and contains one full summer. The annual mean of the monthly means is 0.0825 mg N₂O-N/L. Correcting June to November 2023 by their monthly baseline offsets raises it to about 0.088 mg N₂O-N/L, an increase of about 7%. The 7% correction is a lower bound because values at the sensor floor in November 2023 are censored. Months before and after the December 2023 step should not be compared directly.

- ## Results

Using the equilibrium-stripping method, Tank 1 at Avedøre is estimated to emit **1,964 kg N₂O-N per year** over June 2023 to May 2024. This is an **upper bound**, because the calculation assumes that every air bubble leaves the tank fully in equilibrium with the dissolved N₂O; real bubbles have limited contact time and strip less. The estimate combines the measured dissolved N₂O concentration, the estimated Tank 1 airflow and a temperature-corrected Henry's law constant (Sander, 2023).

Emissions are strongly seasonal. June and July 2023 together account for 43% of the annual total, while August to December contribute about 4%. This follows the concentration results, which show high dissolved N₂O in early summer and from January to April, and low values in between.

The calculation covers 99% of the 2-minute timesteps in the analysis year; February has the lowest coverage (89%). The sensor's negative zero offset from June to November 2023 biases those months low: correcting it would raise the annual estimate by about 7% (estimated from the monthly offsets). This partly counteracts the upward bias of the equilibrium assumption, but the result remains an upper bound.

Relative to influent nitrogen, the result corresponds to an emission factor of about **1.06%**. This rests on two assumptions: the plant's 2023 load of 370,000 PE (Sweco, 2024, Section 3.6) is split evenly over its 8 aeration tanks, and each PE carries 11 g N per day (DWA-A 131). Measured influent nitrogen from BIOFOS would replace both.

For comparison, the four factors used in [wwtp-n2o-bavaria](https://github.com/ieaeayaz-ux/wwtp-n2o-bavaria) are 0.32% (DANVA, 2012), 0.555% (implied by the German national inventory), 0.73% (measured at Marselisborg) and 1.6% (IPCC 2019 default). The Avedøre upper bound lies between the Marselisborg measurement and the IPCC default. Because it is an upper bound, it does not show that this tank emits more than the other plants; it shows that, from these data, its emission factor is unlikely to exceed about 1.1%, if the load assumptions hold.

## References

- BIOFOS / Sweco (2024). Analyse af fremtidig placering af renseanlæg i hovedstadsområdet, Hovedrapport. Section 3.6 (Avedøre load, 2023).
- DWA (2016). Arbeitsblatt DWA-A 131: Bemessung von einstufigen Belebungsanlagen.
- Hansen, L. D., Rani, A., Ortiz Arroyo, D. and Durdevic, P. (2024). Time Series Dataset for Modeling and Forecasting of N₂O in Wastewater Treatment. Mendeley Data, V4, doi:10.17632/xmbxhscgpr.4.
- IPCC (2019). 2019 Refinement to the 2006 IPCC Guidelines, Vol. 5, Ch. 6.
- Sander, R. (2023). Compilation of Henry's law constants (version 5.0.0) for water as solvent. Atmospheric Chemistry and Physics 23, 10901–12440.
