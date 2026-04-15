(* witness_gate.ml
   ================
   Minimal OCaml binary for Tier-2 adversarial Euler audit.

   Reads a STAK-PSAL witness JSON from a file (argv[1]) or stdin,
   runs the full kernel validation pipeline, and prints a single
   JSON verdict line to stdout.

   Exit code is always 0; verdict is in the output.

   Output variants:
     {"verdict":"ADMISSIBLE"}
     {"verdict":"VIOLATES_CONNECTEDNESS"}
     {"verdict":"VIOLATES_ACYCLICITY"}
     {"verdict":"DECODE_ERROR","error":"<escaped message>"}
*)

open Stak_psal_kernel_types
open Stak_psal_kernel_ingest

(* ── JSON string escaping (avoids dependency on a JSON output library) ── *)

let json_escape s =
  let b = Buffer.create (String.length s + 16) in
  String.iter (fun c ->
    match c with
    | '"'  -> Buffer.add_string b "\\\""
    | '\\' -> Buffer.add_string b "\\\\"
    | '\n' -> Buffer.add_string b "\\n"
    | '\r' -> Buffer.add_string b "\\r"
    | '\t' -> Buffer.add_string b "\\t"
    | c    -> Buffer.add_char   b c
  ) s;
  Buffer.contents b

let print_verdict = function
  | `Admissible    -> print_endline {|{"verdict":"ADMISSIBLE"}|}
  | `Connectedness -> print_endline {|{"verdict":"VIOLATES_CONNECTEDNESS"}|}
  | `Acyclicity    -> print_endline {|{"verdict":"VIOLATES_ACYCLICITY"}|}
  | `DecodeError m ->
      Printf.printf "{\"verdict\":\"DECODE_ERROR\",\"error\":\"%s\"}\n"
        (json_escape m)

(* ── Core pipeline ─────────────────────────────────────────────────── *)

let run (json : Yojson.Safe.t) : unit =
  let verdict =
    match
      (try Ok (decode_witness_record json)
       with Decode_error m -> Error m)
    with
    | Error m -> `DecodeError m
    | Ok w ->
      (match detect_structural_violation w with
       | None                       -> `Admissible
       | Some ViolatesConnectedness -> `Connectedness
       | Some ViolatesAcyclicity    -> `Acyclicity)
  in
  print_verdict verdict

let () =
  let json =
    if Array.length Sys.argv > 1 then
      Yojson.Safe.from_file Sys.argv.(1)
    else
      Yojson.Safe.from_channel stdin
  in
  run json
