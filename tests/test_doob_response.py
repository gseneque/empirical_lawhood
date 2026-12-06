# SPDX-License-Identifier: MPL-2.0
"""Independent forward laws and exact counterexamples for the dynamical metric."""

from dataclasses import replace

import numpy as np
import pytest
from scipy.integrate import quad

from empirical_lawhood.methods.doob_response.geometry import (
    assess_retained_description,
    response_geometry,
)
from empirical_lawhood.methods.doob_response.panel import panel_admissibility
from empirical_lawhood.methods.doob_response.jump import (
    Edge,
    JumpReference,
    jump_bracket,
    forward_reward_moments,
    propagate_jump_reference,
    solve_jump_backward,
    supported_log_scores,
    tilted_mgf,
)
from empirical_lawhood.methods.doob_response.linear import (
    LinearReference,
    forward_linear_moments,
    solve_linear_backward,
)
from empirical_lawhood.methods.doob_response.operands import Clock, RewardPanel


def marked_law():
    return JumpReference(
        Clock((0.0, 0.4, 1.0), "s"),
        ("a", "b"),
        (
            Edge("one", "a", "b", "hit"),
            Edge("two", "a", "b", "hit"),
            Edge("self", "b", "b", "flash"),
            Edge("back", "b", "a", "back"),
        ),
        RewardPanel(("count", "dwell"), ("event", "s")),
        [[1.0, 0.5, 2.0, 0.75], [2.0, 0.5, 1.0, 0.25]],
        [[[0.0, 1.0], [0.0, 0.0]]] * 2,
        [[[1.0, 0.0], [2.0, 0.0], [-1.0, 0.0], [0.0, 0.0]]] * 2,
        [[0.0, 0.0], [1.0, 0.0]],
        [0.7, 0.3],
    )


@pytest.mark.numerical(
    oracle="integrated exponential survival, indicator endpoint and exact cross moment"
)
def test_two_state_residence_terminal():
    k, t = 1.3, 1.7
    law = JumpReference(
        Clock((0.0, t), "s"),
        ("alive", "dead"),
        (Edge("die", "alive", "dead", "event"),),
        RewardPanel(("lifetime", "survival"), ("s", "1")),
        [[k]],
        [[[1.0, 0.0], [0.0, 0.0]]],
        [[[0.0, 0.0]]],
        [[0.0, 1.0], [0.0, 0.0]],
        [1.0, 0.0],
    )
    sol = solve_jump_backward(law)
    p = np.exp(-k * t)
    mean = np.array([(1 - p) / k, p])
    second = [[2 * quad(lambda x: x * np.exp(-k * x), 0, t)[0], t * p], [t * p, p]]
    g, exposures, error = jump_bracket(sol, np.ones((1, 1, 1)))
    np.testing.assert_allclose(sol.at(t), law.terminal, atol=0)
    np.testing.assert_allclose(sol.mean, mean, atol=1e-12)
    np.testing.assert_allclose(g[:2, :2], second - np.outer(mean, mean), atol=1e-12)
    np.testing.assert_allclose(exposures, [1 - p])
    assert error < 1e-10


