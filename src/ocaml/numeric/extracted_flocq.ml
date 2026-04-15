(* extracted_flocq.ml
   ===================
   Manually-authored OCaml representation of the output of:
     Extraction "extracted_flocq.ml" classify_flocq confidence_level_flocq
                                     min_distance_to_boundaries.
   in SII_Flocq_Bridge.v.

   This file exists so that flocq_engine.ml can compile immediately while
   the Rocq toolchain generates the authoritative version from the .v proof.
   The semantics are identical to what Rocq extraction would emit:

   - boundary_inverted:         upper < lower  (Flocq overflow guard)
   - in_boundary_rational:      lower <= x <= upper
   - find_category:             first matching non-inverted boundary; halts
                                the whole scan on any inverted boundary
   - classify_flocq:            wraps find_category with error sentinel
   - min_distance_to_boundaries: minimum abs-distance to any endpoint
   - confidence_level_flocq:    1=Low / 2=Medium / 3=High based on distance

   Field names must match the record accessors in flocq_engine.ml exactly.
*)

(** verified_boundary — rational endpoints are authoritative for
    classification; float endpoints are retained for downstream logging. *)
type verified_boundary = {
  lower_rational         : float;
  upper_rational         : float;
  lower_float            : float;
  upper_float            : float;
  category               : string;
}

type verified_domain = {
  domain_name            : string;
  measurement_unit       : string;
  boundaries             : verified_boundary list;
  global_bounds          : float * float;
  domain_precision_bound : float;
}

(* Flocq overflow/underflow guard *)
let boundary_inverted (b : verified_boundary) : bool =
  b.upper_rational < b.lower_rational

let in_boundary_rational (x : float) (b : verified_boundary) : bool =
  b.lower_rational <= x && x <= b.upper_rational

(** Scan left-to-right; an inverted boundary halts the entire scan. *)
let rec find_category (x : float) : verified_boundary list -> string option =
  function
  | []        -> None
  | b :: rest ->
    if boundary_inverted b then None
    else if in_boundary_rational x b then Some b.category
    else find_category x rest

let classify_flocq (d : verified_domain) (x : float) : string =
  match find_category x d.boundaries with
  | Some s -> s
  | None   -> "CLASSIFICATION_ERROR"

let rec min_distance_to_boundaries (x : float)
    : verified_boundary list -> float =
  function
  | []        -> Float.max_float
  | b :: rest ->
    let dl    = Float.abs (x -. b.lower_rational) in
    let du    = Float.abs (x -. b.upper_rational) in
    let local = Float.min dl du in
    Float.min local (min_distance_to_boundaries x rest)

(** Returns OCaml int (ExtrOcamlNatInt mapping of Coq nat):
    1 = Low confidence (within 0.01 of a boundary endpoint)
    2 = Medium          (within 0.10)
    3 = High            (well inside a boundary)               *)
let confidence_level_flocq (d : verified_domain) (x : float) : int =
  let dist = min_distance_to_boundaries x d.boundaries in
  if dist < 0.01 then 1
  else if dist < 0.10 then 2
  else 3
