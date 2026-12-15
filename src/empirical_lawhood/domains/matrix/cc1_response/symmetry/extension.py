# SPDX-License-Identifier: MPL-2.0
from dataclasses import dataclass
from typing import ClassVar
from empirical_lawhood.methods.path_likelihood.protocol import extension
from empirical_lawhood.methods.path_likelihood.records import PathSpecification
from ..design import validate


@dataclass(frozen=True, slots=True)
class Specification(PathSpecification):
    FAMILY: ClassVar[str] = "matrix-cc1-symmetry"
    SCHEMA: ClassVar[str] = "empirical-lawhood/matrix-cc1-symmetry/specification"
    TITLE: ClassVar[str] = "CC1 paired transverse symmetry"
    QUESTION: ClassVar[str] = (
        "Does reversing one momentum reverse the mean transverse reading?"
    )
    POPULATION: ClassVar[str] = (
        "Independent q2 innovation histories on one manufactured pair"
    )
    ISSUED_FORECAST: ClassVar[bool] = False
    SEPARATE_SHOOT: ClassVar[bool] = False

    def validate_parameters(self, options):
        validate(options, False)
        if (
            self.design.batch_size != 1
            or self.design.evaluation_roots != options["held"]
            or (not self.ISSUED_FORECAST and self.design.development_roots != 2)
        ):
            raise ValueError("wrong CC1 role census")


def acquire(*args):
    from .experiment import acquire as measure

    return measure(*args)


def evaluate(*args):
    from .experiment import evaluate as assess

    return assess(*args)


EXTENSION = extension(
    Specification,
    acquire,
    evaluate,
    "programmes/foundations/emergent-structure/workflows/matrix-cc1-response/a-guide.md",
    96,
    primary_definitions=(
        ("a.json", "Full CC1 roster"),
        ("a-smoke.json", "Exposed route check"),
    ),
)