@pytest.mark.numerical(
    oracle="forward marked exponential tilt, physical rate variation and piecewise scalar occupancy"
)
def test_segmented_marks_and_support():
    law = marked_law()
    solution = solve_jump_backward(law)
    p = propagate_jump_reference(law)
    for segment, t in enumerate((0.2, 0.7)):
        step = 1e-5
        derivative = (solution.at(t + step) - solution.at(t - step)) / (2 * step)
        n = len(law.states)
        block = law.backward_block(segment)
        np.testing.assert_allclose(
            derivative + block[:n, :n] @ solution.at(t) + block[:n, n:], 0.0, atol=2e-9
        )
    assert p.mass_residual < 1e-13
    x = law.preparation[0]
    for i, (left, right) in enumerate(
        zip(law.clock.boundaries, law.clock.boundaries[1:])
    ):
        outward, inward = law.rates[i, :2].sum(), law.rates[i, 3]
        endpoint = inward / (outward + inward)
        x = endpoint + (x - endpoint) * np.exp(-(outward + inward) * (right - left))
        np.testing.assert_allclose(p.at(right), [x, 1 - x], atol=1e-14)
        np.testing.assert_allclose(
            solution.at(np.nextafter(right, left)), solution.at(right), atol=1e-12
        )
    scores = np.broadcast_to(np.eye(4), (2, 4, 4))
    joint, _, _ = jump_bracket(solution, scores)
    for direction in ([1.0, 0.0], [0.0, 1.0], [1.0, -2.0]):
        d = np.array(direction)
        step = 1e-4
        moment = tilted_mgf(law, 1j * step * d)
        np.testing.assert_allclose(moment.imag / step, d @ solution.mean, atol=1e-7)
        var = -2 * np.log(abs(moment)) / step**2
        np.testing.assert_allclose(
            var, d @ (joint[:2, :2] + solution.preparation_covariance) @ d, atol=2e-7
        )
    for edge in range(4):
        for h in (0.002, 0.001):
            means = []
            for sign in (-1, 1):
                rates = law.rates.copy()
                rates[:, edge] *= np.exp(sign * h)
                physical = replace(law, rates=rates)
                means.append(
                    [
                        tilted_mgf(physical, 1j * 1e-9 * row).imag / 1e-9
                        for row in np.eye(2)
                    ]
                )
            np.testing.assert_allclose(
                (np.array(means[1]) - means[0]) / (2 * h),
                joint[:2, 2 + edge],
                atol=2e-6,
            )
    with pytest.raises(ValueError, match="support-changing"):
        supported_log_scores([0.0], [[1.0]])


@pytest.mark.numerical(
    oracle="OU mean and exact independent augmented state/reward Van Loan propagation"
)
def test_linear_diffusion_noise_and_terminal():
    law = LinearReference(
        Clock((0.0, 1.5), "s"),
        ("v",),
        ("W",),
        RewardPanel(("area",), ("m",)),
        [[[-2.0]]],
        [[1.0]],
        [[[np.sqrt(2.0)]]],
        [[[3.0]]],
        [[0.25]],
        [[[0.2]]],
        [[0.5]],
        [0.75],
        [2.0],
        [[0.25]],
    )
    sol = solve_linear_backward(law)
    dt = 1.5 - 0.3
    np.testing.assert_allclose(
        sol.at(0.3)[0], [0.5 * np.exp(-2 * dt) + 1.5 * (1 - np.exp(-2 * dt))]
    )
    mean, total = forward_linear_moments(law)
    np.testing.assert_allclose(sol.mean, mean, atol=1e-13)
    np.testing.assert_allclose(
        sol.preparation_covariance + sol.dynamical_covariance, total, atol=1e-12
    )


