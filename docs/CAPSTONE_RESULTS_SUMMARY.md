# GreenPulse AI: final results summary for the capstone report

Final values from the accepted active runs: Part A `A-20261204T044447Z-7bb94a65f7` (run 2026-12-04 04:44:47 UTC) and Part B `B-20261204T044451Z-1ed51c75cc`, built from that Part A run. Seed 42; Python 3.13.12, pandas 2.2.3, NumPy 2.4.6, scikit-learn 1.6.1, SciPy 1.16.3, XGBoost 3.4.1, SHAP 0.54.1 (`backend/requirements-lock.txt`). Every number below is read from `backend/data/ml/`, which the application serves and re-checks on every request (32 integrity checks, all passing). The run's provenance and the changes from the superseded run of 3 Dec 2026 are in [`RUN_ACTIVATION_2026-12-04.md`](RUN_ACTIVATION_2026-12-04.md).

## 1. Study area and datasets

| Dataset | Coverage | Size |
|---|---|---|
| Study area | Thapar Institute of Engineering & Technology (TIET), Patiala, Punjab; 99.3 ha | 5 analysis zones; 447 cells of 50 m × 50 m, of which **403 are scored** (44 fragments under 1,000 m² excluded) |
| Sentinel-2 NDVI, Oct–Dec composites | 2018–2025 (8 seasons, 15–33 images a season) | 3,576 cell-years, no missing values |
| Sentinel-2 monthly NDVI | 2019–2025 | median 84 months per cell |
| Landsat NDVI (context, never blended with Sentinel-2) | 2014–2025 (12 years) | 5,364 cell-years |
| Landsat summer land surface temperature (April–June) | 2014–2025 | 403 cells × 12 summers |
| City heat sample (Landsat LST, Patiala) | 2023–2025 | 6,000 points in 277 spatial blocks |
| Land-cover labels (hand-labelled from imagery) | 2025 | 758 points, 7 classes; 515 train / 243 test (spatial-block split); 38 Sentinel-1/2 features |
| Daily PM2.5 at reference monitors (CPCB, OpenAQ) | 2018-01-01 to 2026-11 | 18,564 station-days at 25 monitors assembled (CPCB 12,062, OpenAQ 6,502); **17,666 at 24 monitors used** (Lahore excluded, 881 days; 17 days without weather dropped) |
| NASA FIRMS active fires | 2018–2026 | 1,126,384 detections; 32 Oct–Nov days with no detection anywhere in the region |
| ERA5 daily weather; CAMS global PM2.5 forecast | 2018–2026; CAMS from 2022-08-04 | CAMS: 9,675 station-days |
| B2 issue → target pairs | 2018–2026 | 16,682 pairs; **232 in the Oct–Nov 2026 holdout** (4 CPCB monitors) |

## 2. Algorithms

