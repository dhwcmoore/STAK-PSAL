From Coq Require Import ZArith QArith.
From Coq Require Import Classical.
From Coq Require Import Lia.

Open Scope Z_scope.

Record Provenance := {
  projection_version : nat;
  threshold          : Q;
  padding_delta      : Q;
  min_confidence     : Q;
  max_time_delta     : nat;
  ledger_width       : Q;
}.

Record WitnessRecord := {
  R_count : Z;
  B_count : Z;
  beta0   : Z;
  beta1   : Z;
  R_count_nonneg     : 0 <= R_count;
  B_count_nonneg     : 0 <= B_count;
  beta0_nonneg       : 0 <= beta0;
  beta1_nonneg       : 0 <= beta1;
  homology_soundness : beta1 + R_count = B_count + beta0;
  prov    : Provenance;
}.

Definition admissible (w : WitnessRecord) : Prop :=
  beta0 w = 1%Z /\ beta1 w = 0%Z.

Inductive StructuralViolation :=
  | ViolatesAcyclicity
  | ViolatesConnectedness.

Definition violation_holds (v : StructuralViolation) (w : WitnessRecord) : Prop :=
  match v with
  | ViolatesAcyclicity    => beta1 w <> 0%Z
  | ViolatesConnectedness => beta0 w <> 1%Z
  end.

Theorem structural_negation_detected :
  forall (w : WitnessRecord),
    ~ admissible w ->
    exists v : StructuralViolation, violation_holds v w.
Proof.
  intros w Hnot.
  destruct (Z.eq_dec (beta0 w) 1%Z) as [Hconn | Hnconn].
  - assert (beta1 w <> 0%Z) as Hacyc.
    {
      intro Hb1.
      apply Hnot.
      unfold admissible.
      split; assumption.
    }
    exists ViolatesAcyclicity.
    unfold violation_holds.
    exact Hacyc.
  - exists ViolatesConnectedness.
    unfold violation_holds.
    exact Hnconn.
Qed.

Lemma admissible_implies_connected :
  forall (w : WitnessRecord),
    admissible w ->
    beta0 w = 1%Z.
Proof.
  intros w Hadm.
  unfold admissible in Hadm.
  tauto.
Qed.

Lemma admissible_implies_acyclic :
  forall (w : WitnessRecord),
    admissible w ->
    beta1 w = 0%Z.
Proof.
  intros w Hadm.
  unfold admissible in Hadm.
  tauto.
Qed.

Lemma violation_acyclicity_sound :
  forall (w : WitnessRecord),
    violation_holds ViolatesAcyclicity w ->
    beta1 w <> 0%Z.
Proof.
  intros w H.
  unfold violation_holds in H.
  exact H.
Qed.

Lemma violation_connectedness_sound :
  forall (w : WitnessRecord),
    violation_holds ViolatesConnectedness w ->
    beta0 w <> 1%Z.
Proof.
  intros w H.
  unfold violation_holds in H.
  exact H.
Qed.

Lemma admissible_excludes_acyclicity_violation :
  forall (w : WitnessRecord),
    admissible w ->
    ~ violation_holds ViolatesAcyclicity w.
Proof.
  intros w Hadm Hviol.
  unfold admissible in Hadm.
  unfold violation_holds in Hviol.
  destruct Hadm as [_ Hb1].
  apply Hviol.
  exact Hb1.
Qed.

Lemma admissible_excludes_connectedness_violation :
  forall (w : WitnessRecord),
    admissible w ->
    ~ violation_holds ViolatesConnectedness w.
Proof.
  intros w Hadm Hviol.
  unfold admissible in Hadm.
  unfold violation_holds in Hviol.
  destruct Hadm as [Hb0 _].
  apply Hviol.
  exact Hb0.
Qed.

Lemma violation_or_connectedness_or_acyclicity :
  forall (w : WitnessRecord),
    ~ admissible w ->
    beta0 w <> 1%Z \/ beta1 w <> 0%Z.
Proof.
  intros w Hnot.
  destruct (Z.eq_dec (beta0 w) 1%Z) as [Hb0 | Hb0].
  - right.
    intro Hb1.
    apply Hnot.
    unfold admissible.
    split; assumption.
  - left.
    exact Hb0.
Qed.
