(** sii_engine_interface.ml

    Module signature for SII computation engines.

    Two engines implement this:
      Sii_basic_float_engine  — plain OCaml IEEE 754 floats, no formal proof
      Sii_flocq_engine        — calls extracted Rocq code, provides epsilon bound
                                (not yet created; requires SIIErrorBounds.v)

    The precision_guarantee field is a plain string.  An honest engine writes
    exactly what it can prove: the basic engine writes "IEEE 754 double, no
    formal error bound"; the Flocq engine will write the concrete epsilon once
    SIIErrorBounds.v is complete. *)

open Sii_types

module type SII_ENGINE = sig

  (** Compute the weighted SII score.
      Precondition: inputs in [0,1], weights nonneg.
      The engine does not enforce this; callers are responsible. *)
  val compute_sii : sii_weights -> sii_inputs -> float

  (** Classify the score against thresholds.
      Raises Invalid_argument if thresholds are not ordered. *)
  val classify_sii : thresholds -> sii_weights -> sii_inputs -> warning_level

  (** Absolute distance from the computed score to the nearest threshold.
      Useful for deciding whether the score is in the borderline zone. *)
  val distance_to_nearest_threshold : thresholds -> sii_weights -> sii_inputs -> float

  (** Human-readable engine identifier. *)
  val engine_name : string

  (** What the engine can honestly claim about numeric error.
      Basic engine: "IEEE 754 double, no formal error bound".
      Flocq engine: "|sii_float - sii_real| <= <epsilon>, proved in Rocq". *)
  val precision_guarantee : string

end
