# SPDX-License-Identifier: MPL-2.0
"""Likelihood, causal direct estimation, hidden-rate perturbations and their independent controls."""

from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import quad
from scipy.linalg import expm

from empirical_lawhood.methods.doob_response import network_study
from empirical_lawhood.methods.doob_response.estimation import (
    CausalDesign,
    at_risk_intensities,
    compensated_features,
    fit_history_consequences,
)
from empirical_lawhood.methods.doob_response.geometry import assess_retained_description
from empirical_lawhood.methods.doob_response.history import filter_marked_history
from empirical_lawhood.methods.doob_response.jump import (
    Edge,
    JumpReference,
    solve_jump_backward,
)
from empirical_lawhood.methods.doob_response.marked_control.extension import (
    network as four,
)
from empirical_lawhood.methods.doob_response.operands import Clock, RewardPanel
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.hidden_response.extension import (
    network as eight,
)


@pytest.mark.numerical(
    oracle="two Poisson mixtures, hidden accumulated reward, and exact density of an observed self mark"
)
def test_belief_survival_intensity_log_likelihood_and_hidden_rewards():
    law = JumpReference(
        Clock((0.0, 2.0), "s"),
        ("x", "y"),
        (Edge("xhit", "x", "x", "hit"), Edge("yhit", "y", "y", "hit")),
        RewardPanel(("count", "residence"), ("event", "s")),
        [[1.0, 4.0]],
        [[[0.0, 1.0], [0.0, 3.0]]],
        [[[1.0, 0.0], [1.0, 0.0]]],
        np.zeros((2, 2)),
        [0.75, 0.25],
    )
    sol = solve_jump_backward(law)
    for events, now in (
        ((), 1.0),
        (((0.5, "hit"),), 1.0),
        (((0.5, "hit"), (0.6, "hit")), 1.5),
    ):
        f = filter_marked_history(sol, ("hit",), events, now)
        rates = np.array([1.0, 4.0])
        unscaled = law.preparation * np.exp(-now * rates) * rates ** len(events)
        b = unscaled / unscaled.sum()
        np.testing.assert_allclose(f.belief, b, atol=1e-13)
        np.testing.assert_allclose(f.log_likelihood, np.log(unscaled.sum()), atol=1e-13)
        np.testing.assert_allclose(
            f.conditional_outcome,
            [len(events) + (2 - now) * (b @ rates), 2 * (b @ [1.0, 3.0])],
            atol=1e-12,
        )
        if events:
            before = law.preparation * np.exp(-0.5 * rates)
            before /= before.sum()
            after = rates * before / (rates @ before)
            np.testing.assert_allclose(f.pre_event_intensities[0], [rates @ before])
            np.testing.assert_allclose(
                f.event_consequences[0],
                [
                    1 + 1.5 * ((after - before) @ rates),
                    2 * ((after - before) @ [1.0, 3.0]),
                ],
                atol=1e-12,
            )
    with pytest.raises(ValueError, match="impossible"):
        filter_marked_history(
            solve_jump_backward(replace(law, rates=[[0.0, 0.0]])),
            ("hit",),
            [(0.4, "hit")],
            1.0,
        )
    with pytest.raises(ValueError, match="future"):
        filter_marked_history(sol, ("hit",), [(1.1, "hit")], 1.0)


@pytest.mark.numerical(
    oracle="compensated homogeneous Poisson counts and the exact two-stratum signed projection"
)
def test_disjoint_direct_history_and_sparse_exposure():
    rng = np.random.Generator(np.random.Philox(19))
    counts = rng.poisson(2.0, 128)
    # For a count target the predictable amplitude is exactly one per mark.
    features = np.array(
        [
            sum(
                compensated_features(
                    np.ones((1, 1, 1)), [[1 if j < n else 0]], [[2.0]], [1 / (n + 1)]
                )
                for j in range(n + 1)
            )
            for n in counts
        ]
    )

    def design(start):
        return CausalDesign(
            tuple(range(start, start + 64)),
            ("mark",),
            features[start : start + 64],
            (1.0,),
            1.0,
            ("receiver-observation",),
        )

    dev, held = design(0), design(64)
    from empirical_lawhood.methods.doob_response.estimation import TrainingOutcome

    outcome = TrainingOutcome(
        dev.roots, counts[:64, None] - 2, "development", "nominal"
    )
    fit = fit_history_consequences(dev, outcome, dev.roots, dev.names)
    for changed in (
        replace(outcome, arm="perturbed"),
        replace(outcome, split="evaluation"),
        replace(outcome, roots=tuple(range(64, 128))),
    ):
        with pytest.raises(ValueError, match="original development"):
            fit_history_consequences(dev, changed, dev.roots, dev.names)
    np.testing.assert_allclose(fit.predict(held)[:, 0], counts[64:] - 2, atol=1e-12)
    with pytest.raises(ValueError, match="split"):
        fit.predict(dev)
    estimated, ok = at_risk_intensities([10, 0, 0], [5.0, 8.0, 0.1], minimum_time=1.0)
    np.testing.assert_array_equal(ok, [True, True, False])
    np.testing.assert_allclose(estimated, [2.0, 0.0, 0.0])
    loss = assess_retained_description(
        [[1.0], [-1.0]],
        [[0.0], [0.0]],
        [[1.0, 1.0], [1.0, -1.0]],
        [0.5, 0.5],
        ("outcome",),
        ("shared", "history-signed"),
    )
    np.testing.assert_allclose(loss.signed_error, [[0.0, 1.0]], atol=1e-15)
    assert loss.residual_covariance.item() == pytest.approx(1.0)


