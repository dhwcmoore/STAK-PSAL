(** SIIKernelFloat.v — Stage 3B: float-evaluation model for the SII.

    This file pins binary64 / ZnearestE, defines the OCaml evaluation order,
    separates multiplication-phase and addition-phase error, and proves the
    generic composition theorem:

      |float_eval_sii − sii_real| ≤ 7·u·Tmax + 6·u·Smax

    where
      Tmax = uniform bound on each exact weighted term |w_i · x_i|
      Smax = uniform bound on each left-fold partial-sum before rounding

    Both Tmax and Smax are left as parameters here.  The bounded-input
    corollary (collapsing to a concrete constant like 49·u·Wmax) lives in
    a separate section below — that constant is NOT frozen until the Flocq
    bindings in Stage 3C confirm the derivation.

    ===================================================================
    PROOF STATUS
    ===================================================================

      unit_roundoff_pos                   PROVED
      exact_terms_sum_eq_sii_real         PROVED
      products_phase_error_bound          PROVED (modulo Hypothesis)
      addition_phase_error_bound          PROVED (modulo Hypothesis)
      sii_float_error_bound_generic       PROVED (modulo Hypothesis)

    ===================================================================
    ABSTRACT HOOKS (to be replaced in Stage 3C)
    ===================================================================

      round64                   Parameter   — will be Flocq round radix2 fexp ZnearestE
      round64_mul_rel_error     Hypothesis  — will be proved from Flocq relative_error
      round64_add_rel_error     Hypothesis  — will be proved from Flocq relative_error

    ===================================================================
    EVALUATION ORDER
    ===================================================================

    The left-fold mirrors the OCaml `BasicFloatEngine.compute_sii`:

      (((((( t1 + t2 ) + t3 ) + t4 ) + t5 ) + t6 ) + t7 )

    7 rounded multiplications + 6 rounded additions = 13 operations.
    The error budget separates these two phases.

    ===================================================================
    ON THE FINAL CONSTANT
    ===================================================================

    Under the bounded-input assumptions of SIIKernelReal.v, both
    Tmax ≤ Wmax and Smax ≤ 7·Wmax (since all terms are nonneg and
    partial sums grow toward the total).  The bounded-input corollary
    therefore gives:

      total error ≤ 7·u·Wmax + 6·u·7·Wmax = 49·u·Wmax

    This is NOT 13·u·Wmax.  The common but misleading formula
    (n-1)·u·max_i|t_i| applies when the partial-sum bound equals the
    per-term bound — which is only true when there is significant
    cancellation.  Here all terms are nonneg, so partial sums grow,
    and the bound must use Smax, not Tmax, for the addition phase.

    The bounded-input corollary at the bottom of this file uses 49·u·Wmax.
    This will become the certificate's sii_float_rounding_bound once the
    Flocq binding is complete.
*)

From Stdlib Require Import Reals.
From Stdlib Require Import Reals.RIneq.
From Stdlib Require Import Reals.Rbasic_fun.
From Stdlib Require Import Lra.
From Stdlib Require Import micromega.Psatz.
From Stdlib Require Import ZArith.
From Flocq Require Import Core.Defs.
From Flocq Require Import Core.Round_NE.
From SIINumeric Require Import SIIKernelTypes.
From SIINumeric Require Import SIIKernelReal.
From SIINumeric Require Import SIIErrorBounds.

Open Scope R_scope.

(* ── Binary64 model — pinned and documented ──────────────────────────────── *)

(** These constants fix the intended execution model: IEEE 754 binary64 with
    round-nearest-even.  OCaml's float arithmetic uses ZnearestE on all
    arithmetic operations (+., *.) via SSE2 on x86_64.  This is not a
    separate assumption — it is the specified OCaml semantics. *)
Definition prec : Z := 53%Z.
Definition emax : Z := 1024%Z.
Definition rnd  := ZnearestE.

(** Standard unit roundoff for binary64: u = 2^-53. *)
Definition unit_roundoff : R := / (2 ^ 53).

Lemma unit_roundoff_pos : 0 < unit_roundoff.
Proof.
  unfold unit_roundoff.
  apply Rinv_0_lt_compat.
  change (0 < (2:R)^53).
  apply pow_lt. lra.
Qed.

