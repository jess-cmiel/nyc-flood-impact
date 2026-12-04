# NYC Flood Impact — Product Architecture

Research prototype for **event-conditional urban flood susceptibility** over South Queens /
Jamaica Bay, powered by NVIDIA Earth-2 forecasts and city open data.

This document defines the product thesis, layered architecture, susceptibility model,
digital twin + intervention loop, Cosmos 3 perception, agentic operations, NVIDIA stack
convergence, and UX principles. It is the target architecture; the Ida v0 map and current
Python package are the first vertical slice.

---

## 1. Product thesis

**One sentence.** Turn global AI weather into neighborhood-scale, explainable flood-impact
guidance for New York City — fast enough for ensemble storylines, honest enough to show
uncertainty, and useful enough to prioritize roads, transit, and drainage response — then
**drop into a street-level digital twin**, test interventions, and fuse live camera evidence.

**Problem gap.** Existing products tend to be one of:

| Class | Strength | Gap for NYC flash flood |
| --- | --- | --- |
| Static flood zones (FEMA / FIRMs) | Regulatory familiarity | Not event-conditional; poor for short-duration cloudburst |
| Radar nowcasts | High temporal skill near term | Weak 6–24 h planning horizon; thin impact translation |
| Parcel catastrophe models | Insurance-grade severity | Slow, opaque, rarely tied to live AI weather ensembles |
| Pure AI weather maps | Impressive precip fields | Stop at rainfall — no urban susceptibility or ops layer |
| Isolated digital twins | Immersive 3D | Rarely closed-loop with AI weather + hydraulics + interventions |
| CCTV dashboards | Live eyes | No fusion into forecast susceptibility or what-if simulation |

**Novelty claim (what is new here).**

1. **Forecast → susceptibility → impact chain** — not a prettier precip map. Each Earth-2
   lead/ensemble member becomes a decomposed susceptibility field and infrastructure overlay.
2. **Explainable factor stack** — every cell is a weighted composition of runoff potential,
   antecedent wetness, topographic trapping, slope, short-duration intensity impulse, and
   drainage deficit. The UI can answer *why this block*, not only *how red*.
3. **Map ↔ digital twin pivot** — bird’s-eye storyline map and Omniverse street-canyon twin
   share one scene state (pose, lead, ensemble, χ layers, interventions).
4. **Closed-loop interventions** — place green infrastructure, pumps, closures, or conveyance
   upgrades in the twin; re-run susceptibility / SWMM / surrogate; diff before vs after.
5. **Cosmos 3 perception corroboration** — city / bus / curb cameras as a live evidence layer
   that confirms, refutes, or enriches the simulation and flags people/assets in jeopardy.
6. **Agentic operations** — an ops agent proposes staging, interventions, and routing under
   uncertainty, citing χ factors, twin context, and Cosmos observations.
7. **Dual operating modes on one stack** — *tactical* (next 24 h) and *planning* (HENS-style
   counterfactuals), both feeding the same twin + intervention loop.
8. **NVIDIA stack convergence as product spine** — Earth2Studio + CorrDiff + PhysicsNeMo +
   Cosmos 3 + NIM + Omniverse + cuOpt, not a one-off research notebook.

**What this is not.** Operational NWS flood warning, calibrated inundation depth, insurance
pricing, or autonomous emergency alerting. Outputs are relative indices, exploratory impact
layers, and decision *support* until calibrated against verified depths/extents and governed
for public-safety use.

---

## 2. Personas and jobs

| Persona | Job to be done | Primary mode |
| --- | --- | --- |
| City resilience / OEM analyst | “Where do we pre-position pumps and road closures 6–18 h out?” | Tactical + agent |
| DOT / MTA ops planner | “Which arterials and stations sit in high susceptibility × precip hotspots?” | Tactical + twin |
| Drainage / DEP engineer | “If we add storage / clean basins here, how does flooding change?” | Intervene + re-sim |
| Field / transit camera ops | “Do bus cams show standing water where the model is hot?” | Cosmos corroborate |
| Climate / risk researcher | “How bad could an Ida-like remnant have been under nearby atmospheres?” | Planning / HENS |
| Public / civic demo visitor | “Show me the storm arriving — then take me to the flooded street.” | Storyline → twin |

