# GreenPulse AI — ML Phase 2: first results (M0–M3)

Branch `feat/ml-phase2` · generated from the committed 50 m datasets · seed 42
Re-run: `cd backend` → `pip install -r requirements-ml.txt` → `python -m ml run`
Outputs: `backend/data/ml/` (CSV + JSON + `figures/`). Tests: `pytest tests/test_ml.py`.

The official rule-based zone score (`backend/app`) is unchanged. Everything
here is an offline, reproducible analysis layer.

> **Historical record.** This log was written as the modules were built (27 Nov – 4 Dec 2026). Values are those of the
> run current at the time of each section. The app now serves the run activated on 4 Dec 2026 (Part A
> `A-20261204T044447Z-7bb94a65f7`, Part B `B-20261204T044451Z-1ed51c75cc`). That run changes no ranking, plan or map,
> but it corrects the B2 split (232 holdout pairs, not 228), the land-cover model selection (random forest, chosen on
> training data only), the forecast spatial holdout and the leave-stations-out climatology baseline. Current values and
> the old-to-new comparison are in [`RUN_ACTIVATION_2026-12-04.md`](RUN_ACTIVATION_2026-12-04.md) and on the Models &
> Validation page. Where a value below was superseded, it is marked.

## M0 — Data audit

| Check | Result | Action |
|---|---|---|
| Cells | 447 total; **44 are edge fragments < 1,000 m²** | Excluded → **403 analysed cells** |
| Sentinel-2 history | 403 × 8 years (2018–2025, Oct–Dec), no missing cell-years | — |
| Landsat history | 12 years (2014–2025); 36 null rows + **96 rows < 50 % valid pixels** | Masked before trends |
| **2024 campus-wide shift** | Campus mean NDVI fell **−0.097** (≈4× the typical yearly change); **93 % of cells** fell; Landsat shows the same drop | Treat as a campus-wide (weather/season) effect, not local loss. Use statistical trends, not 2-year differences |
| Dynamic World columns | `bare_land` constant 0; `grass`, `plantable` 97 % at 0/100; `built_up` 72 % and `tree` 79 % at exactly 0 or 100 | Excluded from ML features; replaced later by our own classifier (M5) |
| Redundant features | NDVI vs NDWI r = −0.96; NDVI vs NDBI r = −0.87 | Only one vegetation-level feature used in clustering |

Figure: `figures/01_campus_ndvi_by_year.png`

## M1 — Statistical trend analysis (Mann-Kendall + Sen's slope)

| Method | Cells flagged as declining |
|---|---|
| Current method: NDVI 2018 → 2025 drop > 0.10 | **101** |
| Mann-Kendall significant decline (p < 0.05) | **30** |
| …of which Landsat also shows a negative slope | **29** |

- Sentinel-2 vs Landsat per-cell slope agreement (2018–2025): **Pearson r = 0.84**, Spearman ρ = 0.85, same sign in **83 %** of cells — an independent cross-sensor check.
- **Field significance:** with no real trends, about 10 declines and 10 increases would appear by chance at p < 0.05. Observed: **30 declines (binomial p ≈ 1.8 × 10⁻⁷)** and 25 increases (p ≈ 4 × 10⁻⁵). The campus *does* contain real trends.
- **Honest caveat:** after Benjamini–Hochberg correction for 403 tests, no *individual* cell remains significant. With 8 annual points per cell this is expected; the monthly series (GEE script 03) will give ~10× more points per cell.
- By zone: North-West has the most negative median slope (−0.010 NDVI/yr) and 9 significant declines; South-East 11; South-West 8; North-East and Central ~1 each.
- Only 24 of the 101 endpoint-flagged cells are confirmed by Mann-Kendall, so the current "NDVI decline" factor in the official score probably overstates loss.

Figures: `02_trend_map.png`, `03_decline_by_method.png`, `04_sensor_agreement.png`

## M2 — Clustering (data-driven zones)

Features (standardised, redundancy-filtered at |r| > 0.75): 8-year mean NDVI,
Sentinel-2 Sen's slope, residual year-to-year variability, Landsat 2014–2025 slope.

