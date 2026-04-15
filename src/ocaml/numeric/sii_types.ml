(** sii_types.ml

    Concrete OCaml types for the SII engine layer.

    Mirrors the Rocq record types in:
      src/rocq/numeric/SIIKernelTypes.v

    When sii_flocq_engine.ml is added, the float fields here will be the
    OCaml representation of the extracted Rocq records.  For now these are
    plain floats and the correspondence is checked by unit tests, not by
    a certified extraction. *)

(** One snapshot of the seven SII component values.
    Each should lie in [0.0, 1.0]; the engine interface does not enforce
    this — callers are responsible. *)
type sii_inputs = {
  strain               : float;
  strain_velocity      : float;
  rupture_tendency     : float;
  topology_loss        : float;
  propagation_risk     : float;
  memory_burden        : float;
  persistence_tendency : float;
}

(** Per-profile calibration weights.  Each should be nonneg. *)
type sii_weights = {
  w_strain               : float;
  w_strain_velocity      : float;
  w_rupture_tendency     : float;
  w_topology_loss        : float;
  w_propagation_risk     : float;
  w_memory_burden        : float;
  w_persistence_tendency : float;
}

(** Ordered warning thresholds.
    Invariant: tau_watch <= tau_high <= tau_critical.
    Not enforced by this type; the engine checks it at classification time. *)
type thresholds = {
  tau_watch    : float;
  tau_high     : float;
  tau_critical : float;
}

(** Warning level output.  Matches the Rocq inductive warning_level. *)
type warning_level =
  | Nominal
  | Watch
  | High
  | Critical

let string_of_warning_level = function
  | Nominal   -> "Nominal"
  | Watch     -> "Watch"
  | High      -> "High"
  | Critical  -> "Critical"

(** True iff the threshold record satisfies the ordering invariant. *)
let thresholds_ordered (t : thresholds) : bool =
  t.tau_watch <= t.tau_high && t.tau_high <= t.tau_critical
