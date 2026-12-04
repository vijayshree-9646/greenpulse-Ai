# Run activation record (4 December 2026)

The app serves the scientific run produced on 4 Dec 2026 with the hardened pipeline. It replaced the run of 3 Dec 2026 after the project owner approved activation subject to acceptance checks, and all 30 checks passed. This document records what changed, the evidence, and how to go back.

## Run identities

| | Superseded (3 Dec 2026) | Active (4 Dec 2026) |
|---|---|---|
| Part A (campus models, decision engine) | run at 2026-12-03 17:14:59 UTC; fingerprint `A-20261203T171459Z-5938f0edfe` (computed at activation over the same files; the run predates manifests) | **`A-20261204T044447Z-7bb94a65f7`**, run at 2026-12-04 04:44:47 UTC |
| Part B (air-quality models B1–B4) | committed in `d80d24a` without a run timestamp; output fingerprint `04901d415a` | **`B-20261204T044451Z-1ed51c75cc`**, built from Part A `A-20261204T044447Z-7bb94a65f7` |
| Manifests | none | `run_manifest.json`, `air_run_manifest.json` (SHA-256 of every output and figure, code fingerprint, input hashes, versions) |

The run ID is `A-` or `B-`, the run time in UTC, and the first 10 hex digits of the combined SHA-256 of the outputs. `/health` reports both IDs, and the Part B integrity report confirms that B3 was built from the active Part A run.

## Procedure

1. **Candidate.** Produced twice with the locked environment (`backend/requirements-lock.txt`), outside the repository:
   ```
   python -m ml run --output-dir <candidate>/ml
   python -m ml.air_models --output-dir <candidate>/ml --decision-dir <candidate>/ml
   ```
   The second production (r2) writes text outputs with LF line endings and hashes text with CRLF normalised to LF, so a Git checkout on Windows hashes the same.
2. **Acceptance.** An independent script (`tools/accept_candidate.py`, outside the repository) ran 30 checks on r2. All passed (table below).
3. **Backup.** The superseded run stays in Git history (commit `d80d24a`), which is the reference copy. A local backup was also made on the development machine, outside the repository and not part of the release (`greenpulse-repro/promotion/original-active-run-2026-12-03/ml/`, with `SHA256SUMS.json` covering all 52 files; re-verified on 4 Dec 2026, 52 of 52 match).
4. **Activation.** r2's `ml/` folder was copied over `backend/data/ml/` as a whole; no file from the two runs was mixed. Raw datasets and the AHP judgements were not touched.
5. **After activation.** Part A integrity: `ok`, 18 of 18 checks `ok`. Part B integrity: `ok`, 14 of 14 `ok`, `b3_compatible: true`. The backend test suite passes against the active run (see the integration report for the final totals).

## Acceptance checks (30 of 30 passed)

| Check | Evidence |
|---|---|
| Artifacts complete | 55 files, every active artifact present, 3 new (two manifests, figure 19); every file is in a manifest |
| LF line endings | no CRLF text file |
| Reproducible | r1 and r2 identical on 48 files; the differences are timestamps, the B3 `depends_on` hashes (new hashing rule: r1's files hashed the new way equal r2's) and three SHAP beeswarm figures (random jitter) |
| Library versions | Python 3.13.12, pandas 2.2.3, numpy 2.4.6, scikit-learn 1.6.1, SciPy 1.16.3, XGBoost 3.4.1, SHAP 0.54.1, Matplotlib 3.11.2: as locked |
| Code fingerprint | Part A, Part B and today's code agree (`67011c2641984b36`, 19 files) |
| Input hashes | 10 Part A and 13 Part B inputs match the files on disk |
| AHP configuration | weights 0.3509 / 0.3509 / 0.1891 / 0.1091, consistency ratio 0.0038, unchanged |
| B2 boundary | 232 holdout pairs; the 4 pairs issued 30 Sep for 1 Oct are in the holdout; training targets end 2026-09-30 |
| B2 metrics | every holdout method has its metrics. Separately, after activation: F1, precision, hit rate, ROC-AUC and Brier for gradient boosting, logistic regression and persistence were recomputed with scikit-learn from the 232 saved predictions and match the summary within 1e-6 |
| B1 leave-stations-out | climatology fitted on training monitors only, MAE 20.2951 |
| M5 selection | random forest by training-only spatial CV |
| M4 spatial holdout | family and configuration re-selected per fold (absolute and relative) |
| Unchanged outputs | every cell priority (403 cells, largest difference 0), zone order, all planting plans, land-cover cells, heat, anomalies, trends, monthly trends, cluster labels (cluster coordinates differ by at most 3e-15) |
| Plans, independently | an independent SciPy/HiGHS re-solve gives the saved objective for all 5 budgets; every plan feasible and allocating every requested tree |
| Baselines | constrained greedy and random baselines feasible and never above the MILP |
| Integrity | Part A `ok`, Part B `ok`, Part B linked to the new Part A run |

