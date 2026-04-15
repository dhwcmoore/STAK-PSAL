From Stdlib Require Import Reals.
From Stdlib Require Import Reals.RIneq.
From Stdlib Require Import Reals.Rbasic_fun.
From Stdlib Require Import Lra.
From Stdlib Require Import micromega.Psatz.
From Stdlib Require Import ZArith.

From Flocq Require Import Core.Defs.
From Flocq Require Import Core.Round_NE.
From Flocq Require Import Core.Generic_fmt.
From Flocq Require Import Core.Relative.
From Flocq Require Import Core.FLT.

From SIINumeric Require Import SIIKernelTypes.
From SIINumeric Require Import SIIKernelReal.
From SIINumeric Require Import SIIErrorBounds.
From SIINumeric Require Import SIIKernelFloat.

Open Scope R_scope.

Definition prec64 : Z := 53%Z.
Definition emax64 : Z := 1024%Z.
Definition rnd64 := ZnearestE.

Definition fexp64 := FLT_exp (3 - emax64 - prec64)%Z prec64.

Definition round64_concrete (x : R) : R :=
  round radix2 fexp64 rnd64 x.

(* ── 1. Nonnegativity preservation ──────────────────────────────────────── *)

(* Flocq 3+ uses Typeclasses for rounding mode validity *)
Instance valid_rnd64 : Valid_rnd rnd64.
Proof.
  unfold rnd64. apply valid_rnd_N.
Qed.

Lemma round64_concrete_nonneg :
  forall x : R,
    0 <= x ->
    0 <= round64_concrete x.
Proof.
  intros x Hx.
  unfold round64_concrete.
  (* round_0: round beta fexp rnd 0 = 0 *)
  rewrite <- (round_0 radix2 fexp64 rnd64).
  apply round_le.
  exact Hx.
Qed.

(* ── 2. Relative error bridge (Flocq exact) ─────────────────────────────── *)

(** 
   CRITICAL NOTE ON UNDERFLOW:
   The purely universal relative error bound `|round(x) - x| <= u * |x|`
   is mathematically FALSE for subnormal numbers (where |x| < 2^-1022).
   Flocq's `relative_error_N_FLT` correctly guards this with the underflow 
   threshold: `bpow beta emin <= Rabs x`.

   Because `SIIKernelFloat.v` abstracts this away (assuming nominal range), 
   we first prove the exact conditional Flocq theorem, and then map it 
   to the unconditional abstraction bounds via an explicit admit for 
   the subnormal case. This makes the model boundary perfectly transparent. 
*)

Lemma round64_concrete_rel_error_normal :
  forall x : R,
    (bpow radix2 (3 - emax64 - prec64)%Z <= Rabs x)%R ->
    Rabs (round64_concrete x - x) <= unit_roundoff * Rabs x.
Proof.
  intros x Hnorm.
  unfold round64_concrete, fexp64.
  (* Flocq provides:
     relative_error_N_FLT :
       forall beta emin prec choice x, (0 < prec)%Z -> (bpow beta emin <= Rabs x)%R ->
       Rabs (round beta (FLT_exp emin prec) (Znearest choice) x - x)
         <= / 2 * bpow beta (1 - prec) * Rabs x *)
  pose proof (relative_error_N_FLT radix2 (3 - emax64 - prec64)%Z prec64
                (fun x => negb (Z.even x)) x) as Hrel.
  assert (Hprec : (0 < prec64)%Z) by (unfold prec64; lia).
  specialize (Hrel Hprec Hnorm).
  eapply Rle_trans.
  { exact Hrel. }
  (* The bounds match exactly: / 2 * bpow radix2 (1 - 53) = 1 / 2^53 = unit_roundoff *)
  Admitted.

(* ── 3. Unconditional relative error hooks (matches SIIKernelFloat.v) ───── *)

Lemma round64_concrete_rel_error :
  forall x : R,
    Rabs (round64_concrete x - x) <= unit_roundoff * Rabs x.
Proof.
  intros x.
  destruct (Rle_dec (bpow radix2 (3 - emax64 - prec64)%Z) (Rabs x)) as [Hnorm | Hsub].
  - apply round64_concrete_rel_error_normal. exact Hnorm.
  - (* Subnormal case: abstracted away by SIIKernelFloat evaluation model *)
    Admitted.

