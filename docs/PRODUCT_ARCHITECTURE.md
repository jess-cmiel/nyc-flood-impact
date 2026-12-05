# NYC Flood Impact — Product Architecture

Research prototype for **event-conditional urban flood susceptibility** over South Queens /
Jamaica Bay, powered by NVIDIA Earth-2 forecasts and city open data.

This document defines the product thesis, layered architecture, susceptibility model,
Earth-2 short-horizon ladder, Learn↔Prep pivot, digital twin + intervention loop, Cosmos 3
perception, 311 triage, agentic operations, UX engagement, multi-sector packaging, NVIDIA
stack convergence, and an innovation backlog. It is the target architecture; the Ida v0 map
and current Python package are the first vertical slice.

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
6. **311 layer + agentic triage** — citizen flood complaints as a ranked inbox scored against
   χ, sensors, cameras, clusters, and equity — not a flat pin dump.
7. **Agentic operations** — an ops agent proposes staging, interventions, routing, and triage
   under uncertainty, citing χ factors, twin context, 311, and Cosmos observations.
8. **Learn ↔ Prep pivot** — one stack mines past infrastructure failures (Ida replay) and
   applies them as priors when short-term Earth-2 weather says a similar pulse is coming.
9. **Earth-2 short-horizon ladder** — StormScope nowcasts (0–6 h) → FCN3/SFNO ensembles →
   CorrDiff km-scale → χ / triage / staging (not only a single FCN+AFNO path).
10. **NVIDIA stack convergence as product spine** — Earth2Studio + CorrDiff + PhysicsNeMo +
   Cosmos 3 + NIM + Omniverse + cuOpt, not a one-off research notebook.
11. **Multi-sector packaging** — one spine, vertical skins for gov planning, emergency
   response, real estate, insurance, transit/utilities, and lending (§15).

**What this is not.** Operational NWS flood warning, calibrated inundation depth, insurance
pricing, or autonomous emergency alerting. Outputs are relative indices, exploratory impact
layers, and decision *support* until calibrated against verified depths/extents and governed
for public-safety use.

---

## 2. Personas and jobs

| Persona | Job to be done | Primary mode |
| --- | --- | --- |
| City resilience / OEM analyst | “Where do we pre-position pumps and road closures 6–18 h out?” | Prep + agent |
| DOT / MTA ops planner | “Which arterials and stations sit in high susceptibility × precip hotspots?” | Prep + twin |
| Drainage / DEP engineer | “If we add storage / clean basins here, how does flooding change?” | Intervene + re-sim |
| Field / transit camera ops | “Do bus cams show standing water where the model is hot?” | Cosmos corroborate |
| Climate / risk researcher | “How bad could an Ida-like remnant have been under nearby atmospheres?” | Learn / HENS |
| Real-estate diligence lead | “What’s the street-level story for this parcel under Ida-like weather?” | My-block + twin |
| Insurance portfolio analyst | “Which policies sit under tonight’s P90 hotspot?” | Prep ensembles |
| Public / civic demo visitor | “Show me the storm arriving — then take me to the flooded street.” | Storyline → twin |

**One spine, many packages.** Technical modules stay shared; sector packages
(`sector_packages.py`, §15) select modes, skins, outputs, and API hooks for each buyer.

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
│  Citizen reports ·  NYC 311 flood layer · agentic triage inbox*              │
│                    FloodNet street-depth sensors* (IoT corroboration)        │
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
│  Atmosphere   ·  StormScope nowcast* · FCN3/SFNO ensembles · Precip diagnostic│
│                  CorrDiff* · HENS counterfactuals* · NIM / TensorRT serving*  │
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
| Impacts / citizen reports | NYC 311 flood-related service requests | Map/twin layer + agent triage inbox |
| Street IoT* | FloodNet depth sensors (NYC Open Data / API) | Quantitative street-depth corroboration |
| Camera evidence* | MTA bus / DOT curb / fixed CCTV (policy-gated) | Cosmos 3 observation layer |
| Equity / exposure* | Social vulnerability, basement risk, ridership | Triage weighting + underreporting gaps |
| Intervention catalog* | DEP GI, temporary pumps, closures | Editable scenario state |

### 3.2 Compute plane (NVIDIA-first)

