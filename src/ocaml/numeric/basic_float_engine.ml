open Engine_interface
open Shared_types

module BasicFloatEngine : CLASSIFICATION_ENGINE = struct
  type float_value = float
  type boundary = Shared_types.boundary
  type domain = Shared_types.domain

  let parse_value = Float.of_string

  let classify (domain : domain) (input : float) =
    let rec find = function
      | [] -> "CLASSIFICATION_ERROR"
      | b :: rest ->
          if input >= b.lower && input <= b.upper then b.category
          else find rest
    in
    find domain.boundaries

  let boundary_distance domain input =
    List.fold_left (fun min_dist b ->
      let d1 = abs_float (input -. b.lower) in
      let d2 = abs_float (input -. b.upper) in
      min min_dist (min d1 d2)
    ) max_float domain.boundaries

  let confidence_level domain input =
    let d = boundary_distance domain input in
    if d < 0.5 then `Low
    else if d < 2.0 then `Medium
    else `High

  let engine_name = "BasicFloatEngine"
  let precision_guarantee = "IEEE 754 (no formal guarantees)"
  let performance_characteristics = "Fast baseline engine"
end
