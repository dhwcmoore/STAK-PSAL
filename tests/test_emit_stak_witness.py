import json
import sys
from pathlib import Path

import pytest

from structura_sentinel.stak_psal.emit_stak_witness import load_latent_observation, main
from structura_sentinel.stak_psal.latent_observation import TGNNEmitter, ProjectionError

# ---------------------------------------------------------------------------
# Fixture JSON strings
# ---------------------------------------------------------------------------

TREE_OBS = {
    "observation_id": "obs_tree",
    "timestamp": 1713072000,
    "projection_version": 1,
    "source_model": "tgnn_stub",
    "notes": None,
    "precomputed_beta0": None,
    "precomputed_beta1": None,
    "metadata": {},
    "nodes": [
        {"node_id": "n1", "embedding": [0.1, 0.2], "confidence": 0.95, "attributes": {}},
        {"node_id": "n2", "embedding": [0.0, 0.4], "confidence": 0.91, "attributes": {}},
        {"node_id": "n3", "embedding": [0.3, 0.6], "confidence": 0.93, "attributes": {}},
        {"node_id": "n4", "embedding": [0.2, 0.1], "confidence": 0.88, "attributes": {}},
    ],
    "edges": [
        {"source": "n1", "target": "n2", "weight": None, "relation": "adjacent", "confidence": 0.89, "attributes": {}},
        {"source": "n2", "target": "n3", "weight": None, "relation": "adjacent", "confidence": 0.90, "attributes": {}},
        {"source": "n3", "target": "n4", "weight": None, "relation": "adjacent", "confidence": 0.92, "attributes": {}},
    ],
}

CYCLE_OBS = {
    "observation_id": "obs_cycle",
    "timestamp": 1713072100,
    "projection_version": 1,
    "source_model": "tgnn_stub",
    "notes": None,
    "precomputed_beta0": None,
    "precomputed_beta1": None,
    "metadata": {},
    "nodes": [
        {"node_id": "a", "embedding": [], "confidence": None, "attributes": {}},
        {"node_id": "b", "embedding": [], "confidence": None, "attributes": {}},
        {"node_id": "c", "embedding": [], "confidence": None, "attributes": {}},
        {"node_id": "d", "embedding": [], "confidence": None, "attributes": {}},
    ],
    "edges": [
        {"source": "a", "target": "b", "weight": None, "relation": None, "confidence": None, "attributes": {}},
        {"source": "b", "target": "c", "weight": None, "relation": None, "confidence": None, "attributes": {}},
        {"source": "c", "target": "d", "weight": None, "relation": None, "confidence": None, "attributes": {}},
        {"source": "d", "target": "a", "weight": None, "relation": None, "confidence": None, "attributes": {}},
    ],
}

DISCONNECTED_OBS = {
    "observation_id": "obs_disconnected",
    "timestamp": 1713072200,
    "projection_version": 1,
    "source_model": "tgnn_stub",
    "notes": None,
    "precomputed_beta0": None,
    "precomputed_beta1": None,
    "metadata": {},
    "nodes": [
        {"node_id": "a", "embedding": [], "confidence": None, "attributes": {}},
        {"node_id": "b", "embedding": [], "confidence": None, "attributes": {}},
        {"node_id": "c", "embedding": [], "confidence": None, "attributes": {}},
        {"node_id": "d", "embedding": [], "confidence": None, "attributes": {}},
    ],
    "edges": [
        {"source": "a", "target": "b", "weight": None, "relation": None, "confidence": None, "attributes": {}},
        {"source": "c", "target": "d", "weight": None, "relation": None, "confidence": None, "attributes": {}},
    ],
}

MISSING_FIELD_OBS = {
    "timestamp": 1713072000,
    "projection_version": 1,
    "nodes": [],
    "edges": [],
}

