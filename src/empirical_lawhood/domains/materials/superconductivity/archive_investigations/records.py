# SPDX-License-Identifier: MPL-2.0
"""Retrospective threshold comparisons for original materials, specimens and solver records."""
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord, validate_sha256


NS = "supercon-archive"
PREFIX = f"empirical-lawhood/{NS}/"
PHASES = ("assess", "forward", "observe")
UNIT = "unit.assigned-materials-panel"
QUESTIONS = {
    "screening": "Which assigned material choices survive an independent calculated transition or stability observation?",
    "specimen-identity": "Does the proposed crystal link meet the stated assignment rule for the reported specimen?",
    "hydride-pressure": "Does a transition exceed the declared temperature at the same material, phase and pressure?",
    "resolved-gap": "Do the measured gap edges remain distinguishable at this contact and temperature?",
    "mesh-stopping": "Does an early temperature decision survive the finer numerical comparison for this material?",
    "crank-s1a": "Which stage accounts for a fixed shortlist's hit yield?",
    "crank-s1b": "Does the physical shortlist still win when bounded below-range materials return?",
    "crank-s2a": "Which specimens need another experimental report, structure check, or both?",
    "crank-s2b": "Can a structure be rejected from its own CIF declarations?",
    "crank-s3a": "Can a common admissible Coulomb parameter match both isotopes?",
    "crank-s3b": "What precision would separate two theories on one quantum lattice?",
    "crank-s4a": "Does a second edge calibration improve resolvable error?",
    "crank-s4b": "Does the frozen junction calibration transfer across directional contacts?",
    "crank-s5a": "Which cheap escalation margins recover above-gate terminal results?",
    "crank-s5b": "Which refinements could be skipped using only pre-dispatch evidence?",
    "crank-s5c": "Does a cheap-screen miss have same-phase experimental evidence above 5 K?",
    "crank-sh0": "Can an evidence-choice policy recover phase-supported hits at fixed resources?",
}


@dataclass(frozen=True, slots=True)
class Case(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "case"
    assignment: str
    independent_unit: str
    locator: str
    metric: str
    unit: str
    strict_threshold: Decimal
    lower: Decimal | None
    upper: Decimal | None

    def __post_init__(self):
        if not all((self.assignment, self.independent_unit, self.locator, self.metric, self.unit)):
            raise ValueError("Materials records require an assignment, independent unit, source coordinate and observable")
        if not all(x.is_finite() for x in (self.strict_threshold, self.lower, self.upper) if x is not None):
            raise ValueError("Numerical bounds and thresholds must be finite")
        if self.lower is not None and self.upper is not None and self.lower > self.upper:
            raise ValueError("Reversed measurement interval")

    def coordinate(self):
        return self.assignment, self.independent_unit, self.locator, self.metric, self.unit, self.strict_threshold

    def verdict(self):
        if self.upper is not None and self.upper <= self.strict_threshold:
            return "FALSIFIED"
        if self.lower is not None and self.lower > self.strict_threshold:
            return "SATISFIED"
        return "UNEVALUABLE"


@dataclass(frozen=True, slots=True)
class Panel(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "panel"
    panel_id: str
    problem: str
    direction: str
    sources: tuple[tuple[str, str], ...]
    cases: tuple[Case, ...]

    def __post_init__(self):
        if self.problem not in QUESTIONS or self.direction not in ("forward", "observe"):
            raise ValueError("Unknown materials question or information cutoff")
        if not self.sources or len({key for key, _ in self.sources}) != len(self.sources):
            raise ValueError("Expected distinct, identified source records")
        for key, digest in self.sources:
            if not key:
                raise ValueError("Source coordinates cannot be blank")
            validate_sha256(digest)
        if not self.cases or len({c.assignment for c in self.cases}) != len(self.cases):
            raise ValueError("Assigned material coordinates must be unique and nonempty")


@dataclass(frozen=True, slots=True)
class Config(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "config"
    phase: str
    problem: str
    historical: ObjectIdentity
    observations: ObjectIdentity

    def __post_init__(self):
        if self.phase not in PHASES or self.problem not in QUESTIONS or self.historical == self.observations:
            raise ValueError("A registered materials operation requires distinct historical and returned panels")

    @property
    def node_id(self):
        return NS + "." + self.phase


@dataclass(frozen=True, slots=True)
class Baseline(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "masked-panel"
    panel: Panel


@dataclass(frozen=True, slots=True)
class Return(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "returned-panel"
    panel: Panel


@dataclass(frozen=True, slots=True)
class Decision(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "decision"
    assignment: str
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


def read_panel(config, inputs):
    panel = inputs["source"]
    target = config.historical if config.phase == "forward" else config.observations
    if (panel.direction != config.phase or panel.problem != config.problem
            or ObjectIdentity.from_record(panel.panel_id, panel) != target):
        raise ValueError("The selected materials panel differs from the registered source or cutoff")
    product = Baseline(panel) if config.phase == "forward" else Return(panel)
    return {"product": product}


def assess(config, inputs):
    forward, observe = inputs["forward"], inputs["observe"]
    old, new = forward.panel, observe.panel
    if (old.direction != "forward" or new.direction != "observe"
            or old.problem != config.problem or new.problem != config.problem
            or ObjectIdentity.from_record(old.panel_id, old) != config.historical
            or ObjectIdentity.from_record(new.panel_id, new) != config.observations):
        raise ValueError("Materials assessment requires its original panels")
    decisions = []
    for a, b in zip(old.cases, new.cases, strict=True):
        if a.coordinate() != b.coordinate():
            raise ValueError("Evidence cannot change the assignment, source coordinate, units or decision")
        decisions.append(Decision(a.assignment, a.independent_unit, a.verdict(), b.verdict()))
    return {"product": Assessment(config, ObjectIdentity.from_record(NS + ".forward", forward),
        ObjectIdentity.from_record(NS + ".observe", observe), tuple(decisions))}
