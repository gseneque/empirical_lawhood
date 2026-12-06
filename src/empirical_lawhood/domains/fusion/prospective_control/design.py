# SPDX-License-Identifier: MPL-2.0
"""Prospective assignments and finite action/receiver contracts for two native studies."""

from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from typing import ClassVar

from empirical_lawhood.design.controller_study import (
    DeliveryStageValueTolerance,
    StageAwareDeliveryEquivalenceSpec,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.identity.references import NamedDecimal
from empirical_lawhood.science.records.serialization import CanonicalRecord
from empirical_lawhood.domains.fusion.gym_torax_native.action_word import (
    GYM_TORAX_FUTURE_IP_ACTION_WORD_ID,
    GYM_TORAX_LOWER_IP_ACTION_WORD_ID,
    GYM_TORAX_NATIVE_HOLD_ACTION_WORD_ID,
    GYM_TORAX_WRONG_SIGN_IP_ACTION_WORD_ID,
    build_gym_torax_action_word,
)
from empirical_lawhood.domains.fusion.gym_torax_native.diagnostic_contracts import (
    GymToraxPreparation,
)
from empirical_lawhood.domains.fusion.torax_native.action_word import (
    build_native_torax_action_word,
)
from empirical_lawhood.domains.fusion.torax_native.contracts import (
    NativeToraxAction,
    NativeToraxActionStage,
)
from empirical_lawhood.science.response.action_contracts import (
    ActionDeliveryStage,
    ObservedActionOccurrence,
)

D = Decimal
CURRENT = "plasma-current"
HEAT = "minimum-energy-heating"
STUDIES = (CURRENT, HEAT)
VIEWS = ("primary", "refined")
IP_WORDS = {
    "lower": GYM_TORAX_LOWER_IP_ACTION_WORD_ID,
    "raise": GYM_TORAX_WRONG_SIGN_IP_ACTION_WORD_ID,
    "hold": GYM_TORAX_NATIVE_HOLD_ACTION_WORD_ID,
    "delayed": GYM_TORAX_FUTURE_IP_ACTION_WORD_ID,
}
POWERS = {"low": D("500000"), "nominal": D("800000"), "high": D("1100000")}
COUNTS = (("development", 6), ("qualification", 12), ("efficacy", 14), ("outside", 4))
IP_THRESHOLD = D("0.0017")
IP_DELIVERY_EQUIVALENCE = StageAwareDeliveryEquivalenceSpec(
    equivalence_id="fusion.plasma-current.delivery-equivalence",
    require_exact_word_identity=True,
    require_all_delivery_stages=True,
    stage_value_tolerances=tuple(
        DeliveryStageValueTolerance(
            stage, NamedDecimal(f"plasma-current.{stage.value.lower()}-tolerance", tolerance, "A")
        )
        for stage, tolerance in (
            (ActionDeliveryStage.REQUESTED, D(0)),
            (ActionDeliveryStage.ACCEPTED, D(0)),
            (ActionDeliveryStage.APPLIED, D("0.5")),
            (ActionDeliveryStage.REALIZED, D("0.5")),
        )
    ),
)
HEAT_TOLERANCE = D("45")
HEAT_TARGETS = (D("450"), D("900"))
DURATION = D("0.04")


@dataclass(frozen=True, slots=True)
class Preparation(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/preparation"
    study: str
    stage: str
    index: int

    def __post_init__(self):
        if (
            self.study not in STUDIES
            or self.stage not in dict(COUNTS)
            or not 0 <= self.index < dict(COUNTS)[self.stage]
        ):
            raise ValueError("unknown fusion preparation or assignment")

    @property
    def root_id(self):
        return f"{self.study}.{self.stage}.{self.index:02d}"

    @property
    def scale(self):
        # Disjoint strata within each split, placed independently across the common chart.
        # Hash jitter depends on the design and root only, before any simulator contact.
        jitter = D(int(sha256(self.root_id.encode()).hexdigest()[:12], 16)) / D(16**12)
        fraction = (D(self.index) + jitter) / D(dict(COUNTS)[self.stage])
        if self.stage == "outside":
            return D("1.014") + D(".005") * fraction
        return D(".998") + D(".004") * fraction

    @property
    def supported(self):
        return D(".998") <= self.scale <= D("1.002")

    @property
    def absorption(self):
        return D(".65") if self.index % 2 == 0 else D(".88")

    def gym_preparation(self):
        seed = (
            1000000
            + sum(n for s, n in COUNTS[: tuple(dict(COUNTS)).index(self.stage)])
            + self.index
        )
        return GymToraxPreparation(
            "prep." + self.root_id,
            self.root_id,
            seed,
            self.scale,
            D(".850"),
            D(1),
            D(1),
        )


def roots(study, stage):
    return tuple(
        Preparation(study, stage, index) for index in range(dict(COUNTS)[stage])
    )


def actions(study):
    return tuple(IP_WORDS if study == CURRENT else POWERS)


def heat_action(action):
    return NativeToraxAction(
        "action.fusion-heat." + action,
        action,
        tuple(
            NativeToraxActionStage(stage, POWERS[action], D(0))
            for stage in ActionDeliveryStage
        ),
        DURATION,
        "generic-ion-electron-gaussian-proxy",
    )


def word(study, action):
    if study == CURRENT:
        return build_gym_torax_action_word(IP_WORDS[action])
    native = build_native_torax_action_word(
        heat_action(action), preparation_id="fusion-heat-chart"
    )
    # Explicit correspondence between the adapter's native port and the system's power quantity.
    occurrence = native.occurrences[0]
    return replace(
        native,
        receiver_id="receiver.delta-core-te",
        occurrences=(
            replace(
                occurrence,
                channel=replace(
                    occurrence.channel,
                    controller_quantity_id="action.proxy-heating-power",
                ),
            ),
        ),
    )


def identity(record_id, record):
    return ObjectIdentity.from_record(record_id, record)


@dataclass(frozen=True, slots=True)
class Trial(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/trial"
    root: Preparation
    action: str
    view: str
    native: tuple[ObjectIdentity, ...]
    prefix_sha256: str | None
    window_sha256: str | None
    response: Decimal | None
    effort: Decimal | None
    safety_margin: Decimal | None
    reasons: tuple[str, ...]
    deliveries: tuple[ObservedActionOccurrence, ...] = ()

    def __post_init__(self):
        if self.action not in actions(self.root.study) or self.view not in VIEWS:
            raise ValueError("native return differs from assigned action or view")
        values = (self.response, self.effort, self.safety_margin)
        if (
            any(v is not None and not v.is_finite() for v in values)
            or not self.reasons
            and None in values
        ):
            raise ValueError("native return has incomplete or nonfinite operands")


@dataclass(frozen=True, slots=True)
class Panel(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/fusion/prospective-control/panel"
    root: Preparation
    trials: tuple[Trial, ...]

    def __post_init__(self):
        keys = [(v.action, v.view) for v in self.trials]
        if len(keys) != len(set(keys)) or any(
            v.root != self.root
            or v.action not in actions(self.root.study)
            or v.view not in VIEWS
            for v in self.trials
        ):
            raise ValueError("native panel changed its root, action or numerical view")

    def by_key(self):
        return {(v.action, v.view): v for v in self.trials}
