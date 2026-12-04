# NYC Flood Impact — Product Architecture

Research prototype for **event-conditional urban flood susceptibility** over South Queens /
Jamaica Bay, powered by NVIDIA Earth-2 forecasts and city open data.

This document defines the product thesis, layered architecture, susceptibility model,
NVIDIA stack convergence, and UX principles. It is the target architecture; the Ida v0
map and current Python package are the first vertical slice.

---

## 1. Product thesis

**One sentence.** Turn global AI weather into neighborhood-scale, explainable flood-impact
guidance for New York City — fast enough for ensemble storylines, honest enough to show
uncertainty, and useful enough to prioritize roads, transit, and drainage response.

**Problem gap.** Existing products tend to be one of:

| Class | Strength | Gap for NYC flash flood |
| --- | --- | --- |
| Static flood zones (FEMA / FIRMs) | Regulatory familiarity | Not event-conditional; poor for short-duration cloudburst |
| Radar nowcasts | High temporal skill near term | Weak 6–24 h planning horizon; thin impact translation |
| Parcel catastrophe models | Insurance-grade severity | Slow, opaque, rarely tied to live AI weather ensembles |
| Pure AI weather maps | Impressive precip fields | Stop at rainfall — no urban susceptibility or ops layer |

**Novelty claim (what is new here).**

1. **Forecast → susceptibility → impact chain** — not a prettier precip map. Each Earth-2
   lead/ensemble member becomes a decomposed susceptibility field and infrastructure overlay.
2. **Explainable factor stack** — every cell is a weighted composition of runoff potential,
   antecedent wetness, topographic trapping, slope, short-duration intensity impulse, and
   drainage deficit. The UI can answer *why this block*, not only *how red*.
3. **Dual operating modes on one stack** — *tactical* (next 24 h, small ensemble) and
   *planning* (huge ensembles / counterfactual seasons via HENS-style generation).
4. **NVIDIA stack convergence as product spine** — Earth2Studio + CorrDiff + PhysicsNeMo +
   NIM + Omniverse Blueprint + (downstream) cuOpt, instead of a one-off research notebook.
5. **Storyline UX** — scrub alternate futures (ensemble members / intensity scenarios) as
   first-class interaction, with MRMS QPE and 311 as grounding, not decoration.

**What this is not.** Operational NWS flood warning, calibrated inundation depth, insurance
pricing, or emergency alerting. Outputs are relative indices and exploratory impact layers
until calibrated against verified depths/extents.

---

## 2. Personas and jobs

| Persona | Job to be done | Primary mode |
| --- | --- | --- |
| City resilience / OEM analyst | “Where do we pre-position pumps and road closures 6–18 h out?” | Tactical |
| DOT / MTA ops planner | “Which arterials and stations sit in high susceptibility × precip hotspots?” | Tactical |
| Drainage / DEP engineer | “Is this a rainfall, topography, or conveyance story?” | Explain + SWMM |
| Climate / risk researcher | “How bad could an Ida-like remnant have been under nearby atmospheres?” | Planning / HENS |
| Public / civic demo visitor | “Show me the storm arriving and what it means for my neighborhood.” | Storyline |

---

## 3. Layered system architecture

```text
┌──────────────────────────────────────────────────────────────────────────┐
│  Experience  ·  Storyline map · factor inspector · ensemble scrubber    │
│               Omniverse Blueprint / WebGL · Leaflet prototype (v0)       │
├──────────────────────────────────────────────────────────────────────────┤
│  Decision    ·  Hotspots · road/station disruption · cuOpt routing*     │
├──────────────────────────────────────────────────────────────────────────┤
│  Hydraulics  ·  SWMM ensemble (network) · PhysicsNeMo inundation surrogate* │
├──────────────────────────────────────────────────────────────────────────┤
│  Susceptibility  ·  Factor stack + weights · uncertainty bands          │
├──────────────────────────────────────────────────────────────────────────┤
│  Atmosphere  ·  Earth2Studio FCN/SFNO · Precip diagnostic · CorrDiff*   │
│               HENS / large ensembles* · TensorRT / NIM serving*         │
├──────────────────────────────────────────────────────────────────────────┤
│  Truth & data  ·  USGS DEM · NLCD/impervious · OSM infra · NYC 311      │
│                  NOAA MRMS QPE · RAPIDS ETL*                             │
└──────────────────────────────────────────────────────────────────────────┘
  * = roadmap / optional; unmarked = present or partially present in this repo
```

