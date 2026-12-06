# SPDX-License-Identifier: MPL-2.0
"""Precommitted baseline policies and paired, preparation-level prospective readout."""

from dataclasses import dataclass
from decimal import Decimal as D
from statistics import mean
from typing import ClassVar

from empirical_lawhood.domains.fusion.prospective_control.control import IssuedAction
from empirical_lawhood.domains.fusion.prospective_control.design import (
    CURRENT,
    HEAT_TARGETS,
    IP_THRESHOLD,
    POWERS,
    VIEWS,
    Preparation,
    roots,
)
from empirical_lawhood.domains.fusion.prospective_control.discovery import (
    admitted_bounds,
    paired_lower,
    invalid_receiver,
)
from empirical_lawhood.domains.fusion.prospective_control.prediction import (
    DecisionInput,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord


@dataclass(frozen=True, slots=True)
class Forecast(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/decision-forecast"
    )
    action: str
    view: str
    lower: D
    upper: D
    maximum_guard: D | None


@dataclass(frozen=True, slots=True)
class Assignment(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/assignment"
    root: Preparation
    request: DecisionInput
    policy: str
    action: str | None
    issue: IssuedAction | None
    forecasts: tuple[Forecast, ...]
    reasons: tuple[str, ...]

    @property
    def key(self):
        return self.request.request_id + "." + self.policy


@dataclass(frozen=True, slots=True)
class Roster(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/policy-roster"
    law_result: ObjectIdentity
    assignments: tuple[Assignment, ...]

    def __post_init__(self):
        if not self.assignments or len({r.key for r in self.assignments}) != len(
            self.assignments
        ):
            raise ValueError("duplicate or empty prospective policy assignment")


def requests(root):
    if root.study == CURRENT:
        return (DecisionInput.prepare(root, IP_THRESHOLD, True),)
    return tuple(
        DecisionInput.prepare(root, t, known)
        for t in HEAT_TARGETS
        for known in (True, False)
    )


def freeze_assignments(root, request, issued, model):
    menu = (
        (model.fixed_action,)
        if root.study == CURRENT and model.fixed_action
        else tuple(POWERS)
        if root.study != CURRENT
        else ()
    )
    forecasts = []
    for action in menu:
        for view in VIEWS:
            bound = admitted_bounds(
                model, request, action, view, resolved=request.absorption is not None
            )
            if bound is not None:
                forecasts.append(Forecast(action, view, bound[0], bound[1], bound[3]))
    selected = issued.selected
    if root.study == CURRENT and selected is None:
        selected = "hold"
    rows = [
        Assignment(
            root,
            request,
            "compiled",
            selected,
            issued,
            tuple(forecasts),
            issued.reasons,
        )
    ]

    def baseline(policy, action, forecast=(), reasons=()):
        rows.append(
            Assignment(
                root, request, policy, action, None, tuple(forecast), tuple(reasons)
            )
        )

    if root.study == CURRENT:
        baseline("fixed-hold", "hold")
        baseline(
            "development-word",
            model.fixed_action,
            reasons=() if model.fixed_action else ("no-development-winner",),
        )
        baseline("delayed-control", "delayed")
    else:
        baseline("fixed-nominal", "nominal")
        baseline("fixed-high", "high")
        baseline(
            "persistence",
            None,
            tuple(Forecast(a, "both", D(0), D(0), None) for a in POWERS),
            ("persistence-predicts-zero-rise",),
        )
        forecasts = []
        if (
            model.cheap_intercept_ev is not None
            and model.cheap_slope_ev_per_w is not None
        ):
            for a, power in POWERS.items():
                y = model.cheap_intercept_ev + model.cheap_slope_ev_per_w * power
                forecasts.append(Forecast(a, "both", y, y, None))
        chosen = next((f.action for f in forecasts if f.lower >= request.target), None)
        baseline(
            "power-only",
            chosen,
            forecasts,
            () if chosen else ("no-supported-empirical-choice",),
        )
    return tuple(rows)


@dataclass(frozen=True, slots=True)
class Outcome(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/policy-outcome"
    )
    assignment: Assignment
    view: str
    acquisition: ObjectIdentity | None
    tick: ObjectIdentity | None
    response: D | None
    effort: D | None
    safety_margin: D | None
    prefix_sha256: str | None
    window_sha256: str | None
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Comparison(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/paired-comparison"
    )
    stage: str
    target: D
    deposition_disclosed: bool
    policy: str
    assigned_roots: int
    paired_evaluable: int
    successful_roots: int
    refused_roots: int
    unsafe_roots: int
    paired_successes_with_compiled: int
    mean_energy_saved_by_compiled_j: D | None
    paired_mean_gain_over_hold: D | None
    one_sided_gain_lower_95: D | None
    status: str


def comparisons(study, records):
    """Each root contributes once. Both views must attain the request and preserve its guard."""
    lookup = {
        (
            r.assignment.root.root_id,
            r.assignment.request.request_id,
            r.assignment.policy,
            r.view,
        ): r
        for r in records
    }
    if len(lookup) != len(records):
        raise ValueError("duplicated prospective return")
    indices = sorted(
        {
            (
                r.assignment.root.stage,
                r.assignment.request.target,
                r.assignment.request.absorption is not None,
                r.assignment.policy,
            )
            for r in records
        }
    )
    out = []
    for stage, target, known, policy in indices:
        effects, savings = [], []
        valid = success = refused = paired_success = unsafe = 0
        population = roots(study, stage)
        for root in population:
            req = next(
                q
                for q in requests(root)
                if q.target == target and (q.absorption is not None) == known
            )

            def pair(label):
                return tuple(
                    lookup[root.root_id, req.request_id, label, v] for v in VIEWS
                )

            observed = pair(policy)
            a = observed[0].assignment
            refused += int(
                a.action is None or a.issue is not None and a.issue.selected is None
            )

            def measured(rows):
                return all(
                    r.acquisition
                    and not invalid_receiver(study, r.reasons)
                    and r.response is not None
                    and r.effort is not None
                    and r.safety_margin is not None
                    for r in rows
                )

            if not measured(observed):
                continue
            unsafe += int(any(r.safety_margin < 0 for r in observed))
            if study == CURRENT:
                hold, delayed = pair("fixed-hold"), pair("delayed-control")
                if (
                    not measured(hold)
                    or not measured(delayed)
                    or any(
                        t.prefix_sha256 is None
                        or t.prefix_sha256 != h.prefix_sha256
                        or d.prefix_sha256 != h.prefix_sha256
                        or d.window_sha256 is None
                        or d.window_sha256 != h.window_sha256
                        or d.response != h.response
                        for t, h, d in zip(observed, hold, delayed, strict=True)
                    )
                ):
                    continue
                effect = min(
                    t.response - h.response for t, h in zip(observed, hold, strict=True)
                )
                effects.append(effect)
                success += int(
                    effect >= target and min(t.safety_margin for t in observed) >= 0
                )
            else:

                def attained(rows):
                    return measured(rows) and all(
                        r.response >= target and r.safety_margin >= 0 for r in rows
                    )

                success += int(attained(observed))
                compiled = pair("compiled")
                if (
                    attained(observed)
                    and attained(compiled)
                    and all(
                        c.prefix_sha256 == r.prefix_sha256
                        and c.prefix_sha256 is not None
                        for c, r in zip(compiled, observed, strict=True)
                    )
                ):
                    paired_success += 1
                    savings.append(
                        min(
                            r.effort - c.effort
                            for r, c in zip(observed, compiled, strict=True)
                        )
                    )
            valid += 1
        bound = paired_lower(effects) if len(effects) == len(population) else None
        if study == CURRENT and stage == "efficacy" and policy == "compiled":
            status = (
                "UNEVALUABLE"
                if bound is None
                else "MATERIAL"
                if bound > target and success == len(population)
                else "REQUIREMENT_NOT_MET"
            )
        else:
            status = "REPORTED"
        out.append(
            Comparison(
                stage,
                target,
                known,
                policy,
                len(population),
                valid,
                success,
                refused,
                unsafe,
                paired_success,
                mean(savings) if savings else None,
                mean(effects) if effects else None,
                bound,
                status,
            )
        )
    return tuple(out)