---

## 3. Layered system architecture

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│  Experience  ·  Bird’s-eye map  ⇄  Omniverse digital twin · factor inspector │
│                 ensemble scrubber · intervention palette · agent brief       │
├──────────────────────────────────────────────────────────────────────────────┤
│  Agentic ops* ·  Recommend intervene / stage / route · cite evidence         │
├──────────────────────────────────────────────────────────────────────────────┤
│  Perception*  ·  Cosmos 3 VLM on city/bus cameras · jeopardy / water detects │
├──────────────────────────────────────────────────────────────────────────────┤
│  Decision     ·  Hotspots · disruption graph · cuOpt routing*                │
├──────────────────────────────────────────────────────────────────────────────┤
│  Interventions* ·  Editable city state (GI, pumps, closures, conveyance)     │
│                    Δ-scenario → re-sim → before/after diff                   │
├──────────────────────────────────────────────────────────────────────────────┤
│  Hydraulics   ·  SWMM ensemble · PhysicsNeMo inundation surrogate*           │
├──────────────────────────────────────────────────────────────────────────────┤
│  Susceptibility ·  Factor stack + weights · uncertainty bands                │
├──────────────────────────────────────────────────────────────────────────────┤
│  Atmosphere   ·  Earth2Studio FCN/SFNO · Precip diagnostic · CorrDiff*       │
│                  HENS / large ensembles* · TensorRT / NIM serving*           │
├──────────────────────────────────────────────────────────────────────────────┤
│  Truth & data ·  USGS DEM · NLCD/impervious · OSM infra · NYC 311            │
│                  NOAA MRMS QPE · camera streams* · RAPIDS ETL*               │
└──────────────────────────────────────────────────────────────────────────────┘
  * = roadmap / optional; unmarked = present or partially present in this repo