Lemma unit_roundoff_nonneg : 0 <= unit_roundoff.
Proof. apply Rlt_le, unit_roundoff_pos. Qed.

(* ── Abstract rounding hooks ─────────────────────────────────────────────── *)

(** In Stage 3C these will be replaced by concrete Flocq definitions:
      round64 := round radix2 (FLT_exp (3-emax-prec) prec) ZnearestE
    For now they are abstract parameters so the proof structure is clear
    and the file compiles without the full Flocq instantiation. *)
Parameter round64 : R -> R.

Section Round64Hypotheses.

(** Relative error for a rounded multiplication.
    Stage 3C will prove this from Flocq's `relative_error` family. *)
Hypothesis round64_mul_rel_error :
  forall x y : R,
    Rabs (round64 (x * y) - (x * y)) <= unit_roundoff * Rabs (x * y).

(** Relative error for a rounded addition. *)
Hypothesis round64_add_rel_error :
  forall x y : R,
    Rabs (round64 (x + y) - (x + y)) <= unit_roundoff * Rabs (x + y).

(* ── Exact (real-valued) terms and their sum ─────────────────────────────── *)

Definition term1_exact (w : SIIWeights) (i : SIIInputs) : R :=
  w.(w_strain) * i.(strain).
Definition term2_exact (w : SIIWeights) (i : SIIInputs) : R :=
  w.(w_strain_velocity) * i.(strain_velocity).
Definition term3_exact (w : SIIWeights) (i : SIIInputs) : R :=
  w.(w_rupture_tendency) * i.(rupture_tendency).
Definition term4_exact (w : SIIWeights) (i : SIIInputs) : R :=
  w.(w_topology_loss) * i.(topology_loss).
Definition term5_exact (w : SIIWeights) (i : SIIInputs) : R :=
  w.(w_propagation_risk) * i.(propagation_risk).
Definition term6_exact (w : SIIWeights) (i : SIIInputs) : R :=
  w.(w_memory_burden) * i.(memory_burden).
Definition term7_exact (w : SIIWeights) (i : SIIInputs) : R :=
  w.(w_persistence_tendency) * i.(persistence_tendency).

Definition exact_terms_sum (w : SIIWeights) (i : SIIInputs) : R :=
  term1_exact w i + term2_exact w i + term3_exact w i + term4_exact w i +
  term5_exact w i + term6_exact w i + term7_exact w i.

Lemma exact_terms_sum_eq_sii_real :
  forall (w : SIIWeights) (i : SIIInputs),
    exact_terms_sum w i = sii_real w i.
Proof.
  intros w i.
  unfold exact_terms_sum, sii_real,
         term1_exact, term2_exact, term3_exact, term4_exact,
         term5_exact, term6_exact, term7_exact.
  ring.
Qed.

(* ── Rounded (float) terms ───────────────────────────────────────────────── *)

Definition term1_float (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (term1_exact w i).
Definition term2_float (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (term2_exact w i).
Definition term3_float (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (term3_exact w i).
Definition term4_float (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (term4_exact w i).
Definition term5_float (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (term5_exact w i).
Definition term6_float (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (term6_exact w i).
Definition term7_float (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (term7_exact w i).

(** Sum of the seven rounded products — an intermediate value that lets
    us separate multiplication error from addition error cleanly. *)
Definition rounded_terms_sum (w : SIIWeights) (i : SIIInputs) : R :=
  term1_float w i + term2_float w i + term3_float w i + term4_float w i +
  term5_float w i + term6_float w i + term7_float w i.

(* ── OCaml-matching left-fold addition chain ─────────────────────────────── *)

(** Each add_k_pre is the exact real sum fed into the next round64 call.
    This matches BasicFloatEngine.compute_sii's left-associated +. chain.
    Naming: addN_pre is the argument to round64 at step N. *)
Definition add12_pre     (w : SIIWeights) (i : SIIInputs) : R :=
  term1_float w i + term2_float w i.
Definition add12         (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (add12_pre w i).

Definition add123_pre    (w : SIIWeights) (i : SIIInputs) : R :=
  add12 w i + term3_float w i.
Definition add123        (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (add123_pre w i).

Definition add1234_pre   (w : SIIWeights) (i : SIIInputs) : R :=
  add123 w i + term4_float w i.
Definition add1234       (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (add1234_pre w i).

Definition add12345_pre  (w : SIIWeights) (i : SIIInputs) : R :=
  add1234 w i + term5_float w i.
Definition add12345      (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (add12345_pre w i).

Definition add123456_pre (w : SIIWeights) (i : SIIInputs) : R :=
  add12345 w i + term6_float w i.
Definition add123456     (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (add123456_pre w i).

Definition add1234567_pre (w : SIIWeights) (i : SIIInputs) : R :=
  add123456 w i + term7_float w i.

Definition float_eval_sii (w : SIIWeights) (i : SIIInputs) : R :=
  round64 (add1234567_pre w i).

(* ── Error budget ────────────────────────────────────────────────────────── *)

(** Two-parameter error bound.  The bounded-input corollary below will
    substitute Tmax ≤ Wmax and Smax ≤ 7·Wmax to obtain 49·u·Wmax. *)
Definition sii_float_error (Tmax Smax : R) : R :=
  7 * unit_roundoff * Tmax + 6 * unit_roundoff * Smax.

(* ── Term-bound and partial-sum-bound predicates ─────────────────────────── *)

Definition term_abs_bound (w : SIIWeights) (i : SIIInputs) (Tmax : R) : Prop :=
  0 <= Tmax /\
  Rabs (term1_exact w i) <= Tmax /\
  Rabs (term2_exact w i) <= Tmax /\
  Rabs (term3_exact w i) <= Tmax /\
  Rabs (term4_exact w i) <= Tmax /\
  Rabs (term5_exact w i) <= Tmax /\
  Rabs (term6_exact w i) <= Tmax /\
  Rabs (term7_exact w i) <= Tmax.

Definition addition_pre_abs_bound (w : SIIWeights) (i : SIIInputs) (Smax : R) : Prop :=
  0 <= Smax /\
  Rabs (add12_pre     w i) <= Smax /\
  Rabs (add123_pre    w i) <= Smax /\
  Rabs (add1234_pre   w i) <= Smax /\
  Rabs (add12345_pre  w i) <= Smax /\
  Rabs (add123456_pre w i) <= Smax /\
  Rabs (add1234567_pre w i) <= Smax.

(* ── Sum-of-absolute-values helper lemmas ────────────────────────────────── *)

(** These use the same triangle-inequality chain pattern as SIIErrorBounds.v:
    apply Rle_trans with (sum of Rabs terms), prove triangle inequality,
    then close with lra from the per-term bounds. *)

Lemma sum7_abs_bound :
  forall d1 d2 d3 d4 d5 d6 d7 C : R,
    0 <= C ->
    Rabs d1 <= C -> Rabs d2 <= C -> Rabs d3 <= C ->
    Rabs d4 <= C -> Rabs d5 <= C -> Rabs d6 <= C ->
    Rabs d7 <= C ->
    Rabs (d1 + d2 + d3 + d4 + d5 + d6 + d7) <= 7 * C.
Proof.
  intros d1 d2 d3 d4 d5 d6 d7 C HC Hd1 Hd2 Hd3 Hd4 Hd5 Hd6 Hd7.
  apply Rle_trans with
    (Rabs d1 + Rabs d2 + Rabs d3 + Rabs d4 + Rabs d5 + Rabs d6 + Rabs d7).
  - apply Rle_trans with (Rabs (d1+d2+d3+d4+d5+d6) + Rabs d7).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with (Rabs (d1+d2+d3+d4+d5) + Rabs d6).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with (Rabs (d1+d2+d3+d4) + Rabs d5).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with (Rabs (d1+d2+d3) + Rabs d4).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with (Rabs (d1+d2) + Rabs d3).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rabs_triang.
  - lra.
Qed.

Lemma sum6_abs_bound :
  forall d1 d2 d3 d4 d5 d6 C : R,
    0 <= C ->
    Rabs d1 <= C -> Rabs d2 <= C -> Rabs d3 <= C ->
    Rabs d4 <= C -> Rabs d5 <= C -> Rabs d6 <= C ->
    Rabs (d1 + d2 + d3 + d4 + d5 + d6) <= 6 * C.
Proof.
  intros d1 d2 d3 d4 d5 d6 C HC Hd1 Hd2 Hd3 Hd4 Hd5 Hd6.
  apply Rle_trans with
    (Rabs d1 + Rabs d2 + Rabs d3 + Rabs d4 + Rabs d5 + Rabs d6).
  - apply Rle_trans with (Rabs (d1+d2+d3+d4+d5) + Rabs d6).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with (Rabs (d1+d2+d3+d4) + Rabs d5).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with (Rabs (d1+d2+d3) + Rabs d4).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with (Rabs (d1+d2) + Rabs d3).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rabs_triang.
  - lra.
Qed.

(* ── Multiplication-phase error bound ───────────────────────────────────────*)

(** The error from rounding all 7 products is at most 7·u·Tmax.

    We separate multiplication error from addition error so that the
    constants in the final bound can be read off directly. *)
Lemma products_phase_error_bound :
  forall (w : SIIWeights) (i : SIIInputs) (Tmax : R),
    term_abs_bound w i Tmax ->
    Rabs (rounded_terms_sum w i - exact_terms_sum w i)
      <= 7 * unit_roundoff * Tmax.
Proof.
  intros w i Tmax Hbound.
  unfold term_abs_bound in Hbound.
  destruct Hbound as [HTmax [Ht1 [Ht2 [Ht3 [Ht4 [Ht5 [Ht6 Ht7]]]]]]].

  (* Per-term rounding errors *)
  set (d1 := term1_float w i - term1_exact w i).
  set (d2 := term2_float w i - term2_exact w i).
  set (d3 := term3_float w i - term3_exact w i).
  set (d4 := term4_float w i - term4_exact w i).
  set (d5 := term5_float w i - term5_exact w i).
  set (d6 := term6_float w i - term6_exact w i).
  set (d7 := term7_float w i - term7_exact w i).

  assert (Hd1 : Rabs d1 <= unit_roundoff * Tmax).
  { apply Rle_trans with (unit_roundoff * Rabs (term1_exact w i)).
    - unfold d1, term1_float, term1_exact.
      apply round64_mul_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Ht1]. }

  assert (Hd2 : Rabs d2 <= unit_roundoff * Tmax).
  { apply Rle_trans with (unit_roundoff * Rabs (term2_exact w i)).
    - unfold d2, term2_float, term2_exact.
      apply round64_mul_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Ht2]. }

  assert (Hd3 : Rabs d3 <= unit_roundoff * Tmax).
  { apply Rle_trans with (unit_roundoff * Rabs (term3_exact w i)).
    - unfold d3, term3_float, term3_exact.
      apply round64_mul_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Ht3]. }

  assert (Hd4 : Rabs d4 <= unit_roundoff * Tmax).
  { apply Rle_trans with (unit_roundoff * Rabs (term4_exact w i)).
    - unfold d4, term4_float, term4_exact.
      apply round64_mul_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Ht4]. }

  assert (Hd5 : Rabs d5 <= unit_roundoff * Tmax).
  { apply Rle_trans with (unit_roundoff * Rabs (term5_exact w i)).
    - unfold d5, term5_float, term5_exact.
      apply round64_mul_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Ht5]. }

  assert (Hd6 : Rabs d6 <= unit_roundoff * Tmax).
  { apply Rle_trans with (unit_roundoff * Rabs (term6_exact w i)).
    - unfold d6, term6_float, term6_exact.
      apply round64_mul_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Ht6]. }

  assert (Hd7 : Rabs d7 <= unit_roundoff * Tmax).
  { apply Rle_trans with (unit_roundoff * Rabs (term7_exact w i)).
    - unfold d7, term7_float, term7_exact.
      apply round64_mul_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Ht7]. }

  (* The total multiplication error is d1 + … + d7 *)
  replace (rounded_terms_sum w i - exact_terms_sum w i)
    with (d1 + d2 + d3 + d4 + d5 + d6 + d7).
  2: { unfold d1, d2, d3, d4, d5, d6, d7,
             rounded_terms_sum, exact_terms_sum; ring. }

  eapply Rle_trans.
  { apply sum7_abs_bound;
      [apply Rmult_le_pos; [apply unit_roundoff_nonneg | exact HTmax]
      | exact Hd1 | exact Hd2 | exact Hd3 | exact Hd4
      | exact Hd5 | exact Hd6 | exact Hd7]. }
  lra.
Qed.

(* ── Addition-phase error bound ──────────────────────────────────────────── *)

(** The error from the 6 left-fold additions is at most 6·u·Smax.

    The error at each addition step is bounded by u · |pre-round argument|,
    and by assumption each such argument is bounded by Smax.
    These 6 errors telescope: their sum equals float_eval_sii - rounded_terms_sum. *)
Lemma addition_phase_error_bound :
  forall (w : SIIWeights) (i : SIIInputs) (Smax : R),
    addition_pre_abs_bound w i Smax ->
    Rabs (float_eval_sii w i - rounded_terms_sum w i)
      <= 6 * unit_roundoff * Smax.
Proof.
  intros w i Smax Hbound.
  unfold addition_pre_abs_bound in Hbound.
  destruct Hbound as [HSmax [H12 [H123 [H1234 [H12345 [H123456 H1234567]]]]]].

  (* Establish each definitional equality individually via reflexivity,
     then lra closes the linear goal over the named atoms.
     ring/lra both fail when applied directly after bulk unfold of nested
     round64 applications; this staged approach is robust. *)
  assert (Hp1  : add12_pre      w i = term1_float w i + term2_float w i).
  { unfold add12_pre.      reflexivity. }
  assert (Hp2  : add123_pre     w i = add12     w i + term3_float w i).
  { unfold add123_pre.     reflexivity. }
  assert (Hp3  : add1234_pre    w i = add123    w i + term4_float w i).
  { unfold add1234_pre.    reflexivity. }
  assert (Hp4  : add12345_pre   w i = add1234   w i + term5_float w i).
  { unfold add12345_pre.   reflexivity. }
  assert (Hp5  : add123456_pre  w i = add12345  w i + term6_float w i).
  { unfold add123456_pre.  reflexivity. }
  assert (Hp6  : add1234567_pre w i = add123456 w i + term7_float w i).
  { unfold add1234567_pre. reflexivity. }
  assert (Hfev : float_eval_sii  w i = round64 (add1234567_pre w i)).
  { unfold float_eval_sii. reflexivity. }
  assert (Hrs  : rounded_terms_sum w i =
    term1_float w i + term2_float w i + term3_float w i + term4_float w i +
    term5_float w i + term6_float w i + term7_float w i).
  { unfold rounded_terms_sum. reflexivity. }
  assert (Htel :
    float_eval_sii w i - rounded_terms_sum w i =
    (add12      w i - add12_pre      w i) +
    (add123     w i - add123_pre     w i) +
    (add1234    w i - add1234_pre    w i) +
    (add12345   w i - add12345_pre   w i) +
    (add123456  w i - add123456_pre  w i) +
    (float_eval_sii w i - add1234567_pre w i)).
  { lra. }
  rewrite Htel.

  (* Per-addition rounding error bounds — no set names, explicit expressions *)
  assert (He1 : Rabs (add12 w i - add12_pre w i) <= unit_roundoff * Smax).
  { apply Rle_trans with (unit_roundoff * Rabs (add12_pre w i)).
    - unfold add12. apply round64_add_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact H12]. }

  assert (He2 : Rabs (add123 w i - add123_pre w i) <= unit_roundoff * Smax).
  { apply Rle_trans with (unit_roundoff * Rabs (add123_pre w i)).
    - unfold add123. apply round64_add_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact H123]. }

  assert (He3 : Rabs (add1234 w i - add1234_pre w i) <= unit_roundoff * Smax).
  { apply Rle_trans with (unit_roundoff * Rabs (add1234_pre w i)).
    - unfold add1234. apply round64_add_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact H1234]. }

  assert (He4 : Rabs (add12345 w i - add12345_pre w i) <= unit_roundoff * Smax).
  { apply Rle_trans with (unit_roundoff * Rabs (add12345_pre w i)).
    - unfold add12345. apply round64_add_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact H12345]. }

  assert (He5 : Rabs (add123456 w i - add123456_pre w i) <= unit_roundoff * Smax).
  { apply Rle_trans with (unit_roundoff * Rabs (add123456_pre w i)).
    - unfold add123456. apply round64_add_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact H123456]. }

  assert (He6 : Rabs (float_eval_sii w i - add1234567_pre w i) <= unit_roundoff * Smax).
  { apply Rle_trans with (unit_roundoff * Rabs (add1234567_pre w i)).
    - unfold float_eval_sii. apply round64_add_rel_error.
    - apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact H1234567]. }

  eapply Rle_trans.
  { apply sum6_abs_bound;
      [apply Rmult_le_pos; [apply unit_roundoff_nonneg | exact HSmax]
      | exact He1 | exact He2 | exact He3 | exact He4 | exact He5 | exact He6]. }
  lra.
