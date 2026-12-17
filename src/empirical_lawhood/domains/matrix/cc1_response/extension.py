# SPDX-License-Identifier: MPL-2.0
from dataclasses import dataclass
from typing import ClassVar
from empirical_lawhood.methods.path_likelihood.protocol import extension
from empirical_lawhood.methods.path_likelihood.records import PathSpecification
from .design import validate


@dataclass(frozen=True, slots=True)
class Specification(PathSpecification):
    FAMILY: ClassVar[str] = "matrix-cc1-response"
    SCHEMA: ClassVar[str] = "empirical-lawhood/matrix-cc1-response/specification"
    TITLE: ClassVar[str] = "CC1 prediction and impulse choice"
    QUESTION: ClassVar[str] = (
        "Can instantaneous motion predict response and guide a selective impulse?"
    )
    POPULATION: ClassVar[str] = "Paired q2 preparations with independent future panels"
    ISSUED_FORECAST: ClassVar[bool] = True
    SEPARATE_SHOOT: ClassVar[bool] = True

    def validate_parameters(self, options):
        validate(options, True)
        if (
            self.design.batch_size != 1
            or self.design.evaluation_roots != options["held"]
            or (not self.ISSUED_FORECAST and self.design.development_roots != 2)
        ):
            raise ValueError("wrong CC1 role census")


def acquire(*args):
    from empirical_lawhood.methods.path_likelihood.forecast import batch
    from . import experiment

    return batch(*args, source=experiment)


def evaluate(*args):
    from empirical_lawhood.methods.path_likelihood.forecast import reduce
    from . import experiment

    return reduce(*args, source=experiment)


EXTENSION = extension(
    Specification,
    acquire,
    evaluate,
    "programmes/foundations/emergent-structure/workflows/matrix-cc1-response/bc-guide.md",
    97,
    primary_definitions=(
        ("bc.json", "Full CC1 roster"),
        ("bc-smoke.json", "Exposed route check"),
    ),
)