| Capability | NVIDIA / GPU tech | Product use |
| --- | --- | --- |
| Nowcast (0–6 h) | Earth-2 Nowcasting / **StormScope** | Short-fuse storm & precip evolution for tactical prep |
| Global / regional forecast | Earth2Studio **FourCastNet / FCN3**, **SFNO** ensembles | 6 h–days atmospheric rollout + uncertainty |
| Precipitation diagnostic | PrecipitationAFNO / PhysicsNeMo custom diagnostic | Consistent rainfall / NYC flashiness diagnostics |
| Generative downscaling | **CorrDiff** (NIM microservice) | Coarse → km-scale precip for neighborhood χ |
| Huge ensembles / counterfactuals | HENS / PrecipHENS-style pipelines | Learn/planning: counterfactual extremes |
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
- **Scene state** — shared pose (map center/zoom or twin camera), **product_mode**
  (`learn` \| `prep`), forecast horizon, lead, ensemble member, active layers,
  intervention set id, active prep-prior ids.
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

### 4.6 Earth-2 short-horizon forecast ladder

v0 proves the app path with **FourCastNet + PrecipitationAFNO**. Short-term *future*
forecasting should climb a richer Earth-2 ladder (see `earth2_horizons.py`):

```text
0–6 h     Earth-2 Nowcasting (StormScope)     radar/satellite-conditioned generative storms
   ↓ blend / handoff
6–24 h    FCN3 / SFNO ensembles + PrecipAFNO  probabilistic atmospheric + precip diagnostics
   ↓
km-scale  CorrDiff NIM                        neighborhood-relevant structure
   ↓
urban     χ factor stack → triage → twin      same product spine as Ida replay
```

| Horizon | Earth-2 component | Product use |
| --- | --- | --- |
| **Nowcast** | StormScope | “Rain is already organizing — what floods in 1–3 h?” |
| **Short-range** | FCN3 / SFNO + PrecipitationAFNO | 6–24 h prep window for pumps, closures, 311 staffing |
| **Downscale** | CorrDiff | Turn coarse AI precip into street-relevant forcing |
| **Custom diagnostic*** | PhysicsNeMo | NYC-tuned intensity / bias corrections for flashiness \(J\) |
| **Counterfactual** | HENS / PrecipHENS | Learn-mode stress tests & planning rehearsals (not ops nowcast) |

**Continuum UX.** One time scrubber: left = nowcast minutes-to-hours, right = short-range
leads; a seam marker shows where StormScope hands off to FCN3/SFNO. Uncertainty veil
widens as horizon grows.

### 4.7 Learn ↔ Prep dual mode

The product pivots on one SceneState field: `product_mode ∈ {learn, prep}`.

| | **Learn** (past infrastructure failures) | **Prep** (future weather) |
| --- | --- | --- |
| Weather | Hindcast / event replay (Ida, future storms) | StormScope + FCN3/SFNO + CorrDiff forecast |
| Goal | Align χ with 311, FloodNet, SWMM, asset outages | Pre-position before the pulse hits |
| Artifact | `FailureSignature` (what broke, where, detectable lead) | `PrepPrior` (watch score + recommended staging) |
| Agent tools | `mine_failure_signatures` | `apply_prep_priors`, `run_short_term_forecast` |
| UX | After-action story + silence/failure pins | Elevated watchlist on map/twin + triage boosts |

```text
Learn:  past event → Earth-2 hindcast → χ → failures → FailureSignatures
                                                      ↓
Prep:   live/short-term Earth-2 forecast → χ → apply PrepPriors → stage / triage / twin
```

Analogies matter: a PrepPrior carries a `weather_analogy` (“Ida-like +12 h intense 6 h
pulse”) so the UI can say *why* this subway entrance is watched tonight — not a black-box
risk score.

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

## 8. NYC 311 layer & agentic triage

### 8.1 Role

311 flood-related service requests are a **first-class map/twin layer** (already on Ida v0 as
clustered markers) and a **live-ish inbox** for the ops agent. Complaints are not flood truth —
they are noisy, biased by who calls — but they are the city’s existing citizen sensor.

Sources: NYC Open Data `erm2-nwe9` (Street Flooding, Catch Basin Clogged/Flooding, Highway
Flooding, related sewer descriptors). Research path uses event extracts; product path polls /
streams new geocoded requests during a storm.

### 8.2 Map / twin UX

| Element | Behavior |
| --- | --- |
| 311 layer toggle | Clustered markers; color by triage priority when scored |
| Click report | Descriptor, time, triage score + reasons, twin dive |
| Inbox panel | Ranked `TriageQueue` (critical → low) with recommended actions |
| Silence / gap overlay* | High χ + historically low 311 density → underreporting flag |

### 8.3 Triage scoring (explainable)

Additive score → `{low, medium, high, critical}` with cited reasons (`reports_311.py`):