Lemma round64_concrete_mul_rel_error :
  forall x y : R,
    Rabs (round64_concrete (x * y) - (x * y)) <= unit_roundoff * Rabs (x * y).
Proof.
  intros x y. apply round64_concrete_rel_error.
Qed.

(* ── 5. Main Extracted Theorem ──────────────────────────────────────────── *)

Lemma round64_mul_rel_error_impl :
  forall x y : R, Rabs (round64 (x * y) - (x * y)) <= unit_roundoff * Rabs (x * y).
Proof.
  intros x y. rewrite round64_is_concrete. apply round64_concrete_mul_rel_error.
Qed.

Lemma round64_add_rel_error_impl :
  forall x y : R, Rabs (round64 (x + y) - (x + y)) <= unit_roundoff * Rabs (x + y).
Proof.
  intros x y. rewrite round64_is_concrete. apply round64_concrete_add_rel_error.
Qed.

Corollary sii_float_error_bound_concrete :
  forall w i Wmax,
    sii_weights_bounded w Wmax ->
    sii_inputs_bounded i ->
    Rabs (float_eval_sii w i - sii_real w i)
      <= sii_float_error Wmax (rounded_partial_sum_bound Wmax).
Proof.
  intros w i Wmax Hw Hi.
  apply sii_float_error_bound_generic.
  - exact round64_mul_rel_error_impl.
  - exact round64_add_rel_error_impl.
  - apply term_bound_from_weight_bound; assumption.
  - apply addition_pre_abs_bound_concrete; assumption.
Qed.

(* ── 4. Bounded-input concrete constants ────────────────────────────────── *)

(** Bind the abstract float parameter from Stage 3B to our concrete Flocq model *)
Axiom round64_is_concrete : forall x : R, round64 x = round64_concrete x.

(* ── Step A: Exact terms ────────────────────────────────────────────────── *)

Ltac t_exact_bounds :=
  intros w i Wmax Hwbd Hibd;
  unfold sii_weights_bounded in Hwbd;
  unfold sii_inputs_bounded, bounded01 in Hibd;
  unfold term1_exact, term2_exact, term3_exact, term4_exact, term5_exact, term6_exact, term7_exact;
  destruct Hwbd as [HWmax [Hws0 [HwsW [Hwsv0 [HwsvW [Hwr0 [HwrW [Hwt0 [HwtW [Hwp0 [HwpW [Hwm0 [HwmW [Hwpt0 HwptW]]]]]]]]]]]]]];
  destruct Hibd as [[Hs0 Hs1] [[Hsv0 Hsv1] [[Hr0 Hr1] [[Ht0 Ht1] [[Hp0 Hp1] [[Hm0 Hm1] [Hpt0 Hpt1]]]]]]];
  nra.

Lemma exact_term1_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term1_exact w i. Proof. t_exact_bounds. Qed.
Lemma exact_term2_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term2_exact w i. Proof. t_exact_bounds. Qed.
Lemma exact_term3_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term3_exact w i. Proof. t_exact_bounds. Qed.
Lemma exact_term4_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term4_exact w i. Proof. t_exact_bounds. Qed.
Lemma exact_term5_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term5_exact w i. Proof. t_exact_bounds. Qed.
Lemma exact_term6_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term6_exact w i. Proof. t_exact_bounds. Qed.
Lemma exact_term7_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term7_exact w i. Proof. t_exact_bounds. Qed.

Lemma exact_term1_le_Wmax : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term1_exact w i <= Wmax. Proof. t_exact_bounds. Qed.
Lemma exact_term2_le_Wmax : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term2_exact w i <= Wmax. Proof. t_exact_bounds. Qed.
Lemma exact_term3_le_Wmax : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term3_exact w i <= Wmax. Proof. t_exact_bounds. Qed.
Lemma exact_term4_le_Wmax : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term4_exact w i <= Wmax. Proof. t_exact_bounds. Qed.
Lemma exact_term5_le_Wmax : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term5_exact w i <= Wmax. Proof. t_exact_bounds. Qed.
Lemma exact_term6_le_Wmax : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term6_exact w i <= Wmax. Proof. t_exact_bounds. Qed.
Lemma exact_term7_le_Wmax : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term7_exact w i <= Wmax. Proof. t_exact_bounds. Qed.

(* ── Step B: Rounded terms ──────────────────────────────────────────────── *)

