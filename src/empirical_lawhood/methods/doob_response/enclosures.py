# SPDX-License-Identifier: MPL-2.0
"""Outward arithmetic for finite-state marked moments of the supplied binary operands."""

from dataclasses import dataclass
from itertools import combinations
from threading import RLock

import numpy as np
from flint import arb, arb_mat, ctx, fmpq

# FLINT's precision context is process-wide.
precision_lock = RLock()


def ball(x):
    return arb(fmpq(*float(x).as_integer_ratio()))


def upper(x):
    if x.is_zero():
        return 0.0
    value = float(np.nextafter(float(x.abs_upper()), np.inf))
    if not np.isfinite(value):
        raise ArithmeticError("unresolved interval precision")
    return value


def binary_enclosure(values):
    values = np.asarray(values, dtype=object)
    point = np.empty(values.shape)
    error = np.empty(values.shape)
    for at, value in np.ndenumerate(values):
        if not value.is_finite():
            raise ArithmeticError("unresolved interval propagation")
        point[at] = float(value.mid())
        error[at] = upper(value - ball(point[at]))
    return point, error


def frobenius_bound(error):
    return upper(sum((ball(v) ** 2 for v in np.asarray(error).flat), arb(0)).sqrt())


@dataclass(frozen=True)
class MarkedEnclosure:
    gram: np.ndarray
    gram_error: np.ndarray
    exposure: np.ndarray
    exposure_error: np.ndarray
    structural_zero: np.ndarray

    def blocks(self, rewards):
        radii = {}
        for name, block in (("Cd", self.gram_error[:rewards, :rewards]),
                            ("R", self.gram_error[:rewards, rewards:]),
                            ("I", self.gram_error[rewards:, rewards:])):
            radii[name] = {"entrywise_radius": block.tolist(),
                           "spectral_upper": frobenius_bound(block)}
        return {"method": "192-bit Arb conditional marked moments and integrated occupations",
                "coordinates": "supplied binary64 units", "blocks": radii,
                "exposure_radius": self.exposure_error.tolist(),
                "exposure_structural_zero": self.structural_zero.tolist(),
                "sampling_uncertainty": None, "finite_step_uncertainty": None}


def _segment(law, scores, k):
    n, m = law.terminal.shape
    edges = list(zip(*law.endpoints))
    rates = [ball(x) for x in law.rates[k]]
    q = arb_mat(n, n)
    for (i, j), rate in zip(edges, rates):
        if i != j:
            q[i, j] += rate
            q[i, i] -= rate
    inc = np.vectorize(ball, otypes=[object])(np.column_stack((law.increments[k], scores[k])))
    drift = np.vectorize(ball, otypes=[object])(np.column_stack((
        law.residence[k], np.zeros((n, scores.shape[-1])))))
    for e, (i, _) in enumerate(edges):
        drift[i, m:] -= rates[e] * inc[e, m:]
    dt = ball(law.clock.boundaries[k + 1]) - ball(law.clock.boundaries[k])
    return q, edges, rates, drift, inc, dt


def _occupations(segments, preparation):
    n = len(preparation)
    p = arb_mat([preparation])
    parts = []
    for q, edges, rates, _, _, dt in segments:
        operator = arb_mat(2*n, 2*n)
        for i in range(n):
            operator[i, n+i] = 1
            for j in range(n):
                operator[i, j] = q[i, j]
        start = arb_mat([[p[0, i] for i in range(n)] + [0]*n])
        transported = start * (dt * operator).exp()
        parts.append([rate * transported[0, n+i] for (i, _), rate in zip(edges, rates)])
        p = arb_mat([[transported[0, i] for i in range(n)]])
    return parts


