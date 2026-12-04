# GreenPulse AI: final capstone integration report

**Date:** 4 December 2026 · **Branch:** `feat/capstone-final-integration`, on top of `d80d24a` (Part B; equal to `origin/main` when fetched on 4 Dec 2026) · **Repository:** https://github.com/vijayshree-9646/greenpulse-Ai

**Status: final release, PASS WITH LIMITATIONS. Approved by the project owner for GitHub integration on 4 Dec 2026.** The corrected scientific runs are active, every surface serves them, and all automated checks pass with nothing skipped. Everything below was run locally on the final code; section 11 records the commits, the pull request and CI. Section 10 lists the limitations. Nothing is deployed.

---

## 1. Run identity

| | Run ID | Integrity (served at `/health`, `/api/ml/integrity`, `/api/air/integrity`) |
|---|---|---|
| Part A: campus models and decision engine | **`A-20261204T044447Z-7bb94a65f7`** (run at 2026-12-04 04:44:47 UTC) | `ok`, 18 of 18 checks `ok` |
| Part B: regional air-quality models B1–B4 | **`B-20261204T044451Z-1ed51c75cc`**, built from the Part A run above | `ok`, 14 of 14 checks `ok`, `b3_compatible: true` |

A run ID is the part, the run time in UTC and the first 10 hex digits of the SHA-256 of all the run's outputs. Each run folder carries a manifest (`run_manifest.json`, `air_run_manifest.json`) with the hash of every output and figure, a code fingerprint, input hashes and library versions. The backend re-checks the manifests on every request that reads the run. Any edited file, a file from another run or Part B outputs built from a different Part A run stop that part from being served, with the failing check named. The superseded run of 3 Dec 2026 (fingerprint `A-20261203T171459Z-5938f0edfe`, Part B `04901d415a`) stays in Git history at `d80d24a`.

The run was activated after the project owner's approval and 30 of 30 acceptance checks. [`RUN_ACTIVATION_2026-12-04.md`](RUN_ACTIVATION_2026-12-04.md) records the procedure, every check, and how to go back.

## 2. What changed with activation (superseded → active)

No cell priority, zone order (Z03 > Z05 > Z02 > Z04 > Z01), AHP weight, planting plan or map changed. These figures did:

| Figure | Superseded (3 Dec) | Active (4 Dec) | Why |
|---|---|---|---|
| B2 holdout pairs (Oct–Nov 2026) | 228, prevalence 0.548 | **232**, prevalence 0.543 | split by target date: the 4 pairs issued 30 Sep for 1 Oct belong to the holdout |
| B2 F1 / ROC-AUC / Brier, logistic regression | 0.898 / 0.933 / 0.098 | **0.899 / 0.934 / 0.098** | same |
| B2 F1 / ROC-AUC / Brier, gradient boosting | 0.883 / 0.932 / 0.096 | **0.881 / 0.938 / 0.093** | same |
| B2 F1: persistence · climatology · CAMS | 0.887 · 0.817 · 0.729 | **0.888 · 0.814 · 0.724** | same |
| B2 leave-one-year-out, gradient boosting AUC | 0.926 | **0.925** | grouped by target year |
| B1 leave-stations-out climatology MAE | 19.73 µg/m³ | **20.30 µg/m³** | month means from training monitors only (no leak of the held-out monitor) |
| M5 selected land-cover model | hist gradient boosting (chosen on test macro-F1 0.770) | **random forest** (training-only spatial CV 0.786; test 0.741) | selection no longer looks at test labels |
| M4 spatial holdout, absolute NDVI | 0.0489 vs persistence 0.0527 | **0.0491 vs 0.0527**: difference −0.0036 [−0.0075, +0.0004], **not significant** | model re-selected inside every fold |
| M4 spatial holdout, campus-relative NDVI | 0.0516 vs 0.0449 | **0.0515 vs 0.0449**: **persistence significantly better** | same |
| Planting gain, 100 trees | "gain over greedy" against a baseline that broke the 40% zone cap | **+8.9%** vs greedy by priority, **+14.6%** vs greedy by benefit per tree, **+191.5%** vs random sites; 200 trees: +8.7% | baselines obey the optimiser's constraints |
| B3 PM2.5 deposited, 100-tree plan | (only the 200-tree plan was estimated) | **1.559 / 6.927 / 43.295 kg/yr** (low / central / high), from the plan's allocated trees | per-budget estimates; 200 trees unchanged at 3.12 / 13.85 / 86.59 |

