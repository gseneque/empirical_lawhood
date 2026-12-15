# SPDX-License-Identifier: MPL-2.0
"""Blinded planning and founder-level inference for the four rehearsal designs.

Pilot units are excluded from the final sample. Return an unresolved decision
instead of manufacturing precision from repeated assignments within a unit.
"""

from dataclasses import asdict, dataclass
from hashlib import sha256
from math import ceil, log, isfinite
from statistics import NormalDist
from scipy.stats import t
import numpy as np

from .contrasts import Bounds
from .feasibility import schedule, retention

# Freeze one family per independently released scientific question.
FAMILIES = {
    "continued": ("J", "D", "K", "sham_joint", "sham_current"),
    "exchange": (
        "history",
        "dictionary",
        "provision",
        "reply",
        "default0",
        "default1",
        "sham",
        "restore",
    ),
    "relay": (
        "Y1_S_X",
        "Y1_S_N",
        "Y1_B1_B0",
        "Y2_S_X",
        "Y2_S_N",
        "Y2_B1_B0",
        "first_gain",
        "discrimination",
        "retained",
        "recovered",
        "low",
        "high",
        "interaction",
        "discovery",
        "second_gain",
        "sham",
        "restore",
        "decoupled",
    ),
    "expiry": (
        "long",
        "interaction",
        "selectivity",
        "recovered",
        "rate",
        "swapped",
        "sham",
        "restore",
    ),
    "matched": ("velocity_static", "velocity_fixed"),
}
EQUIVALENT = ("sham", "restore", "sham_joint", "sham_current", "decoupled", "K")
DRAWS = 20_000
VERSION = "qualification-2026-12-16/v1"


@dataclass(frozen=True)
class Goal:
    difference: float
    width: float
    lower: float
    upper: float
    equivalence: bool = False


def goal(k, study=None):
    if k in EQUIVALENT:
        return Goal(0.10, 0.075, -1, 1, True)
    if study == "expiry" and k in (
        "long",
        "interaction",
        "recovered",
        "rate",
        "swapped",
    ):
        # Only half the long opportunities carry the higher risk. A useful
        # check can still miss one power window per four such opportunities.
        radius = 2 if k == "interaction" else 1
        return Goal(0.10, 0.075, -radius, radius)
    if k == "first_gain":
        return Goal(0.05, 0.0375, -0.75, 0.25)
    if k == "second_gain":
        return Goal(0.05, 0.0375, -1, 1)
    if k == "discrimination":
        return Goal(0.10, 0.075, -0.5, 0.5)
    radius = 2 if k in ("D", "interaction", "selectivity") else 1
    return Goal(0.2, 0.15, -radius, radius)


def protocol(study):
    keys = FAMILIES[study]
    return dict(
        version=VERSION,
        study=study,
        goals={k: asdict(goal(k, study)) for k in keys},
        alpha=0.05,
        draws=DRAWS,
        power=0.80,
        assurance=0.90,
        pilot={"continued": 32, "matched": 16}.get(study, 16),
        step=32 if study == "continued" else 2,
        pilot_in_final=False,
        stream=sha256(f"{VERSION}/{study}/paired".encode()).hexdigest(),
    )


def arrays(study, units):
    """Each tuple is (independent ID, stratum 0 or 1, full family of bounds)."""
    keys = FAMILIES[study]
    if (
        not units
        or len({i for i, _, _ in units}) != len(units)
        or any(side not in (0, 1) or set(row) != set(keys) for _, side, row in units)
    ):
        raise ValueError("unique IDs and full family required")
    units = sorted(units, key=lambda r: (r[1], str(r[0])))
    flags = np.array([s for _, s, _ in units])
    groups = [np.flatnonzero(flags == s) for s in (0, 1)]
    if len(groups[0]) != len(groups[1]):
        raise ValueError("unbalanced roster including losses")
    values = np.empty((len(units), len(keys), 2))
    for i, (_, _, row) in enumerate(units):
        for j, k in enumerate(keys):
            x = row[k]
            if (
                not isinstance(x, Bounds)
                or x.low < goal(k, study).lower
                or x.high > goal(k, study).upper
            ):
                raise ValueError("invalid founder endpoint")
            values[i, j] = x.low, x.high
    return groups, values