## What is unchanged

- **Decision engine:** AHP weights, consistency ratio 0.0038, zone order Z03 > Z05 > Z02 > Z04 > Z01, every cell's priority and rank.
- **Planting:** every MILP plan, objective and cooling estimate (`planting_plans_by_budget.csv` identical).
- **Maps:** land-cover cell predictions (Earth Engine random forest), heat, anomalies, trends, clusters.
- **B1:** leave-one-year-out and 2026-holdout MAE for every model (gradient boosting 18.78, without fires 19.41, ridge 22.03, station-month climatology 22.90, CAMS 29.56 µg/m³ on the holdout); fire share 0.262 (LOYO), 0.227 (holdout).
- **B3:** 200-tree plan 3.12 / 13.85 / 86.59 kg/yr (low / central / high).
- **B4:** the original trends (fires p = 0.048; observed PM2.5 p = 0.917).

## What changed (superseded → active)

### B2: historical next-day warning

The split is by **target** date instead of issue date. The 4 pairs issued 30 Sep for 1 Oct move from training into the holdout: 228 → **232** pairs, prevalence 0.548 → 0.543. Leave-one-year-out groups by target year.

| Holdout, Oct–Nov 2026 | F1 | ROC-AUC | Brier | False-alarm ratio |
|---|---|---|---|---|
| Logistic regression | 0.898 → **0.899** | 0.933 → **0.934** | 0.098 → **0.098** | 0.122 → **0.121** |
| Gradient boosting | 0.883 → **0.881** | 0.932 → **0.938** | 0.096 → **0.093** | 0.137 → **0.148** |
| Same as today (persistence) | 0.887 → **0.888** | — | — | 0.106 → **0.105** |
| Monthly climatology | 0.817 → **0.814** | 0.816 → **0.815** | 0.168 → **0.169** | 0.127 → **0.127** |
| CAMS next day | 0.729 → **0.724** | — | — | 0.356 → **0.360** |

Leave one year out (16,682 pairs): gradient boosting AUC 0.926 → 0.925, F1 0.776 (unchanged); persistence F1 0.765; CAMS F1 0.565, false-alarm ratio 0.478.

Model selection now uses forward chaining over training target years (lowest pooled Brier): gradient boosting for retrospective features (0.1153 vs 0.1155), logistic regression for issue-time features (0.1188 vs 0.1194). Both margins are tiny. **Conclusion unchanged:** no model is clearly better than persistence at the yes/no call; the classifiers add a probability. Historical evaluation with observed next-day weather; not a live forecast.

### B1: drivers of PM2.5

| | Superseded | Active |
|---|---|---|
| Leave-stations-out climatology baseline | month means from **all** monitors, leaking the held-out one: MAE 19.73 | training monitors only: MAE **20.30** |
| Forward chaining (train on years before Y) | — | gradient boosting **17.27**, climatology 19.62, ridge 19.92 MAE (15,126 days, 2020–2026) |
| Fire share diagnostics | share only | 0.262, year-block bootstrap 95% CI [0.242, 0.299]; 3.3% of days negative; 2.9% of burn-season days with all fire features at zero |

Modelling data: 17,666 station-days at 24 monitors (from 18,564 at 25; Lahore excluded, 17 rows without weather dropped). The holdout model is trained on 2018-01-01 to 2026-09-30.

### M5: land-cover model selection

| | Superseded | Active |
|---|---|---|
| Rule | highest **test** macro-F1, logistic regression excluded | highest mean macro-F1 in 5-fold spatial GroupKFold on the **training samples only**, all candidates |
| Selected | hist gradient boosting (test macro-F1 0.770) | **random forest** (train-CV 0.786; test 0.741) |

