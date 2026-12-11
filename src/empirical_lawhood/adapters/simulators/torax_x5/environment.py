# SPDX-License-Identifier: MPL-2.0
"""Lazy, non-RL Gym-TORAX execution boundary.

Scientific routines adapted from icf-yolo ae022bfa, environment.py.
"""

from __future__ import annotations
import copy
from dataclasses import dataclass
from typing import Any, Mapping
import numpy as np
from numpy.typing import NDArray
from .schedules import FrozenSchedule


FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class ParameterCell:
    """One complete deterministic plasma preparation/bath cell."""

    parameter_cell_id: str
    initial_temperature_scale: float = 1.0
    initial_density_nbar: float = 0.85
    bootstrap_multiplier: float = 1.0
    inner_transport_scale: float = 1.0


@dataclass(frozen=True)
class RawSnapshot:
    """Safe in-memory projection of one raw TORAX state."""

    time_s: float
    coordinates: Mapping[str, FloatArray]
    profiles: Mapping[str, FloatArray]
    scalars: Mapping[str, float]
    numerics: Mapping[str, float | str]
    requested_actions: Mapping[str, FloatArray]
    applied_actions: Mapping[str, FloatArray]
    action_clipped: bool


@dataclass(frozen=True)
class RolloutResult:
    """One complete committed schedule and its raw state sequence."""

    parameter_cell_id: str
    schedule_id: str
    schedule_fingerprint: str
    zero_reward: bool
    snapshots: tuple[RawSnapshot, ...]
    terminated_early: bool


def _scale_initial_profile(profile: Any, scale: float) -> Any:
    """Scale the profile core while retaining the declared edge boundary value."""

    result = copy.deepcopy(profile)
    for radial_values in result.values():
        for radius in tuple(radial_values):
            if float(radius) < 1.0:
                radial_values[radius] = float(radial_values[radius]) * scale
    return result


def build_iterhybrid_config(
    *, cell: ParameterCell, final_time_s: float, internal_dt_s: float = 1.0
) -> dict[str, Any]:
    """Create one disclosed source-config derivative for a parameter cell."""

    from gymtorax.envs.iter_hybrid_env import CONFIG

    config = copy.deepcopy(CONFIG)
    config["numerics"]["t_final"] = float(final_time_s)
    if internal_dt_s not in (1.0, 0.5, 0.25):
        raise ValueError("supported numerical sensitivities are dt=1,0.5,0.25 s")
    config["numerics"]["fixed_dt"] = internal_dt_s
    config["profile_conditions"]["T_i"] = _scale_initial_profile(
        config["profile_conditions"]["T_i"], cell.initial_temperature_scale
    )
    config["profile_conditions"]["T_e"] = _scale_initial_profile(
        config["profile_conditions"]["T_e"], cell.initial_temperature_scale
    )
    config["profile_conditions"]["nbar"] = cell.initial_density_nbar
    config["neoclassical"]["bootstrap_current"]["bootstrap_multiplier"] = (
        cell.bootstrap_multiplier
    )
    for key in ("D_e_inner", "chi_i_inner", "chi_e_inner"):
        config["transport"][key] = (
            float(config["transport"][key]) * cell.inner_transport_scale
        )
    return config


def build_response_environment(
    *,
    cell: ParameterCell,
    final_time_s: float,
    zero_reward: bool = True,
    internal_dt_s: float = 1.0,
) -> Any:
    """Instantiate the pinned environment without importing RL/agent modules."""

    from gymtorax.envs.iter_hybrid_env import IterHybridEnv

    config = build_iterhybrid_config(
        cell=cell, final_time_s=final_time_s, internal_dt_s=internal_dt_s
    )

    class ResponseProbeIterHybridEnv(IterHybridEnv):
        def _get_torax_config(self) -> dict[str, Any]:
            return {
                "config": config,
                "discretization": "fixed",
                "ratio_a_sim": int(round(1.0 / internal_dt_s)),
            }

        def _compute_reward(self, state: Any, next_state: Any, action: Any) -> float:
            if zero_reward:
                return 0.0
            return super()._compute_reward(state, next_state, action)

    return ResponseProbeIterHybridEnv(
        render_mode=None, store_history=False, log_level="warning"
    )


_PROFILE_FIELDS = (
    "T_e",
    "T_i",
    "n_e",
    "q",
    "vpr",
    "j_total",
    "j_external",
    "j_ecrh",
    "j_generic_current",
    "psi",
)


