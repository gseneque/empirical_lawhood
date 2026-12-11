# SPDX-License-Identifier: MPL-2.0
"""Operate the published Wave 1 R25 development allocation on reviewer-selected storage."""

import argparse
import json
from pathlib import Path

from empirical_lawhood.api.investigations import (
    create_investigation_service,
    create_local_workspace,
    prepare_investigation,
)
from r25_development_inputs import inputs


def run(operation, root, workers):
    project = Path.cwd()
    profile = root / "operator-storage.json"
    allocation = root / "scratch" / "allocation"
    authored = root / "artifacts" / "waveform-population"
    if operation == "prepare" and not profile.exists():
        create_local_workspace(root, project_root=project, profile_id="reviewer.r25.wave01",
                               maximum_parallel_tasks=workers)
    service = create_investigation_service(project_root=project, operator_profile=profile)
    if operation == "prepare":
        if not allocation.exists():
            inputs(project, allocation)
        folder = allocation / "inputs"
        preparation = prepare_investigation(
            service, specification_path=folder / "specification.json",
            source_selection_path=folder / "sources.json", environment_id="environment.matrix-waveform-preparation.base",
        )
        if not preparation.executable:
            raise RuntimeError(str(preparation.dependencies))
        service.author(preparation=preparation, output_dir=authored)
        census = preparation.census
        return {"executable": True, "authored_directory": str(authored), "roles": dict(census.role_counts),
                "resolved_roles": dict(census.resolved_role_counts), "operations": dict(census.operation_counts),
                "native_effect_count": census.native_effect_count}
    if operation == "read":
        return service.read(directory=authored)
    execute = service.run if operation == "run" else service.recover
    return execute(directory=authored, maximum_parallel_tasks=workers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "run", "recover", "read"))
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--workers", default=4, type=int)
    args = parser.parse_args()
    print(json.dumps(run(args.operation, args.workspace.resolve(), args.workers), indent=2, default=str))
