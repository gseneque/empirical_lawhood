# SPDX-License-Identifier: MPL-2.0
"""An action is a calibrated vector in the primary HS frame. -1 means decline."""

import numpy as np
from .features import FIXED, hs_coords, J
from .design import rng
from .dynamics import HS

ARMS = ("Directed", "Reversed", "Fixed", "Generic", "Orthogonal", "None")
FLOOR = 1e-10
GAIN = 8e-8
LIMIT = 4e-8


def menu(g, sign, root):
    b, r = g
    z = rng(root, "impulse").normal(size=48)
    z /= np.linalg.norm(z)
    u = r.copy()
    nb = np.linalg.norm(b)
    if nb > FLOOR:
        u -= b * (b @ r) / (b @ b)
    _, s, vh = np.linalg.svd(g, full_matrices=False)
    basis = vh[s > FLOOR]
    orth = z - basis.T @ (basis @ z)
    norms = np.array([nb, np.linalg.norm(u), np.linalg.norm(orth), *s])
    ok = np.array(
        [norms[1] > FLOOR] * 2 + [True, True, norms[2] > FLOOR, True], dtype=bool
    )
    u /= max(norms[1], FLOOR)
    orth /= max(norms[2], FLOOR)
    vectors = sign * np.array([-u, u, hs_coords(FIXED), z, orth, np.zeros(48)])
    vectors[~ok] = 0
    return vectors, ok, norms


def matrices(vectors):
    return np.einsum("hjk,...ah->...ajk", HS, vectors.reshape(-1, 3, 16))


def delta(vectors, g):
    return -0.06 * J[1, 1] * (vectors @ g.T)


def choose(baseline, shift, ok, sign, m):
    distances = abs(sign * (baseline + shift[:, 1]) - m)
    choices = np.flatnonzero(ok & (distances <= LIMIT) & (abs(shift[:, 0]) <= LIMIT))
    return min(choices, key=lambda j: (distances[j], int(j != 5), j), default=-1)


def outcomes(panel, sign, m, ok, scale=1):
    # [root,grid,arm,panel,receiver]. Require both panels on both grids.
    diff = panel - panel[:, :, 5:6]
    safe = abs(diff[..., 0]) <= scale * LIMIT
    sigma = sign[:, None, None, None]
    tested = (safe & (sigma * diff[..., 1] >= scale * GAIN)).all((1, 3)) & ok
    served = (safe & (abs(sigma * panel[..., 1] - m) <= LIMIT)).all((1, 3)) & ok
    return tested, served
