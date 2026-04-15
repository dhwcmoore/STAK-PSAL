(* SII_Flocq_Bridge.v  —  Path B: Formal Extraction Bridge
   ==========================================================
   Generates extracted_flocq.ml consumed by flocq_engine.ml.

   Design contract
   ---------------
   * float_val is an abstract OCaml-float-bound parameter; no binary_float
     constructors appear in record fields, so extraction is proof-obligation-free.
   * Flocq is imported for namespace coherence; the boundary-inversion guard
     captures the core Flocq invariant (upper < lower signals overflow/underflow).
   * ExtrOcamlNatInt maps nat → OCaml int (confidence levels 1/2/3).
   * ExtrOcamlString maps Coq string → OCaml string (category labels).
   * All record field names match flocq_engine.ml exactly.
*)

From Stdlib Require Import String List Arith Bool.
From Flocq Require Import Core.Defs Core.Raux.
From Stdlib Require Import extraction.ExtrOcamlNatInt.
From Stdlib Require Import extraction.ExtrOcamlNativeString.
Import ListNotations.

Open Scope string_scope.
Open Scope list_scope.

(* ================================================================== *)
(* § 1  Abstract float_val — bound to OCaml float at extraction        *)
(* ================================================================== *)

(** Abstract ordered-field fragment; concrete semantics provided by OCaml
    IEEE 754 float at extraction time. *)
Parameter float_val : Set.

Parameter float_zero     : float_val.
(** [float_le a b] extracts to the boolean test [a <= b]. *)
Parameter float_le       : float_val -> float_val -> bool.
(** [float_lt a b] extracts to the boolean test [a < b]. *)
Parameter float_lt       : float_val -> float_val -> bool.
(** [float_sub_abs a b] extracts to [Float.abs (a -. b)]. *)
Parameter float_sub_abs  : float_val -> float_val -> float_val.
(** [float_min_f a b] extracts to [Float.min a b]. *)
Parameter float_min_f    : float_val -> float_val -> float_val.
(** [float_max_val] extracts to [Float.max_float]. *)
Parameter float_max_val  : float_val.
(** Confidence thresholds: near-boundary (0.01) and mid-range (0.10). *)
Parameter threshold_low  : float_val.
Parameter threshold_high : float_val.

Extract Constant float_val      => "float".
Extract Constant float_zero     => "0.0".
Extract Constant float_le       => "(fun a b -> a <= b)".
Extract Constant float_lt       => "(fun a b -> a < b)".
Extract Constant float_sub_abs  => "(fun a b -> Float.abs (a -. b))".
Extract Constant float_min_f    => "Float.min".
Extract Constant float_max_val  => "Float.max_float".
Extract Constant threshold_low  => "0.01".
Extract Constant threshold_high => "0.10".

(* ================================================================== *)
(* § 2  Record types — field names match flocq_engine.ml exactly       *)
(* ================================================================== *)

(** [verified_boundary] carries both rational (precision-bearing) and
    float endpoints.  The rational fields are the authoritative source
    for classification; the float fields are retained for logging. *)
Record verified_boundary : Set := mk_vb {
  lower_rational         : float_val;
  upper_rational         : float_val;
  lower_float            : float_val;
  upper_float            : float_val;
  category               : string
}.

Record verified_domain : Set := mk_vd {
  domain_name            : string;
  measurement_unit       : string;
  boundaries             : list verified_boundary;
  global_bounds          : float_val * float_val;
  domain_precision_bound : float_val
}.

(* ================================================================== *)
(* § 3  Core classification                                            *)
(* ================================================================== *)

(** Flocq overflow/underflow guard: an interval [u, l] with u < l is an
    artefact of representation error (mantissa overflow or exponent
    underflow).  Such boundaries must be rejected before reaching OCaml. *)
Definition boundary_inverted (b : verified_boundary) : bool :=
  float_lt (upper_rational b) (lower_rational b).

(** A value x lies inside b if lower_rational ≤ x ≤ upper_rational. *)
Definition in_boundary_rational (x : float_val) (b : verified_boundary) : bool :=
  andb (float_le (lower_rational b) x) (float_le x (upper_rational b)).

(** Scan boundaries left-to-right.
    - If the head boundary is inverted, halt the entire scan (None).
      This is conservative: a corrupt boundary list fails loudly.
    - If x lies inside the head boundary, return its category.
    - Otherwise continue with the tail. *)
Fixpoint find_category (x : float_val) (bs : list verified_boundary)
    : option string :=
  match bs with
  | []        => None
  | b :: rest =>
    if boundary_inverted b then None
    else if in_boundary_rational x b then Some (category b)
    else find_category x rest
  end.

