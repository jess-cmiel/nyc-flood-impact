"""Creative NVIDIA stack applications and sector product-branch blueprints.

Beyond Earth-2 + Cosmos already in the spine: Metropolis, NeMo/Nemotron, Smart City
Blueprint, NIM weather microservices, Isaac synthetic data, Riva, deeper cuOpt.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


BranchStrategy = Literal["shared_skin", "vertical_app", "partner_embed"]


@dataclass(frozen=True)
class NvidiaCapability:
    """One NVIDIA platform/model and how it extends this product family."""

    capability_id: str
    nvidia_product: str
    creative_angle: str
    flood_product_use: str
    best_sectors: tuple[str, ...]
    maturity: Literal["in_spine", "near_term", "branch_specific", "exploratory"]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SectorProductBranch:
    """How a sector-specific version would branch from the shared core."""

    branch_id: str
    product_name: str
    sector_id: str
    strategy: BranchStrategy
    tagline: str
    core_modules_reused: tuple[str, ...]
    branch_only_capabilities: tuple[str, ...]
    nvidia_stack: tuple[str, ...]
    primary_persona: str
    monetization_hint: str
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


NVIDIA_CAPABILITIES: tuple[NvidiaCapability, ...] = (
    NvidiaCapability(
        capability_id="earth2_nim",
        nvidia_product="Earth-2 FourCastNet / CorrDiff / StormScope NIM",
        creative_angle="Weather-as-a-microservice: swap horizons without rewriting the app.",
        flood_product_use="Prep ladder inference; insurance large-ensemble risk sets; energy-desk style speed.",
        best_sectors=("emergency_response", "insurance", "gov_planning"),
        maturity="in_spine",
    ),
    NvidiaCapability(
        capability_id="physics_nemo",
        nvidia_product="PhysicsNeMo",
        creative_angle="Train urban surrogates that feel like physics but run like inference.",
        flood_product_use="Inundation/SWMM surrogates; custom precip diagnostics; NBS co-benefit proxies.",
        best_sectors=("gov_planning", "transit_utilities", "insurance"),
        maturity="in_spine",
    ),
    NvidiaCapability(
        capability_id="cosmos3",
        nvidia_product="Cosmos 3 (VLM / Edge / world models)",
        creative_angle="Eyes on the street + synthetic rare floods for training.",
        flood_product_use="Bus/curb water & jeopardy; synthetic storm views; Reason for temporal incident logic.",
        best_sectors=("emergency_response", "transit_utilities", "real_estate"),
        maturity="in_spine",
    ),
    NvidiaCapability(
        capability_id="omniverse_smart_city",
        nvidia_product="Omniverse Blueprint for Smart City AI",
        creative_angle="City-scale SimReady twin shared by flood, traffic, and maintenance agents.",
        flood_product_use="Map⇄twin; multi-agency collab; station/facility twins (SNCF-style ops).",
        best_sectors=("gov_planning", "emergency_response", "transit_utilities"),
        maturity="near_term",
    ),
    NvidiaCapability(
        capability_id="metropolis_vss",
        nvidia_product="Metropolis + Video Search & Summarization (VSS)",
        creative_angle="Natural-language query over city cameras: 'show flooded underpasses last hour'.",
        flood_product_use="Camera evidence inbox; incident search; pair with 311 triage.",
        best_sectors=("emergency_response", "transit_utilities", "gov_planning"),
        maturity="branch_specific",
    ),
    NvidiaCapability(
        capability_id="nemo_nemotron",
        nvidia_product="NeMo / Nemotron agents",
        creative_angle="Domain-tuned ops, ESG, and resident-service agents on the same twin.",
        flood_product_use="OpsBrief; resident multilingual ask bar; ESG flood disclosure agents.",
        best_sectors=("emergency_response", "lending_capital", "gov_planning", "real_estate"),
        maturity="near_term",
    ),
    NvidiaCapability(
        capability_id="cuopt_deep",
        nvidia_product="cuOpt",
        creative_angle="Not just routes — optimize pump fleets, bus detours, and inspection tours under flooded edges.",
        flood_product_use="Staging; transit reroutes; insurance CAT field adjuster routing.",
        best_sectors=("emergency_response", "transit_utilities", "insurance"),
        maturity="in_spine",
    ),
    NvidiaCapability(
        capability_id="isaac_synth",
        nvidia_product="Isaac Sim (+ Cosmos synth)",
        creative_angle="Generate rare flooded-canyon training scenes when real labels are scarce.",
        flood_product_use="VLM water/jeopardy fine-tunes; Metropolis detector training.",
        best_sectors=("emergency_response", "transit_utilities"),
        maturity="exploratory",
    ),
    NvidiaCapability(
        capability_id="riva_voice",
        nvidia_product="Riva speech AI",
        creative_angle="Hands-free field and EOC voice: 'Ack critical 311 near me'.",
        flood_product_use="Field mode voice; accessible public story narration.",
        best_sectors=("emergency_response", "gov_planning"),
        maturity="exploratory",
    ),
    NvidiaCapability(
        capability_id="rapids",
        nvidia_product="RAPIDS / cuSpatial",
        creative_angle="City-scale portfolio joins and spatial ETL at interactive latency.",
        flood_product_use="Insurance/lending portfolio overlays; multi-borough χ joins.",
        best_sectors=("insurance", "lending_capital", "gov_planning"),
        maturity="near_term",
    ),
    NvidiaCapability(
        capability_id="tao_cv",
        nvidia_product="TAO Toolkit",
        creative_angle="Fine-tune lean CV models for catch-basin overflow / street depth cues on edge.",
        flood_product_use="Complement Cosmos with cheaper always-on curb detectors.",
        best_sectors=("emergency_response", "transit_utilities"),
        maturity="exploratory",
    ),
)


SECTOR_BRANCHES: tuple[SectorProductBranch, ...] = (
    SectorProductBranch(
        branch_id="floodops_eoc",
        product_name="FloodOps EOC",
        sector_id="emergency_response",
        strategy="vertical_app",
        tagline="0–24 h urban flood command: nowcast → triage → stage → corroborate.",
        core_modules_reused=("earth2_horizons", "hydrology", "reports_311", "agent_ops", "digital_twin"),
        branch_only_capabilities=(
            "Metropolis VSS camera search",
            "Riva voice field mode",
            "cuOpt multi-fleet staging",
            "XR drill pack",
            "Live SLA / pager integrations",
        ),
        nvidia_stack=("stormscope", "fcn3_nim", "cosmos_edge", "metropolis_vss", "cuopt", "riva", "nemotron"),
        primary_persona="EOC / OEM ops",
        monetization_hint="SaaS + on-prem GPU appliance for EOCs; per-camera / per-seat tiers.",
    ),
    SectorProductBranch(
        branch_id="resilience_studio",
        product_name="Resilience Studio",
        sector_id="gov_planning",
        strategy="vertical_app",
        tagline="Capital & nature-based what-ifs on Earth-2 counterfactuals with equity scores.",
        core_modules_reused=("hydrology", "interventions", "earth2_horizons", "ux_engagement", "digital_twin"),
        branch_only_capabilities=(
            "HENS planning seasons UI",
            "Community co-design values layer",
            "NBS AR sandbox",
            "CIP export / grant narrative generator",
            "Compound flood scenarios",
        ),
        nvidia_stack=("hens", "corrdiff", "physics_nemo", "omniverse", "nemotron"),
        primary_persona="Resilience / DEP capital planner",
        monetization_hint="Annual municipal license + professional services for twin build-out.",
    ),
    SectorProductBranch(
        branch_id="parcelstory",
        product_name="ParcelStory",
        sector_id="real_estate",
        strategy="vertical_app",
        tagline="Investor-ready street-canyon flood narratives and mitigation morphs.",
        core_modules_reused=("hydrology", "digital_twin", "ux_engagement", "interventions"),
        branch_only_capabilities=(
            "White-label story player",
            "Parcel dossier PDF/API",
            "Broker share links",
            "AR site walkthrough",
            "Plain-language i18n captions",
        ),
        nvidia_stack=("corrdiff", "omniverse", "cosmos", "nemotron"),
        primary_persona="Developer / asset manager",
        monetization_hint="Per-parcel / per-portfolio subscriptions; white-label for brokerages.",
    ),
    SectorProductBranch(
        branch_id="portfoliorisk_wx",
        product_name="PortfolioRisk Weather",
        sector_id="insurance",
        strategy="vertical_app",
        tagline="Ensemble urban footprints + street evidence for watchlists and trigger research.",
        core_modules_reused=("earth2_horizons", "hydrology", "perception_cosmos", "reports_311"),
        branch_only_capabilities=(
            "Portfolio ingest API",
            "P10/P90 exposure rollups",
            "Hindcast validation packs",
            "Parametric trigger sandbox (non-binding)",
            "RAPIDS portfolio spatial joins",
            "Adjuster cuOpt routing after events",
        ),
        nvidia_stack=("fcn3_nim", "corrdiff_nim", "sfno_ensembles", "rapids", "cuopt"),
        primary_persona="Cat / portfolio analyst",
        monetization_hint="Data API + workbench seats; partner channel via brokers/reinsurers.",
        notes="Stay clear of filed rating claims unless actuarially certified.",
    ),
    SectorProductBranch(
        branch_id="assetguard_transit",
        product_name="AssetGuard Transit",
        sector_id="transit_utilities",
        strategy="vertical_app",
        tagline="Learn failures on stations/pumps; Prep watchlists before the next pulse.",
        core_modules_reused=("earth2_horizons", "digital_twin", "interventions", "agent_ops"),
        branch_only_capabilities=(
            "Ridership-weighted asset graph",
            "Metropolis station CCTV VSS",
            "Network control playbooks",
            "Power–flood dependency warnings",
            "SCADA-aware staging hints (policy-gated)",
        ),
        nvidia_stack=("cosmos", "metropolis_vss", "omniverse", "cuopt", "physics_nemo"),
        primary_persona="MTA / utility ops",
        monetization_hint="Enterprise license per agency + integration SOWs.",
    ),
    SectorProductBranch(
        branch_id="collateral_climate",
        product_name="Collateral Climate Brief",
        sector_id="lending_capital",
        strategy="vertical_app",
        tagline="Named weather-analogy stress narratives with lineage for credit files.",
        core_modules_reused=("hydrology", "earth2_horizons", "ux_engagement", "sector_packages"),
        branch_only_capabilities=(
            "Collateral geocode batch",
            "Stress tables under analogies",
            "Lineage / limitation PDF",
            "ESG Nemotron disclosure agent",
            "Mitigation credit storytelling",
        ),
        nvidia_stack=("corrdiff", "hens", "nemotron", "rapids"),
        primary_persona="CRE credit / climate risk",
        monetization_hint="Per-loan briefs + bank seat licenses; auditor-friendly exports.",
    ),
    SectorProductBranch(
        branch_id="cityos_flood_module",
        product_name="CityOS Flood Module",
        sector_id="gov_planning",
        strategy="partner_embed",
        tagline="Embed Learn↔Prep flood intelligence into a Smart City AI / Metropolis stack.",
        core_modules_reused=("digital_twin", "agent_ops", "reports_311", "perception_cosmos"),
        branch_only_capabilities=(
            "Smart City Blueprint twin share",
            "Cross-department agents (flood + traffic + maintenance)",
            "Natural-language camera query",
            "Federated multi-borough recipes",
        ),
        nvidia_stack=("omniverse_smart_city", "metropolis_vss", "cosmos", "nemo", "earth2"),
        primary_persona="City CIO / innovation office",
        monetization_hint="Platform module fee inside SI / NVIDIA partner deployments.",
        notes="Position as the flood vertical inside Omniverse Smart City AI Blueprint.",
    ),
)


def capabilities_for_sector(sector_id: str) -> list[NvidiaCapability]:
    return [item for item in NVIDIA_CAPABILITIES if sector_id in item.best_sectors]


def branches_for_sector(sector_id: str) -> list[SectorProductBranch]:
    return [branch for branch in SECTOR_BRANCHES if branch.sector_id == sector_id]


def nvidia_extension_summary() -> list[dict[str, str]]:
    return [
        {
            "id": item.capability_id,
            "product": item.nvidia_product,
            "angle": item.creative_angle,
            "maturity": item.maturity,
        }
        for item in NVIDIA_CAPABILITIES
    ]


def branch_pitch_sheet() -> list[dict[str, str]]:
    return [
        {
            "product": branch.product_name,
            "sector": branch.sector_id,
            "tagline": branch.tagline,
            "strategy": branch.strategy,
        }
        for branch in SECTOR_BRANCHES
    ]


__all__ = [
    "BranchStrategy",
    "NVIDIA_CAPABILITIES",
    "NvidiaCapability",
    "SECTOR_BRANCHES",
    "SectorProductBranch",
    "branch_pitch_sheet",
    "branches_for_sector",
    "capabilities_for_sector",
    "nvidia_extension_summary",
]