Qed.

(* ── Main Stage 3B theorem ───────────────────────────────────────────────── *)

(** Total float error = multiplication-phase error + addition-phase error.

    The triangle inequality decomposes:
      |float_eval_sii − sii_real|
        = |(float_eval_sii − rounded_terms_sum) + (rounded_terms_sum − exact_terms_sum)|
        ≤ |float_eval_sii − rounded_terms_sum| + |rounded_terms_sum − exact_terms_sum|
        ≤ 6·u·Smax + 7·u·Tmax
        = sii_float_error Tmax Smax                                         *)
Theorem sii_float_error_bound_generic :
  forall (w : SIIWeights) (i : SIIInputs) (Tmax Smax : R),
    term_abs_bound w i Tmax ->
    addition_pre_abs_bound w i Smax ->
    Rabs (float_eval_sii w i - sii_real w i)
      <= sii_float_error Tmax Smax.
Proof.
  intros w i Tmax Smax Hterm Hadd.
  rewrite <- exact_terms_sum_eq_sii_real.
  assert (Hdecomp :
    float_eval_sii w i - exact_terms_sum w i =
    (float_eval_sii w i - rounded_terms_sum w i) +
    (rounded_terms_sum w i - exact_terms_sum w i)) by ring.
  rewrite Hdecomp.
  eapply Rle_trans. { apply Rabs_triang. }
  unfold sii_float_error.
  apply Rle_trans with
    (6 * unit_roundoff * Smax + 7 * unit_roundoff * Tmax).
  { apply Rplus_le_compat.
    - apply addition_phase_error_bound; exact Hadd.
    - apply products_phase_error_bound; exact Hterm. }
  lra.