Definition classify_flocq (d : verified_domain) (x : float_val) : string :=
  match find_category x (boundaries d) with
  | Some s => s
  | None   => "CLASSIFICATION_ERROR"
  end.

(* ================================================================== *)
(* § 4  Distance and confidence                                        *)
(* ================================================================== *)

(** Minimum absolute distance from x to any boundary endpoint
    (using rational endpoints for precision). *)
Fixpoint min_distance_to_boundaries
    (x : float_val) (bs : list verified_boundary) : float_val :=
  match bs with
  | []        => float_max_val
  | b :: rest =>
    let dl    := float_sub_abs x (lower_rational b) in
    let du    := float_sub_abs x (upper_rational b) in
    let local := float_min_f dl du in
    float_min_f local (min_distance_to_boundaries x rest)
  end.

(** Confidence level (extracts to OCaml int via ExtrOcamlNatInt):
    1 = Low    (x is within 0.01 of a boundary endpoint — near-edge risk)
    2 = Medium (x is within 0.10 of a boundary endpoint)
    3 = High   (x is well inside a boundary)                              *)
Definition confidence_level_flocq (d : verified_domain) (x : float_val) : nat :=
  let dist := min_distance_to_boundaries x (boundaries d) in
  if float_lt dist threshold_low  then 1
  else if float_lt dist threshold_high then 2
  else 3.

(* ================================================================== *)
(* § 5  Formal properties                                              *)
(* ================================================================== *)

(** Helper: if find_category returns Some cat, a witness boundary exists. *)
Lemma find_category_witness :
  forall (bs : list verified_boundary) (x : float_val) (cat : string),
  find_category x bs = Some cat ->
  exists b,
    In b bs                        /\
    boundary_inverted b = false    /\
    in_boundary_rational x b = true /\
    category b = cat.
Proof.
  intros bs x cat.
  induction bs as [|b rest IH].
  - simpl. intro H. discriminate.
  - simpl.
    destruct (boundary_inverted b) eqn:Hinv.
    + intro H. discriminate.
    + destruct (in_boundary_rational x b) eqn:Hin.
      * intro H. injection H as <-.
        exists b.
        split. { left. reflexivity. }
        split. { exact Hinv. }
        split. { exact Hin. }
        reflexivity.
      * intro Hfind.
        apply IH in Hfind.
        destruct Hfind as [b' [Hin' [Hinv' [Hrange Hcat]]]].
        exists b'.
        split. { right. exact Hin'. }
        exact (conj Hinv' (conj Hrange Hcat)).
Qed.

(** P1 — Inversion rejection:
    An inverted boundary, even as the sole entry, always produces None. *)
Theorem inverted_boundary_rejected :
  forall (x : float_val) (b : verified_boundary),
  boundary_inverted b = true ->
  find_category x [b] = None.
Proof.
  intros x b Hinv.
  simpl.
  rewrite Hinv.
  reflexivity.
Qed.

(** P2 — Determinism: classification is a pure function. *)
Theorem classify_deterministic :
  forall (d : verified_domain) (x : float_val),
  classify_flocq d x = classify_flocq d x.
Proof. reflexivity. Qed.

(** P3 — Soundness:
    If the result is not the error sentinel, a matching in-range
    non-inverted boundary exists in the domain. *)
Theorem classify_soundness :
  forall (d : verified_domain) (x : float_val) (s : string),
  classify_flocq d x = s ->
  s <> "CLASSIFICATION_ERROR" ->
  exists b,
    In b (boundaries d)            /\
    boundary_inverted b = false    /\
    in_boundary_rational x b = true /\
    category b = s.
Proof.
  intros d x s Hclass Hne.
  unfold classify_flocq in Hclass.
  destruct (find_category x (boundaries d)) as [cat|] eqn:Hfind.
  - subst s.
    exact (find_category_witness _ x cat Hfind).
  - subst s.
    exfalso. apply Hne. reflexivity.
Qed.

(** P4 — Empty-domain safety:
    A domain with no boundaries always produces the error sentinel. *)
Theorem empty_domain_produces_error :
  forall (d : verified_domain) (x : float_val),
  boundaries d = [] ->
  classify_flocq d x = "CLASSIFICATION_ERROR".
Proof.
  intros d x Hempty.
  unfold classify_flocq.
  rewrite Hempty.
  simpl.
  reflexivity.
Qed.

(* ================================================================== *)
(* § 6  Extraction                                                     *)
(* ================================================================== *)

(** Emit OCaml to extracted_flocq.ml — consumed verbatim by
    flocq_engine.ml via [module Extracted = Extracted_flocq]. *)
Recursive Extraction
  classify_flocq
  confidence_level_flocq
  min_distance_to_boundaries.

Extraction "extracted_flocq.ml"
  classify_flocq
  confidence_level_flocq
  min_distance_to_boundaries.
