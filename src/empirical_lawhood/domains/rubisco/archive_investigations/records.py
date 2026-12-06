# SPDX-License-Identifier: MPL-2.0
"""Frozen source comparisons and numeric returns for five retrospective Rubisco questions."""
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord, validate_sha256

NS = "rubisco-archive"
PREFIX = "empirical-lawhood/" + NS + "/"
PHASES = ("assess", "forward", "observe")
UNIT = "unit.assigned-archive-panel"
QUESTIONS = {
    "specificity": "Does a faster enzyme retain its parent's specificity on the same material and conditions?",
    "host-transfer": "Does an isolated-enzyme choice reach the receiving plant's measured endpoint?",
    "hot-cotton": "Does a cotton-specific parameterisation reduce held-out uptake error relative to the reference?",
    "lineage-search": "Does an assigned enzyme exceed the fixed turnover threshold on an observed assay?",
    "historical-substitution": "Does Form II fix more carbon than Form IAc and have positive fixation under a specified substitution?",
    "crank-r1a": "Does the loop clear both gates on its immediate background?",
    "crank-r1b": "Which additional observation could settle each paired enzyme choice?",
    "crank-r2a": "Does returning abundance and activation preserve the leaf ordering of two lines?",
    "crank-r2b": "Does a different observed event change the leading donor?",
    "crank-r2c": "Does the selected event retain dry mass against the 32-day control?",
    "crank-r3a": "Does measured intercellular CO2 remove the hot-leaf discrepancy?",
    "crank-r3b": "Can either single capacity reach the same plant's residual uptake?",
    "crank-r4a": "What verified hit could one reassigned slot cost?",
    "crank-r4b": "At which distance and assay stage does the evidence disappear?",
    "crank-r5a": "Which gas settings separate the donor explanations at attainable resolution?",
    "crank-r5b": "Which released R package calls change after repair?",
    "crank-rh0": "Can a staged choice of assays preserve a decision on exposed positive controls?",
}


@dataclass(frozen=True, slots=True)
class Criterion(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "criterion"
    metric: str
    unit: str
    threshold: Decimal
    strict: bool


@dataclass(frozen=True, slots=True)
class Measurement(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "measurement"
    metric: str
    lower: Decimal | None
    upper: Decimal | None

    def __post_init__(self):
        if not self.metric or any(v is not None and not v.is_finite() for v in (self.lower, self.upper)):
            raise ValueError("A returned quantity requires a named metric and finite or open bounds")
        if self.lower is not None and self.upper is not None and self.lower > self.upper:
            raise ValueError("Reversed measurement bounds")


@dataclass(frozen=True, slots=True)
class Case(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "case"
    case_id: str
    independent_unit: str
    locator: str
    evidence: tuple[Measurement, ...]


@dataclass(frozen=True, slots=True)
class Panel(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "panel"
    panel_id: str
    problem: str
    direction: str
    sources: tuple[tuple[str, str], ...]
    criteria: tuple[Criterion, ...]
    cases: tuple[Case, ...]

    def __post_init__(self):
        if self.problem not in QUESTIONS or self.direction not in ("forward","observe") or not self.sources:
            raise ValueError("Unknown study or source role")
        for _, digest in self.sources:
            validate_sha256(digest)
        ids = [case.case_id for case in self.cases]
        metrics = [c.metric for c in self.criteria]
        if not ids or len(set(ids)) != len(ids) or not metrics or len(set(metrics)) != len(metrics):
            raise ValueError("The assigned roster and criteria must be nonempty and unique")
        for case in self.cases:
            if not case.case_id or not case.independent_unit or not case.locator:
                raise ValueError("Missing material identity or source coordinate")
            if tuple(m.metric for m in case.evidence) != tuple(metrics):
                raise ValueError("Every assignment must explicitly report all measured and missing coordinates")


@dataclass(frozen=True, slots=True)
class Config(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "config"
    phase: str
    problem: str
    historical: ObjectIdentity
    observations: ObjectIdentity

    @property
    def node_id(self):
        return NS + "." + self.phase


@dataclass(frozen=True, slots=True)
class Decision(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "decision"
    case_id: str
    independent_unit: str
    baseline: str
    returned: str


@dataclass(frozen=True, slots=True)
class Assessment(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "assessment"
    config: Config
    forward: ObjectIdentity
    observe: ObjectIdentity
    decisions: tuple[Decision, ...]


@dataclass(frozen=True, slots=True)
class Baseline(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "masked-panel"
    panel: Panel


@dataclass(frozen=True, slots=True)
class Return(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "returned-panel"
    panel: Panel


def verdict(criteria, evidence):
    unresolved = False
    for condition, value in zip(criteria, evidence, strict=True):
        x, lo, hi = condition.threshold, value.lower, value.upper
        if hi is not None and (hi <= x if condition.strict else hi < x):
            return "FALSIFIED"
        if lo is None or (lo <= x if condition.strict else lo < x):
            unresolved = True
    return "UNEVALUABLE" if unresolved else "SATISFIED"


def read_panel(config, inputs):
    panel = inputs["source"]
    source = config.historical if config.phase == "forward" else config.observations
    if (panel.direction != config.phase or panel.problem != config.problem
            or ObjectIdentity.from_record(panel.panel_id, panel) != source):
        raise ValueError("The selected source does not match this study or information cutoff")
    return {"product":Baseline(panel) if config.phase=="forward" else Return(panel)}


def assess(config, inputs):
    old, new = inputs["forward"].panel, inputs["observe"].panel
    if (ObjectIdentity.from_record(old.panel_id,old) != config.historical
            or ObjectIdentity.from_record(new.panel_id,new) != config.observations
            or old.direction != "forward" or new.direction != "observe"
            or old.problem != config.problem or new.problem != config.problem or old.criteria != new.criteria):
        raise ValueError("The receiving comparison or its selected sources changed")
    decisions = []
    for a,b in zip(old.cases,new.cases,strict=True):
        if (a.case_id,a.independent_unit) != (b.case_id,b.independent_unit):
            raise ValueError("Changed independent-unit or assignment roster between mask and return")
        decisions.append(Decision(a.case_id,a.independent_unit,verdict(old.criteria,a.evidence),
                                  verdict(new.criteria,b.evidence)))
    return {"product":Assessment(config,ObjectIdentity.from_record(NS+".forward",inputs["forward"]),
        ObjectIdentity.from_record(NS+".observe",inputs["observe"]),tuple(decisions))}