```

### 3.1 Data plane

| Domain | Sources | Role |
| --- | --- | --- |
| Atmosphere IC / forecast | GFS → Earth2Studio | Forcing |
| Observed precip QA | NOAA MRMS MultiSensor QPE | Verification / side-by-side |
| Terrain | USGS 3DEP ~10 m DEM | Lowland / slope / terrain screening / twin mesh |
| Land cover | NLCD / impervious | Runoff + wetness |
| Drainage / network | Catch basins, SWMM `.inp` | Deficit proxy + hydraulics |
| Infrastructure | OSM roads, rail/subway stations | Disruption heuristics + twin assets |
| Impacts | NYC 311 flood complaints | Exploratory spatial overlap |
| Camera evidence* | MTA bus / DOT curb / fixed CCTV (policy-gated) | Cosmos 3 observation layer |
| Intervention catalog* | DEP GI, temporary pumps, closures | Editable scenario state |

### 3.2 Compute plane (NVIDIA-first)

| Capability | NVIDIA / GPU tech | Product use |
| --- | --- | --- |
| Global / regional forecast | Earth2Studio (FCN, SFNO, …) | 6–24 h tactical precip |
| Precipitation diagnostic | PrecipitationAFNO / PhysicsNeMo-trained diagnostic | Consistent rainfall from atmospheric state |
| Generative downscaling | CorrDiff (NIM microservice) | Coarse → km-scale precip without dynamical nesting cost |
| Huge ensembles / counterfactuals | HENS / PrecipHENS-style pipelines | Planning mode: physically plausible extremes |
| Physics-ML surrogates | PhysicsNeMo | Fast inundation / sewer surrogate after SWMM labels |
| Digital twin / weather analytics | Omniverse Blueprint for Earth-2 + city USD scene | Map↔twin pivot; street-canyon flood visualization |
| Camera understanding / world reasoning | **NVIDIA Cosmos 3** (VLM / omnimodel; Edge for realtime) | Detect standing water, depth cues, people/vehicles in jeopardy; caption evidence |
| World simulation / synthetic views* | Cosmos 3 generation / transfer variants | Optional: synthesize rare flood viewpoints for training the detector |
| Serving | NIM + TensorRT where applicable | Forecast, downscale, Cosmos, agent tools |
| Geospatial ETL | RAPIDS / cuDF / cuSpatial | Fast raster/vector prep at city scale |
| Response optimization | NVIDIA cuOpt | Crew/pump/vehicle routing under flooded-edge constraints |
| Agentic orchestration* | NIM LLM + tool calls over this stack | Intervention / staging recommendations with citations |

Earth2Studio and Cosmos remain **dependencies** — this app owns the urban susceptibility,
twin scene contract, intervention loop, and ops product.

### 3.3 Control plane

- **Recipes** — versioned weight sets, lead windows, study bbox (`config.py` today;
  future YAML/JSON recipes).
- **Scene state** — shared `ScenePose` (map center/zoom or twin camera), lead, ensemble
  member, active layers, intervention set id.
- **Artifacts** — NetCDF forcing, GeoTIFF factors, PNG overlays, GeoJSON infra, HTML map,
  twin USD/material hooks, validation JSON, Cosmos observation events, agent briefs.
- **QA gates** — MRMS difference layers; 311 overlap; Cosmos corroboration scores
  (explicitly *not* automated public alerts without human governance).

---

## 4. Flood susceptibility model

### 4.1 Design goals

1. **Composable** — each physical idea is a named factor in \([0,1]\).
2. **Event-conditional** — rainfall (or Earth-2 precip) drives runoff and intensity terms.
3. **Explainable** — UI can show factor contributions per cell / neighborhood.
4. **Ensemble-ready** — same stack runs per member → mean / P10 / P90 susceptibility.
5. **Intervention-aware** — factors that interventions can change (\(I\), \(D\), conveyance
   proxies, local storage) are explicit so re-sims produce interpretable deltas.
6. **Honest** — relative index, not flood probability or water depth.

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
  Surrogates are the fast path for intervention re-sims in the twin.

---

## 5. Digital twin (map ⇄ street)

### 5.1 Pivot contract

The bird’s-eye map and the digital twin are **two cameras on one SceneState**:

| Field | Meaning |
| --- | --- |
| `view` | `map` \| `twin` |
| `center` / `heading` / `elevation` | Shared geospatial pose |
| `lead_hours` / `ensemble_id` | Atmosphere time & possibility |
| `layers` | Active χ / precip / hotspots / Cosmos pins |
| `intervention_set_id` | Baseline vs edited city |
| `focus_asset_id` | Optional road/station/building anchor |

**Pivot gesture.** From the map: select a hotspot or asset → “Enter street view” flies the
Omniverse camera to the canyon with flood materials driven by the same χ / depth proxy.
From the twin: “Return to map” keeps lead/ensemble/interventions.

### 5.2 Twin contents (Omniverse)

- Terrain + buildings USD (city open data / OSM-derived; fidelity staged).
- Water visualization: susceptibility-colored ponding proxy first; later PhysicsNeMo/SWMM
  depth textures.
- Infrastructure LOD: roads, catch basins, subway entrances, pump staging points.
- Intervention gizmos: place/move/disable assets that mutate the scenario state.
- Evidence pins: Cosmos detections and 311 points as billboards with confidence.

v0 remains Leaflet 2D; the twin is the immersive product surface for v3+.

---

## 6. Intervention loop (edit → re-sim → diff)

### 6.1 Goal

Let planners **change the city**, not only watch the storm: propose infrastructure or
operational interventions, re-run the stack, and see flooding / disruption change.

### 6.2 Intervention types (catalog)

| Type | Examples | Model hooks |
| --- | --- | --- |
| Green / storage | Bioswales, temporary tanks | ↓ effective impervious / ↑ local storage → \(R,A\) |
| Drainage ops | Catch-basin cleaning, inlet unclog | ↑ drainage density → ↓ \(D\) |
| Temporary pumps | DEP / OEM pump staging | Local sink term / SWMM outfall capacity |
| Conveyance | Culvert upsize, sewer capacity | SWMM conduit parameters |
| Network controls | Road closure, subway entrance barrier | Disruption graph + exposure of people/assets |
| Demand / exposure | Shelter bus reroute, school early dismiss | Jeopardy layer / cuOpt constraints |

### 6.3 Loop

```text
baseline SceneState
    → apply InterventionSet (Δ city parameters)
    → re-run susceptibility (± SWMM / PhysicsNeMo surrogate)
    → produce χ_after, disruption_after, metrics_after
    → DiffView: χ_after − χ_before, flooded-edge Δ, people/assets spared
    → Agent brief: ranked interventions with cost / lead-time / uncertainty