| Module | Question | Method | Baseline(s) | Validation |
|---|---|---|---|---|
| M1 | Where is vegetation declining? | Mann–Kendall test with Sen's slope; Benjamin–Hochberg FDR; binomial field significance; seasonal Kendall on monthly NDVI (M1b) | Endpoint difference (2025 − 2018 ≤ −0.1) | Sentinel-2 vs Landsat agreement |
| M2 | Which cells behave alike? | K-means, k by silhouette with a bootstrap-stability (ARI ≥ 0.75) and minimum-size rule; GMM comparison | Administrative zones | Bootstrap ARI |
| M3 | Which cells are unusual? | Isolation Forest (300 trees, contamination 0.05) | — | Seed stability of the shortlist |
| M4 | Can next season's NDVI be predicted? | Ridge, random forest, hist gradient boosting, XGBoost; features from years ≤ t−1 only | Persistence; historical mean | Select on 2024, test once on 2025 (hindcast); spatial-block holdout with per-fold re-selection; block bootstrap CIs |
| M5 | What covers each cell? | Logistic regression, random forest, hist gradient boosting, XGBoost; Earth Engine random forest and gradient tree boost | Logistic regression; Dynamic World; ESA WorldCover | Training-only spatial GroupKFold for selection; held-out spatial-block test points |
| M6 | Does greenery cool the campus? | City model (XGBoost etc.) with SHAP; campus two-way fixed-effects panel (cell and year) | Mean; NDVI-only linear | 5-fold spatial-block CV; cell bootstrap CI |
| M8 | Where should greening go first, and where should *n* trees go? | AHP (4 criteria, pairwise judgements); Monte Carlo weight robustness; TOPSIS cross-check; MILP planting optimiser (SciPy `milp`, HiGHS) | Equal weights; TOPSIS; constrained greedy (by priority, by benefit per tree) and random site order (200 draws) | Independent feasibility validator; HiGHS re-solve |
| B1 | What drives Oct–Nov PM2.5? | Gradient boosting with fire, weather and season features; counterfactual with fire features at zero; SHAP | Station-month climatology; ridge; CAMS | Leave-one-year-out; forward chaining; leave-stations-out; 2026 holdout |
| B2 | How did a next-day exceedance warning (> 60 µg/m³) perform historically? | Gradient boosting and logistic regression probabilities | Persistence ("same as today"); monthly climatology; CAMS next day | Split by target date; leave-one-year-out by target year; selection by forward-chaining Brier score |
| B3 | How much PM2.5 could the planned trees deposit? | Dry deposition (velocity × concentration × leaf area, minus 50% resuspension; i-Tree style) | — | Low / central / high assumption sets |
| B4 | Have fewer crop fires meant cleaner air? | Mann–Kendall with Sen's slope; Spearman correlation; fixed calendar window with equal monitor weights | — | 9 burning seasons (low power, stated) |

## 3. Results: Part A (campus)

### M1 vegetation trends (403 cells)

| Test | Decline | Increase | No trend |
|---|---|---|---|
| Sentinel-2 annual, Mann–Kendall p < 0.05 | 30 | 25 | 348 |
| Same after FDR correction | **0** | **0** | — |
| Landsat annual 2014–2025 | 19 | 68 | 316 |
| Sentinel-2 monthly, seasonal Kendall | 154 (146 after FDR) | 87 (81 after FDR) | 162 |

Chance alone would give about 10 cells in each direction; 30 declines is more than chance (binomial p = 1.8 × 10⁻⁷), but no single cell's annual decline survives FDR. The endpoint method flags 101 cells, of which only 24 are confirmed by Mann–Kendall. Sentinel-2 and Landsat per-cell trends agree (Pearson r = 0.838; slope sign agreement 83.4%). **Confirmed decline** (monthly decline and a negative annual slope), used as an AHP criterion: 29 cells. The 2024 campus-wide NDVI drop (−0.097, 4 times a typical year-to-year change) is treated as a campus shift, not as cell decline.

### M2 clusters, M3 anomalies

- **Clusters:** k = 2 (silhouette 0.300, bootstrap ARI 0.962, Davies–Bouldin 1.37). K-means against GMM: ARI 0.299. Clusters against administrative zones: ARI 0.026, so they describe the land rather than the zone boundaries.
- **Anomalies:** 21 cells flagged; a 20-cell review shortlist with seed stability Jaccard 0.934. A shortlist for field review, not confirmed damage.

### M4 NDVI forecast (hindcast of 2025, not a forecast of 2026)

| Target | Model (chosen on 2024) | MAE 2025 | Persistence MAE | Difference, 95% CI | Verdict |
|---|---|---|---|---|---|
| Absolute NDVI | Random forest | 0.0480 | 0.0527 | −0.0048 [−0.0071, −0.0022]; block bootstrap [−0.0087, −0.0005] | better than persistence (skill 9.0%) |
| Absolute, unseen spatial blocks (re-selected per fold) | Random forest in 4 of 5 folds, XGBoost in 1 | 0.0491 | 0.0527 | −0.0036 [−0.0075, +0.0004] | **not significant** |
| Campus-relative NDVI | Ridge | 0.0511 | 0.0449 | +0.0062 [+0.0032, +0.0092] | **persistence significantly better** |
| Campus-relative, unseen spatial blocks | Ridge in 4 of 5 folds, XGBoost in 1 | 0.0515 | 0.0449 | +0.0066 [+0.0034, +0.0096] | **persistence significantly better** |

### M5 land cover (243 held-out points)

