# SPDX-License-Identifier: MPL-2.0
"""Ordinary A3 study of observed jumps on a small hidden network."""

from dataclasses import dataclass
from typing import ClassVar

from empirical_lawhood.methods.path_likelihood.protocol import extension
from empirical_lawhood.methods.path_likelihood.records import PathSpecification


def network(options):
    import numpy as np
    from ..jump import Edge, JumpReference
    from ..network import MarkedNetwork
    from ..operands import Clock, RewardPanel

    states = ("A.0", "B.0", "A.1", "B.1")
    edges = tuple(
        Edge(f"{mark}.{i}", source, target, mark)
        for i, (mark, source, target) in enumerate(
            (
                ("forward", "A.0", "B.0"),
                ("back", "B.0", "A.0"),
                ("forward", "A.1", "B.1"),
                ("back", "B.1", "A.1"),
                ("hidden", "A.0", "A.1"),
                ("hidden", "B.0", "B.1"),
                ("hidden", "A.1", "A.0"),
                ("hidden", "B.1", "B.0"),
            )
        )
    )
    k = (
        [1.0, 2.0, 1.0, 2.0]
        if options["control"] == "matched"
        else [1.0, 2.0, 4.0, 0.5]
    )
    law = JumpReference(
        Clock((0.0, float(options["horizon"])), "model-time"),
        states,
        edges,
        RewardPanel(("forward-count",), ("event",)),
        [k + [0.2] * 4],
        np.zeros((1, 4, 1)),
        [[[float(e.mark == "forward")] for e in edges]],
        np.zeros((4, 1)),
        [0.5, 0.0, 0.5, 0.0],
    )
    return MarkedNetwork(law, "hidden", "forward", 0xD0A3)


@dataclass(frozen=True, slots=True)
class Specification(PathSpecification):
    FAMILY: ClassVar[str] = "marked-history-control"
    SCHEMA: ClassVar[str] = "empirical-lawhood/marked-history-control/specification"
    TITLE: ClassVar[str] = "Marked history and hidden response controls"
    QUESTION: ClassVar[str] = (
        "Does the observed dwell and mark history preserve the response of a future count?"
    )
    POPULATION: ClassVar[str] = (
        "Independent synthetic four-state paths with timed marks and right censoring."
    )

    def __post_init__(self):
        PathSpecification.__post_init__(self)
        if (
            max(self.design.development_roots, self.design.evaluation_roots) > 4096
            or self.design.batch_size > 256
        ):
            raise ValueError("allocation exceeds the marked reducer budget")

    @staticmethod
    def validate_parameters(options):
        from ..network_study import validate_network_design

        validate_network_design(options)
        if (
            options["clock"] != "model-time"
            or options["preparation"] != "prepared"
            or options["control"] == "target-adequate"
        ):
            raise ValueError("unsupported marked-control clock, preparation or control")


def acquire(options, first, count, frozen):
    from ..network_study import acquire_records

    return acquire_records(network(options), options, first, count, frozen)


def evaluate(options, batches, frozen):
    from ..network_study import evaluate as assess

    return assess(network(options), options, batches, frozen)


EXTENSION = extension(
    Specification,
    acquire,
    evaluate,
    "programmes/foundations/measurement-and-response/workflows/marked-history-control/guide.md",
    90,
    additional_definitions=(
        ("matched.json", "Matched observed rates"),
        ("preparation.json", "Isolate initial-label loss"),
    ),
)