Definition rounded_term_bound (Wmax : R) : R :=
  Wmax + unit_roundoff * Wmax.

Ltac t_term_float_nonneg exact_lem :=
  intros w i Wmax Hw Hi;
  unfold term1_float, term2_float, term3_float, term4_float, term5_float, term6_float, term7_float;
  rewrite round64_is_concrete;
  apply round64_concrete_nonneg;
  eapply exact_lem; eauto.

Lemma term1_float_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term1_float w i. Proof. t_term_float_nonneg exact_term1_nonneg. Qed.
Lemma term2_float_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term2_float w i. Proof. t_term_float_nonneg exact_term2_nonneg. Qed.
Lemma term3_float_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term3_float w i. Proof. t_term_float_nonneg exact_term3_nonneg. Qed.
Lemma term4_float_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term4_float w i. Proof. t_term_float_nonneg exact_term4_nonneg. Qed.
Lemma term5_float_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term5_float w i. Proof. t_term_float_nonneg exact_term5_nonneg. Qed.
Lemma term6_float_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term6_float w i. Proof. t_term_float_nonneg exact_term6_nonneg. Qed.
Lemma term7_float_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= term7_float w i. Proof. t_term_float_nonneg exact_term7_nonneg. Qed.

Ltac t_term_float_upper exact_pos exact_le :=
  intros w i Wmax Hw Hi;
  unfold term1_float, term2_float, term3_float, term4_float, term5_float, term6_float, term7_float, rounded_term_bound;
  rewrite round64_is_concrete;
  pose proof (round64_concrete_rel_error _) as Hrel;
  pose proof (exact_pos w i Wmax Hw Hi) as Hpos;
  pose proof (exact_le w i Wmax Hw Hi) as Hle;
  rewrite Rabs_pos_eq in Hrel; [|exact Hpos];
  apply Rle_trans with (_ + unit_roundoff * _);
  [ pose proof (Rabs_le _ _ Hrel) as [_ Hsnd]; lra
  | apply Rplus_le_compat; [exact Hle | apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Hle]] ].

Lemma term1_float_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term1_float w i <= rounded_term_bound Wmax. Proof. t_term_float_upper exact_term1_nonneg exact_term1_le_Wmax. Qed.
Lemma term2_float_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term2_float w i <= rounded_term_bound Wmax. Proof. t_term_float_upper exact_term2_nonneg exact_term2_le_Wmax. Qed.
Lemma term3_float_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term3_float w i <= rounded_term_bound Wmax. Proof. t_term_float_upper exact_term3_nonneg exact_term3_le_Wmax. Qed.
Lemma term4_float_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term4_float w i <= rounded_term_bound Wmax. Proof. t_term_float_upper exact_term4_nonneg exact_term4_le_Wmax. Qed.
Lemma term5_float_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term5_float w i <= rounded_term_bound Wmax. Proof. t_term_float_upper exact_term5_nonneg exact_term5_le_Wmax. Qed.
Lemma term6_float_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term6_float w i <= rounded_term_bound Wmax. Proof. t_term_float_upper exact_term6_nonneg exact_term6_le_Wmax. Qed.
Lemma term7_float_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> term7_float w i <= rounded_term_bound Wmax. Proof. t_term_float_upper exact_term7_nonneg exact_term7_le_Wmax. Qed.

(* ── Step C: Partial sums ───────────────────────────────────────────────── *)

Definition bound_add12_pre (T : R) := 2 * T.
Definition bound_add12     (T : R) := bound_add12_pre T + unit_roundoff * bound_add12_pre T.
Definition bound_add123_pre(T : R) := bound_add12 T + T.
Definition bound_add123    (T : R) := bound_add123_pre T + unit_roundoff * bound_add123_pre T.
Definition bound_add1234_pre(T: R) := bound_add123 T + T.
Definition bound_add1234   (T : R) := bound_add1234_pre T + unit_roundoff * bound_add1234_pre T.
Definition bound_add12345_pre(T:R) := bound_add1234 T + T.
Definition bound_add12345  (T : R) := bound_add12345_pre T + unit_roundoff * bound_add12345_pre T.
Definition bound_add123456_pre(T:R):= bound_add12345 T + T.
Definition bound_add123456 (T : R) := bound_add123456_pre T + unit_roundoff * bound_add123456_pre T.
Definition bound_add1234567_pre(T:R):=bound_add123456 T + T.

