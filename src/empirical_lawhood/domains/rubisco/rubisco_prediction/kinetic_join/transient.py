# SPDX-License-Identifier: MPL-2.0
"""Successor finite-time receiver of the original conditional four-state kinetic model."""

from dataclasses import replace
from decimal import Decimal

import numpy as np
from scipy.linalg import expm

from empirical_lawhood.methods.doob_response.jump import (
    Edge,
    JumpReference,
    forward_reward_moments,
    solve_jump_backward,
)
from empirical_lawhood.methods.doob_response.operands import (
    Clock,
    RewardPanel,
    covariance,
)
from empirical_lawhood.methods.doob_response.enclosures import constant_path_nulls, marked_enclosure
from empirical_lawhood.methods.doob_response.geometry import panel_admissibility
from ..kinetic_model import (
    ENDPOINT_ORDER,
    PARAMETER_ORDER,
    STATE_ORDER,
    DissolvedGasQuery,
    FourStateRates,
    solve_four_state,
)
from ..kinetic_model_assessment import assess_four_state

EDGES = tuple(
    Edge(name, start, end, name)
    for name, (start, end) in zip(
        PARAMETER_ORDER,
        (
            ("e0", "estar"),
            ("estar", "e0"),
            ("estar", "ec"),
            ("ec", "estar"),
            ("eo", "estar"),
            ("estar", "eo"),
            ("ec", "e0"),
            ("eo", "e0"),
        ),
        strict=True,
    )
)
REWARDS = RewardPanel(
    ("N_C", "N_O", "T_estar", "N_return", "N_b", "N_dc", "N_do"),
    (
        "event/site",
        "event/site",
        "s/site",
        "event/site",
        "event/site",
        "event/site",
        "event/site",
    ),
)


def four_state_reference(rates, gas, horizon, p0):
    if type(rates) is not FourStateRates or type(gas) is not DissolvedGasQuery:
        raise TypeError(
            "finite-time join requires the original decimal rate and dissolved-gas types"
        )
    k = np.array([float(getattr(rates, name)) for name in PARAMETER_ORDER])
    k[2] *= float(gas.co2_um)
    k[5] *= float(gas.o2_um)
    increments = np.zeros((8, 7))
    increments[6, 0] = increments[7, 1] = 1
    increments[[1, 3, 4], 3] = 1
    increments[1, 4] = increments[3, 5] = increments[4, 6] = 1
    residence = np.zeros((4, 7))
    residence[1, 2] = 1
    clock = Clock((0.0, horizon), "s")
    return JumpReference(
        clock,
        STATE_ORDER,
        EDGES,
        REWARDS,
        k[None],
        residence[None],
        increments[None],
        np.zeros((4, 7)),
        p0,
    )


def hidden_reference(rates, gas, switching, horizon, joint_initial):
    if len(rates) != 2 or len(switching) != 2:
        raise ValueError(
            "two complete conditional rate vectors and switching rates required"
        )
    laws = [four_state_reference(r, gas, horizon, [1.0, 0.0, 0.0, 0.0]) for r in rates]
    states = tuple(f"{z}.{h}" for h in range(2) for z in STATE_ORDER)
    edges, k, jumps = [], [], []
    for h, law in enumerate(laws):
        for i, edge in enumerate(EDGES):
            edges.append(
                Edge(
                    f"{edge.identity}.{h}",
                    f"{edge.source}.{h}",
                    f"{edge.target}.{h}",
                    edge.mark,
                )
            )
            k.append(law.rates[0, i])
            jumps.append(law.increments[0, i])
        for z in STATE_ORDER:
            edges.append(Edge(f"switch.{h}.{z}", f"{z}.{h}", f"{z}.{1 - h}", "hidden"))
            k.append(switching[h])
            jumps.append(np.zeros(7))
    return JumpReference(
        laws[0].clock,
        states,
        tuple(edges),
        REWARDS,
        [k],
        np.concatenate([l.residence for l in laws], axis=1),
        [jumps],
        np.zeros((8, 7)),
        joint_initial,
    )