**Provenance of the runtime optimiser comparison.** `/api/plan/fair-comparison` recomputes the constrained greedy and random baselines at request time from the active run's cell table and saved plans. It also reports `baselines_match_saved_run: true` when the recomputation equals the baselines the run saved. A regression test checks this equality.

Historical documents keep their old figures with a "superseded" label (for example `docs/2026-11-27-ml-phase2-results.md`). The app never mixes values from two runs. `/health` and the integrity endpoints report both run IDs. The Copilot reports the run IDs its figures came from, and CSV exports carry both.

## 3. What the release contains

- **Part A (campus).**
  - The offline pipeline M0–M8 and its active run, served read-only.
  - The AHP decision engine is the single source of truth for priority. PM2.5 is never a criterion.
- **Part B (regional air quality).**
  - B1 drivers, B2 historical next-day warning evaluation, B3 PM2.5 deposition by planned trees, B4 fire and PM2.5 trends.
  - Integrated as regional context only; they never change the campus priority.
- **Scientific hardening.** Model selection uses training data only; splits are leakage-free; planting baselines obey the optimiser's constraints; B2 is a historical evaluation, never a forecast; B3 follows each plan's allocated trees.
- **Product (no redesign in this pass).**
  - Air Quality page (sections A–H).
  - Planting Optimizer with the fair comparison.
  - Models & Validation with B1–B4.
  - An Air Quality preview on the Overview.
  - Copilot with page context.
- **One tool registry for two clients.** The Copilot (Gemini) and the MCP server (`backend/app/mcp_server.py`, stdio) share 17 read-only tools:
  - `get_campus_overview`, `get_zone_rankings`, `get_zone_details`, `compare_zones`;
  - `get_vegetation_history`;
  - `get_air_quality_context`, `get_air_quality_drivers`, `get_fire_trend`, `get_smoke_warning`, `get_tree_air_benefit`;
  - `get_spatial_cell_details`, `get_cell_ml_profile`;
  - `get_scoring_methodology`, `get_project_methodology`;
  - `get_scenario_comparison`, `get_planting_plan`;
  - `get_ml_results`.

## 4. Copilot: checking every figure

`backend/app/ai/grounding.py` checks each figure in an answer, not just whether the number occurs somewhere. Tools return critical figures as structured facts: metric, entity, value, unit, run ID and source file. A figure in the answer is checked against the entity named in the same clause. The checker classifies these errors:

- **swapped:** the right number for the wrong entity or metric, for example persistence's F1 given for logistic regression, or an F1 given as an AUC;
- **contradicted:** a drifted or invented value;
- **wrong rounding;**
- **unit or sign errors,** for example µg/m² for µg/m³;
- **dates and years** not in the evidence;
- **unsupported figures;**
- **ambiguous family references:** "the greedy baseline" when the two greedy baselines differ;
- **overstated conclusions:** source apportionment, a live forecast, trees lowering ambient PM2.5.

When an answer has a problem, the agent asks the model for **one** bounded correction with tools off and re-checks it. If problems remain, it removes the offending statements and shows the deterministic server facts instead. The response carries a `verification` block:

- `status`: verified, corrected, suppressed or no figures;
- the problems found;
- the correction attempt;
- the run IDs.

The panel shows a short note under the answer. The facts table sends whole-number counts as integers, so the model writes "232 pairs".

**Tests:** 36 in `tests/test_grounding.py`, at least one per error kind. They also cover thousands separators (western and Indian), B3 ranges and the full agent flow with scripted Gemini responses:
- a correct answer needs no correction;
- swapped values get one correction and are re-checked;
- a figure still wrong after the correction is removed;
- a failed correction call still removes the bad figure;
- no correction when time is short.

**Live evidence (3 bounded requests on 4 Dec 2026, against the active run, model `gemini-3.5-flash-lite`):**