@pytest.mark.numerical(
    oracle="orthogonal coordinate basis, duplicate contrast, known cost and independent response"
)
def test_gram_and_admissibility():
    geom = response_geometry(
        [[1.0, 1.0], [0.0, 0.0], [0.0, 0.0]],
        [[2.0, 2.0], [3.0, 3.0], [0.0, 0.0]],
        [1.0, 1.0, 1.0],
        ("a", "copy"),
        ("drive", "copy"),
    )
    result = panel_admissibility(
        geom.covariance, [[2.0, 2.0], [2.0, 2.0]], cost=geom.cost, units=[2.0, 2.0], covariance_error=0, response_error=0, cost_error=0
    )
    assert (
        result.status == "FINITE"
        and result.rank == 1
        and min(result.block_spectrum) > -1e-12
    )
    np.testing.assert_allclose(result.restricted_cost, np.full((2, 2), 4.0))
    assert (
        np.linalg.norm(result.range_residual) < 1e-14
        and np.linalg.norm(result.score_range_residual) < 1e-14
    )
    assert min(np.linalg.eigvalsh(result.schur_cost)) >= -1e-13
    assert min(np.linalg.eigvalsh(result.schur_covariance)) >= -1e-13
    conflict = panel_admissibility(
        geom.covariance, [[2.0], [3.0]], units=[1.0, 1.0], exact_null=True, covariance_error=0, response_error=0
    )
    assert conflict.status == "UNBOUNDED" and conflict.restricted_cost is None
    np.testing.assert_allclose(geom.covariance @ conflict.null_witness, 0.0, atol=1e-13)
    assert (
        panel_admissibility([[1.0]], [[2.0]], cost=[[1.0]], units=[1.0], covariance_error=0, response_error=0, cost_error=0).status
        == "INCONSISTENT"
    )
    nested = panel_admissibility(np.eye(2), [[2.0], [3.0]], units=[1.0, 1.0], covariance_error=0, response_error=0)
    assert nested.restricted_cost[0, 0] == 13.0
    near = panel_admissibility(
        np.diag([1.0, 1e-11]), [[2.0], [0.0]], units=[1.0, 1.0], covariance_error=1e-12, response_error=0
    )
    assert near.status == "UNRESOLVED" and near.restricted_cost is None
    loss = assess_retained_description(
        [[1.0], [2.0]], [[1.0], [0.0]], [[1.0], [0.0]], [1.0, 1.0], ("y",), ("a",)
    )
    assert (
        loss.signed_error.item() == loss.projected_covariance.item() == 0
        and loss.residual_covariance.item() == 4.0
    )


def test_invalid_operands():
    law = marked_law()
    for fields in (
        {"states": ("a", "a")},
        {"preparation": [1.0, 0.2]},
        {"rates": law.rates * np.nan},
        {"edges": (law.edges[0],) * 4},
        {"rates": -law.rates},
        {"terminal": [1.0, 2.0]},
    ):
        with pytest.raises(ValueError):
            replace(law, **fields)
    with pytest.raises(ValueError):
        RewardPanel(("a",), ("",))


@pytest.mark.numerical(
    oracle="supplied exponential memory kernel and deterministic zero response with correlated preparation"
)
def test_supplied_memory_reference():
    from empirical_lawhood.methods.doob_response.linear import assess_memory_embedding

    law = LinearReference(
        Clock((0.0, 1.0), "s"),
        ("v", "h"),
        ("bath",),
        RewardPanel(("v_at_t",), ("1",)),
        [[[0.0, -2.0], [1.0, -3.0]]],
        [[0.0, 0.0]],
        [[[1.0], [0.0]]],
        np.zeros((1, 2, 1)),
        [[0.0]],
        [[[0.0]]],
        [[1.0], [0.0]],
        [0.0],
        [0.0, 0.0],
        [[1.0, 0.1], [0.1, 1.0]],
    )
    check = assess_memory_embedding(
        law,
        [2.0],
        [3.0],
        [0.0, 1.0],
        [2.0, 2 * np.exp(-3.0)],
        [0.0],
        noise_assumption="specified joint preparation and driven finite bath",
    )
    np.testing.assert_allclose(check["kernel_error"], 0.0)
    np.testing.assert_allclose(check["mean_response_error"], 0.0)