| Signal | Why it matters |
| --- | --- |
| Descriptor severity | Highway / street / manhole / catch basin |
| Local χ + hotspot | Model says this place should flood |
| Nearby report cluster | Many calls ≈ emerging incident, not one-off |
| Critical asset proximity | Subway entrance, hospital, school, arterial |
| Cosmos water / people jeopardy | Camera corroboration or life-safety |
| FloodNet depth* | Quantitative street inches near the pin |
| Social vulnerability / equity* | Weight response toward higher-need tracts |
| Underreporting gap* | Don’t ignore high-χ places that rarely call 311 |
| Life-safety language | Trapped person / basement language in notes |

**Agent tools:** `list_311_reports`, `triage_311_report`, `rank_311_inbox`.

### 8.4 Guardrails

- Triage is decision support; humans acknowledge dispatch.
- Absence of 311 ≠ dry; always show χ / FloodNet / Cosmos context.
- Deduplicate clusters so ten calls do not become ten pump trucks.

---

## 9. Agentic operations component

### 9.1 Role

An **ops agent** (tool-using LLM over this stack) turns model + twin + Cosmos + 311 evidence
into **recommendations** for intervention, staging, routing, and **report triage** — always
cited, never autonomous dispatch in research modes.

Prefer a **multi-agent pattern** as the product matures (see §10): a triage agent, a
perception agent, a hydraulics/scenario agent, and a staging/cuOpt agent under an ops
coordinator — same contracts, clearer tool ownership.

### 9.2 Tools the agent may call

| Tool | Purpose |
| --- | --- |
| `get_scene_state` | Pose, lead, ensemble, layers |
| `query_susceptibility` | χ + factor breakdown for AOI |
| `list_hotspots` / `list_jeopardy` | Ranked cells / Cosmos people-risk pins |
| `list_311_reports` | Flood-related 311 in AOI / time window |
| `triage_311_report` / `rank_311_inbox` | Score and rank complaint priority |
| `propose_interventions` | Catalog filtered by lead time & cost class |
| `run_intervention_scenario` | Apply set → re-sim → return diffs |
| `optimize_staging` | cuOpt over pumps/crews given flooded edges |
| `draft_ops_brief` | Human-readable plan with citations |

### 9.3 Output contract

```text
OpsBrief
  situation_summary
  evidence[]          # χ hotspots, MRMS, Cosmos, 311 triage, FloodNet
  recommendations[]   # action, where, when, why, expected Δχ / edges spared
  uncertainties[]     # ensemble spread, camera gaps, 311 bias, model tier
  requires_human_ack  # always true for safety-critical actions
```

### 9.4 Guardrails

- Agent proposes; humans dispose.
- Every recommendation cites at least one model artifact or observation id.
- No SMS/public alert hooks without explicit product + legal enablement.

---

## 10. Innovation research — additional architectures worth building

External patterns (FloodNet NYCEM feeds, urban flood digital twins, multi-agent flood watch
systems, multimodal social-media depth extraction) suggest several high-leverage additions
beyond the current spine. Ranked for product fit:

### 10.1 FloodNet IoT street-depth layer (high priority)

NYU/CUNY/NYC **FloodNet** (~400 street sensors) already feeds NYCEM situational awareness with
minute-scale depth. Pairing FloodNet with Earth-2 χ and 311 closes the “model vs street inches”
gap that cameras and complaints alone cannot. Product: sensor pins, depth time series in the
twin, triage boosts, and post-event calibration targets for PhysicsNeMo surrogates.

### 10.2 Multi-agent specialization (high priority)

Literature on flood MAS / ReAct multimodal agents shows gains from **specialized roles**
(noise filter, sensor validation, incident clustering, geocoding, triage) with cross-checks to
cut false alarms. Map that onto our tools: TriageAgent (311), PerceptionAgent (Cosmos),
ScenarioAgent (intervene/re-sim), StagingAgent (cuOpt), Coordinator (OpsBrief). Same UI; clearer
failure domains.

### 10.3 Equity & underreporting architecture (high priority)

311 is biased by language access, trust, and time. FloodNet placement research already uses
hazard × exposure × vulnerability. Product: social-vulnerability / basement-apartment /
elderly-density overlays; **underreporting-gap** layer (high χ, low complaint history); triage
weights that pull resources toward high-need tracts even when the inbox is quiet.

### 10.4 Critical infrastructure & mobility exposure (medium–high)

HIFLD substations, hospitals/dialysis, MTA ridership-weighted stations, AADT arterials — score
not only “where water is” but “what breaks if this ponding lasts 2 hours.” Feeds triage,
cuOpt constraints, and intervention ROI (“protect this station entrance first”).