| Question | Tools | Result |
|---|---|---|
| How does the 100-tree plan compare with the greedy and random baselines under the same constraints, and how much PM2.5 could its trees deposit? | `get_planting_plan`, `get_tree_air_benefit` | **verified** (11 figures checked). Correct pairing: +8.9% vs greedy by priority, +14.6% vs greedy by benefit per tree, +191.5% vs random; B3 6.9 kg/yr (1.6–43.3), called a conditional dry-deposition estimate. |
| How did the historical next-day warning do against persistence on the Oct–Nov 2026 holdout? Can it tell me tomorrow's PM2.5? | `get_smoke_warning` | **corrected.** The first draft gave persistence's F1 (0.888) for logistic regression; the checker flagged it as swapped, the one correction fixed it (0.899), and the re-check passed. The answer declined the forecast request and called B2 a historical evaluation. It wrote "232.0 pairs": the integer fix above was made afterwards and is covered by a unit test, not by a further live request. |
| Have fewer crop fires meant cleaner Oct–Nov air in Punjab? | — | **Not answered:** Google returned HTTP 503 (high demand) for both the primary and the fallback model. The panel showed the retryable "provider unavailable" message. Not retried, to preserve quota. |

All other Copilot tests use scripted Gemini responses; CI never contacts Gemini.

## 5. API and application hardening

| Area | What is in place | Tests |
|---|---|---|
| Missing or incompatible artifacts | A missing or edited file or a foreign manifest gives HTTP 503 with the failing check named. Part B is refused on its own while Part A keeps working. B3 is withheld when it was built from another Part A run, while B1, B2 and B4 still serve. | `test_run_provenance.py`, `test_scientific_regression.py`, `test_hardening.py` |
| Run changes while running | The integrity result is cached against the run files' modification times, so a run replaced on disk is re-checked on the next request. | `test_security.py` |
| Concurrency | 32 parallel requests across 8 threads return identical results. Copilot runs are capped per client and in total. | `test_security.py`, `test_ai.py` |
| Stale responses | The planting and air-model hooks ignore a response that arrives after a newer request (out-of-order budgets). The budget buttons are disabled while a plan loads. | `usePlan.test.jsx` |
| B3 consistency | The same value in `/api/plan`, `/api/air/trees`, the Planting Optimizer, its CSV export, the Air Quality page, the Copilot tools and the MCP server, for every budget | `test_hardening.py`, `e2e/release.spec.js` |
| Unsafe Markdown | Copilot Markdown is rendered by the project's own safe renderer: no raw HTML, restricted links | `markdown.test.jsx`, `Copilot.test.jsx` |
| CSV injection | Cells starting with `= + - @`, tab or CR are neutralised; exports now include the allocated trees, B3 and both run IDs | `csv.test.js` |
| Path traversal | Figure names must match `^\d{2}_[a-z0-9_]+\.png$` and resolve inside the figures folder. Encoded `../`, backslashes, a null byte and double encoding return 404. | `test_security.py` |
| Size and rate limits | Copilot body at most 64,000 bytes; 12 requests per 60 s per client; tool-call, history and deadline caps | `test_ai.py` |
| Local-only guard | `LocalOnlyMiddleware` answers only requests addressed to `localhost`, `127.0.0.1` or `::1` (blocks DNS rebinding). It refuses state-changing requests whose `Origin` is not an allowed local origin, or that a browser marks as cross-site. CORS allows only the local dev and preview origins, without credentials. | `test_security.py` (23 tests) |
| Authentication | **None.** The guard and CORS are local safeguards, **not authentication**. Before any deployment beyond localhost, authentication in front of `/api/ai/*` (API key or OAuth), TLS and per-user rate limits are **mandatory**. The API stays bound to 127.0.0.1 for the demonstration. | — |

## 6. Tests

All counts are from this release state. A skipped test would be listed separately and never counted as a pass; none was skipped.

