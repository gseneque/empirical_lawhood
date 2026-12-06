# SPDX-License-Identifier: MPL-2.0
"""Information cutoffs, eligible cohort, signed contrasts and recovery fixtures."""

import json
import subprocess
import tarfile

import numpy as np
import pytest

from empirical_lawhood.domains.rubisco.mutant_comparisons import kinetics, search


def candidates():
    return [search.Candidate(f"DMS|A{i}G", "A", "", str(i), 1) for i in range(1, 66)]


def test_unrevealed_search_values_cannot_change_a_batch():
    x = search.design(candidates(), "substitution")
    released = np.arange(12)
    pending = np.arange(12, 65)
    outcomes = np.sin(np.arange(65))[:, None]

    def choose(table):
        mean, sd = search.describe(x, released, table[released], pending, 1.0, 2, 1)
        return search.select(pending, mean, sd, None)

    expected = choose(outcomes)
    changed = outcomes.copy()
    changed[pending] = 1e6 + np.arange(len(pending))[:, None]
    np.testing.assert_array_equal(choose(changed), expected)
    changed[pending] = outcomes[pending[::-1]]
    np.testing.assert_array_equal(choose(changed), expected)
    changed[0] = np.nan
    with pytest.raises(ValueError):
        choose(changed)
    with pytest.raises(ValueError):
        search.design(candidates() + candidates()[:1], "residue")
    with pytest.raises(ValueError):
        search.describe(x, released, outcomes[released], np.array([0, 12]), 1.0, 2, 1)


def test_joint_identity_and_whole_site_cutoff():
    held = {"edit": "A4G", "site": 4, "features": [0.4, 2.0], "enrichment": None}
    rows = [
        {
            "edit": f"A{i}G",
            "site": i,
            "features": [float(i), float(i % 2)],
            "enrichment": float(i) / 2,
            "values": [3.0 + i * 0.1, 80.0 - i * 0.1],
        }
        for i in (1, 2, 3)
    ]

    def issue(outer_data):
        allowed = [r for r in outer_data if r["site"] != 4]
        result = kinetics.issue_fold(allowed, allowed, [held], [3.0, 80.0])
        return (
            result["upstream"],
            result["downstream"],
            result["direct"],
            [(k, v["value"]) for k, v in result["issues"][0]["routes"].items()],
        )

    a = issue([*rows, {**held, "values": [10, 30]}])
    assert a == issue([*rows, {**held, "values": [0.001, 9000]}])
    reordered = issue([*reversed(rows), {**held, "values": [10, 30]}])
    for (_, left), (_, right) in zip(a[-1], reordered[-1], strict=True):
        np.testing.assert_allclose(left, right)
    with pytest.raises(ValueError, match="future"):
        kinetics.issue_fold(rows, rows, [{**held, "values": [3.0, 80.0]}], [3.0, 80.0])
    with pytest.raises(ValueError, match="held site"):
        kinetics.issue_fold(rows, [*rows, held], [held], [3.0, 80.0])
    for future in ([3.0, None], [3.0, 0.0]):
        with pytest.raises(ValueError, match="both positive"):
            kinetics.losses([3.0, 80.0], future, [3.0, 80.0])
    assert len(kinetics.growth_transfer_requirements(False, True, True)) == 1
    assert len(kinetics.growth_transfer_requirements(True, False, False)) == 2
    assert kinetics.growth_transfer_requirements(True, True, True) == []


def test_feasible_order_and_unresolved_directions():
    y = np.arange(100, dtype=np.float32)
    n2 = np.r_[np.ones(80), np.zeros(20)]
    assert search.truth_sets(y, n2, 0.5) == [{79}, {76, 77, 78, 79}]
    loss = kinetics.losses([3.0, 80.0], [4.0, 70.0], [3.0, 80.0])
    assert loss["direction"] == ["unresolved", "unresolved"]
    assert loss["signed_native_contrast"] == [1.0, -10.0]
    np.testing.assert_allclose(loss["signed_log_error"], -np.log([4 / 3, 70 / 80]))


def test_public_worker_uses_its_declared_manifest():
    from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.extension import (
        OP,
    )

    assert OP.runner_factory().manifest == OP.manifest()

def test_operator_snapshot_uses_only_committed_public_bytes(tmp_path, monkeypatch):
    from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study import workspace
    from empirical_lawhood.api.rubisco_comparisons import operator

    checkout = tmp_path / "source-checkout"
    checkout.mkdir()
    run = tmp_path / "run"
    from types import SimpleNamespace
    location = SimpleNamespace(project=checkout, root=run)
    monkeypatch.setattr(operator, "selected_workspace", lambda: location)
    monkeypatch.setattr(workspace, "selected_workspace", lambda: location)

    def git(*args):
        subprocess.run(["git", *args], cwd=checkout, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Release fixture")
    (checkout / ".gitignore").write_text("docs/plans/\nscripts/local.py\n")
    paths = checkout / "scripts"
    paths.mkdir()
    (paths / "public.py").write_text("value = 1\n")
    (paths / "local.py").write_text("private working source")
    plan = checkout / "docs/plans/draft.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("private working note")
    git("add", ".gitignore", "scripts/public.py")
    git("commit", "-qm", "Public source")

    identity = operator.snapshot()
    assert operator.snapshot() == identity
    folder = run / "source" / identity
    assert set(json.loads((folder / "files.json").read_bytes())) == {".gitignore", "scripts/public.py"}
    with tarfile.open(folder / "source.tar.gz") as archive:
        assert "scripts/local.py" not in archive.getnames()
        assert "docs/plans/draft.md" not in archive.getnames()
        assert archive.extractfile("scripts/public.py").read() == b"value = 1\n"

    git("add", "-f", "docs/plans/draft.md")
    git("commit", "-qm", "Private source")
    with pytest.raises(PermissionError, match="private working path"):
        operator.snapshot()
