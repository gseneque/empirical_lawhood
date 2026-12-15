# SPDX-License-Identifier: MPL-2.0
"""Prefix projections. A separate, optional measurement follows HOLD frames."""

from decimal import Decimal as D
from functools import lru_cache
import numpy as np
from scipy.integrate import quad
from ..matrix_factor_lifetime.science import measure_sector, causal_observations
from ..matrix_factor_lifetime.scalar_assessment import independent_scalar_closure_ratio
from ..matrix_factor_lifetime.records import FactorEventSpec
from ..matrix_history_analysis.algebra import coords, operator, BASIS
from .dynamics import B, RECEIVERS, HS, V, XX
from .design import rng, coordinate

FIXED = np.array([V, np.zeros_like(V), -XX]) / np.sqrt(2)
O = np.linalg.qr(rng(0, "rotate").normal(size=(48, 48)))[0]
GENERIC = np.linalg.qr(rng(0, "generic").normal(size=(48, 2)))[0]
LIFT = coords(RECEIVERS)
NAMES = (
    "Scalar",
    "Factor",
    "S",
    "V",
    "History",
    "Generic",
    "Rotated",
    "Fixed",
    "Full",
    "Sgap",
    "Vgap",
    "Cross",
    "Within",
    "Both",
)
H = (16, 64, 128)


def hs_coords(a):
    return np.einsum("iab,...ab->...i", HS.conj(), a).real.reshape(-1)


def comm(a, b):
    return a @ b - b @ a


def projection(y):
    return LIFT @ operator(y) @ LIFT[0]


def gradient(y):
    # Cyclic trace in <w, [d,[Y,b]]+[Y,[d,b]]>.
    w = RECEIVERS[:, None]
    return comm(comm(y, B), w) + comm(comm(y, w), B)


def derivative(y, p):
    cy = comm(y[:, None], BASIS)
    cp = comm(p[:, None], BASIS)
    v = np.einsum("aibc,ajbc->ij", cy.conj(), cp).real
    return v + v.T


def components(a, p):
    q = np.eye(15) - p
    return np.stack(
        [LIFT @ m @ LIFT[0] for m in (p @ a @ q + q @ a @ p, p @ a @ p + q @ a @ q)]
    )


@lru_cache
def integrals(ticks):
    t = ticks / 1000

    def x(u):
        def step(s):
            return s + np.expm1(-s) if s > 0 else 0

        return step(u) - step(u - 0.016)

    return np.array(
        [
            quad(
                lambda u: np.exp(u - t) * x(u) * u**k,
                0,
                t,
                points=[0.016],
                epsabs=1e-22,
            )[0]
            for k in range(2)
        ]
    )


J = np.array([integrals(t) for t in H])


@lru_cache
def rule(n):
    return FactorEventSpec(
        "matrix.cc1.factor.v1",
        ("Y",),
        tuple(range(0, n * 16, 16)),
        D(".001"),
        0,
        32,
        D(".05"),
        D(".05"),
        D(15),
        D(15),
        D(30),
        D("1e-10"),
        D("1e-20"),
        D(".5"),
    )


def frames(fields):
    spec = rule(len(fields))
    measured = {
        t: measure_sector(y, spec) for t, y in zip(spec.lattice, fields, strict=True)
    }
    obs, _ = causal_observations(spec, measured)
    flags = np.array(
        [
            [
                bool(o.identifiable),
                bool(o.raw_admitted),
                bool(o.causal_admitted),
                o.alignment_ambiguous,
            ]
            for o in obs
        ]
    )
    metrics = np.array(
        [
            [
                float(getattr(o, k) or 0)
                for k in (
                    "associative_leakage",
                    "lie_leakage",
                    "factor_fit_angle_degrees",
                    "adjacent_angle_degrees",
                    "origin_angle_degrees",
                )
            ]
            for o in obs
        ]
    )
    return list(measured.values()), flags, metrics


def observe(lattice):
    x, p = lattice[-1, 0]
    y = x[1]
    ys = lattice[:, 0, 0, 1]
    measured, flags, metrics = frames(ys)
    m = measured[-1]
    scalar = np.array(
        [
            float(
                independent_scalar_closure_ratio(a, coordinate().couplings(16 * j)[1])
            )
            for j, a in enumerate(ys)
        ]
    )
    g = np.stack([hs_coords(z) for z in gradient(y)])
    py = hs_coords(p[1])
    l = projection(y)
    velocity = g @ py
    split = components(derivative(y, p[1]), m.projector)
    if not np.allclose(split.sum(0), velocity, atol=1e-11, rtol=0):
        raise ArithmeticError("lost part of the operator derivative")
    # The static columns cannot observe causal flags or adjacent frame angles.
    sc = np.array([scalar[-1], float(scalar[-1] <= 0.30)])
    factor = np.r_[
        sc,
        m.spectrum,
        m.projector[np.triu_indices(15)] * m.identifiable,
        metrics[-1, :3],
        flags[-1, :2],
    ]
    s = np.r_[factor, hs_coords(x), l]
    extra = [
        velocity,
        (l - projection(ys[-2])) / 0.016,
        py @ GENERIC,
        g @ O.T @ py,
        [hs_coords(FIXED) @ py],
        hs_coords(p),
        [],
        velocity,
        *split,
        split.ravel(),
    ]
    views = [sc, factor, s, *[np.r_[s, z] for z in extra]]
    return dict(zip(NAMES, views, strict=True)) | dict(
        flags=flags,
        metrics=metrics,
        closure=scalar,
        grad=g,
        position=l,
        velocity=velocity,
        projector=m.projector,
        overlap=g @ GENERIC,
        components=split,
        identified=m.identifiable,
    )


def transport(p0, p1):
    eye = np.eye(15)
    u, s, vh = np.linalg.svd(p1 @ p0 + (eye - p1) @ (eye - p0))
    return u @ vh, float(s.min())


def moving(prefix, hold, endpoints):
    """Save cumulative eligibility and motion even for a lost optional chain."""
    result = np.zeros((3, 2))
    valid = np.ones(3, dtype=bool)
    diagnostics = []
    for k, ys in enumerate(hold.reshape(2, 8, 3, 4, 4)):
        measured, flags, _ = frames(np.concatenate((prefix, ys)))
        seq = measured[-9:]
        previous = seq[0]
        chain = np.eye(15)
        usable = bool(flags[-9, 2] and not flags[-9, 3])
        census = []
        for j, m in enumerate(seq[1:]):
            trans, overlap = transport(previous.projector, m.projector)
            chain = trans @ chain
            flag = flags[j - 8]
            usable &= bool(flag[2] and not flag[3] and overlap >= 0.5)
            census.append([*flag, overlap, usable])
            previous = m
            if j in (0, 3, 7):
                idx = (0, 3, 7).index(j)
                valid[idx] &= usable
                d = endpoints[k, 0, idx + 1] - endpoints[k, 2, idx + 1]
                result[idx] += (2 * k - 1) * LIFT @ chain.T @ coords(d) / 2
        diagnostics.append(census)
    result[~valid] = 0
    return result, valid, np.array(diagnostics)
