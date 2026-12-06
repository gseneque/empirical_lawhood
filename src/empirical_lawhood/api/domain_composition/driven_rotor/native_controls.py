# SPDX-License-Identifier: MPL-2.0
"""Authenticate original native receipts and replay the authorized exposed controls."""

from functools import partial
import csv
from io import StringIO
import json
from pathlib import Path

import numpy as np
from scipy.stats import chi2

from empirical_lawhood.api.experiment_scientific_read import (
    read_prepared_development_science,
)
from empirical_lawhood.api.investigations import create_investigation_service
from empirical_lawhood.api.path_ensemble_diagnostics import _batches
from empirical_lawhood.api.path_ensembles import portable_readout
from empirical_lawhood.api.recursive_execution import (
    _read_recursive_wave_with_retained_roots,
)
from empirical_lawhood.methods.doob_response.allocation import (
    finite_frame,
    tape_components,
)
from empirical_lawhood.methods.doob_response.native_marked import direct_history
from empirical_lawhood.methods.model_free.finite_population import (
    compare_finite_population_estimators,
)
from empirical_lawhood.methods.path_likelihood.records import PathProduct


WORKSPACES = {
    "ftr01": "/media/chevre/SEMRC7/ftr01-response-20261124",
    "marked": "/media/chevre/SEMRC7/foundations-synthesis-20261123/marked-response-01",
    "orientation": "/media/chevre/EL_3/empirical_lawhood/foundations-synthesis-20261123/orientation-receiver-01",
    "memory": "/media/chevre/EL_2/empirical_lawhood/foundations-synthesis-20261123/projected-memory-01",
}


def _ftr(batches, original):
    errors = []
    worst = 0.0
    for observed, predicted, evaluated in zip(
        *(batches(p) for p in ("observe", "predict", "evaluate")), strict=True
    ):
        for row in (observed, predicted):
            np.testing.assert_array_equal(row["root"], evaluated["root"])
        np.testing.assert_array_equal(predicted["forecasts"], evaluated["forecasts"])
        old, now = np.moveaxis(observed["history"], -1, 0)
        a = np.exp(-0.25)
        corr = a + np.exp(-0.25 * np.array([4.0, 1.0, 4.0, 4.0]))
        m = now / 2 + (2 * a - corr) / (4 - corr**2) * (old - corr * now / 2)
        expected = (
            np.array([0.0, 0.0, 0.0, 1 - a])
            + np.array([np.exp(-0.5) - a, np.exp(-0.5) - a, 0.0, 0.0]) * m
        )
        truth = evaluated["conditional_reference"]
        np.testing.assert_allclose(expected, truth, atol=1e-12, rtol=0)
        worst = max(worst, float(np.max(abs(predicted["forecasts"][:, :, 3] - truth))))
        errors.extend(truth - predicted["forecasts"][:, :, 1])
    sq = np.sum(np.array(errors) ** 2, axis=0)
    n = len(errors)
    ci = np.sqrt(sq[0] / chi2.ppf([1 - 0.025 / 2, 0.025 / 2], n))
    saved = original["evaluation"]["measurement"]["history_loss"]
    np.testing.assert_allclose(
        [np.sqrt(sq[0] / n), *ci],
        [saved[k] for k in ("estimate", "lower", "upper")],
        atol=1e-13,
    )
    timers = [
        r["component_cpu_seconds"]
        for r in original["batches"]
        if r["phase"] == "predict"
    ]
    return {
        "roots": n,
        "common_target_RMS": np.sqrt(sq / n).tolist(),
        "conductance_interval": ci.tolist(),
        "recursive_max_error": worst,
        "prediction_batches": len(timers),
        "component_cpu_s": {
            k: sum(v[k] for v in timers)
            for k in ("dense_conditioning", "recursive_filter")
        },
    }


def _orientation(batches, options, model):
    from empirical_lawhood.domains.matrix.orientation_response import experiment
    from empirical_lawhood.methods.path_likelihood.forecast import joined

    data = joined([(None, v) for v in batches("evaluate")])
    original = experiment.assess(data, model, options)
    c = np.stack([experiment.contrast(v, options) for v in data["readings"]])
    y = (c[:, :, 0, :, 1] - c[:, :, 1, :, 1]) / 2
    rng = np.random.default_rng(20261129)
    indices = rng.integers(len(y), size=(500, len(y)))
    grids = []
    for axis in range(y.shape[1]):
        v = y[:, axis]
        comp = tape_components(v)
        uncertainty = [tape_components(v[ix]) for ix in indices]
        comp["whole_family_bootstrap_95"] = {
            k: np.quantile([r[k] for r in uncertainty], [0.025, 0.975]).tolist()
            for k in ("within", "between")
        }
        grids.append(comp)
    return {
        "original_assessment": original,
        "signed_tape_values": y.tolist(),
        "variance_components_by_grid": grids,
        "tape_order": "one common signed contrast per family and tape; both grids paired",
        "preparation_and_continuation_prices": None,
        "allocation_scope": "sensitivity to separately supplied stage prices",
    }


def _memory(batches, options, model):
    from empirical_lawhood.domains.matrix.projected_memory import experiment
    from empirical_lawhood.methods.path_likelihood.forecast import batch, joined

    comparisons = 0
    for obs, pred in zip(batches("observe"), batches("predict"), strict=True):
        roots = obs["root"]
        np.testing.assert_array_equal(roots, pred["root"])
        _, reissued = batch(
            "predict",
            options,
            int(roots[0]),
            len(roots),
            {"observe": obs},
            {"model": model},
            source=experiment,
        )
        for key, value in reissued.items():
            np.testing.assert_allclose(value, pred[key], rtol=0, atol=1e-12)
        comparisons += len(roots)
    data = joined(
        [(None, v) for v in batches("evaluate")],
        experiment.EXCLUDE_REDUCTION
        if hasattr(experiment, "EXCLUDE_REDUCTION")
        else (),
    )
    return {
        "reissued_roots": comparisons,
        "future_observations": 0,
        "original_assessment": experiment.assess(data, model, options),
    }


