# SPDX-License-Identifier: MPL-2.0
"""Predeclared stock, interior, memory and composition branch designs.

Scientific routines adapted from icf-yolo ae022bfa, paired_probes.py.
"""

from __future__ import annotations
from dataclasses import dataclass
from itertools import combinations, product
from .contracts import GymToraxProgrammeConfig
from .environment import ParameterCell
from .schedules import OffsetWindow


@dataclass(frozen=True)
class ProbeBranch:
    """One complete, independently rerun, immutable intervention branch."""

    branch_id: str
    experiment: str
    medium: str
    parameter_cell_id: str
    anchor_s: float
    final_time_s: float
    windows: tuple[OffsetWindow, ...]
    comparator_branch_id: str
    port: str
    dose_label: str


def _sign_label(value: float) -> str:
    return "p" if value > 0 else "m" if value < 0 else "z"


def comparator_branches(cells: tuple[ParameterCell, ...]) -> tuple[ProbeBranch, ...]:
    rows: list[ProbeBranch] = []
    for cell in cells:
        for medium in ("stock", "interior"):
            rows.append(
                ProbeBranch(
                    branch_id=f"{cell.parameter_cell_id}-{medium}-comparator",
                    experiment="comparator",
                    medium=medium,
                    parameter_cell_id=cell.parameter_cell_id,
                    anchor_s=0.0,
                    final_time_s=150.0,
                    windows=(),
                    comparator_branch_id=f"{cell.parameter_cell_id}-{medium}-comparator",
                    port="none",
                    dose_label="zero",
                )
            )
    return tuple(rows)


def interior_branches(
    config: GymToraxProgrammeConfig, cells: tuple[ParameterCell, ...]
) -> tuple[ProbeBranch, ...]:
    rows: list[ProbeBranch] = []
    for cell in cells:
        comparator = f"{cell.parameter_cell_id}-interior-comparator"
        for anchor in config.probe.interior_anchors_s:
            for action in config.actions:
                for multiplier in (-2.0, -1.0, 1.0, 2.0):
                    delta = multiplier * action.h
                    magnitude = "2h" if abs(multiplier) == 2 else "h"
                    rows.append(
                        ProbeBranch(
                            branch_id=(
                                f"{cell.parameter_cell_id}-x3-a{int(anchor)}-"
                                f"{action.action_id.casefold()}-{_sign_label(delta)}{magnitude}"
                            ),
                            experiment="x3_interior_chart",
                            medium="interior",
                            parameter_cell_id=cell.parameter_cell_id,
                            anchor_s=anchor,
                            final_time_s=min(150.0, anchor + 20.0),
                            windows=(
                                OffsetWindow(
                                    action.action_id, anchor, anchor + 3.0, delta
                                ),
                            ),
                            comparator_branch_id=comparator,
                            port=action.action_id,
                            dose_label=f"{_sign_label(delta)}{magnitude}",
                        )
                    )
    return tuple(rows)


def composition_branches(
    config: GymToraxProgrammeConfig, cells: tuple[ParameterCell, ...]
) -> tuple[ProbeBranch, ...]:
    rows: list[ProbeBranch] = []
    anchor = 115.0
    action_by_id = {action.action_id: action for action in config.actions}
    ports = tuple(action_by_id)
    for cell in cells:
        comparator = f"{cell.parameter_cell_id}-interior-comparator"
        for first, second in combinations(ports, 2):
            pair = f"{first.casefold()}-{second.casefold()}"
            for sign_first, sign_second in product((-1.0, 1.0), repeat=2):
                delta_first = sign_first * action_by_id[first].h
                delta_second = sign_second * action_by_id[second].h
                rows.append(
                    ProbeBranch(
                        branch_id=(
                            f"{cell.parameter_cell_id}-x5-sim-{pair}-"
                            f"{_sign_label(delta_first)}{_sign_label(delta_second)}"
                        ),
                        experiment="x5_composition",
                        medium="interior",
                        parameter_cell_id=cell.parameter_cell_id,
                        anchor_s=anchor,
                        final_time_s=anchor + 20.0,
                        windows=(
                            OffsetWindow(first, anchor, anchor + 3.0, delta_first),
                            OffsetWindow(second, anchor, anchor + 3.0, delta_second),
                        ),
                        comparator_branch_id=comparator,
                        port=pair,
                        dose_label=f"sim-{_sign_label(delta_first)}{_sign_label(delta_second)}",
                    )
                )
            for order in ((first, second), (second, first)):
                rows.append(
                    ProbeBranch(
                        branch_id=(
                            f"{cell.parameter_cell_id}-x5-order-"
                            f"{order[0].casefold()}-{order[1].casefold()}"
                        ),
                        experiment="x5_composition",
                        medium="interior",
                        parameter_cell_id=cell.parameter_cell_id,
                        anchor_s=anchor,
                        final_time_s=anchor + 20.0,
                        windows=(
                            OffsetWindow(
                                order[0], anchor, anchor + 2.0, action_by_id[order[0]].h
                            ),
                            OffsetWindow(
                                order[1],
                                anchor + 2.0,
                                anchor + 4.0,
                                action_by_id[order[1]].h,
                            ),
                        ),
                        comparator_branch_id=comparator,
                        port=pair,
                        dose_label=f"order-{order[0].casefold()}-{order[1].casefold()}",
                    )
                )
        for port in ports:
            for position, start in (("early", anchor), ("late", anchor + 2.0)):
                rows.append(
                    ProbeBranch(
                        branch_id=f"{cell.parameter_cell_id}-x5-single-{port.casefold()}-{position}",
                        experiment="x5_composition",
                        medium="interior",
                        parameter_cell_id=cell.parameter_cell_id,
                        anchor_s=anchor,
                        final_time_s=anchor + 20.0,
                        windows=(
                            OffsetWindow(
                                port, start, start + 2.0, action_by_id[port].h
                            ),
                        ),
                        comparator_branch_id=comparator,
                        port=port,
                        dose_label=f"single-{position}",
                    )
                )
    return tuple(rows)
