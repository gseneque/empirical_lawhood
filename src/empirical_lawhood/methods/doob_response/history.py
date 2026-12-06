# SPDX-License-Identifier: MPL-2.0
"""Exact marked-history filtering on finite networks with interval survival."""

from dataclasses import dataclass
from math import ceil

import numpy as np
from scipy.linalg import expm

from .jump import JumpBackwardSolution
from .operands import probability


@dataclass(frozen=True)
class FilteredHistory:
    times: tuple[float, ...]
    marks: tuple[str, ...]
    pre_event_beliefs: np.ndarray
    pre_event_intensities: np.ndarray
    event_consequences: np.ndarray
    belief: np.ndarray
    conditional_accumulation: np.ndarray
    conditional_outcome: np.ndarray
    log_likelihood: float
    cutoff: float


def _operators(law, s, observed):
    """No-observed-mark generator, event matrices, and first reward moment operators."""
    n, m = law.terminal.shape
    killed = law.generator(s)
    event = {mark: np.zeros((n, n)) for mark in observed}
    weighted = {mark: np.zeros((m, n, n)) for mark in observed}
    hidden = np.array([np.diag(column) for column in law.residence[s].T])
    source, target = law.endpoints
    for e, (i, j) in enumerate(zip(source, target, strict=True)):
        mark, k = law.edges[e].mark, law.rates[s, e]
        if mark in event:
            killed[i, j] -= k
            event[mark][i, j] += k
            weighted[mark][:, i, j] += k * law.increments[s, e]
        else:
            hidden[:, i, j] += k * law.increments[s, e]
    # Each first moment is a row distribution over the current hidden state.
    block = np.kron(np.eye(m + 1), killed)
    for j in range(m):
        block[:n, (j + 1) * n : (j + 2) * n] = hidden[j]
    return block, event, weighted


def filter_marked_history(
    solution: JumpBackwardSolution, observed, events, cutoff, *, initial=None
):
    law = solution.law
    law.clock.segment(cutoff)
    observed = tuple(observed)
    if len(observed) != len(set(observed)) or not set(observed) <= {
        e.mark for e in law.edges
    }:
        raise ValueError("observation map contains an unknown or repeated mark")
    events = tuple(events)
    times = tuple(t for t, mark in events)
    if any(
        mark not in observed or not np.isfinite(t) or not 0 <= t <= cutoff
        for t, mark in events
    ) or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("future, simultaneous or unknown event in causal prefix")
    n, m = law.terminal.shape
    p = law.preparation if initial is None else probability(initial, n)
    rows = np.vstack((p, np.zeros((m, n))))
    loglike, previous = 0.0, 0.0
    beliefs, intensities, consequences = [], [], []
    operators = [_operators(law, s, observed) for s in range(len(law.rates))]

    def normalize(candidate):
        likelihood = float(candidate[0].sum())
        if not np.isfinite(likelihood) or likelihood <= 0:
            raise ValueError("impossible marked history under the reference")
        return candidate / likelihood, float(np.log(likelihood))

    for t, mark in (*events, (cutoff, None)):
        while previous < t:
            s = law.clock.segment(previous)
            right = min(t, law.clock.boundaries[s + 1])
            block = operators[s][0]
            dt = right - previous
            # Scale survival before underflow even for a long silent prefix.
            pieces = max(1, ceil(dt * max(0.0, -min(np.diag(block))) / 64.0))
            transition = expm(dt / pieces * block)
            for _ in range(pieces):
                rows, increment = normalize(
                    (rows.ravel() @ transition).reshape(m + 1, n)
                )
                loglike += increment
            previous = right
        if mark is None:
            break
        s = law.clock.segment(t)
        if s < 0:
            raise ValueError("zero-duration law cannot emit an observed mark")
        _, matrices, weighted = operators[s]
        event = matrices[mark]
        beliefs.append(rows[0].copy())
        intensities.append(
            [float((rows[0] @ matrices[label]).sum()) for label in observed]
        )
        future = solution.at(t)
        before = rows[1:].sum(axis=1) + rows[0] @ future
        updated = rows @ event
        updated[1:] += np.einsum("i,kij->kj", rows[0], weighted[mark])
        rows, increment = normalize(updated)
        loglike += increment
        consequences.append(rows[1:].sum(axis=1) + rows[0] @ future - before)
    past = rows[1:].sum(axis=1)
    return FilteredHistory(
        times,
        observed,
        np.asarray(beliefs).reshape(len(events), n),
        np.asarray(intensities).reshape(len(events), len(observed)),
        np.asarray(consequences).reshape(len(events), m),
        rows[0],
        past,
        past + rows[0] @ solution.at(cutoff),
        loglike,
        cutoff,
    )