def _consume(key, expected, **context):
    science = read_prepared_development_science(**context)
    current = portable_readout(dict(context["report"], scientific_result=science))
    if current != expected:
        raise PermissionError(
            "the original public reader returned different receipts, assignments or assessment"
        )
    records = [
        r
        for stage in context["products"]["records"].values()
        for r in stage.values()
        if type(r) is PathProduct
    ]
    (freeze,) = [r for r in records if r.config.phase == "freeze"]
    options = dict(
        freeze.config.design.parameters, first_root=freeze.config.design.first_root
    )
    model = freeze.measurement["model"]

    def batches(phase):
        return _batches(context, records, phase)

    if key == "ftr01":
        result = _ftr(batches, current)
    elif key == "orientation":
        result = _orientation(batches, options, model)
    elif key == "memory":
        result = _memory(batches, options, model)
    else:
        from empirical_lawhood.domains.quantum.marked_event_response.diagnostics import (
            marked_diagnostics,
        )

        result = {
            "cross_fitted_direct": direct_history(
                batches("develop"), batches("evaluate")
            ),
            "original_refinement": marked_diagnostics(options, batches("prefix")),
            "original_comparators": current["evaluation"]["measurement"],
        }
    return {
        "native_result": result,
        "original_assessment": current["evaluation"]["identity"],
        "original_receipts": current["receipt_sha256"],
        "batch_census": current["batches"],
        "scope": "exposed retrospective reanalysis of original roots",
    }


def native(selection, key, project, *, workspace=None):
    expected = json.loads(
        selection.read_scientific(
            "native." + key, use="numerical-reference", stage="reuse"
        )
    )
    workspace = Path(WORKSPACES[key]) if workspace is None else Path(workspace).resolve(strict=True)
    service = create_investigation_service(
        project_root=project, operator_profile=workspace / "operator-storage.json"
    )
    report, _ = _read_recursive_wave_with_retained_roots(
        directory=workspace / "artifacts/investigation",
        artifact_writer=service.artifact_writer,
        terminal_product_format="references",
        _scientific_consumer=partial(_consume, key, expected),
    )
    return report["scientific_result"]


def matrix_frames(selection):
    def roots(key, module):
        raw = selection.read_scientific(
            "matrix." + key, use="numerical-reference", stage="reuse"
        )
        rows = [r for r in map(json.loads, raw.splitlines()) if r["module"] == module]
        if len({r["seed"] for r in rows}) != len(rows):
            raise ValueError("duplicate native independent root")
        return sorted(rows, key=lambda r: r["seed"])

    m3, m4 = roots("m3", "M3"), roots("m4", "M4")
    pairs = selection.read_scientific(
        "matrix.m3-pairs", use="numerical-reference", stage="reuse"
    )
    paired = list(csv.DictReader(StringIO(pairs.decode())))
    if {str(r["seed"]) for r in m3} != {r["seed"] for r in paired}:
        raise ValueError(
            "M3 paired coupling diagnostics change their original independent root roster"
        )
    comparisons = {}
    for label in ("benchmark", "audit"):
        rows = roots("m5-" + label, "M5")
        cases = [r["cases"][0] for r in rows]
        if (
            len(rows) != 32
            or any(len(r["cases"]) != 1 for r in rows)
            or len({c["sampling"]["frame_id"] for c in cases}) != 1
        ):
            raise ValueError("native M5 frame assignment changed")
        ids = [i for i, c in enumerate(cases) if c["sampling"]["audit_selected"]]
        y = [c["native_value"] for c in cases]
        x = [c["auxiliary"] for c in cases]
        full = label == "benchmark"
        if len(ids) != 8 or (
            not full and any(v is not None for i, v in enumerate(y) if i not in ids)
        ):
            raise ValueError("native inclusion or withheld-outcome mask changed")
        if any(
            float(c["sampling"]["inclusion_probability"]) != len(ids) / len(rows)
            for c in cases
        ):
            raise ValueError(
                "the native finite-frame sampler changed its equal inclusion probability"
            )
        pop = compare_finite_population_estimators(
            x,
            ids,
            [y[i] for i in ids],
            full_native_values=y if full else None,
            acquisition_mode="reveal_all" if full else "sparse",
        )
        comparisons[label] = {
            "root_ids": [r["seed"] for r in rows],
            "observed_native": y,
            "auxiliary": x,
            "original_inclusion": ids,
            "paired_estimators": pop,
            "precision": finite_frame(y, x, 8) if full else None,
            "costs": [
                {
                    k: c[k]
                    for k in (
                        "preparation_cpu_seconds",
                        "auxiliary_cpu_seconds",
                        "native_cpu_seconds",
                        "native_calls_acquired",
                    )
                }
                for c in cases
            ],
        }
    return {
        "M3_issued": [
            {
                "root": r["seed"],
                "cells": [
                    {
                        k: c.get(k)
                        for k in (
                            "case_id",
                            "status",
                            "delivery_correct",
                            "wrong_sign",
                            "native_signed_contrast",
                            "signed_errors",
                        )
                    }
                    for c in r["cases"]
                ],
            }
            for r in m3
        ],
        "M3_paired_coupling_cells": paired,
        "M4_transfer": [
            {
                "root": r["seed"],
                "cells": [
                    {
                        k: c.get(k)
                        for k in ("case_id", "delivered_pair", "required_input", "arms")
                    }
                    for c in r["cases"]
                ],
            }
            for r in m4
        ],
        "M5": comparisons,
    }
