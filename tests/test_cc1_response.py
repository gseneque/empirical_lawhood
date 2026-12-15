# SPDX-License-Identifier: MPL-2.0
"""Deterministic controls and protected CC1 route tests on exposed streams."""

from dataclasses import replace
import json
from pathlib import Path
import numpy as np
import pytest
from scipy.integrate import solve_ivp
from empirical_lawhood.domains.matrix.cc1_response import (
    design as d,
    dynamics as dy,
    experiment as ex,
    features as ft,
    fixture,
    policy,
)
from empirical_lawhood.domains.matrix.cc1_response.extension import Specification as BC
from empirical_lawhood.domains.matrix.cc1_response.symmetry.extension import (
    Specification as A,
)
from empirical_lawhood.methods.path_likelihood.records import (
    PathDesign,
    operations,
    required_parents,
    numerical_json,
)
from empirical_lawhood.methods.path_likelihood import arrays
from empirical_lawhood.methods.statistics.conditional_response import (
    ridge_fit,
    ridge_predict,
)

W = (
    Path(__file__).resolve().parents[1]
    / "programmes/foundations/emergent-structure/workflows/matrix-cc1-response"
)


@pytest.mark.parametrize(
    "name,cls,n",
    [("a-smoke", A, 6), ("a", A, 68), ("bc-smoke", BC, 34), ("bc", BC, 818)],
)
def test_graph(name, cls, n):
    recipe = json.loads((W / (name + ".json")).read_text())
    assert set(recipe) == {
        "schema",
        "first_root",
        "development_roots",
        "evaluation_roots",
        "batch_size",
        "parameters",
    }
    assert recipe.pop("schema") == cls.definition_schema_id()
    recipe["parameters_json"] = numerical_json(recipe.pop("parameters"))
    spec = cls(PathDesign(family=cls.FAMILY, **recipe))
    ops = operations(spec)
    assert len(ops) == n
    for op in ops:
        parents = required_parents(op, ops)
        assert (not parents) == (op.phase == "develop")
        if cls is BC and op.phase == "evaluate":
            assert sorted(p.phase for p in parents) == ["predict", "prefix", "shoot"]
            assert all(p.first == op.first and p.count == op.count for p in parents)
    with pytest.raises(ValueError):
        cls(replace(spec.design, batch_size=2))


def test_moments():
    rows = fixture.check()["rows"]
    assert len(rows) == 9 and max(r["max_scaled_error"] for r in rows) < 1e-30
    for r in rows[:3]:
        assert r["mean"][0] < r["zero"][0]
        assert np.sign(r["mean"][1]) == r["sign"]
    for wrong in [0.0, -1.0, 0.5, 2.0]:
        with pytest.raises(ArithmeticError):
            fixture.compare(fixture.arb(wrong), fixture.arb(1))


def test_equivariance():
    s = dy.manufactured(1)
    neg = dy.manufactured(-1)
    assert np.array_equal(dy.transform(dy.pack(s)), dy.pack(neg))
    assert np.linalg.norm(s.momenta) == np.linalg.norm(neg.momenta) == 1.0
    a, b = dy.tapes(1000, "test", 0, 16)
    fine = dy.grids(a, b)[1]
    good = dy.grids(dy.transform(a), dy.transform(b))[1]
    bad = dy.grids(dy.transform(a), b)[1]
    assert np.array_equal(good, dy.transform(fine)) and not np.allclose(bad, good)
    raw, paths, _ = dy.run(s, a, full=True)
    assert np.array_equal(raw, dy.run(s, a, reverse=True)[0])
    assert np.array_equal(
        dy.transform(paths), dy.run(neg, dy.transform(a), full=True)[1]
    )
    assert np.array_equal(
        dy.transform(dy.run(s, fine, 2, full=True)[1]),
        dy.run(neg, good, 2, full=True)[1],
    )
    for kwargs in (dict(amplitude=0), dict(couplings=(dy.COUPLINGS[0],) * 2)):
        assert not np.any(dy.response(dy.run(s, a, **kwargs)[0])[0])
    u = np.linalg.qr(a[0, 0, 0])[0]

    def rot(x):
        return u @ x @ u.conj().T

    rotated = dy.run(
        replace(s, positions=rot(s.positions), momenta=rot(s.momenta)),
        rot(a),
        direction=rot(dy.B),
    )[0]
    assert np.max(abs(rotated - rot(raw))) < 1e-12
    assert (
        np.max(abs(dy.response(rotated, rot(dy.RECEIVERS))[0] - dy.response(raw)[0]))
        < 1e-12
    )
    assert dy.response(dy.run(dy.manufactured(0), 0 * a)[0])[0][0, 1] == 0


