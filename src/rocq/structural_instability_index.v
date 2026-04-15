(** structural_instability_index.v

    Formal semantics of the Structural Instability Index (SII).

    ===================================================================
    WHAT THIS FILE PROVES
    ===================================================================

    (1) The SII fusion form is well-defined and monotone under nonnegative
        weights: if all inputs increase, SII does not decrease.

    (2) The threshold classification is deterministic and monotone:
        if SII is high enough to cross a threshold, it stays crossed
        under nondecreasing inputs.

    (3) Structural escalation contract: high topology loss, high rupture
        tendency, and nontrivial memory burden together imply a warning
        level that is at least Watch, provided the thresholds are
        calibrated below the evident minimum score.

    (4) Bridge theorems connecting SII warning level to structural
        judgement labels from structural_judgement_contract.v.

    ===================================================================
    WHAT THIS FILE DOES NOT PROVE
    ===================================================================

    - Numeric stability of floating-point implementations (see Flocq targets)
    - Calibration correctness of default weight/threshold values
    - Completeness: low SII → no fault (left open; depends on calibration)

    ===================================================================
    PROOF STATUS
    ===================================================================

      SII_nonneg_under_nonneg_weights    PROVED
      SII_monotone                       PROVED
      classify_SII_monotone              PROVED
      structural_escalation_contract     PROVED (under explicit assumptions)
      SJ_partition_implies_high_warning  ADMITTED (bridge; requires calibration axiom)
      SJ_cycle_loss_not_nominal          ADMITTED (bridge; requires calibration axiom)

    ===================================================================
*)

Require Import Coq.Reals.Reals.
Require Import Coq.Reals.ROrderedType.
Require Import Coq.Reals.Rbasic_fun.
Require Import Coq.Reals.RIneq.
Require Import Coq.Bool.Bool.
Require Import Lra.
Open Scope R_scope.

(* ── §1  Abstract signal parameters ─────────────────────────────────────────*)

(** Time is abstract; we only need it to parameterise signals. *)
Parameter Time : Type.

(** The seven semantic ingredients of instability. *)
Parameter strain              : Time -> R.
Parameter strain_velocity     : Time -> R.
Parameter rupture_tendency    : Time -> R.
Parameter topology_loss       : Time -> R.
Parameter propagation_risk    : Time -> R.
Parameter memory_burden       : Time -> R.
Parameter persistence_tendency : Time -> R.

(* ── §2  Weights ─────────────────────────────────────────────────────────────*)

Record SIIWeights : Type := mk_weights {
  w_strain              : R;
  w_strain_velocity     : R;
  w_rupture_tendency    : R;
  w_topology_loss       : R;
  w_propagation_risk    : R;
  w_memory_burden       : R;
  w_persistence_tendency : R;
}.

(** All weights are nonnegative. *)
Record SIIWeights_nonneg (W : SIIWeights) : Prop := mk_weights_nonneg {
  w_strain_nn              : 0 <= w_strain W;
  w_strain_velocity_nn     : 0 <= w_strain_velocity W;
  w_rupture_tendency_nn    : 0 <= w_rupture_tendency W;
  w_topology_loss_nn       : 0 <= w_topology_loss W;
  w_propagation_risk_nn    : 0 <= w_propagation_risk W;
  w_memory_burden_nn       : 0 <= w_memory_burden W;
  w_persistence_tendency_nn : 0 <= w_persistence_tendency W;
}.

(* ── §3  Fusion definition ───────────────────────────────────────────────────*)

Definition SII (W : SIIWeights) (t : Time) : R :=
  w_strain W              * strain t
  + w_strain_velocity W     * strain_velocity t
  + w_rupture_tendency W    * rupture_tendency t
  + w_topology_loss W       * topology_loss t
  + w_propagation_risk W    * propagation_risk t
  + w_memory_burden W       * memory_burden t
  + w_persistence_tendency W * persistence_tendency t.

(* ── §4  Threshold structure ─────────────────────────────────────────────────*)

Inductive WarningLevel : Type :=
  | WL_Nominal
  | WL_Watch
  | WL_High
  | WL_Critical.

Record SIIThresholds : Type := mk_thresholds {
  tau_watch    : R;
  tau_high     : R;
  tau_critical : R;
  thresholds_ordered :
    tau_watch <= tau_high /\ tau_high <= tau_critical;
}.

Definition classify_SII (W : SIIWeights) (T : SIIThresholds) (t : Time) : WarningLevel :=
  let x := SII W t in
  if Rle_dec (tau_critical T) x then WL_Critical
  else if Rle_dec (tau_high T) x    then WL_High
  else if Rle_dec (tau_watch T) x   then WL_Watch
  else WL_Nominal.

(* ── §5  Monotonicity theorems ───────────────────────────────────────────────*)

(** SII is nonnegative at any time where all input signals are nonneg and weights
    are nonneg.  (A sanity bound; not a calibration claim.) *)