```

**Latency tiers.** Fast path = factor-stack + surrogate (seconds–minutes). Slow path =
full SWMM / 2D hydraulics for engineering review. Twin UI always labels which tier ran.

### 6.4 Honesty

Intervention deltas are **scenario experiments**. They are not certified engineering
design results until calibrated models and municipal data governance are in place.

---

## 7. Cosmos 3 perception layer

### 7.1 Role

NVIDIA **Cosmos 3** (omnimodel / VLM; Edge for realtime) observes the city through cameras
and returns structured evidence that **corroborates or enriches** the simulation — and
flags where people or infrastructure may be unsafe.

Primary camera sources (policy-gated, not assumed public):

- MTA bus exterior / dash cameras (mobile transect of street flooding)
- DOT / curb / traffic cameras
- Optional fixed DEP / OEM sites

### 7.2 Observation schema

Each detection event:

| Field | Meaning |
| --- | --- |
| `camera_id` / `platform` | Bus, curb, fixed |
| `timestamp` / `geopose` | When/where (GPS + map-match) |
| `labels` | `standing_water`, `flowing_water`, `impassable`, `person_in_water`, … |
| `confidence` | Model score |
| `severityy` | None / infrastructure / people / both |
| `caption` | Short Cosmos VLM rationale |
| `sim_agreement` | Supports / conflicts / outside-model-domain vs local χ |

### 7.3 Fusion uses

1. **Corroboration** — raise trust where cams agree with high χ; show conflict badges where
   cams show water but χ is low (or the reverse).
2. **Assimilate soft evidence** — optional Bayesian / heuristic bump to local antecedent or
   hotspot confidence (never silent overwrite of physics).
3. **Jeopardy layer** — people-in-water / stalled vehicles / flooded subway stairs → agent
   and cuOpt priorities.
4. **Training flywheel*** — rare flood clips (+ optional Cosmos world-sim augmentations)
   improve the specialized water/jeopardy detector over seasons.

### 7.4 Privacy & governance

- Prefer on-edge / VPC inference; minimize raw video retention.
- Face/plate redaction before any demo surface.
- Human-in-the-loop before any operational dispatch from Cosmos alone.

---

## 8. Agentic operations component

### 8.1 Role

An **ops agent** (tool-using LLM over this stack) turns model + twin + Cosmos evidence into
**recommendations** for intervention, staging, and routing — always cited, never autonomous
dispatch in v1–v4 research modes.

### 8.2 Tools the agent may call

| Tool | Purpose |
| --- | --- |
| `get_scene_state` | Pose, lead, ensemble, layers |
| `query_susceptibility` | χ + factor breakdown for AOI |
| `list_hotspots` / `list_jeopardy` | Ranked cells / Cosmos people-risk pins |
| `propose_interventions` | Catalog filtered by lead time & cost class |
| `run_intervention_scenario` | Apply set → re-sim → return diffs |
| `optimize_staging` | cuOpt over pumps/crews given flooded edges |
| `draft_ops_brief` | Human-readable plan with citations |

### 8.3 Output contract

```text
OpsBrief
  situation_summary
  evidence[]          # χ hotspots, MRMS, Cosmos events, 311
  recommendations[]   # action, where, when, why, expected Δχ / edges spared
  uncertainties[]     # ensemble spread, camera gaps, model tier
  requires_human_ack  # always true for safety-critical actions
