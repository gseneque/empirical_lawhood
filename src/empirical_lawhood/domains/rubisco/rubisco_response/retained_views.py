# SPDX-License-Identifier: MPL-2.0
"""Cutoff-specific access and static, timed or endpoint receivers for admitted sources."""

from dataclasses import dataclass
from math import isfinite, log

import numpy as np


# The names explicitly separate the higher-resolution adjudicator from every candidate.
FEATURES = (
    ("genotype", "context", "phi"),
    ("velocity", "local_geometry"),
    ("mg_coordination", "ligand", "carbamate", "protonation", "hydration"),
    ("ssu_interface",),
    ("prior_marks", "dwell", "recursive_history"),
    ("independent_reference",),
)


@dataclass(frozen=True)
class AvailableField:
    value: object
    available_at: float | None
    parent: object


def retained_view(level, fields, *, cutoff, admission, purpose, timed, reference=False):
    if (
        type(level) is not int
        or level not in range(6)
        or (level == 5 and not reference)
    ):
        raise PermissionError(
            "reference fields require a separately selected adjudicator"
        )
    if not isfinite(cutoff):
        raise ValueError("finite issue clock required")
    result, missing = {}, {}
    for group in FEATURES[: level + 1]:
        for name in group:
            entry = fields.get(name)
            if entry is None:
                missing[name] = "MISSING_OPERAND"
                continue
            admission.admit(entry.parent, use=purpose, stage="evaluate")
            if (
                timed
                and purpose
                in {"source-structure", "source-assay", "secondary-interface"}
            ) or (
                entry.available_at is None
                and (
                    timed
                    or name in {"velocity", "prior_marks", "dwell", "recursive_history"}
                )
            ):
                missing[name] = "MISSING_PHYSICAL_CLOCK"
            elif entry.available_at is not None and (
                not isfinite(entry.available_at) or entry.available_at > cutoff
            ):
                missing[name] = "UNAVAILABLE_AT_ISSUE"
            else:
                result[name] = entry.value
    return result, missing


def formation_coordinate(coordinates, c3, h3, kcx_oxygen):
    """Value and unit gradient of the specified unwrapped C3-H3/KCX-O coordinate."""
    x = np.asarray(coordinates, dtype=float)
    roles = (c3, h3, kcx_oxygen)
    if (
        x.ndim != 2
        or x.shape[1] != 3
        or not np.isfinite(x).all()
        or len(set(roles)) != 3
        or any(type(i) is not int or not 0 <= i < len(x) for i in roles)
    ):
        raise ValueError(
            "three distinct mapped atoms in a common coordinate operator are required"
        )
    c, o = x[c3] - x[h3], x[kcx_oxygen] - x[h3]
    dc, do = np.linalg.norm(c), np.linalg.norm(o)
    if min(dc, do) == 0:
        raise ValueError("formation coordinate has a singular gradient")
    g = np.zeros_like(x)
    g[c3], g[kcx_oxygen] = c / dc, -o / do
    g[h3] = -g[c3] - g[kcx_oxygen]
    return float(dc - do), g / np.linalg.norm(g)


def projected_force(gradient, fixed_direction):
    g, u = map(lambda z: np.asarray(z, dtype=float), (gradient, fixed_direction))
    if (
        g.shape != u.shape
        or not np.isfinite(g).all()
        or not np.isfinite(u).all()
        or not np.isclose(np.linalg.norm(u), 1, rtol=0, atol=1e-12)
    ):
        raise ValueError(
            "force projection requires the original unit direction and aligned finite gradient"
        )
    return -float(np.sum(g * u))


def static_force_block(energy, gradient, point, h):
    x = np.asarray(point, dtype=float)
    if (
        x.ndim != 1
        or not len(x)
        or not np.isfinite(x).all()
        or not np.isfinite(h)
        or h <= 0
    ):
        raise ValueError("finite static coordinate and positive displacement required")
    shifts = h * np.eye(len(x))
    slopes = np.array([(energy(x + s) - energy(x - s)) / (2 * h) for s in shifts])
    hessian = np.column_stack(
        [(gradient(x + s) - gradient(x - s)) / (2 * h) for s in shifts]
    )
    if (
        hessian.shape != (len(x), len(x))
        or not np.isfinite(hessian).all()
        or not np.isfinite(slopes).all()
    ):
        raise ValueError("invalid paired static force/energy return")
    return slopes, hessian, -hessian


def timed_marks(times, values, *, enter, exit, dwell, refractory, resolution):
    """Report when a crossing first becomes confirmable on the supplied physical clock."""
    t, y = np.asarray(times, dtype=float), tuple(values)
    if (
        t.ndim != 1
        or len(y) != len(t)
        or not len(t)
        or not np.isfinite(t).all()
        or not np.isfinite([enter, exit, dwell, refractory, resolution]).all()
        or not enter > exit
        or min(dwell, refractory) < 0
        or resolution <= 0
        or np.any(np.diff(t) <= 0)
        or any(v is not None and not isfinite(v) for v in y)
    ):
        raise ValueError("invalid physical event clock or hysteresis")
    confirmed, candidate, active, last = [], None, False, -np.inf
    gaps = []
    for i, (now, value) in enumerate(zip(t, y, strict=True)):
        if value is None or (i and now - t[i - 1] > resolution * (1 + 1e-12)):
            gaps.append(i)
            candidate, active = None, False
            if value is None:
                continue
        if value <= exit:
            candidate, active = None, False
        elif not active and now - last >= refractory:
            if candidate is None and value >= enter:
                candidate = now
            if candidate is not None and now - candidate >= dwell:
                confirmed.append(
                    {"crossing": float(candidate), "available": float(now)}
                )
                last, active, candidate = now, True, None
    return {
        "confirmed": confirmed,
        "ambiguous_or_gap_frames": gaps,
        "right_censored_candidate": None if candidate is None else float(candidate),
        "censor_time": float(t[-1]),
    }


def paired_endpoint(row):
    """Preserve the original independent assignment and any incomplete or incompatible arm."""
    result = {
        "unit": row["unit"],
        "context": row["context"],
        "reported": row["values"],
        "missing": list(row["missing"]),
    }
    fields = ("wt_turnover", "mutant_turnover", "wt_specificity", "mutant_specificity")
    if set(row["values"]) != set(fields):
        raise ValueError(
            "paired endpoint ledger requires all four cells, including missing entries"
        )
    if (
        result["missing"]
        or not row["compatible"]
        or any(v is None or v <= 0 or not isfinite(v) for v in row["values"].values())
    ):
        return {
            **result,
            "signed_log": None,
            "joint": None,
            "reason": "incomplete, censored or incompatible endpoints",
        }
    wt, mt, ws, ms = (row["values"][k] for k in fields)
    return {
        **result,
        "signed_log": [log(mt / wt), log(ms / ws)],
        "joint": mt > wt and ms >= ws,
        "reason": None,
    }