| k | silhouette | bootstrap ARI | min cluster share |
|---|---|---|---|
| **2 (selected)** | **0.300** | **0.962** | 0.33 |
| 3 | 0.270 | 0.866 | 0.27 |
| 4 | 0.259 | 0.726 | 0.13 |
| 5 | 0.277 | 0.793 | 0.06 |

Selection rule (fixed before looking): highest silhouette among k with every
cluster ≥ 5 % of cells and bootstrap ARI ≥ 0.75.

| Cluster | Cells | Mean NDVI | S2 slope /yr | Description | Significant declines |
|---|---|---|---|---|---|
| 0 | 272 | 0.40 | +0.002 | Moderate vegetation, stable | 7 |
| 1 | 131 | 0.42 | −0.024 | Moderate vegetation, **declining, volatile** | **23** |

- The clusters separate cells by **trajectory**, not by greenness: both have similar mean NDVI.
- Agreement with the 5 hand-drawn zones is near zero (**ARI = 0.03**): the declining cells form spatial strips (west edge and south) that cut across zone boundaries. This argues for cell-level, data-driven prioritisation.
- Structure is moderate (silhouette 0.30) but very stable (ARI 0.96). GMM agrees partially (ARI 0.30 with K-Means).

Figures: `05_k_selection.png`, `06_cluster_map.png`

## M3 — Anomaly detection (Isolation Forest)

- 403 cells scored; 21 flagged at 5 % contamination; **top-20 shortlist** saved with the features that make each cell unusual (`cell_anomalies.csv`, column `drivers`).
- Shortlist is stable: mean Jaccard overlap **0.93** across 10 random seeds.
- 11 of the 20 shortlisted cells are in North-West. Typical drivers: very steep decline plus high year-to-year volatility (12 of 20 have a steep S2 or Landsat decline; possible construction or clearing), unusually fast greening (3 cells, possible new planting or lawns), or very low or very high long-term NDVI.
- **Next action:** check each shortlisted cell on Google Earth historical imagery and record what changed. These notes become ground-truth evidence for the report.

Figure: `07_anomaly_map.png`

## M4 — Next-season NDVI forecasting

Protocol fixed in advance: one row per cell × target year (2020–2025); features
use only years ≤ t−1 (lags, history mean/std/Sen slope, Landsat history);
model selection on 2024, single final test on 2025; paired bootstrap CI vs
persistence ("same as last year"); 5-fold spatial-block (150 m) holdout.

| Target | Persistence MAE | Best model (chosen on 2024) | 2025 MAE | R² | 95 % CI of MAE difference vs persistence |
|---|---|---|---|---|---|
| Absolute NDVI | 0.0527 | Random Forest | **0.0480** | 0.79 | [−0.0071, −0.0022] → **better** |
| Relative to campus mean | 0.0449 | Ridge | 0.0511 | 0.78 | [+0.0039, +0.0085] → worse |

- **Colab run (29 Nov, with XGBoost + SHAP):** XGBoost absolute MAE 0.0491 (R² 0.79, CI vs persistence [−0.0061, −0.0012], also beats persistence); relative 0.0510 (does not). Every non-XGBoost number reproduced *exactly* on a different machine (Python 3.13, scikit-learn 1.6.1), which confirms the pipeline is reproducible.
- SHAP (mean |value|, absolute model): last-year NDVI 0.087, history mean 0.029, last-year Landsat NDVI 0.007, NDVI two years back 0.003. The forecast leans mainly on persistence, plus a pull toward each cell's long-run average.
- Absolute target: Random Forest gives **9 % skill over persistence**, also on unseen spatial blocks (0.0489 vs 0.0527). Gradient boosting is close behind (0.0486).
- Relative target: no model beats persistence. Reported as a negative result: cell rankings relative to the campus are very persistent year to year.
- Most important features (permutation, 2025 test): last-year NDVI, long-run NDVI mean, last-year Landsat NDVI.
- SHAP plots: run the Colab notebook (SHAP is preinstalled there).

Figures: `08_forecast_mae.png`, `09_forecast_importance.png`

## Earth Engine exports (29 Nov 2026)

Scripts `gee/02` and `gee/03` were run from copies of the original
`greenpulse_ndvi_baseline` script, so they used the original `thaparBoundary`.
All 446 analysable cells match the original grid exactly (same IDs, identical
areas); the only difference is two boundary slivers under 2 m², which are
excluded anyway.

