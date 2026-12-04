# Field-verification checklist

Generated from the active run (Part A `A-20261204T044447Z-7bb94a65f7`), 4 Dec 2026. **No field observations have been made yet**: every result
column is blank and is to be filled in on site. The model outputs below are where to look first, not findings.

**How to use.** Locations are 50 m cell centroids (WGS 84, latitude, longitude); open them in any map app. A cell ID such
as `C_12636,67180` is the grid cell shown on the Spatial Explorer (search box or `#/map?cell=...`). Record the date, what
is on the ground, whether it matches what the model implies, and a photo reference. Do not edit the model outputs; record
disagreements here so they can inform the next run.

**What to look for.** Planting sites: open ground, existing trees, paving, underground services, access for watering,
whether the land can be planted at all. High-priority cells: heat exposure, bare or paved surfaces, little canopy.
Declines: felled trees, construction, a lawn or crop replaced, or nothing visible (a satellite or seasonal artefact).
Anomalies: what makes the cell unusual (construction, irrigation change, water, shadow, mixed pixels).

Mentor review of the AHP weights is also pending; field results do not change the weights by themselves.

Cells in more than one list (13): visit these first.

| Cell | Zone | Lists |
|---|---|---|
| C_12613,67172 | Z05 | robust, decline |
| C_12614,67169 | Z05 | robust, anomaly |
| C_12614,67170 | Z05 | decline, anomaly |
| C_12615,67180 | Z01 | decline, anomaly |
| C_12616,67180 | Z01 | decline, anomaly |
| C_12618,67176 | Z01 | plan, robust |
| C_12619,67176 | Z01 | plan, robust, decline |
| C_12632,67177 | Z03 | robust, anomaly |
| C_12632,67178 | Z03 | robust, anomaly |
| C_12634,67175 | Z04 | robust, decline |
| C_12635,67177 | Z03 | plan, robust |
| C_12636,67180 | Z02 | plan, robust, decline |
| C_12638,67180 | Z02 | plan, robust |

## 1. Default 200-tree planting plan (9 sites)

Sites chosen by the MILP for 200 trees (at least 10 per site, no zone above 40%). Modelled cooling is the expected change in summer land surface temperature in the cell once the canopy has grown; it is not air temperature.

| # | Cell | Zone | Priority rank | Planned trees | Space for (trees) | Modelled LST change | Location | Visited (date) | Observed on the ground | Matches the model? (yes / no / unclear) | Photo ref |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | C_12636,67180 | Z02 | 1 | 17 | 17 | -0.21 °C | 30.35594, 76.37166 | | | | |
| 2 | C_12618,67176 | Z01 | 14 | 45 | 45 | -0.82 °C | 30.35423, 76.36227 | | | | |
| 3 | C_12619,67176 | Z01 | 24 | 35 | 47 | -0.58 °C | 30.35423, 76.36279 | | | | |
| 4 | C_12635,67177 | Z03 | 25 | 10 | 10 | -0.16 °C | 30.35459, 76.37112 | | | | |
| 5 | C_12638,67180 | Z02 | 26 | 11 | 11 | -0.14 °C | 30.35593, 76.37267 | | | | |
| 6 | C_12634,67177 | Z03 | 30 | 18 | 18 | -0.27 °C | 30.35460, 76.37060 | | | | |
| 7 | C_12633,67179 | Z03 | 44 | 36 | 36 | -0.58 °C | 30.35551, 76.37009 | | | | |
| 8 | C_12634,67179 | Z03 | 52 | 16 | 50 | -0.23 °C | 30.35550, 76.37061 | | | | |
| 9 | C_12622,67174 | Z05 | 223 | 12 | 15 | -0.17 °C | 30.35331, 76.36434 | | | | |

## 2. Robust high-priority cells (27 cells in the top 40 in at least 80% of 2,000 weight draws)

These stay near the top whatever reasonable AHP weights are used. Check that the conditions behind the score (heat, little vegetation, built-up surface, decline) are visible on the ground.