| Model | Accuracy, 6 classes | κ, 6 classes | Macro-F1, 7 classes | Training-only spatial CV macro-F1 (selection) |
|---|---|---|---|---|
| Logistic regression (baseline) | **86.0%** | 0.824 | **0.806** | 0.732 |
| Random forest (**selected**) | 83.1% | 0.788 | 0.741 | **0.786** |
| Hist gradient boosting | 83.5% | 0.794 | 0.770 | 0.762 |
| XGBoost | 84.4% | 0.804 | 0.781 | 0.761 |
| Earth Engine random forest (used for the cell map) | 83.1% | 0.787 | — | — |
| Earth Engine gradient tree boost | 85.2% | 0.814 | — | — |
| Dynamic World | 65.0% | 0.556 | — | — |
| ESA WorldCover | 70.4% | 0.622 | — | — |

The selection uses training points only; the test points were inspected in earlier runs, so they are a re-used holdout. Every local model beats both global products by 13–21 accuracy points.

### M6 heat

- **City model** (5-fold spatial-block CV): XGBoost R² 0.682, MAE 0.82 °C, against a mean baseline (R² −0.01) and an NDVI-only linear model (R² 0.510). City NDVI and surface temperature: r = −0.727.
- **Campus panel** (403 cells × 12 summers, cell and year fixed effects): +0.1 NDVI goes with **−0.37 °C** summer land surface temperature (95% CI −0.47 to −0.27). This is an association in land surface temperature, not air temperature, and not proof that planting cools.

### M8 decision engine

| Criterion | AHP weight | Pairwise judgements |
|---|---|---|
| Summer heat | 0.351 | heat = vegetation deficit; heat 2× confirmed decline; heat 3× built-up |
| Vegetation deficit | 0.351 | vegetation deficit 2× confirmed decline; 3× built-up |
| Confirmed decline | 0.189 | confirmed decline 2× built-up |
| Built-up | 0.109 | |

Consistency ratio **0.0038** (λmax 4.010); the judgements are a team draft awaiting mentor review.

| Rank | Zone | Mean cell priority (0–100) | Scored cells | Cells in the campus top 40 |
|---|---|---|---|---|
| 1 | Z03 Central | 50.44 | 59 | 13 |
| 2 | Z05 South-West | 45.05 | 69 | 3 |
| 3 | Z02 North-East | 44.20 | 82 | 9 |
| 4 | Z04 South-East | 40.73 | 90 | 11 |
| 5 | Z01 North-West | 39.43 | 103 | 4 |

**Robustness:**
- **2,000 Monte Carlo weight draws:** median Spearman with the official ranking 0.991; mean top-40 Jaccard 0.750; 27 cells stay in the top 40 in at least 80% of draws.
- **TOPSIS:** Spearman 0.977 (top-40 Jaccard 0.45).
- **Equal weights:** Spearman 0.971 (top-40 Jaccard 0.67).

The overall order is stable; exact top-40 membership is less so.

### M8 planting optimiser

**Constraints:**
- at least 10 trees per site;
- no zone above 40% of the trees;
- each site within its plantable capacity, from the land-cover classifier (121 cells have room for a site);
- 25 m² of canopy per tree.

**Objective:** priority-weighted cooling, using the M6 panel coefficient (−3.69 °C per NDVI unit).

| Trees | Sites | MILP objective | vs greedy by priority | vs greedy by benefit per tree | vs random site order (mean of 200) |
|---|---|---|---|---|---|
| 50 | 4 | 1,445.5 | +10.5% (greedy places 45) | +10.5% (45) | +200.7% |
| 100 | 5 | 2,802.3 | **+8.9%** (93) | **+14.6%** (85) | **+191.5%** |
| 200 | 9 | 5,310.6 | +8.7% | 0.0% (same plan) | +156.3% |
| 500 | 20 | 11,445.7 | +4.5% | +7.8% (455) | +122.5% |
| 1,000 | 39 | 19,362.9 | +3.7% | 0.0% (same plan) | +86.3% |

**Feasibility and fairness:**
- Every plan is optimal (MIP gap 0), feasible, and allocates every requested tree. All baselines obey the same constraints.
- The original "gain over greedy" compared the MILP with a greedy plan that broke the 40% zone cap. That comparison is withdrawn.
- The zone cap costs 3.8% of the objective (the price of fairness).

