# SPDX-License-Identifier: MPL-2.0
"""Run the recursive service in the selected producer's own Python environment."""
from argparse import Namespace
from hashlib import sha256
import json
from pathlib import Path
import sys

from empirical_lawhood.api import investigations
from empirical_lawhood.storage.numerical_provenance import observe_implementation_source


def operate(args, members):
    checkout = args.producer_checkout
    if not Path(investigations.__file__).resolve().is_relative_to(checkout / "src"):
        raise ValueError("Native replay requires the selected producer's imports")
    root = args.workspace.absolute()
    profile = root / "operator-storage.json"
    directory = root / "artifacts" / args.study
    if args.operation == "prepare":
        if args.inputs is None:
            raise ValueError("Select the complete exported input directory")
        for name, member in members.items():
            if name.startswith("recursive/"):
                raw = (args.inputs / name.removeprefix("recursive/")).read_bytes()
                if len(raw) != member["size"] or sha256(raw).hexdigest() != member["sha256"]:
                    raise ValueError("Released native selection differs for " + name)
        declared = json.loads((args.inputs / "source-snapshot.json").read_bytes())["value"]
        _, code, lock, head, clean = observe_implementation_source(checkout)
        if (code, lock, head, clean) != (
            declared["code_sources_sha256"],
            declared["dependency_lock_sha256"],
            declared["observed_git_head"],
            True,
        ):
            raise ValueError("Select the clean original producer revision and dependency lock")
        investigations.create_local_workspace(
            root, project_root=checkout, maximum_parallel_tasks=args.workers
        )
    service = investigations.create_investigation_service(project_root=checkout, operator_profile=profile)
    if args.operation == "prepare":
        environment = {
            "r25": "environment.matrix-waveform-preparation.base",
            "r26": "environment.matrix-model-free.base",
        }[args.study]
        prepared = investigations.prepare_investigation(
            service,
            specification_path=args.inputs / "specification.json",
            source_selection_path=args.inputs / "sources.json",
            environment_id=environment,
        )
        service.author(preparation=prepared, output_dir=directory)
        print("Authored exposed native replication", directory)
    else:
        result = (
            service.read(directory=directory)
            if args.operation == "read"
            else getattr(service, args.operation)(directory=directory, maximum_parallel_tasks=args.workers)
        )
        print(
            json.dumps(
                {
                    "scope": "EXPOSED_NATIVE_REPRODUCTION",
                    "status": result["status"],
                    "run_id": result["run_id"],
                    "directory": str(directory),
                },
                sort_keys=True,
            )
        )
        if result["status"] != "SUCCEEDED":
            raise SystemExit(1)


if __name__ == "__main__":
    selection = json.load(sys.stdin)
    fields = selection["inputs"]
    for field in ("producer_checkout", "workspace", "inputs"):
        if fields[field] is not None:
            fields[field] = Path(fields[field])
    operate(Namespace(**fields), selection["members"])