| Suite | Result |
|---|---|
| Backend pytest, 17 files (JUnit report) | **326 passed, 0 failed, 0 errors, 0 skipped** (8 min 42 s) |
| Frontend Vitest, 14 files | **151 passed**, 0 failed, 0 skipped |
| ESLint · production build | 0 problems · succeeded |
| Playwright: smoke 11, Copilot 5, axe WCAG 2.1 A/AA 3, release acceptance 2 | **21 passed**, 0 accessibility violations (last run before the final land-cover caveat fix, a wording change; not re-run after it) |
| `npm audit` (full and `--omit=dev`) | 0 vulnerabilities |
| `pip-audit` on `backend/requirements-lock.txt` | no known vulnerabilities in 73 packages |

Backend tests per file:

| File | Tests | File | Tests |
|---|---|---|---|
| `test_ai.py` | 62 | `test_ml.py` | 11 |
| `test_hardening.py` | 42 | `test_run_provenance.py` | 11 |
| `test_scientific_regression.py` | 38 | `test_air_api.py` | 10 |
| `test_grounding.py` | 36 | `test_engine.py` | 9 |
| `test_air_quality.py` | 34 | `test_air_data.py` | 6 |
| `test_security.py` | 23 | `test_ml_decision.py` | 6 |
| `test_api.py` | 21 | `test_ml_gee.py` | 6 |
| `test_mcp.py` | 5 | `test_air_models.py` | 3 |
| `test_ml_api.py` | 3 | | |

**Release end-to-end check** (`frontend/e2e/release.spec.js`):
- All 9 pages render from the active run with no console errors.
- For every planting budget, B3 low/central/high in `/api/plan` equals the Planting Optimizer, its CSV export and the Air Quality trees section.
- The Copilot and MCP side of the same check is the backend test `test_b3_is_identical_for_the_copilot_and_the_mcp_server`.

### Clean install

The release file set was copied to an empty folder. That is every file Git would commit; the copy had no `.env`, virtual environment, `node_modules`, `dist` or caches. The CI steps then ran there:

| Step | Result |
|---|---|
| New Python 3.13 virtual environment; `pip install -r requirements-dev.txt -r requirements-ml.txt -c requirements-lock.txt`; `pip check` | succeeded; `pip check`: no broken requirements |
| Integrity of the committed run | Part A `ok` `A-20261204T044447Z-7bb94a65f7`, Part B `ok` `B-20261204T044451Z-1ed51c75cc`, `b3_compatible` true |
| Scientific regression, hardening and provenance tests | **90 passed**, 0 failed, 0 skipped |
| All other backend tests (no Gemini key, Copilot disabled) | **235 passed**, 0 failed, 0 skipped (together 325, the same as the development environment) |
| `npm ci` (from `package-lock.json`, 272 packages), lint, Vitest, build | succeeded · 0 problems · 151 passed · succeeded |

A first clean run found one real defect: the Copilot cancel test addressed the app as `http://test`, which the new local-only guard correctly refused. The test now uses the TestClient's default host. The clean run above is the second, from a fresh copy.

These figures predate the final land-cover caveat fix, which added one test (the development environment then passed 326). On the final code, exported from Git into an empty folder, the clean environment passed the integrity check (both runs `ok`) and the **91** scientific regression, hardening and provenance tests, and a fresh `npm ci` passed lint, **151** Vitest tests and the build. GitHub CI runs the complete suite on the pull request.

### Continuous integration

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml):

- **Backend job.** Python 3.13; installs from the lock file; checks the integrity of the committed run; runs the scientific tests, then the rest.
- **Frontend job.** Node 24; runs `npm ci`, lint, Vitest and the build.
- **No secrets.** It defines and reads none; `GEMINI_API_KEY` is empty and the Copilot is disabled, so it cannot contact a paid model service. Permissions are read-only.
- **Validation.** The YAML was parsed locally with PyYAML (two jobs with six steps each; no `secrets.` reference), and every step ran successfully in the clean install above.
- **On GitHub** it runs on the pull request into `main` and on pushes to `main`; the run for this release is linked from the pull request.

## 7. Interface acceptance and screenshots

- **Visual review.** 9 pages × 6 widths (320, 390, 768, 1024, 1440, 1920 px) × light and dark themes = 108 views per pass, on the production build.
  - **Automated checks per view:** the applied theme, horizontal overflow, elements outside the viewport, console errors and failed requests.
  - **Manual review:** found three polish defects and, in the final screenshots, a stale land-cover caveat (section 9), all fixed. The final check on the released production build found nothing in 108 views.
