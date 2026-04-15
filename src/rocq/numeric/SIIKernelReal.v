(** SIIKernelReal.v

    Real-valued SII definition, boundedness predicates, and monotonicity.

    ===================================================================
    PROOF STATUS
    ===================================================================

      sii_real_nonneg         PROVED
      sii_real_monotone       PROVED
      sii_real_bounded_above  PROVED

    ===================================================================
    WHAT THIS FILE DOES NOT PROVE
    ===================================================================

    - Float approximation error (see SIIKernelFloat.v, not yet created)
    - Threshold classification (see SIIThresholds.v)
    - Extraction (see extract_sii.v, not yet created)

    The time-indexed design with proved monotonicity lives in:
      src/rocq/structural_instability_index.v
    This file uses a record-of-inputs design, which is more tractable for
    extraction and for composing with a Flocq float kernel.
*)

From Stdlib Require Import Reals.
From Stdlib Require Import Reals.RIneq.
From Stdlib Require Import Lra.
From SIINumeric Require Import SIIKernelTypes.

Open Scope R_scope.

(* ── Boundedness predicates ──────────────────────────────────────────────── *)

Definition bounded01 (x : R) : Prop := 0 <= x /\ x <= 1.

Definition sii_inputs_bounded (i : SIIInputs) : Prop :=
  bounded01 i.(strain)               /\
  bounded01 i.(strain_velocity)      /\
  bounded01 i.(rupture_tendency)     /\
  bounded01 i.(topology_loss)        /\
  bounded01 i.(propagation_risk)     /\
  bounded01 i.(memory_burden)        /\
  bounded01 i.(persistence_tendency).

Definition sii_weights_nonnegative (w : SIIWeights) : Prop :=
  0 <= w.(w_strain)               /\
  0 <= w.(w_strain_velocity)      /\
  0 <= w.(w_rupture_tendency)     /\
  0 <= w.(w_topology_loss)        /\
  0 <= w.(w_propagation_risk)     /\
  0 <= w.(w_memory_burden)        /\
  0 <= w.(w_persistence_tendency).

(* ── Real-valued SII ─────────────────────────────────────────────────────── *)

(** Weighted sum of components.  Evaluation order is left-to-right addition,
    which matches the extraction target in sii_basic_float_engine.ml. *)
Definition sii_real (w : SIIWeights) (i : SIIInputs) : R :=
  w.(w_strain)               * i.(strain)
  + w.(w_strain_velocity)      * i.(strain_velocity)
  + w.(w_rupture_tendency)     * i.(rupture_tendency)
  + w.(w_topology_loss)        * i.(topology_loss)
  + w.(w_propagation_risk)     * i.(propagation_risk)
  + w.(w_memory_burden)        * i.(memory_burden)
  + w.(w_persistence_tendency) * i.(persistence_tendency).

(* ── Componentwise order ─────────────────────────────────────────────────── *)

Definition componentwise_le (i1 i2 : SIIInputs) : Prop :=
  i1.(strain)               <= i2.(strain)               /\
  i1.(strain_velocity)      <= i2.(strain_velocity)      /\
  i1.(rupture_tendency)     <= i2.(rupture_tendency)     /\
  i1.(topology_loss)        <= i2.(topology_loss)        /\
  i1.(propagation_risk)     <= i2.(propagation_risk)     /\
  i1.(memory_burden)        <= i2.(memory_burden)        /\
  i1.(persistence_tendency) <= i2.(persistence_tendency).

(* ── Theorems ────────────────────────────────────────────────────────────── *)

(** SII is nonneg whenever weights are nonneg and all inputs are nonneg.
    (bounded01 implies 0 <= x, so sii_inputs_bounded suffices.) *)
Lemma sii_real_nonneg :
  forall (w : SIIWeights) (i : SIIInputs),
    sii_weights_nonnegative w ->
    sii_inputs_bounded i ->
    0 <= sii_real w i.
Proof.
  intros w i Hwnn Hibd.
  unfold sii_real.
  unfold sii_weights_nonnegative in Hwnn.
  unfold sii_inputs_bounded, bounded01 in Hibd.
  destruct Hwnn  as [Hws [Hwsv [Hwr [Hwt [Hwp [Hwm Hwpt]]]]]].
  destruct Hibd  as [[Hs _] [[Hsv _] [[Hr _] [[Ht _] [[Hp _] [[Hm _] [Hpt _]]]]]]].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; assumption].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; assumption].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; assumption].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; assumption].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; assumption].
  apply Rplus_le_le_0_compat.
  - apply Rmult_le_pos; assumption.
  - apply Rmult_le_pos; assumption.
