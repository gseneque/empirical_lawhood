# SPDX-License-Identifier: MPL-2.0
"""Causal acquisition declaration for the finite thermal circuit response."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import isfinite
from typing import ClassVar

from empirical_lawhood.methods.path_likelihood.protocol import extension
from empirical_lawhood.methods.path_likelihood.records import PathSpecification

FIELDS = (
    "hidden_rate", "pulse_rate", "history_lag", "pulse_duration", "horizon",
    "additive_force", "response_margin", "numerical_tolerance", "family_alpha",
    "loss_alpha",
)


@dataclass(frozen=True, slots=True)
class Specification(PathSpecification):
    FAMILY: ClassVar[str] = "thermal-rc-response"
    SCHEMA: ClassVar[str] = "empirical-lawhood/thermal-rc-response/specification"
    TITLE: ClassVar[str] = "Thermal circuit finite intervention response"
    QUESTION: ClassVar[str] = (
        "Does prefix time-direction sufficiency preserve a history-conditioned finite response?"
    )
    POPULATION: ClassVar[str] = (
        "Independent three-branch equilibrium-grounded voltage prefix with four paired conditions and conditional futures."
    )
    ISSUED_FORECAST: ClassVar[bool] = True
    FITTED_FORECAST: ClassVar[bool] = False

    @staticmethod
    def validate_parameters(options):
        if set(options) != set(FIELDS) | {"future_draws"}:
            raise ValueError("thermal response requires the complete frozen design")
        try:
            if any(not isinstance(options[k], str) for k in FIELDS):
                raise ValueError("thermal response physical settings use decimal strings")
            v = {k: Decimal(options[k]) for k in FIELDS}
            if any(not n.is_finite() or not isfinite(float(n)) for n in v.values()):
                raise ValueError("thermal response settings must be finite")
        except InvalidOperation as exc:
            raise ValueError("invalid thermal response decimal") from exc
        positive = set(FIELDS) - {"additive_force"}
        if (any(v[k] <= 0 or float(v[k]) == 0 for k in positive) or v["hidden_rate"] <= 1
                or v["horizon"] < v["pulse_duration"]
                or v["history_lag"] != Decimal("0.25")
                or not 0 < v["loss_alpha"] < v["family_alpha"] < 1
                or v["numerical_tolerance"] >= v["response_margin"]
                or type(options["future_draws"]) is not int or options["future_draws"] < 2):
            raise ValueError("invalid rates, issue grid, horizon, tolerance or audit allocation")


def acquire(*args):
    from .lifecycle import acquire as run

    return run(*args)


def evaluate(*args):
    from .assessment import evaluate as assess

    return assess(*args)


EXTENSION = extension(
    Specification, acquire, evaluate,
    "programmes/foundations/measurement-and-response/workflows/thermal-rc/response-guide.md",
    83,
    primary_definitions=(
        ("response-bridge.json", "Exact finite-response experiment"),
        ("response-smoke.json", "Exposed response conformance control"),
    ),
)
