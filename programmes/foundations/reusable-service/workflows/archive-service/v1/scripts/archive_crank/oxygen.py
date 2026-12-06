# SPDX-License-Identifier: CC-BY-4.0
"""Finite-horizon assay-design control under the published four-state counterexample."""
from dataclasses import replace
from decimal import Decimal as D
from fractions import Fraction
import json

import numpy as np
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_model import DissolvedGasQuery, FourStateRates
from empirical_lawhood.methods.doob_response.jump import (
    Edge, JumpReference, propagate_jump_reference, solve_jump_backward, supported_log_scores,
)
from empirical_lawhood.methods.doob_response.operands import Clock, RewardPanel


def assay_control(ctx):
    source = json.loads(ctx.file("oxygen_summary").read_bytes())["model_cases"]
    p = ctx.p
    query = DissolvedGasQuery(D(str(p["co2_uM"])), D(str(p["oxygen_uM"])))
    horizon = p["horizon_s"]
    names = ("E0", "E*", "EC", "EO")
    transitions = [(0,1,"activate"), (1,0,"relax"), (1,2,"bind-C"), (2,1,"release-C"),
                   (2,0,"product-C"), (1,3,"bind-O"), (3,1,"release-O"), (3,0,"product-O")]
    edges = tuple(Edge(label, names[i], names[j], label) for i,j,label in transitions)
    reward = np.zeros((1,8,2))
    reward[0,4,0] = reward[0,7,1] = 1
    results = []
    for original, gain, release in zip(source, (D(1),D("1.1"),D("1.1")), (D(1),D(".5"),D(2)), strict=True):
        # These are the single_edit_frontier.oxygen_challenge parameterisations, not fitted sample rates.
        a, o = D("3.2")*gain, D(".005")*gain
        c = D(238)*o
        rates = FourStateRates(a, D("6.6")*c-a, c, a, a, o, a, a*release)
        exact = ctx.call("four_state", rates, query, result_id="check.archive-crank.r1b")
        if exact.intrinsic.specificity.fraction != Fraction(original["recovered_specificity"]):
            raise ValueError("Stationary reference disagrees with the archived mechanism")
        rates_array = np.array([[a,rates.b,c*query.co2_um,a,a,o*query.o2_um,a,rates.r_o]], dtype=float)
        initial = np.array([float(v.fraction) for v in exact.populations])
        law = JumpReference(Clock((0,horizon),"s"), names, edges, RewardPanel(("C","O"),("events/site",)*2),
                            rates_array, np.zeros((1,4,2)), reward, np.zeros((4,2)), initial)
        backward = solve_jump_backward(law)
        forward = propagate_jump_reference(law)
        derivative = np.zeros((1,8,1))
        derivative[0,7,0] = rates_array[0,7]
        scores = supported_log_scores(rates_array, derivative)
        gram, exposure, radius = ctx.call("doob", backward, scores, tolerance=p["response_tolerance"] / 10)
        step = p["log_rate_step"]
        delta = []
        for h in (-step,step):
            shifted = rates_array.copy()
            shifted[0,7] *= np.exp(h)
            delta.append(solve_jump_backward(replace(law,rates=shifted)).mean)
        finite = (delta[1]-delta[0])/(2*step)
        response = gram[:2,2]
        if max(abs(finite-response))+radius > p["response_tolerance"]:
            raise ArithmeticError("Outside the frozen fixed-preparation derivative tolerance")
        # Conditional consequence of a productive mark. Compare one pooled product channel to resolved C/O.
        # Integrate the intensity-weighted within-channel squared loss at fixed time.
        losses = []
        for order in (p["quadrature_order"], 2*p["quadrature_order"]):
            nodes, weights = np.polynomial.legendre.leggauss(order)
            total = 0.0
            for node, weight in zip(nodes,weights,strict=True):
                t = (node+1)*horizon/2
                occupied = forward.at(t)[[2,3]]
                intensity = (occupied * rates_array[0,[4,7]])[:,None]
                consequence = backward.consequences(0,t)[[4,7],1:2]
                # empirical_residual normalises by row count. Two edges form this exact finite measure.
                total += weight * horizon * ctx.call("marked", np.array([0,0]), intensity, consequence)
            losses.append(total)
        if abs(losses[0]-losses[1]) > p["response_tolerance"]:
            raise ArithmeticError("Unresolved marked-consequence quadrature")
        stationary = np.array([float(exact.carboxylation_events_per_site_s.fraction),
                               float(exact.oxygenation_events_per_site_s.fraction)])
        if not np.allclose(backward.mean, stationary*horizon, rtol=0, atol=p["response_tolerance"]):
            raise ArithmeticError("Finite-horizon means do not recover the stationary flux")
        results.append(dict(mechanism=original["material"], mean_product_counts=backward.mean.tolist(),
                            dcounts_dlog_rO_fixed_preparation=response.tolist(), enclosure_radius=float(radius),
                            independent_finite_difference=finite.tolist(), product_edge_exposures=exposure.tolist(),
                            pooled_oxygen_consequence_loss=losses[-1], conditional_model_only=True))
    return results
