# SPDX-License-Identifier: MPL-2.0
"""Immutable nonadaptive action schedules for paired Gym-TORAX probes.

Scientific routines adapted from icf-yolo ae022bfa, schedules.py.
"""

from __future__ import annotations
from dataclasses import dataclass
from collections.abc import Callable
from typing import Mapping
import numpy as np
from .contracts import canonical_sha256
from .contracts import ActionConfig, ProbeConfig


@dataclass(frozen=True)
class ScheduleRow:
    """One precommitted action vector at an exact action time."""

    time_s: float
    actions: Mapping[str, tuple[float, ...]]


@dataclass(frozen=True)
class FrozenSchedule:
    """Observation-independent schedule with a canonical identity."""

    schedule_id: str
    rows: tuple[ScheduleRow, ...]

    @property
    def fingerprint(self) -> str:
        payload = {
            "schedule_id": self.schedule_id,
            "rows": [
                {
                    "time_s": row.time_s,
                    "actions": {k: list(v) for k, v in row.actions.items()},
                }
                for row in self.rows
            ],
        }
        return canonical_sha256(payload)

    def at(self, time_s: float) -> Mapping[str, np.ndarray]:
        """Return the exact predeclared row; observation-dependent lookup is absent."""

        matches = [row for row in self.rows if row.time_s == time_s]
        if len(matches) != 1:
            raise KeyError(f"schedule has no unique exact row at t={time_s}")
        return {
            key: np.asarray(value, dtype=np.float64)
            for key, value in matches[0].actions.items()
        }


@dataclass(frozen=True)
class OffsetWindow:
    """One finite action offset over exact schedule rows."""

    action_id: str
    start_s: float
    end_s: float
    delta: float

    def offset_at(self, time_s: float) -> float:
        return self.delta if self.start_s < time_s <= self.end_s else 0.0


def action_vector(
    actions: tuple[ActionConfig, ...],
    primary_values: Mapping[str, float],
    *,
    source_locations: Mapping[str, tuple[float, float]] | None = None,
) -> dict[str, tuple[float, ...]]:
    """Build exact Gym-TORAX native action vectors with frozen locations/widths."""

    source_locations = source_locations or {"NBI": (0.25, 0.25), "ECRH": (0.35, 0.05)}
    result: dict[str, tuple[float, ...]] = {}
    for action in actions:
        value = float(primary_values[action.action_id])
        if not action.minimum <= value <= action.maximum:
            raise ValueError(f"{action.action_id} primary value outside bounds")
        if action.action_id == "Ip":
            result[action.action_id] = (value,)
        else:
            location, width = source_locations[action.action_id]
            result[action.action_id] = (value, float(location), float(width))
    return result


def build_pulse_schedule(
    *,
    schedule_id: str,
    actions: tuple[ActionConfig, ...],
    probe: ProbeConfig,
    anchor_s: float,
    comparator_at: Callable[[float], Mapping[str, float]],
    perturbed_action: str | None,
    delta: float,
    final_time_s: float,
) -> FrozenSchedule:
    """Create a full one-second table for comparator or one finite pulse.

    The Gym-TORAX handler itself linearly interpolates between successive rows.
    The requested table is immutable and cannot inspect observations.
    """

    if anchor_s != float(int(anchor_s)) or final_time_s != float(int(final_time_s)):
        raise ValueError("v1 schedules require exact integer-second times")
    rows: list[ScheduleRow] = []
    pulse_end = anchor_s + probe.ramp_s + probe.hold_s
    return_end = pulse_end + probe.return_s
    for time_s in np.arange(0.0, final_time_s + 1.0, 1.0):
        current = {
            key: float(value) for key, value in comparator_at(float(time_s)).items()
        }
        if perturbed_action is not None and anchor_s < time_s <= pulse_end:
            current[perturbed_action] += delta
        elif perturbed_action is not None and pulse_end < time_s < return_end:
            fraction = (return_end - time_s) / probe.return_s
            current[perturbed_action] += delta * fraction
        rows.append(
            ScheduleRow(
                time_s=float(time_s),
                actions=action_vector(actions, current),
            )
        )
    return FrozenSchedule(schedule_id=schedule_id, rows=tuple(rows))


def build_window_schedule(
    *,
    schedule_id: str,
    actions: tuple[ActionConfig, ...],
    comparator_at: Callable[[float], Mapping[str, float]],
    windows: tuple[OffsetWindow, ...],
    final_time_s: float,
) -> FrozenSchedule:
    """Build an immutable multi-port/scheduled-window excitation table."""

    if final_time_s != float(int(final_time_s)):
        raise ValueError("v1 schedules require integer-second final time")
    rows: list[ScheduleRow] = []
    action_ids = {action.action_id for action in actions}
    if any(window.action_id not in action_ids for window in windows):
        raise ValueError("offset window names an unavailable action")
    for time_s in np.arange(0.0, final_time_s + 1.0, 1.0):
        current = {
            key: float(value) for key, value in comparator_at(float(time_s)).items()
        }
        for window in windows:
            current[window.action_id] += window.offset_at(float(time_s))
        rows.append(
            ScheduleRow(time_s=float(time_s), actions=action_vector(actions, current))
        )
    return FrozenSchedule(schedule_id=schedule_id, rows=tuple(rows))


def stock_reference_values(time_s: float) -> dict[str, float]:
    """Reproduce the released observation-independent ITER-hybrid schedule."""

    if time_s < 99.0:
        ip = 3.0e6 + (time_s + 1.0) * (12.5e6 - 3.0e6) / 100.0
        return {"Ip": ip, "NBI": 0.0, "ECRH": 0.0}
    return {"Ip": 12.5e6, "NBI": 33.0e6, "ECRH": 20.0e6}


def interior_reference_factory(
    fraction: float,
) -> Callable[[float], Mapping[str, float]]:
    """Return a disclosed late-heating preparation at 25, 50 or 75 percent."""

    if fraction not in (0.25, 0.5, 0.75):
        raise ValueError("interior candidate fraction must be 0.25, 0.5 or 0.75")

    def reference(time_s: float) -> Mapping[str, float]:
        values = stock_reference_values(time_s)
        if time_s >= 99.0:
            values.update(NBI=33.0e6 * fraction, ECRH=20.0e6 * fraction)
        return values

    return reference