```

### 8.4 Guardrails

- Agent proposes; humans dispose.
- Every recommendation cites at least one model artifact or observation id.
- No SMS/public alert hooks without explicit product + legal enablement.

---

## 9. UX architecture

### 9.1 Principles

1. **One composition first** — hero is the living storm map (or twin street), not a KPI wall.
2. **Time and possibility are primary axes** — lead slider + ensemble/storyline scrubber.
3. **Pivot, don’t fork** — map and twin share SceneState; interventions persist across views.
4. **Explain before alarm** — factor inspector, Cosmos captions, and disclaimers beside color.
5. **Ground with observations** — MRMS, 311, and Cosmos as compare/evidence modes.
6. **Mode switch is explicit** — Tactical / Planning / Replay / Intervene with different claims.

### 9.2 Core interactions

| Interaction | Behavior |
| --- | --- |
| Lead scrub | Animate Earth-2 precip → susceptibility → hotspots |
| Ensemble scrub | Swap member; morph susceptibility and disruption |
| Factor inspect | Click cell / neighborhood → stacked contribution bars |
| Compare | Side-by-side Earth-2 \| MRMS; optional diff |
| **Enter twin** | Fly from map hotspot into Omniverse street canyon |
| **Place intervention** | Drop pump / GI / closure; queue re-sim |
| **Before / after** | Diff χ and disruption after intervention run |
| **Cosmos evidence** | Toggle camera detections + jeopardy pins |
| **Ask agent** | “What should we stage in the next 6 hours?” → OpsBrief |
| Ops handoff* | Export flooded-edge graph → cuOpt routing |

### 9.3 Creative tech moments

- **CorrDiff reveal** — morph coarse Earth-2 cells into km-scale structure (labeled generative).
- **Counterfactual theater** — HENS members as nearby atmospheres on the same city fabric.
- **Map → twin dive** — continuous camera through the rain volume into the flooded block.
- **Intervention scrub** — timeline of “city as-is” vs “city with staged pumps + cleaned basins.”
- **Bus-cam truth ribbon** — Cosmos detections along a bus route overlaid on χ.
- **Agent glass** — floating brief anchored to the twin asset under discussion.

---

## 10. Implementation map (repo)

| Module / asset | Responsibility |
| --- | --- |
| `docs/PRODUCT_ARCHITECTURE.md` | This document |
| `scripts/run_earth2_forecast.py` | Earth2Studio forecast generation |
| `forecast.py` | Clip / normalize `tp` → NYC forcing NetCDF |
| `hydrology.py` | Factor stack + susceptibility composition |
| `preprocessing.py` | DEM, wetness, land mask, terrain screening |
| `swmm.py` | Ensemble hydraulics bridge |
| `mrms_qpe_qa.py` | Observed precip QA layers |
| `scripts/build_ida_v0_map.py` | Interactive map + assets |
| `validation.py` | 311 exploratory overlap |
| `digital_twin.py` | SceneState + map⇄twin pivot contracts |
| `interventions.py` | Intervention catalog, scenario apply, diff metrics |
| `perception_cosmos.py` | Cosmos 3 observation / jeopardy schemas |
| `agent_ops.py` | OpsBrief + tool surface for recommendations |

Contract modules define stable data shapes now; runtime Omniverse / Cosmos / LLM wiring is
staged on the roadmap.

---

## 11. Maturity roadmap

| Stage | Outcome |
| --- | --- |
| **v0 (now)** | Earth-2 Ida precip → map; terrain screening; roads/stations/311; MRMS QA; factor-stack susceptibility; architecture contracts for twin / intervene / Cosmos / agent |
| **v1** | Susceptibility on the map; factor inspector; Earth-2-driven end-to-end |
| **v2** | CorrDiff; ensemble mean/P90; SWMM hotspot targeting; intervention catalog on map (2D re-sim) |
| **v3** | Omniverse twin pivot; PhysicsNeMo surrogate; NIM-served forecast/downscale; first Cosmos bus/curb pilot (offline clips) |
| **v4** | Live Cosmos Edge corroboration + jeopardy; agentic OpsBrief; cuOpt staging; multi-borough recipes |

---

## 12. Guardrails

- Label every layer: forecast vs observation vs index vs heuristic vs camera inference.
- Never present \(\chi\) as probability or depth without calibration evidence.
- Intervention diffs are experiments until engineering-grade models are certified.
- Cosmos detections are decision support — not autonomous alerts; privacy redaction required.
- Agent recommends with citations; humans acknowledge safety-critical actions.
- Keep Earth2Studio / Cosmos install/docs separate; do not vendor NVIDIA upstream by default.
- Prefer open NYC/NOAA/USGS data with retained attribution in the UI; camera access is
  policy-gated and not assumed in open demos.