def test_features():
    assert np.allclose(np.einsum("aij,bij->ab", dy.HS.conj(), dy.HS), np.eye(16))
    assert np.allclose(ft.gradient(dy.RIGHT)[1], -np.sqrt(2) * ft.FIXED)
    assert not np.any(ft.gradient(dy.RIGHT)[0])
    a = dy.tapes(2000, "test", 0, 1)[0][0]
    y, p = a
    g = ft.gradient(y)
    assert np.max(abs(np.trace(g, axis1=-1, axis2=-2))) < 1e-12
    deriv = np.einsum("wabc,abc->w", g.conj(), p).real
    assert np.allclose(
        deriv,
        (ft.projection(y + 1e-5 * p) - ft.projection(y - 1e-5 * p)) / 2e-5,
        rtol=1e-8,
    )
    assert np.allclose(ft.LIFT @ ft.derivative(y, p) @ ft.LIFT[0], deriv)
    projector = ft.coords(dy.LEFT).T @ ft.coords(dy.LEFT)
    assert np.allclose(
        ft.components(
            ft.derivative(dy.RIGHT, np.array([dy.V, dy.V * 0, dy.V * 0])), projector
        ),
        [[0, -1], [0, 0]],
    )
    assert np.allclose(ft.components(np.eye(15), projector), [[0, 0], [1, 0]])
    assert np.allclose(ft.transport(projector, projector)[0], np.eye(15))


def test_quadrature_and_actions():
    init = [0.0, 0.0, 0.0, 0.0]
    for ticks, j in zip(ft.H, ft.J, strict=True):
        t = ticks / 1000

        def ode(u, y):
            x, v, p, q = y
            return v, float(u < 0.016) - v, x - p, x * u - q

        calc = solve_ivp(ode, (0, t), init, rtol=1e-12, atol=1e-17, max_step=0.0005)
        assert np.allclose(calc.y[-2:, -1], j, atol=1e-15, rtol=1e-9)
    g = np.array([ft.hs_coords(z) for z in ft.gradient(dy.RIGHT)])
    vectors, ok, c = policy.menu(g, 1, 2000)
    assert c[0] == 0 and ok.all() and np.allclose(vectors[0], vectors[2])
    assert np.allclose(np.linalg.norm(vectors, axis=1), [1] * 5 + [0])
    assert np.allclose(g @ vectors[4], 0)
    assert not policy.menu(g * 0, 1, 2000)[1][0]
    shifts = policy.delta(vectors, g)
    assert np.isclose(shifts[0, 1], 9.324e-8, rtol=0.001, atol=0)
    assert policy.choose(0, shifts, ok, 1, 8e-8) in (0, 2)
    shifts[2] = shifts[0]
    assert policy.choose(0, shifts, ok, 1, 8e-8) == 0
    assert policy.choose(8e-8, shifts, ok, 1, 8e-8) == 5
    assert policy.choose(1, shifts, ok, 1, 8e-8) == -1
    for s in (-1, 1):
        assert np.isclose(
            ex.deliver(dy.manufactured(s), ft.FIXED)[2], 0.5 + s / np.sqrt(2)
        )
    panel = np.zeros((1, 2, 6, 2, 2))
    panel[0, :, :, 0, 1] = 1e-7
    for out in policy.outcomes(panel, np.ones(1), 8e-8, ok[None]):
        assert not out.any()


def test_ridge():
    x = np.array([[1, 1], [1, 2], [1, 3.0]])
    model = ridge_fit(x, x[:, 1], 1)
    assert model["scale"][0] == 1.0 and np.allclose(
        ridge_predict(x, model).ravel(), [1.25, 2, 2.75]
    )


def test_frozen_receipts():
    options = dict(d.CLOCK, first_root=6010000, held=4, splits=d.SPLITS[0])
    root = options["first_root"] + 12
    private, _ = ex.prefix(root, options)
    observed = ex.observe(private, options)
    fit = {
        k: ridge_fit(np.array([observed[k]] * 2), np.zeros((2, 12)), 1)
        for k in ft.NAMES
    }
    p = ex.predict(observed, dict(m=8e-8, fits=fit, moving={}), options)
    encoded, manifest = arrays.encode({k: np.asarray(v)[None] for k, v in p.items()})
    parents = {
        "prefix": private,
        "predict": {k: v[0] for k, v in arrays.decode(encoded, manifest).items()},
    }
    ex.validate(root, parents, options)
    for k in ("sigma", "choices", "vectors", "pin"):
        bad = dict(parents["predict"])
        bad[k] = bad[k] + 1
        with pytest.raises(ValueError):
            ex.validate(root, dict(parents, predict=bad), options)
    with pytest.raises(ValueError):
        ex.evaluate(
            root,
            dict(
                parents, shoot=dict(issue_hash=p["issue_hash"], shot_hash=np.zeros(4))
            ),
            options,
        )


def test_menu_and_discordance():
    from empirical_lawhood.domains.matrix.cc1_response.analysis import (
        feasibility,
        paired_binary,
        intervals,
    )

    cases = [
        [0, 0, 0, 0, 0, 1],
        [0, 0, 1, 0, 0, 0],
        [0] * 6,
        [0] * 5 + [-1],
        [-2] * 6,
        [1, -1, -2, 0, 0, 0],
    ]
    assert feasibility(cases).tolist() == [1, 1, 0, -1, -1, 1]
    assert paired_binary(np.array([1] * 8))["p"] == 0.0078125
    assert paired_binary(np.array([1] * 7))["p"] == 0.015625
    group = [np.arange(2)]
    x = np.array([[1, -1, 0], [3, -3, 0.0]])
    ci = intervals(x, group)
    assert ci["lower"] == [1, -3, 0] and ci["upper"] == [3, -1, 0]
    assert not intervals(x, [group[0], np.empty(0, dtype=int)])["supported"]