| # | Cell | Zone | Priority rank | Priority (0-100) | Top-40 probability | Location | Visited (date) | Observed on the ground | Matches the model? (yes / no / unclear) | Photo ref |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | C_12636,67180 | Z02 | 1 | 86.2 | 1.00 | 30.35594, 76.37166 | | | | |
| 2 | C_12623,67183 | Z02 | 2 | 80.3 | 1.00 | 30.35736, 76.36492 | | | | |
| 3 | C_12637,67182 | Z02 | 3 | 75.7 | 1.00 | 30.35684, 76.37219 | | | | |
| 4 | C_12634,67175 | Z04 | 4 | 75.4 | 1.00 | 30.35370, 76.37059 | | | | |
| 5 | C_12637,67176 | Z04 | 5 | 73.9 | 1.00 | 30.35413, 76.37216 | | | | |
| 6 | C_12624,67183 | Z02 | 6 | 73.0 | 1.00 | 30.35736, 76.36544 | | | | |
| 7 | C_12637,67177 | Z03 | 7 | 72.9 | 1.00 | 30.35458, 76.37216 | | | | |
| 8 | C_12637,67175 | Z04 | 8 | 72.2 | 1.00 | 30.35368, 76.37215 | | | | |
| 9 | C_12636,67175 | Z04 | 9 | 72.1 | 1.00 | 30.35368, 76.37163 | | | | |
| 10 | C_12620,67183 | Z01 | 10 | 71.5 | 1.00 | 30.35733, 76.36336 | | | | |
| 11 | C_12633,67177 | Z03 | 11 | 70.7 | 0.98 | 30.35460, 76.37008 | | | | |
| 12 | C_12621,67183 | Z01 | 12 | 70.1 | 0.99 | 30.35735, 76.36388 | | | | |
| 13 | C_12637,67181 | Z02 | 13 | 70.0 | 0.96 | 30.35639, 76.37219 | | | | |
| 14 | C_12618,67176 | Z01 | 14 | 70.0 | 0.97 | 30.35423, 76.36227 | | | | |
| 15 | C_12633,67178 | Z03 | 15 | 69.6 | 0.95 | 30.35505, 76.37009 | | | | |
| 16 | C_12614,67169 | Z05 | 16 | 69.5 | 0.82 | 30.35110, 76.36015 | | | | |
| 17 | C_12632,67177 | Z03 | 17 | 69.2 | 0.92 | 30.35461, 76.36956 | | | | |
| 18 | C_12634,67174 | Z04 | 18 | 69.2 | 1.00 | 30.35324, 76.37058 | | | | |
| 19 | C_12636,67177 | Z03 | 19 | 69.1 | 0.93 | 30.35459, 76.37164 | | | | |
| 20 | C_12613,67172 | Z05 | 20 | 68.8 | 0.92 | 30.35246, 76.35965 | | | | |
| 21 | C_12632,67178 | Z03 | 21 | 68.7 | 0.88 | 30.35506, 76.36957 | | | | |
| 22 | C_12635,67174 | Z04 | 22 | 68.3 | 0.99 | 30.35324, 76.37110 | | | | |
| 23 | C_12628,67184 | Z02 | 23 | 68.1 | 0.93 | 30.35776, 76.36753 | | | | |
| 24 | C_12619,67176 | Z01 | 24 | 68.0 | 0.96 | 30.35423, 76.36279 | | | | |
| 25 | C_12635,67177 | Z03 | 25 | 67.5 | 0.87 | 30.35459, 76.37112 | | | | |
| 26 | C_12638,67180 | Z02 | 26 | 67.4 | 0.83 | 30.35593, 76.37267 | | | | |
| 27 | C_12635,67175 | Z04 | 29 | 66.4 | 0.86 | 30.35369, 76.37111 | | | | |

## 3. Significant annual Sentinel-2 NDVI decline (30 cells, Mann-Kendall p < 0.05)

None of these survives false-discovery-rate correction (about 10 would be expected by chance), so each needs a ground check before it is treated as real loss. Sorted by the steepest decline.

