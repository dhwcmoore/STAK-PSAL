(** SIIKernelTypes.v

    Core type definitions for the SII verified kernel.

    This file defines only types and no theorems.  Everything downstream
    imports from here.  Keep this file free of Flocq dependencies so that
    the real-valued layer (SIIKernelReal.v) compiles without the float
    library present.

    Companion file: src/rocq/structural_instability_index.v
      That file proves the same real-valued monotonicity results using a
      time-indexed signal design (Parameter strain : Time -> R).  This file
      uses a concrete record-of-inputs design, which is more convenient for
      extraction and for composing with a float engine.
*)

From Stdlib Require Import Reals.

Open Scope R_scope.

(* ── Component inputs ────────────────────────────────────────────────────── *)

(** One snapshot of the seven SII ingredients, each a real number.
    Semantically each should lie in [0,1]; that constraint is stated as a
    predicate in SIIKernelReal.v, not baked into the type. *)
Record SIIInputs : Type := mk_inputs {
  strain               : R;
  strain_velocity      : R;
  rupture_tendency     : R;
  topology_loss        : R;
  propagation_risk     : R;
  memory_burden        : R;
  persistence_tendency : R
}.

(* ── Weights ─────────────────────────────────────────────────────────────── *)

(** Per-profile calibration weights.  Each should be nonnegative; that
    constraint is stated as a predicate in SIIKernelReal.v. *)
Record SIIWeights : Type := mk_weights {
  w_strain               : R;
  w_strain_velocity      : R;
  w_rupture_tendency     : R;
  w_topology_loss        : R;
  w_propagation_risk     : R;
  w_memory_burden        : R;
  w_persistence_tendency : R
}.

(* ── Warning thresholds ──────────────────────────────────────────────────── *)

(** Three ordered thresholds partition the SII score range into four warning
    bands.  The ordering invariant is stated as a predicate in
    SIIThresholds.v. *)
Record Thresholds : Type := mk_thresholds {
  tau_watch    : R;
  tau_high     : R;
  tau_critical : R
}.

(* ── Warning level ───────────────────────────────────────────────────────── *)

Inductive warning_level : Type :=
  | Nominal
  | Watch
  | High
  | Critical.
