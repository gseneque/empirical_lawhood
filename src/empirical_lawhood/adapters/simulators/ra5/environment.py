# SPDX-License-Identifier: MPL-2.0
"""Lazy, non-RL execution boundary for the held Gym-TORAX release.

Scientific routines adapted from icf-yolo 0ce19a19, source.py.
"""

from __future__ import annotations
import copy
from decimal import Decimal
from importlib.metadata import version
from typing import Any
import numpy as np
from numpy.typing import NDArray
from .records import (
    GYM_TORAX_SHELL_EDGES,
    GYM_TORAX_VERSION,
    TORAX_VERSION,
    GymToraxActionPort,
    GymToraxNumericalView,
    GymToraxParameterCell,
    GymToraxPortKind,
    GymToraxScheduleRow,
)


class GymToraxAdapterError(RuntimeError):
    """Raised when the held environment violates the successor contract."""


def gym_torax_action_ports() -> tuple[GymToraxActionPort, ...]:
    """Return the three audited native ports and no inferred controls."""

    return tuple(
        sorted(
            (
                GymToraxActionPort(
                    port_id="ip",
                    source_key="Ip",
                    kind=GymToraxPortKind.PLASMA_CURRENT,
                    native_unit="A",
                    lower_bound=Decimal("1000"),
                    upper_bound=Decimal("15000000"),
                    vector_length=1,
                    fixed_location=None,
                    fixed_width=None,
                ),
                GymToraxActionPort(
                    port_id="nbi",
                    source_key="NBI",
                    kind=GymToraxPortKind.GENERIC_HEATING_CURRENT,
                    native_unit="W",
                    lower_bound=Decimal(0),
                    upper_bound=Decimal("33000000"),
                    vector_length=3,
                    fixed_location=Decimal("0.25"),
                    fixed_width=Decimal("0.25"),
                ),
                GymToraxActionPort(
                    port_id="ecrh",
                    source_key="ECRH",
                    kind=GymToraxPortKind.ECRH_HEATING,
                    native_unit="W",
                    lower_bound=Decimal(0),
                    upper_bound=Decimal("20000000"),
                    vector_length=3,
                    fixed_location=Decimal("0.35"),
                    fixed_width=Decimal("0.05"),
                ),
            ),
            key=lambda value: value.port_id,
        )
    )


_PORTS = {value.port_id: value for value in gym_torax_action_ports()}


def _scale_initial_profile(profile: Any, scale: float) -> Any:
    result = copy.deepcopy(profile)
    for radial_values in result.values():
        for radius in tuple(radial_values):
            if float(radius) < 1.0:
                radial_values[radius] = float(radial_values[radius]) * scale
    return result


def _build_environment(
    cell: GymToraxParameterCell,
    view: GymToraxNumericalView,
    *,
    final_time_s: int,
) -> Any:
    if version("gymtorax") != GYM_TORAX_VERSION or version("torax") != TORAX_VERSION:
        raise GymToraxAdapterError(
            "installed Gym-TORAX/TORAX version differs from the held release"
        )

    from gymtorax.envs.iter_hybrid_env import CONFIG, IterHybridEnv

    config = copy.deepcopy(CONFIG)
    internal_dt = float(view.internal_timestep_s)
    config["numerics"]["t_final"] = float(final_time_s)
    config["numerics"]["fixed_dt"] = internal_dt
    config["geometry"]["n_rho"] = view.radial_cells
    config["solver"]["n_corrector_steps"] = view.corrector_steps
    config["profile_conditions"]["T_i"] = _scale_initial_profile(
        config["profile_conditions"]["T_i"], float(cell.initial_temperature_scale)
    )
    config["profile_conditions"]["T_e"] = _scale_initial_profile(
        config["profile_conditions"]["T_e"], float(cell.initial_temperature_scale)
    )
    config["profile_conditions"]["nbar"] = float(cell.initial_density_nbar)
    config["profile_conditions"]["n_e_right_bc"] = {0: 0.35, 100: 0.35}
    config["profile_conditions"]["current_profile_nu"] = 2.0
    config["pedestal"]["n_e_ped"] = 0.85
    config["neoclassical"]["bootstrap_current"]["bootstrap_multiplier"] = float(
        cell.bootstrap_multiplier
    )
    for key in ("D_e_inner", "chi_i_inner", "chi_e_inner"):
        config["transport"][key] = float(config["transport"][key]) * float(
            cell.inner_transport_scale
        )

    class SuccessorResponseEnvironment(IterHybridEnv):
        def _get_torax_config(self) -> dict[str, Any]:
            return {
                "config": config,
                "discretization": "fixed",
                "ratio_a_sim": int(round(1.0 / internal_dt)),
            }

        def _compute_reward(self, state: Any, next_state: Any, action: Any) -> float:
            return 0.0

    return SuccessorResponseEnvironment(
        render_mode=None,
        store_history=False,
        log_level="warning",
    )


def _strict_vector(values: Any, *, name: str) -> NDArray[np.float64]:
    result = np.asarray(values, dtype=np.float64).reshape(-1)
    if result.size < 2 or not np.all(np.isfinite(result)):
        raise GymToraxAdapterError(f"{name} must be a finite profile vector")
    return result


def volume_weighted_shell_means(
    *,
    coordinates: Any,
    values: Any,
    volume_coordinates: Any,
    volume_derivative: Any,
) -> NDArray[np.float64]:
    """Map a native profile to the six frozen shells using TORAX ``dV/drho``."""

    x = _strict_vector(coordinates, name="profile coordinates")
    y = _strict_vector(values, name="profile values")
    vx = _strict_vector(volume_coordinates, name="volume coordinates")
    vpr = _strict_vector(volume_derivative, name="volume derivative")
    if x.shape != y.shape or vx.shape != vpr.shape:
        raise GymToraxAdapterError("profile and coordinate shapes differ")
    if (
        x[0] != 0.0
        or x[-1] != 1.0
        or vx[0] != 0.0
        or vx[-1] != 1.0
        or np.any(np.diff(x) <= 0)
        or np.any(np.diff(vx) <= 0)
        or np.any(vpr < 0)
        or not np.any(vpr > 0)
    ):
        raise GymToraxAdapterError("native radial/volume coordinates are invalid")
    edges = np.asarray(tuple(float(value) for value in GYM_TORAX_SHELL_EDGES))
    grid = np.unique(np.concatenate((x, edges)))
    profile = np.interp(grid, x, y)
    weight = np.interp(grid, vx, vpr)
    result: list[float] = []
    for left, right in zip(edges[:-1], edges[1:]):
        selected = (grid >= left) & (grid <= right)
        shell_x = grid[selected]
        shell_y = profile[selected]
        shell_w = weight[selected]
        denominator = float(np.trapezoid(shell_w, shell_x))
        if shell_x.size < 2 or denominator <= 0:
            raise GymToraxAdapterError(
                "frozen radial shell has zero represented volume"
            )
        result.append(float(np.trapezoid(shell_y * shell_w, shell_x) / denominator))
    return np.asarray(result, dtype=np.float64)


def _action_mapping(row: GymToraxScheduleRow) -> dict[str, NDArray[np.float64]]:
    values = {value.port_id: value for value in row.actions}
    result: dict[str, NDArray[np.float64]] = {}
    for port_id, port in _PORTS.items():
        primary = float(values[port_id].primary_value)
        if port.source_key == "Ip":
            result[port.source_key] = np.asarray((primary,), dtype=np.float64)
        else:
            result[port.source_key] = np.asarray(
                (primary, float(port.fixed_location), float(port.fixed_width)),
                dtype=np.float64,
            )
    return result