_SCALAR_FIELDS = (
    "Q_fusion",
    "P_fusion",
    "H98",
    "q_min",
    "q95",
    "beta_N",
    "fgw_n_e_volume_avg",
    "P_radiation_e",
    "P_SOL_e",
    "P_SOL_i",
    "P_SOL_total",
    "P_heat_total",
    "P_ecrh_e",
    "P_aux_generic_total",
    "E_aux_total",
    "E_external_injected",
    "W_thermal_total",
    "Ip",
    "I_aux_generic",
    "I_ecrh",
)


def _last_scalar(array: Any) -> float:
    values = np.asarray(array.values, dtype=np.float64).reshape(-1)
    if values.size != 1 or not np.isfinite(values[0]):
        raise ValueError("expected one finite scalar at the current TORAX state")
    return float(values[0])


def _last_time(array: Any) -> Any:
    return array.isel(time=-1) if "time" in array.dims else array


def _last_numeric_or_text(array: Any) -> float | str:
    values = np.asarray(array.values).reshape(-1)
    if values.size != 1:
        raise ValueError("expected one numerical/status value")
    if np.issubdtype(values.dtype, np.number):
        value = float(values[0])
        if not np.isfinite(value):
            raise ValueError("numerical status value must be finite")
        return value
    return str(values[0])


def snapshot_from_environment(
    env: Any,
    *,
    requested_actions: Mapping[str, NDArray[Any]],
    action_clipped: bool,
) -> RawSnapshot:
    """Project the raw DataTree without executable serialization."""

    raw = env.torax_app.get_state_data()
    profile_dataset = raw["/profiles"].dataset
    scalar_dataset = raw["/scalars"].dataset
    numerical_dataset = raw["/numerics"].dataset
    coordinates = {
        name: np.asarray(raw["/"].dataset.coords[name].values, dtype=np.float64)
        for name in ("rho_norm", "rho_cell_norm", "rho_face_norm")
    }
    profiles = {
        name: np.asarray(profile_dataset[name].isel(time=-1).values, dtype=np.float64)
        for name in _PROFILE_FIELDS
    }
    scalars = {
        name: _last_scalar(_last_time(scalar_dataset[name])) for name in _SCALAR_FIELDS
    }
    numerics = {
        name: _last_numeric_or_text(_last_time(numerical_dataset[name]))
        for name in (
            "inner_solver_iterations",
            "outer_solver_iterations",
            "sim_error",
            "sim_status",
        )
    }
    applied = {
        name: np.asarray(value, dtype=np.float64)
        for name, value in env.torax_app.config.get_current_action_values().items()
    }
    return RawSnapshot(
        time_s=float(raw["/"].dataset.coords["time"].values[-1]),
        coordinates=coordinates,
        profiles=profiles,
        scalars=scalars,
        numerics=numerics,
        requested_actions={
            name: np.asarray(value, dtype=np.float64)
            for name, value in requested_actions.items()
        },
        applied_actions=applied,
        action_clipped=action_clipped,
    )


def run_frozen_schedule(
    *,
    cell: ParameterCell,
    schedule: FrozenSchedule,
    zero_reward: bool = True,
    internal_dt_s: float = 1.0,
) -> RolloutResult:
    """Execute a schedule without observation-dependent action selection."""

    if not schedule.rows or schedule.rows[0].time_s != 0.0:
        raise ValueError("schedule must start at exact simulator time zero")
    final_time_s = schedule.rows[-1].time_s
    env = build_response_environment(
        cell=cell,
        final_time_s=final_time_s,
        zero_reward=zero_reward,
        internal_dt_s=internal_dt_s,
    )
    initial_requested = schedule.at(0.0)
    try:
        env.reset(seed=0)
        snapshots = [
            snapshot_from_environment(
                env, requested_actions=initial_requested, action_clipped=False
            )
        ]
        terminated_early = False
        for row in schedule.rows[:-1]:
            if env.current_time != row.time_s:
                raise RuntimeError("schedule and simulator time diverged")
            requested = schedule.at(row.time_s)
            _, unused_reward, terminated, _, info = env.step(requested)
            if zero_reward and unused_reward not in (0.0, -1000.0):
                raise RuntimeError("zero-reward boundary was not respected")
            snapshots.append(
                snapshot_from_environment(
                    env,
                    requested_actions=requested,
                    action_clipped=bool(info.get("action_clipped", False)),
                )
            )
            if terminated and env.current_time < final_time_s:
                terminated_early = True
                break
    finally:
        env.close()
    return RolloutResult(
        parameter_cell_id=cell.parameter_cell_id,
        schedule_id=schedule.schedule_id,
        schedule_fingerprint=schedule.fingerprint,
        zero_reward=zero_reward,
        snapshots=tuple(snapshots),
        terminated_early=terminated_early,
    )
