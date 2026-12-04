<!-- ============================== HEADER ============================== -->
<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:064e3b,50:059669,100:84cc16&height=200&section=header&text=GreenPulse%20AI&fontSize=56&fontColor=ffffff&fontAlignY=36&desc=Campus-scale%20environmental%20intelligence&descAlignY=58&descSize=18" alt="GreenPulse AI banner" />
</p>

<p align="center">
  <b>Satellite heat, vegetation and land-cover data, validated models and an AHP-weighted decision engine that rank every 50 m cell of the campus by where greening helps most, plan where a given number of trees should go, and explain it all through a grounded Gemini AI Copilot and an MCP server over the same read-only data tools.</b><br/>
  Capstone project · Pilot site: Thapar Institute of Engineering &amp; Technology (TIET), Patiala, Punjab, India · 30.356° N, 76.367° E
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-MVP-059669?style=for-the-badge" alt="Status: MVP" />
  <img src="https://img.shields.io/badge/priority-AHP%20decision%20engine-65a30d?style=for-the-badge" alt="AHP decision engine" />
  <img src="https://img.shields.io/badge/AI%20Copilot-Google%20Gemini-1a73e8?style=for-the-badge" alt="AI Copilot: Google Gemini" />
  <img src="https://img.shields.io/badge/MCP-server-7c3aed?style=for-the-badge" alt="MCP server" />
  <img src="https://img.shields.io/badge/tests-326%20%2B%20151%20%2B%2021%20passing-0f766e?style=for-the-badge" alt="Tests passing: 326 backend, 151 frontend, 21 end-to-end" />
</p>

<p align="center">
  <a href="#-screenshots">Screenshots</a> •
  <a href="#-features">Features</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-fastapi-backend">FastAPI backend</a> •
  <a href="#-ai-copilot-gemini">AI Copilot</a> •
  <a href="#-mcp-server">MCP server</a> •
  <a href="#-getting-started">Getting started</a> •
  <a href="#-method">Method</a> •
  <a href="#-api-reference">API</a> •
  <a href="#-testing">Testing</a> •
  <a href="#-limitations">Limitations</a> •
  <a href="#-roadmap">Roadmap</a>
</p>

---

## 📸 Screenshots

