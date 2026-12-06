# SPDX-License-Identifier: MPL-2.0
"""Select the prepared native inputs and guarded archive for a Quake series."""
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    practice_parent as practice_parent,
    selected_path as selected_path,
    workspace as workspace,
)
from empirical_lawhood.adapters.quake.practice_custody import digest, read
from empirical_lawhood.api.application_context import application_storage
from empirical_lawhood.api.application_contracts import ApplicationContext
from empirical_lawhood.science.records.serialization import (
    validate_stable_id,
)


def archive_location(project, encounter, *, for_write=True):
    profile_path = os.environ.get("EL_QUAKE_OPERATOR_PROFILE")
    if not profile_path:
        raise ValueError("Set EL_QUAKE_OPERATOR_PROFILE before selecting the encounter archive.")
    context = ApplicationContext(context_id="quake.series", label="Quake series archive",
        python_executable=Path(sys.executable), project_root=project, operator_profile=Path(profile_path))
    _, profile, _ = application_storage(context, for_write=for_write)
    namespace = os.environ.get("EL_QUAKE_ARCHIVE_NAME", "quake-igus")
    validate_stable_id(namespace)
    directory = Path(profile.external_root_locator) / namespace / f"series-{encounter}"
    if directory != directory.resolve():
        raise ValueError("The encounter archive path crosses a symbolic link.")
    return Path(profile.required_mount_path), directory


def freeze_package(project, destination, *inputs):
    """Copy the tracked executing package, operator and selected study inputs."""
    from empirical_lawhood.storage.source_origin import require_executing_target_source

    require_executing_target_source(project)
    selected = ["src/empirical_lawhood", "scripts/operate_quake.py", "pyproject.toml", "uv.lock", *map(str, inputs)]
    if subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *selected], cwd=project).returncode:
        raise ValueError("Freeze the encounter from a committed, unchanged implementation.")
    files = set()
    for item in selected:
        paths = subprocess.check_output(["git", "ls-files", "-z", "--", item], cwd=project).decode().split("\0")
        if not paths[0]:
            raise FileNotFoundError(f"The encounter input is absent from the checkout: {item}")
        files.update(filter(None, paths))
    for name in sorted(files):
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project / name, target)


def write_role_launcher(project, directory, source, encounter, *, tools=None):
    """Start the original bound role from the selected release and Python environment."""
    cfg = read(directory / "config.json")
    entry = source / "scripts/operate_quake.py"
    args = ["series-role", "--config", directory / "config.json", "--role"]
    if cfg.get("binding") and cfg.get("release_sha256") != "development":
        binding = Path(cfg["binding"])
        expected = cfg.get("binding_sha256") or cfg.get("release_sha256")
        if digest(binding) != expected:
            raise ValueError("The selected series binding has changed.")
        if binding.parent != source:
            raise ValueError("The role must run from the selected release.")
        files = read(binding)["files"]
        # Earlier releases sealed one role program per encounter.
        old = {15: "practice", 16: "succession", 17: "timing", 18: "timing", 19: "timing"}[encounter]
        legacy = source / "scripts" / f"launch_quake_{old}.py"
        if str(legacy) in files:
            entry = legacy
            args = [directory / "config.json"]
        if files.get(str(entry)) != digest(entry):
            raise ValueError("The selected release does not authenticate its role program.")
    else:
        if not cfg["disposable"]:
            raise ValueError("A production role requires a bound release.")
        source = project
        entry = project / "scripts/operate_quake.py"
    environment = Path(os.environ.get("UV_PROJECT_ENVIRONMENT", project / ".venv")).resolve()
    quote = shlex.quote
    command = shlex.join(["uv", "run", "--no-sync", "python", str(entry), *map(str, args)])
    path_line = f'export PATH={quote(str(tools))}:"$PATH"\n' if tools else ""
    launcher = directory / "launch"
    launcher.write_text(
        "#!/bin/sh\nset -eu\numask 077\n"
        "export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 UV_OFFLINE=1 UV_NO_CACHE=1\n"
        + path_line + f"export UV_PROJECT_ENVIRONMENT={quote(str(environment))} PYTHONPATH={quote(str(source / 'src'))}\n"
        + f'cd {quote(str(project))}\nexec {command} "$@"\n'
    )
    launcher.chmod(0o700)
