# SPDX-License-Identifier: MPL-2.0
"""C2 development. Equal positions, opposite momenta and an identical control menu."""

import numpy as np
from . import dynamics as dy, features as ft, experiment, policy
from .design import fingerprint

RULES = ("static", "velocity", "analytical", "fixed", "sham", "reversed-reading")
VERSION = "cc1.matched.v1"


def issue(g, position, velocity, vectors, ok, scale):
    """Both the request and the menu are functions of static information alone."""
    target = float(-0.06 * ft.J[1, 0] * position[1])
    adjustment = float(-0.06 * ft.J[1, 1] * velocity[1])
    shifts = policy.delta(vectors, g)

    def decision(x):
        return policy.choose(target + x, shifts, ok, 1, target)

    choices = [
        decision(0),
        decision(scale * adjustment),
        decision(adjustment),
        2,
        decision(scale * adjustment),
        decision(-scale * adjustment),
    ]
    return target, adjustment, np.asarray(choices, dtype="<i8")


def start(root, amp, scale):
    if amp not in (1.0, 0.03) or not np.isfinite(scale):
        raise ValueError("unknown momentum regime or nonfinite fit")
    end = dy.prepare(root, 1)["lattice"][-1]
    y = end[0, 0, 1]
    g = np.stack([ft.hs_coords(z) for z in ft.gradient(y)])
    vectors, ok, _ = policy.menu(g, 1, root)
    if not ok.all():
        raise ValueError("degenerate preparation")
    # Signs share positions on each grid and the same physical impulse vectors.
    pair = np.stack([end.copy(), end.copy()])
    pair[:, :, 1] = 0
    direction = policy.matrices(vectors)[0]
    pair[0, :, 1, 1] = amp * direction
    pair[1, :, 1, 1] = -amp * direction
    findings = [
        issue(g, ft.projection(y), g @ ft.hs_coords(x[0, 1, 1]), vectors, ok, scale)
        for x in pair
    ]
    assert findings[0][0] == findings[1][0]
    return dict(
        pair=pair,
        assigned=root,
        amp=amp,
        vectors=vectors,
        ok=ok,
        scale=scale,
        request=findings[0][0],
        shifts=np.array([t[1] for t in findings]),
        choices=np.stack([t[2] for t in findings]),
    )


def evaluate(issued):
    root = int(issued["assigned"])
    if not np.array_equal(
        issued["pair"][0, :, 0], issued["pair"][1, :, 0]
    ) or not np.array_equal(issued["pair"][0, :, 1], -issued["pair"][1, :, 1]):
        raise ValueError("unmatched start")
    runs = []
    for pair in issued["pair"]:
        runs.append(
            experiment.execute(root, {"lattice": pair[None]}, dict(issued, sigma=1))
        )
    outcomes = {k: np.stack([r[0][k] for r in runs]) for k in runs[0][0]}
    if not np.array_equal(*outcomes["cstream"]):
        raise ValueError("noise unpaired")
    panel = outcomes["c"].reshape(2, 2, 6, 2, 2, 2).mean(4)
    _, served = policy.outcomes(
        panel, np.ones(2), float(issued["request"]), issued["ok"]
    )
    choices = issued["choices"]
    service = (choices >= 0) & np.take_along_axis(served, choices, axis=1)
    return dict(
        outcomes,
        panels=panel,
        winners=served,
        service=service,
        steps=sum(n for _, n in runs) + 768,
        issued=fingerprint(**issued),
    )


def calibrate(pairs):
    # Fit one response slope on the two unforced outcomes of each training pair.
    observed = np.array(
        [
            (y["panels"][0, 0, 5, :, 1].mean() - y["panels"][1, 0, 5, :, 1].mean()) / 2
            for _, y in pairs
        ]
    )
    predicted = np.array([x["shifts"][0] for x, _ in pairs])
    if len(observed) < 2 or not predicted @ predicted > 0:
        raise ValueError("missing training pairs")
    return float((predicted @ observed) / (predicted @ predicted))