| # | Cell | Zone | Sen slope (NDVI / yr) | p | Landsat slope | Location | Visited (date) | Observed on the ground | Matches the model? (yes / no / unclear) | Photo ref |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | C_12639,67172 | Z04 | -0.0646 | 0.001 | negative | 30.35232, 76.37317 | | | | |
| 2 | C_12615,67180 | Z01 | -0.0633 | 0.019 | negative | 30.35605, 76.36074 | | | | |
| 3 | C_12616,67180 | Z01 | -0.0565 | 0.035 | positive | 30.35605, 76.36126 | | | | |
| 4 | C_12614,67170 | Z05 | -0.0490 | 0.035 | negative | 30.35155, 76.36015 | | | | |
| 5 | C_12627,67171 | Z04 | -0.0465 | 0.009 | positive | 30.35193, 76.36692 | | | | |
| 6 | C_12621,67171 | Z05 | -0.0456 | 0.035 | negative | 30.35196, 76.36380 | | | | |
| 7 | C_12636,67180 | Z02 | -0.0451 | 0.009 | negative | 30.35594, 76.37166 | | | | |
| 8 | C_12616,67168 | Z05 | -0.0398 | 0.009 | positive | 30.35076, 76.36117 | | | | |
| 9 | C_12621,67169 | Z05 | -0.0389 | 0.019 | negative | 30.35113, 76.36378 | | | | |
| 10 | C_12639,67173 | Z04 | -0.0354 | 0.019 | negative | 30.35277, 76.37318 | | | | |
| 11 | C_12620,67177 | Z01 | -0.0334 | 0.004 | negative | 30.35467, 76.36332 | | | | |
| 12 | C_12627,67173 | Z04 | -0.0317 | 0.035 | positive | 30.35283, 76.36694 | | | | |
| 13 | C_12622,67176 | Z01 | -0.0302 | 0.035 | negative | 30.35421, 76.36435 | | | | |
| 14 | C_12620,67178 | Z01 | -0.0281 | 0.019 | positive | 30.35512, 76.36333 | | | | |
| 15 | C_12640,67172 | Z04 | -0.0280 | 0.019 | negative | 30.35230, 76.37363 | | | | |
| 16 | C_12627,67172 | Z04 | -0.0274 | 0.019 | positive | 30.35238, 76.36693 | | | | |
| 17 | C_12621,67177 | Z01 | -0.0271 | 0.019 | negative | 30.35467, 76.36384 | | | | |
| 18 | C_12620,67169 | Z05 | -0.0250 | 0.035 | negative | 30.35110, 76.36326 | | | | |
| 19 | C_12613,67172 | Z05 | -0.0249 | 0.035 | negative | 30.35246, 76.35965 | | | | |
| 20 | C_12620,67176 | Z01 | -0.0247 | 0.035 | negative | 30.35422, 76.36331 | | | | |
| 21 | C_12622,67177 | Z01 | -0.0234 | 0.035 | positive | 30.35466, 76.36436 | | | | |
| 22 | C_12625,67172 | Z04 | -0.0197 | 0.019 | positive | 30.35239, 76.36589 | | | | |
| 23 | C_12627,67170 | Z04 | -0.0167 | 0.035 | negative | 30.35151, 76.36691 | | | | |
| 24 | C_12624,67171 | Z04 | -0.0163 | 0.019 | positive | 30.35195, 76.36536 | | | | |
| 25 | C_12617,67173 | Z05 | -0.0149 | 0.019 | positive | 30.35289, 76.36173 | | | | |
| 26 | C_12621,67172 | Z05 | -0.0137 | 0.019 | negative | 30.35241, 76.36381 | | | | |
| 27 | C_12636,67173 | Z04 | -0.0100 | 0.009 | positive | 30.35278, 76.37162 | | | | |
| 28 | C_12636,67179 | Z03 | -0.0099 | 0.035 | negative | 30.35549, 76.37165 | | | | |
| 29 | C_12634,67175 | Z04 | -0.0090 | 0.035 | negative | 30.35370, 76.37059 | | | | |
| 30 | C_12619,67176 | Z01 | -0.0087 | 0.019 | negative | 30.35423, 76.36279 | | | | |

