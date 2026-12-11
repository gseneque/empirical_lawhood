# SPDX-License-Identifier: MPL-2.0
"""Recompute the retained SCI01 signed-error census in the original receiver coordinates."""

import gzip
from hashlib import sha256
import json

from empirical_lawhood.domains.matrix.matrix_factor_response.refresh_matched import (
    CELL_FIELDS,
    census,
    compare_endpoint_errors,
)
from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from .operands import operand_bytes

SOURCE = (
    "sci01/matched-operands.json.gz",
    "480741ec328c12817fd749f304b074abca1395061d8a31555e7d014fe785feb2",
)
VECTORS = (
    "signed_frozen_error_low", "signed_frozen_error_high",
    "signed_refreshed_error_low", "signed_refreshed_error_high",
)


def design():
    return {
        "sources": [list(SOURCE)],
        "source_completion_sha256": "ccefefe7e0ff42d47fc7a5b7c441d46b01a66bb7d2b4c2a34b6bfcf40b823189",
        "independent_unit": "E4 origin group",
        "primary_tick": 64,
        "stress_tick": 128,
        "refresh_tick": 32,
    }


def reduce_observations():
    data = json.loads(gzip.decompress(operand_bytes(*SOURCE)))
    rows, seen = [], set()
    for original in data["cells"]:
        row = original.copy()
        key = tuple(row[field] for field in (*CELL_FIELDS, "comparison"))
        if key in seen:
            raise ValueError("duplicate SCI01 matched cell")
        seen.add(key)
        gates = row["original_numerical_gates"]
        if len(gates) != 4 or row["numerically_evaluable"] != all(
            gate["numerically_evaluable"] for gate in gates
        ):
            raise ValueError("inconsistent SCI01 original numerical gates")
        row.update(compare_endpoint_errors(*(row.pop(name) for name in VECTORS)))
        rows.append(row)
    unavailable = data["unavailable"]
    def pair_ids(records):
        return {(r["group_id"], r["low_case"], r["high_case"]) for r in records}

    usable, missing = pair_ids(rows), pair_ids(unavailable)
    if usable & missing or len(missing) != len(unavailable):
        raise ValueError("conflicting SCI01 pair assignments")
    return {
        **design(),
        "mode": "retained-reanalysis",
        "new_independent_acquisitions": 0,
        "assigned_groups": len({p[0] for p in usable | missing}),
        "usable_groups": len({p[0] for p in usable}),
        "assigned_pairs": len(usable | missing),
        "usable_pairs": len(usable),
        "unavailable_pairs": len(missing),
        "by_method_horizon": census(rows, ("horizon", "comparison")),
        "by_group": census(rows, ("horizon", "comparison", "group_id")),
        "by_channel": census(rows, ("horizon", "comparison", "action", "block")),
        "unavailable": unavailable,
        "rows": rows,
    }


def run(products):
    result = reduce_observations()
    result["issue_sha256"] = sha256(products.bytes("issue.json")).hexdigest()
    products.publish("result", result, access=OutcomeAccess.EVALUATION_REVEALED)
    return {k: result[k] for k in ("assigned_pairs", "usable_pairs", "usable_groups")}
