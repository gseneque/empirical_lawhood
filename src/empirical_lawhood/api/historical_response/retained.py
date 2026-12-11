# SPDX-License-Identifier: MPL-2.0
"""Verified source projections for the P3 analyses selected for the paper."""

from hashlib import sha256

import pyarrow as pa
import pyarrow.parquet as pq

from empirical_lawhood.methods.retained_response_conditions import (
    building_setpoints,
    local_propagators,
)
from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from .operands import operand_bytes
from .storage import historical_bytes

BOP = "runs/boptest_relational_receiver_v2/"
GYM = "runs/gym_torax_mesoscopic_response_v1r4/"
PHASE = "runs/cross_substrate_supplementary_posthoc_v1/phase_3/"
INPUTS = {
    "receivers": (
        BOP + "evaluation/receivers.parquet",
        "0b90779cde4cf0e0fdcd472f9e93d8c9e3bd41052e1b9fe21e2ec6f8d7f47f1a",
    ),
    "paired": (
        BOP + "evaluation/paired.parquet",
        "50b61b6f92e6d76c5729b0f3955b305ed75b7fd0c6d842c9a82829fa5e284178",
    ),
    "plasma": (
        GYM + "evaluation/paired_response_records.parquet",
        "55f30f8d4ebcd4fb9e434317da1a8f182d2b91fad3dd59feead555d1a5f9f2d6",
    ),
}
RECEIPTS = {
    "building": (
        BOP + "receipt.json",
        "4a2afdb78ef9e064de5b9fc783c6595de1622df9eb86eaa85d83545ea8cc0a10",
    ),
    "plasma": (
        GYM + "stages/g11/receipt.json",
        "d175c222fdced0fd932e61dd9a38e3901714fc89da73180ed1e94a04a7ebc20e",
    ),
}
REFERENCE = {
    "p3a10": (
        PHASE + "p3a10_relaxation_semigroup/unit_level.parquet",
        "557dc413304d5ef7e32b55d9cb44b484a4c1e3cfce475a7f515cc0c6b87c142c",
    ),
    "p3a11": (
        PHASE + "p3a11_feedback_actuator_shadow/unit_level.parquet",
        "a357eeba6b057dd88c0ffd88ea31079c7be44c58b9e74ffa7309fb8f2773798c",
    ),
}


def _rows(binding, reader):
    return pq.read_table(pa.BufferReader(reader(*binding))).to_pylist()


def design(study):
    inputs = ("receivers",) if study == "p3a11" else ("plasma", "paired")
    parents = ("building",) if study == "p3a11" else ("building", "plasma")
    return {
        "producer_revision": "2c9c7faac0a7c0a55276addb7402e79ad08dd727",
        "sources": [list(INPUTS[k]) for k in inputs],
        "parent_receipts": [list(RECEIPTS[k]) for k in parents],
        "reference": list(REFERENCE[study]),
    }


def reduce_observations(study):
    selected = design(study)
    frames = [_rows(source, operand_bytes) for source in selected["sources"]]
    result = (
        building_setpoints(*frames) if study == "p3a11" else local_propagators(*frames)
    )
    return {
        **result,
        "mode": "retained-reanalysis",
        "new_independent_acquisitions": 0,
        **selected,
    }


def compare_reference(study, result):
    selected = design(study)
    for receipt in selected["parent_receipts"]:
        historical_bytes(*receipt)
    reference = [
        r
        for r in _rows(selected["reference"], historical_bytes)
        if r["substrate"] in ("gym_torax", "boptest")
    ]

    def key(row):
        return (
            row["substrate"],
            row["independent_unit_id"],
            row.get("nested_action_id"),
        )

    observed = {key(r): r for r in result["rows"]}
    archived = {key(r): r for r in reference}
    if (
        len(observed) != len(result["rows"])
        or len(archived) != len(reference)
        or observed.keys() != archived.keys()
    ):
        raise ValueError("the current and historical unit censuses differ")
    differences = []
    for row_id, row in observed.items():
        for column, value in row.items():
            old = archived[row_id][column]
            if value != old:
                differences.append(
                    {
                        "unit": row_id,
                        "column": column,
                        "current": value,
                        "historical": old,
                    }
                )
    return {
        "reference_rows": len(reference),
        "differences": differences,
    }


def retained_result(study):
    """Recompute the observations and check the original author reference."""
    result = reduce_observations(study)
    return {**result, **compare_reference(study, result)}


def run(products):
    result = reduce_observations(products.study)
    result["issue_sha256"] = sha256(products.bytes("issue.json")).hexdigest()
    products.publish("result", result, access=OutcomeAccess.EVALUATION_REVEALED)
    return {"rows": len(result["rows"])}
