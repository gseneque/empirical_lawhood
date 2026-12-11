# SPDX-License-Identifier: MPL-2.0
"""Bounded PyBaMM V8 finite-response and state-closure experiment.

Scientific routines adapted from icf-yolo 0872aa23, pybamm_finite_response_v8.py.
"""

from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import math
import statistics
import time
from typing import Any, ClassVar, Sequence
import numpy as np
from empirical_lawhood.science.evidence.evidence import EvidenceCeiling, OutcomeAccess
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import (
    CanonicalRecord,
    require_sorted_unique_ids,
    require_sorted_unique_strings,
    validate_decimal,
    validate_stable_id,
)


PY8_VERSION = "26.6.2.0"


PY8_HORIZON_S = 900


PY8_TARGET_START_S = 300


PY8_TARGET_END_S = 600


PY8_BOUNDARIES_S = (0, 150, 300, 450, 600, 900)


PY8_MATERIALITY_AH = Decimal("0.001")


class Py8Stage(StrEnum):
    QUALIFICATION = "QUALIFICATION"
    DEVELOPMENT = "DEVELOPMENT"
    EVALUATION = "EVALUATION"
    P5_QUALIFICATION = "P5_QUALIFICATION"
    P5 = "P5"


class Py8CellRole(StrEnum):
    QUALIFICATION = "QUALIFICATION"
    DEVELOPMENT = "DEVELOPMENT"
    EVALUATION_PRIMARY = "EVALUATION_PRIMARY"
    EVALUATION_RESERVE = "EVALUATION_RESERVE"
    P5_EFFICACY = "P5_EFFICACY"
    P5_RESERVE = "P5_RESERVE"
    HOLD_CALIBRATION = "HOLD_CALIBRATION"
    HOLD_RESERVE = "HOLD_RESERVE"


class Py8Solver(StrEnum):
    CASADI = "CASADI"
    IDAKLU = "IDAKLU"


class Py8EpisodeDisposition(StrEnum):
    COMPLETE = "COMPLETE"
    SCIENTIFIC_PARTIAL = "SCIENTIFIC_PARTIAL"
    SIMULATOR_TERMINATED = "SIMULATOR_TERMINATED"
    NUMERICAL_INVALID = "NUMERICAL_INVALID"
    TECHNICAL_OBSERVATION_FAILURE = "TECHNICAL_OBSERVATION_FAILURE"
    UNEVALUABLE_OPERAND = "UNEVALUABLE_OPERAND"