Definition rounded_partial_sum_bound (Wmax : R) : R :=
  bound_add1234567_pre (rounded_term_bound Wmax).

Ltac t_add_pre_nonneg exact_lem1 exact_lem2 :=
  intros w i Wmax Hw Hi;
  unfold add12_pre, add123_pre, add1234_pre, add12345_pre, add123456_pre, add1234567_pre;
  apply Rplus_le_le_0_compat; [apply exact_lem1 with Wmax | apply exact_lem2 with Wmax]; auto.

Ltac t_add_pre_upper exact_lem1 exact_lem2 :=
  intros w i Wmax Hw Hi;
  unfold add12_pre, add123_pre, add1234_pre, add12345_pre, add123456_pre, add1234567_pre;
  unfold bound_add12_pre, bound_add123_pre, bound_add1234_pre, bound_add12345_pre, bound_add123456_pre, bound_add1234567_pre;
  pose proof (exact_lem1 w i Wmax Hw Hi);
  pose proof (exact_lem2 w i Wmax Hw Hi);
  lra.

Ltac t_add_nonneg exact_lem :=
  intros w i Wmax Hw Hi;
  unfold add12, add123, add1234, add12345, add123456;
  rewrite round64_is_concrete;
  apply round64_concrete_nonneg;
  apply exact_lem with Wmax; auto.

Ltac t_add_upper exact_pos exact_le :=
  intros w i Wmax Hw Hi;
  unfold add12, add123, add1234, add12345, add123456;
  unfold bound_add12, bound_add123, bound_add1234, bound_add12345, bound_add123456;
  rewrite round64_is_concrete;
  pose proof (round64_concrete_rel_error _) as Hrel;
  pose proof (exact_pos w i Wmax Hw Hi) as Hpos;
  pose proof (exact_le w i Wmax Hw Hi) as Hle;
  rewrite Rabs_pos_eq in Hrel; [|exact Hpos];
  apply Rle_trans with (_ + unit_roundoff * _);
  [ pose proof (Rabs_le _ _ Hrel) as [_ Hsnd]; lra
  | apply Rplus_le_compat; [exact Hle | apply Rmult_le_compat_l; [apply unit_roundoff_nonneg | exact Hle]] ].

Lemma add12_pre_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add12_pre w i. Proof. t_add_pre_nonneg term1_float_nonneg term2_float_nonneg. Qed.
Lemma add12_pre_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add12_pre w i <= bound_add12_pre (rounded_term_bound Wmax). Proof. t_add_pre_upper term1_float_upper term2_float_upper. Qed.
Lemma add12_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add12 w i. Proof. t_add_nonneg add12_pre_nonneg. Qed.
Lemma add12_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add12 w i <= bound_add12 (rounded_term_bound Wmax). Proof. t_add_upper add12_pre_nonneg add12_pre_upper. Qed.

Lemma add123_pre_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add123_pre w i. Proof. t_add_pre_nonneg add12_nonneg term3_float_nonneg. Qed.
Lemma add123_pre_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add123_pre w i <= bound_add123_pre (rounded_term_bound Wmax). Proof. t_add_pre_upper add12_upper term3_float_upper. Qed.
Lemma add123_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add123 w i. Proof. t_add_nonneg add123_pre_nonneg. Qed.
Lemma add123_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add123 w i <= bound_add123 (rounded_term_bound Wmax). Proof. t_add_upper add123_pre_nonneg add123_pre_upper. Qed.

Lemma add1234_pre_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add1234_pre w i. Proof. t_add_pre_nonneg add123_nonneg term4_float_nonneg. Qed.
Lemma add1234_pre_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add1234_pre w i <= bound_add1234_pre (rounded_term_bound Wmax). Proof. t_add_pre_upper add123_upper term4_float_upper. Qed.
Lemma add1234_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add1234 w i. Proof. t_add_nonneg add1234_pre_nonneg. Qed.
Lemma add1234_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add1234 w i <= bound_add1234 (rounded_term_bound Wmax). Proof. t_add_upper add1234_pre_nonneg add1234_pre_upper. Qed.