### 10.5 Soft-data assimilation / confidence veil (medium)

Treat 311, Cosmos, and FloodNet as **soft observations** that update a confidence / likelihood
field over χ without silently rewriting physics. Conflict badges become first-class; ensemble
spread × observation agreement drives the “confidence veil” in UX.

### 10.6 Lifecycle twin: prepare → respond → recover (medium)

UFDT frameworks emphasize the full emergency lifecycle, not only peak hour. Extend SceneState
with phase; recovery mode tracks residual ponding, 311 reopen rates, and after-action
intervention performance (did the pump staging actually cut Δχ / complaints?).

### 10.7 Multimodal citizen / social evidence (medium, governance-heavy)

Agents that extract location + approximate depth from social images/text can densify evidence
between sensors — with severe bias and authenticity risks. Gate behind verification agents;
prefer opt-in civic channels (e.g. MyCoast / Flood Watch neighborhood reports) over raw scrape.

### 10.8 Power–telecom–flood coupling (exploratory)

Flash floods cascade into outages that disable pumps, signals, and cameras. A thin dependency
graph (substation → pump → catchment) lets the agent warn when an intervention assumes power
that χ + outage feeds say may be dark.

### 10.9 Generative training flywheel (exploratory)

Cosmos world-generation + CorrDiff extremes synthesize rare canyon viewpoints and storm
textures to train water/jeopardy detectors — never as live truth. Closes data scarcity for
Ida-like cloudbursts.

### 10.10 “What should we build by 2035?” planning studio (exploratory)

Reuse the intervention loop for **capital planning**: permanent GI / conveyance portfolios
against HENS counterfactual seasons; score equity-weighted risk reduction — Earth-2 planning
mode as a municipal studio, not only a storm dashboard.

### 10.11 Phone AR street overlay (high — new research)

Field crews and community meetings point a phone at the canyon and see χ / ponding proxies /
PrepPriors as AR “ghosts” (JaxTwin-style living-shoreline AR adapted to flash-flood streets).
Hooks: Omniverse mobile / AR export of SceneState; optional Cosmos depth cues.

### 10.12 XR tabletop & evacuation rehearsal (medium — new research)

EOC drills and public VR walkthroughs of Ida-like pulses with optional agent-based evacuation
flows (RIVERS / RESIST patterns). Same twin SceneState; add drill mode + crowd/egress overlays.

### 10.13 Community co-design values layer (high — new research)

Residents mark what to protect and rank intervention preferences (CHORUS-style). Especially
relevant for Jamaica Bay partner ecosystems. Feeds equity weights and CIP prioritization —
not only expert χ.

### 10.14 Compound flood modes (high — new research)

Extend beyond pluvial-only forcing to coincident **tide / surge / backwater** so coastal
Queens events are not rain-only. Earth-2 atmospheres + coastal boundary conditions into
SWMM / 2D / χ factors.

### 10.15 Sentinel-1 / SAR water-extent corroboration (medium — new research)

Cloudy-weather and post-event water footprints from SAR to validate hotspots and support
insurance/gov validation packs alongside MRMS and FloodNet.

### 10.16 Continuous after-action scorecard (medium — new research)

Each storm auto-runs Learn mode: predicted vs FloodNet/311/Cosmos, intervention Δ, equity
gaps. Agent drafts a scorecard PDF — trust, lineage, and sales artifact in one.

### 10.17 Federated multi-city recipe packs (exploratory — new research)

Swap NYC recipes (bbox, DEM, 311-like feeds, CorrDiff domain) for other cities without
forking the spine — white-label municipal expansion.

### 10.18 Nature-based solution design sandbox (medium — new research)

Place wetlands, bioswales, living edges in twin/AR; compare cost, Δχ, and co-benefits
(heat / carbon proxies) for planners and developers.

Structured backlog with sector tags: `innovation_backlog.py`.

---

## 11. UX architecture

### 11.1 Principles

1. **One composition first** — hero is the living storm map (or twin street), not a KPI wall.
2. **Time and possibility are primary axes** — lead slider + ensemble/storyline scrubber.
3. **Pivot, don’t fork** — map and twin share SceneState; interventions persist across views.
4. **Explain before alarm** — factor inspector, Cosmos captions, triage reasons, disclaimers.
5. **Ground with observations** — MRMS, 311, FloodNet, and Cosmos as compare/evidence modes.
6. **Mode switch is explicit** — **Learn ↔ Prep**, plus Replay / Intervene / Triage skins.

