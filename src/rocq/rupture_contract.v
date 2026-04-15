(** rupture_contract.v

    Formalises the qualitative rupture-side guardrail used by the
    Python pipeline.

    Python behaviour mirrored here:

      has_escalation := any classified event has label "Escalation"

      if has_escalation and level = LOW:
          reject result

    So the theorem is not about arbitrary strings. It is about
    accepted outputs of the guardrail.
*)

From Stdlib Require Import List Bool Arith Lia.
Import ListNotations.

Section RuptureContract.

  Inductive rupture_classification : Type :=
    | RC_EarlySignal
    | RC_PrimaryRupture
    | RC_Escalation.

  Record rupture_event : Type := {
    candidate_index : nat;
    peak_rho : nat;
    classification : rupture_classification;
  }.

  Inductive risk_level : Type :=
    | RL_LOW
    | RL_MEDIUM
    | RL_HIGH
    | RL_CRITICAL.

  Definition rupture_classification_eqb
      (a b : rupture_classification) : bool :=
    match a, b with
    | RC_EarlySignal, RC_EarlySignal => true
    | RC_PrimaryRupture, RC_PrimaryRupture => true
    | RC_Escalation, RC_Escalation => true
    | _, _ => false
    end.

  Definition risk_level_eqb (a b : risk_level) : bool :=
    match a, b with
    | RL_LOW, RL_LOW => true
    | RL_MEDIUM, RL_MEDIUM => true
    | RL_HIGH, RL_HIGH => true
    | RL_CRITICAL, RL_CRITICAL => true
    | _, _ => false
    end.

  Definition has_escalation (events : list rupture_event) : bool :=
    existsb
      (fun ev => rupture_classification_eqb (classification ev) RC_Escalation)
      events.

  (** Accepted result of the rupture-side guardrail.
      This mirrors the Python check:

        if has_escalation and level == LOW:
            raise RuntimeError
  *)
  Definition rupture_guardrail_accepts
      (events : list rupture_event)
      (rl : risk_level) : bool :=
    negb (andb (has_escalation events) (risk_level_eqb rl RL_LOW)).

  Lemma risk_level_eqb_refl :
    forall rl, risk_level_eqb rl rl = true.
  Proof.
    intros rl; destruct rl; reflexivity.
  Qed.

  Lemma risk_level_eqb_eq :
    forall a b,
      risk_level_eqb a b = true -> a = b.
  Proof.
    intros a b H.
    destruct a, b; simpl in H; try discriminate; reflexivity.
  Qed.

  Lemma rupture_guardrail_rejects_low_when_escalation :
    forall events,
      has_escalation events = true ->
      rupture_guardrail_accepts events RL_LOW = false.
  Proof.
    intros events Hesc.
    unfold rupture_guardrail_accepts.
    rewrite Hesc.
    simpl.
    reflexivity.
  Qed.

  Theorem escalation_prevents_low_risk :
    forall events rl,
      has_escalation events = true ->
      rupture_guardrail_accepts events rl = true ->
      rl <> RL_LOW.
  Proof.
    intros events rl Hesc Hacc Heq.
    subst rl.
    pose proof (rupture_guardrail_rejects_low_when_escalation events Hesc) as Hrej.
    rewrite Hacc in Hrej.
    discriminate.
  Qed.

  (** Optional stronger normalisation form:
      instead of a boolean accept/reject predicate, compute an accepted
      result as an option.  This can be useful if later you want the
      Rocq layer to mirror the Python exception boundary more explicitly.
  *)
  Definition guarded_risk_level
      (events : list rupture_event)
      (rl : risk_level) : option risk_level :=
    if rupture_guardrail_accepts events rl then Some rl else None.

  Theorem guarded_risk_level_not_low_under_escalation :
    forall events rl,
      has_escalation events = true ->
      guarded_risk_level events rl <> Some RL_LOW.
  Proof.
    intros events rl Hesc.
    unfold guarded_risk_level.
    destruct (rupture_guardrail_accepts events rl) eqn:Hacc.
    - intros Hsome.
      inversion Hsome; subst.
      eapply escalation_prevents_low_risk in Hacc; eauto.
      contradiction.
    - discriminate.
  Qed.

  (** Placeholder for future numeric formalisation.
      This is intentionally separate from the qualitative guardrail.
  *)
  Definition rupture_score_of (_events : list rupture_event) : nat := 0.

End RuptureContract.