**Default 200-tree plan:**
- 5,000 m² of new canopy;
- modelled summer land surface temperature change −0.35 °C on average in the planted cells (at most −0.82 °C);
- −0.008 °C averaged over the campus.

## 4. Results: Part B (regional air quality; context only, never part of the priority)

### B1 drivers of PM2.5 (MAE, µg/m³)

| Evaluation | Gradient boosting | Without fire features | Ridge | Station-month climatology | CAMS |
|---|---|---|---|---|---|
| 2026 holdout, Oct–Nov (234 station-days, 4 monitors) | **18.78** (R² 0.48) | 19.41 | 22.03 | 22.90 | 29.56 |
| Leave one year out (17,666) | **16.65** | 16.80 | 19.19 | 19.57 | 28.27 (9,675 days) |
| Forward chaining, pooled (15,126) | **17.27** | — | 19.92 | 19.62 | — |
| Leave stations out, 5-fold (17,666) | **18.62** | — | 19.27 | 20.30 (training monitors only) | — |

XGBoost on the 2026 holdout: 19.00. **Fire-feature sensitivity**, Oct–Nov (leave one year out):
- fire features account for 26.2% of predicted PM2.5 (year-bootstrap 95% CI 24.2–29.9%), or 16.8 µg/m³ on average;
- 20.7 µg/m³ at Patiala;
- 2026 holdout: 22.7% (Patiala 17.0 µg/m³).

This is a model sensitivity, not source apportionment. MODIS misses small and cloud-covered fires.

### B2 historical next-day warning (daily PM2.5 > 60 µg/m³; outcomes already known; not a live forecast)

| Method | Holdout Oct–Nov 2026 (232 pairs, prevalence 0.543): F1 | ROC-AUC | Brier | False-alarm ratio | Leave one year out (16,682): F1 | ROC-AUC |
|---|---|---|---|---|---|---|
| Logistic regression | **0.899** | 0.934 | 0.098 | 0.121 | 0.755 | 0.917 |
| Gradient boosting (selected) | 0.881 | **0.938** | **0.093** | 0.148 | **0.776** | **0.925** |
| Persistence (same as today) | 0.888 | — | — | **0.105** | 0.765 | — |
| Monthly climatology | 0.814 | 0.815 | 0.169 | 0.127 | 0.503 | 0.751 |
| CAMS next day | 0.724 | — | — | 0.360 | 0.565 (9,126) | — |

**Model selection:** forward chaining over training target years, lowest pooled Brier score. Gradient boosting scored 0.1153 against 0.1155 for logistic regression. **Conclusion:** no model is clearly better than persistence at the yes/no call; the classifiers add a calibrated probability. The evaluation uses observed next-day weather, so live forecast skill is untested.

### B3 PM2.5 deposited by planned trees (kg per year: low / central / high)

| Allocated trees | 50 | 100 | 200 | 500 | 1,000 |
|---|---|---|---|---|---|
| Deposition | 0.78 / 3.46 / 21.65 | 1.56 / 6.93 / 43.30 | 3.12 / 13.85 / 86.59 | 7.79 / 34.64 / 216.48 | 15.59 / 69.27 / 432.95 |

**Assumptions** (low / central / high): deposition velocity 0.03 / 0.1 / 0.5 cm/s; leaf area index 3 / 4 / 5; 50% resuspension; 25 m² of canopy per tree; Patiala annual mean PM2.5 43.9 µg/m³.

**For comparison:** the existing 34.0 ha of campus canopy deposits an estimated 212 / 942 / 5,889 kg/yr.

This is a conditional estimate of deposition, not a change in ambient concentration.

### B4 fires and air, 2018–2026 (9 burning seasons)

