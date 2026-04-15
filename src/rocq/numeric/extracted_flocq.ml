
type float_val = float

(** val float_le : float_val -> float_val -> bool **)

let float_le = (fun a b -> a <= b)

(** val float_lt : float_val -> float_val -> bool **)

let float_lt = (fun a b -> a < b)

(** val float_sub_abs : float_val -> float_val -> float_val **)

let float_sub_abs = (fun a b -> Float.abs (a -. b))

(** val float_min_f : float_val -> float_val -> float_val **)

let float_min_f = Float.min

(** val float_max_val : float_val **)

let float_max_val = Float.max_float

(** val threshold_low : float_val **)

let threshold_low = 0.01

(** val threshold_high : float_val **)

let threshold_high = 0.10

type verified_boundary = { lower_rational : float_val;
                           upper_rational : float_val;
                           lower_float : float_val; upper_float : float_val;
                           category : string }

type verified_domain = { domain_name : string; measurement_unit : string;
                         boundaries : verified_boundary list;
                         global_bounds : (float_val * float_val);
                         domain_precision_bound : float_val }

(** val boundary_inverted : verified_boundary -> bool **)

let boundary_inverted b =
  float_lt b.upper_rational b.lower_rational

(** val in_boundary_rational : float_val -> verified_boundary -> bool **)

let in_boundary_rational x b =
  (&&) (float_le b.lower_rational x) (float_le x b.upper_rational)

(** val find_category :
    float_val -> verified_boundary list -> string option **)

let rec find_category x = function
| [] -> None
| b :: rest ->
  if boundary_inverted b
  then None
  else if in_boundary_rational x b
       then Some b.category
       else find_category x rest

(** val classify_flocq : verified_domain -> float_val -> string **)

let classify_flocq d x =
  match find_category x d.boundaries with
  | Some s -> s
  | None -> "CLASSIFICATION_ERROR"

(** val min_distance_to_boundaries :
    float_val -> verified_boundary list -> float_val **)

let rec min_distance_to_boundaries x = function
| [] -> float_max_val
| b :: rest ->
  let dl = float_sub_abs x b.lower_rational in
  let du = float_sub_abs x b.upper_rational in
  let local = float_min_f dl du in
  float_min_f local (min_distance_to_boundaries x rest)

(** val confidence_level_flocq : verified_domain -> float_val -> int **)

let confidence_level_flocq d x =
  let dist = min_distance_to_boundaries x d.boundaries in
  if float_lt dist threshold_low
  then Stdlib.Int.succ 0
  else if float_lt dist threshold_high
       then Stdlib.Int.succ (Stdlib.Int.succ 0)
       else Stdlib.Int.succ (Stdlib.Int.succ (Stdlib.Int.succ 0))