## 4. Isolation-Forest anomalies (21 cells)

A review shortlist of cells whose NDVI history is unusual for the campus; not confirmed damage.

| # | Cell | Zone | Anomaly rank | Why flagged | Location | Visited (date) | Observed on the ground | Matches the model? (yes / no / unclear) | Photo ref |
|---|---|---|---|---|---|---|---|---|---|
| 1 | C_12628,67171 | Z04 | 1 | s2_sen_slope low (z=-3.5); ndvi_residual_std high (z=+3.2); landsat_sen_slope low (z=-3.4) | 30.35192, 76.36744 | | | | |
| 2 | C_12615,67179 | Z01 | 2 | s2_sen_slope low (z=-3.8); ndvi_residual_std high (z=+3.5) | 30.35560, 76.36073 | | | | |
| 3 | C_12628,67172 | Z04 | 3 | s2_sen_slope low (z=-3.6); ndvi_residual_std high (z=+3.7) | 30.35237, 76.36745 | | | | |
| 4 | C_12614,67169 | Z05 | 4 | s2_sen_slope low (z=-3.2); ndvi_residual_std high (z=+2.3); landsat_sen_slope low (z=-2.5) | 30.35110, 76.36015 | | | | |
| 5 | C_12614,67181 | Z01 | 5 | s2_sen_slope high (z=+3.6); ndvi_residual_std high (z=+2.1) | 30.35651, 76.36022 | | | | |
| 6 | C_12632,67177 | Z03 | 6 | ndvi_mean_2018_2025 low (z=-2.6) | 30.35461, 76.36956 | | | | |
| 7 | C_12613,67181 | Z01 | 7 | s2_sen_slope high (z=+3.1) | 30.35652, 76.35970 | | | | |
| 8 | C_12612,67177 | Z01 | 8 | s2_sen_slope low (z=-3.0); ndvi_residual_std high (z=+2.1); landsat_sen_slope low (z=-2.4) | 30.35472, 76.35916 | | | | |
| 9 | C_12618,67170 | Z05 | 9 | landsat_sen_slope low (z=-2.0) | 30.35153, 76.36224 | | | | |
| 10 | C_12627,67180 | Z02 | 10 | landsat_sen_slope high (z=+2.4) | 30.35599, 76.36698 | | | | |
| 11 | C_12614,67182 | Z01 | 11 | s2_sen_slope high (z=+2.9) | 30.35695, 76.36024 | | | | |
| 12 | C_12618,67182 | Z01 | 12 | ndvi_residual_std high (z=+4.2) | 30.35694, 76.36231 | | | | |
| 13 | C_12613,67177 | Z01 | 13 | landsat_sen_slope low (z=-4.0) | 30.35471, 76.35968 | | | | |
| 14 | C_12616,67179 | Z01 | 14 | s2_sen_slope low (z=-2.1); ndvi_residual_std high (z=+2.7) | 30.35560, 76.36125 | | | | |
| 15 | C_12615,67180 | Z01 | 15 | s2_sen_slope low (z=-3.3) | 30.35605, 76.36074 | | | | |
| 16 | C_12617,67181 | Z01 | 16 | ndvi_residual_std high (z=+3.8) | 30.35649, 76.36178 | | | | |
| 17 | C_12616,67180 | Z01 | 17 | s2_sen_slope low (z=-2.9) | 30.35605, 76.36126 | | | | |
| 18 | C_12624,67180 | Z02 | 18 | ndvi_mean_2018_2025 high (z=+2.0); landsat_sen_slope high (z=+2.8) | 30.35601, 76.36542 | | | | |
| 19 | C_12614,67170 | Z05 | 19 | s2_sen_slope low (z=-2.5); landsat_sen_slope low (z=-2.8) | 30.35155, 76.36015 | | | | |
| 20 | C_12632,67178 | Z03 | 20 | ndvi_mean_2018_2025 low (z=-2.5) | 30.35506, 76.36957 | | | | |
| 21 | C_12634,67180 | Z03 | 21 | ndvi_residual_std high (z=+2.8) | 30.35595, 76.37062 | | | | |