Captured on **4 Dec 2026** with Playwright from the production build (`npm run build`, then `vite preview`) and the local API serving the active runs **`A-20261204T044447Z-7bb94a65f7`** (campus) and **`B-20261204T044451Z-1ed51c75cc`** (air quality): real backend data, no mocked answers, at 1440 px and 390 px in light and dark themes. Every model figure on these pages comes from those runs. The current-conditions values on the Air Quality page (section A) and the 24-hour PM2.5 tile are modelled regional estimates fetched at capture time and change hourly. The Copilot shots show its welcome state with the page context; no question was sent and no key appears. The full list is under [All 34 screenshots](#all-34-screenshots).

<p align="center">
  <img src="docs/screenshots/overview-light.png" alt="Overview: Central Zone is the highest-priority zone at 50.44, with key indicators and the zone ranking" width="100%" />
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/models-validation-light.png" alt="Models and Validation: the run at a glance and the section index" /><br/><sub><b>Models &amp; Validation · every model against its baseline</b></sub></td>
    <td width="50%"><img src="docs/screenshots/models-forecast.png" alt="Forecast section: model error against persistence and historical-mean baselines" /><br/><sub><b>Forecast · hindcast of 2025 vs persistence (a mixed result, shown as mixed)</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/models-landcover-dark.png" alt="Land-cover section in dark mode: the random forest is selected by training-only spatial cross-validation; the logistic-regression baseline scores highest on the test points (86.0% against 83.1%)" /><br/><sub><b>Land cover · chosen by training-only CV; the logistic baseline still scores highest (dark)</b></sub></td>
    <td><img src="docs/screenshots/planting-optimizer.png" alt="Planting Optimizer for 200 trees: 200 of 200 trees allocated, 9 sites, solver optimal, and the plan against baselines that obey the same constraints" /><br/><sub><b>Planning · Planting Optimizer (allocated vs requested, solver, fair baselines)</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/spatial-explorer-light.png" alt="Spatial Explorer with the 50 m cell priority layer and zone details" /><br/><sub><b>Spatial Explorer · 50 m cell priority, search, layers</b></sub></td>
    <td><img src="docs/screenshots/spatial-explorer-ndvi-dark.png" alt="Spatial Explorer NDVI layer in dark mode" /><br/><sub><b>Spatial Explorer · NDVI layer (dark)</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/vegetation-trends-seasonal.png" alt="Monthly NDVI and summer land surface temperature panels" /><br/><sub><b>Vegetation Trends · monthly NDVI and summer surface heat</b></sub></td>
    <td><img src="docs/screenshots/zone-comparison.png" alt="Zone Comparison with horizontal grouped criterion bars" /><br/><sub><b>Zone Comparison · criterion scores, priority split, NDVI history</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/scenario-lab.png" alt="Scenario Lab with the four AHP weight sliders" /><br/><sub><b>Planning · Scenario Lab (hypothetical weights)</b></sub></td>
    <td><img src="docs/screenshots/planting-fair-comparison.png" alt="The optimiser against greedy by priority and greedy by benefit per tree at every budget, under the same constraints" /><br/><sub><b>Planning · fair comparison across budgets</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/air-quality.png" alt="Air Quality section A: modelled PM2.5 and PM10 near campus with freshness, and the A-H section index" /><br/><sub><b>Air Quality · A · modelled regional context, not a criterion</b></sub></td>
    <td><img src="docs/screenshots/models-air.png" alt="Models and Validation: B1 to B4 answered as research questions, with the section index" /><br/><sub><b>Models &amp; Validation · B1–B4 as research questions</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/ai-copilot-map-dark.png" alt="AI Copilot panel open on the map with zone context" /><br/><sub><b>AI Copilot · page context (dark)</b></sub></td>
    <td><img src="docs/screenshots/insights.png" alt="Insights with traceable findings" /><br/><sub><b>Insights · each finding lists its source fields</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/overview-390.png" alt="Overview at 390 px" width="32%" /> <img src="docs/screenshots/spatial-explorer-390.png" alt="Spatial Explorer at 390 px" width="32%" /> <img src="docs/screenshots/models-390-dark.png" alt="Models and Validation at 390 px in dark mode" width="32%" /><br/><sub><b>Phone width (390 px)</b></sub></td>
    <td><img src="docs/screenshots/planting-390.png" alt="Planting Optimizer at 390 px" width="32%" /> <img src="docs/screenshots/scenario-lab-390-dark.png" alt="Scenario Lab at 390 px in dark mode" width="32%" /><br/><sub><b>Planning at 390 px · light and dark</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/air-quality-drivers.png" alt="Air Quality section C: fire-feature sensitivity 26% of modelled October-November PM2.5, PM2.5 by year with fire features at zero, and SHAP feature groups" /><br/><sub><b>Air Quality · C · drivers: fire-feature sensitivity (not apportionment)</b></sub></td>
    <td><img src="docs/screenshots/air-quality-fire-trend.png" alt="Air Quality section D: fires fell 58% since 2018-19 but observed October-November PM2.5 did not fall; small multiples with one unit per panel" /><br/><sub><b>Air Quality · D · fewer fires, but not cleaner air (2018–2026)</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/air-quality-season-dark.png" alt="Air Quality section E in dark mode: Patiala daily PM2.5 in the October-November 2026 holdout, observed against the model, the model with fire features at zero and CAMS" /><br/><sub><b>Air Quality · E · Patiala, 2026 holdout · dark mode</b></sub></td>
    <td><img src="docs/screenshots/air-quality-warning.png" alt="Air Quality section F: historical next-day exceedance evaluation with issue and target dates, outcomes by monitor and skill against persistence and CAMS" width="64%" /> <img src="docs/screenshots/air-quality-390-dark.png" alt="Air Quality fire trend at 390 px width in dark mode" width="33%" /><br/><sub><b>F · historical warning evaluation (not a forecast) · 390 px dark</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/air-quality-trees.png" alt="Air Quality section G: conditional PM2.5 deposition for the selected plan's allocated trees, low, central and high" /><br/><sub><b>Air Quality · G · trees and air for the selected plan (conditional estimate)</b></sub></td>
    <td><img src="docs/screenshots/planting-optimizer-dark.png" alt="Planting Optimizer in dark mode: trees by zone against the 40% cap and every site of the 200-tree plan" /><br/><sub><b>Planning · trees by zone and sites (dark)</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/overview-dark.png" alt="Overview in dark mode: Central Zone (Z03) ranks first at 50.44 of 100; key indicators and the zone ranking" /><br/><sub><b>Overview · dark theme</b></sub></td>
    <td><img src="docs/screenshots/vegetation-trends.png" alt="Vegetation Trends: Sentinel-2 mean NDVI of Central Zone 2018-2025, 0.292 to 0.288, stable" /><br/><sub><b>Vegetation Trends · Sentinel-2 NDVI per zone, baseline vs latest</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/spatial-explorer-dark.png" alt="Spatial Explorer in dark mode: 50 m cell priority layer and the Central Zone breakdown by criterion points" /><br/><sub><b>Spatial Explorer · cell priority with criterion points (dark)</b></sub></td>
    <td><img src="docs/screenshots/scenario-lab-dark.png" alt="Scenario Lab in dark mode: the official AHP weights reproduce the official ranking (top-40 overlap 40 of 40, Spearman 1.000)" /><br/><sub><b>Planning · Scenario Lab at the official weights (dark)</b></sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/models-validation-dark.png" alt="Models and Validation in dark mode: the run of 4 Dec 2026, key results and the section index" /><br/><sub><b>Models &amp; Validation · the run at a glance (dark)</b></sub></td>
    <td><img src="docs/screenshots/ai-copilot-compare.png" alt="AI Copilot panel on Zone Comparison with the context Comparing Z03, Z05 and starter questions" /><br/><sub><b>AI Copilot · Zone Comparison context and starter questions</b></sub></td>
  </tr>
</table>

<details>
<summary id="all-34-screenshots"><b>All 34 screenshots</b>: file, page, viewport and theme, and what each shows</summary>

| File | Page · section | Viewport · theme | What it shows |
|---|---|---|---|
| [`overview-light.png`](docs/screenshots/overview-light.png) | Overview | 1440 × 1000 · light | Top-priority zone (Central Zone, 50.44 / 100), key indicators, zone ranking with criterion points, decision-engine status |
| [`overview-dark.png`](docs/screenshots/overview-dark.png) | Overview | 1440 × 1000 · dark | The same page in the dark theme |
| [`overview-390.png`](docs/screenshots/overview-390.png) | Overview | 390 × 844 · light | Phone layout |
| [`spatial-explorer-light.png`](docs/screenshots/spatial-explorer-light.png) | Spatial Explorer | 1440 × 1250 · light | 50 m cell priority layer, layer groups, cell search and the selected zone's criterion points |
| [`spatial-explorer-dark.png`](docs/screenshots/spatial-explorer-dark.png) | Spatial Explorer | 1440 × 1250 · dark | The same map in the dark theme |
| [`spatial-explorer-ndvi-dark.png`](docs/screenshots/spatial-explorer-ndvi-dark.png) | Spatial Explorer · NDVI layer | 1440 × 1250 · dark | Sentinel-2 NDVI indicator layer |
| [`spatial-explorer-390.png`](docs/screenshots/spatial-explorer-390.png) | Spatial Explorer | 390 × 844 · light | Phone map with the grouped layer menu |
| [`vegetation-trends.png`](docs/screenshots/vegetation-trends.png) | Vegetation Trends | 1440 × 1100 · light | Sentinel-2 NDVI 2018–2025 for a zone: baseline, latest, change and trend status |
| [`vegetation-trends-seasonal.png`](docs/screenshots/vegetation-trends-seasonal.png) | Vegetation Trends · within the year | 1440 × 1000 · light | Monthly NDVI and April–June land surface temperature panels |
| [`air-quality.png`](docs/screenshots/air-quality.png) | Air Quality · A | 1440 × 1100 · light | Modelled PM2.5/PM10 near campus with freshness, and the A–H section index |
| [`air-quality-light.png`](docs/screenshots/air-quality-light.png) | Air Quality · A | 1440 × 1000 · light | The same section at a shorter viewport |
| [`air-quality-drivers.png`](docs/screenshots/air-quality-drivers.png) | Air Quality · C (B1) | 1440 × 1150 · light | Fire-feature sensitivity of Oct–Nov PM2.5 (not source apportionment) and SHAP feature groups |
| [`air-quality-fire-trend.png`](docs/screenshots/air-quality-fire-trend.png) | Air Quality · D (B4) | 1440 × 1150 · light | Fires and PM2.5 2018–2026 as small multiples, one unit per panel |
| [`air-quality-season-dark.png`](docs/screenshots/air-quality-season-dark.png) | Air Quality · E | 1440 × 1150 · dark | Patiala daily PM2.5 in the Oct–Nov 2026 holdout: observed, model, model with fire features at zero, CAMS |
| [`air-quality-warning.png`](docs/screenshots/air-quality-warning.png) | Air Quality · F (B2) | 1440 × 1150 · light | Historical next-day exceedance evaluation: 232 holdout pairs, outcomes by monitor, skill against persistence and CAMS |
| [`air-quality-trees.png`](docs/screenshots/air-quality-trees.png) | Air Quality · G (B3) | 1440 × 1000 · light | Conditional PM2.5 deposition for the selected plan's allocated trees (low / central / high) |
| [`air-quality-390-dark.png`](docs/screenshots/air-quality-390-dark.png) | Air Quality · D | 390 × 844 · dark | Fire trend at phone width |
| [`zone-comparison.png`](docs/screenshots/zone-comparison.png) | Zone Comparison | 1440 × 1000 · light | Criterion scores as grouped bars, priority split and NDVI history |
| [`scenario-lab.png`](docs/screenshots/scenario-lab.png) | Planning · Scenario Lab | 1440 × 1000 · light | The four AHP weight sliders and the hypothetical against the official ranking |
| [`scenario-lab-dark.png`](docs/screenshots/scenario-lab-dark.png) | Planning · Scenario Lab | 1440 × 1000 · dark | At the official weights the scenario reproduces the official ranking (40 of 40, Spearman 1.000) |
| [`scenario-lab-390-dark.png`](docs/screenshots/scenario-lab-390-dark.png) | Planning · Scenario Lab | 390 × 844 · dark | Phone layout |
| [`planting-optimizer.png`](docs/screenshots/planting-optimizer.png) | Planning · Planting Optimizer | 1440 × 1150 · light | 200-tree plan: 200 of 200 allocated, 9 sites, solver optimal, gains against constrained baselines |
| [`planting-optimizer-dark.png`](docs/screenshots/planting-optimizer-dark.png) | Planning · Planting Optimizer | 1440 × 1150 · dark | Trees by zone against the 40% cap, and every site of the plan |
| [`planting-fair-comparison.png`](docs/screenshots/planting-fair-comparison.png) | Planning · Planting Optimizer · budgets | 1440 × 1000 · light | Optimiser against greedy by priority and greedy by benefit per tree at every budget, same constraints |
| [`planting-390.png`](docs/screenshots/planting-390.png) | Planning · Planting Optimizer | 390 × 844 · light | Phone layout |
| [`models-validation-light.png`](docs/screenshots/models-validation-light.png) | Models & Validation · 00 | 1440 × 1100 · light | The run of 4 Dec 2026 at a glance and the section index |
| [`models-validation-dark.png`](docs/screenshots/models-validation-dark.png) | Models & Validation · 00 | 1440 × 1100 · dark | The same in the dark theme |
| [`models-forecast.png`](docs/screenshots/models-forecast.png) | Models & Validation · 03 Forecast | 1440 × 1100 · light | 2025 hindcast against persistence and the historical mean (a mixed result) |
| [`models-landcover-dark.png`](docs/screenshots/models-landcover-dark.png) | Models & Validation · 06 Land cover | 1440 × 1100 · dark | Random forest chosen by training-only spatial CV; the logistic baseline scores highest on the test points; both global products score lower |
| [`models-air.png`](docs/screenshots/models-air.png) | Models & Validation · 10 B1 | 1440 × 1100 · light | B1–B4 written as research questions |
| [`models-390-dark.png`](docs/screenshots/models-390-dark.png) | Models & Validation | 390 × 844 · dark | Phone layout |
| [`insights.png`](docs/screenshots/insights.png) | Insights | 1440 × 1100 · light | Traceable findings, each with its source fields |
| [`ai-copilot-map-dark.png`](docs/screenshots/ai-copilot-map-dark.png) | AI Copilot on Spatial Explorer (zone Z05) | 1440 × 1000 · dark | Welcome state with the page context |
| [`ai-copilot-compare.png`](docs/screenshots/ai-copilot-compare.png) | AI Copilot on Zone Comparison | 1440 × 1000 · light | Context "Comparing Z03, Z05" and starter questions |

The interface itself was checked separately at 320, 390, 768, 1024, 1440 and 1920 px in both themes (see [Testing](#-testing)).
</details>

---

## 🌱 Overview

GreenPulse AI answers five practical questions for campus planners:

| # | Question | Signal used |
|:-:|---|---|
| 1 | Where is the campus hottest in summer? | Landsat land surface temperature, April–June 2014–2025 |
| 2 | Where is vegetation weak, and where is it really declining? | Sentinel-2 NDVI 2018–2025; monthly seasonal-Kendall trend test with Sen's slope |
| 3 | Where is the ground built-up or paved? | NDBI (built-up index) and a campus land-cover classifier |
| 4 | **Which 50 m cells, and which zones, should be greened first, and why?** | AHP-weighted cell priority from four criteria, with robustness checks |
| 5 | **Where should a given number of trees go?** | Planting optimiser (mixed-integer programme) using the measured cooling effect of greening |
| 6 | Why is the air so bad in October–November, and have fewer crop fires helped? | Daily PM2.5 at reference monitors (CPCB, OpenAQ) 2018–2026 with NASA FIRMS fires and ERA5 weather: 18,564 station-days at 25 monitors assembled, 17,666 at 24 used for modelling. Regional context only; never part of the priority |

The campus was outlined in Google Earth Engine and split into **5 analysis zones** and **447 mapped 50 m × 50 m cells**, of which **403 are scored** (fragments under 1,000 m² are mapped but not scored). Every priority shows its four criterion scores, the AHP weights and the weighted points.

> [!NOTE]
> An early rule-based prototype score was replaced by the AHP-weighted ML engine (Dec 2026).
>
> The models are trained and validated offline (`backend/ml`, modules M0–M8); the API only reads their saved outputs. Modelled PM2.5/PM10 near campus and the air-quality models (B1–B4, `python -m ml.air_models`) are shown as regional context and **do not affect the priority**. No campus sensor, drone workflow or plant-species module is implemented. Guided Insights is a fixed, rule-based assistant; the optional [AI Copilot](#-ai-copilot-gemini) uses Google Gemini only to explain figures that read-only server tools return.

---

## ✨ Features

| Area | What you can do |
|---|---|
| **Overview** | Key indicators (area, green cover, NDVI, scored cells, top zone, highest-priority cell, 24-h PM2.5 as context), the zone ranking with stacked criterion points, the highest-priority 50 m cells with their robustness, decision-engine and data status, and quick insights. |
| **Spatial Explorer** | Leaflet map of the 5 zones and 447 cells. Find any zone or cell by ID or name; if the OpenStreetMap basemap cannot load, the cell and zone layers stay usable and a notice says so. On phones the layer chips become one grouped menu so the map stays near the top. Default layer: **50 m cell priority**. Decision-engine and model layers (zone priority = mean cell priority, robustness, planting plan, summer heat, annual trend, monthly trend, clusters, anomalies) and indicator layers (NDVI, green cover, tree cover, NDVI change, built-up, NDBI, plantable potential, NDWI). Clicking a cell shows its full model profile (priority and rank, criterion points with raw values, robustness, trend, heat, cluster, anomaly, plan, TOPSIS rank); clicking a zone shows its mean priority and criteria. Zone ranking table with zone and cell CSV exports. |
| **Vegetation Trends** | Sentinel-2 zone or 50 m cell series (October–December composites) and a separate Landsat context series; NDVI or green cover; baseline vs latest, absolute and relative change, improving/declining/stable status with the threshold shown; CSV export. **Within the year:** monthly Sentinel-2 NDVI 2019–2025 with its seasonal-Kendall result and a typical-year profile, and April–June Landsat land surface temperature since 2014, for the campus, a zone or a cell. |
| **Air Quality** | Eight lettered sections with a sticky index. **A · Current conditions:** modelled PM2.5/PM10 near campus (Open-Meteo / CAMS regional estimate) with 24H/48H/7D history, refresh and honest freshness. **B · Monitoring network:** the monitors used for modelling, their source and coverage. **C · Drivers (B1):** holdout error against the station-month average, ridge and CAMS; the fire-feature sensitivity of October–November PM2.5 (a model sensitivity, not source apportionment) and SHAP feature groups. **D · Burning-season research (B4):** fires and PM2.5 2018–2026 as small multiples (one unit per panel, no second axis), station-local or unique regional fire counts, trend tests and a fixed-window table. **E · Station evaluation:** observed, model, model with fire features at zero and CAMS for one CPCB monitor in the October–November 2026 holdout. **F · Historical warning (B2):** next-day exceedance probabilities with explicit issue and target dates; hits, misses, false alarms and correct negatives; precision, recall, false-alarm ratio, F1, ROC-AUC and Brier against persistence, climatology and CAMS. A historical evaluation, not a live forecast. **G · Trees and air (B3):** conditional PM2.5 deposition for the selected plan's allocated trees (low / central / high), sharing the tree budget with the Planting Optimizer. **H · Validation:** the Part B integrity status, error tables, limits and data sources. Context only; it never changes the priority. |
| **Zone Comparison** | Compare 2–3 zones on mean priority, cells in the top 40, the four criterion scores and descriptive indicators (each labelled with its source), with spreads, zero-based horizontal grouped criterion bars with a table view, criterion-point stacks, Sentinel-2 NDVI history, a deterministic interpretation and CSV export. |
| **Planning · Scenario Lab** | Hypothetical weights: four AHP weight sliders (normalised to 100%), recomputed in the browser over the 403 scored cells — cell ranks, zone means, top-40 overlap and Spearman rank correlation against the official ranking. Labelled "hypothetical scenario" and never changes the official ranking. |
| **Planning · Planting Optimizer** | Choose 50 / 100 / 200 / 500 / 1,000 trees and see the precomputed MILP plan: allocated against requested trees, solver and status, sites, modelled change in summer surface temperature, trees by zone against the 40% zone cap and every site. The plan is compared with baselines that obey the same constraints (greedy by priority, greedy by benefit per tree, random sites), each re-checked by an independent feasibility validator; the run's original unconstrained greedy is shown only as a labelled reference, because its plans break the zone cap. A trees-and-air panel gives the plan's conditional PM2.5 deposition (B3). Show the plan on the map or export it as CSV. |
| **Models & Validation** | The flagship page. A sticky section index (overview, provenance, trends, forecast, clusters, anomalies, land cover, heat, decision engine, planting optimiser, B1 drivers, B4 fire trend, B2 historical warning, B3 trees, figures). Each section states its question, key figures, horizontal bar charts against baselines with units, sources and a table view, a verdict written from the data (including negative and mixed results), caveats and the saved figures. **Provenance** shows the integrity checks the API runs on the saved run and the SHA-256 fingerprints of its inputs. |
| **Insights** | Traceable insights (each lists its source fields), the rule-based Guided Insights assistant (fixed questions; out-of-scope questions such as species choice or air-quality forecasts get an explicit "Not answered"), the full method, data sources, interpretation limits, future scope, and exports. |
| **AI Copilot** | Floating "Ask Copilot" button and chat panel (Google Gemini). Knows the current page, selected zone or cell, map layer, trend settings, compared zones, hypothetical Scenario Lab weights, the planting budget (Planting Optimizer and Air Quality), the open section on Models & Validation and Air Quality, the selected monitor and chart range, and which saved runs are active; answers through 17 read-only data tools; shows real tool progress, source chips, key figures and tables built from server data, flags figures it could not match to the evidence, shows which model answered, and suggests follow-ups. Stop, retry, new chat and clear chat; can be switched off in Settings. |
| **MCP server** | The same 17 read-only tools exposed over the Model Context Protocol (stdio), for Claude Desktop, Claude Code, MCP Inspector or any MCP-compatible agent. |
| **Exports & report** | Zone ranking, cell priority and planting-plan CSVs (with method, AHP weights and consistency ratio), comparison/trend/scenario CSVs, an analysis snapshot JSON, and a print-friendly report page. CSVs carry source, unit and date metadata and are protected against spreadsheet formula injection. |
| **Theme & settings** | Light / Dark / System theme with a one-click header switch, applied before first paint and persisted locally; reduced-motion, background-refresh, map scroll-zoom and AI Copilot preferences; reset. |
| **Guided demo** | An optional five-step, non-blocking tour (Next / Back / Skip / Finish). It never starts by itself; once finished, the overview offers "Replay guided demo", and focus returns to where it was. |

---

## 🛠️ Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 6, plain CSS with design tokens (a "field atlas" design: warm paper and forest ink, hairline rules, numbered sections), self-hosted variable fonts: Inter (text), Fraunces (display), JetBrains Mono (figures) |
| Maps | Leaflet, React Leaflet (OpenStreetMap tiles; darkened with a CSS filter in dark mode) |
| Charts | Recharts |
| Motion & icons | CSS transitions and keyframes (switched off under reduced motion), Lucide |
| Backend | FastAPI (one app: core routes and three routers, local-only middleware), Uvicorn, Pydantic, pandas, NumPy, Requests |
| Models (offline, `backend/ml`) | scikit-learn, SciPy (HiGHS MILP), statsmodels-style trend tests, optional XGBoost + SHAP (Colab); outputs saved to `backend/data/ml` |
| Earth observation | Google Earth Engine exports (Sentinel-2, Landsat, Dynamic World) |
| Air quality | Open-Meteo Air Quality API (CAMS) |
| AI Copilot | Google Gemini through the official `google-genai` SDK (backend only, native function calling run by the server), `python-dotenv` |
| MCP | Official Python MCP SDK (`mcp`), stdio transport |
| Tests | pytest + FastAPI TestClient + MCP client; Vitest + Testing Library; Playwright + axe-core |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph EO["🛰️ Offline: Google Earth Engine"]
        S2["Sentinel-2<br/>NDVI 2018–2025, monthly"]
        LS["Landsat<br/>NDVI + summer LST"]
        LC["Land-cover<br/>training points"]
        GRID["50 m grid<br/>447 cells"]
    end

    subgraph RAW["📁 backend/data/raw (CSV)"]
        CSV[("Campus, zone,<br/>history and cell CSVs")]
    end

    subgraph ML["🧠 Offline: backend/ml (M0–M8)"]
        MODELS["Trends · clusters · anomalies ·<br/>forecast · land cover · heat island"]
        DEC["M8 decision engine<br/>AHP priority · robustness · planting MILP"]
    end

    OUT[("📊 backend/data/ml<br/>cell_priority, plans, summaries, figures")]
    OM["🌐 Open-Meteo<br/>Air Quality API"]
    GEM["✨ Google Gemini API"]

    subgraph BE["⚙️ FastAPI backend"]
        DL["data_loader.py<br/>load and sanitise CSVs"]
        INTG["integrity.py<br/>checks the saved run"]
        ENG["engine.py · ml_details.py · planting_eval.py<br/>reads the saved run, re-checks the plans"]
        SP["spatial.py<br/>cells → GeoJSON"]
        EA["external_apis.py<br/>PM fetch, validation, cache"]
        API["main.py<br/>REST endpoints"]
        AIR["air.py · air_integrity.py<br/>reads and checks the air-quality models"]
        TOOLS["ai/tools.py<br/>17 read-only tools"]
        AGENT["ai/agent.py<br/>Gemini function calling"]
        MCPS["mcp_server.py<br/>MCP (stdio)"]
    end

    subgraph FE["🖥️ React + Vite frontend"]
        UI["Overview · Spatial Explorer · Trends · Air Quality · Comparison ·<br/>Planning (Scenario Lab, Planting Optimizer) · Models &amp; Validation · Insights"]
        COP["AI Copilot panel"]
        GEO[("public/thapar_zones.geojson")]
    end

    EXT["🔌 MCP clients<br/>Claude Desktop · Claude Code · Inspector"]

    S2 & LS & LC & GRID --> CSV --> MODELS --> DEC --> OUT
    CSV --> DL --> SP
    OUT --> INTG --> ENG
    OUT --> AIR
    OM <--> EA
    ENG & SP & EA & AIR --> API -- JSON --> UI
    ENG & SP & EA & AIR --> TOOLS
    COP -- "/api/ai/chat" --> AGENT <--> GEM
    AGENT --> TOOLS
    EXT <-- "JSON-RPC over stdio" --> MCPS --> TOOLS
    GEO --> UI
```

**Diagrams in this README:**
- the system above;
- [FastAPI backend modules](#backend-modules) and the [request lifecycle](#request-lifecycle);
- [saved-run integrity](#saved-model-run-provenance-and-integrity) and the [model pipelines](#model-pipelines);
- the [frontend](#frontend), [navigation](#navigation) and [air-quality refresh](#air-quality-refresh);
- the [Copilot](#-ai-copilot-gemini), the [MCP server](#-mcp-server) and the [decision method](#-method);
- [how the pieces run locally](#how-the-pieces-run-locally) and [continuous integration](#continuous-integration).

### Saved model run: provenance and integrity

The API never trains a model. Before it serves the saved run, `app/integrity.py` checks it, and a mixed or edited run is refused rather than shown:

```mermaid
flowchart TB
    RAW["backend/data/raw<br/>Earth Engine CSV exports"] --> RUN["python -m ml run<br/>M0 audit … M8 decision engine"]
    CFG["ml/decision_config.json<br/>AHP judgements (team draft)"] --> RUN
    RUN --> ART[("backend/data/ml<br/>tables · summaries · figures<br/>run_manifest.json (SHA-256 of every output, run ID)")]
    ART --> INT{"integrity.report()<br/>18 checks incl. the manifest"}
    INT -- "ok / warning / info" --> SERVE["engine.py · ml_results.py<br/>ml_details.py · trends_series.py"]
    INT -- "error: mixed or edited run" --> REFUSE["HTTP 503 with the reason<br/>(no ranking is shown)"]
    SERVE --> API["/api/priority · /api/plan · /api/ml/* · /api/trends/*"]
    INT --> HEALTH["/health → ml_integrity · /api/ml/integrity"]
    API --> UI["Models &amp; Validation · Planting Optimizer · map layers · Copilot tools"]
```

The checks: cell IDs are unique; scores are finite and within 0–100; each priority equals the saved AHP weights × criterion scores; the AHP consistency ratio is below 0.10; each zone priority equals the area-weighted mean of its cells; the scored cells are exactly the cells the audit included; every per-cell table joins one row per scored cell; plans respect the budget, site space, minimum site size and zone cap; and the recorded SHA-256 of each input still matches the file on disk.

**Run identity.** Each pipeline run writes a manifest: `run_manifest.json` (Part A) and `air_run_manifest.json` (Part B). It holds the SHA-256 of every output and figure, the fingerprint of the pipeline code (`backend/ml/*.py`), the input hashes and library versions, and a run ID of the form `A-<UTC time>-<hash>`. Text files are hashed with LF line endings, so a Git checkout with CRLF conversion hashes the same. The API refuses a run whose outputs differ from its manifest (edited by hand or mixed with another run), reports both run IDs on `/health`, and withholds B3 when the Part B run was built from a different Part A run, while B1, B2 and B4 stay available.

**Active run** (since 4 Dec 2026): Part A `A-20261204T044447Z-7bb94a65f7`, Part B `B-20261204T044451Z-1ed51c75cc`. It replaced the 3 Dec 2026 run after 30 acceptance checks. The ranking, priorities, plans and maps are unchanged. The corrected results are the B2 split, the land-cover selection, the forecast spatial holdout and one B1 baseline. The comparison and the evidence are in [`docs/RUN_ACTIVATION_2026-12-04.md`](docs/RUN_ACTIVATION_2026-12-04.md). Every final metric, dataset count and test result of this run is collected in [`docs/CAPSTONE_RESULTS_SUMMARY.md`](docs/CAPSTONE_RESULTS_SUMMARY.md), and the release record is [`docs/FINAL_CAPSTONE_INTEGRATION_REPORT.md`](docs/FINAL_CAPSTONE_INTEGRATION_REPORT.md).

### Model pipelines

Both pipelines run offline from `backend/` with fixed random seeds and write only to `backend/data/ml/`. Part B is linked to the Part A run it was built from, so the API can refuse a mismatched pair:

```mermaid
flowchart TB
    subgraph A["Part A · python -m ml run (campus, 50 m cells)"]
        M0["M0 audit<br/>scored cells, gaps, campus-wide shifts"]
        M0 --> M1["M1 trends<br/>Mann-Kendall · seasonal Kendall · Sen"]
        M0 --> M2["M2 clusters<br/>K-Means"]
        M0 --> M3["M3 anomalies<br/>Isolation Forest"]
        M0 --> M4["M4 NDVI forecast<br/>vs persistence"]
        GEE["M5 land cover · M6 heat<br/>Earth Engine exports, ml/gee_models.py"]
        M1 -- "confirmed decline" --> M8["M8 decision engine<br/>AHP · robustness · TOPSIS<br/>planting MILP + constraint-matched baselines"]
        GEE -- "plantable space · summer heat, cooling" --> M8
    end
    subgraph B["Part B · python -m ml.air_models (regional air)"]
        AD["ml/air_data.py<br/>CPCB + OpenAQ monitors · FIRMS fires<br/>ERA5 weather · CAMS → air_dataset.csv"]
        AD --> B1["B1 drivers of PM2.5"]
        AD --> B2["B2 historical next-day warning"]
        AD --> B4["B4 fires vs air, 2018–2026"]
        B3["B3 PM2.5 deposition<br/>ml/air_benefit.py"]
    end
    A --> MA[("run_manifest.json<br/>run ID A-…")]
    M8 -- "allocated trees of each plan" --> B3
    MA -- "Part A run ID recorded in Part B" --> B
    B --> MB[("air_run_manifest.json<br/>run ID B-…")]
    MA & MB --> API["FastAPI: integrity.py · air_integrity.py<br/>then the routes"]
```

### Frontend

```mermaid
flowchart TB
    MAIN["main.jsx"] --> PROV["ThemeProvider · PreferencesProvider"] --> APP["App.jsx<br/>hash routing (useHashRoute), selection, comparison and scenario state"]
    APP --> CP["CopilotProvider<br/>conversation and page context"]
    APP --> VIEWS["Views: Overview, then lazily loaded Spatial Explorer · Trends · Air Quality<br/>Comparison · Scenario Lab · Planting Optimizer · Models · Insights · Report"]
    APP --> HOOKS["hooks: useDashboardData · usePlan · useFairComparison<br/>useAirSummary · useAirModels · useNow · useOnlineStatus"]
    VIEWS --> HOOKS
    VIEWS --> LIB["lib/: formatting, priority and scenario maths,<br/>CSV export, safe Markdown"]
    HOOKS --> API["api.js<br/>timeouts and abort · VITE_API_BASE_URL"]
    CP --> API
    API -- "HTTP JSON" --> BE["FastAPI backend<br/>127.0.0.1:8000"]
```

The browser calls the API directly (there is no proxy), so the API's CORS list names the local frontend origins.

### Navigation

```mermaid
flowchart LR
    NAV["Primary navigation<br/>(two levels)"] --> OV["Overview<br/>#/overview"]
    NAV --> MAP["Spatial Explorer<br/>#/map"]
    NAV --> TR["Vegetation Trends<br/>#/trends"]
    NAV --> AQ["Air Quality<br/>#/air-quality"]
    NAV --> CMP["Zone Comparison<br/>#/compare"]
    NAV --> PLAN["Planning ▾"]
    PLAN --> SL["Scenario Lab<br/>#/scenario"]
    PLAN --> PO["Planting Optimizer<br/>#/planting"]
    NAV --> MV["Models &amp; Validation<br/>#/models"]
    NAV --> INS["Insights<br/>#/insights"]
```

Below 1024 px the primary navigation moves into a drawer; the Planning sub-navigation stays visible on its two pages.

### Air-quality refresh

Modelled PM is context only, so a refresh updates the air-quality figures and never the ranking:

```mermaid
sequenceDiagram
    autonumber
    participant UI as React app
    participant API as FastAPI
    participant C as Local cache (10 min)
    participant OM as Open-Meteo

    UI->>API: GET /dashboard on first load (engine, summary, history)
    UI->>API: GET /api/spatial/cells, /api/plan?trees=N, /zones/landsat-history (independent)
    loop Manual refresh, or every ~12 min while the tab is visible and online
        UI->>API: GET /api/environment/current[?refresh=true]
        API->>C: Cache younger than 10 min?
        alt Fresh cache
            C-->>API: provider data  →  freshness "cached"
        else Expired / forced
            API->>OM: hourly pm10, pm2_5
            alt Provider OK
                OM-->>API: data → validated → cache  →  "live"
            else Provider down
                C-->>API: last good data  →  "cached" or "stale" (or "unavailable")
            end
        end
        API-->>UI: environment (priority unchanged)
    end
```

The frontend shares one in-flight refresh between callers, ignores responses older than the data already displayed, aborts requests on unmount, keeps the last good data visible when a refresh fails, and pauses background refresh when the tab is hidden or offline.

### Project structure

```text
GreenPulse-AI/
├── backend/
│   ├── app/                 # FastAPI: main (app, core routes), security, config, schemas; routers ml_routes, air_routes;
│   │                        #   services engine, integrity, planting_eval, ml_results, ml_details, trends_series, air,
│   │                        #   air_integrity, spatial, data_loader, external_apis
│   │   ├── ai/              # Copilot: settings, provider, tools, context, prompts, agent, grounding, verify, methodology, runs, routes
│   │   └── mcp_server.py    # MCP server over the same tool registry
│   ├── mcp_server.py        # MCP launcher usable from any working directory
│   ├── .env.example         # Copilot settings template (copy to .env, which is git-ignored)
│   ├── ml/                  # offline pipelines: M0–M8 (python -m ml run), B1–B4 (python -m ml.air_models)
│   ├── data/raw/            # Earth Engine and OpenAQ CSV exports (committed)
│   ├── data/ml/             # saved model outputs and figures read by the API (committed)
│   ├── data/processed/      # Runtime outputs and cache (git-ignored)
│   ├── tests/               # pytest suite incl. scientific regression tests (no live network or Gemini calls)
│   └── requirements*.txt    # runtime, development, ML pipeline, and the lock file CI installs against
├── frontend/
│   ├── public/              # thapar_zones.geojson, favicon
│   ├── src/
│   │   ├── App.jsx          # routing, selection, comparison/scenario state
│   │   ├── api.js           # API client with timeouts and abort
│   │   ├── context/         # theme, preferences and the Copilot conversation
│   │   ├── hooks/           # data loading/refresh, hash routing, focus trap
│   │   ├── lib/             # formatting, priority and scenario maths, insights, assistant, Copilot context, safe Markdown, CSV
│   │   ├── components/      # views (models/, planning/, map/, trends/ …), charts, the Copilot and shared UI
│   │   └── styles/          # tokens.css (design tokens), app.css, atlas.css (design language), ml.css, copilot.css
│   ├── e2e/                 # Playwright workflow, Copilot and accessibility tests
│   └── package.json
├── gee/                     # Earth Engine export scripts
├── notebooks/               # Colab notebook for the model pipeline
├── .github/workflows/ci.yml # CI: backend and frontend jobs
├── docs/                    # Project context, model results, plans and screenshots/
└── README.md
```

---

## ⚙️ FastAPI backend

The backend is one FastAPI application, [`backend/app/main.py`](backend/app/main.py), served by Uvicorn on `127.0.0.1:8000`.

- **No database and no training.** It reads the Earth Engine CSV exports in `backend/data/raw/` and the saved model runs in `backend/data/ml/`, checks the runs before serving them, and returns JSON.
- **40 endpoints in four groups:** the core routes in `main.py` and three routers (`/api/ml`, `/api/air`, `/api/ai`). Every data endpoint is a read-only `GET`; only the Copilot uses `POST`.
- **Outbound calls:** Open-Meteo for current air quality (cached for 10 minutes in `backend/data/processed/`) and, only when the Copilot is enabled, Google Gemini.
- **Interactive documentation:** while the backend runs, FastAPI's Swagger UI is at `http://127.0.0.1:8000/docs` and the OpenAPI schema at `/openapi.json`. Every endpoint is listed in the [API reference](#-api-reference).

### Backend modules

```mermaid
flowchart TB
    WEB["React app<br/>127.0.0.1:5173 (dev) · :4173 (preview)"]
    MCPC["MCP clients"] -- "JSON-RPC over stdio" --> MCPS["app/mcp_server.py<br/>separate process"]

    subgraph APP["FastAPI app · app/main.py · Uvicorn on 127.0.0.1:8000"]
        MW["Middleware, outermost first<br/>LocalOnlyMiddleware → CORS → 64 kB body limit on /api/ai/"]
        ROUTES["Routes · 40 endpoints<br/>main.py (21): health, dashboard, zones, priority, plans, trends, spatial, environment<br/>ml_routes.py (8): /api/ml/* · air_routes.py (7): /api/air/* · ai/routes.py (4): /api/ai/*"]
        ENG["engine · planting_eval<br/>ml_results · ml_details<br/>trends_series"]
        AIRS["air<br/>B1–B4, B3 per plan"]
        SPA["spatial · data_loader<br/>external_apis"]
        COP["ai/agent · grounding · verify<br/>ai/tools: 17 read-only tools"]
        CHECKS["Integrity, cached by file modification times<br/>integrity.py: Part A, 18 checks · air_integrity.py: Part B, 14 checks"]
        MW --> ROUTES
        ROUTES --> ENG & AIRS & SPA & COP
        ENG & AIRS --> CHECKS
    end

    WEB -- "HTTP JSON" --> MW
    MCPS --> COP
    COP -- "tools call the services" --> ENG
    CHECKS --> RUN[("backend/data/ml<br/>saved runs + manifests")]
    SPA --> RAW[("backend/data/raw<br/>CSV exports")]
    SPA <--> OM["Open-Meteo<br/>cache in data/processed"]
    COP <--> GEM["Google Gemini"]
```

| Module | Prefix | Endpoints | Serves |
|---|---|:-:|---|
| `app/main.py` | `/`, `/zones`, `/aqi`, `/api/…` | 21 | Status and health, the dashboard bundle, raw zone datasets, priority, plans and the fair comparison, method, trends, spatial cells, current air quality |
| `app/ml_routes.py` | `/api/ml` | 8 | Model cards, per-module details, integrity, per-cell results, saved plans, figures |
| `app/air_routes.py` | `/api/air` | 7 | Air-quality models B1–B4, monitors, the unseen 2026 season, the historical warning, trees (B3), Part B integrity |
| `app/ai/routes.py` | `/api/ai` | 4 | Copilot status, chat, progress and cancel |

### Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser (React app)
    participant G as LocalOnlyMiddleware
    participant C as CORS
    participant H as Route handler
    participant S as Service (engine, ml_results, air …)
    participant I as Integrity report (cached)

    B->>G: GET /api/priority/zones
    alt Host is not localhost, 127.0.0.1 or ::1
        G-->>B: 400 (blocks DNS rebinding)
    else POST from a page that is not a configured frontend origin
        G-->>B: 403
    else allowed
        G->>C: request
        C->>H: request (the response may be read only by the local frontend origins)
        H->>H: validate path and query parameters (422 if invalid)
        H->>S: call the service
        S->>I: is the saved run servable?
        I-->>S: report, re-checked only when a file changes
        alt run servable
            S-->>H: data from the saved run
            H-->>B: 200 JSON
        else mixed, edited or missing run
            S-->>H: EngineUnavailable
            H-->>B: 503 with the failing check
        end
    end
```

| Status | When |
|:-:|---|
| `400` | The `Host` header is not `localhost`, `127.0.0.1` or `::1` |
| `403` | A state-changing request (`POST`) from a web page that is not one of the configured frontend origins |
| `404` | An unknown cell, zone, monitor or figure, or a tree budget without a precomputed plan |
| `413` | A Copilot request body over 64 kB |
| `422` | An invalid path or query parameter |
| `503` | The saved run fails its integrity checks, or the decision results are missing |
| `500` | Anything unexpected: a generic message; the details go only to the server log |

- **Startup and caching.** The lifespan hook only creates `backend/data/processed/`; data is read on first use. Integrity reports and loaded tables are cached by the modification times of the files involved, so a replaced file is re-hashed and re-checked on the next request, without a restart.
- **Security.** `LocalOnlyMiddleware` refuses requests that are not addressed to localhost, and `POST` requests from other web pages; CORS lets only the local frontend origins read responses. These are safeguards for a localhost demonstration, **not authentication**: before any deployment beyond localhost, add authentication, HTTPS and rate limits (see [Limitations](#-limitations)).
- **Run it:** see [Getting started](#-getting-started). From `backend/`: `uvicorn app.main:app --host 127.0.0.1 --port 8000`.

---

## 🤖 AI Copilot (Gemini)

The Copilot explains the evidence the application already holds. It uses **native Gemini function calling**: Gemini decides which **read-only tool** is relevant, only the backend runs tools (using the same services as the dashboard), and their results go back to Gemini as data. The Copilot does not go through MCP.

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant UI as Copilot panel (React)
    participant API as FastAPI /api/ai/chat
    participant G as Google Gemini<br/>(primary, optional fallback)
    participant T as Tool registry (ai/tools.py)
    participant S as GreenPulse services

    U->>UI: Question
    UI->>API: question + recent turns + page context (IDs and settings only)
    API->>API: validate context against the datasets, add server-owned instructions
    loop At most 4 tool calls
        API->>G: conversation + 17 tool declarations
        G-->>API: function_call(name, args)
        API->>T: validate args (Pydantic), allowlisted tools only
        T->>S: decision engine · model results · cached air quality · spatial cells · allowlisted docs
        S-->>T: data
        T-->>API: payload + evidence + key figures + table/series
        API->>G: function_response(payload)
    end
    G-->>API: final answer
    API->>API: check every figure against the tool results, strip links and HTML
    API-->>UI: answer, sources, key figures, table/sparkline, model used, follow-ups
    Note over UI,API: While waiting, the panel polls GET /api/ai/chat/{id}/progress<br/>("Asking Gemini", the tool actually running, "Generating answer")
```

### Tool registry (shared by the Copilot and the MCP server)

| Tool | Arguments | Returns |
|---|---|---|
| `get_campus_overview` | — | Area, green cover, average NDVI, vegetation classes, zones, 50 m cells |
| `get_zone_rankings` | — | Zone ranking from the decision engine: mean cell priority, the four criteria, top-40 cells, drivers, top cells |
| `get_zone_details` | `zone_id` | One zone's priority, criteria with AHP weights and points, top cells, planned trees and indicators |
| `compare_zones` | `zone_ids` (2–3) | Zones side by side, with the criteria that explain the priority gap |
| `get_vegetation_history` | `dataset` (sentinel2 / landsat), `unit`, `zone_id` or `cell_id` | Sentinel-2 **or** Landsat history (never merged) |
| `get_air_quality_context` | — | Now: modelled PM2.5/PM10 near campus (regional estimate), 24-hour means and window, freshness (context only) |
| `get_air_quality_drivers` | `station` (optional) | B1: fire share of October–November PM2.5 (estimate), SHAP shares, error against baselines; with a station, its unseen 2026 season |
| `get_fire_trend` | — | B4: fires, PM2.5 from fires and other PM2.5 by year 2018–2026, changes, Mann-Kendall p-values |
| `get_smoke_warning` | — | B2: next-day unhealthy-air probability per CPCB monitor for the latest day in the dataset (not a live forecast) and its skill |
| `get_tree_air_benefit` | — | B3: PM2.5 removed by campus trees and the planting plan (estimate, low–high range) |
| `get_spatial_cell_details` | `cell_id` | One cell's indicators, parent zone, and its priority and rank if scored |
| `get_scoring_methodology` | — | The four criteria, AHP weights and consistency ratio, robustness tests, zone rule, limitations |
| `get_scenario_comparison` | four weights (0–100) | Hypothetical re-weighting of the four criteria (labelled hypothetical) |
| `get_ml_results` | — | Key findings and model cards for every module |
| `get_cell_ml_profile` | `cell_id` | A scored cell's full profile: priority, criteria, robustness, trend, cluster, anomaly, heat, plan |
| `get_planting_plan` | `trees` | The optimised plan for a precomputed tree budget: sites, trees by zone, expected cooling |
| `get_project_methodology` | `query` | Keyword search over allowlisted sections of this README and `docs/` |

Every tool is read-only, has a strict Pydantic argument model, a bounded response and a list of source references (`evidence`). There is no shell, SQL, URL or file-path access.

- **Grounding:** the server writes the system instructions (the client cannot send one). Gemini must fetch values with tools, keep Sentinel-2 and Landsat apart, keep hypothetical scenario results separate from the official AHP ranking, treat air quality as context, call fire shares and tree removals estimates, and refuse claims the project cannot support (campus sensors, AQI forecasts, drone validation, species choice, verified planting sites, causal cooling). Key figures, tables and the trend sparkline in the panel are built from tool results, not model text. Numbers in the answer that cannot be matched to the evidence are listed under the answer.
- **Context:** page, selected zone or cell, map layer, trend dataset/unit/metric, compared zones, air-quality range and monitor, and Scenario Lab weights (shared on the Scenario Lab, or elsewhere once changed). The backend validates every ID; client numbers never replace server calculations. Each question shows the context it was asked with.
- **Safety:** answers are rendered as text-only Markdown (no HTML, no links). Requests are size-limited (64 kB, 2,000-character questions), throttled per client (12 per minute, 2 at a time), bounded in history and time, and cancelled on the server when you press Stop or leave.
- **Privacy:** questions, recent turns and a short page description go to Google Gemini. The key stays on the server. Conversations live only in the tab's memory. Turning the Copilot off in Settings hides it, stops any running answer, and sends nothing further.
- **Models:** the primary (`GEMINI_MODEL`) answers by default. If it is out of quota, rate-limited, unavailable, overloaded or too slow, the optional `GEMINI_FALLBACK_MODEL` is tried once, reusing any data tools already run; key and request errors never switch models. A model that returned 429, 404 or 503 is paused for a while (Google's retry delay, capped at an hour) so it is not called repeatedly. Every answer records the model that produced it; the panel header, the answer footer ("Answered by …, fallback because …") and Settings show it. 429 errors show Google's quota detail (limit, model, quota type).

---

## 🔌 MCP server

`backend/app/mcp_server.py` is an actual [Model Context Protocol](https://modelcontextprotocol.io) server built with the official Python MCP SDK. It exposes the **same tool registry** as the Copilot (same names, descriptions, JSON schemas, argument validation and handlers), so there is one implementation of every tool and no duplicated business logic.

```mermaid
flowchart LR
    subgraph Clients["MCP clients"]
        CD["Claude Desktop / Claude Code"]
        MI["MCP Inspector"]
        AG["Any MCP-compatible agent"]
    end
    subgraph Backend["backend/"]
        MCP["app/mcp_server.py<br/>tools/list · tools/call"]
        REG["app/ai/tools.py<br/>TOOLS registry (17, read-only)"]
        SVC["engine · ml_results · air · external_apis<br/>spatial · methodology"]
        AGENT["app/ai/agent.py<br/>Gemini function calling"]
    end
    UI["React Copilot panel"] -- "POST /api/ai/chat" --> AGENT
    AGENT <--> GEM["Google Gemini API"]
    Clients -- "JSON-RPC over stdio" --> MCP
    MCP --> REG
    AGENT --> REG
    REG --> SVC
```

| | Native Gemini function calling | MCP server |
|---|---|---|
| Used by | The in-app AI Copilot | External MCP clients (Claude Desktop, Claude Code, MCP Inspector, agents) |
| Code | `app/ai/agent.py`, `app/ai/routes.py` | `app/mcp_server.py` |
| Transport | HTTPS between FastAPI and the Gemini API | JSON-RPC over stdio |
| Who decides which tool | Gemini; the backend validates and runs it | The MCP client's model; the server validates and runs it |
| Tools | `app/ai/tools.py` (shared) | `app/ai/tools.py` (shared) |
| Needs a Gemini key | Yes | No |

Each MCP tool is annotated `readOnlyHint: true, destructiveHint: false, idempotentHint: true`. A successful call returns `{tool, data, evidence}` as both text and structured content; invalid arguments, unknown zones or cells and unknown tools return an MCP tool error (`isError: true`) with a readable message, never a traceback.

**Run it** (from `backend/`):

```powershell
.\.venv\Scripts\python.exe -m app.mcp_server        # macOS/Linux: .venv/bin/python -m app.mcp_server
```

**Claude Desktop / Claude Code configuration** (use absolute paths):

```json
{
  "mcpServers": {
    "greenpulse-ai": {
      "command": "C:/path/to/GreenPulse-AI/backend/.venv/Scripts/python.exe",
      "args": ["C:/path/to/GreenPulse-AI/backend/mcp_server.py"]
    }
  }
}
```

With Claude Code you can also run `claude mcp add greenpulse-ai -- <python> <path>/backend/mcp_server.py`. To explore the tools interactively: `npx @modelcontextprotocol/inspector <python> <path>/backend/mcp_server.py`.

---

## 🚀 Getting started

### Prerequisites

- **Python 3.10 or newer** (the development environment and CI use 3.13). The code uses `X | None` type hints, so Python 3.9 cannot import it.
- **Node.js 20+** and npm (tested with Node 24.3).
- Optional: a **Google Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey) for the AI Copilot.

### 0. Get the code

```powershell
git clone https://github.com/vijayshree-9646/greenpulse-Ai.git
cd greenpulse-Ai
```

### 1. Backend (terminal 1)

```powershell
cd backend
py -3.12 -m venv .venv                      # or: python3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On macOS/Linux use `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`. While editing backend code, add `--reload --reload-dir app` (run it in an interactive terminal; see [Troubleshooting](#-troubleshooting)).

### 2. Frontend (terminal 2)

```powershell
cd frontend
npm ci
npm run dev                                 # serves http://127.0.0.1:5173 (see vite.config.js)
```

### 3. Gemini AI Copilot (optional)

```powershell
cd backend
Copy-Item .env.example .env                 # macOS/Linux: cp .env.example .env
# edit .env: set GEMINI_API_KEY (and optionally GEMINI_MODEL / GEMINI_FALLBACK_MODEL)
```

`backend/.env` is git-ignored and re-read automatically when it changes. Open **Settings → AI Copilot → Check connection** to verify the key and both models with free model lookups (nothing is generated). Without a key the dashboard works normally and the Copilot explains that its configuration needs attention.

### 4. MCP server (optional)

No extra setup: it uses the backend virtual environment and data. See [MCP server](#-mcp-server) for the command and client configuration.

### 5. Open

| Service | URL |
|---|---|
| Dashboard | http://127.0.0.1:5173 |
| API | http://127.0.0.1:8000 |
| Interactive API docs | http://127.0.0.1:8000/docs |

### How the pieces run locally

```mermaid
flowchart LR
    U["Browser"] -- "http://127.0.0.1:5173 (npm run dev)<br/>or :4173 (npm run preview)" --> V["Vite<br/>serves the React app"]
    U -- "fetch · VITE_API_BASE_URL<br/>(default http://127.0.0.1:8000)" --> API["Uvicorn + FastAPI<br/>127.0.0.1:8000"]
    API -- "HTTPS, cached 10 min" --> OM["Open-Meteo"]
    API -- "HTTPS, only with the Copilot on" --> GEM["Google Gemini"]
    CL["MCP client"] -- "stdio" --> MCP["python -m app.mcp_server"]
    API & MCP --> FILES[("backend/data<br/>raw · ml · processed")]
```

The API and Vite bind to `127.0.0.1`, so neither is reachable from other machines; the MCP server talks over stdio and opens no port. The Gemini key stays in `backend/.env` on the server side.

### Configuration

| Variable | Where | Default | Purpose |
|---|---|---|---|
| `VITE_API_BASE_URL` | frontend | `http://127.0.0.1:8000` | API location |
| `GREENPULSE_CORS_ORIGINS` | backend | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173` | Comma-separated allowed browser origins |
| `GREENPULSE_OPEN_METEO_URL` | backend | Open-Meteo endpoint | Point at an unreachable URL to demonstrate offline behaviour |
| `GEMINI_API_KEY` | `backend/.env` | empty | Gemini API key for the AI Copilot. Never put it in the frontend. |
| `GEMINI_MODEL` | `backend/.env` | `gemini-3.5-flash-lite` | Primary Gemini model |
| `GEMINI_FALLBACK_MODEL` | `backend/.env` | empty (none) | Optional second model (e.g. `gemini-3.1-flash-lite`), tried once when the primary is out of quota, rate-limited, unavailable, overloaded or too slow |
| `AI_ASSISTANT_ENABLED` | `backend/.env` | `true` | `false` hides the Copilot and refuses chat requests |
| `AI_MAX_TOOL_CALLS` | `backend/.env` | `4` | Data tool calls per question (0–4) |
| `AI_MAX_HISTORY_MESSAGES` | `backend/.env` | `12` | Earlier messages sent with a question (0–20) |
| `AI_TIMEOUT_SECONDS` | `backend/.env` | `30` | Time limit for one answer (5–120) |

See [`backend/.env.example`](backend/.env.example) for a commented template with placeholders. Process environment variables override the file.

### Deep links

Views use hash routes, so browser back/forward works: `#/overview`, `#/map`, `#/trends`, `#/air-quality`, `#/compare`, `#/scenario`, `#/planting`, `#/models`, `#/insights`, `#/report`. The map keeps its state in the URL, e.g. `#/map?layer=priority&zone=Z03`. Older links still work: `#/ml` opens Models & Validation, `#/planning` opens Scenario Lab, `#/optimizer` opens the Planting Optimizer, and `?layer=ndvi` opens the map on that layer.

---

## 🧮 Method

An early rule-based prototype score was replaced by the AHP-weighted ML engine (Dec 2026). The engine is the M8 module of the offline pipeline (`backend/ml/decision.py`); the API reads its saved outputs (`backend/app/engine.py`) and never re-trains.

**Unit.** 403 scored 50 m cells (447 mapped; fragments under 1,000 m² are not scored).

**Criteria** — each robust-scaled to 0–100 across the scored cells (2nd–98th percentile, clipped); higher means greening is more needed:

| Criterion | Measured as | AHP weight |
|---|---|:-:|
| Summer heat | Mean April–June land surface temperature 2014–2025 (Landsat) | **0.3509** |
| Vegetation deficit | 1 − mean Sentinel-2 NDVI 2018–2025 | **0.3509** |
| Confirmed decline | NDVI loss rate, counted only where the monthly seasonal-Kendall test is significant and the annual Sen slope is also negative (152 cells; the count leans on the campus-wide low of 2024: with 2019–2023 alone, 45 cells decline) | **0.1891** |
| Built-up | Normalised Difference Built-up Index (NDBI) 2025 | **0.1091** |

```text
Cell priority = 0.3509·Heat + 0.3509·VegetationDeficit + 0.1891·ConfirmedDecline + 0.1091·BuiltUp     (0–100)
Zone priority = area-weighted mean of the priorities of its 50 m cells
```

```mermaid
flowchart LR
    LST["Landsat LST<br/>Apr–Jun 2014–2025"] --> H["Summer heat<br/>0–100"]
    NDVI["Sentinel-2 NDVI<br/>Oct–Dec 2018–2025"] --> V["Vegetation deficit<br/>0–100"]
    MON["Monthly seasonal Kendall<br/>+ annual Sen slope"] --> D["Confirmed decline<br/>0–100"]
    NDBI["NDBI 2025"] --> B["Built-up<br/>0–100"]
    H & V & D & B --> AHP["AHP weights<br/>CR 0.0038"]
    AHP --> CP["Cell priority<br/>403 scored cells"]
    CP --> ZP["Zone priority<br/>area-weighted mean"]
    CP --> ROB["Robustness<br/>2,000 Dirichlet draws · TOPSIS"]
    CP --> MILP["Planting MILP<br/>50 – 1,000 trees"]
    PM["Modelled PM2.5 / PM10"] -. "context only, never a criterion" .-> ZP
```

- **Weights** come from pairwise AHP judgements (`backend/ml/decision_config.json`); consistency ratio **0.0038** (acceptable below 0.10). The judgements are a **team draft** awaiting mentor review ([`docs/2026-11-29-ahp-judgement-form.md`](docs/2026-11-29-ahp-judgement-form.md)); the frontend never hard-codes weights, it reads them from the saved run.
- **Robustness:** 2,000 Monte Carlo weight draws (Dirichlet around the AHP weights) give a median Spearman rank correlation of **0.991** with the base ranking and a mean top-40 Jaccard overlap of 0.75; **27 cells** stay in the top 40 in at least 80% of draws. Each cell carries its top-40 probability and 5th–95th percentile rank.
- **Cross-checks:** TOPSIS with the same weights correlates 0.977 with the AHP ranking; equal weights correlate 0.971.
- **Zone ranking:** Central (Z03) 50.44 · South-West (Z05) 45.05 · North-East (Z02) 44.20 · South-East (Z04) 40.73 · North-West (Z01) 39.43.
- **Planting plan:** a mixed-integer programme (SciPy / HiGHS) chooses how many trees go in which cells to maximise priority-weighted cooling, with at least 10 trees per site, space per cell from the land-cover classifier, and no zone above 40% of the trees. Plans are precomputed for 50, 100, 200 (default), 500 and 1,000 trees. Expected cooling uses the campus panel estimate (−0.37 °C per +0.1 NDVI, 95% CI 0.27–0.47). The 200-tree plan: 9 sites, −0.35 °C modelled change in summer surface temperature on average in planted cells. **Fair comparison:** against greedy by priority under the same constraints the optimiser scores +10.5%, +8.9%, +8.7%, +4.5% and +3.7% at 50, 100, 200, 500 and 1,000 trees (at 100 trees that greedy can place only 93); greedy by benefit per tree finds the same plan at 200 and 1,000 trees and is 10.5%, 14.6% and 7.8% lower at 50, 100 and 500; random site orders are far lower (the optimiser is +156% above their mean at 200 trees). The API re-validates every saved plan independently: all are feasible, allocate every requested tree and never score below a feasible heuristic. The run's original comparison (greedy ahead by 4.3% and 5.6% at 50 and 100 trees, +5.3% for the optimiser at 200) used a greedy baseline that ignored the 40% zone cap, so its plans were infeasible; it is kept only as a labelled reference. Plans are modelled estimates for ground review, not approved planting sites.
- **Supporting models:** trend tests (Mann-Kendall, seasonal Kendall, Sen's slope), K-Means clusters, Isolation-Forest anomalies, next-season NDVI forecast (a reported negative result on the relative target), land-cover classifier, heat-island model. Each has a model card and its own section on the Models & Validation page; full results are in [`docs/2026-11-27-ml-phase2-results.md`](docs/2026-11-27-ml-phase2-results.md).
- **Key validation results** (all on the Models & Validation page, from the active run of 4 Dec 2026):
  - *Trends:* 30 cells show a significant annual Sentinel-2 decline (Mann-Kendall, p < 0.05) but none survives false-discovery-rate correction, against about 20 significant results (either direction) expected by chance among 403 cells. Monthly data (seasonal Kendall) flags 154 declines, 45 if 2024 is left out.
  - *Forecast:* hindcasts of 2025, not forecasts of 2026. For the NDVI level, 3 of 4 models beat persistence with 95% confidence (random forest: 9% lower error). For campus-relative NDVI (cell minus campus mean, not a year-on-year change) every model is worse than persistence, and on the 2024 selection year the historical-mean baseline beat every model. On unseen 150 m map blocks, with the model family and configuration re-selected inside every fold from the training blocks only, the absolute model is **not** significantly better than persistence (MAE 0.0491 vs 0.0527, difference −0.0036, 95% CI −0.0075 to +0.0004), and for campus-relative NDVI persistence is significantly better (0.0515 vs 0.0449).
  - *Land cover:* the model is chosen by spatial cross-validation on the training samples only: random forest (mean macro-F1 0.786, against 0.762 gradient boosting, 0.761 XGBoost, 0.732 logistic regression). On the 243 test points the logistic-regression baseline scores highest (6-class accuracy 86.0%, macro-F1 0.806) against 83.1% and 0.741 for the selected random forest; those points were inspected in earlier runs, so they are a re-used holdout and the choice does not use them. All local models beat Dynamic World (65.0%) and ESA WorldCover (70.4%) on the same points. The cell map uses the Earth Engine random forest, so the choice changes no map.
  - *Heat:* land surface temperature, not air temperature. Within campus cells across 12 summers, +0.1 NDVI goes with −0.37 °C (95% CI −0.47 to −0.27); an association, not proof that planting cools.
  - *Anomalies:* an Isolation-Forest review shortlist, not confirmed damage.
- **Scenario Lab** re-weights the same four criteria in the browser; results are labelled hypothetical and never change the official ranking.
- **Air quality** (Open-Meteo / CAMS now-values and the air-quality models B1–B4) is regional context and is **not** a criterion: monitors and a regional model cannot tell 50 m cells apart.
- **Missing inputs** are never scored as zero: unscored cells show "Not scored".

### Models

The models are trained and tested offline by `python -m ml run` (campus models) and `python -m ml.air_models` (air-quality models B1–B4), run from `backend/` with fixed random seeds. The API reads only their saved results in `backend/data/ml/`; no fitted model files are stored, because rerunning the pipeline reproduces them.

| # | Model | Method | Code | Saved output | Key result | In the app |
|:-:|---|---|---|---|---|---|
| M1 | Vegetation trend | Mann-Kendall + Sen's slope (annual), seasonal Kendall (monthly, 84 months per cell) | `ml/trends.py` | `cell_trends.csv`, `cell_monthly_trends.csv` | 30 significant annual declines where ~10 are expected by chance; 152 cells with a confirmed monthly decline; Sentinel-2 vs Landsat slopes agree (r = 0.84) | "Confirmed decline" criterion, "Annual trend" and "Monthly trend" layers |
| M2 | Data-driven zones | K-Means (2 clusters), checked with GMM | `ml/clustering.py` | `cell_clusters.csv` | Clusters split cells by trajectory, not greenness; stable (ARI 0.96), near-zero match with the 5 drawn zones (ARI 0.03) | "Clusters" layer, cell profile |
| M3 | Unusual cells | Isolation Forest | `ml/anomalies.py` | `cell_anomalies.csv` | 21 cells flagged; top-20 shortlist stable across seeds (Jaccard 0.93) | "Anomalies" layer, cell profile |
| M4 | Next-season NDVI (hindcast of 2025) | Random Forest, gradient boosting, XGBoost (Colab) vs persistence | `ml/forecast.py` | `forecast_predictions_2025.csv` | Absolute NDVI: 9% better than persistence. Campus-relative NDVI: no model beats persistence (reported negative result) | Model card |
| M5 | Land cover (10 m) | Random Forest / gradient boosting / XGBoost vs logistic regression on seasonal, radar and texture features; chosen by spatial-block CV on the training samples only | `ml/gee_models.py`, `gee/01_landcover_classifier.js` | `cells_landcover_classifier.csv` | Random forest selected (train-CV macro-F1 0.786); 0.79–0.81 accuracy in cross-validation; 18–21 points better than Dynamic World and 13–16 better than ESA WorldCover on the same test points (6-class accuracy); logistic regression scores highest on the re-used test points (reported) | Plantable space per cell in the planting plan |
| M6 | Heat island | City LST model (spatial-block CV, SHAP) and campus panel with cell and year fixed effects | `ml/gee_models.py`, `gee/02_lst_heat_cells.js` | `cells_heat.csv`, `heat_summary.json` | +0.1 NDVI ≈ −0.37 °C summer surface temperature (95% CI 0.27–0.47) | "Summer heat" criterion, cooling in the planting plan |
| M8 | Decision engine | AHP weights, Monte Carlo robustness, TOPSIS cross-check, MILP planting optimiser (SciPy / HiGHS) | `ml/decision.py` | `cell_priority.csv`, `planting_*.csv`, `decision_summary.json` | Consistency ratio 0.0038; median rank correlation 0.991 over 2,000 weight draws; 200-tree plan +8.7% over greedy by priority under the same constraints (every plan feasible) | The priority on every page, Scenario Lab, planting plan |
| B1 | What drives daily PM2.5 | Gradient boosting on fires, weather and calendar vs station-month average, linear model (ridge) and CAMS; leave one whole year out, plus a strict forward test on the unseen October–November 2026 season | `ml/air_models.py` (data: `ml/air_data.py`, `gee/04_firms_fires_punjab.js`) | `air_summary.json`, `air_pm25_holdout_2026.csv`, `air_burn_season_by_year.csv` | 17,666 station-days at 24 monitors (from 18,564 assembled at 25). Mean error 16.6 µg/m³ (R² 0.38) vs 19.6 for the station-month average, 19.2 ridge, 28.3 CAMS; Oct–Nov 21.7 vs 26.6; unseen 2026 season 18.8 (R² 0.48) vs 22.9. Beats the average in 8 of 9 burning seasons. Fire-feature sensitivity: 26% of modelled Oct–Nov PM2.5 (16.8 µg/m³; a sensitivity of the model, not source apportionment); SHAP: weather 36%, season 29%, fires 21% | Air Quality page (C, E, H), Models page (B1), Copilot |
| B2 | Historical next-day exceedance warning (daily PM2.5 > 60 µg/m³) | Gradient boosting and logistic regression vs "same as today", monthly climatology and the CAMS next-day value; pairs split by **target** date | `ml/air_models.py` | `air_warning_holdout_2026.csv`, `air_summary.json` | All years (leave one target year out): AUC 0.92; F1 0.78 vs 0.77 for "same as today" and 0.565 for CAMS (CAMS false-alarm ratio 0.48). Oct–Nov 2026 holdout (232 pairs, 54% unhealthy): F1 0.90 (logistic regression, AUC 0.934, Brier 0.098) and 0.88 (gradient boosting, AUC 0.938, Brier 0.093) vs 0.89 "same as today", 0.81 climatology and 0.72 CAMS. No model is clearly better than persistence at the yes/no call; the classifiers add a probability. A historical evaluation with observed next-day weather, not a live forecast | Air Quality page (F), Models page (B2), Copilot |
| B3 | PM2.5 removed by trees | Dry-deposition estimate (velocity × concentration × leaf area, minus resuspension), low / central / high | `ml/air_models.py` | `air_summary.json` | Conditional estimate: the 34 ha of campus canopy deposit about 942 kg of PM2.5 a year (212–5,889 kg); the 200-tree plan adds about 13.9 kg a year (3.1–86.6 kg), the 100-tree plan 6.9 kg (1.6–43.3). Computed from each plan's allocated trees. Greening is mainly a cooling measure with an air-quality co-benefit | Air Quality page (G), Planting Optimizer, Models page (B3), Copilot |
| B4 | Fewer crop fires, cleaner air? | Mann-Kendall + Sen's slope on yearly Oct–Nov means at the 4 CPCB monitors; fire contribution from the B1 leave-one-year-out models | `ml/air_models.py` | `air_burn_season_by_year.csv`, `air_summary.json` | 2018–19 to 2025–26: fires within 200 km −58% (p = 0.048), PM2.5 from fires −26% (estimate), observed PM2.5 +1.8% (p = 0.92), other PM2.5 +14%. Fewer crop fires have not meant cleaner October–November air (a non-significant trend over nine seasons is not proof of no effect) | Air Quality page (D), Models page (B4), Copilot |

The B rows are the air-quality models (Part B). They describe regional air at reference monitors, so they are context for the campus and never change the priority. Fire shares are a sensitivity of the model (the same days predicted with and without fire features), not source apportionment or proof of cause; the warning is a historical evaluation with observed next-day weather, so a live version would be somewhat less accurate. The active run uses the hardened splits: B2 split by target date, a leave-stations-out climatology fitted on the training monitors only (MAE 20.30 µg/m³; 19.73 in the superseded run, which leaked the held-out monitor) and forward chaining (gradient boosting 17.27 vs climatology 19.62 µg/m³). See [`docs/RUN_ACTIVATION_2026-12-04.md`](docs/RUN_ACTIVATION_2026-12-04.md). Cards B1–B4 and figures 20–24 are on the Models & validation page; full results are in [`docs/2026-11-27-ml-phase2-results.md`](docs/2026-11-27-ml-phase2-results.md) (M9).

---

## 📂 Datasets

| File (in `backend/data/raw/`) | Source | Status |
|---|---|:-:|
| `thapar_campus_summary.csv` | Earth Engine | Required |
| `thapar_zone_ndvi_green_cover.csv` | Sentinel-2 | Required |
| `thapar_zone_land_cover.csv` | Dynamic World | Required |
| `thapar_historical_zone_ndvi_2018_2025.csv` | Sentinel-2 (Oct–Dec) | Required |
| `thapar_50m_master_current_2025.csv` | Earth Engine, 50 m grid | Optional |
| `thapar_50m_historical_ndvi_2018_2025.csv` | Sentinel-2, 50 m grid | Optional |
| `thapar_landsat_historical_zone_ndvi_2014_2025.csv` | Landsat annual composites | Optional |
| `openaq_location_5544_measurments.csv` | OpenAQ station export (reference only; not used in the priority) | Optional |
| `backend/data/raw/gee/*.csv` | Earth Engine exports for the models (monthly NDVI, LST, land-cover features) | Model pipeline |
| `backend/data/raw/air/cpcb/*` | CPCB CAAQMS continuous monitors (Patiala, Ludhiana, Khanna, Mandi Gobindgarh): hourly raw (gz), quality-checked daily 2017–2026 | Air-quality models |
| `backend/data/raw/air/pm25_daily.csv`, `stations.csv` | Daily PM2.5 at 24 reference monitors: CPCB (12,045 station-days) and OpenAQ (5,621 station-days; Punjab, Haryana, Chandigarh, Himachal) | Air-quality models |
| `backend/data/raw/air/gp_firms_fires_2018_2026.csv.gz`, `fire_features_daily.csv` | NASA FIRMS MODIS active fires (1,158,225 detections), counted within 50/100/200 km and upwind of each monitor | Air-quality models |
| `backend/data/raw/air/weather_daily.csv` | ERA5 reanalysis daily weather incl. boundary-layer height (Open-Meteo archive) | Air-quality models |
| `backend/data/raw/air/cams_daily.csv` | CAMS global model PM2.5 (from August 2022), used as a baseline | Air-quality models |
| `backend/data/raw/air/air_dataset.csv` | The joined modelling table built by `ml/air_data.py` | Air-quality models |
| `backend/data/ml/*` | Saved model outputs: `cell_priority.csv`, `planting_plan.csv`, `planting_budget_curve.csv`, `decision_summary.json`, model summaries and figures | Required for the priority |
| `frontend/public/thapar_zones.geojson` | Earth Engine zone polygons | Optional |

Generated at runtime in `backend/data/processed/` (git-ignored): `open_meteo_recent_hourly.csv`, `open_meteo_last_good.json`, `dashboard_summary.json`. The original datasets are never modified. `backend/data/ml/` is written only by `python -m ml run` and `python -m ml.air_models`.

---

## 📡 API reference

While the backend runs, FastAPI's interactive documentation is at `http://127.0.0.1:8000/docs`. The modules behind these endpoints are in [FastAPI backend](#-fastapi-backend).

| Method | Endpoint | Description |
|:-:|---|---|
| `GET` | `/` | Service status |
| `GET` | `/health` | Health check with dataset availability, `ml_integrity` (Part A) and `air_integrity` (Part B), each with status, servable and failed checks |
| `GET` | `/summary` | Campus summary |
| `GET` | `/zones/ndvi`, `/zones/land-cover`, `/zones/historical-ndvi` | Raw zone datasets |
| `GET` | `/zones/landsat-history` | Optional Landsat context with year metadata |
| `GET` | `/dashboard` | Everything the UI needs initially: summary, history, the decision engine (method, zones, top cells, plan summary, cluster labels) and dataset metadata |
| `GET` | `/api/method` | Criteria, AHP weights and judgements, consistency ratio, robustness, zone rule, disclaimer |
| `GET` | `/api/priority/zones` | Zones ranked by the area-weighted mean of their cell priorities |
| `GET` | `/api/priority/cells` | Every scored cell with criteria (raw and 0–100), priority, rank and robustness |
| `GET` | `/api/priority/cells/{cell_id}` | One cell's full profile |
| `GET` | `/api/plan?trees=50\|100\|200\|500\|1000` | Precomputed planting plan for a tree budget: requested and allocated trees, solver status, the fair comparison and the plan's B3 estimate |
| `GET` | `/api/plan/fair-comparison` | Every saved plan re-validated and scored against constraint-matched baselines (greedy by priority, greedy by benefit, random), plus the legacy unconstrained greedy as a reference |
| `GET` | `/api/ml/summary`, `/api/ml/figures/{name}` | Model cards, key findings and figures |
| `GET` | `/api/ml/details` | Everything the Models & Validation page shows: per-module metrics, baselines, holdouts, confusion matrices, cluster profiles, heat estimates, AHP and robustness |
| `GET` | `/api/ml/integrity` | The integrity checks run on the saved model run, input fingerprints and library versions |
| `GET` | `/api/ml/cells`, `/api/ml/cells/{cell_id}` | Per-cell results of every model: priority, robustness, trend, cluster, anomaly, heat, planned trees (404 for an unknown cell) |
| `GET` | `/api/ml/plan?trees=` | The saved planting plan for a precomputed budget (404 lists the available budgets) |
| `GET` | `/api/ml/figures` | The list of saved figures |
| `GET` | `/api/trends/monthly?unit=campus\|zone\|cell&id=` | Monthly Sentinel-2 NDVI 2019–2025 (area-weighted over scored cells), climatology and seasonal-Kendall result |
| `GET` | `/api/trends/lst?unit=campus\|zone\|cell&id=` | April–June Landsat land surface temperature by year, with the campus panel association |
| `GET` | `/api/air/summary` | Air-quality models B1–B4: headline figures, drivers and baselines, fire trend, warning skill, trees, limits, sources (read-only; `status: "not_run"` if the results are missing) |
| `GET` | `/api/air/season?station=Patiala` | Daily October–November 2026 (unseen season) series for one CPCB monitor: observed, model, model without fires, CAMS, upwind fires (404 for an unknown or ambiguous monitor) |
| `GET` | `/api/air/burn-seasons` | October–November means by year 2018–2026 with the fire contribution and trend tests |
| `GET` | `/api/air/network` | Monitors used for modelling with source and coverage (no modelled values) |
| `GET` | `/api/air/integrity` | Part B integrity checks (independent of Part A) |
| `GET` | `/api/air/warning` | Historical next-day exceedance evaluation per CPCB monitor: issue date, target date, probability, observed outcome and skill (not a live forecast) |
| `GET` | `/api/air/trees?trees=` | Conditional PM2.5 deposition (B3) for a precomputed plan, from its allocated trees (404 for an unsupported budget) |
| `GET` | `/api/environment/current?refresh=` | Modelled PM: current, 24-hour means, hourly records, freshness (context only) |
| `GET` | `/api/environment/air-quality/history?hours=24..168` | Hourly PM history |
| `GET` | `/aqi/open-meteo/recent?start_date=&end_date=` | Legacy explicit date range (validated, ≤ 31 days) |
| `GET` | `/api/spatial/cells` | 50 m cells as GeoJSON (invalid geometry skipped and counted) |
| `GET` | `/api/spatial/cells/history?cell_id=…` or `?zone_id=…` | Cell NDVI history (one parameter required) |
| `GET` | `/api/ai/status?verify=` | Copilot availability, primary and fallback models, cooldowns, last model used, key configured (boolean only); `verify=true` checks both models with free model lookups |
| `POST` | `/api/ai/chat` | Ask the Copilot: `{request_id?, message, history[], context{}}` → answer, evidence, facts, visual, follow-ups, verification, model used |
| `GET` | `/api/ai/chat/{request_id}/progress` | Real progress of a running answer |
| `POST` | `/api/ai/chat/{request_id}/cancel` | Stop a running answer |

**Air-quality freshness** (`freshness` field): `live` = fetched from the provider during this request; `cached` = served from the local cache fetched less than 10 minutes ago; `stale` = the provider failed and an older last-good response is shown; `unavailable` = no usable data. Responses also include `fetched_at` (when the provider was queried), `cache_age_seconds` (null if the cache is dated in the future), `last_updated` (model time of the latest value, Asia/Kolkata), `has_modelled_values`, `averages_24h` with its window and `span_hours`, `data_quality` counters and `provider_status`. Naive timestamps are Asia/Kolkata (UTC+05:30). The backend always fetches 168 past hours so every endpoint shares one complete cache; after a provider failure it waits 60 seconds before querying again (requests in between get the last good data with the failure reason). A response without a single complete PM2.5/PM10 hour never replaces the last good cache. The legacy date-range endpoint returns every hour of the requested range.


---

## 🧪 Testing

```powershell
# Backend: pytest (mocked Open-Meteo and Gemini; real MCP client) — no internet needed
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-ml.txt -c requirements-lock.txt
.\.venv\Scripts\python.exe -m pytest

# Frontend unit and component tests (Vitest + Testing Library), lint and build
cd frontend
npm run test
npm run lint
npm run build

# End-to-end and accessibility (Playwright + axe-core)
# Starts the backend and Vite automatically if they are not already running.
npm run test:e2e
```

Playwright uses the locally installed Google Chrome (`channel: "chrome"`). To use Playwright's bundled Chromium instead, run `npx playwright install chromium` and set `PLAYWRIGHT_CHANNEL=chromium`. The E2E suite writes review screenshots to `review-screenshots/` (git-ignored).

### Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every pull request and on pushes to `main`, with no secrets: the Gemini key is empty and the Copilot disabled.

```mermaid
flowchart LR
    EV["pull request<br/>push to main"] --> BJ
    EV --> FJ
    subgraph BJ["Backend job · Ubuntu · Python 3.13"]
        direction TB
        B1["pip install -r requirements-dev.txt -r requirements-ml.txt<br/>-c requirements-lock.txt"] --> B2["Integrity of the committed run<br/>Part A + Part B, B3 linked"]
        B2 --> B3["Scientific regression · hardening · provenance tests"]
        B3 --> B4["All other backend tests<br/>(scripted Gemini, mocked Open-Meteo)"]
    end
    subgraph FJ["Frontend job · Ubuntu · Node 24"]
        direction TB
        F1["npm ci"] --> F2["npm run lint"] --> F3["npm run test (Vitest)"] --> F4["npm run build"]
    end
```

### Latest results (4 Dec 2026, active run `A-20261204T044447Z-7bb94a65f7` / `B-20261204T044451Z-1ed51c75cc`)

| Suite | Result |
|---|---|
| Backend pytest, 17 files (decision engine API; Part A and Part B integrity; **38 scientific regression**, **42 hardening** and **11 run-provenance** tests; **36 Copilot answer-checking tests**; **23 local-only guard and security tests**; model pipeline; air-quality models and cache; Copilot agent with scripted Gemini responses; MCP server) | **326 passed**, 0 failed, 0 errors, 0 skipped |
| Frontend Vitest, 14 files (components, Air Quality sections, Copilot panel and verification note, map search, safe Markdown, priority and scenario maths, CSV, hooks incl. out-of-order responses) | **151 passed**, 0 skipped |
| ESLint · production build | 0 problems · succeeded |
| Playwright (workflow smoke 11, Copilot 5, axe WCAG A/AA 3, release acceptance 2) | **21 passed**, 0 accessibility violations in light and dark themes, overlays and phone layouts; B3 identical in the API, the Planting Optimizer, its CSV export and the Air Quality page for every budget |
| Visual review | 9 pages × 6 widths (320, 390, 768, 1024, 1440, 1920 px) × 2 themes = 108 views per pass: applied theme, horizontal overflow, elements outside the viewport, console errors and failed requests checked automatically, plus a manual review. The manual review in this release pass found three polish defects (a comma splice, crowded axis labels, ASCII units) and, in the final screenshots, a land-cover caveat left over from the superseded run; all fixed. The final check on the released production build found none in 108 views |
| Clean install | The release file set copied to an empty folder (no `.env`, virtual environment or `node_modules`), a new Python 3.13 virtual environment and `npm ci`, then the CI steps: see the integration report |
| Continuous integration | [`.github/workflows/ci.yml`](.github/workflows/ci.yml): backend tests and integrity of the committed run, frontend lint, tests and build; no secrets, the Copilot stays offline. On pull request #1 (4 Dec 2026) both jobs passed (integrity `ok` for both runs, backend 91 + 235 tests, frontend 151 tests and the build), and again on `main` after the merge |
| Dependency audit | `npm audit` (full and `--omit=dev`): 0 vulnerabilities · `pip-audit` on `backend/requirements-lock.txt` (73 packages): no known vulnerabilities |

The scientific regression tests (`backend/tests/test_scientific_regression.py`) check, among other things: AHP judgement validation, reciprocity and normalisation; that the committed weights are reproducible from the config; robust scaling; TOPSIS and rank-tie handling; seeded rank stability; MILP edge cases (no feasible site, budget below the minimum site, single zone with a cap); integrity tamper tests on a copy of the run (an edited priority, foreign weights, a plan over capacity, a changed input hash, a missing file → refused or flagged); that the API returns 503 for a mixed run; that the page data keeps negative results (the baseline that beats the selected model, "not forecasts of 2026", "not air temperature"); and that the Copilot answer checker reads thousands separators.

The hardening regression tests (`backend/tests/test_hardening.py`) pin the fixes of the scientific hardening pass: B2 pairs built from explicit issue and target dates (30 Sep → 1 Oct belongs to the holdout, 31 Dec → 1 Jan to the target year, a missing next day drops the pair, duplicates are refused, the split is by target date); invalid probabilities refused; baselines that use training data only; B3 proportional to the allocated trees and identical on every surface; a corrupt or mismatched air run that leaves Part A working; no PM criterion in the AHP; a land-cover choice that does not depend on test labels; forecast re-selection that never sees held-out blocks; and planting plans that are feasible and never score below a feasible heuristic under the same constraints.

The run-provenance tests (`backend/tests/test_run_provenance.py`) check that run IDs are deterministic and independent of line endings, that an edited Part A or Part B artifact or foreign metadata is refused, that a Part B run built from another Part A run keeps B1, B2 and B4 but withholds B3, and that the runtime planting baselines equal the saved ones. The answer-checking tests (`backend/tests/test_grounding.py`) cover each kind of Copilot number error: a figure from another entity or metric (for example F1 given as AUC), drift, wrong rounding, a hallucinated figure, a wrong sign, unit or date, thousands separators, B3 ranges and overstated conclusions, plus the correction flow (verified, corrected once, removed). The security tests (`backend/tests/test_security.py`) cover the host allow-list, refused cross-site POSTs, path traversal in figure names, run changes between requests and concurrent requests.

Copilot tests never call Gemini: the backend suite replays scripted Gemini responses (real `google-genai` response objects) through the tool loop, and the browser suite (`e2e/copilot.spec.js`) mocks only the Copilot endpoints while the real backend serves all data. MCP tests use the official MCP client, both in-process and by launching `backend/mcp_server.py` as a stdio subprocess. A live Gemini check is a manual step: ask a question in the panel, or use **Settings → AI Copilot → Check connection**.

The backend suite checks that the API serves the saved engine outputs exactly (AHP weights, zone order Z03 · Z05 · Z02 · Z04 · Z01, cell priorities equal to the weighted criteria) and that the air-quality response carries no priority. The model-pipeline tests need `pip install -r requirements-ml.txt`; without scikit-learn and SciPy they are skipped.

---

## ⚠️ Limitations

> [!IMPORTANT]
> GreenPulse AI is decision support. Its outputs indicate where to look first; they are not ground truth.

- NDVI thresholds (green-cover share) are **project-calibrated**, not universal ecological classes.
- **Dynamic World** is a supporting ~10 m indicator, not building-level ground truth.
- Satellite data have **finite spatial resolution**; small features mix within pixels and 50 m cells.
- **Sentinel-2** (seasonal Oct–Dec) and **Landsat** (annual) are different sensors and are shown separately, never merged.
- **PM values are regional modelled estimates** near one coordinate, not campus or zone measurements, and do not affect the priority.
- **AHP weights** are a team draft of pairwise judgements, not yet mentor-reviewed; the robustness checks show how much the ranking depends on them (the overall order is stable, exact top-40 membership less so).
- **Forecasts** on the Models page are hindcasts of 2025 used to test skill, not forecasts of 2026. Forecasting campus-relative NDVI did not beat persistence.
- **Land cover:** a simple logistic-regression baseline scores higher than the selected random forest on the test points (which were inspected in earlier runs and are a re-used holdout); the selection uses training-only cross-validation. Both were labelled from imagery by the team.
- **Anomalies** are a review shortlist, not confirmed damage; **trend flags** are statistical, and none of the annual declines survives false-discovery-rate correction.
- **Reproducibility:** two local reruns with the locked environment (`backend/requirements-lock.txt`) produced identical outputs except timestamps and three SHAP beeswarm figures (random jitter); priorities, plans, trends, clusters and anomalies reproduce exactly. XGBoost scores vary by about ±0.015 between library builds (Colab vs local). The active run's manifest is the reference the app serves.
- **Cooling** is an association measured from 12 summers of satellite land surface temperature (Landsat thermal is 100 m native), not air temperature and not a controlled experiment; benefits assume trees reach about 25 m² canopy.
- **Planting plans and plantable potential are not verified planting sites**; any intervention needs ground review.
- The land-cover classifier was trained on points one person labelled from imagery.
- **No causal link** between campus vegetation change and air quality is claimed.
- **Air-quality models** describe regional air at reference monitors, not the campus. The fire share is the model's attribution, not proof that fires caused a given day's PM2.5; fire features add little day-to-day accuracy over weather and season. MODIS misses small and cloud-covered fires, so the fire share is likely a lower bound. Nine burning seasons give trend tests little power.
- The **next-day warning** is a historical evaluation: each past issue day's probability is scored against the known next-day outcome, using observed next-day weather. It is not a live forecast, and live skill is untested. Pairs are split by target date: the 4 pairs issued on 30 Sep 2026 for 1 Oct are in the holdout (the superseded 3 Dec run split by issue date and had them in training).
- **PM2.5 removed by trees** is a dry-deposition estimate with a wide range, not a measurement.
- The **AI Copilot** is a language model: it can still phrase things imperfectly. Its figures come from tools and every figure is checked against the data by metric and entity; a mismatch gets one bounded correction and is otherwise removed. Its interpretation is not reviewed; rely on the dashboard views for decisions. It needs internet access and a Gemini key and depends on Google's availability and quota.
- **No authentication.** The API is bound to `127.0.0.1` for the capstone demonstration. It refuses requests naming another host (DNS rebinding) and POST requests from other web pages, but these are local safeguards, not authentication, and CORS is not authentication either. **Authentication (for example an API key or OAuth in front of `/api/ai/*`), TLS and per-user rate limits are mandatory before any deployment beyond localhost.**
- The **MCP server** runs locally over stdio with the permissions of the user who starts it; it is read-only but has no authentication of its own.

---

## 🧰 Troubleshooting

| Symptom | Fix |
|---|---|
| `TypeError: unsupported operand type(s) for \|` when starting the backend | You are on Python 3.9. Create the venv with Python 3.10+ (`py -3.12 -m venv .venv`). |
| Dashboard shows "Could not reach the GreenPulse API" | Start the backend on port 8000, or set `VITE_API_BASE_URL`. |
| Browser console shows a CORS error | Serve the frontend from an allowed origin or add it to `GREENPULSE_CORS_ORIGINS`. |
| Air quality shows "Stale" or "Unavailable" | Open-Meteo is unreachable; the last good data is shown. Use Refresh when the network returns. The priority is unaffected. |
| "Decision-engine results not found" | `backend/data/ml/` is missing the saved outputs. Run `python -m ml run` in `backend/` (needs the model requirements) or restore the folder from git. |
| Map area is grey | OpenStreetMap tiles need internet access; the GeoJSON layers still render. |
| Copilot says "Your Gemini API configuration needs attention" | Add `GEMINI_API_KEY` to `backend/.env` (or fix the key or model name). Settings → AI Copilot shows the exact state. |
| Copilot says "Gemini is temporarily unavailable" or "took too long" | Google returned 503 (high demand) or 504, or the model did not answer within `AI_TIMEOUT_SECONDS`. Try again later, or set a `GEMINI_FALLBACK_MODEL`. |
| Copilot says the quota is used up (HTTP 429) | The error shows Google's quota detail, e.g. "Daily free-tier request limit of 20 for … reached". Quotas are per project and per model: wait for the reset (daily limits reset at midnight Pacific time), use a key from a project with a higher tier, or configure a fallback model. The backend pauses a model after a 429 (up to an hour, or Google's retry delay) instead of calling it again. |
| No Copilot button | It is switched off in Settings, or `AI_ASSISTANT_ENABLED=false` on the server. |
| MCP client shows no tools or "server disconnected" | Use absolute paths to the backend virtual-environment Python and `backend/mcp_server.py`; run it once in a terminal to see errors (it waits silently for a client on stdin when healthy). |
| `npm run test:e2e` cannot find Chrome | Install Chrome, or run `npx playwright install chromium` and set `PLAYWRIGHT_CHANNEL=chromium`. |
| Backend keeps serving old code, or exits, after a file change with `--reload` | On Windows, uvicorn's reloader restarts its worker with a console Ctrl+C event. In this project's testing that was unreliable when the server was started as a detached/background process (a minimal FastAPI app behaved the same). Behaviour can differ between terminals; if reload misbehaves, run without `--reload` and restart the server after edits. Check which process owns the port with `Get-NetTCPConnection -LocalPort 8000` before assuming the code is current. |
| `http://127.0.0.1:5173` refuses connections after `npm run dev -- --host …` in PowerShell | When npm runs through its PowerShell shim, the `--` can be consumed, so Vite never sees the flags. Use plain `npm run dev` (host and port are set in `vite.config.js`), or `npx vite --port 5174` to change the port. |
| Port 5173 or 8000 is busy | Stop the other process, or run `npx vite --port 5174` / uvicorn with `--port 8001` (then update `VITE_API_BASE_URL` and `GREENPULSE_CORS_ORIGINS`). |

---

## 🗺️ Roadmap

- [x] CSV-first FastAPI backend
- [x] Validated model pipeline (trends, clusters, anomalies, forecast, land cover, heat island) and AHP decision engine at 50 m
- [x] Planting optimiser with tree budgets
- [x] Spatial explorer with 50 m grid (447 cells) and engine, model and indicator layers
- [x] Modelled PM context with honest freshness and last-good caching
- [x] Zone comparison, Scenario Lab (sensitivity analysis), rule-based Guided Insights, exports
- [x] Light/dark/system themes, accessibility checks, automated tests
- [x] Grounded Gemini AI Copilot with read-only tools, source references and model fallback
- [x] MCP server over the same tool registry
- [x] Air-quality intelligence: fire and weather drivers of PM2.5, next-day warning, tree removal estimate, fire trend (B1–B4)
- [ ] Local PM sensor validation (ESP32 PM2.5 / PM10 node)
- [ ] Field, drone and phone-image validation workflows
- [x] Model-run integrity checks, provenance and scientific regression tests
- [x] Models & Validation page and Planting Optimizer
- [x] Scientific hardening: training-only model selection, fair planting baselines with an independent feasibility check, Part B integrity checks, B2 as a historical evaluation
- [ ] Mentor-reviewed AHP judgements
- [ ] Plant-species recommendation
- [ ] PostGIS storage and GeoTIFF tile rendering
- [ ] Authenticated production deployment

---

## 👥 Project & attribution

- **Capstone project**, Thapar Institute of Engineering & Technology (TIET), Patiala, Punjab, India.
- **Original MVP** (Earth Engine exports, CSV-first FastAPI backend, first dashboard): [@Gupta2708](https://github.com/Gupta2708). Its commits are preserved in this repository's history.
- **Team CPG 333.** Team lead: Vijayshree Vaibhav. ML contribution (modules M0–M8, decision engine, planting optimiser): Vaibhav ([@Gupta2708](https://github.com/Gupta2708)). Design reference: Tamanna.
- **Premium dashboard upgrade, Gemini AI Copilot and MCP server:** Vijayshree Vaibhav ([@vijayshreepathak](https://github.com/vijayshreepathak)).
- **Data and services:** Google Earth Engine with Copernicus Sentinel-2, USGS/NASA Landsat and Google Dynamic World; Open-Meteo Air Quality API (CAMS); OpenAQ; map tiles © OpenStreetMap contributors; Google Gemini API.

<p align="center">
  Built for a greener Thapar campus 🌍
</p>
