# SPDX-License-Identifier: MPL-2.0
"""Bind original cells and draw recurrence panels in the same physical domains."""

from dataclasses import replace
from decimal import Decimal
import json

import numpy as np

from empirical_lawhood.science.records.decoding import decode_canonical_record
from .operands import operand_bytes

RA5 = (
    "runs/gym_torax_temporal_composition_confirmation_v1/attempt-003/development/authoring/spec.json",
    "3158befbe92e49f7e13c5ba5c2b3ed9934d9dace64cffd4614808a6354adfe8b",
)
PY8 = (
    "runs/ose-v8-staged-hybrid-v1/tranche-freeze/v1/control/pybamm-design.json",
    "f49739e778ed806f2782e6f61bfaf03dbd92f5562badd124e8b7195aa84e773a",
)
PLASMA_COORDINATES = (
    "initial_temperature_scale",
    "initial_density_nbar",
    "bootstrap_multiplier",
    "inner_transport_scale",
)
PLASMA_DOMAIN = ((0.90, 1.10), (0.80, 0.90), (0.90, 1.10), (0.85, 1.15))
BATTERY_COORDINATES = ("initial_soc", "initial_temperature_k")


def _translate(doc):
    if isinstance(doc, list):
        return [_translate(v) for v in doc]
    if not isinstance(doc, dict):
        return doc
    result = {k: _translate(v) for k, v in doc.items()}
    if "schema" in doc:
        schema = doc["schema"]
        result["schema"] = (
            "empirical-lawhood/ra5/historical-materialization"
            if schema == "icf-yolo/kernel/object-identity/v1"
            else schema.replace("icf-yolo/", "empirical-lawhood/", 1).removesuffix(
                "/v1"
            )
        )
    return result


def coordinates(cells, names):
    return [tuple(float(getattr(cell, k)) for k in names) for cell in cells]


def check_disjoint(current, exposed=()):
    values = set(map(tuple, current))
    if len(values) != len(current) or values.intersection(map(tuple, exposed)):
        raise ValueError(
            "a physical preparation repeats within the assigned cells or across exposures"
        )


def _generator(seed):
    if type(seed) is not int or seed < 0:
        raise ValueError(
            "a recurrence panel requires a nonnegative integer allocation seed"
        )
    return np.random.default_rng(seed)


def ra5_spec():
    from empirical_lawhood.adapters.simulators.ra5.experiment import (
        GymToraxResponseAlgebraSpec,
    )

    doc = _translate(json.loads(operand_bytes(*RA5)))
    return decode_canonical_record(doc, GymToraxResponseAlgebraSpec)


def ra5_design(seed, mode):
    spec = ra5_spec()
    current = list(spec.cells)
    if mode == "disjoint":
        generator = _generator(seed)
        for phase in ("DEVELOPMENT", "EVALUATION"):
            selection = [i for i, c in enumerate(current) if c.phase.value == phase]
            # Preserve the original factorial pattern. Dev uses the outer quarters,
            # held uses the adjacent inner quarters of each half of the domain.
            replacements = {}
            for name, (lo, hi) in zip(PLASMA_COORDINATES, PLASMA_DOMAIN, strict=True):
                levels = sorted({getattr(current[i], name) for i in selection})
                if len(levels) != 2:
                    raise ValueError("original two-level preparation pattern changed")
                intervals = (
                    ((0, 0.125), (0.875, 1))
                    if phase == "DEVELOPMENT"
                    else ((0.125, 0.375), (0.625, 0.875))
                )
                for old, (a, b) in zip(levels, intervals, strict=True):
                    replacements[name, old] = Decimal(
                        str(round(lo + (hi - lo) * generator.uniform(a, b), 10))
                    )
            for i in selection:
                cell = current[i]
                current[i] = replace(
                    cell,
                    **{
                        k: replacements[k, getattr(cell, k)] for k in PLASMA_COORDINATES
                    },
                )
    vectors = coordinates(current, PLASMA_COORDINATES)
    check_disjoint(
        vectors,
        coordinates(spec.cells, PLASMA_COORDINATES) if mode == "disjoint" else (),
    )
    return {
        "source": RA5,
        "donor_revision": "0ce19a19d51ec5dabb923fc5daef500d2a630249",
        "cells": [c.to_document() for c in current],
        "physical_vectors": vectors,
        "refined_development_cells": spec.refined_development_cell_ids,
    }


def battery_design(seed, mode):
    from empirical_lawhood.adapters.simulators import pybamm_v8 as battery

    spec = _translate(json.loads(operand_bytes(*PY8)))["value"]
    groups = (
        "qualification_cells",
        "development_cells",
        "evaluation_cells",
        "p5_cells",
    )
    original = {
        k: [decode_canonical_record(c, battery.Py8Cell) for c in spec[k]]
        for k in groups
    }
    cells = [c for k in groups[:3] for c in original[k]]
    if mode == "disjoint":
        generator = _generator(seed)
        for role in dict.fromkeys(c.role for c in cells):
            indices = [i for i, c in enumerate(cells) if c.role == role]
            count = len(indices)
            soc = (np.arange(count) + generator.random(count)) / count
            temperature = (
                generator.permutation(count) + generator.random(count)
            ) / count
            for i, s, t in zip(indices, soc, temperature, strict=True):
                cells[i] = replace(
                    cells[i],
                    initial_soc=Decimal(str(round(0.2 + 0.6 * s, 7))),
                    initial_temperature_k=Decimal(str(round(291.15 + 6 * t, 7))),
                )
    vectors = coordinates(cells, BATTERY_COORDINATES)
    check_disjoint(
        vectors,
        coordinates(
            [c for group in original.values() for c in group], BATTERY_COORDINATES
        )
        if mode == "disjoint"
        else (),
    )
    return {
        "source": PY8,
        "donor_revision": "0872aa23326c733312a064acc4564d685f4d7072",
        "cells": [c.to_document() for c in cells],
        "views": spec["views"],
        "words": spec["words"],
        "physical_vectors": vectors,
    }