## M6 — Heat-island model (Landsat 8/9 summer land surface temperature)

**City model** (6,000 random points in Patiala, Apr–Jun 2023–2025, 277 spatial
blocks of ~1 km, 5-fold spatial-block cross-validation):

| Model | MAE (°C) | RMSE (°C) | R² |
|---|---|---|---|
| Mean baseline | 1.42 | 1.91 | 0.00 |
| NDVI-only linear | 1.04 | 1.32 | 0.51 |
| Ridge (all features) | 0.87 | 1.13 | 0.64 |
| **Random Forest** | **0.83** | **1.07** | **0.68** |
| Hist. gradient boosting | 0.84 | 1.08 | 0.67 |
| **XGBoost (Colab run, best)** | **0.825** | **1.06** | **0.68** |

SHAP for XGBoost (mean |value|, °C): NDBI 0.84, Dynamic World bare 0.32, MNDWI 0.20, NDVI 0.15, grass 0.15. The built-up signal drives most of the temperature differences.

- NDVI vs LST: **r = −0.73**. Simple association: **−1.34 °C per +0.1 NDVI** (95 % CI −1.44 to −1.22).
- NDVI and NDBI are almost mirror images in Patiala (r = −0.91), so they cannot be fully separated. Holding NDBI, MNDWI and elevation fixed, the NDVI coefficient is −0.35 °C per +0.1 NDVI (CI −0.67 to −0.002). Most important feature in the Random Forest: NDBI (built-up), then bare ground, NDVI, cropland.
- Interpretation for the report: **greener places are much cooler, mainly because they are less built-up.** Converting paved or bare ground to vegetation is what drives cooling.

**Campus panel** (403 cells × 12 summers, cell and year fixed effects):

- When a cell becomes 0.1 NDVI greener, its summer surface temperature falls by **0.37 °C (95 % CI 0.27–0.47)**. This uses within-cell changes over time with campus-wide weather removed by year, which makes it the strongest evidence in the project.
- Cross-sectional NDVI–LST correlation across campus cells: r = −0.45 (p ≈ 6 × 10⁻²²).
- Caveat: Landsat thermal is 100 m native, so 50 m cell values are smoothed.

Figures: `10_city_ndvi_vs_lst.png`, `11_heat_model_cv.png`

## M1b — Monthly NDVI trends (Sentinel-2, Jan 2019 – Dec 2025, 84 months per cell)

| Trend test | Significant decline | Significant increase |
|---|---|---|
| Annual Mann-Kendall (8 points, M1) | 30 | 25 |
| Seasonal Kendall, monthly (84 points) | 154 (146 after FDR) | 87 (81 after FDR) |
| Seasonal Kendall, relative to campus monthly mean | 105 | 191 |
| Seasonal Kendall, 2019–2023 only (before 2024) | 45 | 197 |

- Annual and monthly slopes agree (r = 0.91). 29 of the 30 annual declines and 24 of the 25 annual increases are confirmed by the monthly test.
- **Clusters validated:** 106 of the 131 cells in M2 cluster 1 ("declining, volatile") show a significant monthly decline, against 48 of 272 in cluster 0.
- **2024 was below normal in every month**, not only Oct–Dec (largest gaps in January −0.13, November −0.10, October −0.08, June −0.07). Landsat shows the same drop. This points to a real campus-wide greenness loss in 2024 (weather or campus works), not an Oct–Dec artefact.
- **Before 2024 most of the campus was greening** (197 increases vs 45 declines in 2019–2023). The 2024–2025 dip turns many of those into declines, so quote the monthly counts together with the relative and pre-2024 variants.
- Caveat: seasonal Kendall treats months as independent; serial correlation can overstate significance.

Figure: `12_monthly_2024_anomaly.png`

## M8 — Decision engine and planting optimiser

Code: `backend/ml/decision.py`. All settings are in `backend/ml/decision_config.json`
(AHP judgements, number of trees, canopy, space rules). Outputs: `cell_priority.csv`,
`planting_plan.csv`, `planting_budget_curve.csv`, `decision_summary.json`.