def forward_sensitivity(law, edge):
    """Forward p and p' and their accumulated reward flux on a fixed initial law."""
    k = law.rates[0]
    q = law.generator(0)
    n, m = law.terminal.shape
    i, j = (indices[edge] for indices in law.endpoints)
    dq = np.zeros((n, n))
    dq[i, j] += k[edge]
    dq[i, i] -= k[edge]
    flux = law.residence[0].copy()
    np.add.at(flux, law.endpoints[0], k[:, None] * law.increments[0])
    dflux = np.zeros_like(flux)
    dflux[i] = k[edge] * law.increments[0, edge]
    block = np.zeros((2 * n + m, 2 * n + m))
    block[:n, :n], block[:n, n : 2 * n], block[n : 2 * n, n : 2 * n] = q, dq, q
    block[:n, 2 * n :], block[n : 2 * n, 2 * n :] = dflux, flux
    end = np.r_[law.preparation, np.zeros(n + m)] @ expm(
        law.clock.boundaries[-1] * block
    )
    return end[2 * n :] + end[n : 2 * n] @ law.terminal


def _forward_mean(law):
    n, m = law.terminal.shape
    transfer = expm(law.clock.boundaries[-1] * law.backward_block(0))
    return law.preparation @ (transfer[:n, :n] @ law.terminal + transfer[:n, n : n + m])


def stationary_limit(rates, gas, p0):
    """Compare fixed-preparation long-horizon responses to perturbations of exact steady fluxes."""

    def flux(r):
        value = solve_four_state(r, gas, result_id="kinetics.transient.limit")
        return np.array(
            [
                float(v.fraction)
                for v in (
                    value.carboxylation_events_per_site_s,
                    value.oxygenation_events_per_site_s,
                )
            ]
        )

    h = Decimal("0.00001")
    expected = np.stack(
        [
            (
                flux(replace(rates, **{k: getattr(rates, k) * h.exp()}))
                - flux(replace(rates, **{k: getattr(rates, k) * (-h).exp()}))
            )
            / (2 * float(h))
            for k in PARAMETER_ORDER
        ],
        axis=1,
    )
    rows = []
    for t in (1000.0, 10000.0):
        law = four_state_reference(rates, gas, t, p0)
        slope = (
            np.stack([forward_sensitivity(law, i)[:2] for i in range(8)], axis=1) / t
        )
        rows.append(
            {
                "clock_s": t,
                "flux_error": (_forward_mean(law)[:2] / t - flux(rates)).tolist(),
                "derivative_error": (slope - expected).tolist(),
            }
        )
    if (
        max(np.max(np.abs(rows[-1][k])) for k in ("flux_error", "derivative_error"))
        > 0.0005
    ):
        raise ArithmeticError(
            "long-time fixed-preparation limit differs from the stationary flux or derivative"
        )
    return {
        "stationary_flux": flux(rates).tolist(),
        "stationary_log_rate_derivative": expected.tolist(),
        "step": str(h),
        "finite_time_checks": rows,
        "absolute_limit_allowance": 0.0005,
    }


