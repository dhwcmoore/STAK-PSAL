open Shared_types

module type CLASSIFICATION_ENGINE = sig
  type float_value = float
  type boundary = Shared_types.boundary
  type domain = Shared_types.domain

  val parse_value : string -> float_value
  val classify : domain -> float_value -> string
  val confidence_level : domain -> float_value -> [`High | `Medium | `Low]
  val boundary_distance : domain -> float_value -> float

  val engine_name : string
  val precision_guarantee : string
  val performance_characteristics : string
end
