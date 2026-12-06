# SPDX-License-Identifier: MPL-2.0
import itertools
import json
from pathlib import Path

import numpy as np
import pytest

from empirical_lawhood.api.archive_service_inputs import admit, digest, encode
from empirical_lawhood.domains.materials.superconductivity.transition_service import crossing, score, verdict
from empirical_lawhood.domains.rubisco.donor_service import outcomes
from empirical_lawhood.methods.finite_observation import discriminate


def test_fixed_bound_matches_brute_force_and_adaptive_tree_with_setup():
    # With a root and two conditional questions a fixed panel needs all three.
    letters = tuple("abcd")
    actions = [(name, temp, tuple({c} for c in labels)) for name, temp, labels in
               (("side", 0, "0011"), ("left", 0, "0100"), ("right", 25, "0001"))]
    for setup in (0, 2):
        costs = []
        for n in range(len(actions)+1):
            for panel in itertools.combinations(actions, n):
                codes = {tuple(next(iter(a[2][i])) for a in panel) for i in range(len(letters))}
                if len(codes) == len(letters):
                    costs.append(n + setup * len({a[1] for a in panel}))
        result = discriminate(letters, actions, setup_work=setup)
        assert result["fixed"]["worst_work"] == min(costs)
        assert result["adaptive"]["worst_work"] == (2 if setup == 0 else 6)


def test_adversary_keeps_pair_open_and_labels_include_boundaries():
    result = discriminate(("a", "b"), [("x", 0, ({"i", "j"}, {"j"}))])
    assert result == {"fixed": None, "adaptive": None, "indistinguishable_pairs": [["a", "b"]]}
    assert outcomes((0, 0), 0) == {"tie"}
    assert outcomes((-1, -2), 0) == {"both negative"}
    assert outcomes((0, 0), 0.1) == {"both negative", "tie", "II", "IAc"}
    assert outcomes(("0.1", "0.3"), "0.1") == {"IAc", "tie"}
    coarse = discriminate(("a", "b"), [], targets=("II", "II"))
    assert coarse["adaptive"] == {"worst_work": 0, "tree": {"verdict": "II"}}
    assert coarse["fixed"]["worst_work"] == 0


def test_crossing_exact_equality_subfloor_ambiguity_and_missing_denominator():
    def endpoint(values):
        return crossing(np.array(list(zip((1, 5, 10), values)), dtype=float))
    assert verdict(endpoint([2, 1, 0.5]), 5) is False
    assert verdict(endpoint([2, 1.5, 0.5]), 5) is True
    assert verdict(endpoint([0.7, 0.6, 0.5]), 0.5) is None
    assert verdict(endpoint([0.7, 0.6, 0.5]), 5) is False
    assert verdict(endpoint([2, 0, 2]), 5) is None
    assert verdict(endpoint([2, 1, 1]), 5) is None
    result = score(dict(a=True, b=True, c=None, d=False), dict(a=None, b=False, c=True, d=True))
    assert [result[k] for k in ("assigned", "verified", "proposed_on_unknown", "false_positive",
                                "false_negative", "abstained_verified")] == [4, 3, 1, 1, 1, 1]
    with pytest.raises(ValueError, match="denominator"):
        score({}, dict(a=None))


def test_admission_requires_the_committed_parent_units_source_and_intended_receiver():
    cfg = json.loads((Path(__file__).resolve().parents[1] / "configs/archive-service/december-2026.json").read_bytes())
    spec = cfg["superconductivity"]
    packet = dict(domain="superconductivity", configuration_sha256=digest(encode(cfg)), source_sha256=spec["sha256"],
                  description=spec["description"], receiver=spec["receiver"], units="kelvin", payload={"a": 2})
    def attempt(obj, receiver, *, gate=10, checksum=None):
        raw = encode(obj)
        return admit(raw, checksum or digest(raw), cfg, "superconductivity", receiver, gate)
    assert attempt(packet, spec["receiver"]) == {"a": 2}
    for changed in (dict(units="celsius"), dict(source_sha256="0" * 64), dict(description="single-scalar")):
        with pytest.raises(ValueError):
            attempt(dict(packet, **changed), spec["receiver"])
    with pytest.raises(ValueError):
        attempt(packet, "ambient-specimen-transition")
    with pytest.raises(ValueError):
        attempt(packet, spec["receiver"], gate=293)
    with pytest.raises(ValueError):
        attempt(packet, spec["receiver"], checksum="1" * 64)
