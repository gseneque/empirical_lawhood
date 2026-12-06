# SPDX-License-Identifier: MPL-2.0
"""Validated, immutable numerical operands for small, finite response panels."""

from dataclasses import dataclass
from math import isfinite

import numpy as np


def array(value, shape):
    result = np.array(value, dtype=np.float64, copy=True)
    if result.shape != shape or not np.isfinite(result).all():
        raise ValueError(f"expected a finite float64 operand of shape {shape}")
    result.setflags(write=False)
    return result


def axis(values, *, allow_empty=False):
    labels = tuple(values)
    if (
        len(labels) > 256
        or (not allow_empty and not labels)
        or any(not isinstance(v, str) or not v.strip() for v in labels)
        or len(set(labels)) != len(labels)
    ):
        raise ValueError(
            "an axis needs distinct nonempty labels within the supported size"
        )
    return labels


def probability(value, n):
    p = array(value, (n,))
    if np.min(p) < 0 or abs(p.sum() - 1) > 1e-12:
        raise ValueError("preparation needs normalized nonnegative probabilities")
    return p


def covariance(value, n):
    matrix = array(value, (n, n))
    scale = max(np.linalg.norm(matrix, 2), np.finfo(float).tiny)
    if (
        np.linalg.norm(matrix - matrix.T, 2) > 1e-12 * scale
        or np.linalg.eigvalsh(matrix)[0] < -1e-12 * scale
    ):
        raise ValueError("covariance must be symmetric positive semidefinite")
    return matrix


@dataclass(frozen=True)
class Clock:
    boundaries: tuple[float, ...]
    unit: str

    def __post_init__(self):
        times = tuple(self.boundaries)
        if (
            not times
            or len(times) > 257
            or times[0] != 0
            or any(not isfinite(t) for t in times)
            or any(b <= a for a, b in zip(times, times[1:]))
            or not isinstance(self.unit, str)
            or not self.unit.strip()
        ):
            raise ValueError(
                "clock requires ordered finite breakpoints from zero and a unit"
            )
        object.__setattr__(self, "boundaries", times)

    def segment(self, time):
        if not isfinite(time) or not 0 <= time <= self.boundaries[-1]:
            raise ValueError("clock time outside the supplied reference")
        return min(
            int(np.searchsorted(self.boundaries, time, side="right")) - 1,
            len(self.boundaries) - 2,
        )


@dataclass(frozen=True)
class RewardPanel:
    names: tuple[str, ...]
    units: tuple[str, ...]

    def __post_init__(self):
        names, units = axis(self.names), tuple(self.units)
        if len(units) != len(names) or any(
            not isinstance(u, str) or not u.strip() for u in units
        ):
            raise ValueError("every reward needs a physical or dimensionless unit")
        object.__setattr__(self, "names", names)
        object.__setattr__(self, "units", units)
