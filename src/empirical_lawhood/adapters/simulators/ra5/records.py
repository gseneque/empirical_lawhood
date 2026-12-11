# SPDX-License-Identifier: MPL-2.0
"""Strict successor records for deterministic Gym-TORAX response probes.

Scientific routines adapted from icf-yolo 0ce19a19, records.py.
"""

from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar, Final
from empirical_lawhood.science.records.serialization import (
    CanonicalRecord,
    require_sorted_unique_ids,
    validate_decimal,
    validate_nonempty,
    validate_stable_id,
)


GYM_TORAX_VERSION: Final = "1.1.1"


GYM_TORAX_SOURCE_COMMIT: Final = "8e6a62d7c78ab6ebcdc5ffa16e1499921ca5a6ac"


TORAX_VERSION: Final = "1.4.2"


GYM_TORAX_ENVIRONMENT_ID: Final = "gymtorax/IterHybrid-v0"


GYM_TORAX_RECEIVER_ID: Final = "gym-torax-six-volume-shell-profiles-v1"


GYM_TORAX_SHELL_EDGES: Final = tuple(
    Decimal(value)
    for value in (
        "0",
        "0.1666666666666666666666666667",
        "0.3333333333333333333333333333",
        "0.5",
        "0.6666666666666666666666666667",
        "0.8333333333333333333333333333",
        "1",
    )
)


GYM_TORAX_RECEIVER_COMPONENT_IDS: Final = tuple(
    f"{profile}-shell-{shell}"
    for profile in ("te", "ti", "ne", "q")
    for shell in range(1, 7)
)


class GymToraxPhase(StrEnum):
    DEVELOPMENT = "DEVELOPMENT"
    EVALUATION = "EVALUATION"
    P5_EVALUATION = "P5_EVALUATION"


class GymToraxPortKind(StrEnum):
    PLASMA_CURRENT = "PLASMA_CURRENT"
    GENERIC_HEATING_CURRENT = "GENERIC_HEATING_CURRENT"
    ECRH_HEATING = "ECRH_HEATING"


@dataclass(frozen=True, slots=True)
class GymToraxActionPort(CanonicalRecord):
    """One verified native schedule coordinate; auxiliary shape is fixed."""

    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/adapters/simulators/gym-torax/action-port"
    )

    port_id: str
    source_key: str
    kind: GymToraxPortKind
    native_unit: str
    lower_bound: Decimal
    upper_bound: Decimal
    vector_length: int
    fixed_location: Decimal | None
    fixed_width: Decimal | None

    def __post_init__(self) -> None:
        validate_stable_id(self.port_id, field_name="port_id")
        if self.source_key not in {"Ip", "NBI", "ECRH"}:
            raise ValueError("Gym-TORAX source_key is not a verified native port")
        validate_nonempty(self.native_unit, field_name="native_unit")
        validate_decimal(self.lower_bound, field_name="lower_bound")
        validate_decimal(self.upper_bound, field_name="upper_bound")
        if self.lower_bound >= self.upper_bound:
            raise ValueError("Gym-TORAX action bounds must increase")
        expected_length = 1 if self.source_key == "Ip" else 3
        if self.vector_length != expected_length:
            raise ValueError(
                "Gym-TORAX action vector length differs from the native port"
            )
        if self.source_key == "Ip":
            if self.fixed_location is not None or self.fixed_width is not None:
                raise ValueError("plasma current has no source location or width")
        else:
            if self.fixed_location is None or self.fixed_width is None:
                raise ValueError(
                    "heating ports require fixed source location and width"
                )
            for name, value in (
                ("fixed_location", self.fixed_location),
                ("fixed_width", self.fixed_width),
            ):
                validate_decimal(value, field_name=name, minimum=Decimal(0))
                if value > 1:
                    raise ValueError(f"{name} must not exceed one")


@dataclass(frozen=True, slots=True)
class GymToraxRequestedAction(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/adapters/simulators/gym-torax/requested-action"
    )

    port_id: str
    primary_value: Decimal
    native_unit: str

    def __post_init__(self) -> None:
        validate_stable_id(self.port_id, field_name="port_id")
        validate_decimal(self.primary_value, field_name="primary_value")
        validate_nonempty(self.native_unit, field_name="native_unit")


@dataclass(frozen=True, slots=True)
class GymToraxScheduleRow(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/adapters/simulators/gym-torax/schedule-row"
    )

    row_id: str
    request_clock_s: int
    actions: tuple[GymToraxRequestedAction, ...]

    def __post_init__(self) -> None:
        validate_stable_id(self.row_id, field_name="row_id")
        if self.request_clock_s < 0:
            raise ValueError("Gym-TORAX request clock must be nonnegative")
        require_sorted_unique_ids(
            self.actions, attribute="port_id", field_name="actions"
        )
        if tuple(value.port_id for value in self.actions) != ("ecrh", "ip", "nbi"):
            raise ValueError(
                "each Gym-TORAX schedule row requires exactly Ip, NBI and ECRH"
            )


@dataclass(frozen=True, slots=True)
class GymToraxParameterCell(CanonicalRecord):
    """One physical independent preparation unit."""

    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/adapters/simulators/gym-torax/parameter-cell"
    )

    cell_id: str
    phase: GymToraxPhase
    initial_temperature_scale: Decimal
    initial_density_nbar: Decimal
    bootstrap_multiplier: Decimal
    inner_transport_scale: Decimal

    def __post_init__(self) -> None:
        validate_stable_id(self.cell_id, field_name="cell_id")
        if self.phase is GymToraxPhase.P5_EVALUATION:
            raise ValueError("P0--P4 parameter cells cannot be labelled as P5")
        for name, value, lower, upper in (
            ("initial_temperature_scale", self.initial_temperature_scale, "0.9", "1.1"),
            ("initial_density_nbar", self.initial_density_nbar, "0.80", "0.90"),
            ("bootstrap_multiplier", self.bootstrap_multiplier, "0.9", "1.1"),
            ("inner_transport_scale", self.inner_transport_scale, "0.85", "1.15"),
        ):
            validate_decimal(value, field_name=name, minimum=Decimal(lower))
            if value > Decimal(upper):
                raise ValueError(f"{name} exceeds the frozen preparation envelope")


@dataclass(frozen=True, slots=True)
class GymToraxNumericalView(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/adapters/simulators/gym-torax/numerical-view"
    )

    view_id: str
    internal_timestep_s: Decimal
    radial_cells: int
    corrector_steps: int
    precision: str
    backend: str

    def __post_init__(self) -> None:
        validate_stable_id(self.view_id, field_name="view_id")
        if self.internal_timestep_s not in {
            Decimal("1"),
            Decimal("0.5"),
            Decimal("0.25"),
        }:
            raise ValueError("unsupported Gym-TORAX internal timestep")
        if self.radial_cells < 4 or self.corrector_steps < 0:
            raise ValueError("invalid Gym-TORAX numerical resolution")
        if self.precision != "float64" or self.backend != "cpu":
            raise ValueError("successor D1 contract is frozen to CPU float64")
