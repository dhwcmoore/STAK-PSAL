(** sii_basic_float_engine.ml

    Plain IEEE 754 double implementation of the SII engine interface.

    This is the reference float baseline.  It makes no formal claims.
    When sii_flocq_engine.ml exists it will call extracted Rocq code that
    computes the same sum in the same left-associative order and has a
    proved error bound against the real-valued definition in
    SIIKernelReal.v.

    Computation order is left-associative addition, matching the order
    declared in SIIKernelReal.sii_real. *)

open Sii_types

module BasicFloatEngine : Sii_engine_interface.SII_ENGINE = struct

  (** Weighted sum, left-to-right addition.
      Matches the definition of sii_real in SIIKernelReal.v:
        w_s*s + w_sv*sv + w_r*r + w_t*t + w_p*p + w_m*m + w_pt*pt     *)
  let compute_sii (w : sii_weights) (i : sii_inputs) : float =
    w.w_strain               *. i.strain
    +. w.w_strain_velocity      *. i.strain_velocity
    +. w.w_rupture_tendency     *. i.rupture_tendency
    +. w.w_topology_loss        *. i.topology_loss
    +. w.w_propagation_risk     *. i.propagation_risk
    +. w.w_memory_burden        *. i.memory_burden
    +. w.w_persistence_tendency *. i.persistence_tendency

  let classify_sii (t : thresholds) (w : sii_weights) (i : sii_inputs)
      : warning_level =
    if not (thresholds_ordered t) then
      invalid_arg "classify_sii: thresholds not ordered";
    let score = compute_sii w i in
    if score < t.tau_watch    then Nominal
    else if score < t.tau_high     then Watch
    else if score < t.tau_critical then High
    else Critical

  let distance_to_nearest_threshold
      (t : thresholds) (w : sii_weights) (i : sii_inputs) : float =
    let score = compute_sii w i in
    let d1 = Float.abs (score -. t.tau_watch)    in
    let d2 = Float.abs (score -. t.tau_high)     in
    let d3 = Float.abs (score -. t.tau_critical) in
    Float.min d1 (Float.min d2 d3)

  let engine_name = "BasicFloatEngine"

  let precision_guarantee =
    "IEEE 754 double precision. No formal error bound. \
     Use sii_flocq_engine for a proved epsilon once SIIErrorBounds.v is complete."

end