Train-CV macro-F1: random forest 0.786, hist gradient boosting 0.762, XGBoost 0.761, logistic regression 0.732. On the 243 test points logistic regression has the highest macro-F1 (0.806); those points were inspected in earlier runs, so they are a re-used holdout and the selection does not use them. No map changes: the cells use the Earth Engine random forest. XGBoost's test macro-F1 moved 0.767 → 0.781 with the same seed (the superseded run did not record its XGBoost version); treat XGBoost scores as varying by about ±0.015 across environments.

### M4: forecast spatial holdout

| Target | Superseded (family chosen on all blocks) | Active (re-selected per fold) | Block-bootstrap difference, 95% CI |
|---|---|---|---|
| Absolute NDVI | 0.0489 vs 0.0527 | 0.0491 vs 0.0527 | −0.0036 [−0.0075, +0.0004]: **not significant** |
| Campus-relative NDVI | 0.0516 vs 0.0449 | 0.0515 vs 0.0449 | +0.0066 [+0.0034, +0.0096]: **persistence significantly better** |

On the 2025 hindcast the absolute model still beats persistence with 95% confidence; the relative model does not. 2025 results are hindcasts, not forecasts of 2026.

### Planting: fair baselines

The plans are identical. The active run also saves the constraint-matched baselines, and the API's runtime comparison (`/api/plan/fair-comparison`) recomputes them from the active run's cell table and plans at request time and confirms they equal the saved values (`baselines_match_saved_run: true`).

| Trees | vs greedy by priority | vs greedy by benefit per tree | vs random order (mean of 200) | Legacy unconstrained greedy |
|---|---|---|---|---|
| 50 | +10.5 % (greedy places 45) | +10.5 % | +200.7 % | infeasible (Z01 holds 66 %) |
| 100 | +8.9 % (greedy places 93) | +14.6 % | +191.5 % | infeasible (83 %) |
| 200 | +8.7 % | 0.0 % (same plan) | +156.3 % | infeasible (46 %) |
| 500 | +4.5 % | +7.8 % | +122.5 % | infeasible (48 %) |
| 1,000 | +3.7 % | 0.0 % (same plan) | +86.3 % | infeasible (50 %) |

The superseded run's "gain over greedy" compared the MILP with an unconstrained greedy whose plans broke the 40% zone cap. It is kept only as a labelled reference.

### B3 and B4: additions

- **B3** adds `plans_by_budget`, driven by each plan's **allocated** trees (50 trees: 0.78 / 3.46 / 21.65 kg/yr; 1,000 trees: 15.6 / 69.3 / 433 kg/yr), and `depends_on`, the hashes of the decision files it used.
- **B4** adds a fixed calendar window (1 Oct–28 Nov, the 4 CPCB monitors weighted equally): unique regional fires within 200 km fell 57% (Sen slope −8,473 detections a year, p = 0.048); modelled fire part −1.02 µg/m³ a year (p = 0.016); observed PM2.5 −0.28 µg/m³ a year (p = 0.917, +1.5% over the period). Fewer fires did not show as a significant fall in observed PM2.5; with 9 seasons that is not proof of no effect. FIRMS has no explicit no-data flag: 32 Oct–Nov days have no detection anywhere in the region.

## Going back

Stop the backend, restore `backend/data/ml/` from commit `d80d24a` (`git checkout d80d24a -- backend/data/ml`, or the local backup after verifying it against its `SHA256SUMS.json`), delete the three files the superseded run did not have (`run_manifest.json`, `air_run_manifest.json`, `figures/19_landcover_shap.png`), and restart. **Rehearsed on 4 Dec 2026** in an isolated copy of the release files (the running application and the working tree were not touched). Restoring from `d80d24a` gave the 52 files of the superseded run, byte-identical to the checksummed local backup. After a restart the app served it: Part A `ok` (15 checks ok; `provenance:outputs` and `provenance:gee` info), Part B `warning` (11 ok, 2 info, `air:warning-split` warning), no run IDs because that run has no manifest. Copying the active `ml/` folder back and restarting restored `A-20261204T044447Z-7bb94a65f7` and `B-20261204T044451Z-1ed51c75cc` with 18 of 18 and 14 of 14 checks `ok`. The superseded run has no manifest, so the integrity report shows `provenance:outputs` as `info` and discloses its B2 split as a warning.

## Still pending

- **Mentor review of the AHP judgements.** The weights are a team draft; no mentor approval has been recorded.
- **Field verification** of the flagged cells and planting sites: see [`FIELD_VERIFICATION_CHECKLIST.md`](FIELD_VERIFICATION_CHECKLIST.md). No field observations have been made.
