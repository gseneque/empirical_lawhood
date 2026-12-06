# SPDX-License-Identifier: MPL-2.0
"""Registered finite precursor fate/time investigation."""
from dataclasses import dataclass
from typing import ClassVar
from empirical_lawhood.methods.path_likelihood.records import PathSpecification
from empirical_lawhood.methods.path_likelihood.protocol import extension


@dataclass(frozen=True, slots=True)
class Specification(PathSpecification):
    FAMILY: ClassVar[str] = "precursor-fate"
    SCHEMA: ClassVar[str] = "empirical-lawhood/precursor-fate/specification"
    TITLE: ClassVar[str] = "Aliased precursor fate and physical-model waiting time"
    QUESTION: ClassVar[str] = "When does observed preparation history improve a finite intervention fate/time prediction?"
    POPULATION: ClassVar[str] = "Independent prepared root with paired finite interventions and nested material/control views."
    ISSUED_FORECAST: ClassVar[bool] = True
    FITTED_FORECAST: ClassVar[bool] = False

    @staticmethod
    def validate_parameters(options):
        from .experiment import validate
        validate(options)


def acquire(*args):
    from .experiment import acquire as run
    return run(*args)


def evaluate(*args):
    from .experiment import evaluate as assess
    return assess(*args)


EXTENSION = extension(Specification, acquire, evaluate,
    "programmes/foundations/measurement-and-response/workflows/precursor-fate/guide.md", 86)