BAD_EDGE_REF_OBS = {
    "observation_id": "obs_bad",
    "timestamp": 0,
    "projection_version": 1,
    "source_model": "tgnn_stub",
    "notes": None,
    "precomputed_beta0": None,
    "precomputed_beta1": None,
    "metadata": {},
    "nodes": [
        {"node_id": "x", "embedding": [], "confidence": None, "attributes": {}},
    ],
    "edges": [
        {"source": "x", "target": "MISSING", "weight": None, "relation": None, "confidence": None, "attributes": {}},
    ],
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def write_obs(tmp_path: Path, obs: dict) -> Path:
    p = tmp_path / "obs.json"
    p.write_text(json.dumps(obs))
    return p


def run_main(args: list[str]) -> int:
    old_argv = sys.argv
    sys.argv = ["emit_stak_witness"] + args
    try:
        return main()
    finally:
        sys.argv = old_argv


# ---------------------------------------------------------------------------
# load_latent_observation
# ---------------------------------------------------------------------------

class TestLoadLatentObservation:
    def test_tree_loads(self, tmp_path):
        p = write_obs(tmp_path, TREE_OBS)
        obs = load_latent_observation(p)
        assert obs.observation_id == "obs_tree"
        assert len(obs.nodes) == 4
        assert len(obs.edges) == 3

    def test_missing_observation_id_raises(self, tmp_path):
        p = write_obs(tmp_path, MISSING_FIELD_OBS)
        with pytest.raises(ValueError, match="observation_id"):
            load_latent_observation(p)

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises((OSError, FileNotFoundError)):
            load_latent_observation(tmp_path / "nonexistent.json")

    def test_invalid_json_raises(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("not json")
        with pytest.raises(json.JSONDecodeError):
            load_latent_observation(p)

    def test_metadata_loaded(self, tmp_path):
        obs_with_meta = {**TREE_OBS, "metadata": {"case": "tree"}}
        p = write_obs(tmp_path, obs_with_meta)
        obs = load_latent_observation(p)
        assert obs.metadata["case"] == "tree"


# ---------------------------------------------------------------------------
# main() — witness-only mode
# ---------------------------------------------------------------------------

class TestMainWitnessOnly:
    def test_tree_produces_admissible_witness(self, tmp_path):
        inp = write_obs(tmp_path, TREE_OBS)
        out = tmp_path / "witness.json"
        rc = run_main(["--input", str(inp), "--output", str(out)])
        assert rc == 0
        w = json.loads(out.read_text())
        assert w["R_count"] == 4
        assert w["B_count"] == 3
        assert w["beta0"] == 1
        assert w["beta1"] == 0

    def test_tree_euler_holds(self, tmp_path):
        inp = write_obs(tmp_path, TREE_OBS)
        out = tmp_path / "witness.json"
        run_main(["--input", str(inp), "--output", str(out)])
        w = json.loads(out.read_text())
        assert w["beta1"] + w["R_count"] == w["B_count"] + w["beta0"]

    def test_cycle_witness_has_beta1_one(self, tmp_path):
        inp = write_obs(tmp_path, CYCLE_OBS)
        out = tmp_path / "witness.json"
        rc = run_main(["--input", str(inp), "--output", str(out)])
        assert rc == 0
        w = json.loads(out.read_text())
        assert w["beta1"] == 1
        assert w["beta0"] == 1

    def test_disconnected_witness_has_beta0_two(self, tmp_path):
        inp = write_obs(tmp_path, DISCONNECTED_OBS)
        out = tmp_path / "witness.json"
        rc = run_main(["--input", str(inp), "--output", str(out)])
        assert rc == 0
        w = json.loads(out.read_text())
        assert w["beta0"] == 2
        assert w["beta1"] == 0

    def test_provenance_rational_fields_are_strings(self, tmp_path):
        inp = write_obs(tmp_path, TREE_OBS)
        out = tmp_path / "witness.json"
        run_main(["--input", str(inp), "--output", str(out)])
        w = json.loads(out.read_text())
        for field in ("threshold", "padding_delta", "min_confidence", "ledger_width"):
            assert isinstance(w["prov"][field], str)

    def test_missing_input_returns_nonzero(self, tmp_path):
        out = tmp_path / "witness.json"
        rc = run_main(["--input", str(tmp_path / "gone.json"), "--output", str(out)])
        assert rc != 0

    def test_malformed_obs_returns_nonzero(self, tmp_path):
        inp = write_obs(tmp_path, MISSING_FIELD_OBS)
        out = tmp_path / "witness.json"
        rc = run_main(["--input", str(inp), "--output", str(out)])
        assert rc != 0

    def test_bad_edge_reference_returns_nonzero(self, tmp_path):
        inp = write_obs(tmp_path, BAD_EDGE_REF_OBS)
        out = tmp_path / "witness.json"
        rc = run_main(["--input", str(inp), "--output", str(out)])
        assert rc != 0

    def test_output_directory_created(self, tmp_path):
        inp = write_obs(tmp_path, TREE_OBS)
        out = tmp_path / "deep" / "nested" / "witness.json"
        rc = run_main(["--input", str(inp), "--output", str(out)])
        assert rc == 0
        assert out.exists()


# ---------------------------------------------------------------------------
# main() — bundle mode
# ---------------------------------------------------------------------------

class TestMainBundleMode:
    def test_bundle_has_both_keys(self, tmp_path):
        inp = write_obs(tmp_path, TREE_OBS)
        out = tmp_path / "bundle.json"
        rc = run_main(["--input", str(inp), "--output", str(out), "--emit-bundle"])
        assert rc == 0
        b = json.loads(out.read_text())
        assert "latent_observation" in b
        assert "witness_payload" in b

    def test_bundle_observation_id_preserved(self, tmp_path):
        inp = write_obs(tmp_path, TREE_OBS)
        out = tmp_path / "bundle.json"
        run_main(["--input", str(inp), "--output", str(out), "--emit-bundle"])
        b = json.loads(out.read_text())
        assert b["latent_observation"]["observation_id"] == "obs_tree"

    def test_bundle_witness_payload_admissible(self, tmp_path):
        inp = write_obs(tmp_path, TREE_OBS)
        out = tmp_path / "bundle.json"
        run_main(["--input", str(inp), "--output", str(out), "--emit-bundle"])
        b = json.loads(out.read_text())
        w = b["witness_payload"]
        assert w["beta0"] == 1
        assert w["beta1"] == 0


# ---------------------------------------------------------------------------
# examples/stak/tree_observation.json round-trip
# ---------------------------------------------------------------------------

class TestExampleFile:
    REPO_ROOT = Path(__file__).resolve().parents[1]
    EXAMPLE = REPO_ROOT / "examples" / "stak" / "tree_observation.json"

    def test_example_file_exists(self):
        assert self.EXAMPLE.exists()

    def test_example_loads(self):
        obs = load_latent_observation(self.EXAMPLE)
        assert obs.observation_id == "obs_tree_001"
        assert len(obs.nodes) == 4
        assert len(obs.edges) == 3

    def test_example_projects_to_admissible_witness(self):
        obs = load_latent_observation(self.EXAMPLE)
        emitter = TGNNEmitter()
        w = emitter.project_to_witness(obs)
        assert w.beta0 == 1
        assert w.beta1 == 0
        assert w.euler_holds()