@pytest.mark.numerical(oracle="closed hazard, competing self-count, exact OU Lyapunov solution")
def test_stiff_layers_shift_and_covariance_composition():
    from empirical_lawhood.methods.doob_response.enclosures import marked_enclosure
    law = JumpReference(Clock((0.,1.),"s"),("a","b"),
        (Edge("count","a","a","count"),Edge("exit","a","b","exit")),
        RewardPanel(("count",),("event",)),[[1e6,1e6]],np.zeros((1,2,1)),[[[1.],[0.]]],
        [[2.**54],[2.**54]],[1.,0.])
    scores = np.eye(2)[None]
    out = marked_enclosure(law,scores,1e-10)
    np.testing.assert_allclose(out.gram,[[2,1,-1],[1,1,0],[-1,0,1]],atol=1e-14)
    np.testing.assert_array_equal(out.exposure,[1,1])
    np.testing.assert_array_equal(solve_jump_backward(law).consequences(0,1.)[0],[1.])
    zero = replace(law,rates=np.zeros((1,2)))
    assert np.all(marked_enclosure(zero,scores,1e-10).structural_zero)
    ou = LinearReference(Clock((0.,.25,1.),"s"),("x",),("W",),RewardPanel(("xT",),("x",)),
        [[[-1e6]]]*2,[[0.]]*2,[[[1.]]]*2,[[[0.]]]*2,[[0.]]*2,[[[0.]]]*2,[[1.]],[0.],[0.],[[0.]])
    np.testing.assert_allclose(solve_linear_backward(ou).dynamical_covariance,[[5e-7]],rtol=1e-12)
    np.testing.assert_allclose(forward_linear_moments(ou)[1],[[5e-7]],rtol=1e-10)
    base = marked_law()
    full = solve_jump_backward(base)
    scores = np.broadcast_to(np.eye(4),(2,4,4))
    joint = jump_bracket(full,scores)[0]
    cut = 0.625
    suffix = replace(base,clock=Clock((0.,1-cut),"s"),rates=base.rates[1:],residence=base.residence[1:],
                     increments=base.increments[1:],preparation=propagate_jump_reference(base).at(cut))
    later = solve_jump_backward(suffix)
    prefix = replace(base,clock=Clock((0.,0.4,cut),"s"),terminal=later.values[0])
    earlier = solve_jump_backward(prefix)
    np.testing.assert_allclose(earlier.mean,full.mean,atol=2e-13)
    np.testing.assert_allclose(earlier.preparation_covariance,full.preparation_covariance,atol=2e-13)
    np.testing.assert_allclose(joint,jump_bracket(earlier,scores)[0]+jump_bracket(later,scores[1:])[0],atol=2e-13)
    shifted = replace(zero, rates=[[1.,0.]])
    assert forward_reward_moments(shifted)[1].item()==pytest.approx(1.)


@pytest.mark.numerical(oracle="analytic null witnesses, nested scalar quotient and unit-invariant projections")
def test_interval_support_and_scaled_design_witnesses():
    def assess(c,r,**kw):
        return panel_admissibility(c,r,units=np.ones(len(c)),**dict({"covariance_error":0,"response_error":0},**kw))
    for r in ([[1.],[1e-12]], np.diag([1e12,1])):
        a = assess(np.diag([1,0]),r)
        assert a.status=="UNBOUNDED" and a.null_witness@r@a.direction_witness != 0
    for c,r,target in (([[1e-30]],[[1e-12]],1e6),(np.diag([1e-30,1]),[[1e-12],[1]],1e6+1)):
        a = assess(c,r)
        assert a.status=="FINITE" and a.cost_interval[0].item()<=target<=a.cost_interval[1].item()
    assert assess(np.diag([1,0]),[[1.],[0.]],covariance_error=1e-12).status=="UNRESOLVED"
    assert assess([[1.]],[[1.05]],cost=[[1.]],cost_error=0,response_error=.1).status=="UNRESOLVED"
    assert panel_admissibility([[1.]],[[1.]],units=[1]).status=="UNRESOLVED"
    assert assess(np.diag([1.,1e-12,0]),[[0.],[1e-6],[0.]],observable_nulls=[[0,0,1]]).status=="FINITE"
    for scale in (1.,1e-8):
        scores = np.array([[1.,0.,0.,0.],[0.,scale,scale,0.],[0.,0.,0.,0.]])
        for order in ([0,1,2],[2,1,0]):
            rows = np.array(order)
            out = assess_retained_description(np.array([[0.],[1.],[3.]])[rows],np.zeros((3,1)),scores[rows],
                np.ones(3),("J",),("a","b","duplicate","zero"),row_ids=order,frozen_row_ids=order)
            assert out.projected_covariance.item()==pytest.approx(1.)
            assert 0 <= out.projected_covariance.item() <= out.residual_covariance.item()
        with pytest.raises(ValueError, match="measure"):
            assess_retained_description([[1]],[[0]],[[1]],[1],("J",),("a",),measure_id="P",frozen_measure_id="Q")
