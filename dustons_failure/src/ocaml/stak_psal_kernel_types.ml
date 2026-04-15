type provenance = {
  projection_version : int;
  threshold          : string;
  padding_delta      : string;
  min_confidence     : string;
  max_time_delta     : int;
  ledger_width       : string;
}

type raw_witness_record = {
  raw_r_count    : int;
  raw_b_count    : int;
  raw_beta0      : int;
  raw_beta1      : int;
  raw_provenance : provenance;
}

(* Validated witness: can only be constructed via make_witness_record,
   which enforces both non-negativity and homological soundness. *)
type witness_record = {
  r_count    : int;
  b_count    : int;
  beta0      : int;
  beta1      : int;
  provenance : provenance;
}

type structural_violation =
  | ViolatesAcyclicity
  | ViolatesConnectedness

let nonnegative_counts ~r_count ~b_count ~beta0 ~beta1 =
  r_count >= 0 && b_count >= 0 && beta0 >= 0 && beta1 >= 0

let euler_holds ~r_count ~b_count ~beta0 ~beta1 =
  beta1 + r_count = b_count + beta0

let make_witness_record (raw : raw_witness_record)
  : (witness_record, string) result =
  if not (nonnegative_counts
            ~r_count:raw.raw_r_count
            ~b_count:raw.raw_b_count
            ~beta0:raw.raw_beta0
            ~beta1:raw.raw_beta1)
  then
    Error
      ("Non-negativity failed: all counts and Betti numbers must be >= 0, got "
       ^ "R_count=" ^ string_of_int raw.raw_r_count
       ^ " B_count=" ^ string_of_int raw.raw_b_count
       ^ " beta0=" ^ string_of_int raw.raw_beta0
       ^ " beta1=" ^ string_of_int raw.raw_beta1)
  else if not (euler_holds
                 ~r_count:raw.raw_r_count
                 ~b_count:raw.raw_b_count
                 ~beta0:raw.raw_beta0
                 ~beta1:raw.raw_beta1)
  then
    Error
      ("Homology soundness failed: expected beta1 + R_count = B_count + beta0, but got "
       ^ string_of_int raw.raw_beta1 ^ " + " ^ string_of_int raw.raw_r_count
       ^ " <> " ^ string_of_int raw.raw_b_count ^ " + " ^ string_of_int raw.raw_beta0)
  else
    Ok {
      r_count    = raw.raw_r_count;
      b_count    = raw.raw_b_count;
      beta0      = raw.raw_beta0;
      beta1      = raw.raw_beta1;
      provenance = raw.raw_provenance;
    }

let admissible (w : witness_record) : bool =
  w.beta0 = 1 && w.beta1 = 0

let violation_holds (v : structural_violation) (w : witness_record) : bool =
  match v with
  | ViolatesAcyclicity    -> w.beta1 <> 0
  | ViolatesConnectedness -> w.beta0 <> 1

let detect_structural_violation (w : witness_record) : structural_violation option =
  if admissible w then
    None
  else if w.beta0 <> 1 then
    Some ViolatesConnectedness
  else
    Some ViolatesAcyclicity