| Measure | Change 2018-19 → 2025-26 | Trend (Sen's slope; Mann–Kendall p) |
|---|---|---|
| Fires within 200 km per monitor-day (season mean) | −58.2% | p = 0.048 |
| Modelled fire part of PM2.5 | −26.2% | p = 0.048 |
| Observed Oct–Nov PM2.5 | +1.8% | p = 0.917 |
| Fixed window 1 Oct–28 Nov, monitors weighted equally: unique regional fires | −57.4% | −8,473 detections a year; p = 0.048 |
| Same window: observed PM2.5 | +1.5% | −0.28 µg/m³ a year; p = 0.917 |
| Same window: modelled fire part | −26.5% | −1.02 µg/m³ a year; p = 0.016 |

Fires fell significantly; observed Oct–Nov PM2.5 did not (fires against observed PM2.5: Spearman ρ = 0.28, p = 0.46). With nine seasons this is not proof of no effect.

## 5. Methodology corrections in the final run

| Area | Earlier practice | Correction | Effect |
|---|---|---|---|
| M5 model selection | best **test** macro-F1, logistic regression excluded | training-only spatial cross-validation, all candidates | selected model hist gradient boosting → random forest; the map is unchanged (Earth Engine random forest) |
| M4 spatial holdout | configuration chosen on all blocks | family and configuration re-selected inside every fold | absolute model no longer significantly better than persistence on unseen blocks |
| M8 planting baselines | greedy baseline that broke the 40% zone cap | constrained greedy (two rules) and random baselines, independent feasibility validator | gains of +3.7% to +14.6% over feasible greedy plans |
| B1 leave-stations-out | climatology used the held-out monitor's months | training monitors only | climatology MAE 19.73 → 20.30 |
| B2 split | by issue date | by **target** date; leave-one-year-out by target year; forward-chaining selection | holdout 228 → 232 pairs |
| B3 | one 200-tree estimate | each plan's **allocated** trees, linked by hash to the decision run | per-budget estimates |
| Provenance | none | run IDs, SHA-256 manifests of every output, input and code fingerprints; 32 integrity checks before serving | an edited or mixed run is refused |

## 6. Testing and verification

| Evidence | Result |
|---|---|
| Backend tests (pytest, 17 files; scientific regression, hardening, run provenance, answer checking, security, API, MCP, models) | **326 passed**, 0 failed, 0 errors, 0 skipped |
| Frontend unit and component tests (Vitest, 14 files) | **151 passed**, 0 failed, 0 skipped |
| End-to-end and accessibility (Playwright with axe-core WCAG 2.1 A/AA) | **21 passed**, 0 accessibility violations (smoke 11, Copilot 5, axe 3, release acceptance 2); last run before the final land-cover caveat fix, a wording change, and not re-run after it |
| ESLint · production build | 0 problems · succeeded |
| Visual review | 9 pages × 6 widths (320–1920 px) × 2 themes = 108 views on the final production build: 0 findings |
| Clean install from the release files (new Python environment, `npm ci`, CI steps) | backend 90 + 235 passed, 0 skipped, before the final land-cover fix added one test; on the final code: integrity `ok` for both runs, 91 scientific tests passed, frontend lint, 151 tests and build passed. GitHub CI runs the full suite on the pull request |
| Integrity of the served runs | Part A 18 of 18 checks, Part B 14 of 14, B3 linked to the Part A run |
| Independent re-computation | B2 holdout metrics recomputed with scikit-learn from the 232 saved predictions (match within 10⁻⁶); all five planting plans re-solved with SciPy/HiGHS (same objective) |
| Rollback rehearsal (isolated copy) | the superseded run restored byte-identical to its checksummed backup and served after a restart; the active runs restored with 18/18 + 14/14 checks and the same run IDs |
| Dependency audit | `npm audit`: 0 vulnerabilities; `pip-audit` on the lock file (73 packages): no known vulnerabilities |
| Copilot figure checking | 36 tests across the error types; 3 live Gemini requests: 1 verified, 1 corrected (a swapped F1 caught and fixed), 1 provider outage (HTTP 503) |

## 7. Limitations to state in the report

- The AHP weights are a team draft; mentor review is pending.
- No field verification has been done yet; the checklist is in [`FIELD_VERIFICATION_CHECKLIST.md`](FIELD_VERIFICATION_CHECKLIST.md).
- **Land surface temperature, not air temperature;** the cooling estimate is an association.
- **B2 is a historical evaluation** with observed next-day weather. **B1 fire share** is a model sensitivity, not apportionment. **B3** is a conditional estimate. **B4** has nine seasons and low power.
- Land-cover labels were drawn from imagery by one person; the test points are a re-used holdout.
- The API has no authentication and is for local use only.