def masked(study, units):
    """Expose only pooled within-stratum dispersion, census and completeness."""
    if len(units) != protocol(study)["pilot"]:
        raise ValueError("one fixed disjoint planning census required")
    groups, v = arrays(study, units)
    valid = np.all(v[:, :, 0] == v[:, :, 1], axis=1)
    kept = [g[valid[g]] for g in groups]
    if min(map(len, kept)) < 4:
        raise ValueError("inadequate whole-unit pilot support")
    # Mean square pair difference divided by two is the unbiased variance.
    squares = []
    for g in kept:
        z = v[g, :, 0]
        squares.append(
            np.mean(
                [(z[i] - z[j]) ** 2 / 2 for i in range(len(g)) for j in range(i)],
                axis=0,
            )
        )
    sd = np.sqrt(np.mean(squares, axis=0))
    return dict(
        study=study,
        n=len(units),
        complete=list(map(len, kept)),
        sd=dict(zip(FAMILIES[study], sd.tolist(), strict=True)),
    )


def size(study, sd, p=0.95, *, inflation=1.25):
    """Small-sample planning widths with Bonferroni endpoints, rounded before allocation.

    These are conditional costs. Pilot dispersion uncertainty, loss assumptions
    and coverage must be checked separately. Never top up on outcomes.
    """
    plan = protocol(study)
    keys = FAMILIES[study]
    if (
        not 0 < p <= 1
        or not 1 <= inflation <= 5
        or set(sd) != set(keys)
        or any(not isfinite(x) or x < 0 for x in sd.values())
    ):
        raise ValueError("invalid planning input")
    tail = 0.025 / len(keys)
    z = NormalDist().inv_cdf(1 - tail)
    zpower = NormalDist().inv_cdf(0.80)
    # A zero-discordance bound concerns complete independent units only.
    guard = ceil(log(tail) / log(0.9)) if any(k in EQUIVALENT for k in keys) else 0
    by = {}
    for k in keys:
        g = goal(k, study)
        scale = max(0.5 * g.difference, inflation * sd[k])
        need = ceil(
            max((z * scale / g.width) ** 2, ((z + zpower) * scale / g.difference) ** 2)
        )
        need = max(16, need)
        while True:
            critical = float(t.isf(tail, need // 2 - 1))
            if (
                critical * scale <= g.width * need**0.5
                and (critical + zpower) * scale <= g.difference * need**0.5
            ):
                break
            need += 1
        by[k] = dict(
            observed_or_assumed=sd[k], scale=scale, required=need, critical=critical
        )
    needed = max(16, guard, max(x["required"] for x in by.values()))
    n = schedule(p, needed, assurance=0.90, step=plan["step"])
    return dict(
        study=study,
        sd_factor=inflation,
        p=p,
        adjusted_z=z,
        guard=guard,
        complete_required=needed,
        n=n,
        assurance=retention(n, p, needed),
        terms=by,
    )


def reassess(info, *, cap):
    """Apply once, to a masked pilot, before any confirmatory contact."""
    study = info["study"]
    census = protocol(study)["pilot"]
    if (
        info["n"] != census
        or len(info["complete"]) != 2
        or any(
            type(n) is not int or not 4 <= n <= census // 2 for n in info["complete"]
        )
    ):
        raise ValueError("incompatible pilot")
    p = min(0.95, min(info["complete"]) / (census / 2))
    estimate = size(study, info["sd"], p)
    reason = "within precision cap" if estimate["n"] <= cap else "exceeds precision cap"
    if p < 0.80:
        reason = "insufficient complete pilot units"
    return dict(
        estimate=estimate,
        reason=reason,
        allocated=estimate["n"] if reason == "within precision cap" else 0,
    )


def resample(study, units):
    """Matched limits use the same index stream for every endpoint and stratum."""
    groups, v = arrays(study, units)
    keys = FAMILIES[study]
    n = len(units)
    p = protocol(study)
    tail = 0.025 / len(keys)
    if min(map(len, groups)) < 8:
        return dict(
            supported=False,
            reason="fewer than eight independent units in a stratum",
            n=n,
        )
    valid = v[:, :, 0] == v[:, :, 1]
    observed = np.where(valid, v[:, :, 0], 0.0)
    rng = np.random.Generator(np.random.PCG64DXSM(int(p["stream"], 16)))
    trace = sha256()
    complete = []
    draws = []
    for start in range(0, DRAWS, 200):
        idx = [
            g[rng.integers(len(g), size=(min(200, DRAWS - start), len(g)))]
            for g in groups
        ]
        for ix in idx:
            trace.update(ix.astype("<u8").tobytes())
        draws.append(np.mean([v[i].mean(1) for i in idx], axis=0))
        means = []
        for i in idx:
            count = valid[i].sum(1)
            means.append(
                np.divide(
                    observed[i].sum(1),
                    count,
                    out=np.full(count.shape, np.nan),
                    where=count > 0,
                )
            )
        complete.append(np.mean(means, axis=0))
    all_draws = np.concatenate(draws)
    diagnostic = np.concatenate(complete)
    out = {}
    for j, k in enumerate(keys):
        g = goal(k, study)
        limits = v[:, j].mean(0)
        lo, hi = [
            float(np.quantile(all_draws[:, j, i], q, method="linear"))
            for i, q in enumerate((tail, 1 - tail))
        ]
        eligible = diagnostic[:, j]
        eligible = eligible[np.isfinite(eligible)]
        counts = [int(valid[i, j].sum()) for i in groups]
        diag = (
            np.quantile(eligible, [tail, 1 - tail], method="linear").tolist()
            if len(eligible) == DRAWS and min(counts) >= 8
            else None
        )
        percentile = [lo, hi]
        # Same fixed strata, separate adverse and favourable completions.
        # Use the wider envelope when a percentile tail runs too close to the mean.
        se = (
            np.sqrt(sum(np.var(v[i, j, :], axis=0, ddof=1) / len(i) for i in groups))
            / 2
        )
        critical = float(t.isf(tail, min(map(len, groups)) - 1))
        lo = max(g.lower, min(lo, float(limits[0] - critical * se[0])))
        hi = min(g.upper, max(hi, float(limits[1] + critical * se[1])))
        bar = 1 - tail ** (1 / n)
        # Do not treat a collapsed bootstrap as proof of equivalence or gain.
        collapsed = bool(np.all(v[:, j, :] == v[0, j, 0]))
        if collapsed:
            a = float(v[0, j, 0])
            lo = (1 - bar) * a + bar * g.lower
            hi = (1 - bar) * a + bar * g.upper
        out[k] = dict(
            logical=limits.tolist(),
            percentile=percentile,
            envelope=[lo, hi],
            complete_only=diag,
            complete=counts,
            unsupported_fraction=1 - len(eligible) / DRAWS,
            collapsed=collapsed,
            unseen_mass_upper=bar if collapsed else None,
            clears=(lo > -g.difference and hi < g.difference)
            if g.equivalence
            else lo > 0,
        )
    return dict(supported=True, n=n, draws=DRAWS, trace=trace.hexdigest(), family=out)


def discordance(study, flag):
    """Any mismatch in an assigned pair marks the whole founder as discordant."""
    from scipy.stats import beta

    if not flag or any(x is not None and type(x) is not bool for x in flag):
        raise ValueError("one binary mismatch flag or unknown per independent unit")
    known = sum(x is not None for x in flag)
    d = sum(x is True for x in flag)

    def cap(n, k, q):
        if not n:
            return None
        return 1.0 if n == k else float(beta.ppf(1 - q, k + 1, n - k))

    n = len(flag)
    q = 0.025 / len(FAMILIES[study])
    return dict(
        n=n,
        known=known,
        discordant=d,
        unknown=n - known,
        exact95=cap(known, d, 0.025),
        adjusted=cap(known, d, q),
        adverse=cap(n, d + n - known, q),
    )


def family_decision(study, report, flags):
    """Require both the mean contrast and the pre-specified pair guard."""
    if not report["supported"]:
        return dict(supported=False)
    guard = {}
    for k in FAMILIES[study]:
        if k in EQUIVALENT and k not in ("K", "decoupled"):
            if k not in flags or len(flags[k]) != report["n"]:
                raise ValueError("missing matched binary discordances")
            guard[k] = discordance(study, flags[k])
    return dict(
        supported=True,
        guards=guard,
        passes=all(r["clears"] for r in report["family"].values())
        and all(r["adverse"] < 0.10 for r in guard.values()),
    )
