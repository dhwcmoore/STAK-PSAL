(** SIIThresholds.v

    Threshold ordering, real-valued SII classification, and monotonicity
    of the classification function.

    ===================================================================
    PROOF STATUS
    ===================================================================

      classify_nominal_iff          PROVED
      classify_above_watch          PROVED
      classify_below_watch          PROVED
      classify_critical_iff         PROVED
      classify_sii_real_monotone    PROVED

    ===================================================================
    NOTE ON CLASSIFICATION CONVENTION
    ===================================================================

    Nominal   : SII < tau_watch
    Watch     : tau_watch <= SII < tau_high
    High      : tau_high  <= SII < tau_critical
    Critical  : tau_critical <= SII
*)

From Stdlib Require Import Reals.
From Stdlib Require Import Reals.RIneq.
From Stdlib Require Import Lra.
From SIINumeric Require Import SIIKernelTypes.

Open Scope R_scope.

(* ── Threshold ordering predicate ───────────────────────────────────────── *)

Definition ordered_thresholds (t : Thresholds) : Prop :=
  0 <= t.(tau_watch) /\
  t.(tau_watch) <= t.(tau_high) /\
  t.(tau_high)  <= t.(tau_critical).

(* ── Real-valued classification ──────────────────────────────────────────── *)

Definition classify_sii_real (t : Thresholds) (x : R) : warning_level :=
  if Rlt_dec x t.(tau_watch)     then Nominal
  else if Rlt_dec x t.(tau_high)     then Watch
  else if Rlt_dec x t.(tau_critical) then High
  else Critical.

(* ── Basic classification lemmas ─────────────────────────────────────────── *)

Lemma classify_nominal_iff :
  forall (t : Thresholds) (x : R),
    classify_sii_real t x = Nominal <-> x < t.(tau_watch).
Proof.
  intros t x.
  split.
  - intro H.
    unfold classify_sii_real in H.
    destruct (Rlt_dec x (tau_watch t)) as [Hlt | ?].
    + exact Hlt.
    + destruct (Rlt_dec x (tau_high t)) as [? | ?]; [discriminate |].
      destruct (Rlt_dec x (tau_critical t)) as [? | ?]; discriminate.
  - intro H.
    unfold classify_sii_real.
    destruct (Rlt_dec x (tau_watch t)) as [_ | Hnlt].
    + reflexivity.
    + exfalso. exact (Hnlt H).
Qed.

Lemma classify_above_watch :
  forall (t : Thresholds) (x : R),
    t.(tau_watch) <= x ->
    classify_sii_real t x <> Nominal.
Proof.
  intros t x Hge Heq.
  rewrite classify_nominal_iff in Heq.
  lra.
Qed.

Lemma classify_below_watch :
  forall (t : Thresholds) (x : R),
    x < t.(tau_watch) ->
    classify_sii_real t x = Nominal.
Proof.
  intros t x Hlt.
  rewrite classify_nominal_iff.
  exact Hlt.
Qed.

(** classify_critical_iff requires ordered_thresholds: without knowing
    tau_watch <= tau_critical, the backward direction has no contradiction
    to close the x < tau_watch branch when tau_critical <= x. *)
Lemma classify_critical_iff :
  forall (t : Thresholds) (x : R),
    ordered_thresholds t ->
    (classify_sii_real t x = Critical <-> t.(tau_critical) <= x).
Proof.
  intros t x Hord.
  destruct Hord as [_ [Hwh Hhc]].
  split.
  - (* classify = Critical -> tau_critical <= x.
       The if-chain falls through to Critical only in the last else branch,
       which means ~(x < tau_critical), i.e., tau_critical <= x. *)
    intro H.
    unfold classify_sii_real in H.
    destruct (Rlt_dec x (tau_watch t))    as [? | ?]; [discriminate |].
    destruct (Rlt_dec x (tau_high t))     as [? | ?]; [discriminate |].
    destruct (Rlt_dec x (tau_critical t)) as [? | Hnlt]; [discriminate |].
    apply Rnot_lt_le. exact Hnlt.
  - (* tau_critical <= x -> classify = Critical.
       Each earlier branch (x < watch, x < high, x < critical) contradicts
       tau_critical <= x combined with the threshold ordering. *)
    intro H.
    unfold classify_sii_real.
    destruct (Rlt_dec x (tau_watch t))    as [Hlt   | ?]; [exfalso; lra |].
    destruct (Rlt_dec x (tau_high t))     as [Hlt'  | ?]; [exfalso; lra |].
    destruct (Rlt_dec x (tau_critical t)) as [Hlt'' | ?]; [exfalso; lra |].
    reflexivity.
Qed.

(* ── Monotonicity of classification ──────────────────────────────────────── *)

(** A numeric order on warning_level for the monotonicity statement. *)
Definition wl_le (l1 l2 : warning_level) : Prop :=
  match l1, l2 with
  | Nominal,   _        => True
  | Watch,     Nominal  => False
  | Watch,     _        => True
  | High,      Nominal  => False
  | High,      Watch    => False
  | High,      _        => True
  | Critical,  Critical => True
  | Critical,  _        => False
  end.

(** If x <= y, the warning level of x is no higher than that of y. *)
Theorem classify_sii_real_monotone :
  forall (t : Thresholds) (x y : R),
    ordered_thresholds t ->
    x <= y ->
    wl_le (classify_sii_real t x) (classify_sii_real t y).
Proof.
  intros t x y _Hord Hxy.
  unfold classify_sii_real, wl_le.
  destruct (Rlt_dec x (tau_watch t))    as [Hxw | Hxw];
  destruct (Rlt_dec y (tau_watch t))    as [Hyw | Hyw].
  - exact I.
  - (* x < watch, y >= watch: wl_le Nominal _ = True *)
    destruct (Rlt_dec y (tau_high t));
    destruct (Rlt_dec y (tau_critical t));
    exact I.
  - (* x >= watch, y < watch: impossible since x <= y *)
    exfalso.
    apply Rnot_lt_le in Hxw.
    lra.
  - (* Both >= watch *)
    apply Rnot_lt_le in Hxw.
    apply Rnot_lt_le in Hyw.
    destruct (Rlt_dec x (tau_high t))   as [Hxh | Hxh];
    destruct (Rlt_dec y (tau_high t))   as [Hyh | Hyh].
    + exact I.
    + (* x < high, y >= high: wl_le Watch _ = True *)
      destruct (Rlt_dec y (tau_critical t));
      exact I.
    + (* x >= high, y < high: impossible *)
      exfalso.
      apply Rnot_lt_le in Hxh.
      lra.
    + (* Both >= high *)
      apply Rnot_lt_le in Hxh.
      apply Rnot_lt_le in Hyh.
      destruct (Rlt_dec x (tau_critical t)) as [Hxc | Hxc];
      destruct (Rlt_dec y (tau_critical t)) as [Hyc | Hyc].
      * exact I.
      * exact I.
      * exfalso.
        apply Rnot_lt_le in Hxc.
        lra.
      * exact I.
Qed.