### 11.2 Core interactions

| Interaction | Behavior |
| --- | --- |
| Lead scrub | Animate Earth-2 precip → susceptibility → hotspots |
| Ensemble scrub | Swap member; morph susceptibility and disruption |
| Factor inspect | Click cell / neighborhood → stacked contribution bars |
| Compare | Side-by-side Earth-2 \| MRMS; optional diff |
| **311 layer / inbox** | Toggle reports; open ranked triage queue |
| **Enter twin** | Fly from map hotspot or 311 pin into Omniverse canyon |
| **Place intervention** | Drop pump / GI / closure; queue re-sim |
| **Before / after** | Diff χ and disruption after intervention run |
| **Cosmos evidence** | Toggle camera detections + jeopardy pins |
| **Learn ↔ Prep** | Flip product mode; carry priors from failures into the next storm |
| **Horizon scrub** | Nowcast→short-range continuum with StormScope / FCN3 seam |
| **Ask agent** | “Triage the new 311s” / “What should we stage?” → OpsBrief |
| Ops handoff* | Export flooded-edge graph → cuOpt routing |

### 11.3 Creative tech moments

- **CorrDiff reveal** — morph coarse Earth-2 cells into km-scale structure (labeled generative).
- **Counterfactual theater** — HENS members as nearby atmospheres on the same city fabric.
- **Map → twin dive** — continuous camera through the rain volume into the flooded block.
- **Intervention scrub** — timeline of “city as-is” vs “city with staged pumps + cleaned basins.”
- **Bus-cam truth ribbon** — Cosmos detections along a bus route overlaid on χ.
- **311 triage pulse** — inbox cards bloom on the map as scores flip critical.
- **Silence map** — places the model fears but citizens rarely call.
- **Agent glass** — floating brief anchored to the twin asset or 311 cluster under discussion.

### 11.4 UX innovation catalog — visuals, engagement, ease of use

Research on flood story UIs, uncertainty maps, and hazard geodashboards converges on a
rule we already state: **guide first, then let experts dive**. Avoid a wall of linked
charts; use progressive disclosure, recognizable places, and explicit uncertainty.

| Addition | UX job | What it feels like |
| --- | --- | --- |
| **Guided story bookmarks** | Ease + engagement | “Play Ida” walks camera + visual presets (overview → peak → 311 → twin dive). Users can leave the rails, inspect, and resume. |
| **Role skins** | Ease | Public / Ops / Analyst / Planner / Field see different defaults and hide advanced clutter (`ux_engagement.py`). |
| **Ask bar** | Ease + engagement | Natural-language entry to agent tools: “Triage new 311s”, “Will my block flood?”, “Stage pumps.” |
| **My block** | Engagement | Address search → plain-language caption + optional twin dive to *their* canyon, not abstract borough choropleth. |
| **Confidence veil** | Trust | Ensemble spread / observation conflict as a first-class visual (sequential or dual-ended), never unexplained neon red. |
| **Cinematic replay** | Visuals | Timed choreography of leads with subtle motion (rain veil, χ bloom) — 2–3 intentional motions, not dashboard jitter. |
| **Morph compares** | Visuals | Crossfade Earth-2↔MRMS, baseline↔intervention, coarse↔CorrDiff instead of tiny side-by-side panes by default. |
| **Calm urgency** | Engagement | Triage pulse uses motion + priority color sparingly; critical cards earn attention, medium ones don’t strobe. |
| **Glanceable ops cards** | Ease | One card = one decision (where / when / why / cite). Tap opens twin or ack. |
| **Field / one-thumb mode** | Ease | Large targets, offline pin list, navigate-to-next-critical, evidence snap — for DEP/OEM on site. |
| **Collaborative brief handoff** | Ease | Shared SceneState link + OpsBrief annotation; “follow my camera” for multi-agency calls. |
| **Landmark-first labels** | Ease | Orient with stations, parks, parkways people know — then grid coordinates for analysts. |
| **Plain language + i18n** | Ease + equity | Auto captions under jargon (“relative flood susceptibility, not water depth”); ES/ZH/BN toggles for public/field. |
| **Inspect-anywhere** | Ease | Click terrain/building in twin → depth proxy, factors, nearest 311/FloodNet/Cosmos — story research’s strongest delight. |
| **Save / share vignette** | Engagement | Export a 15s story clip or still with attributions for briefings (not social virality theater). |
| **Accessibility** | Ease | Keyboard story nav, non-color priority glyphs, reduced-motion mode that keeps meaning. |
| **Empty-state coaching** | Ease | First-run: three beats only (play storm → open triage → ask agent). No layer museum on day one. |
| **After-action time machine** | Engagement | Scrub “what we did” vs “what happened” in recovery phase — closes the learning loop emotionally. |

