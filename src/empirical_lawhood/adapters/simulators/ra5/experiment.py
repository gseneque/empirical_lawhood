# SPDX-License-Identifier: MPL-2.0
"""Prospective Gym-TORAX action-word execution for response algebra v1.

Scientific routines adapted from icf-yolo 0ce19a19, response_algebra.py.
"""

from __future__ import annotations
import copy
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from typing import Any, ClassVar, Final, Mapping
import numpy as np
from empirical_lawhood.methods.contracts import DataSplit
from empirical_lawhood.methods.response_algebra import (
    AffineTransition,
    DeliveredWordRecord,
    ReceiverEquivalenceCriterion,
    ResponseAlgebraMethodConfig,
    ResponseAlgebraMethodInput,
    ResponseAlgebraMethodResult,
    StateVector,
    StateViewRole,
    StateViewSpec,
    WordResponse,
    identify_response_algebra,
)
from empirical_lawhood.methods.response_algebra_protocol import (
    ResponseAlgebraNumericalQualification,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.identity.references import NamedDecimal
from empirical_lawhood.science.response.response_algebra import (
    ActionLetter,
    ActionStage,
    ActionStageValue,
    LetterActionWord,
    ActionWordMode,
    PairScientificLabel,
    StateSufficiency,
)
from empirical_lawhood.science.records.serialization import (
    CanonicalRecord,
    canonical_json_bytes,
    require_sorted_unique_ids,
    require_sorted_unique_strings,
    require_unique_ids,
    validate_decimal,
    validate_nonempty,
    validate_sha256,
    validate_stable_id,
)
from .materialization import GYM_TORAX_MATERIALIZATION, TORAX_MATERIALIZATION
from .records import (
    GYM_TORAX_ENVIRONMENT_ID,
    GYM_TORAX_RECEIVER_COMPONENT_IDS,
    GYM_TORAX_RECEIVER_ID,
    GYM_TORAX_SOURCE_COMMIT,
    GYM_TORAX_VERSION,
    TORAX_VERSION,
    GymToraxNumericalView,
    GymToraxParameterCell,
    GymToraxPhase,
    GymToraxScheduleRow,
)
from .environment import (
    GymToraxAdapterError,
    _action_mapping,
    _build_environment,
    volume_weighted_shell_means,
)
from .materialization import HistoricalMaterialization

GYM_TORAX_RESPONSE_ALGEBRA_RUN_ID: Final = (
    "gym_torax_temporal_composition_confirmation_v1"
)


GYM_TORAX_RESPONSE_ALGEBRA_CASE_TOKEN: Final = "gym-torax-response-algebra-v1"


GYM_TORAX_RESPONSE_ALGEBRA_DENOMINATOR_ID: Final = (
    "denominator.gym-torax-iter-hybrid-preparation-envelope-v1"
)


GYM_TORAX_RESPONSE_ALGEBRA_HISTORY_ID: Final = (
    "history.gym-torax-prefix-through-receiver-116-v1"
)


GYM_TORAX_RESPONSE_ALGEBRA_HORIZON_ID: Final = (
    "horizon.gym-torax-receiver-116-to-126-v1"
)


GYM_TORAX_RESPONSE_ALGEBRA_PRIMARY_VIEW_ID: Final = (
    "receiver-view.gym-torax-closing-four-v1"
)


GYM_TORAX_RESPONSE_ALGEBRA_FULL_VIEW_ID: Final = (
    "full-state-view.gym-torax-six-shell-24-v1"
)


GYM_TORAX_RESPONSE_ALGEBRA_PRIMARY_NUMERICAL_VIEW_ID: Final = (
    "view.dt0p5-rho33-corrector20"
)


_PRIMARY_COORDINATE_IDS: Final = (
    "inner-log-te",
    "inner-log-ti",
    "inner-q",
    "shell-mean-log-ne",
)


_WORD_IDS: Final = (
    "a-early",
    "a-late",
    "a-repeat",
    "a-then-b",
    "b-early",
    "b-late",
    "b-repeat",
    "b-then-a",
    "identity",
    "simultaneous-a-b",
)


_BASELINE = {
    "ecrh": Decimal("15000000"),
    "ip": Decimal("12500000"),
    "nbi": Decimal("24750000"),
}


_LETTER_PORT = {"a": "ip", "b": "ecrh"}


_LETTER_DELTA = {"a": Decimal("100000"), "b": Decimal("2000000")}


_PORT_UNIT = {"ecrh": "W", "ip": "A", "nbi": "W"}


_WORD_EVENTS: Final[dict[str, tuple[tuple[str, int], ...]]] = {
    "identity": (),
    "a-early": (("a", 116),),
    "a-late": (("a", 118),),
    "b-early": (("b", 116),),
    "b-late": (("b", 118),),
    "a-repeat": (("a", 116), ("a", 118)),
    "b-repeat": (("b", 116), ("b", 118)),
    "a-then-b": (("a", 116), ("b", 118)),
    "b-then-a": (("b", 116), ("a", 118)),
    "simultaneous-a-b": (("a", 116), ("b", 116)),
}


@dataclass(frozen=True, slots=True)
class GymToraxWordEvent(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/gym-torax/response-algebra-word-event"

    event_id: str
    letter_id: str
    port_id: str
    request_clock_s: int
    signed_native_delta: Decimal
    native_unit: str

    def __post_init__(self) -> None:
        for name, value in (
            ("event_id", self.event_id),
            ("letter_id", self.letter_id),
            ("port_id", self.port_id),
        ):
            validate_stable_id(value, field_name=name)
        if (
            self.letter_id not in _LETTER_PORT
            or self.port_id != _LETTER_PORT[self.letter_id]
        ):
            raise ValueError("Gym-TORAX word event changes the frozen action alphabet")
        if self.request_clock_s not in {116, 118}:
            raise ValueError("Gym-TORAX word event changes the frozen temporal slots")
        validate_decimal(self.signed_native_delta, field_name="signed_native_delta")
        if self.signed_native_delta != _LETTER_DELTA[self.letter_id]:
            raise ValueError("Gym-TORAX word event changes its frozen positive dose")
        if self.native_unit != _PORT_UNIT[self.port_id]:
            raise ValueError("Gym-TORAX word event changes its native unit")


@dataclass(frozen=True, slots=True)
class GymToraxWordSchedule(CanonicalRecord):
    """Complete observation-independent action table for one word branch."""

    SCHEMA: ClassVar[str] = "empirical-lawhood/gym-torax/response-algebra-word-schedule"

    schedule_id: str
    branch_id: str
    family_word_id: str
    events: tuple[GymToraxWordEvent, ...]
    rows: tuple[GymToraxScheduleRow, ...]

    def __post_init__(self) -> None:
        validate_stable_id(self.schedule_id, field_name="schedule_id")
        validate_stable_id(self.branch_id, field_name="branch_id")
        validate_stable_id(self.family_word_id, field_name="family_word_id")
        if self.family_word_id not in _WORD_EVENTS:
            raise ValueError("unknown Gym-TORAX response-algebra word")
        require_unique_ids(self.events, attribute="event_id", field_name="events")
        observed = tuple(
            (value.letter_id, value.request_clock_s) for value in self.events
        )
        if observed != _WORD_EVENTS[self.family_word_id]:
            raise ValueError("Gym-TORAX word events differ from the frozen word family")
        if tuple(value.request_clock_s for value in self.rows) != tuple(range(127)):
            raise ValueError("Gym-TORAX word schedule must cover request clocks 0--126")
        require_unique_ids(self.rows, attribute="row_id", field_name="rows")


@dataclass(frozen=True, slots=True)
class GymToraxActionDelivery(CanonicalRecord):
    """One native port's requested, accepted, applied and realized stages."""

    SCHEMA: ClassVar[str] = "empirical-lawhood/gym-torax/action-delivery"

    delivery_id: str
    port_id: str
    source_quantity_id: str
    requested: ActionStageValue
    accepted: ActionStageValue
    applied: ActionStageValue
    realized: ActionStageValue
    action_clipped: bool

    def __post_init__(self) -> None:
        validate_stable_id(self.delivery_id, field_name="delivery_id")
        validate_stable_id(self.port_id, field_name="port_id")
        validate_stable_id(self.source_quantity_id, field_name="source_quantity_id")
        expected = (
            (self.requested, ActionStage.REQUESTED),
            (self.accepted, ActionStage.ACCEPTED),
            (self.applied, ActionStage.APPLIED),
            (self.realized, ActionStage.REALIZED),
        )
        if any(value.stage is not stage for value, stage in expected):
            raise ValueError("Gym-TORAX action stage field and identity differ")
        if {value.native_unit for value, _stage in expected} != {
            _PORT_UNIT[self.port_id]
        }:
            raise ValueError(
                "Gym-TORAX action stages do not retain one native port unit"
            )
        request_clock = self.requested.clock_coordinate
        if self.accepted.clock_coordinate != request_clock:
            raise ValueError("accepted action must share the Gym request clock")
        if self.applied.clock_coordinate != request_clock + 1:
            raise ValueError(
                "applied ramp endpoint must use the following receiver clock"
            )
        if self.realized.clock_coordinate != request_clock + 1:
            raise ValueError(
                "realized source value must use the following receiver clock"
            )
        if self.requested.clock_id != "gym-torax-request-clock":
            raise ValueError("requested action uses another clock")
        if self.accepted.clock_id != "gym-torax-request-clock":
            raise ValueError("accepted action uses another clock")
        if self.applied.clock_id != "gym-torax-receiver-clock":
            raise ValueError("applied action uses another clock")
        if self.realized.clock_id != "gym-torax-receiver-clock":
            raise ValueError("realized action uses another clock")


@dataclass(frozen=True, slots=True)
class GymToraxResponseSnapshot(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/gym-torax/response-algebra-snapshot"

    snapshot_id: str
    receiver_clock_s: int
    receiver_values: tuple[NamedDecimal, ...]
    realized_source_values: tuple[NamedDecimal, ...]
    simulation_error: Decimal
    simulation_status: str
    inner_solver_iterations: Decimal
    outer_solver_iterations: Decimal

    def __post_init__(self) -> None:
        validate_stable_id(self.snapshot_id, field_name="snapshot_id")
        if self.receiver_clock_s < 0:
            raise ValueError("Gym-TORAX receiver clock must be nonnegative")
        require_sorted_unique_ids(
            self.receiver_values, attribute="value_id", field_name="receiver_values"
        )
        if tuple(value.value_id for value in self.receiver_values) != tuple(
            sorted(GYM_TORAX_RECEIVER_COMPONENT_IDS)
        ):
            raise ValueError("Gym-TORAX response snapshot changes the 24-D receiver")
        require_sorted_unique_ids(
            self.realized_source_values,
            attribute="value_id",
            field_name="realized_source_values",
        )
        expected_sources = (
            "ecrh-power-realized",
            "generic-current-realized-ma",
            "generic-power-realized",
            "ip-realized",
        )
        if (
            tuple(value.value_id for value in self.realized_source_values)
            != expected_sources
        ):
            raise ValueError("Gym-TORAX source realization fields are incomplete")
        for name, value in (
            ("simulation_error", self.simulation_error),
            ("inner_solver_iterations", self.inner_solver_iterations),
            ("outer_solver_iterations", self.outer_solver_iterations),
        ):
            validate_decimal(value, field_name=name)
        validate_nonempty(self.simulation_status, field_name="simulation_status")


@dataclass(frozen=True, slots=True)
class GymToraxWordEpisode(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/gym-torax/response-algebra-word-episode"

    episode_id: str
    physical_preparation_id: str
    split: DataSplit
    cell: ObjectIdentity
    numerical_view: ObjectIdentity
    schedule: ObjectIdentity
    gym_torax_materialization: HistoricalMaterialization
    torax_materialization: HistoricalMaterialization
    snapshots: tuple[GymToraxResponseSnapshot, ...]
    deliveries: tuple[GymToraxActionDelivery, ...]
    terminated_early: bool
    reward_used: bool

    def __post_init__(self) -> None:
        validate_stable_id(self.episode_id, field_name="episode_id")
        validate_stable_id(
            self.physical_preparation_id, field_name="physical_preparation_id"
        )
        if not all(
            isinstance(value, ObjectIdentity)
            for value in (
                self.cell,
                self.numerical_view,
                self.schedule,
            )
        ):
            raise ValueError("Gym-TORAX word episode requires exact object identities")
        if (
            self.gym_torax_materialization != GYM_TORAX_MATERIALIZATION
            or self.torax_materialization != TORAX_MATERIALIZATION
        ):
            raise ValueError(
                "RA5 requires the two original simulator materialization identities"
            )
        require_unique_ids(
            self.snapshots, attribute="snapshot_id", field_name="snapshots"
        )
        if (
            not self.snapshots
            or len(self.snapshots) > 127
            or (len(self.snapshots) < 127) != self.terminated_early
            or tuple(value.receiver_clock_s for value in self.snapshots)
            != tuple(range(len(self.snapshots)))
        ):
            raise ValueError(
                "Gym-TORAX word episode must retain receiver clocks 0--126"
            )
        require_unique_ids(
            self.deliveries, attribute="delivery_id", field_name="deliveries"
        )
        if len(self.deliveries) != (len(self.snapshots) - 1) * 3:
            raise ValueError(
                "Gym-TORAX word episode has an incomplete native delivery ledger"
            )
        if self.reward_used:
            raise ValueError("claim-bearing Gym-TORAX response episode is invalid")

    def at(self, receiver_clock_s: int) -> GymToraxResponseSnapshot:
        if not 0 <= receiver_clock_s < len(self.snapshots):
            raise KeyError(receiver_clock_s)
        result = self.snapshots[receiver_clock_s]
        if result.receiver_clock_s != receiver_clock_s:
            raise KeyError(receiver_clock_s)
        return result


@dataclass(frozen=True, slots=True)
class GymToraxP0DeliveryAudit(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/gym-torax/response-algebra-p0-audit"

    audit_id: str
    source_contract_sha256: str
    episode_ids: tuple[str, ...]
    checked_delivery_rows: int
    maximum_request_accept_relative_error: Decimal
    maximum_accept_apply_relative_error: Decimal
    maximum_apply_realize_relative_error: Decimal
    identical_prefixes: bool
    current_generic_unit_is_ma: bool
    passed: bool
    reason_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        validate_stable_id(self.audit_id, field_name="audit_id")
        validate_sha256(
            self.source_contract_sha256, field_name="source_contract_sha256"
        )
        require_sorted_unique_strings(
            self.episode_ids, field_name="episode_ids", allow_empty=False
        )
        if self.checked_delivery_rows <= 0:
            raise ValueError("Gym-TORAX P0 audit must inspect native delivery rows")
        for name, value in (
            (
                "maximum_request_accept_relative_error",
                self.maximum_request_accept_relative_error,
            ),
            (
                "maximum_accept_apply_relative_error",
                self.maximum_accept_apply_relative_error,
            ),
            (
                "maximum_apply_realize_relative_error",
                self.maximum_apply_realize_relative_error,
            ),
        ):
            validate_decimal(value, field_name=name, minimum=Decimal(0))
        require_sorted_unique_strings(self.reason_codes, field_name="reason_codes")
        if self.passed == bool(self.reason_codes):
            raise ValueError("Gym-TORAX P0 status and reason codes disagree")
        if self.passed and (
            not self.identical_prefixes or not self.current_generic_unit_is_ma
        ):
            raise ValueError("Gym-TORAX P0 cannot pass a prefix or unit defect")


@dataclass(frozen=True, slots=True)
class GymToraxFalsifierAssessment(CanonicalRecord):
    """Frozen evaluator-side wrong-action/time/prefix/denominator/gauge controls."""

    SCHEMA: ClassVar[str] = "empirical-lawhood/gym-torax/response-algebra-falsifiers"

    assessment_id: str
    wrong_prefix_rejected: bool
    wrong_denominator_state_sufficiency: StateSufficiency
    radial_permutation_pair_label: PairScientificLabel
    true_controlled_order_rms: Decimal
    wrong_action_controlled_order_rms: Decimal
    wrong_horizon_to_closure_ratio: Decimal
    wrong_action_more_specific: bool
    wrong_time_more_specific: bool
    radial_permutation_changed_label: bool
    reason_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        validate_stable_id(self.assessment_id, field_name="assessment_id")
        for name, value in (
            ("true_controlled_order_rms", self.true_controlled_order_rms),
            (
                "wrong_action_controlled_order_rms",
                self.wrong_action_controlled_order_rms,
            ),
            ("wrong_horizon_to_closure_ratio", self.wrong_horizon_to_closure_ratio),
        ):
            validate_decimal(value, field_name=name, minimum=Decimal(0))
        require_sorted_unique_strings(self.reason_codes, field_name="reason_codes")
        if not self.wrong_prefix_rejected:
            raise ValueError(
                "wrong-prefix control must be rejected before identification"
            )
        if (
            self.wrong_denominator_state_sufficiency
            is not StateSufficiency.TIME_VARYING_DENOMINATOR
        ):
            raise ValueError(
                "wrong-denominator control must retain its typed diagnosis"
            )


@dataclass(frozen=True, slots=True)
class GymToraxResponseAlgebraSpec(CanonicalRecord):
    """Outcome-blind Gym-TORAX word/cell/numerical design."""

    SCHEMA: ClassVar[str] = "empirical-lawhood/gym-torax/response-algebra-spec"

    run_id: str
    gym_torax_materialization: HistoricalMaterialization
    torax_materialization: HistoricalMaterialization
    cells: tuple[GymToraxParameterCell, ...]
    primary_numerical_view: GymToraxNumericalView
    refined_numerical_view: GymToraxNumericalView
    refined_development_cell_ids: tuple[str, ...]
    schedules: tuple[GymToraxWordSchedule, ...]
    primary_pair: tuple[str, str]
    anchor_s: int
    causal_cutoff_s: int
    receiver_clocks_s: tuple[int, ...]
    affine_anchor_clocks_s: tuple[int, ...]
    maximum_workers: int
    prohibited_component_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        validate_stable_id(self.run_id, field_name="run_id")
        if self.run_id != GYM_TORAX_RESPONSE_ALGEBRA_RUN_ID:
            raise ValueError("Gym-TORAX response-algebra run identity is frozen")
        require_sorted_unique_ids(self.cells, attribute="cell_id", field_name="cells")
        development = tuple(
            value for value in self.cells if value.phase is GymToraxPhase.DEVELOPMENT
        )
        evaluation = tuple(
            value for value in self.cells if value.phase is GymToraxPhase.EVALUATION
        )
        if len(development) != 16 or len(evaluation) != 12:
            raise ValueError("Gym-TORAX response algebra requires 16/12 disjoint cells")
        if len({value.fingerprint() for value in self.cells}) != len(self.cells):
            raise ValueError("Gym-TORAX response-algebra cells are duplicated")
        require_sorted_unique_strings(
            self.refined_development_cell_ids,
            field_name="refined_development_cell_ids",
            allow_empty=False,
        )
        development_ids = {value.cell_id for value in development}
        if (
            len(self.refined_development_cell_ids) != 4
            or not set(self.refined_development_cell_ids) <= development_ids
        ):
            raise ValueError(
                "refined numerical views must nest under four development cells"
            )
        require_sorted_unique_ids(
            self.schedules, attribute="schedule_id", field_name="schedules"
        )
        if tuple(value.family_word_id for value in self.schedules) != _WORD_IDS:
            raise ValueError(
                "Gym-TORAX response algebra changes the complete ten-word family"
            )
        if self.primary_pair != ("a", "b"):
            raise ValueError("Gym-TORAX primary pair must remain Ip then ECRH")
        if self.anchor_s != 115 or self.causal_cutoff_s != 116:
            raise ValueError("Gym-TORAX response-algebra causal clock changed")
        if self.receiver_clocks_s != (116, 117, 119, 121, 126):
            raise ValueError("Gym-TORAX historical/additional receiver clocks changed")
        if self.affine_anchor_clocks_s != (116, 121, 126):
            raise ValueError("Gym-TORAX equal-lag affine anchors changed")
        if self.maximum_workers < 1 or self.maximum_workers > 4:
            raise ValueError("Gym-TORAX worker envelope must be in [1,4]")
        require_sorted_unique_strings(
            self.prohibited_component_ids,
            field_name="prohibited_component_ids",
            allow_empty=False,
        )
        if not {"live-actuation", "llm", "rl"} <= set(self.prohibited_component_ids):
            raise ValueError(
                "Gym-TORAX response algebra must prohibit LLM, RL and actuation"
            )


def gym_torax_response_algebra_tasks(
    spec: GymToraxResponseAlgebraSpec,
    split: DataSplit,
) -> tuple[
    tuple[GymToraxParameterCell, GymToraxNumericalView, GymToraxWordSchedule], ...
]:
    phase = (
        GymToraxPhase.DEVELOPMENT
        if split is DataSplit.CALIBRATION
        else GymToraxPhase.EVALUATION
    )
    cells = tuple(value for value in spec.cells if value.phase is phase)
    values = [
        (cell, spec.primary_numerical_view, schedule)
        for cell in cells
        for schedule in spec.schedules
    ]
    if split is DataSplit.CALIBRATION:
        refined = {value for value in spec.refined_development_cell_ids}
        values.extend(
            (cell, spec.refined_numerical_view, schedule)
            for cell in cells
            if cell.cell_id in refined
            for schedule in spec.schedules
        )
    return tuple(
        sorted(
            values,
            key=lambda value: (
                value[0].cell_id,
                value[1].view_id,
                value[2].family_word_id,
            ),
        )
    )


def _decimal(value: float) -> Decimal:
    if not np.isfinite(value):
        raise GymToraxAdapterError("Gym-TORAX produced a non-finite value")
    return Decimal(f"{value:.17g}")


def _last_scalar(dataset: Any, field_id: str) -> float:
    field = dataset[field_id]
    current = field.isel(time=-1) if "time" in field.dims else field
    values = np.asarray(current.values, dtype=np.float64).reshape(-1)
    if values.size != 1 or not np.isfinite(values[0]):
        raise GymToraxAdapterError(f"Gym-TORAX scalar {field_id} is invalid")
    return float(values[0])


def _canonical_radial_coordinates(values: Any) -> np.ndarray[Any, np.dtype[np.float64]]:
    """Canonicalize only machine-roundoff deviations at native [0, 1] endpoints."""

    coordinates = np.asarray(values, dtype=np.float64).reshape(-1)
    tolerance = 32 * np.finfo(np.float64).eps
    if (
        coordinates.size < 2
        or not np.all(np.isfinite(coordinates))
        or abs(float(coordinates[0])) > tolerance
        or abs(float(coordinates[-1]) - 1.0) > tolerance
    ):
        raise GymToraxAdapterError("native radial coordinates do not cover [0, 1]")
    result = coordinates.copy()
    result[0] = 0.0
    result[-1] = 1.0
    if np.any(np.diff(result) <= 0):
        raise GymToraxAdapterError(
            "native radial coordinates are not strictly increasing"
        )
    return result


def _response_snapshot(environment: Any, episode_id: str) -> GymToraxResponseSnapshot:
    raw = environment.torax_app.get_state_data()
    profile = raw["/profiles"].dataset
    scalar = raw["/scalars"].dataset
    numerical = raw["/numerics"].dataset
    receiver_clock_s = int(round(float(raw["/"].dataset.coords["time"].values[-1])))
    vpr = profile["vpr"]
    vpr_coordinate = next(value for value in vpr.dims if value != "time")
    volume_coordinates = _canonical_radial_coordinates(
        profile.coords[vpr_coordinate].values
    )
    volume_derivative = np.asarray(vpr.isel(time=-1).values, dtype=np.float64)
    receiver: list[NamedDecimal] = []
    for field_id, output_id, reference, use_log in (
        ("T_e", "te", 1.0, True),
        ("T_i", "ti", 1.0, True),
        ("n_e", "ne", 1.0e20, True),
        ("q", "q", 1.0, False),
    ):
        field = profile[field_id]
        coordinate = next(value for value in field.dims if value != "time")
        means = volume_weighted_shell_means(
            coordinates=_canonical_radial_coordinates(
                profile.coords[coordinate].values
            ),
            values=np.asarray(field.isel(time=-1).values, dtype=np.float64),
            volume_coordinates=volume_coordinates,
            volume_derivative=volume_derivative,
        )
        if use_log and np.any(means <= 0):
            raise GymToraxAdapterError(
                "Gym-TORAX log receiver component is nonpositive"
            )
        transformed = np.log(means / reference) if use_log else means / reference
        receiver.extend(
            NamedDecimal(f"{output_id}-shell-{index}", _decimal(float(value)), "1")
            for index, value in enumerate(transformed, start=1)
        )
    sources = (
        NamedDecimal(
            "ecrh-power-realized", _decimal(_last_scalar(scalar, "P_ecrh_e")), "W"
        ),
        NamedDecimal(
            "generic-current-realized-ma",
            _decimal(_last_scalar(scalar, "I_aux_generic")),
            "MA",
        ),
        NamedDecimal(
            "generic-power-realized",
            _decimal(_last_scalar(scalar, "P_aux_generic_total")),
            "W",
        ),
        NamedDecimal("ip-realized", _decimal(_last_scalar(scalar, "Ip")), "A"),
    )
    numeric: dict[str, float | str] = {}
    for field_id in (
        "inner_solver_iterations",
        "outer_solver_iterations",
        "sim_error",
        "sim_status",
    ):
        field = numerical[field_id]
        current = field.isel(time=-1) if "time" in field.dims else field
        values = np.asarray(current.values).reshape(-1)
        if values.size != 1:
            raise GymToraxAdapterError("Gym-TORAX numerical status is not scalar")
        numeric[field_id] = (
            float(values[0])
            if np.issubdtype(values.dtype, np.number)
            else str(values[0])
        )
    return GymToraxResponseSnapshot(
        snapshot_id=f"{episode_id}.snapshot-{receiver_clock_s:03d}",
        receiver_clock_s=receiver_clock_s,
        receiver_values=tuple(sorted(receiver, key=lambda value: value.value_id)),
        realized_source_values=sources,
        simulation_error=_decimal(float(numeric["sim_error"])),
        simulation_status=str(numeric["sim_status"]),
        inner_solver_iterations=_decimal(float(numeric["inner_solver_iterations"])),
        outer_solver_iterations=_decimal(float(numeric["outer_solver_iterations"])),
    )


def _primary_native(values: Mapping[str, Any]) -> dict[str, Decimal]:
    result = {}
    for source_key, port_id in (("ECRH", "ecrh"), ("Ip", "ip"), ("NBI", "nbi")):
        vector = np.asarray(values[source_key], dtype=np.float64).reshape(-1)
        if vector.size not in {1, 3} or not np.all(np.isfinite(vector)):
            raise GymToraxAdapterError("Gym-TORAX accepted action vector is invalid")
        result[port_id] = _decimal(float(vector[0]))
    return result


def _delivery_rows(
    *,
    episode_id: str,
    row: GymToraxScheduleRow,
    requested_native: Mapping[str, Any],
    accepted_native: Mapping[str, Any],
    snapshot: GymToraxResponseSnapshot,
    action_clipped: bool,
) -> tuple[GymToraxActionDelivery, ...]:
    requested = _primary_native(requested_native)
    accepted = _primary_native(accepted_native)
    realized_values = {
        value.value_id: value for value in snapshot.realized_source_values
    }
    realized = {
        "ecrh": realized_values["ecrh-power-realized"],
        "ip": realized_values["ip-realized"],
        "nbi": realized_values["generic-power-realized"],
    }
    source_ids = {
        "ecrh": "p-ecrh-e",
        "ip": "ip",
        "nbi": "p-aux-generic-total",
    }

    def stage(
        kind: ActionStage,
        value: Decimal,
        unit: str,
        *,
        receiver: bool,
    ) -> ActionStageValue:
        return ActionStageValue(
            stage=kind,
            value=value,
            native_unit=unit,
            clock_id="gym-torax-receiver-clock"
            if receiver
            else "gym-torax-request-clock",
            clock_coordinate=Decimal(row.request_clock_s + (1 if receiver else 0)),
        )

    return tuple(
        GymToraxActionDelivery(
            delivery_id=f"delivery.{episode_id}.r-{row.request_clock_s:03d}.{port_id}",
            port_id=port_id,
            source_quantity_id=source_ids[port_id],
            requested=stage(
                ActionStage.REQUESTED,
                requested[port_id],
                _PORT_UNIT[port_id],
                receiver=False,
            ),
            accepted=stage(
                ActionStage.ACCEPTED,
                accepted[port_id],
                _PORT_UNIT[port_id],
                receiver=False,
            ),
            applied=stage(
                ActionStage.APPLIED,
                accepted[port_id],
                _PORT_UNIT[port_id],
                receiver=True,
            ),
            realized=stage(
                ActionStage.REALIZED,
                realized[port_id].value,
                realized[port_id].unit,
                receiver=True,
            ),
            action_clipped=action_clipped,
        )
        for port_id in ("ecrh", "ip", "nbi")
    )


def execute_gym_torax_word_episode(
    *,
    spec: GymToraxResponseAlgebraSpec,
    cell: GymToraxParameterCell,
    view: GymToraxNumericalView,
    schedule: GymToraxWordSchedule,
) -> GymToraxWordEpisode:
    """Execute one exact word from reset and retain the corrected native ledger."""

    if cell not in spec.cells or schedule not in spec.schedules:
        raise ValueError("Gym-TORAX word task is outside the frozen design")
    if view not in {spec.primary_numerical_view, spec.refined_numerical_view}:
        raise ValueError("Gym-TORAX word task uses an unregistered numerical view")
    split = (
        DataSplit.CALIBRATION
        if cell.phase is GymToraxPhase.DEVELOPMENT
        else DataSplit.HELD_OUT
    )
    if split is DataSplit.HELD_OUT and view != spec.primary_numerical_view:
        raise ValueError("held-out Gym-TORAX execution cannot select a refined view")
    environment = _build_environment(cell, view, final_time_s=126)
    episode_id = f"episode.ra5.{cell.cell_id.removeprefix('cell.')}."
    episode_id += f"{view.view_id.removeprefix('view.')}."
    episode_id += schedule.family_word_id
    try:
        environment.reset(seed=int(sha256(cell.cell_id.encode()).hexdigest()[:8], 16))
        snapshots = [_response_snapshot(environment, episode_id)]
        deliveries: list[GymToraxActionDelivery] = []
        terminated_early = False
        for row in schedule.rows[:-1]:
            if int(round(float(environment.current_time))) != row.request_clock_s:
                raise GymToraxAdapterError("Gym-TORAX word request clock diverged")
            requested = _action_mapping(row)
            _observation, reward, terminated, truncated, info = environment.step(
                requested
            )
            if reward not in {0.0, -1000.0}:
                raise GymToraxAdapterError(
                    "Gym-TORAX zero-reward boundary was violated"
                )
            accepted = copy.deepcopy(
                environment.torax_app.config.get_current_action_values()
            )
            snapshot = _response_snapshot(environment, episode_id)
            clipped = bool(info.get("action_clipped", False))
            snapshots.append(snapshot)
            deliveries.extend(
                _delivery_rows(
                    episode_id=episode_id,
                    row=row,
                    requested_native=requested,
                    accepted_native=accepted,
                    snapshot=snapshot,
                    action_clipped=clipped,
                )
            )
            if (terminated or truncated) and environment.current_time < 126:
                terminated_early = True
                break
    finally:
        environment.close()
    return GymToraxWordEpisode(
        episode_id=episode_id,
        physical_preparation_id=cell.cell_id,
        split=split,
        cell=ObjectIdentity.from_record(cell.cell_id, cell),
        numerical_view=ObjectIdentity.from_record(view.view_id, view),
        schedule=ObjectIdentity.from_record(schedule.schedule_id, schedule),
        gym_torax_materialization=spec.gym_torax_materialization,
        torax_materialization=spec.torax_materialization,
        snapshots=tuple(snapshots),
        deliveries=tuple(deliveries),
        terminated_early=terminated_early,
        reward_used=False,
    )


def _relative_error(left: Decimal, right: Decimal) -> Decimal:
    scale = max(abs(left), abs(right), Decimal(1))
    return abs(left - right) / scale


def _prefix_sha256(episode: GymToraxWordEpisode, cutoff_s: int) -> str:
    payload = {
        "cell": episode.cell,
        "numerical_view": episode.numerical_view,
        "snapshots": tuple(
            {
                "clock": value.receiver_clock_s,
                "receiver": value.receiver_values,
                "sources": value.realized_source_values,
                "simulation_error": value.simulation_error,
                "simulation_status": value.simulation_status,
                "inner_solver_iterations": value.inner_solver_iterations,
                "outer_solver_iterations": value.outer_solver_iterations,
            }
            for value in episode.snapshots
            if value.receiver_clock_s <= cutoff_s
        ),
        "deliveries": tuple(
            {
                "port_id": value.port_id,
                "source_quantity_id": value.source_quantity_id,
                "requested": value.requested,
                "accepted": value.accepted,
                "applied": value.applied,
                "realized": value.realized,
                "action_clipped": value.action_clipped,
            }
            for value in episode.deliveries
            if value.requested.clock_coordinate < cutoff_s
        ),
    }
    return sha256(canonical_json_bytes(payload)).hexdigest()


def audit_gym_torax_p0_delivery(
    *,
    source_contract_sha256: str,
    episodes: tuple[GymToraxWordEpisode, ...],
    tolerance: Decimal = Decimal("0.000000000001"),
) -> GymToraxP0DeliveryAudit:
    if not episodes:
        raise ValueError("Gym-TORAX P0 audit requires episodes")
    request_accept = Decimal(0)
    accept_apply = Decimal(0)
    apply_realize = Decimal(0)
    reasons: set[str] = set()
    for episode in episodes:
        if episode.terminated_early:
            reasons.add("ACTION_DELIVERY_TERMINATED_EARLY")
        for row in episode.deliveries:
            request_accept = max(
                request_accept,
                _relative_error(row.requested.value, row.accepted.value),
            )
            accept_apply = max(
                accept_apply,
                _relative_error(row.accepted.value, row.applied.value),
            )
            apply_realize = max(
                apply_realize,
                _relative_error(row.applied.value, row.realized.value),
            )
            if row.action_clipped:
                reasons.add("ACTION_DELIVERY_NATIVE_CLIPPING")
    if request_accept > tolerance:
        reasons.add("ACTION_DELIVERY_REQUEST_ACCEPT_MISMATCH")
    if accept_apply > tolerance:
        reasons.add("ACTION_DELIVERY_ACCEPT_APPLY_MISMATCH")
    if apply_realize > tolerance:
        reasons.add("ACTION_DELIVERY_APPLY_REALIZE_MISMATCH")
    prefixes: dict[tuple[str, str], set[str]] = {}
    for episode in episodes:
        key = (episode.physical_preparation_id, episode.numerical_view.object_id)
        prefixes.setdefault(key, set()).add(_prefix_sha256(episode, 116))
    identical_prefixes = all(len(values) == 1 for values in prefixes.values())
    if not identical_prefixes:
        reasons.add("PREFIX_IDENTITY_MISMATCH")
    current_unit_is_ma = all(
        next(
            value
            for value in episode.snapshots[0].realized_source_values
            if value.value_id == "generic-current-realized-ma"
        ).unit
        == "MA"
        for episode in episodes
    )
    if not current_unit_is_ma:
        reasons.add("UNIT_GENERIC_CURRENT_NOT_MA")
    return GymToraxP0DeliveryAudit(
        audit_id=f"p0-audit.{GYM_TORAX_RESPONSE_ALGEBRA_RUN_ID}",
        source_contract_sha256=source_contract_sha256,
        episode_ids=tuple(sorted(value.episode_id for value in episodes)),
        checked_delivery_rows=sum(len(value.deliveries) for value in episodes),
        maximum_request_accept_relative_error=request_accept,
        maximum_accept_apply_relative_error=accept_apply,
        maximum_apply_realize_relative_error=apply_realize,
        identical_prefixes=identical_prefixes,
        current_generic_unit_is_ma=current_unit_is_ma,
        passed=not reasons,
        reason_codes=tuple(sorted(reasons)),
    )


def gym_torax_state_views() -> tuple[StateViewSpec, ...]:
    return tuple(
        sorted(
            (
                StateViewSpec(
                    view_id=GYM_TORAX_RESPONSE_ALGEBRA_FULL_VIEW_ID,
                    role=StateViewRole.FULL_STATE,
                    coordinate_ids=tuple(sorted(GYM_TORAX_RECEIVER_COMPONENT_IDS)),
                    native_units=tuple(
                        "1" for _value in GYM_TORAX_RECEIVER_COMPONENT_IDS
                    ),
                ),
                StateViewSpec(
                    view_id=GYM_TORAX_RESPONSE_ALGEBRA_PRIMARY_VIEW_ID,
                    role=StateViewRole.PRIMARY_RECEIVER,
                    coordinate_ids=_PRIMARY_COORDINATE_IDS,
                    native_units=("1", "1", "1", "1"),
                ),
            ),
            key=lambda value: value.view_id,
        )
    )


def _state_values(
    snapshot: GymToraxResponseSnapshot, view: StateViewSpec
) -> tuple[NamedDecimal, ...]:
    values = {value.value_id: value for value in snapshot.receiver_values}
    if view.view_id == GYM_TORAX_RESPONSE_ALGEBRA_FULL_VIEW_ID:
        return tuple(values[value] for value in view.coordinate_ids)
    derived = {
        "inner-log-te": sum(
            (values[f"te-shell-{index}"].value for index in (1, 2)), Decimal(0)
        )
        / 2,
        "inner-log-ti": sum(
            (values[f"ti-shell-{index}"].value for index in (1, 2)), Decimal(0)
        )
        / 2,
        "inner-q": sum(
            (values[f"q-shell-{index}"].value for index in (1, 2)), Decimal(0)
        )
        / 2,
        "shell-mean-log-ne": sum(
            (values[f"ne-shell-{index}"].value for index in range(1, 7)),
            Decimal(0),
        )
        / 6,
    }
    return tuple(
        NamedDecimal(value, derived[value], "1") for value in view.coordinate_ids
    )


def _state_vector(
    *,
    vector_id: str,
    snapshot: GymToraxResponseSnapshot,
    view: StateViewSpec,
) -> StateVector:
    return StateVector(
        vector_id=vector_id,
        view_id=view.view_id,
        values=_state_values(snapshot, view),
    )


def _event_delivery(
    episode: GymToraxWordEpisode,
    event: GymToraxWordEvent,
) -> GymToraxActionDelivery:
    matches = tuple(
        value
        for value in episode.deliveries
        if value.port_id == event.port_id
        and value.requested.clock_coordinate == Decimal(event.request_clock_s)
    )
    if len(matches) != 1:
        raise ValueError("Gym-TORAX word event does not have one native delivery row")
    return matches[0]


def _normalized_letter(
    *,
    episode: GymToraxWordEpisode,
    event: GymToraxWordEvent,
    tolerance: Decimal = Decimal("0.000000000001"),
) -> ActionLetter:
    delivery = _event_delivery(episode, event)
    baseline = _BASELINE[event.port_id]
    native_deltas = tuple(
        value.value - baseline
        for value in (
            delivery.requested,
            delivery.accepted,
            delivery.applied,
            delivery.realized,
        )
    )
    if any(
        _relative_error(value, event.signed_native_delta) > tolerance
        for value in native_deltas
    ):
        raise ValueError(
            "Gym-TORAX native delivery cannot support a normalized action letter"
        )

    def normalized(stage: ActionStage, source: ActionStageValue) -> ActionStageValue:
        return ActionStageValue(
            stage=stage,
            value=Decimal(1),
            native_unit="1",
            clock_id=(
                "gym-torax-request-clock"
                if stage in {ActionStage.REQUESTED, ActionStage.ACCEPTED}
                else "gym-torax-receiver-clock"
            ),
            clock_coordinate=source.clock_coordinate,
        )

    return ActionLetter(
        letter_id=event.letter_id,
        port_id=event.port_id,
        requested=normalized(ActionStage.REQUESTED, delivery.requested),
        accepted=normalized(ActionStage.ACCEPTED, delivery.accepted),
        applied=normalized(ActionStage.APPLIED, delivery.applied),
        realized=normalized(ActionStage.REALIZED, delivery.realized),
        duration=Decimal(2),
        duration_unit="s",
        support_id=f"support.{episode.physical_preparation_id}.{event.event_id}",
    )


def _delivered_word(
    episode: GymToraxWordEpisode,
    schedule: GymToraxWordSchedule,
) -> DeliveredWordRecord:
    letters = tuple(
        _normalized_letter(episode=episode, event=value) for value in schedule.events
    )
    if schedule.family_word_id == "identity":
        mode = ActionWordMode.IDENTITY
    elif schedule.family_word_id == "simultaneous-a-b":
        mode = ActionWordMode.SIMULTANEOUS
    else:
        mode = ActionWordMode.SEQUENTIAL
    record_id = (
        f"delivered.{episode.physical_preparation_id}."
        f"{episode.numerical_view.object_id}.{schedule.family_word_id}.dose-1"
    )
    return DeliveredWordRecord(
        record_id=record_id,
        independent_unit_id=episode.physical_preparation_id,
        split=episode.split,
        family_word_id=schedule.family_word_id,
        dose=Decimal(1),
        delivered_word=LetterActionWord(
            word_id=f"action-word.{record_id}",
            mode=mode,
            letters=letters,
            denominator_id=GYM_TORAX_RESPONSE_ALGEBRA_DENOMINATOR_ID,
            retained_history_id=GYM_TORAX_RESPONSE_ALGEBRA_HISTORY_ID,
            receiver_id=GYM_TORAX_RECEIVER_ID,
            horizon_id=GYM_TORAX_RESPONSE_ALGEBRA_HORIZON_ID,
            prefix_support_ids=tuple(
                f"prefix.{record_id}.{index}" for index in range(len(letters) + 1)
            ),
            supported=True,
            reason_codes=(),
        ),
    )


def gym_torax_method_input(
    *,
    spec: GymToraxResponseAlgebraSpec,
    episodes: tuple[GymToraxWordEpisode, ...],
    evaluator_reveal_attestation_id: str,
) -> ResponseAlgebraMethodInput:
    """Transform exact episodes into the shared method's transparent records."""

    schedules = {value.schedule_id: value for value in spec.schedules}
    views = gym_torax_state_views()
    delivered_words: list[DeliveredWordRecord] = []
    responses: list[WordResponse] = []
    transitions: list[AffineTransition] = []
    for episode in episodes:
        schedule = schedules[episode.schedule.object_id]
        delivered = _delivered_word(episode, schedule)
        delivered_words.append(delivered)
        initial_snapshot = episode.at(116)
        final_snapshot = episode.at(126)
        for view in views:
            prefix = (
                f"{episode.physical_preparation_id}.{episode.numerical_view.object_id}."
                f"{view.view_id}.{schedule.family_word_id}"
            )
            responses.append(
                WordResponse(
                    observation_id=f"word-response.{prefix}",
                    independent_unit_id=episode.physical_preparation_id,
                    denominator_id=GYM_TORAX_RESPONSE_ALGEBRA_DENOMINATOR_ID,
                    split=episode.split,
                    numerical_view_id=episode.numerical_view.object_id,
                    state_view_id=view.view_id,
                    word_id=schedule.family_word_id,
                    dose=Decimal(1),
                    delivered_word_record_id=delivered.record_id,
                    initial_state=_state_vector(
                        vector_id=f"initial.{prefix}",
                        snapshot=initial_snapshot,
                        view=view,
                    ),
                    final_state=_state_vector(
                        vector_id=f"final.{prefix}",
                        snapshot=final_snapshot,
                        view=view,
                    ),
                )
            )
        if (
            schedule.family_word_id == "identity"
            and episode.numerical_view.object_id
            == GYM_TORAX_RESPONSE_ALGEBRA_PRIMARY_NUMERICAL_VIEW_ID
        ):
            primary = next(
                value
                for value in views
                if value.view_id == GYM_TORAX_RESPONSE_ALGEBRA_PRIMARY_VIEW_ID
            )
            for edge, start_clock, end_clock in (
                ("01", 116, 121),
                ("02", 116, 126),
                ("12", 121, 126),
            ):
                prefix = f"{episode.physical_preparation_id}.{primary.view_id}.{edge}"
                transitions.append(
                    AffineTransition(
                        transition_id=f"affine.{prefix}",
                        independent_unit_id=episode.physical_preparation_id,
                        denominator_id=GYM_TORAX_RESPONSE_ALGEBRA_DENOMINATOR_ID,
                        split=episode.split,
                        numerical_view_id=episode.numerical_view.object_id,
                        state_view_id=primary.view_id,
                        start_anchor_id=f"t{edge[0]}",
                        end_anchor_id=f"t{edge[1]}",
                        duration=Decimal(end_clock - start_clock),
                        duration_unit="s",
                        start_state=_state_vector(
                            vector_id=f"affine-start.{prefix}",
                            snapshot=episode.at(start_clock),
                            view=primary,
                        ),
                        end_state=_state_vector(
                            vector_id=f"affine-end.{prefix}",
                            snapshot=episode.at(end_clock),
                            view=primary,
                        ),
                    )
                )
    return ResponseAlgebraMethodInput(
        case_token=GYM_TORAX_RESPONSE_ALGEBRA_CASE_TOKEN,
        state_views=views,
        delivered_words=tuple(
            sorted(delivered_words, key=lambda value: value.record_id)
        ),
        delivered_generators=(),
        word_responses=tuple(sorted(responses, key=lambda value: value.observation_id)),
        affine_transitions=tuple(
            sorted(transitions, key=lambda value: value.transition_id)
        ),
        discrete_transitions=(),
        generator_transitions=(),
        two_sided_actions_delivered=False,
        local_state_closed=False,
        hybrid_switching_observed=False,
        evaluator_reveal_attestation_id=evaluator_reveal_attestation_id,
    )


def _radially_permuted_full_state_input(
    method_input: ResponseAlgebraMethodInput,
) -> ResponseAlgebraMethodInput:
    """Reverse the six shell values within each full-state profile family."""

    def permute(state: StateVector) -> StateVector:
        if state.view_id != GYM_TORAX_RESPONSE_ALGEBRA_FULL_VIEW_ID:
            return state
        values = {value.value_id: value for value in state.values}
        replacements: dict[str, Decimal] = {}
        for profile in ("ne", "q", "te", "ti"):
            for shell in range(1, 7):
                replacements[f"{profile}-shell-{shell}"] = values[
                    f"{profile}-shell-{7 - shell}"
                ].value
        return replace(
            state,
            values=tuple(
                replace(value, value=replacements[value.value_id])
                for value in state.values
            ),
        )

    return replace(
        method_input,
        word_responses=tuple(
            replace(
                value,
                initial_state=permute(value.initial_state),
                final_state=permute(value.final_state),
            )
            for value in method_input.word_responses
        ),
        affine_transitions=tuple(
            replace(
                value,
                start_state=permute(value.start_state),
                end_state=permute(value.end_state),
            )
            for value in method_input.affine_transitions
        ),
    )


def _wrong_action_controlled_rms(
    method_input: ResponseAlgebraMethodInput,
    config: ResponseAlgebraMethodConfig,
) -> tuple[float, float]:
    selected = tuple(
        value
        for value in method_input.word_responses
        if value.split is DataSplit.HELD_OUT
        and value.numerical_view_id == config.primary_numerical_view_id
        and value.state_view_id == config.primary_state_view_id
        and value.dose == Decimal(1)
    )
    table: dict[str, dict[str, np.ndarray[Any, np.dtype[np.float64]]]] = {}
    for value in selected:
        table.setdefault(value.independent_unit_id, {})[value.word_id] = np.asarray(
            tuple(float(item.value) for item in value.final_state.values),
            dtype=np.float64,
        )
    required = set(_WORD_IDS)
    if not table or any(set(words) != required for words in table.values()):
        raise ValueError("Gym-TORAX falsifier input lacks the complete word family")
    true_values = []
    wrong_values = []
    for words in table.values():
        raw = words["a-then-b"] - words["b-then-a"]
        correct_timing = (
            words["a-early"] + words["b-late"] - words["b-early"] - words["a-late"]
        )
        # Deterministic predeclared counterfeit: exchange the early action
        # identities while retaining the late positions.
        wrong_action = (
            words["b-early"] + words["b-late"] - words["a-early"] - words["a-late"]
        )
        true_values.extend((raw - correct_timing).tolist())
        wrong_values.extend((raw - wrong_action).tolist())
    return (
        float(np.sqrt(np.mean(np.square(np.asarray(true_values))))),
        float(np.sqrt(np.mean(np.square(np.asarray(wrong_values))))),
    )


def evaluate_gym_torax_falsifiers(
    *,
    method_input: ResponseAlgebraMethodInput,
    config: ResponseAlgebraMethodConfig,
    primary_result: ResponseAlgebraMethodResult,
) -> GymToraxFalsifierAssessment:
    """Run the five predeclared controls without altering the primary freeze."""

    heldout = next(
        value
        for value in method_input.delivered_words
        if value.split is DataSplit.HELD_OUT and value.family_word_id != "identity"
    )
    unsupported = replace(
        heldout,
        delivered_word=replace(
            heldout.delivered_word,
            supported=False,
            reason_codes=("SUPPORT_PREFIX_INCOMPLETE",),
        ),
    )
    wrong_prefix_rejected = False
    try:
        identify_response_algebra(
            replace(
                method_input,
                delivered_words=tuple(
                    unsupported if value.record_id == heldout.record_id else value
                    for value in method_input.delivered_words
                ),
            ),
            config,
        )
    except ValueError as error:
        wrong_prefix_rejected = "prefix support is incomplete" in str(error)

    wrong_denominator = identify_response_algebra(
        replace(
            method_input,
            affine_transitions=tuple(
                replace(
                    value,
                    denominator_id=f"denominator.wrong-{value.independent_unit_id}",
                )
                for value in method_input.affine_transitions
            ),
        ),
        config,
    )
    radial = identify_response_algebra(
        _radially_permuted_full_state_input(method_input),
        config,
    )
    true_rms, wrong_rms = _wrong_action_controlled_rms(method_input, config)
    metrics = {value.value_id: float(value.value) for value in primary_result.metrics}
    closure = metrics.get("temporal.affine-closure-rmse", 0.0)
    wrong_horizon = metrics.get("temporal.wrong-horizon-rmse", 0.0)
    ratio = wrong_horizon / max(closure, 1e-15)
    wrong_action_specific = wrong_rms > true_rms
    wrong_time_specific = ratio >= float(config.minimum_wrong_horizon_ratio)
    radial_changed = radial.pair_label is not primary_result.pair_label
    reasons = []
    if not wrong_action_specific:
        reasons.append("FALSIFIER_WRONG_ACTION_NOT_MORE_SPECIFIC")
    if not wrong_time_specific:
        reasons.append("FALSIFIER_WRONG_TIME_NOT_MORE_SPECIFIC")
    if not radial_changed:
        reasons.append("FALSIFIER_RADIAL_PERMUTATION_LABEL_INVARIANT")
    return GymToraxFalsifierAssessment(
        assessment_id=f"falsifiers.{GYM_TORAX_RESPONSE_ALGEBRA_RUN_ID}",
        wrong_prefix_rejected=wrong_prefix_rejected,
        wrong_denominator_state_sufficiency=wrong_denominator.signature.state_sufficiency,
        radial_permutation_pair_label=radial.pair_label,
        true_controlled_order_rms=_decimal(true_rms),
        wrong_action_controlled_order_rms=_decimal(wrong_rms),
        wrong_horizon_to_closure_ratio=_decimal(ratio),
        wrong_action_more_specific=wrong_action_specific,
        wrong_time_more_specific=wrong_time_specific,
        radial_permutation_changed_label=radial_changed,
        reason_codes=tuple(sorted(reasons)),
    )


def _criterion_floor_by_coordinate(
    *,
    spec: GymToraxResponseAlgebraSpec,
    episodes: tuple[GymToraxWordEpisode, ...],
) -> dict[str, Decimal]:
    primary: dict[tuple[str, str], GymToraxWordEpisode] = {}
    refined: dict[tuple[str, str], GymToraxWordEpisode] = {}
    for episode in episodes:
        schedule_id = episode.schedule.object_id
        key = (episode.physical_preparation_id, schedule_id)
        if episode.numerical_view.object_id == spec.primary_numerical_view.view_id:
            primary[key] = episode
        elif episode.numerical_view.object_id == spec.refined_numerical_view.view_id:
            refined[key] = episode
    if set(refined) != {
        (cell_id, schedule.schedule_id)
        for cell_id in spec.refined_development_cell_ids
        for schedule in spec.schedules
    }:
        raise ValueError("Gym-TORAX refined numerical grid is incomplete")
    views = gym_torax_state_views()
    floors = {
        coordinate: Decimal(0) for view in views for coordinate in view.coordinate_ids
    }
    for key, refined_episode in refined.items():
        primary_episode = primary.get(key)
        if primary_episode is None:
            raise ValueError(
                "Gym-TORAX refined numerical episode lacks its primary sibling"
            )
        for clock_s in (116, 117, 119, 121, 126):
            for view in views:
                left = {
                    value.value_id: value.value
                    for value in _state_values(primary_episode.at(clock_s), view)
                }
                right = {
                    value.value_id: value.value
                    for value in _state_values(refined_episode.at(clock_s), view)
                }
                for coordinate in view.coordinate_ids:
                    floors[coordinate] = max(
                        floors[coordinate], abs(left[coordinate] - right[coordinate])
                    )
    return floors


def qualify_gym_torax_numerics(
    *,
    spec: GymToraxResponseAlgebraSpec,
    episodes: tuple[GymToraxWordEpisode, ...],
) -> ResponseAlgebraNumericalQualification:
    floors = _criterion_floor_by_coordinate(spec=spec, episodes=episodes)
    primary_view = next(
        value
        for value in gym_torax_state_views()
        if value.view_id == GYM_TORAX_RESPONSE_ALGEBRA_PRIMARY_VIEW_ID
    )
    identity_starts = []
    for episode in episodes:
        if (
            episode.split is DataSplit.CALIBRATION
            and episode.numerical_view.object_id
            == GYM_TORAX_RESPONSE_ALGEBRA_PRIMARY_NUMERICAL_VIEW_ID
            and episode.schedule.object_id.endswith(".identity")
        ):
            identity_starts.append(
                tuple(
                    float(value.value)
                    for value in _state_values(episode.at(116), primary_view)
                )
            )
    design = np.column_stack(
        (
            np.asarray(identity_starts, dtype=np.float64),
            np.ones(len(identity_starts), dtype=np.float64),
        )
    )
    rank = int(np.linalg.matrix_rank(design)) if design.shape == (16, 5) else 0
    reason_codes = []
    if rank < 5:
        reason_codes.append("NUMERICAL_VIEW_PRIMARY_STATE_RANK_DEFICIENT")
    if max(floors.values()) > Decimal("0.05"):
        reason_codes.append("NUMERICAL_VIEW_REFINEMENT_DISAGREEMENT_EXCEEDS_BOUND")
    criteria = []
    for coordinate_id in sorted(floors):
        floor = max(floors[coordinate_id] * Decimal("1.25"), Decimal("0.000000000001"))
        equivalence = max(floor * Decimal("1.5"), Decimal("0.00025"))
        materiality = max(equivalence * Decimal("1.5"), Decimal("0.0005"))
        criteria.append(
            ReceiverEquivalenceCriterion(
                criterion_id=f"criterion.{coordinate_id}",
                coordinate_id=coordinate_id,
                native_unit="1",
                floor_upper=floor,
                equivalence_width=equivalence,
                materiality_lower=materiality,
            )
        )
    return ResponseAlgebraNumericalQualification(
        qualification_id=f"numerical-qualification.{GYM_TORAX_RESPONSE_ALGEBRA_RUN_ID}",
        primary_numerical_view_id=spec.primary_numerical_view.view_id,
        comparison_numerical_view_ids=(spec.refined_numerical_view.view_id,),
        receiver_criteria=tuple(criteria),
        independent_unit_ids=spec.refined_development_cell_ids,
        qualified=not reason_codes,
        reason_codes=tuple(sorted(reason_codes)),
    )


def build_gym_torax_method_config(
    qualification: ResponseAlgebraNumericalQualification,
) -> ResponseAlgebraMethodConfig:
    primary_equivalences = tuple(
        value.equivalence_width
        for value in qualification.receiver_criteria
        if value.coordinate_id in _PRIMARY_COORDINATE_IDS
    )
    if len(primary_equivalences) != len(_PRIMARY_COORDINATE_IDS):
        raise ValueError("Gym-TORAX numerical qualification omits an affine coordinate")
    primary_equivalence_rms = (
        sum((value * value for value in primary_equivalences), Decimal(0))
        / Decimal(len(primary_equivalences))
    ).sqrt()
    return ResponseAlgebraMethodConfig(
        config_id="method-config.gym-torax-response-algebra-v2",
        method_key="response-algebra.direct-affine-finite",
        method_version="1.0.0",
        primary_numerical_view_id=qualification.primary_numerical_view_id,
        primary_state_view_id=GYM_TORAX_RESPONSE_ALGEBRA_PRIMARY_VIEW_ID,
        augmented_state_view_id=None,
        full_state_view_id=GYM_TORAX_RESPONSE_ALGEBRA_FULL_VIEW_ID,
        receiver_criteria=qualification.receiver_criteria,
        confidence_level=Decimal("0.95"),
        bootstrap_replicates=5000,
        bootstrap_seed=260612923,
        affine_ridge=Decimal("0.00000001"),
        maximum_affine_closure_error=max(primary_equivalence_rms, Decimal("0.003")),
        maximum_stationarity_error=Decimal("0.35"),
        minimum_wrong_horizon_ratio=Decimal(2),
        minimum_stochastic_commutator=Decimal("0.01"),
        maximum_dose_scaling_relative_error=Decimal("0.30"),
        minimum_independent_units=8,
        require_exact_stage_value_equality=True,
        # Native requests/acceptances precede applied/realized receiver values by one
        # API second.  The exact offset is enforced in GymToraxActionDelivery.
        require_exact_stage_clock_equality=False,
    )


def gym_torax_source_contract() -> dict[str, object]:
    """Outcome-blind exact source/runtime/action semantic binding."""

    import importlib.metadata
    import inspect
    import platform

    from gymtorax.envs.base_env import BaseEnv  # type: ignore[import-untyped]
    from gymtorax.torax_wrapper.config_loader import (  # type: ignore[import-untyped]
        ConfigLoader,
    )

    if importlib.metadata.version("gymtorax") != GYM_TORAX_VERSION:
        raise ValueError("installed Gym-TORAX release differs")
    if importlib.metadata.version("torax") != TORAX_VERSION:
        raise ValueError("installed TORAX release differs")
    base_source = inspect.getsource(BaseEnv.step)
    config_source = inspect.getsource(ConfigLoader.get_current_action_values)
    if "self.torax_app.update_config(action)" not in base_source:
        raise ValueError("Gym-TORAX step no longer updates torax_app config")
    if (
        "actual_action_value = self.torax_app.config.get_current_action_values()"
        not in base_source
    ):
        raise ValueError("Gym-TORAX step no longer exposes accepted native actions")
    if "action.values" not in config_source:
        raise ValueError("Gym-TORAX accepted action accessor changed")
    payload: dict[str, object] = {
        "schema": "empirical-lawhood/gym-torax/response-algebra-source-contract",
        "environment_id": GYM_TORAX_ENVIRONMENT_ID,
        "gym_torax_materialization": GYM_TORAX_MATERIALIZATION,
        "gym_torax_source_commit": GYM_TORAX_SOURCE_COMMIT,
        "gym_torax_version": GYM_TORAX_VERSION,
        "torax_materialization": TORAX_MATERIALIZATION,
        "torax_version": TORAX_VERSION,
        "platform": platform.platform(),
        "action_semantics": {
            "accepted_source": "environment.torax_app.config.get_current_action_values",
            "applied_source": "two-breakpoint provider ramp endpoint at receiver clock",
            "ecrh_realized_source": "TORAX /scalars/P_ecrh_e in W",
            "generic_current_source": "TORAX /scalars/I_aux_generic retained in MA",
            "generic_power_realized_source": "TORAX /scalars/P_aux_generic_total in W",
            "ip_realized_source": "TORAX /scalars/Ip in A",
            "requested_source": "immutable complete schedule row at request clock",
        },
        "receiver_coordinate_semantics": {
            "endpoint_canonicalization": (
                "native radial endpoints within 32 float64 eps of 0/1 are canonicalized "
                "to exact 0/1 before volume-weighted shell integration"
            ),
            "nonfinite_nonmonotone_or_larger_endpoint_deviation": "rejected",
        },
        "base_step_sha256": sha256(base_source.encode()).hexdigest(),
        "accepted_accessor_sha256": sha256(config_source.encode()).hexdigest(),
        "reward_used": False,
    }
    return payload


def gym_torax_source_contract_sha256() -> str:
    return sha256(canonical_json_bytes(gym_torax_source_contract())).hexdigest()
