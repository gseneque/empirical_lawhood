# SPDX-License-Identifier: MPL-2.0
"""Independent rotor oracles, prefix access and root coupling tests."""

import json
from pathlib import Path

import numpy as np
import pytest

from empirical_lawhood.domains.mechanics.driven_rotor import (
    assessment,
    physics,
    reference,
)
from empirical_lawhood.domains.mechanics.driven_rotor.history import (
    lifecycle,
    receivers,
)
from empirical_lawhood.methods.doob_response.estimation import (
    CausalDesign,
    estimate_preparation_projection,
)
from empirical_lawhood.methods.doob_response.panel import panel_admissibility

DEFINITIONS = (
    Path(__file__).resolve().parents[1]
    / "programmes/foundations/measurement-and-response/workflows/driven-rotor"
)


def options(name):
    return json.loads((DEFINITIONS / name).read_bytes())["parameters"]


@pytest.mark.numerical(
    oracle="integrated independent OU mean and three exact preparation projections"
)
def test_response_precision_and_all_preparation_views():
    for t, target, absent in (
        (0.1, 0.0003094595329, 0.06397204679),
        (0.3, 0.007230623316, 0.1771420507),
        (1.0, 0.1680912407, 0.4569193652),
        (3.0, 1.598334761, 0.7797564856),
        (10.0, 8.500090799, 0.944449769),
    ):
        r = reference.exact(t)
        np.testing.assert_allclose(r["R"], target, rtol=1e-8)
        expected = (
            2
            * r["sigma"]
            / (
                2 * r["sigma"]
                + physics.a(t) ** 2 * np.array([0.0, 1 - 2 / np.pi, 0.5, 1.0])
            )
        )
        np.testing.assert_allclose(r["eta"], expected, rtol=1e-13)
        np.testing.assert_allclose(expected[-1], absent, rtol=1e-8)
        errors = [
            abs(
                (reference.forward_mean(t, 1 + h) - reference.forward_mean(t, 1 - h))
                / (2 * h)
                - r["R"]
            )
            for h in (0.04, 0.02, 0.01)
        ]
        assert errors[2] < errors[1] < errors[0]
        assert reference.physical_response(t, 0.0) == 0.0
    assert reference.exact(0.0)["eta"] == [None] * 4
    assert abs(physics.sigma(0.00001) / (0.00001**3 / 3) - 1) < 1e-5
    t = 1e5
    assert (
        abs(
            physics.sigma(t)
            - 2 * physics.sigma(t) ** 2 / (2 * physics.sigma(t) + 1)
            - 0.5
        )
        < 1e-5
    )
    # The quadratic variation of v is deterministic for each fixed gamma.
    bad = panel_admissibility([[0.0]], [[2.0]], units=[1.0], exact_null=True, covariance_error=0, response_error=0)
    assert bad.status == "UNBOUNDED" and bad.restricted_cost is None


def test_frozen_views_and_root_streams():
    p = options("smoke.json")
    meta, values = physics.acquire(p, 10, 12, None)
    for key in values:
        pieces = [
            physics.acquire(p, first, n, None)[1][key]
            for first, n in ((10, 5), (15, 7))
        ]
        np.testing.assert_array_equal(values[key], np.concatenate(pieces))
    model = assessment.evaluate(p, [(meta, values)], None)
    held = physics.acquire(p, 22, 12, model)
    result = assessment.evaluate(p, [held], model)
    assert result["assigned"] == 12
    assert (
        result["panels"]["equilibrium"][-1]["views"]["full"]["known_response"]["eta"]
        is None
    )
    with pytest.raises(ValueError, match="overlapping"):
        assessment.evaluate(p, [(meta, values)], model)
    with pytest.raises(ValueError, match="declared initial"):
        assessment.initial_view("sign", {"v0": values["v0"]}, values["root"])
    with pytest.raises(ValueError, match="restricted"):
        CausalDesign((1, 2), ("target",), [[1.0], [2.0]], (0.0,), 0.0, ("adjudicator",))
    with pytest.raises(ValueError, match="original development"):
        x = assessment.initial_view("absent", {}, np.array([1, 2]))
        estimate_preparation_projection(x, [[1.0], [2.0]], (3, 4), ())


