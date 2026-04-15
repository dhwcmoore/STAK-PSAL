(** SIIClassification.v

    Threshold robustness: when a real number f approximates an exact real x
    within eps, and x lies strictly more than eps away from every threshold,
    classifying f gives the same warning label as classifying x.

    This file proves the pure real-to-real version of threshold robustness.
    The float version — where f = sii_float_as_R(wf, xf) and eps comes from
    a Flocq error bound — will be stated and proved in SIIErrorBounds.v once
    the float kernel exists.

    ===================================================================
    PROOF STATUS
    ===================================================================

      approx_lt_iff                        PROVED
      threshold_robustness                 PROVED  (pure real approximation)
      instability_only_near_thresholds     PROVED  (contrapositive)

    ===================================================================
    READING THIS FILE
    ===================================================================

    The central theorem is threshold_robustness.  Read it as:

      "If f is within eps of x, and x is more than eps away from every
       threshold, then classify(f) = classify(x)."

    instability_only_near_thresholds is the contrapositive:

      "If classify(f) ≠ classify(x), then x must be within eps of
       at least one threshold."

    These theorems will be instantiated by the float engine once
    SIIErrorBounds.v establishes the concrete eps for IEEE 754 doubles.
*)

From Stdlib Require Import Reals.
From Stdlib Require Import RIneq.
From Stdlib Require Import Rbasic_fun.
From Stdlib Require Import Lra.
From Stdlib Require Import Setoid Morphisms.
From Stdlib Require Import Classical_Prop.

From SIINumeric Require Import SIIKernelTypes.
From SIINumeric Require Import SIIThresholds.
Open Scope R_scope.

(* ── Distance to threshold set ───────────────────────────────────────────── *)

(** x is strictly more than eps away from every threshold. *)
Definition far_from_thresholds (t : Thresholds) (x eps : R) : Prop :=
  Rabs (x - t.(tau_watch))    > eps /\
  Rabs (x - t.(tau_high))     > eps /\
  Rabs (x - t.(tau_critical)) > eps.

(** x is within eps of at least one threshold (the borderline zone). *)
Definition near_some_threshold (t : Thresholds) (x eps : R) : Prop :=
  Rabs (x - t.(tau_watch))    <= eps \/
  Rabs (x - t.(tau_high))     <= eps \/
  Rabs (x - t.(tau_critical)) <= eps.

(* ── Key approximation lemma ─────────────────────────────────────────────── *)

(** If |f - x| <= eps and |x - tau| > eps, then f < tau iff x < tau.

    Proof sketch:
      x < tau  → tau − x > eps  → f ≤ x + eps < tau.
      x ≥ tau  → x − tau > eps  → f ≥ x − eps > tau; contradicts f < tau. *)
Lemma approx_lt_iff :
  forall (f x tau eps : R),
    Rabs (f - x) <= eps ->
    Rabs (x - tau) > eps ->
    (f < tau <-> x < tau).
Proof.
  intros f x tau eps Happrox Hfar.
  
  (* Arithmetic bounds from |f - x| <= eps *)
  (* Using Rabs_pos_eq to avoid the telescoping cancellation failure *)
  assert (Hbounds: -(eps) <= f - x <= eps).
  { unfold Rabs in Happrox; destruct Rcase_abs in Happrox; lra. }
  destruct Hbounds as [Hfx_lo Hfx_hi].

  (* Direction of gap between x and tau *)
  assert (Hxtau : x - tau > eps \/ tau - x > eps).
  { unfold Rabs in Hfar; destruct Rcase_abs in Hfar; lra. }

  split.
  - (* f < tau -> x < tau *)
    intro Hflt.
    destruct Hxtau as [Hge | Hlt].
    + (* Case: x - tau > eps *)
      lra. 
    + (* Case: tau - x > eps *)
      lra.
  - (* x < tau -> f < tau *)
    intro Hxlt.
    destruct Hxtau as [Hge | Hlt].
    + (* Case: x - tau > eps *)
      lra.
    + (* Case: tau - x > eps *)
      lra.
Qed.

(* ── Threshold robustness (pure real version) ────────────────────────────── *)

(** If f approximates x within eps and x is far from all thresholds, then
    classifying f and classifying x yield the same warning level.

    When SIIErrorBounds.v exists, instantiate:
      f   ↦  sii_float_as_R wf xf
      x   ↦  sii_real wr xr
      eps ↦  sii_epsilon                                          *)
Theorem threshold_robustness :
  forall (t : Thresholds) (f x eps : R),
    ordered_thresholds t ->
    0 <= eps ->
    Rabs (f - x) <= eps ->
    far_from_thresholds t x eps ->
    classify_sii_real t f = classify_sii_real t x.
Proof.
  intros t f x eps _Hord _Heps Happrox Hfar.
  unfold far_from_thresholds in Hfar.
  destruct Hfar as [Hwatch_far [Hhigh_far Hcrit_far]].
  assert (Hw : f < tau_watch    t <-> x < tau_watch    t).
  { apply approx_lt_iff with eps; assumption. }
  assert (Hh : f < tau_high     t <-> x < tau_high     t).
  { apply approx_lt_iff with eps; assumption. }
  assert (Hc : f < tau_critical t <-> x < tau_critical t).
  { apply approx_lt_iff with eps; assumption. }
  unfold classify_sii_real.
  destruct (Rlt_dec f (tau_watch t))    as [Hfw | Hfw];
  destruct (Rlt_dec x (tau_watch t))    as [Hxw | Hxw].
  - reflexivity.
  - exfalso. exact (Hxw (proj1 Hw Hfw)).
  - exfalso. exact (Hfw (proj2 Hw Hxw)).
  - destruct (Rlt_dec f (tau_high t))   as [Hfh | Hfh];
    destruct (Rlt_dec x (tau_high t))   as [Hxh | Hxh].
    + reflexivity.
    + exfalso. exact (Hxh (proj1 Hh Hfh)).
    + exfalso. exact (Hfh (proj2 Hh Hxh)).
    + destruct (Rlt_dec f (tau_critical t)) as [Hfc | Hfc];
      destruct (Rlt_dec x (tau_critical t)) as [Hxc | Hxc].
      * reflexivity.
      * exfalso. exact (Hxc (proj1 Hc Hfc)).
      * exfalso. exact (Hfc (proj2 Hc Hxc)).
      * reflexivity.
Qed.

(** Contrapositive: if f and x get different labels, x is near a threshold.

    Proof: by NNPP (double negation), assume x is far from all thresholds.
    Then threshold_robustness gives classify f = classify x, contradicting
    the hypothesis. *)
Theorem instability_only_near_thresholds :
  forall (t : Thresholds) (f x eps : R),
    ordered_thresholds t ->
    0 <= eps ->
    Rabs (f - x) <= eps ->
    classify_sii_real t f <> classify_sii_real t x ->
    near_some_threshold t x eps.
Proof.
  intros t f x eps Hord Heps Happrox Hne.
  apply NNPP.
  intro Hnear.
  apply Hne.
  apply threshold_robustness with eps; [exact Hord | exact Heps | exact Happrox |].
  unfold far_from_thresholds.
  unfold near_some_threshold in Hnear.
  refine (conj _ (conj _ _)).
  - apply Rnot_le_lt. intro H. apply Hnear. left.  exact H.
  - apply Rnot_le_lt. intro H. apply Hnear. right; left.  exact H.
  - apply Rnot_le_lt. intro H. apply Hnear. right; right. exact H.
Qed.
