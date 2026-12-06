# SPDX-License-Identifier: MPL-2.0
"""One physical issue cutoff in each authored experiment."""

from dataclasses import dataclass
from typing import ClassVar

from empirical_lawhood.methods.path_likelihood.protocol import extension
from empirical_lawhood.methods.path_likelihood.records import PathSpecification
from ..extension import decimal_value


@dataclass(frozen=True, slots=True)
class Specification(PathSpecification):
    FAMILY: ClassVar[str] = "driven-rotor-history"
    SCHEMA: ClassVar[str] = "empirical-lawhood/driven-rotor-history/specification"
    TITLE: ClassVar[str] = "Issued rotor forecasts from noisy velocity histories"
    QUESTION: ClassVar[str] = (
        "Which causal velocity histories predict the fixed future observable and its finite friction response?"
    )
    POPULATION: ClassVar[str] = (
        "Independent thermal rotor preparations with paired velocity sensors and interventions after issue."
    )
    ISSUED_FORECAST: ClassVar[bool] = True
    FITTED_FORECAST: ClassVar[bool] = False

    def __post_init__(self):
        PathSpecification.__post_init__(self)
        if (
            max(self.design.development_roots, self.design.evaluation_roots) > 16384
            or self.design.batch_size > 512
        ):
            raise ValueError(
                "allocation exceeds the verified issued rotor reducer profile"
            )

    @staticmethod
    def validate_parameters(options):
        if set(options) != {
            "clock",
            "horizon",
            "issue",
            "nodes",
            "sensor_variances",
            "friction_step",
            "family_alpha",
            "numerical_allowance",
            "loss_margin",
        }:
            raise ValueError("incomplete issued rotor definition")
        horizon, issue, step, alpha, allow, margin = map(
            decimal_value,
            (
                options[k]
                for k in (
                    "horizon",
                    "issue",
                    "friction_step",
                    "family_alpha",
                    "numerical_allowance",
                    "loss_margin",
                )
            ),
        )
        variances = tuple(map(decimal_value, options["sensor_variances"]))
        if (
            options["clock"] != "relaxation-time"
            or not 1e-5 <= issue < horizon <= 10
            or type(options["nodes"]) is not int
            or not 8 <= options["nodes"] <= 32
            or len(variances) != 3
            or variances[:2] != (0.0, 1.0)
            or not 1 < variances[2] <= 1000
            or not 0 < step < 0.5
            or not 0 < alpha < 1
            or not 0 < allow < margin
        ):
            raise ValueError(
                "invalid issue clock, sensor model, friction or error allowance"
            )


def acquire(*args):
    from .lifecycle import acquire as run

    return run(*args)


def evaluate(*args):
    from .lifecycle import evaluate as assess

    return assess(*args)


EXTENSION = extension(
    Specification,
    acquire,
    evaluate,
    "programmes/foundations/measurement-and-response/workflows/driven-rotor/history.md",
    89,
    primary_definitions=(
        ("history-1.json", "Issued history at one relaxation time"),
        ("history-smoke.json", "Small issued history control"),
    ),
    additional_definitions=tuple(
        (f"history-{label}.json", f"Issued history at {display} relaxation times")
        for label, display in (("01", "0.1"), ("03", "0.3"), ("3", "3"), ("10", "10"))
    ),
)
