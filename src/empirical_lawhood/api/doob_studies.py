# SPDX-License-Identifier: MPL-2.0
"""Local operator for conditional kinetics, retrospective source controls and cold verification."""

import argparse
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_selection import (
    RetainedSelection,
    SELECTION_SHA256,
)
from empirical_lawhood.storage.numerical_provenance import implementation_binding


def _encoded(value):
    def convert(x):
        if isinstance(x, Decimal):
            return str(x)
        if hasattr(x, "tolist"):
            return x.tolist()
        raise TypeError(type(x).__name__)

    return (
        json.dumps(
            value,
            default=convert,
            sort_keys=True,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


OPERATIONS = (
    "inventory",
    "b1",
    "structures",
    "assays",
    "ftr01",
    "marked",
    "orientation",
    "memory",
    "matrix-frames",
    "historical-work",
)


def _inputs(operation, selection):
    kinds = {
        "structures": {"source-structure"},
        "assays": {"source-assay", "secondary-interface"},
        "historical-work": {"historical-work"},
    }
    if operation in kinds:
        return [
            k for k, r in selection.entries.items() if r["kind"] in kinds[operation]
        ]
    if operation in ("ftr01", "marked", "orientation", "memory"):
        return ["native." + operation]
    if operation == "matrix-frames":
        return [
            "matrix.m3",
            "matrix.m3-pairs",
            "matrix.m4",
            "matrix.m5-benchmark",
            "matrix.m5-audit",
        ]
    return []


def _parents(operation, selection, stage):
    result = {}
    for key in _inputs(operation, selection):
        row = selection.operands[key]
        if operation != "historical-work":
            selection.ledger.admit(
                row.identity, use=selection.entries[key]["kind"], stage=stage
            )
        elif row.admission != "cost-only":
            raise PermissionError(
                "historical accounting input changed its admitted purpose"
            )
        result[key] = row.identity.to_document()
    return result


def produce(operation, selection, project, *, gas="mixed", check_seconds=None, native_workspace=None):
    if operation == "inventory":
        return selection.intake()
    if operation == "b1":
        from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.transient_response.extension import (
            HORIZONS,
            TRANSIENT,
            TransientSelection,
            synthetic_supply,
        )

        config = TransientSelection(gas, HORIZONS, ("point", "mixture", "stationary"))
        supply = synthetic_supply(gas)
        result = TRANSIENT(config, {"supply": supply})["result"]
        return {
            "selection": config.to_document(),
            "original_supply": supply.to_document(),
            "result": json.loads(result.result_json),
            "record_sha256": result.fingerprint(),
            "supply_identity": result.supply.to_document(),
        }
    if operation == "structures":
        from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_structures import (
            structures,
        )

        return structures(selection)
    if operation == "assays":
        from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_assays import (
            assays,
        )

        return assays(selection)
    if operation == "historical-work":
        from empirical_lawhood.adapters.physical.rubisco_kinetics.workload_costs import (
            historical_work,
        )

        return historical_work(selection, refusal_check_seconds=check_seconds)
    from empirical_lawhood.api.domain_composition.driven_rotor.native_controls import (
        matrix_frames,
        native,
    )

    return (
        matrix_frames(selection)
        if operation == "matrix-frames"
        else native(selection, operation, project, workspace=native_workspace)
    )


def cold_read(raw, digest, selection):
    if len(raw) > 64 * 1024**2 or sha256(raw).hexdigest() != digest:
        raise PermissionError(
            "cold read differs from the independently recorded output digest"
        )
    packet = json.loads(raw)
    op = packet["operation"]
    if (
        op not in OPERATIONS
        or packet["schema"] != "empirical-lawhood/doob-study-1"
        or raw != _encoded(packet)
        or packet["selection_sha256"] != SELECTION_SHA256
        or packet["parents"] != _parents(op, selection, "read")
        or packet["payload_sha256"] != sha256(_encoded(packet["result"])).hexdigest()
    ):
        raise PermissionError(
            "study return changes its admitted sources, receiver or numerical payload"
        )
    return packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=(*OPERATIONS, "read"))
    parser.add_argument(
        "--evidence-root",
        required=True,
        type=Path,
        help="original retained source checkout",
    )
    parser.add_argument(
        "--output", type=Path, help="new result under the selected external workspace"
    )
    parser.add_argument("--native-workspace", type=Path, help="original workspace for the selected native control")
    parser.add_argument("--input", type=Path)
    parser.add_argument(
        "--sha256", help="independently recorded output receipt for cold read"
    )
    parser.add_argument(
        "--gas", choices=("mixed", "zero-carbon", "zero-reverse"), default="mixed"
    )
    parser.add_argument("--refusal-check-seconds", type=float)
    args = parser.parse_args()
    if args.native_workspace is not None and args.operation not in {"ftr01", "marked", "orientation", "memory"}:
        parser.error("--native-workspace applies to a retained native control")
    selection = RetainedSelection(args.evidence_root)
    if args.operation == "read":
        if not args.input or not args.sha256:
            parser.error("read requires --input and --sha256")
        with args.input.open("rb") as stream:
            packet = cold_read(stream.read(64 * 1024**2 + 1), args.sha256, selection)
        print(
            json.dumps(
                {
                    "verified": args.sha256,
                    "operation": packet["operation"],
                    "source": packet["implementation"],
                }
            )
        )
        return
    if args.refusal_check_seconds is not None and args.operation != "historical-work":
        parser.error("a refusal timer applies only to the economic workload")
    project = Path(__file__).resolve().parents[3]
    if args.operation != "inventory" and not args.output:
        parser.error("select a new --output in the external workspace")
    if args.output and (
        args.output.exists()
        or args.output.resolve().is_relative_to(project)
        or args.output.resolve().is_relative_to(selection.root)
    ):
        parser.error("output must be a new external result path")
    pin = implementation_binding(project)
    if args.operation != "inventory" and not pin.observed_checkout_clean:
        raise PermissionError(
            "execute the selected study from its pinned clean implementation checkout"
        )
    parents = _parents(args.operation, selection, "prepare")
    result = produce(
        args.operation,
        selection,
        project,
        gas=args.gas,
        check_seconds=args.refusal_check_seconds,
        native_workspace=args.native_workspace,
    )
    if implementation_binding(project) != pin:
        raise PermissionError(
            "the selected implementation or dependency lock changed during this read"
        )
    packet = {
        "schema": "empirical-lawhood/doob-study-1",
        "operation": args.operation,
        "selection_sha256": SELECTION_SHA256,
        "parents": parents,
        "implementation": {
            "head": pin.observed_git_head,
            "code": pin.code_sources_sha256,
            "lock": pin.dependency_lock_sha256,
            "clean": pin.observed_checkout_clean,
            "python": sys.version,
        },
        "purpose": "cost-only"
        if args.operation == "historical-work"
        else "custody"
        if args.operation == "inventory"
        else "development",
        "payload_sha256": sha256(_encoded(result)).hexdigest(),
        "result": result,
    }
    raw = _encoded(packet)
    digest = sha256(raw).hexdigest()
    cold_read(raw, digest, selection)
    if args.output:
        with NamedTemporaryFile(dir=args.output.parent) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            os.link(stream.name, args.output)
        print(
            json.dumps(
                {
                    "sha256": digest,
                    "path": str(args.output),
                    "operation": args.operation,
                }
            )
        )
    else:
        sys.stdout.buffer.write(raw)


if __name__ == "__main__":
    main()
