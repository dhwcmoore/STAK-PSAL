"""
scotford_pipeline.py — Structura Sentinel (Scotford deployment)
Main orchestration for site-evaluation and production run modes.

Two evaluation paths run in parallel:

  Sealed path — whole-plant structural/signal analysis producing the
    authoritative SealedAuditOutput (integrity hash covers this output only):
    ingestion → topology → structural_analysis → signal_analysis →
    fusion_engine → explanation_engine → audit_layer → SealedAuditOutput

  Coherence path — region-first concrescence pipeline (informational):
    bundle → build_region_states →
      for each region:
        build_occasions                (ingestion/occasion_builder.py)
        compute_topological_coherence  (topo_coherence.py)
        compute_physical_coherence     (physics/physical_coherence.py)
        compute_historical_coherence   (temporal/historical_coherence.py)
        compute_mode_coherence         (profile mode-rules + suppression context)
        compute_concrescence           (fusion/concrescence_operator.py)
        update_region_history          (temporal/memory_kernel.py)
        classify_region                (fusion/classifier.py)
        evaluate_escalation            (fusion/escalation_engine.py)
    → attached to sealed payload as "region_coherence_scores"

The coherence path does not replace the sealed path. If it raises an exception
the sealed output is returned unchanged — sealed path output is always authoritative.

Usage (CLI):
    python3 scotford_pipeline.py --input data.csv --area UPGRADER \\
        --mode site-evaluation --output scotford_output.json

Usage (API):
    from scotford_pipeline import ScotfordPipeline
    pipeline = ScotfordPipeline(area_id="UPGRADER")
    result = pipeline.run_from_bundle(bundle)
    print(result.to_json())
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from audit_layer import AuditLayer, ProvenanceRecord, VersionManifest
from explanation_engine import ExplanationEngine
from fusion_engine import FusionConfig, FusionEngine, SuppressionContext
from industrial_schema import (
    OperatingMode,
    PlantObservationBundle,
    RunMode,
    TaggedObservation,
    TopologyMetadata,
)
from signal_analysis import SignalAnalyser, SignalThresholds
from structural_analysis import StructuralAnalyser
from topology_model import (
    EdgeState,
    EdgeType,
    PlantEdge,
    PlantRegion,
    PlantTopologyModel,
    TopologyComparison,
)

from site_profiles.scotford import (
    PROFILE_VERSION,
    RULESET_VERSION,
    TOPOLOGY_MODEL_VERSION,
    build_scotford_regions,
    criticality_for_area,
    policy_for_area,
    required_sensors_for_area,
    scotford_profile_dict,
    TAG_NORMALISATION_MAP,
    SITE_NAME,
)
from profiles.scotford_profile import ScotfordProfile, get_scotford_profile

# coherence layer imports
from domain.region_state import RegionState
from topology.topo_coherence import compute_topological_coherence
from physics.physical_coherence import compute_physical_coherence
from temporal.historical_coherence import compute_historical_coherence
from temporal.memory_kernel import (
    initialise_history_store,
    initialise_region_history_store,
    update_region_history,
    trim_history_store,
)
from fusion.process_coherence import compute_process_coherence, default_weights
from fusion.concrescence_operator import compute_concrescence
from fusion.escalation_engine import evaluate_escalation
from fusion.classifier import classify_region, default_thresholds
from fusion.global_concrescence import compute_global_concrescence
from fusion.coherence_explanation import explain_region, explain_system
from domain.region_graph import build_scotford_region_graph
from ingestion.occasion_builder import build_occasions, occasions_for_region, bundle_from_occasions


# ---------------------------------------------------------------------------
# Pipeline version
# ---------------------------------------------------------------------------

PROGRAM_VERSION = "structura-sentinel-scotford-0.5.0"


# ---------------------------------------------------------------------------
# Topology builder
# ---------------------------------------------------------------------------

def build_topology_from_metadata(
    topology_metadata: List[TopologyMetadata],
    observations: List[TaggedObservation],
) -> PlantTopologyModel:
    """
    Constructs a PlantTopologyModel from TopologyMetadata declarations
    and infers edge states from observation data (valve states, pump states).
    """
    from industrial_schema import MeasurementType, DataQuality

    model = PlantTopologyModel()

    for meta in topology_metadata:
        model.declare_component(meta.component_id)

    inactive_components: set = set()
    for obs in observations:
        if obs.quality == DataQuality.BAD:
            continue
        if obs.measurement_type == MeasurementType.VALVE_STATE and obs.value <= 0.1:
            inactive_components.add(obs.component_id)
        if obs.measurement_type == MeasurementType.PUMP_STATE and obs.value <= 0.0:
            inactive_components.add(obs.component_id)

    for meta in topology_metadata:
        for adj_id in meta.nominal_adjacency:
            model.declare_component(adj_id)
            direction = meta.process_direction or "forward"
            is_redundancy = meta.redundancy_class.value != "none"
            edge_type = EdgeType.REDUNDANCY_RELATION if is_redundancy else EdgeType.MATERIAL_FLOW

            edge_inactive = (
                meta.component_id in inactive_components
                or adj_id in inactive_components
            )
            base_edge = PlantEdge(
                source=meta.component_id,
                target=adj_id,
                edge_type=edge_type,
                state=EdgeState.INACTIVE if edge_inactive else EdgeState.ACTIVE,
            )

            if direction == "forward" or direction == "bidirectional":
                if edge_inactive:
                    model.deactivate_edge(base_edge)
                else:
                    model.activate_edge(base_edge)
            if direction == "bidirectional":
                rev_edge = PlantEdge(
                    source=adj_id,
                    target=meta.component_id,
                    edge_type=edge_type,
                    state=EdgeState.INACTIVE if edge_inactive else EdgeState.ACTIVE,
                )
                if edge_inactive:
                    model.deactivate_edge(rev_edge)
                else:
                    model.activate_edge(rev_edge)

    for region in build_scotford_regions():
        model.add_region(region)

    return model


# ---------------------------------------------------------------------------
# region-state builder
# ---------------------------------------------------------------------------

def build_region_states(
    bundle: PlantObservationBundle,
    profile_regions: List[PlantRegion],
    mode: str,
    history_store: Optional[Dict[str, Any]] = None,
) -> Dict[str, RegionState]:
    """
    Construct a RegionState for each declared plant region from bundle observations.

    Extracts:
      - node_values:    latest observed value per component (by sensor)
      - node_histories: time-ordered (timestamp, value) pairs per component
      - coverage:       fraction of required sensors present in the bundle

    The mode string is set from the bundle's operating_mode at call time.

    Args:
        bundle:          current observation window.
        profile_regions: list of PlantRegion objects from the site profile.
        mode:            operating mode string (e.g. "steady_state").
        history_store:   passed through for reference; not mutated here.

    Returns:
        Dict mapping region_id → RegionState.
    """
    # Index observations by sensor_id and by component_id
    obs_by_component: Dict[str, List[TaggedObservation]] = {}
    sensor_ids_present: set = set()

    for obs in bundle.observations:
        sensor_ids_present.add(obs.sensor_id)
        cid = obs.component_id
        if cid not in obs_by_component:
            obs_by_component[cid] = []
        obs_by_component[cid].append(obs)

    region_states: Dict[str, RegionState] = {}

    for region in profile_regions:
        node_values: Dict[str, float] = {}
        node_histories: Dict[str, List] = {}

        for comp_id in region.member_components:
            obs_list = obs_by_component.get(comp_id, [])
            if not obs_list:
                continue
            sorted_obs = sorted(obs_list, key=lambda o: o.timestamp)
            latest = sorted_obs[-1]
            if latest.value is not None:
                try:
                    node_values[comp_id] = float(latest.value)
                except (TypeError, ValueError):
                    pass
            node_histories[comp_id] = [
                (o.timestamp.isoformat() if hasattr(o.timestamp, "isoformat") else str(o.timestamp),
                 float(o.value))
                for o in sorted_obs
                if o.value is not None
            ]

        # Coverage: fraction of region's required sensors observed
        required = set(region.required_sensors)
        if required:
            coverage = len(required & sensor_ids_present) / len(required)
        else:
            coverage = 1.0

        region_states[region.region_id] = RegionState(
            region_id=region.region_id,
            unit_name=region.region_id,
            mode=mode,
            node_values=node_values,
            node_histories=node_histories,
            coverage=coverage,
        )

    return region_states


# ---------------------------------------------------------------------------
# mode coherence (inline)
# ---------------------------------------------------------------------------

def compute_mode_coherence(
    region_state: RegionState,
    suppression: SuppressionContext,
    topo_diagnostics: Dict[str, Any],
    phys_diagnostics: Dict[str, Any],
    hist_diagnostics: Dict[str, Any],
    profile: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Derive a mode coherence score by checking operating-mode consistency.

    Queries profile.get_mode_rules(mode, region_id)
    to check whether detected structural conditions are permitted in the
    current operating mode.

    Violation severity:
      - A judgement in forbidden_judgements → severe violation (weight 0.4)
      - A judgement not in permitted_judgements and not forbidden → mild violation (weight 0.15)
      - Suppression context conflicts → violation (weight 0.25)

    Returns:
        {"score": float in [0, 1], "diagnostics": {"violations": list, "rules_applied": str}}
    """
    violations: List[Dict[str, Any]] = []
    rules_applied = "none"

    topo_diag = topo_diagnostics.get("topological", {})
    directly_affected = topo_diag.get("directly_affected", False)
    primary_j = topo_diag.get("primary_judgement", "SJ_Normal")
    secondary_js = topo_diag.get("secondary_judgements", [])
    all_judgements = [primary_j] + secondary_js

    # profile-driven mode rule check
    if profile is not None:
        try:
            rules = profile.get_mode_rules(region_state.mode, region_state.region_id)
            if rules:
                rules_applied = f"profile:{region_state.mode}:{region_state.region_id}"
                permitted   = set(rules.get("permitted_judgements", []))
                forbidden   = set(rules.get("forbidden_judgements", []))

                for sj in all_judgements:
                    if sj in forbidden:
                        violations.append({
                            "type":    "forbidden_judgement",
                            "judgement": sj,
                            "weight":  0.40,
                            "detail":  f"{sj} is explicitly forbidden in mode {region_state.mode}",
                        })
                    elif permitted and sj not in permitted:
                        # Only flag as mild violation if a permitted set is declared
                        violations.append({
                            "type":    "unpermitted_judgement",
                            "judgement": sj,
                            "weight":  0.15,
                            "detail":  f"{sj} is not in permitted set for mode {region_state.mode}",
                        })
        except Exception:
            pass

    # Suppression-context cross-checks (always applied)
    if suppression.planned_maintenance and directly_affected:
        if region_state.region_id not in suppression.authorised_bypass:
            if primary_j in ("SJ_ContainmentRisk", "SJ_CoupledEscalationRisk", "SJ_NonClosableState"):
                violations.append({
                    "type":    "suppression_conflict",
                    "judgement": primary_j,
                    "weight":  0.25,
                    "detail":  (
                        f"Maintenance bypass declared but unauthorised critical "
                        f"structural condition ({primary_j}) in region {region_state.region_id}"
                    ),
                })

    if not violations:
        return {"score": 1.0, "diagnostics": {"violations": [], "rules_applied": rules_applied}}

    # Weighted penalty: sum of violation weights, clamped
    total_penalty = sum(v["weight"] for v in violations)
    score = max(0.0, min(1.0, 1.0 - total_penalty))

    return {
        "score": round(score, 6),
        "diagnostics": {
            "violations":   violations,
            "rules_applied": rules_applied,
        },
    }


