import pytest
from structura_sentinel.stak_psal.latent_observation import (
    LatentEdge,
    LatentNode,
    LatentObservation,
    Provenance,
    ProjectionError,
    TGNNEmitter,
    WitnessPayload,
    _connected_components,
    _beta1_from_graph,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_emitter(**kwargs) -> TGNNEmitter:
    return TGNNEmitter(**kwargs)


def tree_nodes():
    return [
        LatentNode(node_id="n1", embedding=(0.1, 0.2), confidence=0.95),
        LatentNode(node_id="n2", embedding=(0.0, 0.4), confidence=0.91),
        LatentNode(node_id="n3", embedding=(0.3, 0.6), confidence=0.93),
        LatentNode(node_id="n4", embedding=(0.2, 0.1), confidence=0.88),
    ]


def tree_edges():
    return [
        LatentEdge(source="n1", target="n2"),
        LatentEdge(source="n2", target="n3"),
        LatentEdge(source="n3", target="n4"),
    ]


def cycle_edges():
    return [
        LatentEdge(source="n1", target="n2"),
        LatentEdge(source="n2", target="n3"),
        LatentEdge(source="n3", target="n4"),
        LatentEdge(source="n4", target="n1"),
    ]


def disconnected_nodes():
    return [
        LatentNode(node_id="a"),
        LatentNode(node_id="b"),
        LatentNode(node_id="c"),
        LatentNode(node_id="d"),
    ]


def disconnected_edges():
    # a-b connected, c-d connected, no bridge between the two pairs
    return [
        LatentEdge(source="a", target="b"),
        LatentEdge(source="c", target="d"),
    ]


# ---------------------------------------------------------------------------
# _connected_components
# ---------------------------------------------------------------------------

class TestConnectedComponents:
    def test_empty_graph(self):
        assert _connected_components([], []) == 0

    def test_single_node(self):
        assert _connected_components(["x"], []) == 1

    def test_tree_is_connected(self):
        nids = ["n1", "n2", "n3", "n4"]
        edges = tree_edges()
        assert _connected_components(nids, edges) == 1

    def test_cycle_is_connected(self):
        nids = ["n1", "n2", "n3", "n4"]
        edges = cycle_edges()
        assert _connected_components(nids, edges) == 1

    def test_disconnected_two_components(self):
        nids = ["a", "b", "c", "d"]
        edges = disconnected_edges()
        assert _connected_components(nids, edges) == 2

    def test_isolated_nodes(self):
        assert _connected_components(["x", "y", "z"], []) == 3

    def test_unknown_node_in_edge_raises(self):
        with pytest.raises(ProjectionError, match="unknown node"):
            _connected_components(
                ["a", "b"],
                [LatentEdge(source="a", target="z")],
            )


# ---------------------------------------------------------------------------
# _beta1_from_graph
# ---------------------------------------------------------------------------

class TestBeta1FromGraph:
    def test_tree(self):
        # tree: |E| = |V| - 1, beta0 = 1 -> beta1 = 0
        assert _beta1_from_graph(4, 3, 1) == 0

    def test_single_cycle(self):
        # cycle: |E| = |V|, beta0 = 1 -> beta1 = 1
        assert _beta1_from_graph(4, 4, 1) == 1

    def test_disconnected_tree(self):
        # two isolated edges: |V|=4, |E|=2, beta0=2 -> beta1 = 2 - 4 + 2 = 0
        assert _beta1_from_graph(4, 2, 2) == 0


# ---------------------------------------------------------------------------
# WitnessPayload
# ---------------------------------------------------------------------------

class TestWitnessPayload:
    def make(self, R, B, b0, b1) -> WitnessPayload:
        prov = Provenance(1, "3/5", "1/20", "7/10", 12, "5/2")
        return WitnessPayload(R_count=R, B_count=B, beta0=b0, beta1=b1, prov=prov)

    def test_euler_holds_tree(self):
        assert self.make(4, 3, 1, 0).euler_holds()

    def test_euler_holds_cycle(self):
        assert self.make(4, 4, 1, 1).euler_holds()

    def test_euler_fails(self):
        assert not self.make(4, 2, 1, 0).euler_holds()

    def test_json_keys(self):
        d = self.make(4, 3, 1, 0).to_json_dict()
        assert set(d.keys()) == {"R_count", "B_count", "beta0", "beta1", "prov"}

    def test_prov_rational_fields_are_strings(self):
        d = self.make(4, 3, 1, 0).to_json_dict()
        prov = d["prov"]
        for field in ("threshold", "padding_delta", "min_confidence", "ledger_width"):
            assert isinstance(prov[field], str), f"{field} should be a string"


# ---------------------------------------------------------------------------
# TGNNEmitter.project_to_witness
# ---------------------------------------------------------------------------

class TestTGNNEmitter:
    def setup_method(self):
        self.emitter = make_emitter()

    def _obs(self, nodes, edges, **kwargs):
        return self.emitter.emit_observation(
            observation_id="test",
            timestamp=0,
            nodes=nodes,
            edges=edges,
            **kwargs,
        )

    def test_tree_is_admissible(self):
        obs = self._obs(tree_nodes(), tree_edges())
        w = self.emitter.project_to_witness(obs)
        assert w.R_count == 4
        assert w.B_count == 3
        assert w.beta0 == 1
        assert w.beta1 == 0
        assert w.euler_holds()

    def test_cycle_yields_acyclicity_violation(self):
        obs = self._obs(tree_nodes(), cycle_edges())
        w = self.emitter.project_to_witness(obs)
        assert w.beta1 == 1
        assert w.euler_holds()

    def test_disconnected_yields_connectedness_violation(self):
        obs = self._obs(disconnected_nodes(), disconnected_edges())
        w = self.emitter.project_to_witness(obs)
        assert w.beta0 == 2
        assert w.beta1 == 0
        assert w.euler_holds()

    def test_precomputed_betti_used_directly(self):
        obs = self._obs(
            tree_nodes(), tree_edges(),
            precomputed_beta0=2,
            precomputed_beta1=1,
        )
        w = self.emitter.project_to_witness(obs)
        assert w.beta0 == 2
        assert w.beta1 == 1

    def test_euler_always_holds_on_computed_witness(self):
        for nodes, edges in [
            (tree_nodes(), tree_edges()),
            (tree_nodes(), cycle_edges()),
            (disconnected_nodes(), disconnected_edges()),
        ]:
            obs = self._obs(nodes, edges)
            w = self.emitter.project_to_witness(obs)
            assert w.euler_holds(), f"Euler failed for {obs.observation_id}"

    def test_witness_json_matches_ocaml_fixture(self):
        import json
        obs = self._obs(tree_nodes(), tree_edges())
        parsed = json.loads(self.emitter.emit_witness_json(obs))
        assert parsed["R_count"] == 4
        assert parsed["B_count"] == 3
        assert parsed["beta0"] == 1
        assert parsed["beta1"] == 0

    def test_nonneg_enforcement_rejects_negative_precomputed(self):
        obs = self._obs(
            tree_nodes(), tree_edges(),
            precomputed_beta0=-1,
            precomputed_beta1=0,
        )
        with pytest.raises(ProjectionError, match="Non-negativity"):
            self.emitter.project_to_witness(obs)

    def test_emit_bundle_has_both_layers(self):
        obs = self._obs(tree_nodes(), tree_edges())
        bundle = self.emitter.emit_bundle(obs)
        assert "latent_observation" in bundle
        assert "witness_payload" in bundle
        assert bundle["latent_observation"]["observation_id"] == "test"
        assert bundle["witness_payload"]["beta0"] == 1

    def test_nonneg_off_still_rejects_euler_violation(self):
        emitter = make_emitter(require_nonnegative_counts=False)
        obs = emitter.emit_observation(
            observation_id="neg",
            timestamp=0,
            nodes=tree_nodes(),
            edges=tree_edges(),
            precomputed_beta0=1,
            precomputed_beta1=-1,
        )
        # Euler would fail (-1 + 4 != 3 + 1), so ProjectionError is still raised
        with pytest.raises(ProjectionError, match="Homology soundness"):
            emitter.project_to_witness(obs)
