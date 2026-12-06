# SPDX-License-Identifier: MPL-2.0
"""Run a named maintenance task with its owning tool and selected environment."""
import argparse
from importlib import import_module
from pathlib import Path
import sys


TARGETS = {
    "benchmark": {
        "integrity-compositions": "tools.benchmarks.integrity_compositions",
        "progress": "tools.benchmarks.progress",
        "publication-memory": "tools.benchmarks.publication_memory",
        "recursive-ancestry": "tools.benchmarks.recursive_ancestry",
        "recursive-workflow": "tools.benchmarks.recursive_workflow",
        "retained-custody": "tools.benchmarks.retained_custody",
    },
    "check": {
        "coverage": "tools.release.coverage_inventory",
        "extension": "tools.release.worked_extension",
        "frozen-inputs": "tools.release.frozen_inputs",
        "matrix-migration": "tools.release.matrix_migration",
    },
    "environment": {
        "check-skypilot": "tools.environment.skypilot",
        "molprobity": "tools.environment.molprobity",
        "pyscf-wheel": "tools.environment.pyscf",
        "requirements": "tools.environment.requirements",
        "restore-closure": "tools.environment.native_closure",
    },
    "evidence": {
        "archive-sources": "tools.evidence.archive_sources",
        "producing-source": "tools.evidence.producing_source",
    },
    "example": {
        "external-recipe": "tools.examples.external_recipe",
    },
    "generate": {
        "bindings": "tools.generation.bindings",
        "cli-reference": "tools.generation.cli_reference",
        "extensions": "tools.generation.extensions",
        "installations": "tools.generation.installations",
        "integration-examples": "tools.generation.integration_examples",
        "matrix-examples": "tools.generation.matrix_examples",
        "operator-examples": "tools.generation.operator_examples",
        "projections": "tools.generation.projections",
        "recursive-examples": "tools.generation.recursive_examples",
        "reference-fixture": "tools.generation.reference_fixture",
        "rubisco-examples": "tools.generation.rubisco_examples",
        "schemas": "tools.generation.schemas",
        "workflows": "tools.generation.workflows",
    },
    "release": {
        "candidate": "tools.release.candidate",
        "committed": "tools.release.committed",
        "installed-wheel": "tools.release.installed",
    },
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    groups = parser.add_subparsers(dest="group", required=True)
    for group, targets in TARGETS.items():
        command = groups.add_parser(group)
        command.add_argument("target", choices=tuple(targets))
        command.add_argument("options", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    # Build and pre-installation targets must also work outside the checkout and before EL is installed.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    owner = import_module(TARGETS[args.group][args.target])
    return owner.main(args.options)


if __name__ == "__main__":
    raise SystemExit(main())
