open Stak_psal_kernel_types
open Stak_psal_kernel_ingest

let fail msg =
  prerr_endline ("FAIL: " ^ msg);
  exit 1

let pass msg =
  print_endline ("PASS: " ^ msg)

let expect_true name b =
  if b then pass name else fail name

let expect_false name b =
  if b then fail name else pass name

let expect_none name = function
  | None   -> pass name
  | Some _ -> fail name

let expect_decode_error name f =
  try
    let _ = f () in
    fail (name ^ " (expected Decode_error, but decoding succeeded)")
  with
  | Decode_error _ -> pass name
  | exn ->
      fail
        (name ^ " (expected Decode_error, got different exception: "
         ^ Printexc.to_string exn ^ ")")

let expect_violation name expected actual =
  match expected, actual with
  | ViolatesAcyclicity,    Some ViolatesAcyclicity    -> pass name
  | ViolatesConnectedness, Some ViolatesConnectedness -> pass name
  | _, None ->
      fail (name ^ " (expected a violation, got None)")
  | ViolatesAcyclicity, Some ViolatesConnectedness ->
      fail (name ^ " (expected ViolatesAcyclicity, got ViolatesConnectedness)")
  | ViolatesConnectedness, Some ViolatesAcyclicity ->
      fail (name ^ " (expected ViolatesConnectedness, got ViolatesAcyclicity)")

(* --- JSON fixtures -------------------------------------------------------- *)

let admissible_json = {|
{
  "R_count": 4, "B_count": 3, "beta0": 1, "beta1": 0,
  "prov": {
    "projection_version": 1, "threshold": "3/5", "padding_delta": "1/20",
    "min_confidence": "7/10", "max_time_delta": 12, "ledger_width": "5/2"
  }
}|}

let cyclic_json = {|
{
  "R_count": 4, "B_count": 4, "beta0": 1, "beta1": 1,
  "prov": {
    "projection_version": 1, "threshold": "3/5", "padding_delta": "1/20",
    "min_confidence": "7/10", "max_time_delta": 12, "ledger_width": "5/2"
  }
}|}

let disconnected_json = {|
{
  "R_count": 4, "B_count": 2, "beta0": 2, "beta1": 0,
  "prov": {
    "projection_version": 1, "threshold": "3/5", "padding_delta": "1/20",
    "min_confidence": "7/10", "max_time_delta": 12, "ledger_width": "5/2"
  }
}|}

let euler_inconsistent_json = {|
{
  "R_count": 4, "B_count": 2, "beta0": 1, "beta1": 0,
  "prov": {
    "projection_version": 1, "threshold": "3/5", "padding_delta": "1/20",
    "min_confidence": "7/10", "max_time_delta": 12, "ledger_width": "5/2"
  }
}|}

let missing_prov_field_json = {|
{
  "R_count": 4, "B_count": 3, "beta0": 1, "beta1": 0,
  "prov": {
    "projection_version": 1, "threshold": "3/5", "padding_delta": "1/20",
    "max_time_delta": 12, "ledger_width": "5/2"
  }
}|}

let negative_count_json = {|
{
  "R_count": -1, "B_count": 0, "beta0": 0, "beta1": -1,
  "prov": {
    "projection_version": 1, "threshold": "3/5", "padding_delta": "1/20",
    "min_confidence": "7/10", "max_time_delta": 12, "ledger_width": "5/2"
  }
}|}

(* --- Helpers ------------------------------------------------------------- *)

let decode_from_string s =
  s |> Yojson.Safe.from_string |> decode_witness_record

(* --- Tests ---------------------------------------------------------------- *)

let test_admissible_witness () =
  let w = decode_from_string admissible_json in
  expect_true "admissible witness decodes as admissible" (admissible w);
  expect_none
    "admissible witness yields no structural violation"
    (detect_structural_violation w)

let test_cyclic_witness () =
  let w = decode_from_string cyclic_json in
  expect_false "cyclic witness is not admissible" (admissible w);
  expect_violation
    "cyclic witness yields ViolatesAcyclicity"
    ViolatesAcyclicity
    (detect_structural_violation w);
  expect_true
    "violation_holds for acyclicity on cyclic witness"
    (violation_holds ViolatesAcyclicity w)

let test_disconnected_witness () =
  let w = decode_from_string disconnected_json in
  expect_false "disconnected witness is not admissible" (admissible w);
  expect_violation
    "disconnected witness yields ViolatesConnectedness"
    ViolatesConnectedness
    (detect_structural_violation w);
  expect_true
    "violation_holds for connectedness on disconnected witness"
    (violation_holds ViolatesConnectedness w)

let test_euler_inconsistent_witness () =
  expect_decode_error
    "Euler-inconsistent witness is rejected"
    (fun () -> decode_from_string euler_inconsistent_json)

let test_missing_provenance_field () =
  expect_decode_error
    "missing provenance field is rejected"
    (fun () -> decode_from_string missing_prov_field_json)

let test_negative_count_witness () =
  expect_decode_error
    "negative counts are rejected"
    (fun () -> decode_from_string negative_count_json)

let () =
  test_admissible_witness ();
  test_cyclic_witness ();
  test_disconnected_witness ();
  test_euler_inconsistent_witness ();
  test_missing_provenance_field ();
  test_negative_count_witness ();
  print_endline "All stak_psal_kernel ingest tests passed."
