# SPDX-License-Identifier: MPL-2.0
"""Deterministic complete-parameter-cell ensemble design.

Scientific routines adapted from icf-yolo ae022bfa, ensemble.py.
"""

from __future__ import annotations
import hashlib
import numpy as np
from scipy.stats import qmc
from .contracts import EnsembleConfig
from .environment import ParameterCell


def _seed(salt: str) -> int:
    return int.from_bytes(hashlib.sha256(salt.encode("utf-8")).digest()[:4], "big")


def generate_parameter_cells(
    config: EnsembleConfig, *, partition: str
) -> tuple[ParameterCell, ...]:
    """Generate a deterministic Latin-hypercube finite design by complete cell."""

    if partition == "development":
        count, salt = config.development_cells, config.development_salt
    elif partition == "evaluation":
        count, salt = config.evaluation_cells, config.evaluation_salt
    else:
        raise ValueError("partition must be development or evaluation")
    sampler = qmc.LatinHypercube(
        d=len(config.parameters), scramble=True, seed=_seed(salt)
    )
    unit = sampler.random(n=count)
    lower = np.asarray([item.minimum for item in config.parameters], dtype=np.float64)
    upper = np.asarray([item.maximum for item in config.parameters], dtype=np.float64)
    values = qmc.scale(unit, lower, upper)
    names = tuple(item.parameter_id for item in config.parameters)
    cells: list[ParameterCell] = []
    for index, row in enumerate(values):
        mapping = dict(zip(names, row, strict=True))
        cells.append(
            ParameterCell(
                parameter_cell_id=f"{partition}-{index + 1:02d}",
                initial_temperature_scale=float(mapping["initial_temperature_scale"]),
                initial_density_nbar=float(mapping["initial_density_nbar"]),
                bootstrap_multiplier=float(mapping["bootstrap_multiplier"]),
                inner_transport_scale=float(mapping["inner_transport_scale"]),
            )
        )
    return tuple(cells)
