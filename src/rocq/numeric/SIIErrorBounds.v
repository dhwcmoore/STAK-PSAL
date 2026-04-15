(** SIIErrorBounds.v — Stage 3A: real-valued perturbation bound for SII.

    This file proves a rigorous worst-case perturbation bound for the SII
    weighted sum: if weights and inputs are approximated within known real-valued
    tolerances eps_w and eps_x, the resulting SII values differ by at most
    sii_error_epsilon.

    That epsilon is then fed directly into the already-proved
    threshold_robustness theorem.

    This is Stage 3A of the float-error-bound program:

      Stage 3A (this file) — real-valued perturbation bound, concrete epsilon
      Stage 3B (pending)   — SIIKernelFloat.v: Flocq IEEE-754 rounding lemmas
      Stage 3C (pending)   — instantiate eps_w, eps_x from Flocq rounding bounds

    The Stage 3B/3C work will replace the abstract eps_w / eps_x parameters
    here with concrete Flocq-derived values and update the certificate fields
    sii_float_rounding_bound and comparison_status accordingly.

    ===================================================================
    PROOF STATUS
    ===================================================================

      bounded_implies_nonneg                       PROVED
      sii_error_epsilon_nonneg                     PROVED
      per_term_error_bound                         PROVED
      sii_real_perturbation_bound                  PROVED
      threshold_robustness_from_sii_error_bound    PROVED  (corollary)

    ===================================================================
    READING THIS FILE
    ===================================================================

    sii_real_perturbation_bound is the main result.  Read it as:

      "If w_approx approximates w_real within eps_w per component, and
       i_approx approximates i_real within eps_x per component, then
       |sii_real w_approx i_approx − sii_real w_real i_real|
         ≤ 7 * ((Wmax + eps_w) * eps_x + eps_w)"

    threshold_robustness_from_sii_error_bound composes this with the
    already-proved threshold_robustness to give a clean statement:

      "If the real-valued SII is far from all thresholds (farther than
       the above epsilon), the approximate and real classifications agree."
*)

From Stdlib Require Import Reals.
From Stdlib Require Import Reals.RIneq.
From Stdlib Require Import Reals.Rbasic_fun.
From Stdlib Require Import Lra.
From SIINumeric Require Import SIIKernelTypes.
From SIINumeric Require Import SIIKernelReal.
From SIINumeric Require Import SIIThresholds.
From SIINumeric Require Import SIIClassification.

Open Scope R_scope.

(* ── Bounded-weight predicate ────────────────────────────────────────────── *)

(** Extends sii_weights_nonnegative with a uniform upper bound Wmax.
    This is needed to bound the approximation error of each weighted term. *)
Definition sii_weights_bounded (w : SIIWeights) (Wmax : R) : Prop :=
  0 <= Wmax /\
  0 <= w.(w_strain)               /\ w.(w_strain)               <= Wmax /\
  0 <= w.(w_strain_velocity)      /\ w.(w_strain_velocity)      <= Wmax /\
  0 <= w.(w_rupture_tendency)     /\ w.(w_rupture_tendency)     <= Wmax /\
  0 <= w.(w_topology_loss)        /\ w.(w_topology_loss)        <= Wmax /\
  0 <= w.(w_propagation_risk)     /\ w.(w_propagation_risk)     <= Wmax /\
  0 <= w.(w_memory_burden)        /\ w.(w_memory_burden)        <= Wmax /\
  0 <= w.(w_persistence_tendency) /\ w.(w_persistence_tendency) <= Wmax.

Lemma bounded_implies_nonneg :
  forall (w : SIIWeights) (Wmax : R),
    sii_weights_bounded w Wmax ->
    sii_weights_nonnegative w.
Proof.
  intros w Wmax H.
  unfold sii_weights_bounded in H.
  unfold sii_weights_nonnegative.
  tauto.
Qed.

(* ── Approximation predicates ────────────────────────────────────────────── *)