### 3.1 Data plane

| Domain | Sources | Role |
| --- | --- | --- |
| Atmosphere IC / forecast | GFS → Earth2Studio | Forcing |
| Observed precip QA | NOAA MRMS MultiSensor QPE | Verification / side-by-side |
| Terrain | USGS 3DEP ~10 m DEM | Lowland / slope / terrain screening |
| Land cover | NLCD / impervious | Runoff + wetness |
| Drainage / network | Catch basins, SWMM `.inp` | Deficit proxy + hydraulics |
| Infrastructure | OSM roads, rail/subway stations | Disruption heuristics |
| Impacts | NYC 311 flood complaints | Exploratory spatial overlap |

### 3.2 Compute plane (NVIDIA-first)

| Capability | NVIDIA / GPU tech | Product use |
| --- | --- | --- |
| Global / regional forecast | Earth2Studio (FCN, SFNO, …) | 6–24 h tactical precip |
| Precipitation diagnostic | PrecipitationAFNO / PhysicsNeMo-trained diagnostic | Consistent rainfall from atmospheric state |
| Generative downscaling | CorrDiff (NIM microservice) | Coarse → km-scale precip without dynamical nesting cost |
| Huge ensembles / counterfactuals | HENS / PrecipHENS-style pipelines | Planning mode: physically plausible extremes |
| Physics-ML surrogates | PhysicsNeMo | Fast inundation / sewer surrogate after SWMM labels |
| Serving | NIM + TensorRT-LLM/TRT where applicable | Low-latency forecast & downscale APIs |
| Geospatial ETL | RAPIDS / cuDF / cuSpatial | Fast raster/vector prep at city scale |
| Visualization / digital twin | Omniverse Blueprint for Earth-2 weather analytics | Shared 3D/2D analytics workspace |
| Response optimization | NVIDIA cuOpt | Crew/pump/vehicle routing under flooded-edge constraints |

Earth2Studio remains a **dependency**, not an upstream fork — this app consumes forecast
NetCDF and owns the urban susceptibility + impact product.

### 3.3 Control plane

- **Recipes** — versioned weight sets, lead windows, study bbox (`config.py` today;
  future YAML/JSON recipes).
- **Artifacts** — NetCDF forcing, GeoTIFF factors, PNG overlays, GeoJSON infra, HTML map,
  validation JSON.
- **QA gates** — MRMS difference layers; 311 overlap diagnostics (explicitly *not* skill
  scores until negatives exist).

---

## 4. Flood susceptibility model

### 4.1 Design goals

1. **Composable** — each physical idea is a named factor in \([0,1]\).
2. **Event-conditional** — rainfall (or Earth-2 precip) drives runoff and intensity terms.
3. **Explainable** — UI can show factor contributions per cell / neighborhood.
4. **Ensemble-ready** — same stack runs per member → mean / P10 / P90 susceptibility.
5. **Honest** — relative index, not flood probability or water depth.

### 4.2 Factor definitions

Let all factors be clipped to \([0,1]\) on land (nodata offshore).

| Factor | Symbol | Intuition | Construction (v1) |
| --- | --- | --- | --- |
| Runoff potential | \(R\) | How much rain becomes surface water | \(0.7\,\hat{P} + 0.2\,I + 0.1\,A\) |
| Antecedent wetness | \(A\) | Prefill / saturated soils & pavement | From prior wetness raster (or precip×impervious proxy) |
| Lowland trap | \(L\) | Topographic sink tendency | Relative elevation invert of DEM |
| Slope factor | \(S\) | Flatter → slower drainage | \(1/(1+\text{slope})\) |
| Intensity impulse | \(J\) | Flashiness of short peaks | Peak interval precip / storm-total (or Earth-2 max lead) |
| Drainage deficit | \(D\) | Impervious load vs drainage presence | Impervious high where catch-basin density low (optional) |

Normalized precip \(\hat{P} = P / \max(P)\). Impervious \(I \in [0,1]\).

### 4.3 Composition

\[
\chi = w_R R + w_A A + w_L L + w_S S + w_J J + w_D D
\]

Default weights (sum = 1):

| \(w_R\) | \(w_A\) | \(w_L\) | \(w_S\) | \(w_J\) | \(w_D\) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.35 | 0.15 | 0.20 | 0.10 | 0.15 | 0.05 |