def _conditional_variance(segments, terminal, cols, preparation):
    """Compose conditional means and variances backwards, centering at each cut."""
    n = len(preparation)
    means = [sum((terminal[i, c] for c in cols), arb(0)) for i in range(n)]
    variances = [arb(0)] * n
    for q, edges, rates, drift, inc, dt in reversed(segments):
        operator = arb_mat(3*n, 3*n)
        for i in range(n):
            for j in range(n):
                operator[i, j] = operator[n+i, n+j] = operator[2*n+i, 2*n+j] = q[i, j]
            r = sum((drift[i, c] for c in cols), arb(0))
            operator[i, n+i] = r
            operator[n+i, 2*n+i] = 2*r
        for e, (i, j) in enumerate(edges):
            d = sum((inc[e, c] for c in cols), arb(0))
            operator[i, n+j] += rates[e]*d
            operator[n+i, 2*n+j] += 2*rates[e]*d
            operator[i, 2*n+j] += rates[e]*d*d
        transfer = (dt*operator).exp()
        offset = means[0]
        g = [x - offset for x in means]
        local = [sum(transfer[i,j]*g[j] + transfer[i,n+j] for j in range(n)) for i in range(n)]
        variances = [sum(transfer[i,j]*(variances[j]+(g[j]-local[i])*(g[j]-local[i]))
                         + 2*transfer[i,n+j]*(g[j]-local[i]) + transfer[i,2*n+j]
                         for j in range(n)) for i in range(n)]
        means = [x+offset for x in local]
    return sum(p*v for p, v in zip(preparation, variances))


def marked_enclosure(law, scores, tolerance):
    scores = np.asarray(scores, dtype=float)
    if (scores.ndim != 3 or scores.shape[:2] != law.rates.shape
            or not np.isfinite(scores).all() or not 0 < tolerance < 1):
        raise ValueError("invalid marked score axes or error allowance")
    n, m = law.terminal.shape
    width = m + scores.shape[-1]
    with precision_lock, ctx.workprec(192):
        segments = [_segment(law, scores, k) for k in range(len(law.rates))]
        preparation = [ball(x) for x in law.preparation]
        term = np.vectorize(ball, otypes=[object])(np.column_stack((law.terminal, np.zeros((n, width-m)))))
        term -= term[0].copy()
        parts = _occupations(segments, preparation)
        ev = list(map(sum, zip(*parts)))
        # Reachability proves exact zeros, including edges with an occupied source only in later segments.
        reachable = set(np.flatnonzero(law.preparation))
        zero = np.ones(len(ev), dtype=bool)
        for _, edges, rates, *_ in segments:
            for _ in range(n):
                reachable.update(j for (i, j), r in zip(edges, rates) if i in reachable and r > 0)
            for e, ((i, _), r) in enumerate(zip(edges, rates)):
                if i in reachable and r > 0:
                    zero[e] = False
        for e in np.flatnonzero(zero):
            if not ev[e].contains(0):
                raise ArithmeticError("structural exposure conflicts with occupation")
            ev[e] = arb(0)
        gram = np.empty((width, width), dtype=object)
        for i in range(width):
            gram[i,i] = _conditional_variance(segments, term, (i,), preparation)
        for i, j in combinations(range(width), 2):
            if i >= m:
                continue
            combined = _conditional_variance(segments, term, (i,j), preparation)
            gram[i,j] = gram[j,i] = (combined-gram[i,i]-gram[j,j])/2
        for i in range(m, width):
            for j in range(i, width):
                gram[i,j] = gram[j,i] = sum(
                    weight * ball(scores[k,e,i-m]) * ball(scores[k,e,j-m])
                    for k, part in enumerate(parts) for e, weight in enumerate(part))
        g, ge = binary_enclosure(gram)
        e, ee = binary_enclosure(ev)
        if (frobenius_bound(ge) > tolerance or frobenius_bound(ee) > tolerance
                or np.any((e <= ee) & ~zero)):
            raise ArithmeticError("marked moment or exposure precision unresolved at the requested allowance")
    return MarkedEnclosure(g, ge, e, ee, zero)


def constant_path_nulls(law, scores, zero):
    """Exact identities from reachable jump increments and differences of residence rewards."""
    from .panel import null_basis, rational
    if len(law.rates) != 1 or np.any(law.terminal):
        raise ValueError("this structural certificate requires one constant segment and zero endpoints")
    n, m = law.terminal.shape
    src, dst = law.endpoints
    active = ~np.asarray(zero)
    reachable = sorted(set(np.flatnonzero(law.preparation)) | set(dst[active]))
    inc = np.column_stack((law.increments[0], scores[0]))
    drift = np.array([[rational(x) for x in row] for row in np.column_stack((
        law.residence[0], np.zeros((n,scores.shape[-1]))))],dtype=object)
    for e in np.flatnonzero(active):
        for j,s in enumerate(scores[0,e]):
            drift[src[e],m+j] -= rational(law.rates[0,e])*rational(s)
    design = np.vstack((inc[active],drift[reachable]-drift[reachable[0]]))
    return (null_basis(design[:,:m]), null_basis(design[:,m:]), null_basis(design))