**Anti-patterns to avoid**

- Geodashboard bingo: eight linked charts fighting the map.
- Alarm fatigue: everything red, everything pulsing.
- Expert chrome for public skins (ensemble member IDs, SWMM node codes).
- Uncertainty as muddy grey that people ignore — use legible dual-ended / sequential encodings.
- Twin novelty without a job (pretty water with no triage/intervene/ask path back).

Contracts: `ux_engagement.py` (`GuidedStory`, `VisualPreset`, `RoleWorkspace`, example Ida story).

---

## 12. Implementation map (repo)

| Module / asset | Responsibility |
| --- | --- |
| `docs/PRODUCT_ARCHITECTURE.md` | This document |
| `scripts/run_earth2_forecast.py` | Earth2Studio forecast generation |
| `forecast.py` | Clip / normalize `tp` → NYC forcing NetCDF |
| `hydrology.py` | Factor stack + susceptibility composition |
| `preprocessing.py` | DEM, wetness, land mask, terrain screening |
| `swmm.py` | Ensemble hydraulics bridge |
| `mrms_qpe_qa.py` | Observed precip QA layers |
| `scripts/build_ida_v0_map.py` | Interactive map + assets (includes 311 layer) |
| `validation.py` | 311 exploratory spatial overlap |
| `reports_311.py` | 311 report schema + explainable triage scoring |
| `digital_twin.py` | SceneState + map⇄twin pivot contracts |
| `interventions.py` | Intervention catalog, scenario apply, diff metrics |
| `perception_cosmos.py` | Cosmos 3 observation / jeopardy schemas |
| `agent_ops.py` | OpsBrief + tool surface (incl. 311 triage + learn/prep tools) |
| `earth2_horizons.py` | Earth-2 forecast ladder + FailureSignature / PrepPrior contracts |
| `ux_engagement.py` | Guided stories, visual presets, role skins |
| `sector_packages.py` | Multi-sector GTM packages (gov, OEM, RE, insurance, …) |
| `innovation_backlog.py` | Prioritized innovation backlog (incl. AR/XR, compound flood, SAR, co-design) |
| `nvidia_stack_extensions.py` | Broader NVIDIA apps + sector product-branch blueprints |

Contract modules define stable data shapes now; runtime Omniverse / Cosmos / LLM / FloodNet
wiring is staged on the roadmap.

---

## 13. Maturity roadmap

| Stage | Outcome |
| --- | --- |
| **v0 (now)** | Earth-2 Ida precip → map with 311 markers; terrain/infra; MRMS QA; factor-stack χ; contracts for twin / intervene / Cosmos / 311 triage / agent |
| **v1** | χ on map; factor inspector; Earth-2-driven end-to-end; triage panel; guided Ida story; Learn mode failure mining on Ida |
| **v2** | CorrDiff + SFNO ensembles; FloodNet; 2D intervention re-sim; ask bar; Prep priors applied to short-range forecasts |
| **v3** | StormScope nowcast blend; Omniverse twin; PhysicsNeMo surrogate; Cosmos pilot; Learn↔Prep seam in UX |
| **v4** | Multi-agent ops; live Cosmos Edge + FloodNet; cuOpt staging; field mode; continuous nowcast→short-range ops loop |

---

## 14. Guardrails

- Label every layer: forecast vs observation vs index vs heuristic vs camera vs complaint.
- Never present \(\chi\) as probability or depth without calibration evidence.
- Intervention diffs are experiments until engineering-grade models are certified.
- 311 triage and Cosmos detections are decision support — not autonomous alerts.
- Treat complaint silence as ambiguous; pair with sensors and equity overlays.
- Agent recommends with citations; humans acknowledge safety-critical actions.
- Sector packages are GTM skins — they do not create filed rating models, appraisals, or
  autonomous warnings without explicit certification and legal enablement.
- Keep Earth2Studio / Cosmos install/docs separate; do not vendor NVIDIA upstream by default.
- Prefer open NYC/NOAA/USGS/FloodNet data with retained attribution; camera access is
  policy-gated and not assumed in open demos.

---

## 15. Multi-sector packaging (advertisable verticals)

