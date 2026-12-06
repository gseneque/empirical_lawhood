# SPDX-License-Identifier: MPL-2.0
"""Ordinary finite path experiment with frozen preparation receivers."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import isfinite
from typing import ClassVar

from empirical_lawhood.methods.path_likelihood.protocol import extension
from empirical_lawhood.methods.path_likelihood.records import PathSpecification


def decimal_value(value):
    try:
        if (
            not isinstance(value, str)
            or not Decimal(value).is_finite()
            or not isfinite(float(value))
        ):
            raise ValueError("physical settings require finite decimal strings")
        return float(value)
    except InvalidOperation as exc:
        raise ValueError("invalid decimal setting") from exc


def design_parameters(options):
    return {
        k: v for k, v in options.items() if k not in ("retained_root", "first_root")
    }


@dataclass(frozen=True, slots=True)
class Specification(PathSpecification):
    FAMILY: ClassVar[str] = "driven-rotor"
    SCHEMA: ClassVar[str] = "empirical-lawhood/driven-rotor/specification"
    TITLE: ClassVar[str] = "Driven rotor preparation and friction response"
    QUESTION: ClassVar[str] = (
        "Which initial observations preserve the finite-horizon additive response?"
    )
    POPULATION: ClassVar[str] = (
        "Independent unit-mass thermal rotor preparations with paired friction arms and receiver views."
    )

    def __post_init__(self):
        PathSpecification.__post_init__(self)
        if (
            self.design.development_roots > 32768
            or self.design.evaluation_roots > 81920
            or self.design.batch_size > 512
        ):
            raise ValueError("allocation exceeds the verified rotor reducer profile")

    @staticmethod
    def validate_parameters(options):
        if set(options) != {
            "clock",
            "horizons",
            "friction_steps",
            "family_alpha",
            "fraction_margin",
            "variance_margin",
        }:
            raise ValueError("incomplete rotor definition")
        times = tuple(map(decimal_value, options["horizons"]))
        steps = tuple(map(decimal_value, options["friction_steps"]))
        if (
            options["clock"] != "relaxation-time"
            or not 1 <= len(times) <= 6
            or times != tuple(sorted(set(times)))
            or times[0] < 0
            or times[-1] > 10
            or any(0 < t < 1e-5 for t in times)
            or not 2 <= len(steps) <= 3
            or steps != tuple(sorted(set(steps), reverse=True))
            or not 0 < steps[-1] <= steps[0] < 0.5
            or any(
                not 0 < decimal_value(options[k]) < 1
                for k in ("family_alpha", "fraction_margin", "variance_margin")
            )
        ):
            raise ValueError(
                "invalid rotor clock, intervention support or equivalence design"
            )


def acquire(*args):
    from .physics import acquire as sample

    return sample(*args)


def evaluate(*args):
    from .assessment import evaluate as assess

    return assess(*args)


EXTENSION = extension(
    Specification,
    acquire,
    evaluate,
    "programmes/foundations/measurement-and-response/workflows/driven-rotor/guide.md",
    88,
    additional_definitions=(
        ("precision.json", "Optional precision cohort on a disjoint root roster"),
    ),
)