# ---------------------------------------------------------------------------
# region coherence runner
# ---------------------------------------------------------------------------

def run_region_coherence(
    bundle: PlantObservationBundle,
    structural_result: Any,
    profile_regions: List[PlantRegion],
    suppression: SuppressionContext,
    history_store: Dict[str, Any],
    profile: Optional[Any] = None,
    weights: Optional[Dict[str, float]] = None,
    thresholds: Optional[Dict[str, float]] = None,
) -> Dict[str, RegionState]:
    """
    Run the full coherence pipeline for all regions in one evaluation window.

    For each region:
      1. Build RegionState from bundle observations.
      2. Build ActualOccasions and attach to RegionState.
      3. Compute topological coherence (structural_result adapter).
      4. Compute physical coherence (profile-driven).
      5. Compute historical coherence (profile-driven monotonic stability).
      6. Compute mode coherence (profile mode-rules).
      7. Compute Concrescence (multiplicative operator with fractional memory).
      8. Update per-region history store.
      9. Classify labels.
     10. Evaluate escalation rules.

    Args:
        profile:    ScotfordProfile instance.
        weights:    Override concrescence channel weights.
        thresholds: Override classifier thresholds.

    Returns:
        Dict of region_id → RegionState with all scores and labels populated.
    """
    mode = bundle.operating_mode.value

    # Source concrescence weights and thresholds from profile
    if weights is None:
        weights = (
            profile.get_concrescence_weights()
            if profile is not None
            else {"topological": 0.30, "physical": 0.30, "historical": 0.25, "mode": 0.15}
        )
    if thresholds is None:
        thresholds = profile.thresholds if profile is not None else default_thresholds()

    gamma = profile.get_concrescence_gamma() if profile is not None else 0.7
    escalation_rules = profile.get_escalation_rules() if profile is not None else []
    tag_map = profile.get_tag_map() if profile is not None else {}

    region_states = build_region_states(
        bundle=bundle,
        profile_regions=profile_regions,
        mode=mode,
        history_store=history_store,
    )

    context: Dict[str, Any] = {
        "window_start": bundle.window_start,
        "window_end":   bundle.window_end,
        "site":         bundle.site,
        "plant_area":   bundle.plant_area,
    }

    # Build occasions once for the whole bundle if tag_map is available
    all_occasions = []
    if tag_map:
        try:
            flat_bundle = {
                obs.sensor_id: obs.value
                for obs in bundle.observations
                if obs.value is not None
            }
            all_occasions = build_occasions(flat_bundle, tag_map, mode)
        except Exception:
            pass

    for region_id, rs in region_states.items():
        # --- Attach occasions for this region ---
        if all_occasions:
            rs.occasions = occasions_for_region(all_occasions, region_id)

        # --- Topological coherence ---
        topo_result = compute_topological_coherence(rs, structural_result, context)
        rs.topological_score = topo_result["score"]
        rs.diagnostics["topological"] = topo_result["diagnostics"]

        # --- Physical coherence ---
        phys_result = compute_physical_coherence(rs, profile=profile, context=context)
        rs.physical_score = phys_result["score"]
        rs.diagnostics["physical"] = phys_result["diagnostics"]

        # --- Historical coherence ---
        hist_result = compute_historical_coherence(rs, history_store, profile=profile, context=context)
        rs.historical_score = hist_result["score"]
        rs.diagnostics["historical"] = hist_result["diagnostics"]

        # --- Mode coherence ---
        mode_result = compute_mode_coherence(
            rs, suppression,
            topo_diagnostics=rs.diagnostics,
            phys_diagnostics=rs.diagnostics,
            hist_diagnostics=rs.diagnostics,
            profile=profile,
        )
        rs.mode_score = mode_result["score"]
        rs.diagnostics["mode"] = mode_result["diagnostics"]

        # --- Concrescence Operator ---
        criticality_boost = (
            profile.get_criticality_boost(region_id)
            if profile is not None else 0.0
        )
        conc = compute_concrescence(
            region_state=rs,
            history_store=history_store,
            weights=weights,
            gamma=gamma,
            criticality_boost=criticality_boost,
        )

        # Write back to RegionState
        rs.process_coherence      = conc.concrescence
        rs.strain                 = conc.strain
        rs.memory_weighted_strain = conc.strain   # backward-compat field
        rs.diagnostics["concrescence"] = conc.to_dict()

        # --- Update history store (after concrescence reads it) ---
        update_region_history(history_store, region_id, "topological", rs.topological_score)
        update_region_history(history_store, region_id, "physical",    rs.physical_score)
        update_region_history(history_store, region_id, "historical",  rs.historical_score)
        update_region_history(history_store, region_id, "mode",        rs.mode_score)
        update_region_history(history_store, region_id, "concrescence", rs.process_coherence)
        update_region_history(history_store, region_id, "strain",      rs.strain)

        # --- Classify ---
        rs.labels = classify_region(rs, thresholds)

        # --- Escalation ---
        if escalation_rules:
            try:
                crit_class = ""
                if profile is not None:
                    crit_class = profile.get_criticality(region_id).get(
                        "escalation_class", "B"
                    )
                esc_results = evaluate_escalation(
                    labels=rs.labels,
                    mode=mode,
                    criticality_class=crit_class,
                    escalation_rules=escalation_rules,
                )
                rs.diagnostics["escalation"] = esc_results
            except Exception:
                pass

    return region_states