Qed.

(* ── Bounded-input corollary ─────────────────────────────────────────────── *)

(** Under the assumptions of SIIKernelReal (nonneg weights bounded by Wmax,
    inputs in [0,1]), the partial sums are nonneg and bounded by 7·Wmax.

    This gives the concrete constant 49·u·Wmax.

    NOTE: This constant is NOT frozen as the certificate value until the
    Stage 3C Flocq binding confirms it.  The `sii_float_rounding_bound` field
    in the certificate stays null until that proof is complete. *)

(** Under these assumptions, each term bound follows immediately. *)
Lemma term_bound_from_weight_bound :
  forall (w : SIIWeights) (i : SIIInputs) (Wmax : R),
    sii_weights_bounded w Wmax ->
    sii_inputs_bounded i ->
    term_abs_bound w i Wmax.
Proof.
  intros w i Wmax Hwbd Hibd.
  unfold sii_weights_bounded in Hwbd.
  destruct Hwbd as [HWmax [Hws0 [HwsW [Hwsv0 [HwsvW [Hwr0 [HwrW [Hwt0 [HwtW
    [Hwp0 [HwpW [Hwm0 [HwmW [Hwpt0 HwptW]]]]]]]]]]]]]].
  unfold sii_inputs_bounded, bounded01 in Hibd.
  destruct Hibd as [[Hs0 Hs1] [[Hsv0 Hsv1] [[Hr0 Hr1] [[Ht0 Ht1]
    [[Hp0 Hp1] [[Hm0 Hm1] [Hpt0 Hpt1]]]]]]].
  unfold term_abs_bound, term1_exact, term2_exact, term3_exact, term4_exact,
         term5_exact, term6_exact, term7_exact.
  refine (conj HWmax (conj _ (conj _ (conj _ (conj _ (conj _ (conj _ _))))))).
  all: (rewrite Rabs_pos_eq; [| apply Rmult_le_pos; assumption];
        apply Rle_trans with (Wmax * 1);
        [apply Rmult_le_compat; assumption | lra]).
Qed.

(** The bounded-input binary64 corollary is proved rigorously in SIIKernelFloatFlocq.v. *)

End Round64Hypotheses.