def test_split_and_poison():
    options = dict(d.CLOCK, first_root=6100000, held=4, splits=d.SPLITS[0])
    roots = np.arange(6100000, 6100012)
    rows = dict(
        assigned=roots,
        evaluable_root=roots,
        split=np.repeat([0, 1, 3], [2, 8, 2]),
        identified=np.ones(12, bool),
        moving_ok=np.zeros((12, 2, 4, 3), bool),
        b=np.ones((12, 2, 4, 3, 2)) * 1e-7,
    )
    for name in ft.NAMES:
        rows[name] = np.arange(12.0)[:, None]
    fit = ex.fit(rows, options)["model"]
    rows["b"][-2:] *= 100
    assert fit == ex.fit(rows, options)["model"]
    rows["split"][-1] = 1
    with pytest.raises(ValueError):
        ex.fit(rows, options)


def test_bad_coefficients_and_bridges():
    s = dy.manufactured(1)
    noise = np.zeros((1, 2, 3, 4, 4), complex)
    r = fixture.check()["rows"][2]
    for overrides in (
        dict(couplings=dy.COUPLINGS[::-1]),
        dict(amplitude=-0.01),
        dict(amplitude=0.005),
    ):
        f = dy.response(dy.run(s, noise, **overrides)[0])[0][0, 1]
        assert abs(f - r["zero"][1]) > r["allowance"]
    for altered in (r["zero"][0], r["mean"][0] * 2, 2 * r["mean"][0] - r["zero"][0]):
        with pytest.raises(ArithmeticError):
            fixture.compare(fixture.arb(altered), fixture.arb(r["mean"][0]))


def test_conventional_basis_and_energy():
    from empirical_lawhood.domains.matrix.cc1_response.readout import manufactured_state

    x = np.array([[0, 1], [1, 0]])
    y = np.array([[0, -1j], [1j, 0]])
    z = np.diag([1, -1])
    for left, right in zip(
        (dy.B, dy.R, dy.V),
        (np.kron(z, np.eye(2)), np.kron(y, y), np.kron(x, z)),
        strict=True,
    ):
        np.testing.assert_array_equal(2 * left, right)
    a = {"start": np.array([[dy.pack(dy.manufactured(s)) for s in (1, -1, -1)]])}
    results = manufactured_state(a)
    assert all(v["kinetic"] == 0.5 and v["hermiticity"] == 0 for v in results)
    q = np.linalg.qr(d.rng(274, "test_rotation").normal(size=(3, 3)))[0]
    u = ft.coords(dy.LEFT)
    p = u.T @ u
    v = q @ u
    op = ft.derivative(dy.LEFT, dy.RIGHT)
    np.testing.assert_allclose(
        ft.components(op, p), ft.components(op, v.T @ v), atol=1e-14
    )


def test_retrospective_menu_and_masks(monkeypatch):
    from empirical_lawhood.domains.matrix.cc1_response.readout import (
        classify,
        margins,
        menu_status,
        losses,
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("simulation from reducer")

    monkeypatch.setattr(ex, "run", forbidden)
    assert classify(True, 0, [1, 1]) == (-1, 0)
    assert classify(True, -1, [1, 1]) == (-1, -1)
    assert classify(True, 1, [1, -1]) == (-1, -1)
    assert classify(True, 1, [-1, 0]) == (0, 0)
    assert classify(False, 0, []) == (-2, -2)
    assert menu_status([0, -1, 0, -2]) == "unknown"
    assert menu_status([0] * 6) == "infeasible"
    assert menu_status([-2, 0, 0, 1]) == "feasible"
    m = 8e-8
    for s in (1, -1):
        for b in (-4e-8, 4e-8):
            for r in (m - 4e-8, m + 4e-8):
                assert margins((b, s * r), (0, 0), s, m) == (0, 0)
    panel = np.zeros((1, 2, 6, 2, 2))
    ok = np.ones((1, 6), bool)
    shifts = np.zeros((6, 2))
    issue = (
        shifts.tobytes(),
        tuple(policy.choose(1, shifts, ok[0], 1, m) for _ in range(2)),
    )
    assert issue[1] == (-1, -1)

    def assess():
        return policy.outcomes(panel, np.ones(1), m, ok)[1][0]

    for j in (2, 5):
        panel.fill(0)
        panel[:, :, j, :, 1] = m
        assert np.flatnonzero(assess()).tolist() == [j]
        assert issue == (
            shifts.tobytes(),
            tuple(policy.choose(1, shifts, ok[0], 1, m) for _ in range(2)),
        )
    panel.fill(0)
    panel[:, 0, 1, :, 1] = panel[:, 1, 2, :, 1] = m
    assert not assess().any()
    assert losses(np.array([0]), np.array([[-1, -1, 2, 2]])).item() == -2
