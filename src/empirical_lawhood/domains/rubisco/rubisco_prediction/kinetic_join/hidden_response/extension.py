# SPDX-License-Identifier: MPL-2.0
"""Conditional network with two complete kinetic rate laws on each visible state."""

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import ClassVar

from empirical_lawhood.methods.path_likelihood.protocol import extension
from empirical_lawhood.methods.path_likelihood.records import PathSpecification
from ...kinetic_model import DissolvedGasQuery, FourStateRates


def network(options):
    import numpy as np
    from empirical_lawhood.methods.doob_response.network import MarkedNetwork
    from ..transient import hidden_reference

    rate_vectors = tuple(
        FourStateRates(*map(Decimal, values)) for values in options["rate_vectors"]
    )
    gas = DissolvedGasQuery(*map(Decimal, options["gas_um"]))
    initial = [0.5, 0.0, 0.0, 0.0, 0.5, 0.0, 0.0, 0.0]
    law = hidden_reference(
        rate_vectors,
        gas,
        tuple(map(float, options["switch_s_inv"])),
        float(options["horizon"]),
        initial,
    )
    if options["preparation"] == "stationary":
        q = law.generator(0).T
        q[-1] = 1.0
        p = np.linalg.solve(q, [0.0] * 7 + [1.0])
        law = replace(law, preparation=np.maximum(0.0, p) / np.maximum(0.0, p).sum())
    return MarkedNetwork(law, "hidden", "r_c", 0xD0B2)


@dataclass(frozen=True, slots=True)
class Specification(PathSpecification):
    FAMILY: ClassVar[str] = "rubisco-conditional-hidden-response"
    SCHEMA: ClassVar[str] = (
        "empirical-lawhood/rubisco-conditional-hidden-response/specification"
    )
    TITLE: ClassVar[str] = (
        "Conditional Rubisco count response with hidden kinetic rates"
    )
    QUESTION: ClassVar[str] = (
        "Which visible histories retain the response of the supplied conditional carbon product count?"
    )
    POPULATION: ClassVar[str] = (
        "Independent synthetic conditional trajectories with two environments and four kinetic states."
    )

    def __post_init__(self):
        PathSpecification.__post_init__(self)
        if (
            max(self.design.development_roots, self.design.evaluation_roots) > 4096
            or self.design.batch_size > 256
        ):
            raise ValueError(
                "allocation exceeds the conditional kinetic reducer budget"
            )

    @staticmethod
    def validate_parameters(options):
        from empirical_lawhood.methods.doob_response.network_study import (
            validate_network_design,
        )

        molecular = {"rate_vectors", "gas_um", "switch_s_inv", "source"}
        validate_network_design(
            {k: v for k, v in options.items() if k not in molecular}
        )
        if (
            options.get("source") != "independently-specified-rational-control"
            or options["clock"] != "s"
            or len(options["rate_vectors"]) != 2
            or len(options["gas_um"]) != 2
            or len(options["switch_s_inv"]) != 2
        ):
            raise ValueError("incomplete conditional kinetic design")
        # The standalone definition admits only the disclosed mathematical defaults.
        # A different physical supply must enter through its own authenticated reader.
        first = ["2", "1", "3", "1", "3", "2", "4", "2"]
        second = (
            first
            if options["control"] == "matched"
            else ["2", "1", "6", "1", "3", "1", "4", "2"]
        )
        gas = ["0", "3"] if options["control"] == "target-adequate" else ["2", "3"]
        if (
            options["rate_vectors"] != [first, second]
            or options["gas_um"] != gas
            or options["switch_s_inv"] != ["0.2", "0.2"]
        ):
            raise ValueError(
                "conditional control parameters differ from their independent definition"
            )


def acquire(options, first, count, frozen):
    from empirical_lawhood.methods.doob_response.network_study import acquire_records

    return acquire_records(network(options), options, first, count, frozen)


def evaluate(options, batches, frozen):
    from empirical_lawhood.methods.doob_response.network_study import evaluate as assess

    return assess(network(options), options, batches, frozen)


EXTENSION = extension(
    Specification,
    acquire,
    evaluate,
    "programmes/biology/photosynthesis/workflows/rubisco-conditional-hidden-response/guide.md",
    91,
    additional_definitions=(
        ("matched.json", "Strongly lumpable conditional control"),
        ("preparation.json", "Isolate initial preparation loss"),
        ("stationary.json", "Fixed stationary preparation"),
        ("zero-carbon.json", "Non-lumpable but carbon-count adequate"),
    ),
)