(** All input components differ from their real counterparts by at most eps_x. *)
Definition sii_inputs_close (i_real i_approx : SIIInputs) (eps_x : R) : Prop :=
  0 <= eps_x /\
  Rabs (i_approx.(strain)               - i_real.(strain))               <= eps_x /\
  Rabs (i_approx.(strain_velocity)      - i_real.(strain_velocity))      <= eps_x /\
  Rabs (i_approx.(rupture_tendency)     - i_real.(rupture_tendency))     <= eps_x /\
  Rabs (i_approx.(topology_loss)        - i_real.(topology_loss))        <= eps_x /\
  Rabs (i_approx.(propagation_risk)     - i_real.(propagation_risk))     <= eps_x /\
  Rabs (i_approx.(memory_burden)        - i_real.(memory_burden))        <= eps_x /\
  Rabs (i_approx.(persistence_tendency) - i_real.(persistence_tendency)) <= eps_x.

(** All weight components differ from their real counterparts by at most eps_w. *)
Definition sii_weights_close (w_real w_approx : SIIWeights) (eps_w : R) : Prop :=
  0 <= eps_w /\
  Rabs (w_approx.(w_strain)               - w_real.(w_strain))               <= eps_w /\
  Rabs (w_approx.(w_strain_velocity)      - w_real.(w_strain_velocity))      <= eps_w /\
  Rabs (w_approx.(w_rupture_tendency)     - w_real.(w_rupture_tendency))     <= eps_w /\
  Rabs (w_approx.(w_topology_loss)        - w_real.(w_topology_loss))        <= eps_w /\
  Rabs (w_approx.(w_propagation_risk)     - w_real.(w_propagation_risk))     <= eps_w /\
  Rabs (w_approx.(w_memory_burden)        - w_real.(w_memory_burden))        <= eps_w /\
  Rabs (w_approx.(w_persistence_tendency) - w_real.(w_persistence_tendency)) <= eps_w.

(* ── Error epsilon ───────────────────────────────────────────────────────── *)

