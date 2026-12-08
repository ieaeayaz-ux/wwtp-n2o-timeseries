# Dissolved N₂O and emissions at Avedøre WWTP, Tank 1

**Sensor data quality control:** an automated QC module for this data (gaps, sensor floor, offsets, drift) is described in [docs/QC_MODULE.md](docs/QC_MODULE.md).


How does the N₂O that one aeration tank of a full-scale plant emits vary over time, and what annual emission and emission factor follow from two years of sensor data?

![Monthly N₂O-N emission, Avedøre Tank 1](figures/n2o_emission_monthly.png)

## Data

Two years (June 2022 to June 2024) of SCADA data from line 3 of Avedøre WWTP, Copenhagen (BIOFOS, about 370,000 PE), logged every 1 to 2 minutes: dissolved N₂O from a Unisense Environment Clark-type sensor in Tank 1, estimated tank airflow, temperature and process phase.

Hansen, L. D., Rani, A., Ortiz Arroyo, D. and Durdevic, P. (2024). *Time Series Dataset for Modeling and Forecasting of N₂O in Wastewater Treatment*. Mendeley Data, V4, doi:10.17632/xmbxhscgpr.4. Licence: CC BY 4.0. Description: arXiv:2407.05959.

**Provenance.** The N₂O data were originally recorded with Unisense Environment sensors during an N₂O monitoring and control project at Avedøre, reported by the Danish EPA (Andersen et al., 2023). That project had four sensors, in tanks LT11, LT12, LT31 and LT32, and ran LT31 and LT32 at a higher activated sludge concentration than the reference tanks LT11 and LT12; Line 3, Tank 1 in this dataset probably corresponds to LT31. The project reports results for 2020 and 2021. According to Unisense Environment, the Mendeley dataset was extracted independently of that project, probably through the utility, and has no metadata; the project period also included COVID-19 lockdowns, during which no one could be on site for sampling, calibration or maintenance (M. H. Andersen, Unisense Environment, personal communication, December 2026). The analysis window used here (June 2023 to May 2024) lies after the reported project years. Whether Tank 1 still ran at a raised sludge concentration in this window is not documented.

The raw data (234 MB) is not included in this repository. Download it from Mendeley Data and place `aved_raw.csv` in `data/raw/avedore/`.

## Method

1. `scripts/load_n2o.py` loads N₂O and process phase, converts time to UTC (no duplicates at clock changes), keeps values with quality flag 0, and summarises June 2023 to May 2024 by month.
2. `scripts/plot_baseline.py` computes the daily 5th percentile of N₂O to detect sensor offsets.
3. `scripts/emission.py` pairs each valid N₂O value with the nearest airflow (within 2 minutes) and temperature (within 1 hour), and computes the emission rate assuming the air leaves in equilibrium with the liquid:
   emission = airflow × 44.6 mol/Nm³ × (C / H(T)) / 101,325 Pa, with H = 2.4 × 10⁻⁴ mol/(m³·Pa) at 25 °C and a temperature dependence of 2600 K (Sander, 2023).
   The code is checked against a hand calculation (0.1 mg N/L, 15 °C, 2,000 Nm³/h gives 270.8 g N/h). Monthly mean rates are multiplied by the hours in each month and summed.
4. `scripts/baseline_correction.py` corrects the sensor's negative zero offset and recomputes the monthly and annual emission and the seasonal shares (see Data quality).
5. `scripts/process_context.py` plots daily means of N₂O next to temperature, ammonium, nitrate, oxygen, the oxygen setpoint and the sludge concentration (SS) of Tanks 1 and 2, using values with quality flag 0 (see Process context).


## Data quality

The dataset's quality flag (0 = good, 1 = bad) marks sensor faults and values that stay constant over a fixed period. The checks below show what it does not catch. See `figures/n2o_daily_baseline.png`.