@pytest.mark.numerical(
    oracle="dense killed-generator likelihood and fixed physical perturbation for each conditional network"
)
@pytest.mark.parametrize(
    "issuer,location",
    [
        (four, "foundations/measurement-and-response/workflows/marked-history-control"),
        (eight, "biology/photosynthesis/workflows/rubisco-conditional-hidden-response"),
    ],
)
def test_network_compensator_and_hidden_perturbation(issuer, location):
    p = json.loads(
        (
            Path(__file__).parents[1] / "programmes" / location / "smoke.json"
        ).read_bytes()
    )["parameters"]
    net = issuer(p)
    prior = net.law.preparation
    manual = prior @ expm(net.killed * 0.5)
    np.testing.assert_allclose(
        net.silent(prior, 0.5)[0], manual / manual.sum(), atol=1e-12
    )
    meta, dev = network_study.acquire_records(net, p, 300, 16, None)
    freeze = network_study.evaluate(net, p, [(meta, dev)], None)
    held = network_study.acquire_records(net, p, 316, 8, freeze)
    result = network_study.evaluate(net, p, [held], freeze)
    assert (
        result["assigned"] == 8
        and result["right_censored"] == 8
        and len(result["views"]) == 5
        and result["refinement_checked"] == result["evaluable"]
        and freeze["refinement_checked"] == 16
        and not result["refinement_failures"]
    )
    physical = result["hidden_generator_intervention"]
    assert physical["reference_error"] <= physical["reference_allowance"]
    np.testing.assert_allclose(
        physical["backward_overlap"],
        physical["physical_perturbations"][-1]["central_difference"],
        atol=3e-5,
    )
    for i, (lo, n) in enumerate(((300, 8), (308, 8))):
        piece = network_study.acquire_records(net, p, lo, n, None)[1]
        for key in dev:
            np.testing.assert_array_equal(piece[key], dev[key][i * 8 : (i + 1) * 8])


@pytest.mark.numerical(
    oracle="summed visible block hazards and a non-lumpable model with an exactly absent carbon count"
)
def test_matched_and_target_specific_adequacy():
    root = (
        Path(__file__).parents[1]
        / "programmes/biology/photosynthesis/workflows/rubisco-conditional-hidden-response"
    )
    matched = eight(json.loads((root / "matched.json").read_bytes())["parameters"])
    np.testing.assert_allclose(matched.activity[:, :4], matched.activity[:, 4:])
    np.testing.assert_allclose(
        matched.remaining(0.5)[:4], matched.remaining(0.5)[4:], atol=1e-12
    )
    other = eight(json.loads((root / "zero-carbon.json").read_bytes())["parameters"])
    assert not np.allclose(other.activity[:, :4], other.activity[:, 4:])
    reachable = [i for i, s in enumerate(other.law.states) if not s.startswith("ec.")]
    np.testing.assert_array_equal(
        other.remaining(0.5)[reachable], np.zeros(len(reachable))
    )


@pytest.mark.numerical(
    oracle="exact killed-generator survival over a full silent interval"
)
def test_long_silence_refinement_and_development_refusal():
    root = (
        Path(__file__).parents[1]
        / "programmes/biology/photosynthesis/workflows/rubisco-conditional-hidden-response"
    )
    options = json.loads((root / "smoke.json").read_bytes())["parameters"]
    net = eight(options)
    belief = net.law.preparation
    row, checks = network_study._integrate_history(net, [], [], belief, None, 0.02, 8)
    assert checks[0]["error"] > network_study.REFERENCE_ALLOWANCE
    assert (
        checks[-1]["order"] == 32
        and checks[-1]["error"] < network_study.REFERENCE_ALLOWANCE
    )
    # With no observed jump, the time-integrated observed hazard is minus log survival.
    integrated = -np.log((belief @ expm(net.killed * net.horizon)).sum())
    np.testing.assert_allclose(
        row["info"], [integrated, integrated], atol=1e-10, rtol=0
    )
    # Compute the observed signed overlap by adaptive integration and dense transition
    # exponentials, independently of the production ODE and fixed-order quadratures.
    size = len(belief)
    augmented = np.zeros((size + 1, size + 1))
    augmented[:size, :size] = net.law.generator(0)
    augmented[:size, -1] = net.flux
    observed = augmented[:size, :size] - net.killed

    def overlap(t):
        silent = belief @ expm(net.killed * t)
        prior = silent / silent.sum()
        remaining_count = expm(augmented * (net.horizon - t))[:size, -1]
        weighted_post = prior @ observed
        return (
            prior @ net.flux
            + weighted_post @ remaining_count
            - weighted_post.sum() * (prior @ remaining_count)
        )

    reference, error = quad(overlap, 0, net.horizon, epsabs=1e-12, epsrel=1e-12)
    assert error < 1e-10
    np.testing.assert_allclose(
        row["response"], [reference, reference], atol=1e-10, rtol=0
    )
    low = dict(options, quadrature=4)
    meta, batch = network_study.acquire_records(net, low, 120, 2, None)
    batch["length"][:] = 0
    batch["complete"][:] = True
    with pytest.raises(
        ArithmeticError, match="development reference unresolved before fitting"
    ):
        network_study.evaluate(net, low, [(meta, batch)], None)
