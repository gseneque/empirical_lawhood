# SPDX-License-Identifier: MPL-2.0
"""Execute and cold-read the registered RC3 supplier and parent threshold waves."""

import argparse
import sys
from decimal import Decimal
from time import monotonic, process_time

from census import PRIOR
from sources import AUDIT, RUN, digest, guard, read_table, record
from sources import PROJECT, revision

sys.path.insert(0, str(PRIOR))
from archive_crank.native import native_wave
from empirical_lawhood.domains.materials.superconductivity.archive_investigations import (
    design,
    records as r,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity


def measure(assignment, unit, locator, metric, units, threshold, interval):
    low, high = interval
    return r.Case(
        assignment,
        unit,
        locator,
        metric,
        units,
        Decimal(str(threshold)),
        None if low is None else Decimal(str(low)),
        None if high is None else Decimal(str(high)),
    )


def wave(name, before, after, bindings):
    start = monotonic()
    cpu = process_time()
    directory = RUN / "native" / revision()[:12] / name
    panels = []
    for direction, cases in (("forward", before), ("observe", after)):
        panels.append(
            r.Panel(
                "panel.search." + name + "." + direction,
                "screening",
                direction,
                tuple(bindings),
                tuple(cases),
            )
        )
    a, b = panels
    draft = design.draft(a, b)
    cfg = r.Config(
        "assess",
        "screening",
        ObjectIdentity.from_record(a.panel_id, a),
        ObjectIdentity.from_record(b.panel_id, b),
    )
    expected = r.assess(cfg, {"forward": r.Baseline(a), "observe": r.Return(b)})[
        "product"
    ]
    receipt = native_wave(
        "execute",
        directory,
        PROJECT,
        guard(),
        panels,
        draft,
        r,
        expected,
    )
    record(directory / "cold-read.json", receipt)
    if not (directory / "timing.json").exists():
        record(
            directory / "timing.json",
            dict(controller_cpu_s=process_time() - cpu, wall_s=monotonic() - start),
        )
    # native_wave cold-reads three primary receipts and requires the decoded native result == expected.
    return {v.assignment: v.returned for v in expected.decisions}, (
        receipt["run_id"],
        receipt["result_sha256"],
    )


def exposed():
    cases = read_table(RUN / "bercx/decisions.csv")
    before = []
    after = []
    for v in cases:
        common = (
            v["workchain"],
            v["phase"],
            v["curve_object"] or v["workchain"],
            "isotropic transition",
            "K",
            5,
        )
        val = v["returned_kelvin"] or None
        bounds = (
            (val, val)
            if v["kind"] == "crossing"
            else (None, val)
            if v["kind"] == "below-floor"
            else (None, None)
        )
        before.append(measure(*common, (None, None)))
        after.append(measure(*common, bounds))
    source = [
        ("source.temperature-endpoints", digest(AUDIT / "temperature-endpoints.csv")),
        ("source.paid-reads", digest(RUN / "bercx/queries.csv")),
    ]
    supplier, binding = wave("bercx-supplier", before, after, source)
    # Parent receives a verified yes/no from its exact workchain, charged to that source.
    after = []
    for v in cases:
        key = v["workchain"]
        incoming = {"SATISFIED": 1, "FALSIFIED": 0, "UNEVALUABLE": None}[supplier[key]]
        after.append(
            measure(
                key,
                v["phase"],
                key,
                "strict isotropic gate dispatch",
                "truth indicator",
                0.5,
                (incoming, incoming),
            )
        )
    before = [
        measure(
            c.assignment,
            c.independent_unit,
            c.locator,
            c.metric,
            c.unit,
            c.strict_threshold,
            (None, None),
        )
        for c in after
    ]
    verdict, _ = wave("bercx-parent", before, after, [binding, *source])
    if any(
        verdict[v["workchain"]]
        != {"True": "SATISFIED", "False": "FALSIFIED", "": "UNEVALUABLE"}[v["decision"]]
        for v in cases
    ):
        raise ValueError("Bercx parent differs from original workchain decision")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["bercx"])
    p.parse_args()
    guard()
    exposed()