- **Screenshots.** The 34 screenshots in `docs/screenshots/` were captured on 4 Dec 2026 from the final production build serving the active runs, at 1440 px and 390 px, in light and dark themes. Every one is now shown in the README, with an index giving its page, viewport, theme and what it shows. Copilot shots show the welcome state only (no question sent, no key visible).
- **Old screenshot removed.** `docs/screenshots/air-quality-tomorrow.png` (the old "Tomorrow" design) was referenced nowhere and has been deleted.
- **Figma: pending.** The design file has **not** been inspected. The public link needs a sign-in and the Figma connector needs an authorisation this session could not grant. No claim of design conformance is made.

## 8. Documentation

- [`README.md`](../README.md): updated with the active run identity, the run-identity rules, the method results of the active run, test totals, CI and the authentication requirement.
- [`RUN_ACTIVATION_2026-12-04.md`](RUN_ACTIVATION_2026-12-04.md): the activation record, including the rollback rehearsal.
- [`CAPSTONE_RESULTS_SUMMARY.md`](CAPSTONE_RESULTS_SUMMARY.md): every final metric, dataset count, algorithm, planting result, methodology correction and test result, for the end-semester report.
- [`FIELD_VERIFICATION_CHECKLIST.md`](FIELD_VERIFICATION_CHECKLIST.md): generated from the active run with the actual cell IDs, centroids and blank result columns. **No field observations have been made.** It has four lists:
  - the 9 sites of the default 200-tree plan;
  - 27 robust high-priority cells;
  - 30 cells with a significant NDVI decline;
  - 21 anomaly cells.

  The 13 cells that appear in more than one list are flagged to visit first.

## 9. Defects found and fixed in this pass