- **Sensor outage, July to September 2022.** 98.8% of N₂O values in July and 100% in August and September 2022 are flagged bad, so this period has almost no usable data. Across the full two years, 13% of N₂O values are flagged bad, nearly all of them in these three months.
- **Sensor floor at −0.0237 mg N₂O-N/L.** 77,864 values (17% of all good-flagged values) have exactly this value, mostly between October 2022 and March 2023. A concentration cannot be negative, so these values mark the sensor's lower limit, not a measurement. They are flagged good, which shows that the flag does not detect this problem.
- **Negative zero offset, baseline step and drift.** From June to November 2023, 14–85% of values in each month are negative, and the daily 5th-percentile baseline sits 0.006 to 0.023 mg/L below zero. Unisense Environment explained that their own copy of the data had an offset of about 1% of the sensor's dynamic range, caused by the 4–20 mA analog-to-digital conversion, which they corrected by shifting the baseline (personal communication, December 2026); the Mendeley dataset is not corrected. On 2 December 2023 the baseline steps up to about zero; the cause of the step is not documented. Negative values then occur only as small noise around zero in December and January and almost disappear from February 2024. After the step, the baseline drifts upward to about 0.015 mg/L by June 2024. The offset therefore changes over time. The dataset contains no calibration records.
- **Effect on the result.** I use June 2023 to May 2024, the most recent complete 12-month window, which ends 11 days before the record ends and contains one full summer. `scripts/baseline_correction.py` corrects the offset in two ways: one constant shift of 0.0093 mg/L for the whole period before the 2 December step, as Unisense describes, and a separate shift for each month from June to November 2023 (0.006 to 0.023 mg/L). The annual emission rises by 6.8% and 7.9% respectively. The seasonal pattern does not change: June and July stay at 42–43% of the annual total, March to July at 73–77%; the correction mainly raises August to December, from 4% to 8–9%. November 2023 remains a lower bound, because 23% of its values sit at the sensor floor and their true value is unknown.

| Version | Annual (kg N₂O-N) | June + July | March to July | August to December |
|---|---|---|---|---|
| Uncorrected | 1,964 | 43% | 77% | 4% |
| One shift before the step | 2,097 | 43% | 74% | 8% |
| Monthly shifts | 2,119 | 42% | 73% | 9% |

## Results

Using the equilibrium-stripping method, Tank 1 at Avedøre is estimated to emit **1,964 kg N₂O-N per year** over June 2023 to May 2024. This is an **upper bound**, because the calculation assumes that every air bubble leaves the tank fully in equilibrium with the dissolved N₂O; real bubbles have limited contact time and strip less. The estimate combines the measured dissolved N₂O concentration, the estimated Tank 1 airflow and a temperature-corrected Henry's law constant (Sander, 2023).

Emissions are strongly seasonal. June and July 2023 together account for 43% of the annual total, while August to December contribute about 4%. This follows the concentration results, which show high dissolved N₂O in early summer and from January to April, and low values in between.

The calculation covers 99% of the 2-minute timesteps in the analysis year; February has the lowest coverage (89%). The sensor's negative zero offset from June to November 2023 biases those months low: correcting it raises the annual estimate by 6.8 to 7.9%, to about 2,100 kg N₂O-N. This partly counteracts the upward bias of the equilibrium assumption, but the result remains an upper bound.

The seasonal pattern agrees with the Danish EPA project, which found almost 90% of the annual emission at Avedøre between March and July (Andersen et al., 2023). Here, March to July account for 73–77%; the difference comes mainly from a second high period in January and February 2024 (19% of the total). Spring and early-summer N₂O peaks are seen at many plants; which microbial groups cause them is still being studied.

Relative to influent nitrogen, the result corresponds to an emission factor of about **1.06%**, or 1.13–1.14% after the offset correction. This rests on two assumptions: the plant's 2023 load of 370,000 PE (Sweco, 2024, Section 3.6) is split evenly over its 8 aeration tanks, and each PE carries 11 g N per day (DWA-A 131). Measured influent nitrogen from BIOFOS would replace both.

