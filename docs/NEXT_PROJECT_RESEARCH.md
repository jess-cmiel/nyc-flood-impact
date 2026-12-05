# Next-project research — underused NVIDIA models

The current architecture already plans Earth-2 (FCN/SFNO/CorrDiff/StormScope), Cosmos,
Metropolis, Omniverse, NeMo agents, cuOpt, Isaac synth, Riva, RAPIDS, and TAO.

This note covers **models that are real and underused** in urban flood / climate products,
and turns the strongest into candidate next projects. Contracts:
`src/nyc_flash_flood_case_study/underused_nvidia.py`.

## Recommended next project

**Project Pulse — convective street nowcast.**

Ida v0 is explicit: six-hour global AI precip cannot see extreme hourly peaks. NVIDIA
**StormCast** (PhysicsNeMo) is a generative emulator of km-scale convection-allowing models
(HRRR-class, ~3 km). Pair it with Earth2Studio's **temporal interpolation** diagnostic so
the product scrubber is hourly, not 6-hour blocks.

First slice: hindcast one Ida hour over South Queens; compare peak against MRMS 1 h and
the timing of 311 clusters. That single comparison tells you whether Pulse is a product
or a paper.

## Other seeds (ranked)

| Rank | Project | Underused NVIDIA piece | Why it is a product |
| ---: | --- | --- | --- |
| 1 | **Pulse** | StormCast + E2 diagnostics | Fixes the flash-flood time gap |
| 2 | **Conduit** | MeshGraphNet / X-MeshGraphNet | Flood on the sewer graph DEP actually operates |
| 3 | **Capture** | NuRec + fVDB | Photoreal block from bus/phone video for the twin |
| 4 | **Archive** | NeMo Retriever + Guardrails | Cited plan librarian; fastest non-physics win |

## Underused model shelf

| Model | Creative use here or nearby | Where it lands |
| --- | --- | --- |
| **StormCast** | Hourly convective pulses | Core next (Pulse) |
| **Earth2Studio diagnostics** (AR, cyclone, solar, temporal interp) | Regime labels; fill time gaps; energy+flood desk | Pulse + adjacent extremes desk |
| **MeshGraphNet** | Unstructured drainage surrogate | Conduit |
| **DoMINO** | Mesh-free fields on building STLs | ParcelStory add-on |
| **Warp** | Differentiable shallow water → optimal bioswale placement | Research after Conduit |
| **NuRec / fVDB** | Gaussian-splat street capture | Capture |
| **Holoscan** | Deterministic edge box fusing FloodNet + curb cam | CurbBox appliance |
| **NeMo Retriever** | OCR/layout RAG over drainage studies | Archive |
| **NeMo Guardrails** | Stop public agents from inventing depths or alerts | Gate on every resident branch |
| **cuGraph** | Who is disconnected if this station floods | AssetGuard |
| **Alpamayo** | Is this street drivable for a bus/AV at N inches | Adjacent transit/AV product |
| **Sionna** | Flooded streets that also lose small-cell coverage | Adjacent comms product |
| **Audio2Face** | Speaking brief avatar | Optional kiosk skin, not science |

## What not to chase next

- Another global FCN demo — the spine already has that path.
- A digital-human mascot before hourly rain is credible.
- A filed insurance rating model — PortfolioRisk stays research until actuarial partners exist.

## Suggested first two weeks of Pulse

1. Read the PhysicsNeMo StormCast example and Earth2Studio diagnostic list.
2. Define a South Queens 3 km window and one Ida valid time with MRMS 1 h.
3. Prototype rollout (even coarse) and a side-by-side peak map.
4. Only then decide whether Pulse replaces the short-horizon seam in FloodOps or stays a sibling repo.