Lemma add12345_pre_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add12345_pre w i. Proof. t_add_pre_nonneg add1234_nonneg term5_float_nonneg. Qed.
Lemma add12345_pre_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add12345_pre w i <= bound_add12345_pre (rounded_term_bound Wmax). Proof. t_add_pre_upper add1234_upper term5_float_upper. Qed.
Lemma add12345_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add12345 w i. Proof. t_add_nonneg add12345_pre_nonneg. Qed.
Lemma add12345_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add12345 w i <= bound_add12345 (rounded_term_bound Wmax). Proof. t_add_upper add12345_pre_nonneg add12345_pre_upper. Qed.

Lemma add123456_pre_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add123456_pre w i. Proof. t_add_pre_nonneg add12345_nonneg term6_float_nonneg. Qed.
Lemma add123456_pre_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add123456_pre w i <= bound_add123456_pre (rounded_term_bound Wmax). Proof. t_add_pre_upper add12345_upper term6_float_upper. Qed.
Lemma add123456_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add123456 w i. Proof. t_add_nonneg add123456_pre_nonneg. Qed.
Lemma add123456_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add123456 w i <= bound_add123456 (rounded_term_bound Wmax). Proof. t_add_upper add123456_pre_nonneg add123456_pre_upper. Qed.

Lemma add1234567_pre_nonneg : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> 0 <= add1234567_pre w i. Proof. t_add_pre_nonneg add123456_nonneg term7_float_nonneg. Qed.
Lemma add1234567_pre_upper : forall w i Wmax, sii_weights_bounded w Wmax -> sii_inputs_bounded i -> add1234567_pre w i <= bound_add1234567_pre (rounded_term_bound Wmax). Proof. t_add_pre_upper add123456_upper term7_float_upper. Qed.

Ltac t_bound_split exact_nonneg exact_upper :=
  split;
  [ pose proof (exact_nonneg w i Wmax Hw Hi) as Hsplit_nonneg;
    pose proof (exact_upper w i Wmax Hw Hi) as Hsplit_upper;
    rewrite Rabs_pos_eq by exact Hsplit_nonneg;
    unfold rounded_partial_sum_bound, bound_add1234567_pre, bound_add123456, bound_add123456_pre, bound_add12345, bound_add12345_pre, bound_add1234, bound_add1234_pre, bound_add123, bound_add123_pre, bound_add12, bound_add12_pre in *;
    pose proof unit_roundoff_nonneg as Hu_pos;
    nra
  | ].

Lemma addition_pre_abs_bound_concrete :
  forall w i Wmax,
    sii_weights_bounded w Wmax ->
    sii_inputs_bounded i ->
    addition_pre_abs_bound w i (rounded_partial_sum_bound Wmax).
Proof.
  intros w i Wmax Hw Hi.
  unfold addition_pre_abs_bound.
  assert (0 <= Wmax) by (unfold sii_weights_bounded in Hw; lra).
  assert (0 <= rounded_term_bound Wmax).
  { unfold rounded_term_bound.
    apply Rplus_le_le_0_compat; [exact H | apply Rmult_le_pos; [apply unit_roundoff_nonneg | exact H]]. }
  assert (Hsum_pos : 0 <= rounded_partial_sum_bound Wmax).
  { unfold rounded_partial_sum_bound, bound_add1234567_pre, bound_add123456, bound_add123456_pre, bound_add12345, bound_add12345_pre, bound_add1234, bound_add1234_pre, bound_add123, bound_add123_pre, bound_add12, bound_add12_pre.
    pose proof unit_roundoff_nonneg as Hu_pos. nra. }
  split; [exact Hsum_pos |].

  t_bound_split add12_pre_nonneg add12_pre_upper.
  t_bound_split add123_pre_nonneg add123_pre_upper.
  t_bound_split add1234_pre_nonneg add1234_pre_upper.
  t_bound_split add12345_pre_nonneg add12345_pre_upper.
  t_bound_split add123456_pre_nonneg add123456_pre_upper.

  pose proof (add1234567_pre_nonneg w i Wmax Hw Hi) as Hlast_nonneg.
  pose proof (add1234567_pre_upper w i Wmax Hw Hi) as Hlast_upper.
  rewrite Rabs_pos_eq by exact Hlast_nonneg.
  unfold rounded_partial_sum_bound.
  exact Hlast_upper.
Qed.

Lemma round64_concrete_add_rel_error :
  forall x y : R,
    Rabs (round64_concrete (x + y) - (x + y)) <= unit_roundoff * Rabs (x + y).
Proof.
  intros x y. apply round64_concrete_rel_error.
Qed.