Market demand spans emergency managers (live “where is it flooding / in 24 h?”), insurers
(portfolio + parametric awareness), real estate and lenders (collateral narratives), and
municipal planning (siting & CIP). Competitors often sell **one** of: static hazard grids,
live maps, or underwriting scores. This product advertises **event-conditional urban impact
on a Learn↔Prep twin** — then skins outputs per buyer.

### 15.1 Shared spine (sell once, configure often)

Earth-2 ladder → χ factors → map⇄twin → interventions → 311/FloodNet/Cosmos → agent →
cuOpt. Sector packages only change: default mode, role skin, featured layers, exports, SLAs.

### 15.2 Vertical packages

| Sector | Pitch (one line) | Must-have additions |
| --- | --- | --- |
| **Gov planning / capital** | Stress-test GI & conveyance portfolios on Earth-2 counterfactuals with equity-weighted Δ risk. | HENS studio, intervention ROI, equity/silence maps, CIP export |
| **Emergency response** | 0–24 h hotspot → 311 triage → pump staging with camera/sensor corroboration. | StormScope blend, triage inbox, OpsBrief, field mode, collab handoff |
| **Real estate** | Parcel + street-canyon storylines and mitigation what-ifs for IC / tenant narratives. | My-block, twin dive, story export, plain-language captions |
| **Insurance / parametric** | Ensemble footprints + street evidence for portfolio watch and trigger *research*. | Portfolio overlay, P10/P90, hindcast validation, trigger sandbox (non-binding) |
| **Transit / utilities** | Watchlists on ridership-weighted stations, pumps, substations from past failures. | FailureSignatures, PrepPriors, network controls, power–flood coupling |
| **Lending / disclosure** | Named weather-analogy stress narratives for collateral packs with lineage. | Portfolio geocode, stress tables, limitation statements, mitigation credit stories |

Full pitch sheets, API hooks, and compliance blurbs: `sector_packages.py`.

### 15.3 Cross-sell motions that work

1. **OEM win → planning upsell** — after a storm, Learn-mode after-action becomes next year’s CIP study.  
2. **RE diligence → insurance/lending** — same parcel dossier feeds broker and credit committees.  
3. **Transit asset watch → EOC** — PrepPriors drop into emergency triage during the event.  
4. **Municipal parametric interest** — FloodNet + χ area metrics as *research* inputs toward triggers (partner with carrier; we stay data/UX).

### 15.4 What not to over-claim in ads

| Sector | Safe claim | Avoid |
| --- | --- | --- |
| Gov | “Explore intervention scenarios” | “Certified design flood elevations” |
| Emergency | “Decision support for staging” | “Automated public alerts” |
| Real estate | “Site narrative & mitigation options” | “Flood zone determination / valuation” |
| Insurance | “Portfolio situational awareness” | “Filed rating / binding parametric trigger” |
| Lending | “Diligence appendix with uncertainty” | “Regulatory capital number” |

### 15.5 Packaging extras that unlock sales

Encoded in `sector_packages.PACKAGING_EXTRAS`:

- **White-label story player** — agency or REIT brand on guided Ida/future-storm tours.  
- **Portfolio CSV / API ingest** — drop policy or property IDs; get watchlists back.  
- **Audit / lineage PDF** — every χ and triage score cites inputs (model committees love this).  
- **SLA tiers** — research replay vs near-real-time prep (nowcast latency, camera retention).  
- **Partner channels** — Earth-2/NVIDIA ecosystem, brokers, systems integrators for EOC GIS.  
- **AR field kit** — phone AR street overlay for OEM/field and community meetings (§10.11).  
- **XR drill pack** — tabletop / evacuation rehearsal scenes for EOC training (§10.12).

---

## 16. Broader NVIDIA applications & sector product branches

Skins (§15) share one deployable app. **Branches** (§16.2) are product-line forks that keep
the Learn↔Prep core but ship different UX, SLAs, NVIDIA add-ons, and monetization — or embed
as a module inside a city OS.

### 16.1 Creative NVIDIA stack angles (beyond Earth-2 + Cosmos)

