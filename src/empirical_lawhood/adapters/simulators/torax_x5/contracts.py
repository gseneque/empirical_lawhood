# SPDX-License-Identifier: MPL-2.0
"""The X5 projection of the ae022bfa mesoscopic programme configuration."""

from dataclasses import dataclass
from hashlib import sha256
import json


def canonical_sha256(value):
    payload = json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return sha256((payload + "\n").encode()).hexdigest()


@dataclass(frozen=True)
class ActionConfig:
    action_id: str
    minimum: float
    maximum: float
    h: float


@dataclass(frozen=True)
class ProbeConfig:
    ramp_s: float = 1.0
    hold_s: float = 2.0
    return_s: float = 1.0
    interior_anchors_s: tuple = (115.0, 130.0)


@dataclass(frozen=True)
class GaugeComponent:
    raw_field: str
    reference: float
    transform: str

    @property
    def component_id(self):
        return self.raw_field


@dataclass(frozen=True)
class GaugeConfig:
    shell_edges: tuple = tuple(i / 6 for i in range(7))
    components: tuple = (
        GaugeComponent("T_e", 1.0, "log_volume_mean"),
        GaugeComponent("T_i", 1.0, "log_volume_mean"),
        GaugeComponent("n_e", 1e20, "log_volume_mean"),
        GaugeComponent("q", 1.0, "volume_mean"),
    )


@dataclass(frozen=True)
class Parameter:
    parameter_id: str
    minimum: float
    maximum: float


@dataclass(frozen=True)
class EnsembleConfig:
    development_salt: str
    evaluation_salt: str
    parameters: tuple
    development_cells: int = 12
    evaluation_cells: int = 12


@dataclass(frozen=True)
class GymToraxProgrammeConfig:
    actions: tuple = (
        ActionConfig("Ip", 1e3, 15e6, 1e5),
        ActionConfig("NBI", 0.0, 33e6, 3.3e6),
        ActionConfig("ECRH", 0.0, 20e6, 2e6),
    )
    probe: ProbeConfig = ProbeConfig()
    gauge: GaugeConfig = GaugeConfig()