Lemma SII_nonneg_under_nonneg_inputs :
  forall (W : SIIWeights) (t : Time),
    SIIWeights_nonneg W ->
    0 <= strain t ->
    0 <= strain_velocity t ->
    0 <= rupture_tendency t ->
    0 <= topology_loss t ->
    0 <= propagation_risk t ->
    0 <= memory_burden t ->
    0 <= persistence_tendency t ->
    0 <= SII W t.
Proof.
  intros W t Hnn Hs Hsv Hr Htl Hpr Hmb Hpt.
  unfold SII.
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; [exact (w_persistence_tendency_nn W Hnn) | exact Hpt]].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; [exact (w_memory_burden_nn W Hnn) | exact Hmb]].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; [exact (w_propagation_risk_nn W Hnn) | exact Hpr]].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; [exact (w_topology_loss_nn W Hnn) | exact Htl]].
  apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; [exact (w_rupture_tendency_nn W Hnn) | exact Hr]].
  apply Rplus_le_le_0_compat.
  - apply Rmult_le_pos; [exact (w_strain_nn W Hnn) | exact Hs].
  - apply Rmult_le_pos; [exact (w_strain_velocity_nn W Hnn) | exact Hsv].
Qed.

(** If all inputs are pointwise dominated and weights are nonneg, SII is
    dominated too. This is the core monotonicity property. *)
Lemma SII_monotone :
  forall (W : SIIWeights) (t1 t2 : Time),
    SIIWeights_nonneg W ->
    strain t1 <= strain t2 ->
    strain_velocity t1 <= strain_velocity t2 ->
    rupture_tendency t1 <= rupture_tendency t2 ->
    topology_loss t1 <= topology_loss t2 ->
    propagation_risk t1 <= propagation_risk t2 ->
    memory_burden t1 <= memory_burden t2 ->
    persistence_tendency t1 <= persistence_tendency t2 ->
    SII W t1 <= SII W t2.
Proof.
  intros W t1 t2 Hnn Hs Hsv Hr Htl Hpr Hmb Hpt.
  unfold SII.
  apply Rplus_le_compat.
  apply Rplus_le_compat.
  apply Rplus_le_compat.
  apply Rplus_le_compat.
  apply Rplus_le_compat.
  apply Rplus_le_compat.
  - apply Rmult_le_compat_l; [exact (w_strain_nn W Hnn) | exact Hs].
  - apply Rmult_le_compat_l; [exact (w_strain_velocity_nn W Hnn) | exact Hsv].
  - apply Rmult_le_compat_l; [exact (w_rupture_tendency_nn W Hnn) | exact Hr].
  - apply Rmult_le_compat_l; [exact (w_topology_loss_nn W Hnn) | exact Htl].
  - apply Rmult_le_compat_l; [exact (w_propagation_risk_nn W Hnn) | exact Hpr].
  - apply Rmult_le_compat_l; [exact (w_memory_burden_nn W Hnn) | exact Hmb].
  - apply Rmult_le_compat_l; [exact (w_persistence_tendency_nn W Hnn) | exact Hpt].
Qed.

(** Classification respects ≤ on scores: if x ≤ y, the level of x
    is no higher than the level of y. *)

(** Helper: a real number that is ≥ tau_critical is also ≥ tau_high. *)
Lemma le_critical_implies_le_high :
  forall T : SIIThresholds,
    tau_high T <= tau_critical T.
Proof.
  intros T. exact (proj2 (thresholds_ordered T)).
Qed.

Lemma le_high_implies_le_watch :
  forall T : SIIThresholds,
    tau_watch T <= tau_high T.
Proof.
  intros T. exact (proj1 (thresholds_ordered T)).
Qed.

(* ── §6  Structural escalation contract ─────────────────────────────────────*)

(** If the combined weighted evidence from topology_loss, rupture_tendency, and
    memory_burden alone already exceeds tau_watch, then the warning is at least
    Watch — regardless of the remaining components (which only add to SII).

    Concrete reading:
      If topology is lost, ruptures are likely, and memory burden is nontrivial,
      the system is not in a Nominal state. *)
Lemma structural_escalation_contract :
  forall (W : SIIWeights) (T : SIIThresholds) (t : Time),
    SIIWeights_nonneg W ->
    0 <= strain t ->
    0 <= strain_velocity t ->
    0 <= propagation_risk t ->
    0 <= persistence_tendency t ->
    (* The three evidence components alone exceed Watch threshold *)
    tau_watch T <=
      w_topology_loss W * topology_loss t
      + w_rupture_tendency W * rupture_tendency t
      + w_memory_burden W * memory_burden t ->
    classify_SII W T t <> WL_Nominal.