(** Worst-case SII error from weight bound Wmax and tolerances eps_w, eps_x.

    Derivation: for each of the 7 terms,
      |w_a * x_a − w_r * x_r|
        = |w_a * (x_a − x_r) + (w_a − w_r) * x_r|
        ≤ |w_a| * eps_x  +  eps_w * |x_r|
        ≤ (Wmax + eps_w) * eps_x  +  eps_w * 1
    Summing 7 terms yields the formula below.

    When Stage 3B provides eps_w = 0 (weights are exact) and eps_x is the
    Flocq rounding bound for each input component, this reduces to
      7 * Wmax * eps_x,
    which is the certificate's sii_float_rounding_bound. *)
Definition sii_error_epsilon (Wmax eps_w eps_x : R) : R :=
  7 * ((Wmax + eps_w) * eps_x + eps_w).

Lemma sii_error_epsilon_nonneg :
  forall Wmax eps_w eps_x : R,
    0 <= Wmax -> 0 <= eps_w -> 0 <= eps_x ->
    0 <= sii_error_epsilon Wmax eps_w eps_x.
Proof.
  intros Wmax eps_w eps_x HW Hw Hx.
  unfold sii_error_epsilon.
  apply Rmult_le_pos. { lra. }
  apply Rplus_le_le_0_compat.
  - apply Rmult_le_pos; lra.
  - exact Hw.
Qed.

(* ── Per-term error bound ────────────────────────────────────────────────── *)

(** Single weighted-product approximation error.

    For any one of the seven SII terms, if the weight and input are each
    approximated within known tolerances, the product error is bounded.

    Key steps:
      w_a * x_a − w_r * x_r = w_a * (x_a − x_r) + (w_a − w_r) * x_r
      |...| ≤ |w_a| * eps_x + eps_w * 1
             ≤ (Wmax + eps_w) * eps_x + eps_w
    where |w_a| ≤ Wmax + eps_w follows from triangle inequality on
    w_a = w_r + (w_a − w_r). *)
Lemma per_term_error_bound :
  forall (w_real w_approx x_real x_approx Wmax eps_w eps_x : R),
    0 <= Wmax ->
    0 <= eps_w ->
    0 <= eps_x ->
    0 <= w_real /\ w_real <= Wmax ->
    0 <= x_real /\ x_real <= 1 ->
    Rabs (w_approx - w_real) <= eps_w ->
    Rabs (x_approx - x_real) <= eps_x ->
    Rabs (w_approx * x_approx - w_real * x_real)
      <= (Wmax + eps_w) * eps_x + eps_w.
Proof.
  intros w_real w_approx x_real x_approx Wmax eps_w eps_x
         HWmax Hepsw Hepsx [Hwr0 HwrW] [Hxr0 Hxr1] Hwclose Hxclose.

  (* |w_approx| ≤ Wmax + eps_w via triangle inequality *)
  assert (Hwabs : Rabs w_approx <= Wmax + eps_w).
  {
    replace w_approx with (w_real + (w_approx - w_real)) by ring.
    eapply Rle_trans. { apply Rabs_triang. }
    apply Rplus_le_compat.
    - unfold Rabs; destruct Rcase_abs; lra.
    - exact Hwclose.
  }

  (* |x_real| ≤ 1 *)
  assert (Hxrabs : Rabs x_real <= 1).
  { unfold Rabs; destruct Rcase_abs; lra. }

  (* Algebraic decomposition of the product difference *)
  assert (Hdecomp :
    w_approx * x_approx - w_real * x_real =
    w_approx * (x_approx - x_real) + (w_approx - w_real) * x_real) by ring.
  rewrite Hdecomp.

  eapply Rle_trans. { apply Rabs_triang. }
  apply Rplus_le_compat.
  - (* |w_approx * (x_approx - x_real)| ≤ (Wmax + eps_w) * eps_x *)
    rewrite Rabs_mult.
    apply Rmult_le_compat; [apply Rabs_pos | apply Rabs_pos | exact Hwabs | exact Hxclose].
  - (* |(w_approx - w_real) * x_real| ≤ eps_w * 1 = eps_w *)
    rewrite Rabs_mult.
    eapply Rle_trans.
    { apply Rmult_le_compat;
      [apply Rabs_pos | apply Rabs_pos | exact Hwclose | exact Hxrabs]. }
    lra.
Qed.

(* ── Main perturbation theorem ───────────────────────────────────────────── *)

(** If all weights and inputs are approximated within eps_w and eps_x
    respectively, the resulting SII values differ by at most sii_error_epsilon.

    This is the first real bridge between an approximate SII computation
    (e.g. the OCaml BasicFloatEngine) and the ideal real-valued SII:
    once eps_w and eps_x are instantiated from a Flocq rounding analysis,
    this theorem gives a concrete certificate-worthy bound. *)
Theorem sii_real_perturbation_bound :
  forall (w_real w_approx : SIIWeights)
         (i_real i_approx : SIIInputs)
         (Wmax eps_w eps_x : R),
    sii_weights_bounded w_real Wmax ->
    sii_inputs_bounded i_real ->
    sii_weights_close w_real w_approx eps_w ->
    sii_inputs_close i_real i_approx eps_x ->
    Rabs (sii_real w_approx i_approx - sii_real w_real i_real)
      <= sii_error_epsilon Wmax eps_w eps_x.
Proof.
  intros w_real w_approx i_real i_approx Wmax eps_w eps_x
         Hwbd Hibd Hwcl Hicl.

  (* ── Unpack all hypotheses ─────────────────────────────────────────────── *)

  unfold sii_weights_bounded in Hwbd.
  destruct Hwbd as
    [HWmax [Hws0 [HwsW [Hwsv0 [HwsvW [Hwr0 [HwrW [Hwt0 [HwtW
    [Hwp0 [HwpW [Hwm0 [HwmW [Hwpt0 HwptW]]]]]]]]]]]]]].

  unfold sii_inputs_bounded, bounded01 in Hibd.
  destruct Hibd as
    [[Hs0 Hs1] [[Hsv0 Hsv1] [[Hr0 Hr1] [[Ht0 Ht1]
    [[Hp0 Hp1] [[Hm0 Hm1] [Hpt0 Hpt1]]]]]]].

  unfold sii_weights_close in Hwcl.
  destruct Hwcl as
    [Hepsw [Hcws [Hcwsv [Hcwr [Hcwt [Hcwp [Hcwm Hcwpt]]]]]]].

  unfold sii_inputs_close in Hicl.
  destruct Hicl as
    [Hepsx [Hcxs [Hcxsv [Hcxr [Hcxt [Hcxp [Hcxm Hcxpt]]]]]]].

  (* ── Per-term bounds ───────────────────────────────────────────────────── *)

  assert (HT1 : Rabs (w_approx.(w_strain) * i_approx.(strain)
                    - w_real.(w_strain) * i_real.(strain))
                <= (Wmax + eps_w) * eps_x + eps_w).
  { apply per_term_error_bound; auto. }

  assert (HT2 : Rabs (w_approx.(w_strain_velocity) * i_approx.(strain_velocity)
                    - w_real.(w_strain_velocity) * i_real.(strain_velocity))
                <= (Wmax + eps_w) * eps_x + eps_w).
  { apply per_term_error_bound; auto. }

  assert (HT3 : Rabs (w_approx.(w_rupture_tendency) * i_approx.(rupture_tendency)
                    - w_real.(w_rupture_tendency) * i_real.(rupture_tendency))
                <= (Wmax + eps_w) * eps_x + eps_w).
  { apply per_term_error_bound; auto. }

  assert (HT4 : Rabs (w_approx.(w_topology_loss) * i_approx.(topology_loss)
                    - w_real.(w_topology_loss) * i_real.(topology_loss))
                <= (Wmax + eps_w) * eps_x + eps_w).
  { apply per_term_error_bound; auto. }

  assert (HT5 : Rabs (w_approx.(w_propagation_risk) * i_approx.(propagation_risk)
                    - w_real.(w_propagation_risk) * i_real.(propagation_risk))
                <= (Wmax + eps_w) * eps_x + eps_w).
  { apply per_term_error_bound; auto. }

  assert (HT6 : Rabs (w_approx.(w_memory_burden) * i_approx.(memory_burden)
                    - w_real.(w_memory_burden) * i_real.(memory_burden))
                <= (Wmax + eps_w) * eps_x + eps_w).
  { apply per_term_error_bound; auto. }

  assert (HT7 : Rabs (w_approx.(w_persistence_tendency) * i_approx.(persistence_tendency)
                    - w_real.(w_persistence_tendency) * i_real.(persistence_tendency))
                <= (Wmax + eps_w) * eps_x + eps_w).
  { apply per_term_error_bound; auto. }

  (* ── Rewrite SII difference as sum of per-term differences ────────────── *)

  assert (Hdiff :
    sii_real w_approx i_approx - sii_real w_real i_real =
      (w_approx.(w_strain)               * i_approx.(strain)               - w_real.(w_strain)               * i_real.(strain))
    + (w_approx.(w_strain_velocity)      * i_approx.(strain_velocity)      - w_real.(w_strain_velocity)      * i_real.(strain_velocity))
    + (w_approx.(w_rupture_tendency)     * i_approx.(rupture_tendency)     - w_real.(w_rupture_tendency)     * i_real.(rupture_tendency))
    + (w_approx.(w_topology_loss)        * i_approx.(topology_loss)        - w_real.(w_topology_loss)        * i_real.(topology_loss))
    + (w_approx.(w_propagation_risk)     * i_approx.(propagation_risk)     - w_real.(w_propagation_risk)     * i_real.(propagation_risk))
    + (w_approx.(w_memory_burden)        * i_approx.(memory_burden)        - w_real.(w_memory_burden)        * i_real.(memory_burden))
    + (w_approx.(w_persistence_tendency) * i_approx.(persistence_tendency) - w_real.(w_persistence_tendency) * i_real.(persistence_tendency))).
  { unfold sii_real; ring. }

  rewrite Hdiff.

  (* ── Two-step close: triangle inequality then lra from per-term bounds ─── *)
  (*
     We avoid `set` here: `set` creates opaque let-bindings that sever the
     connection between HT1..HT7 (which use the full expressions) and any
     Hchain assert that would use the folded names — lra cannot unify them.
     Instead we apply Rle_trans with the explicit sum-of-absolute-values as
     the intermediate, so lra closes the second goal directly from HT1..HT7.
  *)

  apply Rle_trans with
    (  Rabs (w_approx.(w_strain)               * i_approx.(strain)               - w_real.(w_strain)               * i_real.(strain))
     + Rabs (w_approx.(w_strain_velocity)      * i_approx.(strain_velocity)      - w_real.(w_strain_velocity)      * i_real.(strain_velocity))
     + Rabs (w_approx.(w_rupture_tendency)     * i_approx.(rupture_tendency)     - w_real.(w_rupture_tendency)     * i_real.(rupture_tendency))
     + Rabs (w_approx.(w_topology_loss)        * i_approx.(topology_loss)        - w_real.(w_topology_loss)        * i_real.(topology_loss))
     + Rabs (w_approx.(w_propagation_risk)     * i_approx.(propagation_risk)     - w_real.(w_propagation_risk)     * i_real.(propagation_risk))
     + Rabs (w_approx.(w_memory_burden)        * i_approx.(memory_burden)        - w_real.(w_memory_burden)        * i_real.(memory_burden))
     + Rabs (w_approx.(w_persistence_tendency) * i_approx.(persistence_tendency) - w_real.(w_persistence_tendency) * i_real.(persistence_tendency))).

  - (* |T1+…+T7| ≤ |T1|+…+|T7| via six applications of Rabs_triang *)
    apply Rle_trans with
      (  Rabs (  w_approx.(w_strain)           * i_approx.(strain)               - w_real.(w_strain)               * i_real.(strain)
               + (w_approx.(w_strain_velocity) * i_approx.(strain_velocity)      - w_real.(w_strain_velocity)      * i_real.(strain_velocity))
               + (w_approx.(w_rupture_tendency)* i_approx.(rupture_tendency)     - w_real.(w_rupture_tendency)     * i_real.(rupture_tendency))
               + (w_approx.(w_topology_loss)   * i_approx.(topology_loss)        - w_real.(w_topology_loss)        * i_real.(topology_loss))
               + (w_approx.(w_propagation_risk)* i_approx.(propagation_risk)     - w_real.(w_propagation_risk)     * i_real.(propagation_risk))
               + (w_approx.(w_memory_burden)   * i_approx.(memory_burden)        - w_real.(w_memory_burden)        * i_real.(memory_burden)))
       + Rabs (w_approx.(w_persistence_tendency) * i_approx.(persistence_tendency) - w_real.(w_persistence_tendency) * i_real.(persistence_tendency))).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with
      (  Rabs (  w_approx.(w_strain)           * i_approx.(strain)               - w_real.(w_strain)               * i_real.(strain)
               + (w_approx.(w_strain_velocity) * i_approx.(strain_velocity)      - w_real.(w_strain_velocity)      * i_real.(strain_velocity))
               + (w_approx.(w_rupture_tendency)* i_approx.(rupture_tendency)     - w_real.(w_rupture_tendency)     * i_real.(rupture_tendency))
               + (w_approx.(w_topology_loss)   * i_approx.(topology_loss)        - w_real.(w_topology_loss)        * i_real.(topology_loss))
               + (w_approx.(w_propagation_risk)* i_approx.(propagation_risk)     - w_real.(w_propagation_risk)     * i_real.(propagation_risk)))
       + Rabs (w_approx.(w_memory_burden)      * i_approx.(memory_burden)        - w_real.(w_memory_burden)        * i_real.(memory_burden))).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with
      (  Rabs (  w_approx.(w_strain)           * i_approx.(strain)               - w_real.(w_strain)               * i_real.(strain)
               + (w_approx.(w_strain_velocity) * i_approx.(strain_velocity)      - w_real.(w_strain_velocity)      * i_real.(strain_velocity))
               + (w_approx.(w_rupture_tendency)* i_approx.(rupture_tendency)     - w_real.(w_rupture_tendency)     * i_real.(rupture_tendency))
               + (w_approx.(w_topology_loss)   * i_approx.(topology_loss)        - w_real.(w_topology_loss)        * i_real.(topology_loss)))
       + Rabs (w_approx.(w_propagation_risk)   * i_approx.(propagation_risk)     - w_real.(w_propagation_risk)     * i_real.(propagation_risk))).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with
      (  Rabs (  w_approx.(w_strain)           * i_approx.(strain)               - w_real.(w_strain)               * i_real.(strain)
               + (w_approx.(w_strain_velocity) * i_approx.(strain_velocity)      - w_real.(w_strain_velocity)      * i_real.(strain_velocity))
               + (w_approx.(w_rupture_tendency)* i_approx.(rupture_tendency)     - w_real.(w_rupture_tendency)     * i_real.(rupture_tendency)))
       + Rabs (w_approx.(w_topology_loss)      * i_approx.(topology_loss)        - w_real.(w_topology_loss)        * i_real.(topology_loss))).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rle_trans with
      (  Rabs (  w_approx.(w_strain)           * i_approx.(strain)               - w_real.(w_strain)               * i_real.(strain)
               + (w_approx.(w_strain_velocity) * i_approx.(strain_velocity)      - w_real.(w_strain_velocity)      * i_real.(strain_velocity)))
       + Rabs (w_approx.(w_rupture_tendency)   * i_approx.(rupture_tendency)     - w_real.(w_rupture_tendency)     * i_real.(rupture_tendency))).
    { apply Rabs_triang. }
    apply Rplus_le_compat_r.
    apply Rabs_triang.

  - (* |T1|+…+|T7| ≤ 7 * ((Wmax + eps_w) * eps_x + eps_w)
       HT1..HT7 each give |Ti| ≤ (Wmax+eps_w)*eps_x + eps_w; lra sums them. *)
    unfold sii_error_epsilon.
    lra.
Qed.

(* ── Threshold robustness corollary ──────────────────────────────────────── *)

(** Compose sii_real_perturbation_bound with threshold_robustness.

    This is the statement that closes the verification gap for Stage 3A:
    if the real-valued SII is strictly more than sii_error_epsilon away from
    every threshold, the approximate and real warning labels agree. *)
Corollary threshold_robustness_from_sii_error_bound :
  forall (t : Thresholds)
         (w_real w_approx : SIIWeights)
         (i_real i_approx : SIIInputs)
         (Wmax eps_w eps_x : R),
    ordered_thresholds t ->
    sii_weights_bounded w_real Wmax ->
    sii_inputs_bounded i_real ->
    sii_weights_close w_real w_approx eps_w ->
    sii_inputs_close i_real i_approx eps_x ->
    far_from_thresholds t (sii_real w_real i_real)
      (sii_error_epsilon Wmax eps_w eps_x) ->
    classify_sii_real t (sii_real w_approx i_approx) =
    classify_sii_real t (sii_real w_real i_real).
Proof.
  intros t w_real w_approx i_real i_approx Wmax eps_w eps_x
         Hord Hwbd Hibd Hwcl Hicl Hfar.
  (* Extract nonnegativity witnesses from the close predicates *)
  assert (HWnn   : 0 <= Wmax).   { unfold sii_weights_bounded in Hwbd; tauto. }
  assert (Hepsw  : 0 <= eps_w).  { unfold sii_weights_close   in Hwcl; tauto. }
  assert (Hepsx  : 0 <= eps_x).  { unfold sii_inputs_close    in Hicl; tauto. }
  apply threshold_robustness with (eps := sii_error_epsilon Wmax eps_w eps_x).
  - exact Hord.
  - apply sii_error_epsilon_nonneg; assumption.
  - apply sii_real_perturbation_bound; assumption.
  - exact Hfar.
Qed.