Legacy Ida exploratory stack used only \(R,A,L,S\) with weights
\(0.45, 0.25, 0.20, 0.10\). The expanded stack is the product default; callers may pass a
legacy weight set for reproducibility.

**Hotspot rule (impact overlay).** Cells where storm-total precip *and* \(\chi\) both exceed
high percentiles (or thresholds) flag infrastructure disruption candidates.

### 4.4 Uncertainty

For ensemble precip \(P_m\), \(m=1..M\):

1. Compute \(\chi_m\) with the same static factors.
2. Publish \(\chi_{\text{mean}}\), \(\chi_{P90}\), and spread \(\chi_{P90}-\chi_{P10}\).
3. UX: ensemble scrubber + “confidence veil” where spread is high.

### 4.5 Coupling to SWMM / PhysicsNeMo

- **SWMM** — Earth-2 member precip → rain-gage time series → node surcharge / flooded
  duration. Susceptibility screens *where* to prioritize detailed network runs.
- **PhysicsNeMo surrogate (roadmap)** — train a GPU surrogate on SWMM (or 2D hydraulics)
  labels so tactical mode can approximate depths without full network solve every member.

---

## 5. UX architecture

### 5.1 Principles

1. **One composition first** — hero is the living storm map, not a KPI dashboard.
2. **Time and possibility are primary axes** — lead slider + ensemble/storyline scrubber.
3. **Explain before alarm** — factor inspector and disclaimers adjacent to color.
4. **Ground with observations** — MRMS QPE and 311 as compare modes, not competing truth.
5. **Mode switch is explicit** — Tactical vs Planning vs Replay (Ida) with different claims.

### 5.2 Core interactions

| Interaction | Behavior |
| --- | --- |
| Lead scrub | Animate Earth-2 6 h precip → susceptibility → hotspots |
| Ensemble scrub | Swap member; morph susceptibility and disruption |
| Factor inspect | Click cell / neighborhood → stacked contribution bars |
| Compare | Side-by-side Earth-2 \| MRMS; optional diff |
| Scenario intensify | Scale precip or switch weight recipe (planning) |
| Ops handoff* | Export flooded-edge graph → cuOpt routing demo |

### 5.3 Creative tech moments

- **CorrDiff reveal** — morph coarse Earth-2 cells into km-scale structure (labeled as
  generative downscaling, not gauge truth).
- **Counterfactual theater** — Planning mode plays HENS members as “nearby atmospheres”
  that could have hit the same city fabric.
- **Omniverse shared scene** — analysts co-locate DEM, sewer, forecast volume, and
  disruption graph in one weather-analytics blueprint session.

v0 ships the Leaflet Ida map; the interactions above are the product north star.

---

## 6. Implementation map (repo)

| Module / asset | Responsibility |
| --- | --- |
| `scripts/run_earth2_forecast.py` | Earth2Studio forecast generation |
| `forecast.py` | Clip / normalize `tp` → NYC forcing NetCDF |
| `hydrology.py` | Factor stack + susceptibility composition |
| `preprocessing.py` | DEM, wetness, land mask, terrain screening |
| `swmm.py` | Ensemble hydraulics bridge |
| `mrms_qpe_qa.py` | Observed precip QA layers |
| `scripts/build_ida_v0_map.py` | Interactive map + assets |
| `validation.py` | 311 exploratory overlap |
| `docs/PRODUCT_ARCHITECTURE.md` | This document |

---

## 7. Maturity roadmap

| Stage | Outcome |
| --- | --- |
| **v0 (now)** | Earth-2 Ida precip → map; terrain screening; roads/stations/311; MRMS QA; factor-stack susceptibility in code |
| **v1** | Susceptibility layers on the map; factor inspector; Earth-2-driven (not only demo rainfall) end-to-end |
| **v2** | CorrDiff downscaling path; ensemble mean/P90; SWMM hotspot targeting |
| **v3** | PhysicsNeMo inundation surrogate; NIM-served forecast/downscale; Omniverse Blueprint scene |
| **v4** | cuOpt response routing on disruption graph; multi-borough recipes |

---

## 8. Guardrails

- Label every layer: forecast vs observation vs index vs heuristic.
- Never present \(\chi\) as probability or depth without calibration evidence.
- Keep Earth2Studio install/docs separate; do not vendor or PR into NVIDIA upstream by default.
- Prefer open NYC/NOAA/USGS data with retained attribution in the UI.