def conditional_point(rates, gas, horizon, p0, *, log_rate_covariance=None):
    law = four_state_reference(rates, gas, horizon, p0)
    stationary = solve_four_state(rates, gas, result_id="kinetics.transient.stationary")
    assessment = assess_four_state(
        stationary, assessment_id="kinetics.transient.reference"
    )
    if not all(passed for _, passed in assessment.checks):
        raise ArithmeticError("original exact stationary kinetic assessment failed")
    sol = solve_jump_backward(law)
    scores = np.eye(8)[None] * (law.rates > 0)[:, :, None]
    certified = marked_enclosure(law, scores, 1e-10)
    gram, exposure = certified.gram, certified.exposure
    m = len(REWARDS.names)
    enclosure = certified.blocks(m)
    nulls = constant_path_nulls(law, scores, certified.structural_zero)
    radius = certified.gram_error
    panel = panel_admissibility(gram[:m,:m], gram[:m,m:], units=np.ones(m),
        cost=gram[m:,m:], covariance_error=radius[:m,:m], response_error=radius[:m,m:],
        cost_error=radius[m:,m:], observable_nulls=nulls[0], score_nulls=nulls[1], joint_nulls=nulls[2])
    independent = np.column_stack([forward_sensitivity(law, i) for i in range(8)])
    forward_mean, total_covariance = forward_reward_moments(law)
    if not np.allclose(
        sol.mean, forward_mean, atol=1e-10, rtol=1e-8
    ) or not np.allclose(
        sol.preparation_covariance + gram[:m, :m],
        total_covariance,
        atol=1e-10,
        rtol=1e-8,
    ):
        raise ArithmeticError(
            "independent forward moment transport conflicts with the backward decomposition"
        )
    finite = []
    for h in (0.001, 0.0005):
        columns = []
        for k in range(8):
            delta = np.eye(8)[k] * h
            means = [
                _forward_mean(replace(law, rates=law.rates * np.exp(sign * delta)))
                for sign in (-1, 1)
            ]
            columns.append((means[1] - means[0]) / (2 * h))
        finite.append(
            {
                "log_rate_step": h,
                "central_difference": np.stack(columns, axis=1).tolist(),
            }
        )
    extrapolated = (
        4 * np.asarray(finite[1]["central_difference"])
        - np.asarray(finite[0]["central_difference"])
    ) / 3
    if not np.allclose(independent, extrapolated, rtol=1e-8, atol=1e-10):
        raise ArithmeticError(
            "refined finite interventions disagree with the fixed-preparation sensitivity"
        )
    discrepancy = np.max(np.abs(gram[:m, m:] - independent))
    if not np.allclose(gram[:m, m:], independent, rtol=1e-8, atol=1e-10):
        raise ArithmeticError(
            "fixed-preparation forward sensitivity conflicts with backward bracket"
        )
    elasticities = {
        (v.endpoint, v.parameter): float(v.elasticity.fraction)
        for v in stationary.sensitivities
    }
    jacobian = np.array(
        [[elasticities[e, k] for k in PARAMETER_ORDER] for e in ENDPOINT_ORDER]
    )
    pcov = (
        None
        if log_rate_covariance is None
        else covariance(log_rate_covariance, len(PARAMETER_ORDER))
    )
    if pcov is not None and any(not getattr(rates, k) for k in PARAMETER_ORDER):
        raise ValueError(
            "joint log-rate covariance requires strictly positive parameters"
        )
    return {
        "rate_source": rates.to_document(),
        "gas_source": gas.to_document(),
        "conversion": "original decimal to float64",
        "stationary": stationary.to_document(),
        "stationary_assessment": assessment.to_document(),
        "clock_s": horizon,
        "states": list(STATE_ORDER),
        "preparation": list(p0),
        "rewards": list(REWARDS.names),
        "reward_units": list(REWARDS.units),
        "directions": list(PARAMETER_ORDER),
        "mean": sol.mean.tolist(),
        "C0": sol.preparation_covariance.tolist(),
        "Cd": gram[:m, :m].tolist(),
        "R": gram[:m, m:].tolist(),
        "I": gram[m:, m:].tolist(),
        "supported": (exposure > 0).tolist(),
        "expected_exposure": exposure.tolist(),
        "forward_response": independent.tolist(),
        "maximum_discrepancy": float(discrepancy),
        "forward_mean": forward_mean.tolist(),
        "forward_covariance": total_covariance.tolist(),
        "finite_interventions": finite,
        "positive_exposure_score_rank": int((exposure > 0).sum()),
        "reward_response_rank": int(np.linalg.matrix_rank(independent, tol=1e-10)),
        "rank_absolute_threshold": 1e-10,
        "quadrature_error": None,
        "numerical_enclosure": enclosure,
        "finite_panel": {"status": panel.status, "reason": panel.reason, "rank": panel.rank,
                         "restricted_cost": None if panel.restricted_cost is None else panel.restricted_cost.tolist(),
                         "cost_interval": None if panel.cost_interval is None else [a.tolist() for a in panel.cost_interval],
                         "null_identities": [[[str(x) for x in row] for row in group] for group in nulls]},
        "endpoint_order": list(ENDPOINT_ORDER),
        "log_endpoint_covariance": None
        if pcov is None
        else (jacobian @ pcov @ jacobian.T).tolist(),
        "covariance_scope": "unavailable"
        if pcov is None
        else "local delta method on supplied joint log-rate law",
        "model_scope": stationary.model_scope,
        "independent_biological_units": 0,
    }