**Criteria (403 cells, each scaled 0–100):** summer surface temperature (M6),
vegetation deficit (1 − NDVI), confirmed decline (152 cells significant in the
monthly test with a negative yearly slope), built-up index (NDBI).

**AHP weights (team draft, waiting for the mentor's judgements):** heat 0.35,
vegetation deficit 0.35, confirmed decline 0.19, built-up 0.11. Consistency ratio
0.004 (acceptable below 0.10). Form for the mentor: `docs/2026-11-29-ahp-judgement-form.md`.

**Robustness**

| Check | Result |
|---|---|
| 2,000 random weight draws (Dirichlet around the AHP weights) | median rank correlation with the base ranking 0.99; top-40 overlap 0.75 on average |
| Cells in the top 40 in ≥ 80 % of draws | 27 (a robust core for planting) |
| TOPSIS (independent method), same weights | rank correlation 0.98; top-40 overlap 0.45 |
| Equal weights | rank correlation 0.97; top-40 overlap 0.67 |

The overall ranking is very stable; the exact top-40 membership depends partly
on method and weights. That is why the plan uses each cell's probability of
being in the top 40, not a single rank.

**Zone ranking** (zone priority = area-weighted mean of its cell priorities)

| Rank | Zone | Zone priority | Top-40 cells |
|---|---|---|---|
| 1 | Central (Z03) | 50.44 | 13 |
| 2 | South-West (Z05) | 45.05 | 3 |
| 3 | North-East (Z02) | 44.20 | 9 |
| 4 | South-East (Z04) | 40.73 | 11 |
| 5 | North-West (Z01) | 39.43 | 4 |

An early rule-based prototype score was replaced by the AHP-weighted ML engine (Dec 2026). That prototype had ranked North-West first, mainly from its 2018-vs-2025 NDVI drop, which M1 showed is mostly noise plus the 2024 campus-wide dip.

- Central is 1st: it is the least green, most built-up and second-hottest zone.
- North-East is the **hottest zone in summer** (42.6 °C mean LST) even though it looks greenest in Oct–Dec. A likely explanation is open lawns and grounds that dry out before the monsoon. This is worth checking on the ground; it is the kind of finding a zone-level NDVI score cannot show.

**Planting optimiser (mixed-integer linear programme, scipy / HiGHS)**

Decision: how many trees in which cells. Maximises priority-weighted cooling
for a given number of trees, subject to per-cell space, at least 10 trees per
site, and no zone getting more than 40 % of the trees.

Expected cooling uses the campus panel estimate (−3.69 °C per NDVI unit, 95 % CI
−4.72 to −2.73), 25 m² canopy per tree and canopy NDVI 0.65.

| 200 trees (default; space from the land-cover classifier) | Result |
|---|---|
| Plan | **200 trees in 9 sites**, 5,000 m² new canopy |
| Expected cooling in planted cells | **−0.35 °C on average** (up to −0.82 °C) |
| Campus-wide average | −0.008 °C: cooling is local |
| vs greedy "highest priority first" | **+5.3 %** priority-weighted benefit, same number of trees |
| vs random sites | +156 % |
| Effect of the 40 % zone-fairness rule | 3.8 % of the benefit |
| Trees by zone | Central 80, North-West 80, North-East 28, South-West 12, South-East 0 |

Space per cell now comes from the land-cover classifier (half of each cell's
grass + bare area; 121 cells can take a site of at least 10 trees), so sites
take 10–47 trees instead of a flat 10.

**Limits to state:** cooling is an association from 12 summers of
panel data, not a controlled experiment; benefits assume trees reach ~25 m²
canopy (about 5+ years).

Figures: `15_priority_map.png`, `16_rank_stability_map.png`, `17_planting_plan_map.png`, `18_tree_budget_curve.png`

## Dashboard: the decision engine everywhere (Part A, Dec 2026)

The M8 engine is now the only priority in the dashboard (`backend/app/engine.py`
reads the saved outputs and never re-trains):

- **Overview**: top zone and highest-priority cells; drivers are the four criteria.
- **Spatial Explorer**: 50 m cell priority is the default layer; the zone layer shows
  the mean cell priority; model layers (robustness, planting plan, summer heat, real
  trend, clusters, anomalies) and the indicator layers sit side by side. Clicking a
  cell shows its full profile.
- **Zone Comparison** on the four criteria, mean priority and top-40 cells.
- **Scenario Lab**: four AHP weight sliders recomputed in the browser over the 403
  cells (ranks, zone means, top-40 overlap, Spearman vs official), labelled
  hypothetical, plus the planting panel (50 / 100 / 200 / 500 / 1,000 trees, map
  and CSV).
- **Models & validation** (`#/models`, replaces the ML Intelligence page; `#/ml`
  still opens it): key findings, model cards including the negative forecast
  result, AHP weights and judgements, robustness, figures.
- Insights, report and exports use the same method; air quality is context only.

API: `GET /api/method`, `/api/priority/zones`, `/api/priority/cells`,
`/api/priority/cells/{cell_id}`, `/api/plan?trees=N`; `/dashboard` serves the engine;
`/api/ml/summary` and `/api/ml/figures/{name}` remain. The Copilot and MCP tools keep
their names and are backed by the engine.

Tests: backend `tests/test_engine.py`, `tests/test_api.py`, `tests/test_ml_api.py`;
frontend `src/lib/analysis.test.js`, `src/lib/ml.test.js`, `src/App.test.jsx`.

## M5 — Land-cover classifier (Patiala, 3 Dec 2026)

758 hand-labelled points (tree 160, grass 157, crop 111, built 106, road 80,
bare 72, water 72) over Patiala and its farm belt; 38 Sentinel-1/2 features
(Oct–Dec composite, whole-year NDVI/NDBI/MNDWI percentiles, summer and monsoon
NDVI, radar statistics, texture, ~30 m neighbourhood context). Test points =
243 points in ~1 km spatial blocks never used for training.

| Model (same 243 test points) | 7 classes | 6 classes (road + built) | Kappa (6) |
|---|---|---|---|
| **Earth Engine gradient boosting** | **0.802** | **0.852** | **0.814** |
| Earth Engine random forest | 0.774 | 0.831 | 0.787 |
| Python XGBoost (Colab run) | 0.794 | 0.848 | — |
| Python gradient boosting (retrained locally; selected in this run on the test points, *superseded: the active run selects random forest by training-only CV*) | 0.786 | 0.835 | 0.794 |
| Python logistic regression (baseline) | 0.819 | 0.860 | 0.824 |
| ESA WorldCover | — | 0.704 | 0.622 |
| Google Dynamic World | — | 0.650 | 0.556 |

- **Our classifiers beat Dynamic World by about 19–20 points and ESA WorldCover by about 13–15 points** on the same human-labelled test points.
- 5-fold spatial-block cross-validation (Python): 0.79–0.80 ± 0.05 for every model, so the differences between our own models are within noise. With the richer features even a linear model does well, which is reported as is.
- Per-class F1 (Python gradient boosting): tree 0.91, water 1.00, crop 0.81, built 0.68, bare 0.69, grass 0.70, road 0.61. Roads vs roofs is the hardest pair at 10 m.
- Feature round 2 (seasonal + radar + neighbourhood) raised built F1 from 0.41 to 0.64 and Earth Engine 7-class accuracy from 0.759 to 0.774 (RF) / 0.802 (GBT).
- Most important features: NDVI seasonal amplitude, monsoon NDVI, NDBI 90th percentile, radar VH.
- Campus (447 cells): tree 34 %, built 35 %, grass 13 %, road 10 %, bare 7 %, water 1 %. Dynamic World called 278 cells exactly 100 % built-up; our classifier puts only 51 cells above 90 % built + road. 160 cells have more than 10 % open (grass + bare) space.
- Limits: one person labelled from imagery; Google basemap dates differ from the 2025 Sentinel-2 data.

## M9 — Air-quality intelligence (Part B, updated 4 Dec 2026 with 2018–2026 CPCB data)

Data: 17,666 station-days of daily PM2.5 at 24 reference monitors in Punjab, Haryana,
Chandigarh and Himachal, 2018 to Nov 2026.
- **CPCB CAAQMS hourly files** (CPCB Data Repository) for Patiala, Ludhiana, Khanna and
  Mandi Gobindgarh, 2018–2026: 12,045 station-days. Quality checks: values ≤ 0 or ≥ 999
  removed, stuck-sensor runs (6+ identical hours) removed, a day kept only with ≥ 18 valid
  hours. Every downloaded file was checked for duplicates (several portal downloads were
  copies of another station or year and were dropped) and against OpenAQ (r 0.91–0.99)
  or the CPCB AQI series (r 0.82–0.94).
- OpenAQ v3 for the other 20 monitors (mostly 2022 and 2025): 5,621 station-days.
- 1,158,225 NASA FIRMS fire detections 2018–2026 (`gee/04_firms_fires_punjab.js`) →
  daily fire counts within 50/100/200 km and upwind of each monitor.
- ERA5 weather incl. boundary-layer height (Open-Meteo archive); CAMS global-model
  PM2.5 (archive starts Aug 2022) as the physics baseline; Diwali and COVID-lockdown
  (25 Mar–31 May 2020) flags. Lahore (US post) excluded.

Nine burning seasons (Oct–Nov 2018–2026, 3,294 station-days) instead of two.

**B1 — What drives daily PM2.5** (gradient boosting on log PM2.5). Main test: **leave
one whole year out** (each year predicted by a model trained on the other eight).

| Model | MAE all days (µg/m³) | R² | MAE Oct–Nov | R² Oct–Nov |
|---|---|---|---|---|
| Station × month average | 19.6 | 0.26 | 26.6 | 0.07 |
| CAMS global model (2022–26 only) | 28.3 | −0.39 | 27.2 | −0.02 |
| Linear (ridge) | 19.2 | 0.22 | 24.1 | 0.14 |
| Gradient boosting, no fire features | 16.8 | 0.37 | 21.7 | 0.29 |
| **Gradient boosting, with fires** | **16.6** | **0.38** | **21.7** | **0.28** |

- The model beats the station-month average in **8 of 9** burning seasons (not in 2024).
- On the same Oct–Nov days where CAMS exists: model 21.6 vs CAMS 27.2 vs average 26.4.
- **Strict forward test, Oct–Nov 2026** (trained only on 2018–2025, 234 days at the four
  CPCB monitors): **model 18.8 (R² 0.48)** vs station-month average 22.9, ridge 22.0,
  CAMS 29.6. The 2025 version of this test failed (MAE about 30) because only two
  seasons were available for training; with eight seasons it now works.
- Stations left out (5 folds): 18.6 vs 19.7 for the monthly average.
- **Fire contribution** (same days predicted with and without fires, leave-one-year-out):
  about **26 % of Oct–Nov PM2.5**, **17 µg/m³** on average (Patiala 21), **28 µg/m³** on
  the smokiest quarter of days. 2026 holdout: 23 %, 15 µg/m³ (Patiala 17).
  SHAP groups for Oct–Nov: weather 36 %, season/calendar 29 %, fires 21 %, location 14 %.
- Honest limit: fire features do **not** improve day-to-day accuracy over weather +
  season (21.7 vs 21.7), because the calendar already marks the burning weeks. The fire
  share is the model's attribution, not a measured quantity; MODIS misses small fires.

**B4 — Fewer crop fires, cleaner air? (Oct–Nov, four CPCB monitors, 2018–2026)**

| | 2018–19 | 2025–26 | Change | Trend (Mann-Kendall) |
|---|---|---|---|---|
| Fire detections within 200 km / day | 1,207 | 505 | **−58 %** | falling, p = 0.048 |
| Fire contribution to PM2.5 (model) | 21.1 | 15.6 | −26 % | falling about 1 µg/m³/yr, p = 0.048 |
| Observed PM2.5 | 68.0 | 69.2 | +2 % | no trend, p = 0.92 |
| PM2.5 from everything else | 46.9 | 53.6 | +14 % | no significant trend |

- **Crop fires near the monitors fell by more than half, but measured October–November
  PM2.5 did not fall.** Year-to-year fire counts are not correlated with the observed
  seasonal mean (Spearman 0.28, p = 0.46).
- The model's smoke share fell with the fires, while PM2.5 from other sources and
  trapping weather rose, so the benefit of fewer fires was offset.
- Limits: nine seasons only (low statistical power); the fire share is model-based.
  The model-free part (fires −58 %, observed PM flat) is the main evidence.

**B2 — Next-day unhealthy-air warning** (PM2.5 > 60 µg/m³, India's 24-hour standard;
16,682 day pairs)

| Method (leave one year out) | AUC | F1 | Hit rate | False-alarm ratio |
|---|---|---|---|---|
| **Gradient boosting** | **0.93** | **0.78** | 0.77 | 0.21 |
| Logistic regression | 0.92 | 0.76 | 0.70 | 0.18 |
| Same as today (persistence) | — | 0.77 | 0.77 | 0.23 |
| Monthly average | 0.75 | 0.50 | 0.38 | 0.27 |
| CAMS next-day value (2022–26) | — | 0.57 | 0.62 | 0.48 |

- Oct–Nov 2026 forward test (228 pairs, 55 % unhealthy; *superseded: the active run splits by target date and has
  232 pairs, 54 % unhealthy, gradient boosting F1 0.88, AUC 0.94, logistic regression F1 0.90, persistence F1 0.89,
  CAMS F1 0.72*): gradient boosting F1 0.88, AUC 0.93, hit rate 0.90; persistence F1 0.89; CAMS F1 0.73 with 36 % false alarms.
- The model matches persistence on yes/no calls, adds a calibrated probability
  (Brier 0.10) and clearly beats the global CAMS forecast.
- Trained with observed next-day weather; live use relies on forecasts.

**B3 — PM2.5 removed by trees** (dry deposition, low / central / high)

- Campus tree canopy (land-cover classifier): 34 ha. Patiala annual mean PM2.5
  (2018–2026): 44 µg/m³.
- Campus trees remove about **0.9 t of PM2.5 a year** (range 0.2–5.9 t).
- The 200-tree plan adds about **14 kg a year** (range 3–87 kg).
- Real but small next to the regional load: greening is a cooling measure with an
  air-quality co-benefit.

Code: `backend/ml/air_data.py`, `backend/ml/air_models.py` (`python -m ml.air_models`);
raw CPCB files combined in `backend/data/raw/air/cpcb/` (see the summary JSON there).
Outputs `backend/data/ml/air_summary.json`, `air_pm25_holdout_2026.csv`,
`air_warning_holdout_2026.csv`, `air_burn_season_by_year.csv`, figures 20–24.
Tests: `tests/test_air_data.py`, `tests/test_air_models.py`. Dashboard integration
follows Part A.

## What this changes in the project story

1. The prototype's endpoint-based decline factor overstated loss (101 vs 30 cells) and was hit by the 2024 campus-wide drop. Done: the engine counts decline only where the monthly trend test is significant and the Sen slope is negative.
2. Vegetation change on campus follows spatial strips, not the 5 administrative zones. Done: priority is scored per 50 m cell.
3. Dynamic World is not usable at 50 m on campus; our own classifier (M5) is needed.

## Module status

All modules are done: M0–M6, M1b and M8. The planting optimiser now uses the
land-cover classifier's grass + bare area per cell.

The Python side is implemented in `backend/ml/gee_models.py` and tested on
synthetic data with known answers. It runs automatically once the CSVs are in
`backend/data/raw/gee/`.

| Module | Earth Engine script | Python analysis |
|---|---|---|
| M5 land-cover classifier | `gee/01_landcover_classifier.js` (needs ~600 labelled points) | RF / gradient boosting / XGBoost vs logistic baseline; accuracy, kappa, per-class F1, spatial-block CV; comparison with Dynamic World and ESA WorldCover; per-cell plantable % |
| M6 heat island | `gee/02_lst_heat_cells.js` | City: LST model with 1 km spatial-block CV, SHAP / permutation importance, cooling per +0.1 NDVI with block-bootstrap CI. Campus: panel model with cell and year fixed effects |
| M1b monthly trends | `gee/03_monthly_ndvi_cells.js` | Seasonal Kendall test + seasonal Sen's slope per cell; 2024 anomaly by month |

## Where to run

- `.py` package (`backend/ml`) is the single source of truth: tested, reproducible, used by the API later.
- Colab notebook `notebooks/2026-11-27-greenpulse-ml-colab.ipynb` clones the repo, installs dependencies (incl. XGBoost + SHAP), pulls Earth Engine exports from Google Drive, runs the same pipeline and shows every table and figure. Use it for demos and for teammates without a local setup.
