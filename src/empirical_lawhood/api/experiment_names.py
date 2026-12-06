# SPDX-License-Identifier: MPL-2.0
"""Public scientific names and citations for independently retained run evidence."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from types import MappingProxyType
import csv
import re

from empirical_lawhood.storage.bounded_io import bounded_file_sha256


@dataclass(frozen=True)
class ExperimentName:
    experiment_id: str
    programme: str
    title: str
    reference: str
    historical_labels: tuple[str, ...]
    operation: str
    native_selector: str


@lru_cache(maxsize=1)
def experiment_names() -> Mapping[str, ExperimentName]:
    source = files("empirical_lawhood.package_data").joinpath("experiment-names.tsv")
    catalogue = {}
    selectors = set()
    with source.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            row["historical_labels"] = tuple(filter(None, row["historical_labels"].split("|")))
            experiment = ExperimentName(**row)
            name = experiment.experiment_id
            if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)+", name) or name in catalogue:
                raise ValueError(f"Duplicate or invalid public experiment name: {name}")
            if not all((experiment.programme, experiment.title, experiment.reference)):
                raise ValueError(f"Incomplete public experiment record: {name}")
            if experiment.operation or experiment.native_selector:
                key = experiment.operation, experiment.native_selector
                if not all(key) or key in selectors:
                    raise ValueError(f"Duplicate or incomplete native experiment selection: {name}")
                selectors.add(key)
            catalogue[name] = experiment
    return MappingProxyType(catalogue)


def named_experiment(name: str) -> ExperimentName:
    try:
        return experiment_names()[name]
    except KeyError:
        raise ValueError(f"Unknown public experiment name {name!r}. Use experiment.names list.") from None


def native_selections(operation: str) -> dict[str, str]:
    """Map a public selection to the unchanged operands of one particular scientific protocol."""
    return {item.experiment_id: item.native_selector for item in experiment_names().values()
            if item.operation == operation}


def name_for_selection(operation: str, native_selector: str) -> ExperimentName:
    for item in experiment_names().values():
        if (item.operation, item.native_selector) == (operation, native_selector):
            return item
    raise ValueError(f"Unregistered native selector {native_selector!r} for {operation}.")


def run_citation(experiment: ExperimentName, *, run_id: str, producing_commit: str,
                 protocol: Path, evidence: Path, activity: str) -> dict:
    """Identify the original protocol and retained result bytes selected by the operator."""
    if not isinstance(run_id, str) or not run_id.strip() or not run_id.isprintable():
        raise ValueError("Supply the original run ID as printable text.")
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", producing_commit):
        raise ValueError("Supply the full Git object ID of the producing commit.")
    if activity not in ("acquisition", "reanalysis", "verification"):
        raise ValueError("Select acquisition, reanalysis or verification.")
    _, revision = bounded_file_sha256(protocol, maximum_bytes=None)
    size, digest = bounded_file_sha256(evidence, maximum_bytes=None)
    return {"schema": "empirical-lawhood/experiment-run-citation", "version": "1.0.0",
            "experiment_id": experiment.experiment_id, "title": experiment.title,
            "programme": experiment.programme, "protocol_revision": "sha256:" + revision,
            "run_id": run_id, "producing_commit": producing_commit, "activity": activity,
            "evidence": {"sha256": digest, "bytes": size}}