| NVIDIA piece | Creative angle for this family | Best sectors |
| --- | --- | --- |
| **Earth-2 NIM** (FCN / CorrDiff / StormScope) | Weather-as-microservice; MetDesk-like ensemble speed for prep & insurance sets | OEM, insurance, planning |
| **PhysicsNeMo** | Urban inundation / SWMM / NBS surrogates that run like inference | Planning, transit, insurance |
| **Cosmos 3** (+ Reason) | Street eyes + temporal incident reasoning + synthetic rare floods | OEM, transit, RE |
| **Omniverse Smart City AI Blueprint** | SimReady city twin shared by flood, traffic, maintenance agents | Planning, OEM, transit |
| **Metropolis VSS** | NL query: “show flooded underpasses in the last hour” | OEM, transit, city OS |
| **NeMo / Nemotron** | OpsBrief, multilingual resident ask bar, ESG disclosure agents | All; lending/RE especially |
| **cuOpt** (deeper) | Pump fleets, bus detours, CAT adjuster tours on flooded graphs | OEM, transit, insurance |
| **Isaac + Cosmos synth** | Rare flooded-canyon labels when real video is scarce | OEM, transit |
| **Riva** | Hands-free field / accessible story voice | OEM, public |
| **RAPIDS / cuSpatial** | Interactive portfolio × χ joins at city scale | Insurance, lending |
| **TAO** | Lean edge CV for catch-basin / curb depth complements to Cosmos | OEM, transit |

Contracts: `nvidia_stack_extensions.py`.

**CityOS embed angle.** Position the flood spine as the **flood vertical** inside NVIDIA’s
Smart City AI Blueprint (Omniverse + Cosmos + NeMo + Metropolis) — same pattern SNCF/K2K use
for stations and traffic, specialized for pluvial impact.

### 16.2 Sector-specific product branches

| Product branch | Sector | Strategy | What it adds on top of the core |
| --- | --- | --- | --- |
| **FloodOps EOC** | Emergency | Vertical app | Metropolis VSS, Riva field voice, multi-fleet cuOpt, XR drills, pager SLAs |
| **Resilience Studio** | Gov planning | Vertical app | HENS UI, co-design values, NBS AR, CIP/grant narrative agent, compound flood |
| **ParcelStory** | Real estate | Vertical app | White-label stories, parcel dossier API, broker shares, AR site walks |
| **PortfolioRisk Weather** | Insurance | Vertical app | Portfolio ingest, P10/P90 rollups, validation packs, trigger sandbox, adjuster routing |
| **AssetGuard Transit** | Transit/utilities | Vertical app | Ridership asset graph, station CCTV VSS, network playbooks, power–flood warnings |
| **Collateral Climate Brief** | Lending | Vertical app | Batch collateral geocode, stress tables, lineage PDF, ESG Nemotron agent |
| **CityOS Flood Module** | City platform | Partner embed | Smart City twin share, cross-dept agents, NL camera query, federated boroughs |

**Branching rule.** Do not fork hydrology math per sector. Fork: default SceneState, agent
tool policy, NVIDIA add-ons, data connectors (portfolio CSV, SCADA, CCTV VMS), compliance
copy, and SLA. Shared core packages stay versioned together; vertical apps depend on
`nyc-flood-impact` as a library.

### 16.3 Adjacent creative applications (same models, new products)

| Idea | Hook |
| --- | --- |
| **Heat + flood compound “extremes desk”** | Earth-2 multi-hazard + urban twin for OEM seasonal planning |
| **Energy / outage desk** | MetDesk-style ensembles → substation & pump power risk (cuOpt + dependency graph) |
| **Airport / rail passenger brief** | Station twins + Metropolis crowd/flood agents (SNCF analogy) |
| **Retail / logistics last-mile** | Flooded-edge routing for delivery fleets during Prep windows |
| **Parametric muni finance** | FloodNet+χ research feeds for city parametric buyers (partner carrier) |
| **Resident concierge** | Nemotron + Riva: “Is my basement block on tonight’s watchlist?” with equity-safe language |

### 16.4 Recommended sequencing

1. Keep **one open core** (this repo) as the reference Learn↔Prep spine.  
2. Ship **FloodOps EOC** and **ParcelStory** first (clearest short-term vs narrative buyers).  
3. Add **PortfolioRisk Weather** API once ensemble+CorrDiff latency is production-grade.  
4. Embed as **CityOS Flood Module** with an SI / NVIDIA partner for multi-department deals.

### 16.5 Underused models & next-project seeds

A separate research note, [`docs/NEXT_PROJECT_RESEARCH.md`](NEXT_PROJECT_RESEARCH.md),
covers NVIDIA pieces **not** already on the spine: StormCast, Earth2Studio’s wider
diagnostic shelf, MeshGraphNet, DoMINO, NuRec/fVDB, Holoscan, NeMo Retriever,
Guardrails, Warp, cuGraph, Alpamayo, and Sionna.

**Recommended next build: Project Pulse** — StormCast km-scale convective nowcasts so
hourly cloudbursts are visible (the gap Ida v0 already names). Alternatives: Conduit
(graph surrogate), Capture (street-to-twin), Archive (plan librarian).