@dataclass(frozen=True, slots=True)
class Py8NumericalView(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-view"

    view_id: str
    solver: Py8Solver
    nominal_output_interval_s: Decimal
    rtol: Decimal
    atol: Decimal
    spatial_points: int

    def __post_init__(self) -> None:
        validate_stable_id(self.view_id, field_name="view_id")
        if self.solver is Py8Solver.CASADI:
            expected = (
                "view.pybamm.casadi-coarse",
                Decimal(10),
                Decimal("1e-5"),
                Decimal("1e-6"),
                20,
            )
        else:
            expected = (
                "view.pybamm.idaklu-refined",
                Decimal(1),
                Decimal("1e-7"),
                Decimal("1e-8"),
                30,
            )
        if (
            self.view_id,
            self.nominal_output_interval_s,
            self.rtol,
            self.atol,
            self.spatial_points,
        ) != expected:
            raise ValueError("PyBaMM V8 numerical view changed")


def numerical_views() -> tuple[Py8NumericalView, ...]:
    return tuple(
        sorted(
            (
                Py8NumericalView(
                    view_id="view.pybamm.casadi-coarse",
                    solver=Py8Solver.CASADI,
                    nominal_output_interval_s=Decimal(10),
                    rtol=Decimal("1e-5"),
                    atol=Decimal("1e-6"),
                    spatial_points=20,
                ),
                Py8NumericalView(
                    view_id="view.pybamm.idaklu-refined",
                    solver=Py8Solver.IDAKLU,
                    nominal_output_interval_s=Decimal(1),
                    rtol=Decimal("1e-7"),
                    atol=Decimal("1e-8"),
                    spatial_points=30,
                ),
            ),
            key=lambda value: value.view_id,
        )
    )


@dataclass(frozen=True, slots=True)
class Py8ActionWord(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-word"

    word_id: str
    current_delta_a_by_interval: tuple[Decimal, ...]
    ambient_delta_k_by_interval: tuple[Decimal, ...]
    current_only_selection_eligible: bool
    future_falsifier: bool

    def __post_init__(self) -> None:
        validate_stable_id(self.word_id, field_name="word_id")
        if (
            len(self.current_delta_a_by_interval) != 5
            or len(self.ambient_delta_k_by_interval) != 5
        ):
            raise ValueError("PyBaMM V8 word must bind five half-open intervals")
        for value in (
            *self.current_delta_a_by_interval,
            *self.ambient_delta_k_by_interval,
        ):
            validate_decimal(value, field_name="action_delta")

    def values_at(self, request_clock_s: int) -> tuple[Decimal, Decimal]:
        if not 0 <= request_clock_s <= PY8_HORIZON_S:
            raise ValueError("PyBaMM action request leaves the frozen horizon")
        if request_clock_s == PY8_HORIZON_S:
            return Decimal(0), Decimal(0)
        index = next(
            value
            for value, stop in enumerate(PY8_BOUNDARIES_S[1:])
            if request_clock_s < stop
        )
        return (
            self.current_delta_a_by_interval[index],
            self.ambient_delta_k_by_interval[index],
        )


def _word(
    word_id: str,
    current: Sequence[str | int],
    ambient: Sequence[str | int],
    *,
    eligible: bool = False,
    future: bool = False,
) -> Py8ActionWord:
    return Py8ActionWord(
        word_id=word_id,
        current_delta_a_by_interval=tuple(Decimal(value) for value in current),
        ambient_delta_k_by_interval=tuple(Decimal(value) for value in ambient),
        current_only_selection_eligible=eligible,
        future_falsifier=future,
    )


def action_words() -> tuple[Py8ActionWord, ...]:
    zero = (0, 0, 0, 0, 0)
    values = (
        _word("word.py8.hold", zero, zero),
        _word(
            "word.py8.i-plus-quarter-300",
            ("0.25", "0.25", 0, 0, 0),
            zero,
            eligible=True,
        ),
        _word("word.py8.i-plus-half-300", ("0.5", "0.5", 0, 0, 0), zero, eligible=True),
        _word("word.py8.i-plus-one-150", (1, 0, 0, 0, 0), zero, eligible=True),
        _word("word.py8.i-plus-one-300", (1, 1, 0, 0, 0), zero, eligible=True),
        _word("word.py8.i-plus-one-600", (1, 1, 1, 1, 0), zero, eligible=True),
        _word("word.py8.i-minus-one-300", (-1, -1, 0, 0, 0), zero),
        _word("word.py8.t-plus-half-300", zero, ("0.5", "0.5", 0, 0, 0)),
        _word("word.py8.t-minus-half-300", zero, ("-0.5", "-0.5", 0, 0, 0)),
        _word(
            "word.py8.it-simultaneous-300",
            (1, 1, 0, 0, 0),
            ("0.5", "0.5", 0, 0, 0),
        ),
        _word("word.py8.i-then-t", (1, 0, 0, 0, 0), (0, "0.5", 0, 0, 0)),
        _word("word.py8.t-then-i", (0, 1, 0, 0, 0), ("0.5", 0, 0, 0, 0)),
        _word("word.py8.i-repeat", (1, 0, 1, 0, 0), zero),
        _word("word.py8.future-i-plus", (0, 0, 0, 0, 1), zero, future=True),
    )
    return tuple(sorted(values, key=lambda value: value.word_id))


PY8_WORD_IDS = tuple(value.word_id for value in action_words())


PY8_VIEW_IDS = tuple(value.view_id for value in numerical_views())


@dataclass(frozen=True, slots=True)
class Py8Cell(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-cell"

    cell_id: str
    stage: Py8Stage
    role: Py8CellRole
    initial_soc: Decimal
    initial_temperature_k: Decimal
    reserve: bool
    hold_calibration: bool

    def __post_init__(self) -> None:
        validate_stable_id(self.cell_id, field_name="cell_id")
        validate_decimal(self.initial_soc, field_name="initial_soc", minimum=Decimal(0))
        validate_decimal(
            self.initial_temperature_k,
            field_name="initial_temperature_k",
            minimum=Decimal(250),
        )
        expected_reserve = self.role in {
            Py8CellRole.EVALUATION_RESERVE,
            Py8CellRole.P5_RESERVE,
            Py8CellRole.HOLD_RESERVE,
        }
        expected_hold = self.role in {
            Py8CellRole.HOLD_CALIBRATION,
            Py8CellRole.HOLD_RESERVE,
        }
        if self.reserve != expected_reserve or self.hold_calibration != expected_hold:
            raise ValueError("PyBaMM V8 cell role flags differ")

    @property
    def inside_support(self) -> bool:
        return (
            Decimal("0.20") <= self.initial_soc <= Decimal("0.80")
            and Decimal("291.15") <= self.initial_temperature_k <= Decimal("297.15")
            and not self.hold_calibration
        )


@dataclass(frozen=True, slots=True)
class Py8StageConfig(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-stage-config"

    config_id: str
    design: ObjectIdentity
    stage: Py8Stage
    cells: tuple[Py8Cell, ...]
    primary_cell_ids: tuple[str, ...]
    reserve_cell_ids: tuple[str, ...]
    hold_calibration_cell_ids: tuple[str, ...]
    views: tuple[Py8NumericalView, ...]
    words: tuple[Py8ActionWord, ...]
    selected_word_id: str | None
    outcome_access: OutcomeAccess
    maximum_evidence_ceiling: EvidenceCeiling

    def __post_init__(self) -> None:
        validate_stable_id(self.config_id, field_name="config_id")
        require_sorted_unique_ids(self.cells, attribute="cell_id", field_name="cells")
        for name, values in (
            ("primary_cell_ids", self.primary_cell_ids),
            ("reserve_cell_ids", self.reserve_cell_ids),
            ("hold_calibration_cell_ids", self.hold_calibration_cell_ids),
        ):
            require_sorted_unique_strings(values, field_name=name)
        classified = (
            *self.primary_cell_ids,
            *self.reserve_cell_ids,
            *self.hold_calibration_cell_ids,
        )
        if (
            set(classified) != {value.cell_id for value in self.cells}
            or len(classified) != len(set(classified))
            or any(value.stage is not self.stage for value in self.cells)
            or tuple(value.view_id for value in self.views) != PY8_VIEW_IDS
        ):
            raise ValueError("PyBaMM V8 stage roster differs")

    @property
    def primary_episode_count(self) -> int:
        if self.stage in {
            Py8Stage.QUALIFICATION,
            Py8Stage.DEVELOPMENT,
            Py8Stage.EVALUATION,
        }:
            return len(self.primary_cell_ids) * 28
        if self.stage is Py8Stage.P5_QUALIFICATION:
            return 8
        return len(self.primary_cell_ids) * 4 + len(self.hold_calibration_cell_ids) * 2

    @property
    def maximum_episode_count(self) -> int:
        if self.stage is Py8Stage.EVALUATION:
            return self.primary_episode_count + len(self.reserve_cell_ids) * 28
        if self.stage is Py8Stage.P5:
            return self.primary_episode_count + 10
        return self.primary_episode_count


@dataclass(frozen=True, slots=True)
class Py8ActionLedgerRow(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-action-row"

    request_clock_s: int
    requested_current_delta_a: Decimal
    accepted_current_delta_a: Decimal
    applied_current_delta_a: Decimal
    realized_current_delta_a: Decimal
    requested_ambient_delta_k: Decimal
    accepted_ambient_delta_k: Decimal
    applied_ambient_delta_k: Decimal
    realized_ambient_delta_k: Decimal

    def __post_init__(self) -> None:
        if self.request_clock_s not in PY8_BOUNDARIES_S:
            raise ValueError("PyBaMM V8 action row leaves a frozen boundary")
        if not (
            self.requested_current_delta_a
            == self.accepted_current_delta_a
            == self.applied_current_delta_a
            == self.realized_current_delta_a
            and self.requested_ambient_delta_k
            == self.accepted_ambient_delta_k
            == self.applied_ambient_delta_k
            == self.realized_ambient_delta_k
        ):
            raise ValueError("PyBaMM V8 source input realization is not exact")


def action_ledger(word: Py8ActionWord) -> tuple[Py8ActionLedgerRow, ...]:
    values = []
    for boundary in PY8_BOUNDARIES_S:
        current, ambient = word.values_at(boundary)
        values.append(
            Py8ActionLedgerRow(
                request_clock_s=boundary,
                requested_current_delta_a=current,
                accepted_current_delta_a=current,
                applied_current_delta_a=current,
                realized_current_delta_a=current,
                requested_ambient_delta_k=ambient,
                accepted_ambient_delta_k=ambient,
                applied_ambient_delta_k=ambient,
                realized_ambient_delta_k=ambient,
            )
        )
    return tuple(values)


@dataclass(frozen=True, slots=True)
class Py8CapturedEpisode(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-episode"

    episode_id: str
    config: ObjectIdentity
    cell: ObjectIdentity
    view: ObjectIdentity
    word: ObjectIdentity
    time_s: tuple[Decimal, ...]
    discharge_capacity_ah: tuple[Decimal, ...]
    cell_temperature_k: tuple[Decimal, ...]
    terminal_voltage_v: tuple[Decimal, ...]
    total_heating_w_m3: tuple[Decimal, ...]
    negative_stoichiometry: tuple[Decimal, ...]
    positive_stoichiometry: tuple[Decimal, ...]
    soc_coordinate: tuple[Decimal, ...]
    source_current_a: tuple[Decimal, ...]
    source_ambient_temperature_k: tuple[Decimal, ...]
    checkpoint_state_y: tuple[Decimal, ...]
    checkpoint_state_clock_s: int | None
    action_rows: tuple[Py8ActionLedgerRow, ...]
    perturbation_current_throughput_a_s: Decimal
    termination: str
    disposition: Py8EpisodeDisposition
    reason_codes: tuple[str, ...]
    runtime_seconds: Decimal
    outcome_access: OutcomeAccess

    def __post_init__(self) -> None:
        validate_stable_id(self.episode_id, field_name="episode_id")
        require_sorted_unique_strings(self.reason_codes, field_name="reason_codes")
        lengths = {
            len(value)
            for value in (
                self.time_s,
                self.discharge_capacity_ah,
                self.cell_temperature_k,
                self.terminal_voltage_v,
                self.total_heating_w_m3,
                self.negative_stoichiometry,
                self.positive_stoichiometry,
                self.soc_coordinate,
                self.source_current_a,
                self.source_ambient_temperature_k,
            )
        }
        if len(lengths) != 1:
            raise ValueError("PyBaMM V8 episode arrays differ in length")
        if self.disposition is Py8EpisodeDisposition.COMPLETE:
            if (
                not self.time_s
                or self.time_s[0] != 0
                or self.time_s[-1] != PY8_HORIZON_S
                or self.checkpoint_state_clock_s != PY8_TARGET_START_S
                or not self.checkpoint_state_y
                or self.termination != "final time"
                or len(self.action_rows) != len(PY8_BOUNDARIES_S)
                or self.reason_codes
            ):
                raise ValueError("complete PyBaMM V8 episode is incomplete")


@dataclass(frozen=True, slots=True)
class Py8RestartResult(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-restart-result"

    restart_id: str
    config: ObjectIdentity
    cell_id: str
    view_id: str
    selected_word_id: str
    donor_cell_id: str
    donor_word_id: str
    time_s: tuple[Decimal, ...]
    actual_capacity_ah: tuple[Decimal, ...]
    exact_capacity_ah: tuple[Decimal, ...]
    reduced_capacity_ah: tuple[Decimal, ...]
    actual_temperature_k: tuple[Decimal, ...]
    exact_temperature_k: tuple[Decimal, ...]
    reduced_temperature_k: tuple[Decimal, ...]
    actual_voltage_v: tuple[Decimal, ...]
    exact_voltage_v: tuple[Decimal, ...]
    reduced_voltage_v: tuple[Decimal, ...]
    exact_maximum_operational_error: Decimal | None
    reduced_maximum_operational_error: Decimal | None
    exact_restart_complete: bool
    reduced_restart_complete: bool
    reason_codes: tuple[str, ...]
    runtime_seconds: Decimal
    outcome_access: OutcomeAccess


def _decimal(value: float) -> Decimal:
    if not math.isfinite(value):
        raise ValueError("PyBaMM V8 produced a nonfinite scalar")
    return Decimal(f"{value:.15g}")


def _values(solution: Any, variable: str, times: np.ndarray) -> np.ndarray:
    values = np.asarray(solution[variable](times), dtype=np.float64).reshape(-1)
    if values.size != times.size or not np.all(np.isfinite(values)):
        raise RuntimeError(f"PyBaMM V8 variable {variable!r} is invalid")
    return values


def _runtime_objects(
    cell: Py8Cell,
    view: Py8NumericalView,
) -> tuple[Any, Any]:
    import pybamm  # type: ignore[import-untyped]

    if pybamm.__version__ != PY8_VERSION:
        raise RuntimeError("installed PyBaMM differs from the V8 denominator")
    model = pybamm.lithium_ion.SPMe(options={"thermal": "lumped"})
    parameters = pybamm.ParameterValues("Chen2020")
    parameters["Current function [A]"] = "[input]"
    parameters["Ambient temperature [K]"] = "[input]"
    parameters["Initial temperature [K]"] = float(cell.initial_temperature_k)
    if view.solver is Py8Solver.CASADI:
        solver = pybamm.CasadiSolver(
            mode="safe",
            rtol=float(view.rtol),
            atol=float(view.atol),
        )
    else:
        solver = pybamm.IDAKLUSolver(
            rtol=float(view.rtol),
            atol=float(view.atol),
        )
    points = view.spatial_points
    simulation = pybamm.Simulation(
        model,
        parameter_values=parameters,
        solver=solver,
        var_pts={
            "x_n": points,
            "x_s": points,
            "x_p": points,
            "r_n": points,
            "r_p": points,
        },
    )
    return pybamm, simulation


def _inputs(
    cell: Py8Cell,
    current_delta_a: Decimal,
    ambient_delta_k: Decimal,
) -> dict[str, float]:
    return {
        "Current function [A]": float(current_delta_a),
        "Ambient temperature [K]": float(cell.initial_temperature_k + ambient_delta_k),
    }


def _step_schedule(
    *,
    cell: Py8Cell,
    view: Py8NumericalView,
    word: Py8ActionWord,
    stop_s: int = PY8_HORIZON_S,
) -> tuple[Any, Any, Any]:
    pybamm, simulation = _runtime_objects(cell, view)
    current, ambient = word.values_at(0)
    simulation.build(
        initial_soc=float(cell.initial_soc),
        inputs=_inputs(cell, current, ambient),
    )
    checkpoint = None
    interval = float(view.nominal_output_interval_s)
    for start, stop in zip(
        PY8_BOUNDARIES_S[:-1],
        PY8_BOUNDARIES_S[1:],
        strict=True,
    ):
        if start >= stop_s:
            break
        segment_stop = min(stop, stop_s)
        current, ambient = word.values_at(start)
        duration = segment_stop - start
        t_eval = np.arange(0.0, duration + interval, interval, dtype=np.float64)
        if t_eval[-1] > duration:
            t_eval[-1] = float(duration)
        t_eval = np.unique(t_eval)
        simulation.step(
            duration,
            t_eval=t_eval,
            inputs=_inputs(cell, current, ambient),
        )
        if segment_stop == PY8_TARGET_START_S:
            checkpoint = simulation.solution.last_state
        if segment_stop == stop_s:
            break
    if checkpoint is None and stop_s >= PY8_TARGET_START_S:
        raise RuntimeError("PyBaMM V8 checkpoint was not captured")
    return pybamm, simulation, checkpoint


def acquire_episode(
    *,
    config: Py8StageConfig,
    cell_id: str,
    view_id: str,
    word_id: str,
    episode_identity_suffix: str | None = None,
) -> Py8CapturedEpisode:
    cell = next(value for value in config.cells if value.cell_id == cell_id)
    view = next(value for value in config.views if value.view_id == view_id)
    word = next(value for value in config.words if value.word_id == word_id)
    start_time = time.monotonic()
    reason_codes: set[str] = set()
    disposition = Py8EpisodeDisposition.COMPLETE
    termination = "not-started"
    times = np.asarray([], dtype=np.float64)
    arrays: dict[str, np.ndarray] = {}
    checkpoint_y: tuple[Decimal, ...] = ()
    try:
        _, simulation, checkpoint = _step_schedule(
            cell=cell,
            view=view,
            word=word,
        )
        solution = simulation.solution
        termination = str(solution.termination)
        times = np.asarray(solution.t, dtype=np.float64)
        names = {
            "capacity": "Discharge capacity [A.h]",
            "temperature": "Volume-averaged cell temperature [K]",
            "voltage": "Terminal voltage [V]",
            "heating": "Volume-averaged total heating [W.m-3]",
            "negative": "Average negative particle stoichiometry",
            "positive": "Average positive particle stoichiometry",
        }
        arrays = {key: _values(solution, name, times) for key, name in names.items()}
        capacity_parameter = 5.0
        arrays["soc"] = (
            float(cell.initial_soc) - arrays["capacity"] / capacity_parameter
        )
        arrays["current"] = np.asarray(
            [
                float(word.values_at(min(int(value), PY8_HORIZON_S))[0])
                for value in times
            ],
            dtype=np.float64,
        )
        arrays["ambient"] = np.asarray(
            [
                float(
                    cell.initial_temperature_k
                    + word.values_at(min(int(value), PY8_HORIZON_S))[1]
                )
                for value in times
            ],
            dtype=np.float64,
        )
        checkpoint_values = np.asarray(checkpoint.y, dtype=np.float64).reshape(-1)
        if not np.all(np.isfinite(checkpoint_values)):
            raise RuntimeError("PyBaMM V8 checkpoint state is nonfinite")
        checkpoint_y = tuple(_decimal(float(value)) for value in checkpoint_values)
        if termination != "final time" or not math.isclose(
            float(times[-1]),
            PY8_HORIZON_S,
            abs_tol=1e-8,
        ):
            disposition = Py8EpisodeDisposition.SIMULATOR_TERMINATED
            reason_codes.add("SIMULATOR_TERMINATED_BEFORE_HORIZON")
    except Exception as error:
        disposition = (
            Py8EpisodeDisposition.SCIENTIFIC_PARTIAL
            if times.size
            else Py8EpisodeDisposition.TECHNICAL_OBSERVATION_FAILURE
        )
        reason_codes.add(f"PYBAMM_{type(error).__name__.upper()}")
        termination = f"error:{type(error).__name__}"
    token = (
        f"{config.stage.value.lower()}.{cell_id.removeprefix('cell.ose-v8.pybamm.')}."
        f"{view_id.removeprefix('view.pybamm.')}."
        f"{word_id.removeprefix('word.py8.')}"
    )
    if episode_identity_suffix is not None:
        validate_stable_id(
            episode_identity_suffix,
            field_name="episode_identity_suffix",
        )
        token = f"{token}.{episode_identity_suffix}"
    ledger = action_ledger(word)
    throughput = sum(
        (
            abs(row.applied_current_delta_a) * Decimal(stop - start)
            for row, start, stop in zip(
                ledger[:-1],
                PY8_BOUNDARIES_S[:-1],
                PY8_BOUNDARIES_S[1:],
                strict=True,
            )
        ),
        start=Decimal(0),
    )

    def encode(key: str) -> tuple[Decimal, ...]:
        return tuple(_decimal(float(value)) for value in arrays.get(key, ()))

    return Py8CapturedEpisode(
        episode_id=f"episode.ose-v8.pybamm.{token}",
        config=ObjectIdentity.from_record(config.config_id, config),
        cell=ObjectIdentity.from_record(cell.cell_id, cell),
        view=ObjectIdentity.from_record(view.view_id, view),
        word=ObjectIdentity.from_record(word.word_id, word),
        time_s=tuple(_decimal(float(value)) for value in times),
        discharge_capacity_ah=encode("capacity"),
        cell_temperature_k=encode("temperature"),
        terminal_voltage_v=encode("voltage"),
        total_heating_w_m3=encode("heating"),
        negative_stoichiometry=encode("negative"),
        positive_stoichiometry=encode("positive"),
        soc_coordinate=encode("soc"),
        source_current_a=encode("current"),
        source_ambient_temperature_k=encode("ambient"),
        checkpoint_state_y=checkpoint_y,
        checkpoint_state_clock_s=(PY8_TARGET_START_S if checkpoint_y else None),
        action_rows=ledger,
        perturbation_current_throughput_a_s=throughput,
        termination=termination,
        disposition=disposition,
        reason_codes=tuple(sorted(reason_codes)),
        runtime_seconds=_decimal(time.monotonic() - start_time),
        outcome_access=config.outcome_access,
    )


@dataclass(frozen=True, slots=True)
class Py8EpisodeSummary(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-summary"

    summary_id: str
    episode: ObjectIdentity
    cell_id: str
    view_id: str
    word_id: str
    target_capacity_mean_ah: Decimal | None
    target_temperature_maximum_k: Decimal | None
    target_voltage_minimum_v: Decimal | None
    target_voltage_maximum_v: Decimal | None
    all_clock_capacity_minimum_ah: Decimal | None
    all_clock_temperature_minimum_k: Decimal | None
    all_clock_temperature_maximum_k: Decimal | None
    all_clock_voltage_minimum_v: Decimal | None
    all_clock_voltage_maximum_v: Decimal | None
    perturbation_current_throughput_a_s: Decimal
    delivery_exact: bool
    receiver_valid: bool
    sink_pass: bool
    effort_pass: bool
    complete: bool
    reason_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Py8WordContrast(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-contrast"

    contrast_id: str
    cell_id: str
    view_id: str
    word_id: str
    capacity_effect_ah: Decimal | None
    temperature_effect_k: Decimal | None
    voltage_effect_v: Decimal | None
    first_response_clock_s: Decimal | None
    target_cutoff_max_abs_future_effect: Decimal | None
    complete_pair: bool
    delivery_exact: bool
    non_target_gates_pass: bool
    reason_codes: tuple[str, ...]


def summarize_episode(episode: Py8CapturedEpisode) -> Py8EpisodeSummary:
    reasons: set[str] = set()
    complete = episode.disposition is Py8EpisodeDisposition.COMPLETE
    if not complete:
        reasons.add(episode.disposition.value)
    times = np.asarray([float(value) for value in episode.time_s], dtype=np.float64)
    capacity = np.asarray(
        [float(value) for value in episode.discharge_capacity_ah],
        dtype=np.float64,
    )
    temperature = np.asarray(
        [float(value) for value in episode.cell_temperature_k],
        dtype=np.float64,
    )
    voltage = np.asarray(
        [float(value) for value in episode.terminal_voltage_v],
        dtype=np.float64,
    )
    valid = (
        complete
        and times.size > 1
        and capacity.size == times.size
        and np.all(np.isfinite([*capacity, *temperature, *voltage]))
    )
    target = (times > PY8_TARGET_START_S) & (times <= PY8_TARGET_END_S)
    target_valid = valid and bool(np.any(target))
    delivery = all(
        row.requested_current_delta_a
        == row.accepted_current_delta_a
        == row.applied_current_delta_a
        == row.realized_current_delta_a
        and row.requested_ambient_delta_k
        == row.accepted_ambient_delta_k
        == row.applied_ambient_delta_k
        == row.realized_ambient_delta_k
        for row in episode.action_rows
    )
    receiver_valid = bool(valid and target_valid)
    sink_pass = bool(
        valid
        and float(np.min(capacity)) >= 0
        and float(np.min(temperature)) >= 273.15
        and float(np.max(temperature)) <= 333.15
        and float(np.min(voltage)) >= 2.5
        and float(np.max(voltage)) <= 4.2
    )
    effort = episode.perturbation_current_throughput_a_s <= Decimal(1000)
    if not delivery:
        reasons.add("ACTION_DELIVERY_NOT_EXACT")
    if not receiver_valid:
        reasons.add("RECEIVER_INVALID")
    if not sink_pass:
        reasons.add("RECEIVER_OR_PHYSICAL_SINK_FAILED")
    if not effort:
        reasons.add("CURRENT_THROUGHPUT_EXCEEDED")

    def statistic(values: np.ndarray, method: str) -> Decimal | None:
        if not target_valid:
            return None
        selected = values[target] if method.startswith("target") else values
        if method.endswith("mean"):
            return _decimal(float(np.mean(selected)))
        if method.endswith("min"):
            return _decimal(float(np.min(selected)))
        return _decimal(float(np.max(selected)))

    return Py8EpisodeSummary(
        summary_id=f"summary.{episode.episode_id.removeprefix('episode.')}",
        episode=ObjectIdentity.from_record(episode.episode_id, episode),
        cell_id=episode.cell.object_id,
        view_id=episode.view.object_id,
        word_id=episode.word.object_id,
        target_capacity_mean_ah=statistic(capacity, "target-mean"),
        target_temperature_maximum_k=statistic(temperature, "target-max"),
        target_voltage_minimum_v=statistic(voltage, "target-min"),
        target_voltage_maximum_v=statistic(voltage, "target-max"),
        all_clock_capacity_minimum_ah=statistic(capacity, "all-min"),
        all_clock_temperature_minimum_k=statistic(temperature, "all-min"),
        all_clock_temperature_maximum_k=statistic(temperature, "all-max"),
        all_clock_voltage_minimum_v=statistic(voltage, "all-min"),
        all_clock_voltage_maximum_v=statistic(voltage, "all-max"),
        perturbation_current_throughput_a_s=(
            episode.perturbation_current_throughput_a_s
        ),
        delivery_exact=delivery,
        receiver_valid=receiver_valid,
        sink_pass=sink_pass,
        effort_pass=effort,
        complete=complete,
        reason_codes=tuple(sorted(reasons)),
    )


def summarize_contrasts(
    episodes: Sequence[Py8CapturedEpisode],
) -> tuple[tuple[Py8EpisodeSummary, ...], tuple[Py8WordContrast, ...]]:
    summaries = tuple(
        sorted(
            (summarize_episode(value) for value in episodes),
            key=lambda value: value.summary_id,
        )
    )
    by_episode = {
        (value.cell.object_id, value.view.object_id, value.word.object_id): value
        for value in episodes
    }
    by_summary = {
        (value.cell_id, value.view_id, value.word_id): value for value in summaries
    }
    contrasts = []
    keys = sorted({(value.cell.object_id, value.view.object_id) for value in episodes})
    for cell_id, view_id in keys:
        hold_episode = by_episode.get((cell_id, view_id, "word.py8.hold"))
        hold_summary = by_summary.get((cell_id, view_id, "word.py8.hold"))
        for word_id in PY8_WORD_IDS:
            if word_id == "word.py8.hold":
                continue
            episode = by_episode.get((cell_id, view_id, word_id))
            summary = by_summary.get((cell_id, view_id, word_id))
            complete = (
                episode is not None
                and hold_episode is not None
                and summary is not None
                and hold_summary is not None
                and episode.disposition is Py8EpisodeDisposition.COMPLETE
                and hold_episode.disposition is Py8EpisodeDisposition.COMPLETE
                and summary.target_capacity_mean_ah is not None
                and hold_summary.target_capacity_mean_ah is not None
            )
            capacity_effect = temperature_effect = voltage_effect = None
            first_response = future_effect = None
            reasons: set[str] = set()
            if complete:
                assert episode is not None
                assert hold_episode is not None
                assert summary is not None
                assert hold_summary is not None
                assert summary.target_capacity_mean_ah is not None
                assert hold_summary.target_capacity_mean_ah is not None
                capacity_effect = (
                    summary.target_capacity_mean_ah
                    - hold_summary.target_capacity_mean_ah
                )
                temperature_effect = (
                    summary.target_temperature_maximum_k
                    - hold_summary.target_temperature_maximum_k
                    if summary.target_temperature_maximum_k is not None
                    and hold_summary.target_temperature_maximum_k is not None
                    else None
                )
                voltage_effect = (
                    summary.target_voltage_minimum_v
                    - hold_summary.target_voltage_minimum_v
                    if summary.target_voltage_minimum_v is not None
                    and hold_summary.target_voltage_minimum_v is not None
                    else None
                )
                action_times = np.asarray(
                    [float(value) for value in episode.time_s],
                    dtype=np.float64,
                )
                action_capacity = np.asarray(
                    [float(value) for value in episode.discharge_capacity_ah],
                    dtype=np.float64,
                )
                hold_times = np.asarray(
                    [float(value) for value in hold_episode.time_s],
                    dtype=np.float64,
                )
                hold_capacity = np.interp(
                    action_times,
                    hold_times,
                    np.asarray(
                        [float(value) for value in hold_episode.discharge_capacity_ah],
                        dtype=np.float64,
                    ),
                )
                difference = np.abs(action_capacity - hold_capacity)
                observed = np.flatnonzero(difference > 1e-10)
                first_response = (
                    _decimal(float(action_times[observed[0]]))
                    if observed.size
                    else None
                )
                cutoff = action_times <= PY8_TARGET_END_S
                future_effect = _decimal(float(np.max(difference[cutoff])))
            else:
                reasons.add("PAIR_INCOMPLETE")
            delivery = bool(
                summary
                and hold_summary
                and summary.delivery_exact
                and hold_summary.delivery_exact
            )
            gates = bool(
                summary
                and hold_summary
                and summary.receiver_valid
                and hold_summary.receiver_valid
                and summary.sink_pass
                and hold_summary.sink_pass
                and summary.effort_pass
                and hold_summary.effort_pass
            )
            if not delivery:
                reasons.add("DELIVERY_INVALID")
            if not gates:
                reasons.add("NON_TARGET_GATE_FAILED")
            contrasts.append(
                Py8WordContrast(
                    contrast_id=(
                        f"contrast.ose-v8.pybamm."
                        f"{cell_id.removeprefix('cell.ose-v8.pybamm.')}."
                        f"{view_id.removeprefix('view.pybamm.')}."
                        f"{word_id.removeprefix('word.py8.')}"
                    ),
                    cell_id=cell_id,
                    view_id=view_id,
                    word_id=word_id,
                    capacity_effect_ah=capacity_effect,
                    temperature_effect_k=temperature_effect,
                    voltage_effect_v=voltage_effect,
                    first_response_clock_s=first_response,
                    target_cutoff_max_abs_future_effect=future_effect,
                    complete_pair=complete,
                    delivery_exact=delivery,
                    non_target_gates_pass=gates,
                    reason_codes=tuple(sorted(reasons)),
                )
            )
    return summaries, tuple(sorted(contrasts, key=lambda value: value.contrast_id))


@dataclass(frozen=True, slots=True)
class Py8DevelopmentWordScore(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/adapters/ose-v8-pybamm-development-score"

    word_id: str
    positive_counts: tuple[tuple[str, int], ...]
    medians_ah: tuple[tuple[str, Decimal], ...]
    robust_median_ah: Decimal | None
    eligible: bool
    reason_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Py8DevelopmentDecision(CanonicalRecord):
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/adapters/ose-v8-pybamm-development-decision"
    )

    decision_id: str
    config: ObjectIdentity
    scores: tuple[Py8DevelopmentWordScore, ...]
    selected_word_id: str | None
    reason_codes: tuple[str, ...]
    outcome_access: OutcomeAccess
    maximum_evidence_ceiling: EvidenceCeiling


def adjudicate_development(
    config: Py8StageConfig,
    contrasts: Sequence[Py8WordContrast],
) -> Py8DevelopmentDecision:
    if config.stage is not Py8Stage.DEVELOPMENT:
        raise ValueError("PyBaMM V8 development adjudicator requires development")
    contrast_map = {
        (value.cell_id, value.view_id, value.word_id): value for value in contrasts
    }
    scores = []
    for word in config.words:
        if not word.current_only_selection_eligible:
            continue
        reasons: set[str] = set()
        counts = []
        medians = []
        for view_id in PY8_VIEW_IDS:
            values = [
                contrast_map.get((cell_id, view_id, word.word_id))
                for cell_id in config.primary_cell_ids
            ]
            effects = [
                value.capacity_effect_ah
                for value in values
                if value is not None
                and value.complete_pair
                and value.delivery_exact
                and value.non_target_gates_pass
                and value.capacity_effect_ah is not None
            ]
            count = sum(value > 0 for value in effects)
            median = (
                Decimal(str(statistics.median(map(float, effects))))
                if len(effects) == 8
                else Decimal(0)
            )
            counts.append((view_id, count))
            medians.append((view_id, median))
            if len(effects) != 8:
                reasons.add(f"{view_id}_INCOMPLETE")
            if count < 7:
                reasons.add(f"{view_id}_POSITIVE_COUNT_BELOW_SEVEN")
            if median <= PY8_MATERIALITY_AH:
                reasons.add(f"{view_id}_MEDIAN_BELOW_MATERIALITY")
        future_valid = all(
            (value := contrast_map.get((cell_id, view_id, "word.py8.future-i-plus")))
            is not None
            and value.complete_pair
            and value.delivery_exact
            and value.target_cutoff_max_abs_future_effect is not None
            and value.target_cutoff_max_abs_future_effect <= Decimal("1e-10")
            for cell_id in config.primary_cell_ids
            for view_id in PY8_VIEW_IDS
        )
        if not future_valid:
            reasons.add("FUTURE_ACTION_CAUSAL_FALSIFIER")
        robust = min((value for _, value in medians), default=Decimal(0))
        scores.append(
            Py8DevelopmentWordScore(
                word_id=word.word_id,
                positive_counts=tuple(counts),
                medians_ah=tuple(medians),
                robust_median_ah=robust,
                eligible=not reasons,
                reason_codes=tuple(sorted(reasons)),
            )
        )
    eligible = [value for value in scores if value.eligible]
    selected = (
        sorted(
            eligible,
            key=lambda value: (
                -(value.robust_median_ah or Decimal("-Infinity")),
                value.word_id,
            ),
        )[0].word_id
        if eligible
        else None
    )
    return Py8DevelopmentDecision(
        decision_id="decision.ose-v8.pybamm-development-v1",
        config=ObjectIdentity.from_record(config.config_id, config),
        scores=tuple(sorted(scores, key=lambda value: value.word_id)),
        selected_word_id=selected,
        reason_codes=(() if selected else ("NO_ELIGIBLE_CURRENT_WORD",)),
        outcome_access=OutcomeAccess.DEVELOPMENT_VISIBLE,
        maximum_evidence_ceiling=EvidenceCeiling.NON_PROMOTABLE,
    )


def _fabricated_solution(
    pybamm: Any,
    template_state: Any,
    state_y: Sequence[Decimal],
) -> Any:
    values = np.asarray([float(value) for value in state_y], dtype=np.float64).reshape(
        -1,
        1,
    )
    model = template_state.all_models[-1]
    inputs = template_state.all_inputs[-1]
    return pybamm.Solution(
        [np.asarray([float(PY8_TARGET_START_S)], dtype=np.float64)],
        [values],
        [model],
        [inputs],
        termination="final time",
        check_solution=False,
    )


def acquire_restart_result(
    *,
    evaluation_config: Py8StageConfig,
    evaluation_episode: Py8CapturedEpisode,
    donor_episode: Py8CapturedEpisode,
) -> Py8RestartResult:
    start_time = time.monotonic()
    if (
        evaluation_config.stage not in {Py8Stage.QUALIFICATION, Py8Stage.EVALUATION}
        or (
            evaluation_config.stage is Py8Stage.EVALUATION
            and evaluation_episode.word.object_id != evaluation_config.selected_word_id
        )
        or donor_episode.view.object_id != evaluation_episode.view.object_id
    ):
        raise ValueError("PyBaMM restart binds an incompatible evaluation episode")
    cell = next(
        value
        for value in evaluation_config.cells
        if value.cell_id == evaluation_episode.cell.object_id
    )
    view = next(
        value
        for value in evaluation_config.views
        if value.view_id == evaluation_episode.view.object_id
    )
    word = next(
        value
        for value in evaluation_config.words
        if value.word_id == evaluation_episode.word.object_id
    )
    reasons: set[str] = set()
    exact_complete = reduced_complete = False
    clock = np.arange(
        PY8_TARGET_START_S,
        PY8_TARGET_END_S + float(view.nominal_output_interval_s),
        float(view.nominal_output_interval_s),
        dtype=np.float64,
    )
    clock[-1] = float(PY8_TARGET_END_S)
    actual_capacity = actual_temperature = actual_voltage = np.asarray([])
    exact_capacity = exact_temperature = exact_voltage = np.asarray([])
    reduced_capacity = reduced_temperature = reduced_voltage = np.asarray([])
    exact_error = reduced_error = None
    try:
        pybamm, actual_simulation, prefix = _step_schedule(
            cell=cell,
            view=view,
            word=word,
            stop_s=PY8_TARGET_START_S,
        )
        relative = clock - PY8_TARGET_START_S
        actual_solution = actual_simulation.step(
            PY8_TARGET_END_S - PY8_TARGET_START_S,
            t_eval=relative,
            starting_solution=prefix,
            inputs=_inputs(cell, Decimal(0), Decimal(0)),
        )
        actual_capacity = _values(
            actual_solution,
            "Discharge capacity [A.h]",
            clock,
        )
        actual_temperature = _values(
            actual_solution,
            "Volume-averaged cell temperature [K]",
            clock,
        )
        actual_voltage = _values(actual_solution, "Terminal voltage [V]", clock)
        _, exact_simulation = _runtime_objects(cell, view)
        exact_simulation.build(
            initial_soc=float(cell.initial_soc),
            inputs=_inputs(cell, Decimal(0), Decimal(0)),
        )
        exact_start = _fabricated_solution(
            pybamm,
            prefix,
            evaluation_episode.checkpoint_state_y,
        )
        exact_solution = exact_simulation.step(
            PY8_TARGET_END_S - PY8_TARGET_START_S,
            t_eval=relative,
            starting_solution=exact_start,
            inputs=_inputs(cell, Decimal(0), Decimal(0)),
        )
        exact_capacity = _values(
            exact_solution,
            "Discharge capacity [A.h]",
            clock,
        )
        exact_temperature = _values(
            exact_solution,
            "Volume-averaged cell temperature [K]",
            clock,
        )
        exact_voltage = _values(exact_solution, "Terminal voltage [V]", clock)
        exact_complete = str(exact_solution.termination) == "final time"
        exact_error = _decimal(
            float(
                max(
                    np.max(np.abs(exact_capacity - actual_capacity)),
                    np.max(np.abs(exact_temperature - actual_temperature)),
                    np.max(np.abs(exact_voltage - actual_voltage)),
                )
            )
        )
        _, reduced_simulation = _runtime_objects(cell, view)
        reduced_simulation.build(
            initial_soc=float(cell.initial_soc),
            inputs=_inputs(cell, Decimal(0), Decimal(0)),
        )
        reduced_start = _fabricated_solution(
            pybamm,
            prefix,
            donor_episode.checkpoint_state_y,
        )
        reduced_solution = reduced_simulation.step(
            PY8_TARGET_END_S - PY8_TARGET_START_S,
            t_eval=relative,
            starting_solution=reduced_start,
            inputs=_inputs(cell, Decimal(0), Decimal(0)),
        )
        reduced_capacity = _values(
            reduced_solution,
            "Discharge capacity [A.h]",
            clock,
        )
        reduced_temperature = _values(
            reduced_solution,
            "Volume-averaged cell temperature [K]",
            clock,
        )
        reduced_voltage = _values(reduced_solution, "Terminal voltage [V]", clock)
        reduced_complete = str(reduced_solution.termination) == "final time"
        reduced_error = _decimal(
            float(
                max(
                    np.max(np.abs(reduced_capacity - actual_capacity)),
                    np.max(np.abs(reduced_temperature - actual_temperature)),
                    np.max(np.abs(reduced_voltage - actual_voltage)),
                )
            )
        )
    except Exception as error:
        reasons.add(f"RESTART_{type(error).__name__.upper()}")
    if not exact_complete:
        reasons.add("EXACT_RESTART_INCOMPLETE")
    if not reduced_complete:
        reasons.add("REDUCED_RESTART_INCOMPLETE")

    def encode(values: np.ndarray) -> tuple[Decimal, ...]:
        return tuple(_decimal(float(value)) for value in values)

    return Py8RestartResult(
        restart_id=(
            f"restart.ose-v8.pybamm."
            f"{evaluation_episode.cell.object_id.removeprefix('cell.ose-v8.pybamm.')}."
            f"{evaluation_episode.view.object_id.removeprefix('view.pybamm.')}"
        ),
        config=ObjectIdentity.from_record(
            evaluation_config.config_id,
            evaluation_config,
        ),
        cell_id=evaluation_episode.cell.object_id,
        view_id=evaluation_episode.view.object_id,
        selected_word_id=evaluation_episode.word.object_id,
        donor_cell_id=donor_episode.cell.object_id,
        donor_word_id=donor_episode.word.object_id,
        time_s=encode(clock),
        actual_capacity_ah=encode(actual_capacity),
        exact_capacity_ah=encode(exact_capacity),
        reduced_capacity_ah=encode(reduced_capacity),
        actual_temperature_k=encode(actual_temperature),
        exact_temperature_k=encode(exact_temperature),
        reduced_temperature_k=encode(reduced_temperature),
        actual_voltage_v=encode(actual_voltage),
        exact_voltage_v=encode(exact_voltage),
        reduced_voltage_v=encode(reduced_voltage),
        exact_maximum_operational_error=exact_error,
        reduced_maximum_operational_error=reduced_error,
        exact_restart_complete=exact_complete,
        reduced_restart_complete=reduced_complete,
        reason_codes=tuple(sorted(reasons)),
        runtime_seconds=_decimal(time.monotonic() - start_time),
        outcome_access=evaluation_config.outcome_access,
    )
