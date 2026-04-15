(* Shared types for numeric engines *)

(* Parsed numeric boundary *)
type boundary = {
  lower : float;
  upper : float;
  category : string;
}

(* Parsed numeric domain *)
type domain = {
  name : string;
  unit : string;
  description : string option;
  boundaries : boundary list;
  global_bounds : float * float;
}

(* Raw (string-based) config types *)
type raw_boundary = {
  lower_str: string;
  upper_str: string;
  category: string;
}

type raw_domain = {
  name: string;
  unit: string;
  description: string option;
  boundaries: raw_boundary list;
  global_bounds_str: string * string;
}

(* Output types *)
type classification_result = {
  input_value: string;
  category: string;
  confidence: [`High | `Medium | `Low];
  boundary_distance: float;
  engine_used: string;
  precision_info: string;
  timestamp: float;
}

type output_format = [`Text | `JSON | `Detailed]

type veribound_error =
  | ParseError of string
  | ClassificationError of string
  | EngineError of string * string
  | ConfigError of string

let string_of_confidence = function
  | `High -> "High"
  | `Medium -> "Medium"
  | `Low -> "Low"