Qed.

(** Core monotonicity theorem: if inputs increase componentwise and weights
    are nonneg, SII does not decrease.

    This is the record-of-inputs counterpart of SII_monotone in
    structural_instability_index.v. *)
Theorem sii_real_monotone :
  forall (w : SIIWeights) (i1 i2 : SIIInputs),
    sii_weights_nonnegative w ->
    componentwise_le i1 i2 ->
    sii_real w i1 <= sii_real w i2.
Proof.
  intros w i1 i2 Hwnn Hle.
  unfold sii_real.
  unfold sii_weights_nonnegative in Hwnn.
  unfold componentwise_le in Hle.
  destruct Hwnn as [Hws [Hwsv [Hwr [Hwt [Hwp [Hwm Hwpt]]]]]].
  destruct Hle  as [Hs  [Hsv  [Hr  [Ht  [Hp  [Hm  Hpt ]]]]]].
  apply Rplus_le_compat; [|apply Rmult_le_compat_l; assumption].
  apply Rplus_le_compat; [|apply Rmult_le_compat_l; assumption].
  apply Rplus_le_compat; [|apply Rmult_le_compat_l; assumption].
  apply Rplus_le_compat; [|apply Rmult_le_compat_l; assumption].
  apply Rplus_le_compat; [|apply Rmult_le_compat_l; assumption].
  apply Rplus_le_compat.
  - apply Rmult_le_compat_l; assumption.
  - apply Rmult_le_compat_l; assumption.
Qed.

(** Helper: if weight is nonneg and input is in [0,1], the product is at most
    the weight alone.  This is the core arithmetic fact used in the bound. *)
Lemma weight_input_le_weight :
  forall (a b : R),
    0 <= a ->
    b <= 1 ->
    a * b <= a.
Proof.
  intros a b Ha Hb.
  apply Rle_trans with (a * 1).
  - apply Rmult_le_compat_l; assumption.
  - rewrite Rmult_1_r; apply Rle_refl.
Qed.

(** SII <= sum of weights when every input lies in [0,1].
    Useful for bounding the range of SII given a calibration profile. *)
Lemma sii_real_bounded_above :
  forall (w : SIIWeights) (i : SIIInputs),
    sii_weights_nonnegative w ->
    sii_inputs_bounded i ->
    sii_real w i <=
      w.(w_strain)               +
      w.(w_strain_velocity)      +
      w.(w_rupture_tendency)     +
      w.(w_topology_loss)        +
      w.(w_propagation_risk)     +
      w.(w_memory_burden)        +
      w.(w_persistence_tendency).
Proof.
  intros w i Hwnn Hibd.
  unfold sii_real.
  destruct Hwnn as [Hws [Hwsv [Hwr [Hwt [Hwp [Hwm Hwpt]]]]]].
  destruct Hibd as [[_ Hs] [[_ Hsv] [[_ Hr] [[_ Ht] [[_ Hp] [[_ Hm] [_ Hpt]]]]]]].
  assert (H1 : w.(w_strain)               * i.(strain)               <= w.(w_strain)).
  { apply weight_input_le_weight; assumption. }
  assert (H2 : w.(w_strain_velocity)      * i.(strain_velocity)      <= w.(w_strain_velocity)).
  { apply weight_input_le_weight; assumption. }
  assert (H3 : w.(w_rupture_tendency)     * i.(rupture_tendency)     <= w.(w_rupture_tendency)).
  { apply weight_input_le_weight; assumption. }
  assert (H4 : w.(w_topology_loss)        * i.(topology_loss)        <= w.(w_topology_loss)).
  { apply weight_input_le_weight; assumption. }
  assert (H5 : w.(w_propagation_risk)     * i.(propagation_risk)     <= w.(w_propagation_risk)).
  { apply weight_input_le_weight; assumption. }
  assert (H6 : w.(w_memory_burden)        * i.(memory_burden)        <= w.(w_memory_burden)).
  { apply weight_input_le_weight; assumption. }
  assert (H7 : w.(w_persistence_tendency) * i.(persistence_tendency) <= w.(w_persistence_tendency)).
  { apply weight_input_le_weight; assumption. }
  lra.
Qed.
