"""Underused NVIDIA models and candidate next-project seeds.

These are intentionally outside the already-planned Earth-2 / Cosmos / Metropolis /
cuOpt spine. Each entry names a creative application and a possible product seed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal


Fit = Literal["core_next", "sector_branch", "adjacent_product"]


@dataclass(frozen=True)
class UnderusedModel:
    model_id: str
    nvidia_name: str
    why_underused: str
    creative_application: str
    fit: Fit
    next_project_seed: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class NextProjectCandidate:
    project_id: str
    title: str
    thesis: str
    nvidia_stack: tuple[str, ...]
    why_now: str
    first_slice: str
    rank: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


UNDERUSED_MODELS: tuple[UnderusedModel, ...] = (
    UnderusedModel(
        model_id="stormcast",
        nvidia_name="PhysicsNeMo StormCast",
        why_underused="Km-scale convective diffusion emulator sits behind global FCN in most Earth-2 demos.",
        creative_application="Resolve 1-hour cloudburst pulses that 6 h global AI weather smears out (Ida's failure mode).",
        fit="core_next",
        next_project_seed="Project Pulse — convective street nowcast",
    ),
    UnderusedModel(
        model_id="e2_diagnostics",
        nvidia_name="Earth2Studio diagnostic catalog (temporal interpolation, atmospheric rivers, cyclone, solar)",
        why_underused="Apps stop at precip AFNO and ignore the rest of the diagnostic shelf.",
        creative_application="Interpolate 6 h leads to hourly flashiness; flag atmospheric-river / cyclone regimes; couple solar+flood for energy desks.",
        fit="core_next",
        next_project_seed="Project Pulse + a multi-hazard extremes desk",
    ),
    UnderusedModel(
        model_id="meshgraphnet",
        nvidia_name="PhysicsNeMo MeshGraphNet / X-MeshGraphNet",
        why_underused="Built for irregular meshes; flood products stay on rasters.",
        creative_application="Learn sewer/street-graph surcharge dynamics directly on NYC drainage topology.",
        fit="core_next",
        next_project_seed="Project Conduit — graph flood surrogate",
    ),
    UnderusedModel(
        model_id="domino",
        nvidia_name="PhysicsNeMo DoMINO",
        why_underused="Known for automotive aero; mesh-free point operators transfer to buildings.",
        creative_application="Parcel STL in, wind/pressure/splash fields out — no remesh per building for RE/insurance.",
        fit="sector_branch",
        next_project_seed="ParcelStory physics add-on",
    ),
    UnderusedModel(
        model_id="nurec_fvdb",
        nvidia_name="NuRec + fVDB Gaussian splatting",
        why_underused="Treated as an AV reconstruction stack, not a civic twin capture tool.",
        creative_application="Turn bus/drone/phone video into a photoreal street twin you can flood in Omniverse.",
        fit="sector_branch",
        next_project_seed="Project Capture — street-to-twin",
    ),
    UnderusedModel(
        model_id="holoscan",
        nvidia_name="Holoscan SDK",
        why_underused="Pigeonholed as medical/industrial edge, not municipal sensors.",
        creative_application="FloodNet + curb camera fusion appliance with deterministic low-latency pipelines.",
        fit="adjacent_product",
        next_project_seed="Project CurbBox — edge flood sensor",
    ),
    UnderusedModel(
        model_id="nemo_retriever",
        nvidia_name="NeMo Retriever (OCR, layout, embeddings)",
        why_underused="RAG is generic; flood teams still grep PDFs of drainage studies.",
        creative_application="Agent that cites as-builts, FEMA texts, and DEP plans next to a live χ cell.",
        fit="sector_branch",
        next_project_seed="Project Archive — plan librarian for Resilience Studio",
    ),
    UnderusedModel(
        model_id="nemoguard",
        nvidia_name="NeMo Guardrails / NemoGuard NIMs",
        why_underused="Safety models are bolted onto chatbots, not hazard UX.",
        creative_application="Block the public agent from stating depths, alerts, or insurance determinations.",
        fit="core_next",
        next_project_seed="Required gate for any resident-facing branch",
    ),
    UnderusedModel(
        model_id="alpamayo",
        nvidia_name="Alpamayo driving VLA",
        why_underused="Autonomous-driving reasoning never meets flood operations.",
        creative_application="Score whether a bus or AV can traverse a street at a predicted ponding depth.",
        fit="adjacent_product",
        next_project_seed="Project Drivable — transit/AV wet-road policy",
    ),
    UnderusedModel(
        model_id="warp",
        nvidia_name="NVIDIA Warp",
        why_underused="Differentiable GPU physics is a research toy versus black-box surrogates.",
        creative_application="Backprop through a shallow-water kernel to place bioswales where they most cut depth.",
        fit="core_next",
        next_project_seed="Project Gradient City — differentiable interventions",
    ),
    UnderusedModel(
        model_id="cugraph",
        nvidia_name="cuGraph",
        why_underused="cuOpt routes vehicles; graph centrality of a flooded network is ignored.",
        creative_application="Which subway complex or arterial, if lost, disconnects the most people?",
        fit="sector_branch",
        next_project_seed="AssetGuard criticality layer",
    ),
    UnderusedModel(
        model_id="sionna",
        nvidia_name="Sionna",
        why_underused="6G ray tracing is telecom R&D, not disaster consequence.",
        creative_application="Map where street flooding also knocks out small-cell / Wi-Fi coverage.",
        fit="adjacent_product",
        next_project_seed="Project Dark Block — flood × comms",
    ),
    UnderusedModel(
        model_id="audio2face",
        nvidia_name="Audio2Face / ACE avatars",
        why_underused="Digital humans are marketing, rarely tied to hazard briefs.",
        creative_application="EOC or lobby avatar that speaks a cited OpsBrief with lip-sync — optional, not science.",
        fit="sector_branch",
        next_project_seed="ParcelStory / public kiosk skin only",
    ),
)


NEXT_PROJECT_CANDIDATES: tuple[NextProjectCandidate, ...] = (
    NextProjectCandidate(
        project_id="pulse",
        title="Project Pulse — convective street nowcast",
        thesis="Use StormCast (and temporal-interpolation diagnostics) so NYC flash floods are hourly, not 6-hour smears.",
        nvidia_stack=("stormcast", "e2_diagnostics", "corrdiff", "physics_nemo"),
        why_now="Ida v0 already documents that 6 h FCN cannot see extreme hourly peaks — this is the scientific gap.",
        first_slice="Hindcast one Ida hour at ~3 km over South Queens; compare peak vs MRMS 1 h and 311 timing.",
        rank=1,
    ),
    NextProjectCandidate(
        project_id="conduit",
        title="Project Conduit — graph flood surrogate",
        thesis="MeshGraphNet on catch-basin/sewer graphs replaces raster χ where the city is a network.",
        nvidia_stack=("meshgraphnet", "warp", "cugraph"),
        why_now="DEP interventions (pumps, cleaned basins) act on graphs, not pixels.",
        first_slice="Toy South-Queens subgraph: predict node surcharge from Earth-2 hourly precip.",
        rank=2,
    ),
    NextProjectCandidate(
        project_id="capture",
        title="Project Capture — street-to-twin",
        thesis="NuRec/fVDB turns bus and phone video into a floodable photoreal block for ParcelStory and field AR.",
        nvidia_stack=("nurec", "fvdb", "omniverse", "cosmos"),
        why_now="Twin UX is blocked on content, not on weather models.",
        first_slice="Reconstruct one Jamaica corridor block; drape a χ texture.",
        rank=3,
    ),
    NextProjectCandidate(
        project_id="archive",
        title="Project Archive — plan librarian",
        thesis="NeMo Retriever lets the agent cite drainage plans and codes beside a hotspot, with Guardrails on claims.",
        nvidia_stack=("nemo_retriever", "nemoguard", "nemotron"),
        why_now="Fastest path to a new product surface without new physics.",
        first_slice="Index a public flood-study PDF set; answer 'why this basin?' with citations.",
        rank=4,
    ),
)


def recommended_next() -> NextProjectCandidate:
    return min(NEXT_PROJECT_CANDIDATES, key=lambda item: item.rank)


def underused_summary() -> list[dict[str, str]]:
    return [
        {
            "id": item.model_id,
            "name": item.nvidia_name,
            "application": item.creative_application,
            "seed": item.next_project_seed,
        }
        for item in UNDERUSED_MODELS
    ]


__all__ = [
    "NEXT_PROJECT_CANDIDATES",
    "UNDERUSED_MODELS",
    "NextProjectCandidate",
    "UnderusedModel",
    "recommended_next",
    "underused_summary",
]
