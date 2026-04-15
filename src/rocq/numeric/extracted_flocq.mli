
type float_val = float

val float_le : float_val -> float_val -> bool

val float_lt : float_val -> float_val -> bool

val float_sub_abs : float_val -> float_val -> float_val

val float_min_f : float_val -> float_val -> float_val

val float_max_val : float_val

val threshold_low : float_val

val threshold_high : float_val

type verified_boundary = { lower_rational : float_val;
                           upper_rational : float_val;
                           lower_float : float_val; upper_float : float_val;
                           category : string }

type verified_domain = { domain_name : string; measurement_unit : string;
                         boundaries : verified_boundary list;
                         global_bounds : (float_val * float_val);
                         domain_precision_bound : float_val }

val boundary_inverted : verified_boundary -> bool

val in_boundary_rational : float_val -> verified_boundary -> bool

val find_category : float_val -> verified_boundary list -> string option

val classify_flocq : verified_domain -> float_val -> string

val min_distance_to_boundaries :
  float_val -> verified_boundary list -> float_val

val confidence_level_flocq : verified_domain -> float_val -> int