# ---------------------------------------------------------------------------
# Main pipeline class
# ---------------------------------------------------------------------------

class ScotfordPipeline:
    """
    End-to-end evaluation pipeline for the Scotford site.

    Instantiate once per area/configuration, then call run_from_bundle()
    for each evaluation window.  History store persists across calls so
    fractional memory accumulates correctly over a session.
    """

    def __init__(
        self,
        area_id: str = "UPGRADER",
        signer: Optional[Any] = None,
        signer_identity: Optional[str] = None,
        signing_key_ref: Optional[str] = None,
    ):
        self.area_id = area_id

        policy          = policy_for_area(area_id)
        criticality     = criticality_for_area(area_id)
        required_sensors = required_sensors_for_area(area_id)
        self.required_sensors = required_sensors
        self.criticality      = criticality

        self.scotford_profile: ScotfordProfile   = get_scotford_profile()
        self.profile_regions: List[PlantRegion]  = self.scotford_profile.regions
        self.history_store: Dict[str, Any]        = initialise_region_history_store()
        self.region_graph                         = build_scotford_region_graph()

        # sealed-path sub-engines
        self.signal_analyser     = SignalAnalyser(thresholds=SignalThresholds())
        self.structural_analyser = StructuralAnalyser()
        self.explanation_engine  = ExplanationEngine()

        # fusion config from area policy
        fusion_config = FusionConfig()
        if policy:
            from industrial_schema import SafetyCriticality
            fusion_config.criticality_multiplier = {
                SafetyCriticality.LOW.value:            0.8,
                SafetyCriticality.MODERATE.value:       1.0,
                SafetyCriticality.HIGH.value:           policy.criticality_multiplier * 0.77,
                SafetyCriticality.SAFETY_CRITICAL.value: policy.criticality_multiplier,
            }
        self.fusion_config = fusion_config

        # Audit
        self.version_manifest = VersionManifest(
            program_version            = PROGRAM_VERSION,
            ruleset_version            = RULESET_VERSION,
            topology_model_version     = TOPOLOGY_MODEL_VERSION,
            site_configuration_version = PROFILE_VERSION,
        )
        self.audit_layer = AuditLayer(
            version_manifest = self.version_manifest,
            signer           = signer,
            signer_identity  = signer_identity,
            signing_key_ref  = signing_key_ref,
        )

    def run_from_bundle(
        self,
        bundle: PlantObservationBundle,
        ingestion_report: Optional[Any] = None,
    ):
        """
        Run the full analysis pipeline on a PlantObservationBundle.
        Returns a SealedAuditOutput.

        The sealed path produces the authoritative output.  Region-level
        coherence scores are computed separately and attached to the sealed
        payload as region_coherence_scores (informational, not part of the hash).
        """
        errors = bundle.validate()
        if errors:
            raise ValueError(f"Bundle validation failed: {'; '.join(errors)}")

        _reject_demo_in_production(bundle)

        # --- Coverage and observability ---
        coverage = bundle.coverage_score(self.required_sensors)
        observability = bundle.observability_status(
            self.required_sensors,
            critical_threshold=0.70,
            partial_threshold=0.90,
        )

        # --- Topology model ---
        topology_model = build_topology_from_metadata(
            bundle.topology_metadata,
            bundle.observations,
        )
        comparison: TopologyComparison = topology_model.compare()
        critical_regions = topology_model.critical_regions()

        # structural and signal analysis
        structural_result = self.structural_analyser.classify(
            comparison,
            critical_regions=critical_regions,
        )
        signal_result = self.signal_analyser.analyse(bundle)

        # suppression context
        suppression = SuppressionContext.from_operating_mode(bundle.operating_mode)

        # region coherence pipeline
        region_states: Dict[str, RegionState] = {}
        region_coherence_error: Optional[str] = None
        global_result = None
        region_explanations: Dict[str, Any] = {}
        system_explanation = None
        try:
            region_states = run_region_coherence(
                bundle=bundle,
                structural_result=structural_result,
                profile_regions=self.profile_regions,
                suppression=suppression,
                history_store=self.history_store,
                profile=self.scotford_profile,
            )
            trim_history_store(self.history_store)

            # global concrescence
            from domain.concrescence_result import ConcrescenceResult
            region_conc_results = {}
            for rid, rs in region_states.items():
                conc_diag = rs.diagnostics.get("concrescence", {})
                if conc_diag:
                    region_conc_results[rid] = ConcrescenceResult(
                        region_id=rid,
                        concrescence=conc_diag.get("concrescence", 1.0),
                        strain=conc_diag.get("strain", 0.0),
                        rupture_tendency=conc_diag.get("rupture_tendency", 0.0),
                        components=conc_diag.get("components", {}),
                        weights=conc_diag.get("weights", {}),
                        criticality_boost=conc_diag.get("criticality_boost", 0.0),
                        diagnostics=conc_diag.get("diagnostics", {}),
                    )

            if region_conc_results:
                criticality_map = {
                    rid: self.scotford_profile.get_criticality(rid).get(
                        "criticality_weight", 1.0
                    )
                    for rid in region_conc_results
                }
                global_result = compute_global_concrescence(
                    region_results=region_conc_results,
                    region_graph=self.region_graph,
                    criticality_map=criticality_map,
                )

                # region explanations
                for rid, rs in region_states.items():
                    conc_r = region_conc_results.get(rid)
                    if conc_r:
                        exp = explain_region(
                            rs, conc_r, global_result, self.history_store
                        )
                        region_explanations[rid] = exp
                        rs.explanations = [exp.to_dict()]

                # system explanation
                mode_str = bundle.operating_mode.value
                system_explanation = explain_system(
                    global_result, region_explanations, mode_str
                )

        except Exception as exc:
            # coherence path must not break the sealed path
            region_coherence_error = str(exc)

        # fusion
        fusion_engine = FusionEngine(
            config=self.fusion_config,
            suppression=suppression,
        )
        fusion_result = fusion_engine.fuse(
            structural=structural_result,
            signal=signal_result,
            coverage_score=coverage,
            observability_status=observability,
            region_criticality=self.criticality,
        )

        # explanation
        explanation = self.explanation_engine.explain(fusion_result)

        # --- Provenance ---
        missing_tags = [
            s for s in self.required_sensors
            if s not in {o.sensor_id for o in bundle.observations}
        ]
        provenance = ProvenanceRecord(
            data_sources             = bundle.data_sources,
            ingestion_time           = datetime.now(timezone.utc),
            processing_window_start  = bundle.window_start,
            processing_window_end    = bundle.window_end,
            dropped_input_count      = getattr(ingestion_report, "dropped_rows", 0),
            inferred_topology_count  = len([
                m for m in bundle.topology_metadata
                if not m.nominal_adjacency
            ]),
            missing_critical_tags    = missing_tags,
        )

        # seal
        sealed = self.audit_layer.seal(bundle, fusion_result, explanation, provenance)

        # attach coherence data to sealed payload
        # hash covers the sealed path only — coherence data is informational
        if region_states:
            _attach_region_coherence(sealed, region_states)
        if global_result is not None:
            try:
                sealed._data["global_concrescence"] = global_result.to_dict()
            except AttributeError:
                pass
        if system_explanation is not None:
            try:
                sealed._data["system_explanation"] = system_explanation.to_dict()
            except AttributeError:
                pass
        if region_coherence_error:
            _attach_region_coherence_error(sealed, region_coherence_error)

        return sealed

    # ------------------------------------------------------------------
    # CSV ingestion convenience method
    # ------------------------------------------------------------------

    def run_from_csv(
        self,
        csv_path: str,
        area_id: str,
        operating_mode: OperatingMode,
        run_mode: RunMode,
        topology_metadata: Optional[List[TopologyMetadata]] = None,
    ):
        """
        Convenience entry point: ingest a CSV historian export and run the pipeline.
        """
        from ingestion.tag_normaliser import TagNormaliser
        from ingestion.adapters import CSVHistorianAdapter, ComponentRegistry

        normaliser = TagNormaliser(TAG_NORMALISATION_MAP)
        registry   = _build_scotford_registry()
        adapter    = CSVHistorianAdapter(
            normaliser=normaliser,
            registry=registry,
            site=SITE_NAME,
        )
        observations, ingestion_report = adapter.ingest_file(csv_path)
        if not observations:
            raise ValueError(f"No observations ingested from {csv_path}")

        timestamps   = [o.timestamp for o in observations]
        window_start = min(timestamps)
        window_end   = max(timestamps)

        bundle = PlantObservationBundle(
            site              = SITE_NAME,
            plant_area        = area_id,
            operating_mode    = operating_mode,
            window_start      = window_start,
            window_end        = window_end,
            run_mode          = run_mode,
            observations      = observations,
            topology_metadata = topology_metadata or [],
            data_sources      = [str(Path(csv_path).name)],
        )
        return self.run_from_bundle(bundle, ingestion_report)