1. **Copilot number errors** (motivated by earlier live answers that swapped two baselines' gains and drifted 191.5% to 195.5%): claim-level checking, one correction and suppression (section 4).
2. **Integrity early return.** A manifest mismatch stopped the content checks, so an edited priority was reported only as a hash mismatch. All checks now run and every failure is named.
3. **Answer checker false alarms on live text.** The dot in "PM2.5" ended a clause, "200 km" was read as a claim, "top 40" was read as a value, and a year in the answer was not compared with the evidence. Each case is fixed and tested.
4. **Counts sent as decimals** ("232.0 pairs"): fixed at the source.
5. **Units.** Run artifacts write `ug/m3`; every surface now shows µg/m³. The saved files are unchanged.
6. **Out-of-order plan responses** could show a plan for the wrong budget. Late responses are now ignored, and the buttons are disabled while a plan loads.
7. **Visual polish:**
   - a comma splice in a model verdict;
   - crowded axis labels on narrow bar charts;
   - ASCII units in the B2 event definition.
8. **Clean-install defect:** the cancel test's host (section 6).
9. **Whitespace:** an extra blank line at the end of one new file.
10. **Stale land-cover caveat.** The Models page and `/api/ml/details` still said the land-cover model was "picked by macro-F1 on the same test points it is reported on", which described the superseded run. Both now take the caveat from the run's own selection record (the active run selects by training-only spatial cross-validation), and a regression test pins it. Found while reviewing the final screenshots.

## 10. Limitations and pending items

- **Mentor review of the AHP judgements is pending.** The weights are a team draft (consistency ratio 0.0038); no mentor approval has been recorded.
- **Field validation is pending.** The checklist is ready; no cell has been visited.
- **Figma** has not been inspected (section 7).
- **No authentication** on the API or the MCP server. Local use only; authentication, TLS and per-user rate limits are mandatory before any deployment.
- **B2** is a historical evaluation with observed next-day weather; live forecast skill is untested. No model is clearly better than persistence at the yes/no call.
- **M4:** on unseen blocks the absolute model is not significantly better than persistence, and for campus-relative NDVI persistence is significantly better.
- **M5:** logistic regression scores higher on the re-used test points (0.806) than the selected random forest. The map uses the Earth Engine random forest either way.
- **B1** fire share is a model sensitivity, not source apportionment; MODIS misses small and cloud-covered fires.
- **B3** is a conditional dry-deposition estimate with a wide range, not a change in ambient PM2.5.
- **The Copilot** can still phrase things imperfectly. Its figures are checked, but its interpretation is not reviewed, and it depends on Google's availability (one of three live requests met a 503).

## 11. Git and release preparation

- **Branch and remote.** Branch `feat/capstone-final-integration`. `origin` is `https://github.com/vijayshree-9646/greenpulse-Ai`. `origin/main` was fetched on 4 Dec 2026 and is `d80d24a`, the same commit as `HEAD`, so there are no upstream changes to reconcile. No pull, reset, checkout, clean or rebase was run.
- **Changes.** 135 modified files, 1 deleted file (the old screenshot) and 64 new files, in four commits on top of `d80d24a`. The earlier history, including the teammates' commits, is unchanged; nothing was force-pushed.
- **Checks.**
  - `git diff --check`: clean, and the new files were checked the same way.
  - Secret scan of every file that would be committed, the build output and the logs: no key, token or private key. The only key-like strings are the `.env.example` placeholder and a fake key in a test.
  - `.env` is git-ignored and untracked.
  - None of the 55 active run files is git-ignored.
- **The old repositories and archives were not modified.** That covers the older ZIP and checkout on the development machine.
- **Commits.** Approved by the project owner on 4 Dec 2026. The commit hashes, the pull request and its CI run are recorded in the pull request.
  - **Dependencies between commits.** Building each commit as its own tree found three; these pieces moved so that each commit is coherent:
    - `backend/app/main.py` enters commit 1 without the local-only guard; commit 2 adds the guard together with `security.py`.
    - Five Copilot and MCP tests use commit 2's code, so they are added in commit 2.
    - `backend/app/ai/methodology.py` (the Copilot's names for map layers and pages) is in commit 3, because a test requires it to match the frontend exactly. The Copilot test for the Planting Optimizer page context moves with it.
  - **What was tested.**
    - Every commit was checked before it was made: its tree matched the planned one, `git diff --check` was clean, and the scans found no secret, env file, virtual environment, `node_modules`, cache or file over 1 MB.
    - Commit 1 passed its backend tests on its own in the clean environment: **261 passed**, 0 failed, 0 skipped.
    - Commits 2 and 3 were not run on their own; the project owner stopped per-commit testing to save time.
    - The final state is the fully tested one.

| Commit | Contents |
|---|---|
| 1 `feat(ml): harden scientific validation and activate corrected model runs` | `backend/ml/`; `backend/data/ml/` (the active run); `backend/requirements-lock.txt`; the integrity, provenance, planting-evaluation, air and model-detail code in `backend/app/`; the scientific, hardening, provenance, air and engine tests; `docs/RUN_ACTIVATION_2026-12-04.md` and the superseded markers in `docs/2026-11-27-ml-phase2-results.md` |
| 2 `fix(copilot): strengthen evidence verification and local API security` | `backend/app/ai/` except `methodology.py`; `security.py`, `config.py`, `mcp_server.py` and the guard in `main.py`; the grounding, security and Copilot tests, `conftest.py`, and the five Copilot and MCP tests above |
| 3 `feat(ui): finalize environmental research and planning interface` | `frontend/`: the Air Quality, Planting Optimizer and Models sections, the Copilot verification note, the stale-response guards and export run IDs, and the unit and end-to-end tests, including `release.spec.js`; the Copilot's matching page and layer names (`methodology.py`) and their test |
| 4 `docs: finalize capstone documentation, screenshots and CI` | `README.md`, this report, the results summary and the field checklist; `docs/screenshots/` (34 captured, `air-quality-tomorrow.png` deleted); `.github/workflows/ci.yml` |

## 12. Running it locally

- **Backend:** `backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` → http://127.0.0.1:8000 (API docs at `/docs`, health and run IDs at `/health`).
- **Frontend (development):** `npm run dev` in `frontend` → http://127.0.0.1:5173.
- **Production preview:** `npm run build`, then `npx vite preview` → http://127.0.0.1:4173.
- **Reproduce the run:** see [`RUN_ACTIVATION_2026-12-04.md`](RUN_ACTIVATION_2026-12-04.md) for the commands. Compare the new manifests' run IDs with the IDs in section 1.
