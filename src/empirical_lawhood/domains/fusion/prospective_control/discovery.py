# SPDX-License-Identifier: MPL-2.0
"""Fit finite response bounds on development roots and test the frozen map on new roots."""

from dataclasses import dataclass
from decimal import Decimal as D
from statistics import mean, stdev
from typing import ClassVar

from scipy.stats import t

from empirical_lawhood.domains.fusion.prospective_control.design import (
    CURRENT,
    HEAT,
    HEAT_TOLERANCE,
    IP_THRESHOLD,
    POWERS,
    VIEWS,
    actions,
    identity,
    roots,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord


@dataclass(frozen=True, slots=True)
class ResponseBound(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/response-bound"
    )
    action: str
    view: str
    absorption: D | None
    lower: D
    upper: D
    guard_lower: D
    guard_upper: D

    def __post_init__(self):
        if self.lower > self.upper or self.guard_lower > self.guard_upper:
            raise ValueError("inverted native response interval")


@dataclass(frozen=True, slots=True)
class Nomination(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/nomination"
    study: str
    development: tuple[ObjectIdentity, ...]
    bounds: tuple[ResponseBound, ...]
    fixed_action: str | None
    cheap_intercept_ev: D | None
    cheap_slope_ev_per_w: D | None
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Qualification(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/fusion/prospective-control/qualification-observations"
    )
    study: str
    nomination: ObjectIdentity
    panel_ids: tuple[ObjectIdentity, ...]
    evaluable: bool
    qualifies: bool
    within_bounds: tuple[bool, ...]
    robust_effects: tuple[D, ...]
    lower_confidence_bound: D | None
    reasons: tuple[str, ...]


def paired_lower(effects):
    """One-sided 95% Student bound on the independent preparation contrasts."""
    if len(effects) < 2:
        return None
    return (
        mean(effects)
        - D(str(t.ppf(0.95, len(effects) - 1)))
        * stdev(effects)
        / D(len(effects)).sqrt()
    )


def invalid_receiver(study, reasons):
    """A measured thermal-ceiling violation is usable evidence about an unsafe action."""
    return bool(
        set(reasons)
        - ({"CORE_TEMPERATURE_SAFETY_CEILING_EXCEEDED"} if study == HEAT else set())
    )


def operands(panel, action, view):
    rows = panel.by_key()
    selected = rows[action, view]
    if (
        invalid_receiver(panel.root.study, selected.reasons)
        or selected.response is None
        or selected.effort is None
    ):
        raise ValueError("native-action-unevaluable")
    if panel.root.study == CURRENT:
        hold = rows["hold", view]
        delayed = rows["delayed", view]
        if (
            hold.reasons
            or delayed.reasons
            or hold.response is None
            or delayed.response is None
            or None
            in (selected.prefix_sha256, hold.prefix_sha256, delayed.prefix_sha256)
            or len({selected.prefix_sha256, hold.prefix_sha256, delayed.prefix_sha256})
            != 1
        ):
            raise ValueError("common-native-prefix-unavailable")
        # The delayed word and hold must agree in the entire receiver window.
        null = abs(delayed.response - hold.response)
        if (
            null != 0
            or delayed.window_sha256 is None
            or delayed.window_sha256 != hold.window_sha256
        ):
            raise ValueError("delayed-word-causal-falsifier")
        if selected.safety_margin is None or selected.safety_margin < 0:
            raise ValueError("sampled-q95-preservation-failed")
        return selected.response - hold.response, -selected.safety_margin
    if selected.safety_margin is None:
        raise ValueError("sampled-thermal-ceiling-unavailable")
    return selected.response, -selected.safety_margin


def _census(study, stage, panels):
    if tuple(p.root for p in panels) != roots(study, stage):
        raise ValueError("wrong independent preparation roster or split")
    expected = {(action, view) for action in actions(study) for view in VIEWS}
    if any(set(p.by_key()) != expected for p in panels):
        raise ValueError("incomplete assigned action and numerical view census")
    return tuple(identity(p.root.root_id, p) for p in panels)


def nominate(study, panels):
    parents = _census(study, "development", panels)
    menu = ("lower", "raise") if study == CURRENT else tuple(POWERS)
    bounds = []
    try:
        for action in menu:
            for view in VIEWS:
                strata = (
                    (None,)
                    if study == CURRENT
                    else tuple(sorted({p.root.absorption for p in panels}))
                )
                for absorption in strata:
                    observations = [
                        operands(p, action, view)
                        for p in panels
                        if absorption is None or p.root.absorption == absorption
                    ]
                    ys, guards = zip(*observations, strict=True)
                    tolerance = (
                        HEAT_TOLERANCE
                        if study == HEAT
                        else max(abs(mean(ys)) / 4, D(".0002"))
                    )
                    guard_slack = HEAT_TOLERANCE if study == HEAT else D(".001")
                    bounds.append(
                        ResponseBound(
                            action,
                            view,
                            absorption,
                            min(ys) - tolerance,
                            max(ys) + tolerance,
                            min(guards) - guard_slack,
                            max(guards) + guard_slack,
                        )
                    )
    except ValueError as exc:
        return Nomination(study, parents, (), None, None, None, (str(exc),))
    if study == CURRENT:
        scores = {a: min(b.lower for b in bounds if b.action == a) for a in menu}
        best = max(scores, key=scores.get)
        if scores[best] <= IP_THRESHOLD or any(
            b.upper >= 0 for b in bounds if b.action != best
        ):
            return Nomination(
                study,
                parents,
                tuple(bounds),
                None,
                None,
                None,
                ("no-separated-material-current-word",),
            )
        return Nomination(
            study,
            parents,
            tuple(b for b in bounds if b.action == best),
            best,
            None,
            None,
            (),
        )
    # A two-parameter, preparation-blind power forecast is fitted on the identical development budget.
    xs = [POWERS[a] for p in panels for a in menu for v in VIEWS]
    ys = [operands(p, a, v)[0] for p in panels for a in menu for v in VIEWS]
    xbar, ybar = mean(xs), mean(ys)
    slope = sum((x - xbar) * (y - ybar) for x, y in zip(xs, ys, strict=True)) / sum(
        (x - xbar) ** 2 for x in xs
    )
    return Nomination(
        study, parents, tuple(bounds), "nominal", ybar - slope * xbar, slope, ()
    )


def qualify(nomination, panels):
    study = nomination.study
    parents = _census(study, "qualification", panels)
    marks, effects, reasons = [], [], set(nomination.reasons)
    evaluable = bool(nomination.bounds and not reasons)
    for panel in panels:
        passed = bool(nomination.bounds and not nomination.reasons)
        try:
            for b in nomination.bounds:
                if b.absorption is not None and b.absorption != panel.root.absorption:
                    continue
                y, guard = operands(panel, b.action, b.view)
                passed &= (
                    b.lower <= y <= b.upper and b.guard_lower <= guard <= b.guard_upper
                )
            if study == CURRENT and nomination.fixed_action is not None:
                other = "raise" if nomination.fixed_action == "lower" else "lower"
                passed &= all(operands(panel, other, v)[0] < 0 for v in VIEWS)
                effects.append(
                    min(operands(panel, nomination.fixed_action, v)[0] for v in VIEWS)
                )
        except ValueError as exc:
            reasons.add(str(exc))
            passed, evaluable = False, False
        marks.append(passed)
    lower = paired_lower(effects) if len(effects) == len(panels) else None
    supported = (
        evaluable
        and all(marks)
        and (study == HEAT or lower is not None and lower > IP_THRESHOLD)
    )
    if not supported and not reasons:
        reasons.add("frozen-law-failed-held-out-requirement")
    return Qualification(
        study,
        identity("nomination." + study, nomination),
        parents,
        evaluable,
        supported,
        tuple(marks),
        tuple(effects),
        lower,
        tuple(sorted(reasons)),
    )


def admitted_bounds(nomination: Nomination, root, action, view, *, resolved):
    """Both supplied heating hypotheses must agree when the preparation omits deposition."""
    if not root.supported:
        return None
    bounds = [
        b
        for b in nomination.bounds
        if b.action == action
        and b.view == view
        and (not resolved or b.absorption in (None, root.absorption))
    ]
    if not bounds:
        return None
    return (
        min(b.lower for b in bounds),
        max(b.upper for b in bounds),
        min(b.guard_lower for b in bounds),
        max(b.guard_upper for b in bounds),
    )