# ---------------------------------------------------------------------------
# Attachment helpers — coherence data attached to sealed._data post-seal
# ---------------------------------------------------------------------------

def _attach_region_coherence(sealed: Any, region_states: Dict[str, RegionState]) -> None:
    """Attach region coherence scores to sealed._data (does not affect the hash)."""
    region_summary = {
        rid: rs.to_dict()
        for rid, rs in region_states.items()
    }
    try:
        sealed._data["region_coherence_scores"] = region_summary
    except AttributeError:
        pass
    # Also try the public dict representation
    try:
        sealed.region_coherence_scores = region_summary
    except AttributeError:
        pass


def _attach_region_coherence_error(sealed: Any, error: str) -> None:
    try:
        sealed._data["region_coherence_error"] = error
    except AttributeError:
        pass


# ---------------------------------------------------------------------------
# Demo / simulation bundle builder (for testing)
# ---------------------------------------------------------------------------

def build_demo_bundle(
    area_id: str = "UPGRADER",
    operating_mode: OperatingMode = OperatingMode.STEADY_STATE,
) -> PlantObservationBundle:
    """
    Constructs a synthetic PlantObservationBundle that exercises the pipeline
    in demo mode. Not valid in production mode.
    """
    from industrial_schema import ComponentType, MeasurementType, DataQuality, SafetyCriticality, RedundancyClass
    from datetime import timedelta

    now = datetime.now(timezone.utc)
    t0  = now.replace(minute=0, second=0, microsecond=0)

    observations = [
        TaggedObservation(
            site="Scotford", plant_area=area_id,
            unit_id="Hydrocracker-01", component_id="R-101",
            component_type=ComponentType.VESSEL,
            sensor_id="PT-8812",
            timestamp=t0 + timedelta(minutes=i * 3),
            measurement_type=MeasurementType.PRESSURE,
            value=180.0 + i * 0.8,
            unit="psi",
            quality=DataQuality.GOOD,
        )
        for i in range(5)
    ] + [
        TaggedObservation(
            site="Scotford", plant_area=area_id,
            unit_id="Hydrocracker-01", component_id="P-204A",
            component_type=ComponentType.PUMP,
            sensor_id="FT-8801",
            timestamp=t0 + timedelta(minutes=i * 3),
            measurement_type=MeasurementType.FLOW,
            value=1200.0 - i * 60.0,
            unit="m3/h",
            quality=DataQuality.GOOD,
        )
        for i in range(5)
    ] + [
        TaggedObservation(
            site="Scotford", plant_area=area_id,
            unit_id="Hydrocracker-01", component_id="XV-8801",
            component_type=ComponentType.VALVE,
            sensor_id="XV-8801",
            timestamp=t0 + timedelta(minutes=2),
            measurement_type=MeasurementType.VALVE_STATE,
            value=0.0,
            unit="bool",
            quality=DataQuality.GOOD,
        )
    ]

    topology = [
        TopologyMetadata(
            component_id="P-204A",
            process_area=area_id,
            safety_criticality=SafetyCriticality.SAFETY_CRITICAL,
            operational_mode=operating_mode,
            redundancy_class=RedundancyClass.PRIMARY,
            nominal_adjacency=["R-101"],
            upstream_component="FeedLine-17",
            downstream_component="R-101",
            process_direction="forward",
        ),
        TopologyMetadata(
            component_id="P-204B",
            process_area=area_id,
            safety_criticality=SafetyCriticality.SAFETY_CRITICAL,
            operational_mode=operating_mode,
            redundancy_class=RedundancyClass.SECONDARY,
            nominal_adjacency=["R-101"],
            upstream_component="FeedLine-17",
            downstream_component="R-101",
            process_direction="forward",
        ),
        TopologyMetadata(
            component_id="R-101",
            process_area=area_id,
            safety_criticality=SafetyCriticality.SAFETY_CRITICAL,
            operational_mode=operating_mode,
            redundancy_class=RedundancyClass.NONE,
            nominal_adjacency=[],
        ),
        TopologyMetadata(
            component_id="XV-8801",
            process_area=area_id,
            safety_criticality=SafetyCriticality.HIGH,
            operational_mode=operating_mode,
            redundancy_class=RedundancyClass.NONE,
            nominal_adjacency=["R-101"],
        ),
    ]

    return PlantObservationBundle(
        site              = SITE_NAME,
        plant_area        = area_id,
        operating_mode    = operating_mode,
        window_start      = t0,
        window_end        = t0 + timedelta(minutes=12),
        run_mode          = RunMode.DEMO,
        observations      = observations,
        topology_metadata = topology,
        data_sources      = ["synthetic_demo"],
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _reject_demo_in_production(bundle: PlantObservationBundle) -> None:
    if bundle.run_mode in (RunMode.PRODUCTION, RunMode.SITE_EVALUATION):
        if bundle.run_mode == RunMode.PRODUCTION:
            demo_sources = [s for s in bundle.data_sources if "demo" in s.lower()]
            if demo_sources or not bundle.data_sources:
                raise ValueError(
                    f"Production mode rejects demo or undeclared data sources. "
                    f"Found: {bundle.data_sources}"
                )


def _build_scotford_registry():
    from ingestion.adapters import ComponentRegistry, TagComponentMapping
    from industrial_schema import ComponentType, MeasurementType

    mappings = [
        TagComponentMapping("PT-8812", "R-101",    ComponentType.VESSEL,         MeasurementType.PRESSURE,    "psi",   "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("PT-8801", "P-204A",   ComponentType.PUMP,           MeasurementType.PRESSURE,    "psi",   "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("PT-8802", "P-204B",   ComponentType.PUMP,           MeasurementType.PRESSURE,    "psi",   "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("FT-8801", "P-204A",   ComponentType.PUMP,           MeasurementType.FLOW,        "m3/h",  "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("FT-8802", "P-204B",   ComponentType.PUMP,           MeasurementType.FLOW,        "m3/h",  "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("TT-8801", "E-401A",   ComponentType.HEAT_EXCHANGER, MeasurementType.TEMPERATURE, "degC",  "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("TT-8802", "E-401B",   ComponentType.HEAT_EXCHANGER, MeasurementType.TEMPERATURE, "degC",  "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("LT-8801", "R-101",    ComponentType.VESSEL,         MeasurementType.LEVEL,       "m",     "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("XV-8801", "XV-8801",  ComponentType.VALVE,          MeasurementType.VALVE_STATE, "bool",  "Hydrocracker-01", "UPGRADER", SITE_NAME),
        TagComponentMapping("XV-8802", "XV-8802",  ComponentType.VALVE,          MeasurementType.VALVE_STATE, "bool",  "Hydrocracker-01", "UPGRADER", SITE_NAME),
    ]
    return ComponentRegistry(mappings)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Structura Sentinel — Scotford Pipeline")
    p.add_argument("--demo",   action="store_true", help="Run with synthetic demo bundle")
    p.add_argument("--input",  type=str,            help="CSV input file path")
    p.add_argument("--area",   type=str,            default="UPGRADER")
    p.add_argument("--mode",   type=str,            default="site-evaluation",
                   choices=["demo", "simulation", "site-evaluation", "production"])
    p.add_argument("--output", type=str,            default="scotford_output.json")
    p.add_argument("--operator-view", action="store_true",
                   help="Print operator-mode summary instead of full JSON")
    return p.parse_args()


def main() -> None:
    args = _parse_args()
    pipeline = ScotfordPipeline(area_id=args.area)

    if args.demo or not args.input:
        print("[scotford_pipeline] Running in DEMO mode with synthetic bundle.")
        bundle = build_demo_bundle(area_id=args.area)
        sealed = pipeline.run_from_bundle(bundle)
    else:
        run_mode       = RunMode(args.mode)
        operating_mode = OperatingMode.STEADY_STATE
        sealed         = pipeline.run_from_csv(
            csv_path=args.input,
            area_id=args.area,
            operating_mode=operating_mode,
            run_mode=run_mode,
        )

    output_json = sealed.to_json(indent=2)
    Path(args.output).write_text(output_json, encoding="utf-8")
    print(f"[scotford_pipeline] Output written to {args.output}")

    if args.operator_view:
        d = sealed.to_dict()
        print()
        print(f"  Decision:  {d['decision_state']}")
        print(f"  Structure: {d['structural_judgement']}")
        print(f"  Summary:   {d['operator_summary']}")
        print(f"  Action:    {d['recommended_action_class']}")
        print(f"  Coverage:  {d['coverage_score']:.0%}")
        print(f"  Confidence:{d['confidence_score']:.0%}")

    if AuditLayer.verify(sealed):
        print("[scotford_pipeline] Seal verified OK.")
    else:
        print("[scotford_pipeline] WARNING: Seal verification FAILED.", file=sys.stderr)


if __name__ == "__main__":
    main()
