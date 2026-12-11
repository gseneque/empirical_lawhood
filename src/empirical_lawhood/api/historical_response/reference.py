# SPDX-License-Identifier: MPL-2.0
"""Compare completed exact-cell reproductions with the archived physical records."""

from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from .storage import historical_bytes

RA_ROOT = "runs/gym_torax_temporal_composition_confirmation_v1/"
RA_TRANSITIONS = (
    RA_ROOT + "attempt-004/evaluation/sealed-combined-method-input.json",
    "03e8e76a6a87b77d1921a47bfe3063a0c2eb8deb5d97209269fc864d618eca27",
)
RA_RESULT = (
    RA_ROOT + "attempt-004/revealed/evaluation-output.json",
    "d966cd34e0b46af429d2ce65138bf3263f2967319c522a4ebfb29b874d22a080",
)
RA_CRITERIA = (
    RA_ROOT + "attempt-003/development/method-config.json",
    "2646ab3fe75a973ef594cb7a373c89129fbc95b327ee0ac2e62772a6272f9b4c",
)
BATTERY_INDEX = (
    "runs/ose-v8-staged-hybrid-v1/pybamm/evaluation/v1/acquisition/index.json",
    "21309dee8d387f86500b516dbe60b4487f487d54cbc672236f48163483c62501",
)


def _value(binding):
    return json.loads(historical_bytes(*binding))["value"]


def _ra5(result):
    current = {r["cell"]: r["observed"] for r in result.get("held_endpoints", ())}
    rows = []
    for item in _value(RA_TRANSITIONS)["affine_transitions"]:
        t = item["value"]
        if (t["split"], t["start_anchor_id"], t["end_anchor_id"]) != (
            "HELD_OUT",
            "t0",
            "t2",
        ):
            continue
        cell = t["independent_unit_id"]
        old = [
            float(v["value"]["value"]["decimal"])
            for v in t["end_state"]["value"]["values"]
        ]
        value = current.pop(cell, None)
        rows.append(
            {
                "cell": cell,
                "historical": old,
                "current": value,
                "difference": [x - y for x, y in zip(value, old, strict=True)]
                if value is not None
                else None,
            }
        )
    if current or len(rows) != 12:
        raise ValueError("RA5 reference cell identities changed")
    previous = _value(RA_RESULT)
    metrics = {
        r["value"]["value_id"]: r["value"]["value"]["decimal"]
        for r in previous["method_result"]["value"]["metrics"]
    }
    cfg = _value(RA_CRITERIA)
    criteria = {}
    for name, key, bound in (
        ("closure", "temporal.affine-closure-rmse", "maximum_affine_closure_error"),
        (
            "stationarity",
            "temporal.stationarity-frobenius",
            "maximum_stationarity_error",
        ),
    ):
        old, limit = metrics[key], cfg[bound]["decimal"]
        criteria[name] = {
            "historical": {
                "value": old,
                "threshold": limit,
                "passed": Decimal(old) <= Decimal(limit),
            },
            "current": result.get("criteria", {}).get(name),
        }

    def dispositions(record):
        return {
            v["value"]["hypothesis_id"]: v["value"]["disposition"]
            for v in record.get("class_assessments", ())
        }

    return {
        "sources": [RA_TRANSITIONS, RA_RESULT, RA_CRITERIA],
        "cells": rows,
        "criteria": criteria,
        "historical_dispositions": dispositions(previous),
        "current_dispositions": dispositions(
            result.get("evaluation", {}).get("value", {})
        ),
    }


def _battery(result):
    index = _value(BATTERY_INDEX)
    words = ("word.py8.hold", "word.py8.i-then-t", "word.py8.t-then-i")
    groups = defaultdict(dict)
    for item in index["episode_receipts"]:
        r = item["value"]
        if r["branch_id"] != "word" or r["word_id"] not in words:
            continue
        episode = _value((r["relative_path"], r["physical_sha256"]))

        def vector(column):
            return np.array([float(v["decimal"]) for v in episode[column]])

        times = vector("time_s")
        window = (times > 300) & (times <= 600)
        if episode["disposition"] != "COMPLETE" or not np.any(window):
            raise ValueError("historical PyBaMM reference lacks its original target")
        # Capture and reducer used 15 significant digits for float-to-Decimal conversion.
        group = groups[r["cell_id"], r["view_id"]]
        if r["word_id"] in group:
            raise ValueError("duplicated historical PyBaMM order operand")
        group[r["word_id"]] = tuple(
            Decimal(f"{v:.15g}")
            for v in (
                np.mean(vector("discharge_capacity_ah")[window]),
                np.max(vector("cell_temperature_k")[window]),
            )
        )
    current = {(r["cell"], r["view"]): r for r in result["cell_order_contrasts"]}
    rows = []
    for (cell, view), operands in sorted(groups.items()):
        hold, ab, ba = [operands[w] for w in words]
        row = {"cell": cell, "view": view}
        actual = current.pop((cell, view), {})
        for i, name in enumerate(("capacity_effect_ah", "temperature_effect_k")):
            old = (ab[i] - hold[i]) - (ba[i] - hold[i])
            observed = actual.get(name)
            row[name] = {
                "historical": str(old),
                "current": observed,
                "difference": str(Decimal(observed) - old)
                if observed is not None
                else None,
            }
        rows.append(row)
    if len(rows) != 36:
        raise ValueError("historical PyBaMM held roster changed")
    return {
        "source_index": BATTERY_INDEX,
        "cells_and_views": rows,
        "additional_reserve_rows": list(current.values()),
    }


def compare(products, issue):
    retained = products.study in ("p3a10", "p3a11") and issue["mode"] == "retained"
    if not retained and (
        products.study not in ("ra5", "pybamm-v8") or issue["mode"] != "historical"
    ):
        raise ValueError(
            "paired reference comparison requires an exact historical-cell run"
        )
    result = products.read("result")
    digest = sha256(products.bytes("result.json")).hexdigest()
    if result["issue_sha256"] != sha256(products.bytes("issue.json")).hexdigest():
        raise ValueError("completed result and selected issue differ")
    if retained:
        from .retained import compare_reference

        comparison = compare_reference(products.study, result)
    else:
        comparison = (_ra5 if products.study == "ra5" else _battery)(result)
    return {
        "comparison_sha256": products.publish(
            "comparison",
            {
                **comparison,
                "result_sha256": digest,
                "comparison_source_sha256": sha256(
                    Path(__file__).read_bytes()
                ).hexdigest(),
            },
            access=OutcomeAccess.EVALUATION_REVEALED,
        )
    }
