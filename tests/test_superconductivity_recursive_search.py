# SPDX-License-Identifier: MPL-2.0
"""Regression checks for the superconductivity archive search and paid conditions."""

import numpy as np
import pytest


def test_selected_storage_namespace_owns_portfolio_and_run(tmp_path, monkeypatch):
    from pathlib import Path
    import runpy
    from types import SimpleNamespace

    from empirical_lawhood.api import application_context

    profile = SimpleNamespace(external_root_locator=str(tmp_path), artifact_namespace="research-data")
    monkeypatch.setattr(application_context, "application_storage", lambda *args, **kwargs: (None, profile, None))
    monkeypatch.setenv("EL_SC44_OPERATOR_PROFILE", str(tmp_path / "profile.json"))
    monkeypatch.setenv("EL_SC44_RUN", "qualification")
    source = Path(__file__).resolve().parents[1] / "programmes/materials/superconductivity/workflows/recursive-search/sources.py"
    selection = runpy.run_path(str(source))
    artifacts = tmp_path / "research-data"
    assert selection["PORTFOLIO"] == artifacts / "superconductivity-portfolio"
    assert selection["RUN"] == artifacts / "superconductivity-recursive-search/qualification"
    selection["guard"](for_write=False)
    profile = SimpleNamespace(external_root_locator=str(tmp_path), artifact_namespace="different")
    with pytest.raises(ValueError, match="profile changed"):
        selection["guard"](for_write=False)


def test_failed_and_cached_read_cost():
    from empirical_lawhood.domains.materials.superconductivity.search_policies import Budget

    seen = []

    def lookup(uid, name):
        seen.append((uid, name))
        return None

    wallet = Budget(lookup, auxiliary=1, terminal=2, evidence={"p": {}})
    assert wallet.ask("p", "fine") is None
    assert wallet.ask("p", "fine") is None
    assert wallet.ask("unassigned", "phase") is None
    assert wallet.ask("p", "fine", rebuild=True) is None
    with pytest.raises(ValueError, match="budget exceeded"):
        wallet.ask("p", "phonon")
    assert (wallet.auxiliary, wallet.terminal) == (0, 0)
    assert seen == [("p", "fine"), ("p", "fine")]
    assert [(r["aux"], r["terminal"]) for r in wallet.ledger] == [
        (0, 1),
        (0, 0),
        (1, 0),
        (0, 1),
    ]


@pytest.mark.parametrize(
    ("mu_row", "verdict"), [("5.000", False), ("5.001", True), ("-----", None)]
)
def test_equality_and_missing_fine_temperature(tmp_path, mu_row, verdict):
    from empirical_lawhood.domains.materials.superconductivity.search_conditions import fine_temperature
    from empirical_lawhood.domains.materials.superconductivity.search_conditions import ready

    path = tmp_path / "Eliashberg.dat"
    path.write_text(f"0.200 99\n0.100 {mu_row}\n")
    proof = dict(
        phase="sites-mismatch",
        phonon="passes-path",
        fine=fine_temperature(path),
        repair={"status": "matched"},
    )
    assert ready(proof) is verdict
    assert ready(proof, mask=True) is None


@pytest.mark.parametrize(
    ("gamma", "away", "expected"),
    [
        ("-34.999", "1", "passes-path"),
        ("-35.000", "1", "unstable-on-path"),
        ("0", "-0.001", "unstable-on-path"),
    ],
)
def test_sampled_stability_uses_mode_and_location(tmp_path, gamma, away, expected):
    from empirical_lawhood.domains.materials.superconductivity.search_conditions import sampled_stability

    q = tmp_path / "qe.freq"
    q.write_text(f" &plot nbnd= 1, nks= 2 /\n0 0 0 {gamma}\n0.5 0 0 {away}\n")
    assert sampled_stability(q) == expected


def test_parity_with_failed_returns_and_multiple_batches():
    from empirical_lawhood.domains.materials.superconductivity.search_policies import run_group
    from empirical_lawhood.methods.multifidelity_batch import binary_control

    units = {str(i): np.eye(15)[i] for i in range(15)}
    rates = {k: np.array([0.25 + int(k) / 25, 0.8, 0.6, 0.5, 8, 2]) for k in units}

    def read(uid, action):
        i = int(uid)
        return {
            "phase": "matched" if i % 4 else "sites-mismatch",
            "phonon": "passes-path" if i % 5 else "unstable-on-path",
            "fine": None if i % 6 == 0 else str(i),
        }[action]

    native = run_group("recursive", units, rates, read)
    plain = run_group("script", units, rates, read)
    for k in ("ledger", "unreturned", "nominations", "aux", "terminal"):
        assert native[k] == plain[k]
    assert native["aux"] <= 20 and native["terminal"] <= 10
    assert native["nominations"]
    assert binary_control()["computed"] == pytest.approx(0.7125)