@pytest.mark.numerical(
    oracle="independent dense exp(-|t-s|) velocity covariance and cross-integrals"
)
def test_causal_gaussian_updates_and_missing_observations():
    times = np.arange(9) / 8
    y = np.array([np.sin(times), np.cos(times)])
    for end in range(1, len(times) + 1):
        t = times[:end]
        for variance in (0.0, 1.0, 16.0):
            z, p = receivers.recursive(y[:, :end], t, t[-1], variance)
            np.testing.assert_allclose(
                z, receivers.dense(y[:, :end], t, t[-1], variance), atol=2e-12
            )
            assert np.min(np.linalg.eigvalsh(p)) > -1e-12
    mask = times != 0.5
    z, _ = receivers.recursive(y, times, 1.0, 1.0, present=mask)
    np.testing.assert_allclose(
        z, receivers.dense(y[:, mask], times[mask], 1.0, 1.0), atol=2e-12
    )
    with pytest.raises(ValueError, match="future"):
        receivers.recursive(y, times, 0.75, 1.0)
    with pytest.raises(ValueError, match="support"):
        receivers.observation_update(
            np.zeros((2, 3)), np.zeros((3, 3)), np.ones(2), 0.0
        )


def test_issued_path_graph_withholds_suffix():
    p = options("history-smoke.json")
    development = lifecycle.acquire("develop", p, 1, 8, {}, None)
    freeze = lifecycle.evaluate(p, [development], None)
    prefix = lifecycle.acquire("prefix", p, 9, 8, {}, freeze)[1]
    observe = lifecycle.acquire("observe", p, 9, 8, {"prefix": prefix}, None)[1]
    issued = lifecycle.acquire("predict", p, 9, 8, {"observe": observe}, freeze)[1]
    with pytest.raises(ValueError, match="unexpected"):
        lifecycle.acquire(
            "predict", p, 9, 8, {"prefix": prefix, "observe": observe}, freeze
        )
    assess = lifecycle.acquire(
        "evaluate", p, 9, 8, {"prefix": prefix, "predict": issued}, None
    )
    assert "suffix" not in prefix and "suffix" not in observe and "suffix" not in issued
    assert (
        lifecycle.evaluate(p, [assess], freeze)["maximum_dense_filter_discrepancy"]
        < 1e-11
    )


@pytest.mark.numerical(
    oracle="stationary OU covariance and independent innovations on disjoint test streams"
)
def test_martingale_increments_bracket_and_controls():
    # Engineering ensemble with two intervals, independent from both authored A1 cohorts.
    n = 768
    z = physics.draws(700001, n, 1, 1829)[:, 0]
    state = np.column_stack((z, np.zeros(n), z))
    past = None
    sum_sq = np.zeros(n)
    for j, (left, right) in enumerate(((0.0, 0.5), (0.5, 1.0))):
        new = physics.propagate(
            state, left, right, 1.0, 1.0, physics.draws(700001, n, 2, 1830 + j)
        )

        def mart(s, t):
            return s[:, 1] - physics.a(t) * s[:, 0] + t - physics.a(t)

        increment = mart(new, right) - mart(state, left)
        var = 2 * (physics.sigma(right) - physics.sigma(left))
        for group in (state[:, 0] < 0, state[:, 0] >= 0):
            assert abs(increment[group].mean()) < 4 * np.sqrt(var / group.sum())
        if past is not None:
            assert abs(np.mean(past * increment)) < 4 * np.std(
                past * increment
            ) / np.sqrt(n)
        sum_sq += increment**2
        past, state = increment, new
    target = physics.outcome(state, 1.0)
    preparation = physics.a(1.0) * z - physics.a(1.0) ** 2 / 2
    np.testing.assert_allclose(target - mart(state, 1.0), preparation, atol=1e-13)
    cross = (preparation - preparation.mean()) * mart(state, 1.0)
    assert abs(cross.mean()) < 4 * cross.std() / np.sqrt(n)
    assert abs(sum_sq.mean() - 2 * physics.sigma(1.0)) < 4 * sum_sq.std() / np.sqrt(n)
    assert abs(
        target.var() - physics.a(1.0) ** 2 - 2 * physics.sigma(1.0)
    ) < 4 * np.std((target - target.mean()) ** 2) / np.sqrt(n)


