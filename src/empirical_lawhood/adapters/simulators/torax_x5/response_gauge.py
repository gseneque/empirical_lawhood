# SPDX-License-Identifier: MPL-2.0
"""Physical six-shell response gauge for Gym-TORAX profile states.

Scientific routines adapted from icf-yolo ae022bfa, response_gauge.py.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping
import numpy as np
from numpy.typing import NDArray
from .contracts import GaugeConfig


class GaugeError(ValueError):
    """Raised when a raw profile cannot support the frozen response gauge."""


FloatArray = NDArray[np.float64]


def _strict_coordinates(
    coordinates: NDArray[Any], values: NDArray[Any]
) -> tuple[FloatArray, FloatArray]:
    x = np.asarray(coordinates, dtype=np.float64)
    y = np.asarray(values, dtype=np.float64)
    if x.ndim != 1 or y.ndim != 1 or x.shape != y.shape:
        raise GaugeError("profile coordinates and values must be equal-length vectors")
    if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
        raise GaugeError("profile coordinates and values must be finite")
    if x[0] != 0.0 or x[-1] != 1.0 or np.any(np.diff(x) <= 0):
        raise GaugeError(
            "profile coordinates must strictly cover normalized radius [0,1]"
        )
    return x, y


def _insert_edges(
    x: FloatArray, values: FloatArray, edges: FloatArray
) -> tuple[FloatArray, FloatArray]:
    merged = np.unique(np.concatenate((x, edges)))
    return merged, np.interp(merged, x, values)


def volume_weighted_shell_means(
    *,
    coordinates: NDArray[Any],
    values: NDArray[Any],
    volume_derivative_coordinates: NDArray[Any],
    volume_derivative: NDArray[Any],
    shell_edges: NDArray[Any],
) -> FloatArray:
    """Integrate a profile against source geometry over exact shell edges.

    TORAX exposes ``vpr = dV/drho`` on its union normalized-radius coordinate.
    The integrator inserts every frozen shell edge, linearly maps both the
    profile and ``vpr`` to the resulting grid, and uses trapezoidal quadrature.
    It therefore does not weight rows equally or silently round shell edges to
    native grid points.
    """

    x, y = _strict_coordinates(coordinates, values)
    vx, vpr = _strict_coordinates(volume_derivative_coordinates, volume_derivative)
    edges = np.asarray(shell_edges, dtype=np.float64)
    if edges.ndim != 1 or edges[0] != 0.0 or edges[-1] != 1.0:
        raise GaugeError("shell edges must span [0,1]")
    if np.any(np.diff(edges) <= 0):
        raise GaugeError("shell edges must increase strictly")
    if np.any(vpr < 0) or not np.any(vpr > 0):
        raise GaugeError("source volume derivative must be nonnegative and nonzero")

    grid, profile = _insert_edges(x, y, edges)
    weight = np.interp(grid, vx, vpr)
    result: list[float] = []
    for left, right in zip(edges[:-1], edges[1:]):
        mask = (grid >= left) & (grid <= right)
        shell_x = grid[mask]
        shell_y = profile[mask]
        shell_w = weight[mask]
        denominator = float(np.trapezoid(shell_w, shell_x))
        if shell_x.size < 2 or denominator <= 0:
            raise GaugeError(f"empty or zero-volume shell [{left},{right}]")
        result.append(float(np.trapezoid(shell_y * shell_w, shell_x) / denominator))
    return np.asarray(result, dtype=np.float64)


@dataclass(frozen=True)
class GaugeVector:
    """One frozen 24-component mesoscopic receiver vector."""

    values: FloatArray
    native_shell_means: Mapping[str, FloatArray]
    labels: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.values.shape != (24,):
            raise GaugeError(f"expected a 24-component gauge, got {self.values.shape}")
        if not np.all(np.isfinite(self.values)):
            raise GaugeError("gauge vector must be finite")


def build_gauge_vector(
    *,
    profiles: Mapping[str, tuple[NDArray[Any], NDArray[Any]]],
    volume_derivative_coordinates: NDArray[Any],
    volume_derivative: NDArray[Any],
    config: GaugeConfig,
) -> GaugeVector:
    """Construct the primary vector from source-native profile coordinates."""

    edges = np.asarray(config.shell_edges, dtype=np.float64)
    transformed: list[FloatArray] = []
    native: dict[str, FloatArray] = {}
    labels: list[str] = []
    for component in config.components:
        if component.raw_field not in profiles:
            raise GaugeError(f"missing required profile {component.raw_field}")
        coordinates, values = profiles[component.raw_field]
        shell_means = volume_weighted_shell_means(
            coordinates=coordinates,
            values=values,
            volume_derivative_coordinates=volume_derivative_coordinates,
            volume_derivative=volume_derivative,
            shell_edges=edges,
        )
        native[component.component_id] = shell_means
        if component.transform == "log_volume_mean":
            if np.any(shell_means <= 0):
                raise GaugeError(
                    f"nonpositive value in log component {component.component_id}"
                )
            values_out = np.log(shell_means / component.reference)
        else:
            values_out = shell_means / component.reference
        transformed.append(values_out)
        labels.extend(
            f"{component.component_id}:shell_{index}" for index in range(1, 7)
        )
    return GaugeVector(
        values=np.concatenate(transformed).astype(np.float64, copy=False),
        native_shell_means=native,
        labels=tuple(labels),
    )
