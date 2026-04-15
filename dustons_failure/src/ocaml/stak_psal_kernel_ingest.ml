open Stak_psal_kernel_types

exception Decode_error of string

let fail msg = raise (Decode_error msg)

let member name = function
  | `Assoc fields ->
      (match List.assoc_opt name fields with
       | Some v -> v
       | None   -> fail ("Missing field: " ^ name))
  | _ -> fail "Expected JSON object"

let to_int field_name = function
  | `Int n     -> n
  | `Intlit s  ->
      (try int_of_string s
       with Failure _ -> fail ("Invalid integer literal in field: " ^ field_name))
  | _          -> fail ("Expected integer in field: " ^ field_name)

let to_string field_name = function
  | `String s -> s
  | _         -> fail ("Expected string in field: " ^ field_name)

let decode_provenance (json : Yojson.Safe.t) : provenance =
  {
    projection_version =
      json |> member "projection_version" |> to_int "projection_version";
    threshold =
      json |> member "threshold" |> to_string "threshold";
    padding_delta =
      json |> member "padding_delta" |> to_string "padding_delta";
    min_confidence =
      json |> member "min_confidence" |> to_string "min_confidence";
    max_time_delta =
      json |> member "max_time_delta" |> to_int "max_time_delta";
    ledger_width =
      json |> member "ledger_width" |> to_string "ledger_width";
  }

let decode_witness_record (json : Yojson.Safe.t) : witness_record =
  let raw =
    {
      raw_r_count    = json |> member "R_count" |> to_int "R_count";
      raw_b_count    = json |> member "B_count" |> to_int "B_count";
      raw_beta0      = json |> member "beta0"   |> to_int "beta0";
      raw_beta1      = json |> member "beta1"   |> to_int "beta1";
      raw_provenance = json |> member "prov"    |> decode_provenance;
    }
  in
  match make_witness_record raw with
  | Ok w      -> w
  | Error msg -> fail msg

let decode_witness_file (path : string) : witness_record =
  path |> Yojson.Safe.from_file |> decode_witness_record