@pytest.mark.numerical(
    oracle="four exact Gaussian conditional velocity means on independent engineering roots"
)
def test_assessor_returns_each_view_fit_and_paired_fraction():
    p = options("smoke.json")
    frozen = assessment.evaluate(p, [physics.acquire(p, 730001, 128, None)], None)
    result = assessment.evaluate(p, [physics.acquire(p, 730201, 512, frozen)], frozen)
    for cell in result["panels"]["rotor"][1:]:
        for j, view in enumerate(reference.VIEWS):
            r = cell["views"][view]
            measured = r["unresolved_initial_velocity_variance"]
            assert (
                measured["lower"] - 1e-12
                <= reference.UNRESOLVED_PREPARATION[j]
                <= measured["upper"] + 1e-12
            )
            assert r["conditional_fit_squared_error"]["mean"] >= 0
        assert len(cell["paired_fraction_differences"]) == 6
    for cell in result["panels"]["martingale"][1:]:
        assert all(np.isclose(r["reference_eta"], 1.0) for r in cell["views"].values())
    assert all(
        v["known_response"]["eta"] is None
        for v in result["panels"]["equilibrium"][-1]["views"].values()
    )


def test_original_reader_rejects_changed_scope_census_configuration_and_parent():
    from dataclasses import replace
    from types import SimpleNamespace
    from empirical_lawhood.api.path_ensembles import read_result
    from empirical_lawhood.domains.mechanics.driven_rotor.extension import Specification
    from empirical_lawhood.methods.path_likelihood.records import (
        PathDesign,
        PathProduct,
        numerical_json,
        operations,
    )
    from empirical_lawhood.science.records.status import OperationalStatus

    spec = Specification(
        PathDesign("driven-rotor", 100, 2, 2, 2, numerical_json(options("smoke.json")))
    )
    configs = operations(spec)
    freeze = next(c for c in configs if c.phase == "freeze")
    plan = SimpleNamespace(
        source_plan=SimpleNamespace(object_id="original"),
        tasks=[SimpleNamespace(task_id=c.node_id) for c in configs],
    )
    products = {
        "receipts": {
            freeze.node_id: SimpleNamespace(
                operational_status=OperationalStatus.SUCCEEDED
            )
        },
        "records": {},
        "outputs": {},
    }
    context = dict(
        directory=None,
        artifact_writer=None,
        specification=spec,
        instance=SimpleNamespace(specification=spec.identity),
        payloads={},
        report={"run_id": "original"},
        products=products,
        draft=None,
        plan=plan,
    )
    for change in (
        {"report": {"run_id": "other"}},
        {"instance": SimpleNamespace(specification=None)},
        {"plan": SimpleNamespace(source_plan=plan.source_plan, tasks=plan.tasks[1:])},
    ):
        with pytest.raises(PermissionError, match="selection"):
            read_result(**dict(context, **change))
    for config, message in (
        (replace(freeze, count=3), "typed result"),
        (freeze, "original parent"),
    ):
        products["records"][freeze.node_id] = {
            freeze.node_id + ".product": PathProduct(config, (), "{}", None)
        }
        with pytest.raises(PermissionError, match=message):
            read_result(**context)