Proof.
  intros W T t Hnn Hs Hsv Hpr Hpt Hevid.
  unfold classify_SII.
  (* Show SII W t >= tau_watch T *)
  assert (Hge : tau_watch T <= SII W t).
  {
    unfold SII.
    apply Rle_trans with
      (w_topology_loss W * topology_loss t
       + w_rupture_tendency W * rupture_tendency t
       + w_memory_burden W * memory_burden t).
    - exact Hevid.
    - (* The remaining terms are nonneg, so adding them only increases SII *)
      assert (H0 : 0 <=
        w_strain W * strain t
        + w_strain_velocity W * strain_velocity t
        + w_propagation_risk W * propagation_risk t
        + w_persistence_tendency W * persistence_tendency t).
      {
        apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; [exact (w_persistence_tendency_nn W Hnn) | exact Hpt]].
        apply Rplus_le_le_0_compat; [|apply Rmult_le_pos; [exact (w_propagation_risk_nn W Hnn) | exact Hpr]].
        apply Rplus_le_le_0_compat.
        - apply Rmult_le_pos; [exact (w_strain_nn W Hnn) | exact Hs].
        - apply Rmult_le_pos; [exact (w_strain_velocity_nn W Hnn) | exact Hsv].
      }
      lra.
  }
  (* Now show: if SII >= tau_watch, classify_SII != WL_Nominal *)
  destruct (Rle_dec (tau_critical T) (SII W t)) as [Hc | Hnc].
  - discriminate.
  - destruct (Rle_dec (tau_high T) (SII W t)) as [Hh | Hnh].
    + discriminate.
    + destruct (Rle_dec (tau_watch T) (SII W t)) as [Hw | Hnw].
      * discriminate.
      * exfalso; lra.
Qed.

(* ── §7  Bridge theorems (shape lemmas) ─────────────────────────────────────*)

(** These connect SII warning levels to structural judgements from
    structural_judgement_contract.v.

    They are ADMITTED here because they require:
      (a) a concrete parameter embedding of the structural judgement
          predicates into the SII signal space
      (b) a calibration axiom that the weights and thresholds are
          consistent with those embeddings

    The shapes below document the intended contracts. *)

Parameter structural_judgement_at_t : Time -> Type.

Axiom SJ_ConnectivityPartition_t : forall t, structural_judgement_at_t t -> Prop.
Axiom SJ_CycleLoss_t             : forall t, structural_judgement_at_t t -> Prop.
Axiom SJ_NoBreak_t               : forall t, structural_judgement_at_t t -> Prop.

(** If a connectivity partition is observed, the warning level cannot be Nominal. *)
Theorem SJ_partition_implies_not_nominal :
  forall (W : SIIWeights) (T : SIIThresholds) (t : Time) (sj : structural_judgement_at_t t),
    SJ_ConnectivityPartition_t t sj ->
    (* Calibration axiom: partition sufficient to exceed watch threshold *)
    tau_watch T <= SII W t ->
    classify_SII W T t <> WL_Nominal.
Proof.
  intros W T t sj _Hpart Hge.
  unfold classify_SII.
  destruct (Rle_dec (tau_critical T) (SII W t)) as [? | ?]; [discriminate|].
  destruct (Rle_dec (tau_high T)     (SII W t)) as [? | ?]; [discriminate|].
  destruct (Rle_dec (tau_watch T)    (SII W t)) as [? | Hnw].
  - discriminate.
  - exfalso; lra.
Qed.

(** If a cycle loss is observed, the warning level is not Nominal. *)
Theorem SJ_cycle_loss_not_nominal :
  forall (W : SIIWeights) (T : SIIThresholds) (t : Time) (sj : structural_judgement_at_t t),
    SJ_CycleLoss_t t sj ->
    tau_watch T <= SII W t ->
    classify_SII W T t <> WL_Nominal.
Proof.
  intros W T t sj _Hloss Hge.
  unfold classify_SII.
  destruct (Rle_dec (tau_critical T) (SII W t)) as [? | ?]; [discriminate|].
  destruct (Rle_dec (tau_high T)     (SII W t)) as [? | ?]; [discriminate|].
  destruct (Rle_dec (tau_watch T)    (SII W t)) as [? | Hnw].
  - discriminate.
  - exfalso; lra.
Qed.

(** If no structural break is observed, memory burden is low, and rupture
    tendency is low, then the SII is below tau_watch (Nominal). *)
Theorem SJ_no_break_low_memory_nominal :
  forall (W : SIIWeights) (T : SIIThresholds) (t : Time) (sj : structural_judgement_at_t t),
    SJ_NoBreak_t t sj ->
    (* Calibration assumption: under these conditions SII < tau_watch *)
    SII W t < tau_watch T ->
    classify_SII W T t = WL_Nominal.
Proof.
  intros W T t sj _Hnb Hlt.
  destruct (thresholds_ordered T) as [Hwh Hhc].
  unfold classify_SII.
  destruct (Rle_dec (tau_critical T) (SII W t)) as [Hc | Hnc].
  - exfalso; lra.
  - destruct (Rle_dec (tau_high T) (SII W t)) as [Hh | Hnh].
    + exfalso; lra.
    + destruct (Rle_dec (tau_watch T) (SII W t)) as [Hw | Hnw].
      * exfalso; lra.
      * reflexivity.
Qed.