For comparison, the four factors used in [wwtp-n2o-bavaria](https://github.com/ieaeayaz-ux/wwtp-n2o-bavaria) are 0.32% (DANVA, 2012), 0.555% (implied by the German national inventory), 0.73% (measured at Marselisborg) and 1.6% (IPCC 2019 default). The Avedøre upper bound lies between the Marselisborg measurement and the IPCC default. Because it is an upper bound, it does not show that this tank emits more than the other plants; it shows that, from these data, its emission factor is unlikely to exceed about 1.15%, if the load assumptions hold.

## Process context

![N₂O and process signals, Avedøre line 3](figures/n2o_process_context.png)

To see what happened in the tank around the N₂O peaks, `scripts/process_context.py` puts the N₂O signal next to the other signals in the dataset. Nitrite, the direct precursor of N₂O in the main formation pathway, is not measured. The observations below come from one tank over two winters; they describe what happened at the same time, not what caused it.

- **Winter 2023/24.** The temperature falls quickly in November 2023 and reaches about 9 to 10 °C in early January. The oxygen setpoint rises gradually from early December, without a single step, to about 1.1 mg/L in late February. N₂O rises from mid-January, about a month after the setpoint started to increase, and stays high with it until April. Ammonium shows no clear rise and has gaps in this period. The order resembles the cold-season pattern reported for Amsterdam West (temperature drop, higher oxygen setpoint, N₂O peak 6 to 7 weeks later; IWA webinar, December 2026), but without nitrite data the mechanism cannot be tested here.
- **Summer peak.** The June and July 2023 peak falls in the warmest months (19 to 20 °C), so the two peaks in the analysis year occur at opposite temperatures. This agrees with the Danish EPA project, which found no direct correlation between N₂O and wastewater temperature at Avedøre (Andersen et al., 2023).
- **Sludge concentration.** The two winters differ clearly. In winter 2022/23 both tanks ran at 3.5 to 4.7 g/L SS and the sensor shows no winter peak; in winter 2023/24 both ran at about 2.5 to 3 g/L and N₂O rose from mid-January. The largest peak in the record, about 1.0 mg N/L in April 2023, came while SS fell from about 4.5 to 2.7 g/L between January and April 2023. This is consistent with the Danish EPA project, where a higher sludge concentration reduced N₂O, and with the webinar cases, where a longer sludge age kept a Helsinki train stable in winter and fast changes in biomass concentration were linked to higher emissions. In 2023 and 2024 Tank 1 does not run at a higher SS than Tank 2; most months it is slightly lower.
- **Caution for winter 2022/23.** The N₂O signal sits at the sensor floor (−0.0237 mg N/L) for most of this winter. The floor only hides values close to zero, and a short spike in November 2022 shows that the sensor responded, so a winter peak would most likely have been visible. A sensor fault over these months cannot be fully excluded.

## References

- Andersen, M. H. et al. (2023). Direct effect of activated sludge concentration on N₂O emission and CO₂-eqv accounting at full-scale. In: Miljøstyrelsen (Danish EPA), MUDP report, ISBN 978-87-7038-559-6, p. 144. https://www2.mst.dk/Udgiv/publikationer/2023/09/978-87-7038-559-6.pdf
- Andersen, M. H. (Unisense Environment), personal communication, December 2026: data provenance, 4–20 mA offset and its correction.
- IWA Climate Smart Utilities (2026). Webinar: Nitrous oxide emissions mitigation: from omics to practice, and back. 3 December 2026. https://www.iwa-network.org/learn/nitrous-oxide-emissions-mitigation-from-omics-to-practice-and-back
- BIOFOS / Sweco (2024). Analyse af fremtidig placering af renseanlæg i hovedstadsområdet, Hovedrapport. Section 3.6 (Avedøre load, 2023).
- DWA (2016). Arbeitsblatt DWA-A 131: Bemessung von einstufigen Belebungsanlagen.
- Hansen, L. D., Rani, A., Ortiz Arroyo, D. and Durdevic, P. (2024). Time Series Dataset for Modeling and Forecasting of N₂O in Wastewater Treatment. Mendeley Data, V4, doi:10.17632/xmbxhscgpr.4.
- IPCC (2019). 2019 Refinement to the 2006 IPCC Guidelines, Vol. 5, Ch. 6.
- Sander, R. (2023). Compilation of Henry's law constants (version 5.0.0) for water as solvent. Atmospheric Chemistry and Physics 23, 10901–12440.
